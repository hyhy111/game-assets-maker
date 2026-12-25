"""JSON-first command line interface for agent workflows."""

from __future__ import annotations

import argparse
import base64
import json
import os
import sys
import tempfile
from contextlib import redirect_stdout
from pathlib import Path
from typing import Any

from backend.agent_control.drafts import CLI_VIDEO_DURATIONS
from src.agent_tools.schemas import AgentErrorCode, error_response
from src.agent_tools.service import AgentWorkflowService
from src.utils.app_version import app_version

_COMMON_DRAFT_FIELDS = ("prompt", "model", "resolution", "ratio")
_DRAFT_FIELDS = {
    "image": (*_COMMON_DRAFT_FIELDS, "count", "reference_image"),
    "video": (*_COMMON_DRAFT_FIELDS, "first_frame", "last_frame", "duration", "generate_audio", "return_last_frame"),
}


class ParamParseError(ValueError):
    def __init__(self, raw_param: str):
        super().__init__(f"Invalid --param value: {raw_param}")
        self.raw_param = raw_param


def _print_json(payload: dict[str, Any]) -> int:
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0 if payload.get("ok") else 1


def _parse_params(raw_params: list[str] | None) -> dict[str, Any]:
    params: dict[str, Any] = {}
    for raw_param in raw_params or []:
        key, separator, raw_value = raw_param.partition("=")
        if not separator or not key:
            raise ParamParseError(raw_param)
        value: Any
        if raw_value.lower() == "true":
            value = True
        elif raw_value.lower() == "false":
            value = False
        else:
            stripped = raw_value.strip()
            if stripped[:1] in "[{":
                try:
                    value = json.loads(stripped)
                except ValueError:
                    value = raw_value
            else:
                try:
                    value = int(raw_value)
                except ValueError:
                    value = raw_value
        params[key] = value
    return params


