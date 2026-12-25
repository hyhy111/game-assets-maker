"""Single-frame platform AI layer split adapter (reuses unmodified restore/save pipeline).

Unlike the custom API-key path (which sends base64 images straight to Ark), the
platform path uploads the frame as an owned asset, submits one server-priced
layer-split job per frame with a stable idempotency key, downloads each layer's
direct URL, and writes the exact `layer-XX.png` + `summary.json` format consumed
by `restore_layers`. No pixel-based credit formula is used here: settlement is
always the server-returned `quote`.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import tempfile
import time
import urllib.error
from collections.abc import Callable
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

from backend.platform.client import PlatformClient, PlatformError, new_idem_key
from backend.platform.downloads import UrllibFallbackTransport
from backend.seedream.layers import LayerImage, LayerSplitResult, save_split_result
from backend.seedream.project_layers import LayerProjectStore, _exclusive_batch, _now, _write_json
from backend.seedream.restore import restore_layers

_DEFAULT_MAX_ATTEMPTS = 3
_TRANSIENT_STATUS = {502, 503, 504}
# Mirrors project_layers.process_frame: clear ambiguity only when the platform rejected
# the call before creating (or charging for) a job.
_DEFINITIVE_HTTP_STATUS = {400, 401, 402, 403, 404, 413, 422, 429}


class PlatformLayerSplitError(ValueError):
    """Platform layer split did not produce usable layers (message is user-facing)."""


def _is_transient(error: Exception) -> bool:
    if isinstance(error, (TimeoutError, ConnectionError, urllib.error.URLError)):
        return True
    return isinstance(error, PlatformError) and error.status in _TRANSIENT_STATUS


def _error_text(error: Any) -> str:
    if isinstance(error, dict):
        msg = error.get("message") or error.get("msg")
        return str(msg) if msg else ""
    return str(error) if error else ""


def _build_layer_items(entries: list[Any], download_transport: Any) -> list[LayerImage]:
    parsed: list[tuple[int, int, dict[str, Any]]] = []
    for pos, entry in enumerate(entries):
        if not isinstance(entry, dict):
            raise PlatformLayerSplitError(f"平台拆层第 {pos} 个图层结构无效")
        url = entry.get("url")
        if not isinstance(url, str) or not url.strip():
            raise PlatformLayerSplitError("平台拆层图层缺少有效 URL（链接可能已过期）")
        raw_z = entry.get("zIndex")
        z_index = int(raw_z) if isinstance(raw_z, (int, float)) or (isinstance(raw_z, str) and raw_z.isdigit()) else pos
        parsed.append((z_index, pos, entry))

    parsed.sort(key=lambda item: (item[0], item[1]))
    downloader = download_transport or UrllibFallbackTransport()
    items: list[LayerImage] = []
    for index, (z_index, _, entry) in enumerate(parsed):
        size = entry.get("size")
        width = height = 0
        size_str = size if isinstance(size, str) else ""
        if "x" in size_str:
            try:
                width, height = (int(part) for part in size_str.split("x"))
            except ValueError:
                width = height = 0
        try:
            data = downloader.download(entry["url"])
        except Exception as error:
            raise PlatformLayerSplitError(
                f"平台拆层图层下载失败（直链可能已过期，请用原任务幂等重试或重新发起）：{error}"
            ) from error
        if not data:
            raise PlatformLayerSplitError("平台拆层图层下载为空（直链可能已过期）")
        if width <= 0 or height <= 0:
            import io

            from PIL import Image

            with Image.open(io.BytesIO(data)) as img:
                width, height = img.size
            size_str = f"{width}x{height}"
        box = entry.get("boundingBox")
        items.append(
            LayerImage(
                index=index,
                size=size_str,
                width=width,
                height=height,
                pixels=width * height,
                data=data,
                z_index=z_index,
                bounding_box=box if isinstance(box, dict) else None,
            )
        )
    return items


def platform_split_frame(
    platform_client: PlatformClient,
    image_path: str | Path,
    *,
    model: str,
    size: str,
    prompt: str,
    out_dir: str | Path,
    idem_key: str | None = None,
    download_transport: Any = None,
    max_attempts: int = _DEFAULT_MAX_ATTEMPTS,
    sleep: Callable[[float], None] | None = None,
) -> dict[str, Any]:
    """Split one frame via the platform and persist layers into `out_dir`.

    One `idemKey` is generated for the whole task and reused across every retry
    of network timeout / gateway 5xx / `SUBMITTING` replay, so retries never
    create a second job or a second credit hold on the platform.
    """
    model = str(model or "").strip()
    size = str(size or "").strip()
    prompt = str(prompt or "").strip()
    if not model or not size or not prompt:
        raise ValueError("Platform layer split requires model, size and prompt")
    source = Path(image_path)
    if not source.is_file():
        raise ValueError("Frame image is required")

    asset = platform_client.upload_asset(source)
    asset_id = asset.get("assetId")
    if not isinstance(asset_id, str) or not asset_id:
        raise PlatformLayerSplitError("上传拆层素材失败：平台未返回 assetId")

    key = idem_key or new_idem_key()
    payload = {
        "idemKey": key,
        "model": model,
        "prompt": prompt,
        "size": size,
        "image": asset_id,
    }
    attempts = max(1, int(max_attempts))
    nap = sleep if sleep is not None else time.sleep
    result: dict[str, Any] | None = None
    last_error: Exception | None = None

    for attempt in range(1, attempts + 1):
        try:
            result = platform_client.split_layer(payload)
        except Exception as error:
            if not _is_transient(error):
                raise
            last_error = error
            result = None
            if attempt >= attempts:
                break
            nap(min(2.0, float(attempt)))
            continue

        status = str(result.get("status") or "")
        if status == "SUBMITTING" and attempt < attempts:
            # 服务端同步接口返回 SUBMITTING 或网关重放时，按原幂等键回放查询同一任务。
            nap(min(2.0, float(attempt)))
            continue
        break

    if result is None:
        raise PlatformLayerSplitError(
            "平台拆层请求超时或网络中断，多次重试仍未确认结果。本地超时/停止等待不等于平台已退款，"
            f"请勿重复新建任务；可稍后重试同一帧（将复用幂等键避免重复扣费）。详情：{last_error}"
        )

    status = str(result.get("status") or "")
    if status != "SUCCEEDED":
        detail = _error_text(result.get("error")) or f"状态 {status or '未知'}"
        suffix = (
            "（结果未知，平台可能仍保持冻结或人工处理中，请勿视为已退款）" if status == "SUBMISSION_UNKNOWN" else ""
        )
        raise PlatformLayerSplitError(f"平台拆层未完成（{status or 'FAILED'}）：{detail}{suffix}")

    entries = result.get("layers")
    if not isinstance(entries, list) or not entries:
        raise PlatformLayerSplitError(
            "平台拆层任务已返回 SUCCEEDED，但图层链接为空或已过期（上游直链有时效，本任务计费状态请以后台记录为准）；"
            "如需重试请先确认该任务状态"
        )

    items = _build_layer_items(entries, download_transport)
    split_result = LayerSplitResult(
        usage={"input_images": 1, "generated_images": len(items)},
        layers=items,
    )
    summary = save_split_result(split_result, out_dir)
    z_indexes = [row["z_index"] for row in summary.get("layers", [])]
    if z_indexes != [0, 1]:
        raise PlatformLayerSplitError(f"平台拆层产出的图层 z_index 必须为 [0,1]，实际为 {z_indexes}")

    return {
        "summary": summary,
        "quote": int(result.get("quote") or 0),
        "job_id": str(result.get("jobId") or ""),
    }


def _is_definitive_rejection(error: Exception) -> bool:
    if isinstance(error, PlatformError):
        return error.status in _DEFINITIVE_HTTP_STATUS
    if isinstance(error, PlatformLayerSplitError):
        message = str(error)
        # Server FAILED / REJECTED jobs refund the hold before returning this status.
        return (
            "平台拆层未完成（FAILED）" in message or "平台拆层未完成（REJECTED）" in message
        ) and "结果未知" not in message
    return False


def platform_process_frame(
    store: LayerProjectStore,
    batch_id: str,
    source: Path,
    platform_client: PlatformClient,
    *,
    model: str,
    size: str,
    box_only: bool = False,
    local_only: bool = False,
    resume: bool = False,
    download_transport: Any = None,
    max_attempts: int = _DEFAULT_MAX_ATTEMPTS,
    sleep: Callable[[float], None] | None = None,
) -> dict[str, Any]:
    """Platform counterpart of `LayerProjectStore.process_frame` (method itself untouched).

    Mirrors `process_frame` ordering, `pending_request` and `_exclusive_batch`
    semantics via the store's own unmodified helpers so custom-key and platform
    batches share the same in-process lock and resume rules.

    Raw layers are staged in a temp folder inside the batch directory and only
    moved into `frame_raw` after every layer has downloaded and validated, so a
    failed/cancelled task never leaves a half-written immutable `frame_raw`.
    `pending_request` is kept set on ambiguous outcomes (timeout, SUBMISSION_UNKNOWN,
    expired download URL) so blind retries cannot double-charge; clearing it on
    definitive rejections or after durable local output follows upstream semantics.
    """
    return _platform_process_frame_locked(
        store,
        batch_id,
        Path(source),
        platform_client,
        model=model,
        size=size,
        box_only=box_only,
        local_only=local_only,
        resume=resume,
        download_transport=download_transport,
        max_attempts=max_attempts,
        sleep=sleep,
    )


@_exclusive_batch
def _platform_process_frame_locked(
    self: LayerProjectStore,
    batch_id: str,
    source: Path,
    platform_client: PlatformClient,
    *,
    model: str,
    size: str,
    box_only: bool = False,
    local_only: bool = False,
    resume: bool = False,
    download_transport: Any = None,
    max_attempts: int = _DEFAULT_MAX_ATTEMPTS,
    sleep: Callable[[float], None] | None = None,
) -> dict[str, Any]:
    raw, manifest = self._batch(batch_id)
    if manifest["status"] != "in_progress":
        raise ValueError("Layer batch is not accepting frames")
    if resume or "retry_frame" in manifest:
        self._check_batch_source(manifest)
    pending = self._pending_batch(raw, manifest)
    if pending["unknown_frame"]:
        raise ValueError("Previous submission outcome unknown. Check usage before starting a new batch.")
    if not pending["remaining"] or source.name != pending["remaining"][0]:
        raise ValueError("Expected the next unfinished frame")
    if source.resolve() != (self.project / "output" / "01_frames" / source.name).resolve():
        raise ValueError("Source frame does not belong to this project")
    record = next(frame for frame in manifest["frames"] if frame["name"] == source.name)
    image = source.read_bytes()
    digest = hashlib.sha256(image).hexdigest()
    if digest != record["sha256"]:
        raise ValueError("Source frame changed after the batch started")
    frame_raw = raw / source.stem
    settled = 0
    if source.name in pending["local_frames"]:
        summary = json.loads((frame_raw / "summary.json").read_text(encoding="utf-8"))
    else:
        if local_only:
            raise ValueError("Saved layers unavailable")
        # Upgrade legacy batches only after ruling out unknown submissions and local restores.
        if "batch_uuid" not in manifest:
            manifest["batch_uuid"] = uuid4().hex
        batch_uuid = UUID(str(manifest["batch_uuid"])).hex
        # Batch directory names repeat across projects. Persist the UUID before any network call.
        idem_key = "gam-" + hashlib.sha256(f"{batch_uuid}:{source.name}".encode()).hexdigest()[:32]
        manifest["pending_request"] = source.name
        _write_json(raw / "manifest.json", manifest)
        temp_dir = Path(tempfile.mkdtemp(prefix=f".{source.stem}-split-", dir=raw))
        try:
            split_out = platform_split_frame(
                platform_client,
                source,
                model=model,
                size=size,
                prompt=manifest["prompt"],
                out_dir=temp_dir,
                idem_key=idem_key,
                download_transport=download_transport,
                max_attempts=max_attempts,
                sleep=sleep,
            )
            shutil.copy2(source, temp_dir / "source.png")
            _write_json(
                temp_dir / "request.json",
                {"input_sha256": digest, "created_at": _now(), "model": model, "size": size},
            )
            temp_dir.rename(frame_raw)
        except BaseException as error:
            shutil.rmtree(temp_dir, ignore_errors=True)
            if _is_definitive_rejection(error):
                manifest["pending_request"] = None
                _write_json(raw / "manifest.json", manifest)
            raise
        summary = split_out["summary"]
        settled = split_out["quote"]

    stage = self.staging / batch_id
    restored = stage / "layers" / source.stem
    if restored.exists():
        shutil.rmtree(restored)
    report = restore_layers(frame_raw / "source.png", frame_raw, restored, refine=not box_only)
    shutil.copy2(restored / "foreground.png", stage / source.name)
    if source.name not in manifest["completed_frames"]:
        manifest["completed_frames"].append(source.name)
    manifest["pending_request"] = None
    _write_json(raw / "manifest.json", manifest)
    return {
        "summary": summary,
        "report": report,
        "billing": {"source": "platform", "settled_credits": settled, "charged_credits": settled},
    }
