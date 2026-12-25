"""Check the checked-out GAM Skills against this client without dispatching any commands."""

import argparse
import re
import shlex
from pathlib import Path

import pytest

from backend.agent_control.drafts import CLI_VIDEO_DURATIONS
from backend.agent_control.steps import EXTRA_FIELDS, FIELDS, merge_params
from backend.agent_control.trim import calibration_options
from backend.api.platform_api import CreditQuoteInputError, credit_quote_request
from backend.api.process_api import ProcessAPI
from backend.seedance.models import MODEL_CAPABILITIES as VIDEO_MODELS
from backend.seedream.models import MODEL_CAPABILITIES as IMAGE_MODELS
from backend.seedream.models import SEEDREAM_55
from src.cli.agent import _DRAFT_FIELDS, _build_parser, _credit_quote_spec, _parse_draft_patch

SKILLS = Path(__file__).resolve().parents[1] / ".agents" / "skills"
if not (SKILLS / "AGENTS.md").is_file():
    pytest.skip("GAM Skills submodule is not initialized", allow_module_level=True)

CLI = SKILLS / "gam-cli"
REFERENCE = (CLI / "references/cli.md").read_text(encoding="utf-8")


def subcommand(parser, *names):
    for name in names:
        commands = next(action for action in parser._actions if isinstance(action, argparse._SubParsersAction))
        parser = commands.choices[name]
    return parser


def test_draft_fields_and_flags_match_mapping():
    table = (CLI / "references/ui-field-names.md").read_text(encoding="utf-8")
    patch = subcommand(_build_parser(), "draft", "patch")
    for kind, title in (("image", "图片生成"), ("video", "视频生成")):
        section = table.split(f"## {title}\n")[1].split("\n## ")[0]
        rows = [line.split("|") for line in section.splitlines() if line.startswith("| `")]
        assert sorted(row[1].strip(" `") for row in rows) == sorted(_DRAFT_FIELDS[kind])
        for row in rows:
            field = row[1].strip(" `")
            destinations = {field, "prompt_file"} if field == "prompt" else {field}
            flags = {flag for action in patch._actions if action.dest in destinations for flag in action.option_strings}
            assert set(re.findall(r"`(--[\w-]+)`", row[2])) == flags, (kind, field)

    # Skills may also document Seedream 5.5, which is selectable only in development builds.
    documented_images = set(re.findall(r"图片模型 `([^`]+)`", table))
    assert IMAGE_MODELS.keys() - {SEEDREAM_55} <= documented_images <= IMAGE_MODELS.keys()
    assert set(re.findall(r"视频模型 `([^`]+)`", table)) == VIDEO_MODELS.keys()


def test_generation_and_calibration_limits():
    parser = _build_parser()
    flags = subcommand(parser, "draft", "patch")._option_string_actions
    durations = "、".join(map(str, CLI_VIDEO_DURATIONS))
    assert f"`duration` 仅接受整数 {durations}，" in REFERENCE
    assert f"`duration` 只能配置为 {durations} 秒" in (CLI / "SKILL.md").read_text(encoding="utf-8")
    assert tuple(flags["--duration"].choices) == CLI_VIDEO_DURATIONS
    counts = list(flags["--count"].choices)
    assert counts == list(range(min(counts), max(counts) + 1))
    assert f"`--count`（{min(counts)} 到 {max(counts)}）" in REFERENCE
    for count in range(min(counts) - 1, max(counts) + 2):
        spec = {"kind": "image", "model": "pro", "size": "2K", "count": count}
        if count in counts:
            assert credit_quote_request(spec)[2] == count
        else:
            with pytest.raises(CreditQuoteInputError):
                credit_quote_request(spec)

    assert "`--strength` 大于 0 且不超过 1，默认 1" in REFERENCE
    assert calibration_options(["Idle"], {})["strength"] == 1
    for strength in (0.01, 1):
        assert calibration_options(["Idle"], {"strength": strength})["strength"] == strength
    for strength in (0, 1.01):
        with pytest.raises(ValueError):
            calibration_options(["Idle"], {"strength": strength})