def _parse_draft_patch(args: argparse.Namespace) -> dict[str, Any]:
    fields = set(_DRAFT_FIELDS["image"]) | set(_DRAFT_FIELDS["video"])
    patch = {field: getattr(args, field) for field in sorted(fields) if hasattr(args, field)}
    prompt_file = getattr(args, "prompt_file", None)
    if args.patch_json is not None:
        if patch or prompt_file is not None:
            raise ValueError("Use either --patch-json or individual draft parameters")
        try:
            patch = json.loads(Path(args.patch_json).read_text(encoding="utf-8-sig"))
        except (OSError, ValueError) as error:
            raise ValueError("Provide a readable JSON object patch file") from error
        if not isinstance(patch, dict):
            raise ValueError("Provide a readable JSON object patch file")
        return patch
    if prompt_file is not None:
        try:
            patch["prompt"] = Path(prompt_file).read_text(encoding="utf-8-sig")
        except (OSError, UnicodeError) as error:
            raise ValueError("Provide a readable UTF-8 prompt file") from error
    if not patch:
        raise ValueError("Provide at least one draft parameter or --patch-json")
    unsupported = set(patch) - set(_DRAFT_FIELDS[args.kind])
    if unsupported:
        raise ValueError(f"Unsupported {args.kind} draft fields: {', '.join(sorted(unsupported))}")
    return patch


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="gam-agent")
    parser.add_argument("--version", action="version", version=app_version())
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("doctor")
    model = subparsers.add_parser("model", help="检查运行中 GAM 的 BiRefNet 和 CUDA 环境")
    model_commands = model.add_subparsers(dest="model_command", required=True)
    status = model_commands.add_parser("status", help="读取模型、显卡兼容性与 CUDA 就绪状态")
    status.add_argument("--load-local", action="store_true", help="加载已有权重并等待最多 60 秒，不下载")
    prepare = model_commands.add_parser("prepare", help="准备 BiRefNet 或 Windows CUDA，返回当前进度")
    prepare.add_argument(
        "--source",
        choices=("huawei", "pypi"),
        help="允许在兼容的 Windows 上下载模型及 CUDA 组件。省略时只加载已有模型",
    )
    role_parser = subparsers.add_parser("roles", help="读取角色列表")
    role_parser.add_argument("--list", action="store_true")
    animation_parser = subparsers.add_parser("animations", help="按角色读取带稳定 ID 的动画列表")
    animation_parser.add_argument("--role")

    project_parser = subparsers.add_parser("project")
    project_subparsers = project_parser.add_subparsers(dest="project_command", required=True)

    project_subparsers.add_parser("list")

    project_create = project_subparsers.add_parser("create")
    project_create.add_argument("--video", required=True)
    project_create.add_argument("--role", required=True)
    project_create.add_argument("--action", required=True)
    project_create.add_argument("--frame-interval", type=int, default=1)

    project_summary = project_subparsers.add_parser("summary")
    project_summary.add_argument("--project", required=True)

    step_parser = subparsers.add_parser("step")
    step_subparsers = step_parser.add_subparsers(dest="step_command", required=True)

    step_explain = step_subparsers.add_parser("explain")
    step_explain.add_argument("--step", type=int, required=True)
    step_explain.add_argument("--param")

    param_help = "KEY=VALUE；步骤 1 抽帧须跳过前 5 帧，start_frame 最小为 5（零基索引）"
    for command in ("get", "set", "execute"):
        command_parser = step_subparsers.add_parser(command)
        command_parser.add_argument("--project", required=True)
        command_parser.add_argument("--step", type=int, choices=[1, 2, 3], required=True)
        command_parser.add_argument("--param", action="append", default=[], help=param_help)
        command_parser.add_argument("--request-id")
    step_status = step_subparsers.add_parser("status")
    step_status.add_argument("--task-id", required=True)

    step_run = step_subparsers.add_parser("run")
    step_run.add_argument("--project", required=True)
    step_run.add_argument("--step", type=int, required=True)
    step_run.add_argument("--param", action="append", default=[], help=param_help)

    batch_trim = subparsers.add_parser("batch-trim")
    batch_trim.add_argument("--projects", nargs="+", required=True)
    batch_trim.add_argument("--mode", choices=["global", "individual"], default="global")
    reference = batch_trim.add_mutually_exclusive_group()
    reference.add_argument(
        "--list-references", action="store_true", help="List visible frames and video inputs without exporting"
    )
    reference.add_argument(
        "--reference-frame", nargs=2, metavar=("PROJECT", "KEY"), help="Match a visible sequence frame"
    )
    reference.add_argument(
        "--reference-seed", nargs=2, metavar=("PROJECT", "KEY"), help="Match a video input from --list-references"
    )
    batch_trim.add_argument("--strength", type=float, help="Color strength in (0, 1], default 1")
    batch_trim.add_argument(
        "--skip", action="append", metavar="PROJECT", help="Export this action in original colors (repeatable)"
    )
    batch_trim.add_argument(
        "--preview", nargs=2, metavar=("PROJECT", "KEY"), help="Save before/after preview PNGs without exporting"
    )

    ui_parser = subparsers.add_parser("ui")
    ui_subparsers = ui_parser.add_subparsers(dest="ui_command", required=True)

    ui_subparsers.add_parser("status")

    ui_open = ui_subparsers.add_parser("open")
    ui_open.add_argument("--project", required=True)
    ui_open.add_argument("--step", type=int, required=True)

    ui_navigate = ui_subparsers.add_parser("navigate", help="跳转界面并等待实际完成回执")
    ui_navigate.add_argument(
        "--target",
        required=True,
        choices=[
            "projects",
            "project-create",
            "editor",
            "batch-trim",
            "image-create",
            "video-create",
            "image-detail",
            "video-detail",
            "settings",
        ],
    )
    ui_navigate.add_argument("--project")
    ui_navigate.add_argument("--step", type=int, choices=[1, 2, 3])
    ui_navigate.add_argument("--id")
    ui_navigate.add_argument("--request-id")
    ui_request = ui_subparsers.add_parser("request", help="查询已有请求；超时不重复执行")
    ui_request.add_argument("--request-id", required=True)

    artifacts = subparsers.add_parser("artifacts", help="读取本地过程文件与 AI 缓存；列表不代表质量验收")
    artifact_commands = artifacts.add_subparsers(dest="artifact_command", required=True)
    listing = artifact_commands.add_parser("list")
    listing.add_argument("--project")
    listing.add_argument("--role")
    listing.add_argument("--step", type=int, choices=[1, 2, 3])
    listing.add_argument("--task-id")
    listing.add_argument("--source", choices=["project", "project-input", "image", "video"])
    listing.add_argument("--type", choices=["metadata", "media"])
    listing.add_argument("--limit", type=int, default=100)
    listing.add_argument("--offset", type=int, default=0)
    reading = artifact_commands.add_parser("read")
    reading.add_argument("--path", required=True)

    draft = subparsers.add_parser("draft", help="读取或填写草稿，不提交 AI 任务")
    draft_commands = draft.add_subparsers(dest="draft_command", required=True)
    for command in ("get", "patch"):
        command_parser = draft_commands.add_parser(command)
        command_parser.add_argument("--kind", choices=["image", "video"], required=True)
        command_parser.add_argument("--request-id")
        if command == "patch":
            command_parser.add_argument("--patch-json", help="兼容 JSON 补丁文件，与独立参数二选一")
            prompt = command_parser.add_mutually_exclusive_group()
            prompt.add_argument("--prompt", default=argparse.SUPPRESS, help="填写提示词，空字符串清空")
            prompt.add_argument("--prompt-file", default=argparse.SUPPRESS, help="从 UTF-8 文本文件读取提示词")
            for field, label in (
                ("model", "模型"),
                ("resolution", "分辨率"),
                ("ratio", "宽高比（图片）／画面比例（视频）"),
            ):
                command_parser.add_argument(f"--{field}", default=argparse.SUPPRESS, help=f"修改{label}，省略则保留")
            command_parser.add_argument(
                "--count", type=int, choices=range(1, 5), default=argparse.SUPPRESS, help="图片生成数量"
            )
            command_parser.add_argument(
                "--duration", type=int, choices=CLI_VIDEO_DURATIONS, default=argparse.SUPPRESS, help="视频时长（秒）"
            )
            for field, label, empty in (
                ("reference_image", "参考图", ""),
                ("first_frame", "首帧图片", ""),
                ("last_frame", "尾帧图片", None),
            ):
                option = field.replace("_", "-")
                image = command_parser.add_mutually_exclusive_group()
                image.add_argument(f"--{option}", default=argparse.SUPPRESS, help=f"本地{label}路径")
                image.add_argument(
                    f"--clear-{option}",
                    dest=field,
                    action="store_const",
                    const=empty,
                    default=argparse.SUPPRESS,
                    help=f"清空{label}",
                )
            for field, label in (("generate_audio", "生成音频"), ("return_last_frame", "返回尾帧")):
                command_parser.add_argument(
                    f"--{field.replace('_', '-')}",
                    action=argparse.BooleanOptionalAction,
                    default=argparse.SUPPRESS,
                    help=f"开启／关闭{label}，省略则保留",
                )

    restore = draft_commands.add_parser("restore", help="恢复历史草稿，不重新提交")
    restore.add_argument("--kind", choices=["image", "video"], required=True)
    restore.add_argument("--id", required=True)
    reuse = draft_commands.add_parser("reuse", help="选用过程或缓存图片填入指定字段")
    reuse.add_argument("--kind", choices=["image", "video"], required=True)
    reuse.add_argument("--path", required=True)
    reuse.add_argument("--field", choices=["reference_image", "first_frame", "last_frame"], required=True)

    credit = subparsers.add_parser("credit", description="读取运行中应用已登录的 ForFuner AI 积分")
    credit_subparsers = credit.add_subparsers(dest="credit_command", required=True)
    credit_subparsers.add_parser("account", help="读取顶部积分余额")
    credit_subparsers.add_parser("concurrency", help="读取账号允许同时进行的生成任务数")
    credit_quote = credit_subparsers.add_parser("quote", help="读取输入框下方的预计消耗")
    credit_quote.add_argument("--kind", choices=["image", "video"], required=True)
    credit_quote.add_argument("--model", required=True, help="当前平台清单中的模型")
    credit_quote.add_argument("--resolution", help="图片尺寸或视频分辨率，例如 2K、720p")
    credit_quote.add_argument("--count", type=int, default=1, help="图片生成数量，1 到 4")
    credit_quote.add_argument("--duration", type=int, help="视频时长（秒）")
    credit_quote.add_argument("--ratio", help="视频画面比例，例如 16:9")
    credit_quote.add_argument(
        "--generate-audio",
        action=argparse.BooleanOptionalAction,
        default=argparse.SUPPRESS,
        help="视频是否生成音频",
    )

    generation = subparsers.add_parser(
        "generation", description="使用运行中客户端选定的 ForFuner AI 或自定义 API Key 提交生成任务"
    )
    generation_subparsers = generation.add_subparsers(dest="generation_command", required=True)
    generation_subparsers.add_parser("permission", help="读取运行中的应用 CLI 生成授权，不允许通过 CLI 开启")
    for kind in ("image", "video"):
        create = generation_subparsers.add_parser(kind, help="提交 AI 任务；须设置开启并取得当前对话首次确认")
        create.add_argument("--request-json", required=True, help="本地 JSON 请求文件")
        create.add_argument(
            "--expected-source", choices=("forfuner-ai", "api-key"), help="仅当界面计费渠道与授权一致时提交"
        )
        create.add_argument("--request-id")
    seedream = subparsers.add_parser("seedream")
    seedream_subparsers = seedream.add_subparsers(dest="seedream_command", required=True)
    seedream_create = seedream_subparsers.add_parser("create", help="提交图片任务；默认禁止 CLI 生成")
    seedream_create.add_argument("--request-json", required=True)
    seedream_create.add_argument("--request-id")
    resize = seedream_subparsers.add_parser("resize", help="在运行中的 GAM 内缩小并保存已有角色图，保留原图")
    resize.add_argument("--id", required=True, help="图片批次 ID")
    resize.add_argument("--attempt-index", type=int, default=0, help="候选图片索引，从 0 开始")
    resize.add_argument("--top", type=int, required=True, help="原图头顶参考线距画布顶部的像素数")
    resize.add_argument("--bottom", type=int, required=True, help="原图脚底参考线距画布顶部的像素数")
    resize.add_argument("--target-height", type=int, required=True, help="缩小后角色本体高度（像素）")
    resize.add_argument("--bottom-distance", type=int, required=True, help="缩小后脚底距画布底边的像素数")
    resize.add_argument("--request-id")

    layer = subparsers.add_parser("layer", description="AI 图层拆分（步骤 2 抠图）")
    layer_subparsers = layer.add_subparsers(dest="layer_command", required=True)
    layer_split = layer_subparsers.add_parser(
        "split", help="提交单帧拆层（底图 + 1 前景层）；须设置开启并取得当前对话首次确认"
    )
    layer_split.add_argument("--image", required=True, help="输入帧图片路径")
    layer_split.add_argument("--out", required=True, help="图层输出目录")
    layer_split.add_argument("--prompt", required=True, help="拆层提示词")
    layer_split.add_argument("--request-id")
    layer_restore = layer_subparsers.add_parser("restore", help="通过运行中的客户端复位已保存的两层拆层结果")
    layer_restore.add_argument("image", help="原始帧图片路径")
    layer_restore.add_argument("--layers", required=True, help="原始拆层结果目录（不是层数）")
    layer_restore.add_argument("--out", required=True, help="复位输出目录（必须不存在）")
    layer_restore.add_argument("--box-only", action="store_true", help="仅使用边界框定位，跳过特征校准")
    layer_restore.add_argument("--request-id")

    seedance = subparsers.add_parser("seedance")
    seedance_subparsers = seedance.add_subparsers(dest="seedance_command", required=True)

    seedance_create = seedance_subparsers.add_parser("create")
    seedance_create.add_argument("--first-frame", required=True)
    seedance_create.add_argument("--last-frame")
    seedance_create.add_argument("--prompt")
    seedance_create.add_argument("--model", choices=["standard", "fast", "mini"])
    seedance_create.add_argument("--resolution", choices=["480p", "720p", "1080p", "4k"])
    seedance_create.add_argument("--ratio", choices=["adaptive", "16:9", "1:1", "4:3"])
    seedance_create.add_argument("--duration", type=int, choices=CLI_VIDEO_DURATIONS)
    seedance_create.add_argument("--audio", action="store_true")
    seedance_create.add_argument("--return-last-frame", action="store_true")
    seedance_create.add_argument("--priority", type=int)
    seedance_create.add_argument("--expires-after", type=int)

    seedance_list = seedance_subparsers.add_parser("list")
    seedance_list.add_argument("--status")

    for command in ("summary", "wait", "cancel", "handoff", "ui-open"):
        command_parser = seedance_subparsers.add_parser(command)
        command_parser.add_argument("--task", required=True)
        if command == "wait":
            command_parser.add_argument("--timeout", type=float, default=60)
        if command == "handoff":
            command_parser.add_argument("--role", required=True)
            command_parser.add_argument("--action", required=True)

    seedance_cache = seedance_subparsers.add_parser("cache")
    seedance_cache_subparsers = seedance_cache.add_subparsers(dest="seedance_cache_command", required=True)
    seedance_cache_subparsers.add_parser("status")
    seedance_cache_clean = seedance_cache_subparsers.add_parser("clean")
    seedance_cache_clean.add_argument("--older-than-days", type=int)

    return parser


