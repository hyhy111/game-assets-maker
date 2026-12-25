"""Inspect and prepare the desktop application's shared BiRefNet and CUDA state."""

import sys
from pathlib import Path

from src.agent_tools.schemas import error_response, success_response
from src.utils.background_models import LITE_MODEL
from src.utils.data_paths import data_root

_MODEL_SOURCES = {"huawei": "modelscope", "pypi": "huggingface"}


def model_operation(api, operation: str, payload: dict, requested_root: str | None) -> dict:
    if api is None:
        return error_response(operation, "UI_NOT_RUNNING", "Desktop application is not ready")
    if requested_root is not None and Path(str(requested_root)).resolve() != data_root().resolve():
        return error_response(operation, "ROOT_MISMATCH", "CLI data root differs from the running application")
    if sys.platform not in {"win32", "darwin"}:
        return error_response(operation, "UNSUPPORTED_PLATFORM", "BiRefNet requires Windows or macOS")
    source = payload.get("source")
    if operation == "model.status":
        if payload.keys() - {"load_local"} or type(payload.get("load_local", False)) is not bool:
            return error_response(operation, "INPUT_INVALID", "Status accepts only a boolean load_local")
    elif payload.keys() - {"source"} or (
        "source" in payload and (not isinstance(source, str) or source not in _MODEL_SOURCES or sys.platform != "win32")
    ):
        return error_response(operation, "INPUT_INVALID", "Use huawei or pypi to prepare CUDA on Windows")

    prepare = operation == "model.prepare" or payload.get("load_local", False)
    try:
        return success_response(operation, _model_state(api, prepare, source))
    except (ValueError, OSError, RuntimeError) as error:
        return error_response(operation, "MODEL_STATE_UNAVAILABLE", str(error))


def _model_state(api, prepare: bool, source: str | None) -> dict:
    windows = sys.platform == "win32"
    name = LITE_MODEL if windows else "birefnet-comfy"
    model = api.get_model_status(name)
    device = api.detect_gpu_compatibility() if windows else {"state": "not_applicable"}
    cuda = api.get_gpu_runtime_status() if windows else {"phase": "not_applicable", "gpu_ready": False}
    compatible = device["state"] == "compatible"

    # One asynchronous stage per request. Never acquire weights or wheels during a status check.
    if prepare and (source is None or compatible):
        if model["phase"] == "initializing":
            model = api.preload_model(name)
        elif source and model["phase"] in {"needs_download", "paused", "failed"}:
            model = api.retry_model(name, _MODEL_SOURCES[source])
        elif source and model["phase"] == "ready" and cuda["phase"] in {"needs_download", "paused", "failed"}:
            cuda = api.prepare_gpu_runtime(name, source)
            device = cuda.get("device", device)

    ready = model["phase"] == "ready" and (
        not windows or (device["state"] == "compatible" and cuda["phase"] == "ready" and cuda.get("gpu_ready") is True)
    )
    return {"platform": sys.platform, "model": model, "device": device, "cuda": cuda, "ready": ready}
