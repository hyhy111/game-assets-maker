"""CLI checks must use the running application's model and CUDA state."""

import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from backend.agent_control import models
from backend.agent_control.operations import AgentOperations
from backend.agent_control.server import AgentControlServer
from backend.api.process_api import ProcessAPI
from src.agent_tools.service import AgentWorkflowService
from src.cli.agent import installed_main
from src.utils.background_models import LITE_MODEL


@pytest.fixture
def desktop(monkeypatch):
    monkeypatch.setattr(models, "sys", SimpleNamespace(platform="win32"))
    api = Mock(
        spec=[
            "get_model_status",
            "preload_model",
            "retry_model",
            "detect_gpu_compatibility",
            "get_gpu_runtime_status",
            "prepare_gpu_runtime",
        ]
    )
    api.get_model_status.return_value = {"model": LITE_MODEL, "phase": "ready"}
    api.detect_gpu_compatibility.return_value = {"state": "compatible"}
    api.get_gpu_runtime_status.return_value = {"phase": "ready", "gpu_ready": True}
    return api


def request(api, operation="model.status", **payload):
    return AgentOperations(None, api).execute({"operation": operation, "request_id": "probe", "payload": payload})


@pytest.mark.parametrize("state", ["driver", "unsupported", "unknown", "no_nvidia"])
def test_incompatible_device_blocks_preparation_even_with_cached_runtime(desktop, state):
    desktop.detect_gpu_compatibility.return_value = {"state": state}
    assert request(desktop)["data"]["ready"] is False
    desktop.get_model_status.return_value["phase"] = "needs_download"
    result = request(desktop, "model.prepare", source="huawei")
    assert result["data"]["device"]["state"] == state
    desktop.retry_model.assert_not_called()
    desktop.prepare_gpu_runtime.assert_not_called()


def test_readiness_requires_initialized_model_and_verified_cuda(desktop):
    assert request(desktop)["data"]["ready"] is True
    desktop.get_gpu_runtime_status.return_value["gpu_ready"] = False
    assert request(desktop)["data"]["ready"] is False
    desktop.get_gpu_runtime_status.return_value = {"phase": "downloading", "gpu_ready": True}
    assert request(desktop)["data"]["ready"] is False
    desktop.get_model_status.return_value["phase"] = "initializing"
    assert request(desktop)["data"]["ready"] is False
    desktop.preload_model.assert_not_called()


@pytest.mark.parametrize("source,weights", [("huawei", "modelscope"), ("pypi", "huggingface")])
def test_prepare_downloads_weights_then_cuda_only_with_explicit_source(desktop, source, weights):
    desktop.get_model_status.return_value["phase"] = "needs_download"
    desktop.get_gpu_runtime_status.return_value = {"phase": "paused", "gpu_ready": False}
    desktop.retry_model.return_value = {"model": LITE_MODEL, "phase": "downloading"}
    desktop.prepare_gpu_runtime.return_value = {"phase": "downloading", "gpu_ready": False}
    assert request(desktop, load_local=True)["data"]["ready"] is False
    assert request(desktop, "model.prepare")["data"]["ready"] is False
    desktop.retry_model.assert_not_called()
    result = request(desktop, "model.prepare", source=source)
    desktop.retry_model.assert_called_once_with(LITE_MODEL, weights)
    assert result["data"]["model"]["phase"] == "downloading"
    desktop.prepare_gpu_runtime.assert_not_called()
    desktop.get_model_status.return_value["phase"] = "ready"
    assert request(desktop, "model.prepare", source=source)["data"]["cuda"]["phase"] == "downloading"
    desktop.prepare_gpu_runtime.assert_called_once_with(LITE_MODEL, source)
    desktop.get_gpu_runtime_status.return_value = {"phase": "ready", "gpu_ready": True}
    assert request(desktop, "model.prepare", source=source)["data"]["ready"] is True
    desktop.prepare_gpu_runtime.assert_called_once()


def test_validation_does_not_allow_downloads_through_status_or_arbitrary_sources(desktop):
    for operation, payload in [
        ("model.status", {"source": "huawei"}),
        ("model.status", {"load_local": 1}),
        ("model.prepare", {"source": "other"}),
        ("model.prepare", {"source": []}),
    ]:
        assert request(desktop, operation, **payload)["error"]["code"] == "INPUT_INVALID"
    desktop.get_model_status.assert_not_called()
    assert request(None)["error"]["code"] == "UI_NOT_RUNNING"


def test_mac_uses_comfy_without_cuda(monkeypatch, desktop):
    monkeypatch.setattr(models, "sys", SimpleNamespace(platform="darwin"))
    desktop.get_model_status.return_value["model"] = "birefnet-comfy"
    result = request(desktop)["data"]
    desktop.get_model_status.assert_called_once_with("birefnet-comfy")
    assert result["ready"] and result["cuda"]["phase"] == "not_applicable"
    assert request(desktop, "model.prepare", source="huawei")["error"]["code"] == "INPUT_INVALID"
    desktop.detect_gpu_compatibility.assert_not_called()
    desktop.get_gpu_runtime_status.assert_not_called()


def test_cli_loads_local_model_through_shared_process_only(tmp_path, monkeypatch, windows_lite_model, capsys):
    root = tmp_path / "安装 data"
    monkeypatch.setenv("GAM_DATA_ROOT", str(root))
    monkeypatch.setattr(models, "sys", SimpleNamespace(platform="win32"))
    monkeypatch.setattr("backend.agent_control.server.DEFAULT_CONTROL_PORT", 0)
    loader = Mock()
    loader.is_available.return_value = True
    loader.recovery_status.return_value = {}
    loader.preferred_source.return_value = None
    api = ProcessAPI(model_loader=loader, projects_root=root / "project")
    api.storage_locations = SimpleNamespace(projects_root=root / "project")
    api.detect_gpu_compatibility = lambda: {"state": "compatible"}
    api.get_gpu_runtime_status = lambda: {"phase": "ready", "gpu_ready": True}
    server = AgentControlServer(None, api=api)
    try:
        server.start()
        capsys.readouterr()
        assert installed_main(["model", "status"]) == 0
        assert json.loads(capsys.readouterr().out)["data"]["model"]["phase"] == "initializing"
        loader.initialize.assert_not_called()
        assert installed_main(["model", "status", "--load-local"]) == 0
        result = json.loads(capsys.readouterr().out)
        assert result["operation"] == "model.status" and result["data"]["ready"]
        assert installed_main(["model", "prepare", "--source", "huawei"]) == 0
        assert json.loads(capsys.readouterr().out)["data"]["ready"]
        loader.initialize.assert_called_once_with(LITE_MODEL)
        loader.download.assert_not_called()
        loader.download_verifiable.assert_not_called()
        service = AgentWorkflowService()
        service.root = tmp_path / "wrong"
        assert service.model_status()["error"]["code"] == "ROOT_MISMATCH"
    finally:
        server.stop()
        api.shutdown()


def test_load_local_wait_is_bounded(tmp_path, monkeypatch):
    service = AgentWorkflowService(tmp_path)
    service.model_operation = Mock(
        return_value={"ok": True, "data": {"model": {"phase": "initializing"}, "ready": False}, "warnings": []}
    )
    monkeypatch.setattr("src.agent_tools.service.time", SimpleNamespace(monotonic=iter([0, 60]).__next__))
    result = service.model_status(load_local=True)
    assert not result["data"]["ready"] and result["warnings"]
    service.model_operation.assert_called_once()