def _credit_quote_spec(args: argparse.Namespace) -> dict[str, Any]:
    spec: dict[str, Any] = {"kind": args.kind, "model": args.model}
    if args.kind == "image":
        if not args.resolution:
            raise ValueError("图片报价需要分辨率")
        spec["size"] = args.resolution
        spec["count"] = args.count
        return spec
    if not args.resolution:
        raise ValueError("视频报价需要分辨率")
    if args.duration is None:
        raise ValueError("视频报价需要时长")
    if not args.ratio:
        raise ValueError("视频报价需要画面比例")
    if not hasattr(args, "generate_audio"):
        raise ValueError("视频报价需要生成音频开关")
    spec["resolution"] = args.resolution
    spec["duration"] = args.duration
    spec["ratio"] = args.ratio
    spec["generate_audio"] = args.generate_audio
    return spec


def _batch_trim(service: AgentWorkflowService, args: argparse.Namespace) -> dict[str, Any]:
    reference = args.reference_frame or args.reference_seed
    if not reference:
        if args.strength is not None or args.skip or args.preview:
            return error_response("batch-trim", "INPUT_INVALID", "Specify --reference-frame or --reference-seed")
        if args.list_references:
            return service.selection_operation("batch.references", {"project_ids": args.projects})
        return service.batch_trim(project_ids=args.projects, mode=args.mode)

    calibration = {
        "reference": {
            "kind": "frame" if args.reference_frame else "seed",
            "projectId": reference[0],
            "key": reference[1],
        },
        "strength": 1 if args.strength is None else args.strength,
        "skipped": args.skip or [],
    }
    if not args.preview:
        return service.batch_trim(project_ids=args.projects, mode=args.mode, calibration=calibration)

    response = service.selection_operation(
        "batch.preview", {"project_ids": args.projects, "calibration": calibration, "preview": args.preview}
    )
    if response["ok"]:
        try:
            directory = Path(tempfile.mkdtemp(prefix="gam-color-preview-"))
            for label in ("original", "adjusted"):
                path = directory / f"{label}.png"
                path.write_bytes(base64.b64decode(response["data"][label].split(",", 1)[1], validate=True))
                response["data"][label] = str(path)
        except (OSError, ValueError, KeyError, IndexError) as error:
            return error_response("batch.preview", "PREVIEW_FAILED", str(error))
    return response