def check_step_setting(step, key, default, limits):
    saved = {**ProcessAPI.DEFAULT_STEP_PARAMS[step]}
    if step == 3:
        saved["enabled"] = True
    if key == "fps":
        label = "1" if step == 1 else "2／3"
        assert f"步骤 {label} 为 {saved[key]}" in default
    elif key not in {"model", "enabled", "defringe_enabled"}:
        value = saved[key]
        expected = ("开启" if value else "关闭") if type(value) is bool else str(value)
        assert default == expected, key

    rule = FIELDS[step].get(key)
    if rule is bool or key == "defringe_enabled":
        assert limits.startswith("开启／关闭"), key
    elif rule and rule[1] is not None:
        assert limits.split("，")[0].split()[0] == f"{rule[0]}–{rule[1]}", key
    elif step == 1 and rule:
        assert limits.startswith({1: "正整数", 0: "非负整数", -1: "-1 为视频末尾"}[rule[0]]), key
    elif key != "model":
        bounds = re.search(r"(\d+)–(\d+)", limits)
        assert bounds, key
        low, high = map(int, bounds.groups())
        assert low <= high
        for value in (low, high):
            assert merge_params(saved, step, {key: value})[key] == value
        for value in (low - 1, high + 1):
            with pytest.raises(ValueError):
                merge_params(saved, step, {key: value})


def test_processing_parameter_table():
    manual = (SKILLS / "gam-guide/references/manual.md").read_text(encoding="utf-8")
    table = manual.split("## 三步处理参数\n")[1].split("\n## ")[0]
    seen = set()
    for line in table.splitlines():
        if not line.startswith("| ") or "`" not in line:
            continue
        step_label, _, key, default, limits, _ = [cell.strip() for cell in line.split("|")[1:-1]]
        key = key.strip("`")
        for step in FIELDS if step_label == "各步" else [int(step_label)]:
            assert key in FIELDS[step] or key in EXTRA_FIELDS[step] or key == "fps", line
            assert (step, key) not in seen
            seen.add((step, key))
            check_step_setting(step, key, default, limits)
    for step, fields in FIELDS.items():
        assert {(step, key) for key in fields.keys() | {"fps"}} <= seen
    assert {
        (2, "model"),
        (2, "defringe_enabled"),
        (2, "defringe_amount"),
        (2, "defringe_px"),
        (3, "edge_shrink_px"),
        (3, "edge_feather_px"),
    } <= seen


def test_cli_examples_parse_without_execution():
    parser = _build_parser()
    paths = [
        CLI / "references/cli.md",
        SKILLS / "gam-color-calibration/SKILL.md",
        SKILLS / "gam-layer-decomposition/SKILL.md",
    ]
    for path in paths:
        text = path.read_text(encoding="utf-8")
        commands = re.findall(r"^gam-agent (.+)$", text, re.MULTILINE)
        assert commands, path
        if path == paths[0]:
            commands.extend(re.findall(r"`gam-agent ([^`\n]+)`", text))
            commands.extend("credit quote " + spec for spec in re.findall(r"`(--kind \w+ --model [^`]+)`", text))
        for command in commands:
            if command in {"credit quote", "layer split", "draft patch --help"}:
                subcommand(parser, *command.removesuffix(" --help").split())
                continue
            for kind in ("image", "video") if "image|video" in command else ("",):
                argv = shlex.split(command.replace("image|video", kind))
                try:
                    args = parser.parse_args(argv)
                except SystemExit:
                    pytest.fail(f"{path}: {command}")
                if argv[:2] == ["credit", "quote"]:
                    credit_quote_request(_credit_quote_spec(args))
                if args.command == "batch-trim" and args.strength is not None:
                    calibration_options(args.projects, {"strength": args.strength, "skipped": args.skip or []})
                if argv[:2] == ["draft", "patch"]:
                    patch = _parse_draft_patch(args)
                    assert {"model", "resolution", "ratio"} <= patch.keys()
                    if args.kind == "video":
                        assert patch["duration"] == 4 and patch["generate_audio"] is True