def run(args: argparse.Namespace) -> dict[str, Any]:
    service = AgentWorkflowService()
    try:
        if args.command == "doctor":
            return service.doctor()

        if args.command == "model":
            if args.model_command == "status":
                return service.model_status(load_local=args.load_local)
            return service.model_operation("model.prepare", {"source": args.source} if args.source else {})

        if args.command == "project":
            if args.project_command == "list":
                return service.list_projects()
            if args.project_command == "create":
                return service.create_project(
                    role=args.role,
                    action=args.action,
                    video_path=args.video,
                    frame_interval=args.frame_interval,
                )
            if args.project_command == "summary":
                return service.project_summary(args.project)

        if args.command == "step":
            if args.step_command == "status":
                return service.step_operation("step.status", {"task_id": args.task_id})
            if args.step_command in {"get", "set", "execute"}:
                try:
                    patch = _parse_params(args.param)
                except ParamParseError as error:
                    return error_response("step.set", "INPUT_INVALID", str(error))
                operation = "step.run" if args.step_command == "execute" else "step." + args.step_command
                return service.step_operation(
                    operation, {"project_id": args.project, "step": args.step, "patch": patch}, args.request_id
                )
            if args.step_command == "explain":
                return service.explain(step=args.step, parameter=args.param)
            if args.step_command == "run":
                try:
                    params = _parse_params(args.param)
                except ParamParseError as exc:
                    return error_response(
                        operation="step.run",
                        code=AgentErrorCode.CONFIG_INVALID,
                        message=str(exc),
                        details={"param": exc.raw_param},
                    )
                if service.ui_client.status().get("connected"):
                    return service.step_operation(
                        "step.run", {"project_id": args.project, "step": args.step, "patch": params}
                    )
                return service.run_step(project_id=args.project, step=args.step, params=params)

        if args.command == "roles":
            return service.selection_operation("roles.list", {})
        if args.command == "animations":
            return service.selection_operation("animations.list", {"role": args.role})
        if args.command == "batch-trim":
            return _batch_trim(service, args)

        if args.command == "ui":
            if args.ui_command == "navigate":
                return service.ui_navigate(args.target, args.project, args.step, args.id, args.request_id)
            if args.ui_command == "request":
                return service.ui_client.request_status(args.request_id)
            if args.ui_command == "status":
                return service.ui_status()
            if args.ui_command == "open":
                return service.ui_open(project_id=args.project, step=args.step)

        if args.command == "artifacts":
            if args.artifact_command == "read":
                return service.artifact_operation("artifacts.read", {"path": args.path})
            return service.artifact_operation(
                "artifacts.list",
                {
                    "project_id": args.project,
                    "role": args.role,
                    "step": args.step,
                    "task_id": args.task_id,
                    "source": args.source,
                    "type": args.type,
                    "limit": args.limit,
                    "offset": args.offset,
                },
            )

        if args.command == "draft":
            if args.draft_command == "restore":
                return service.reuse_draft(args.kind, local_id=args.id)
            if args.draft_command == "reuse":
                return service.reuse_draft(args.kind, path=args.path, field=args.field)
            patch = None
            if args.draft_command == "patch":
                try:
                    patch = _parse_draft_patch(args)
                except ValueError as error:
                    return error_response("draft.patch", "INPUT_INVALID", str(error))
            return service.draft_operation(args.kind, patch, args.request_id)

        if args.command == "credit" and args.credit_command == "account":
            return service.credit_account()
        if args.command == "credit" and args.credit_command == "concurrency":
            return service.credit_concurrency()
        if args.command == "credit" and args.credit_command == "quote":
            try:
                spec = _credit_quote_spec(args)
            except ValueError as error:
                return error_response("credit.quote", "INPUT_INVALID", str(error))
            return service.credit_quote(spec)

        if args.command == "generation" and args.generation_command == "permission":
            return service.generation_permission()
        if args.command == "layer" and args.layer_command == "split":
            return service.layer_split(args.image, args.out, args.prompt, args.request_id)
        if args.command == "layer" and args.layer_command == "restore":
            return service.layer_restore(args.image, args.layers, args.out, args.box_only, args.request_id)
        if args.command == "seedream" and args.seedream_command == "resize":
            return service.seedream_resize(
                {
                    "local_id": args.id,
                    "attempt_index": args.attempt_index,
                    "top": args.top,
                    "bottom": args.bottom,
                    "target_height": args.target_height,
                    "bottom_distance": args.bottom_distance,
                },
                args.request_id,
            )
        if args.command in {"generation", "seedream"}:
            try:
                request = json.loads(Path(args.request_json).read_text(encoding="utf-8"))
                if not isinstance(request, dict):
                    raise ValueError("Request must be an object")
            except (OSError, ValueError):
                return error_response(
                    "generation.submit", "INPUT_INVALID", "Provide a readable JSON object request file"
                )
            kind = args.generation_command if args.command == "generation" else "image"
            return service.generation_submit(kind, request, args.request_id, getattr(args, "expected_source", None))

        if args.command == "seedance":
            if args.seedance_command == "create":
                return service.seedance_create(
                    first_frame=args.first_frame,
                    last_frame=args.last_frame,
                    prompt=args.prompt,
                    model=args.model,
                    resolution=args.resolution,
                    ratio=args.ratio,
                    duration=args.duration,
                    audio=args.audio,
                    return_last_frame=args.return_last_frame,
                    priority=args.priority,
                    expires_after=args.expires_after,
                )
            if args.seedance_command == "list":
                return service.seedance_list(args.status)
            if args.seedance_command == "summary":
                return service.seedance_summary(args.task)
            if args.seedance_command == "wait":
                return service.seedance_wait(args.task, args.timeout)
            if args.seedance_command == "cancel":
                return service.seedance_cancel(args.task)
            if args.seedance_command == "handoff":
                return service.seedance_handoff(args.task, args.role, args.action)
            if args.seedance_command == "ui-open":
                return service.seedance_ui_open(args.task)
            if args.seedance_command == "cache":
                if args.seedance_cache_command == "status":
                    return service.seedance_cache_status()
                if args.seedance_cache_command == "clean":
                    return service.seedance_cache_clean(args.older_than_days)

        raise ValueError(f"Unsupported command: {args.command}")
    finally:
        service.close()


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    with redirect_stdout(sys.stderr):
        payload = run(args)
    return _print_json(payload)


def installed_main(argv: list[str] | None = None) -> int:
    """Run the installed CLI against the stable per-user GAM data root."""
    from src.utils.agent_launcher import register_packaged_agent_launcher

    os.environ.setdefault("GAM_DATA_MODE", "installed")
    register_packaged_agent_launcher()
    return main(argv)


if __name__ == "__main__":
    raise SystemExit(main())
