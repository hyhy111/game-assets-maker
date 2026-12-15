"""CLI `layer split`: permission gate, payload validation, and routing."""

import pytest

from src.agent_tools.schemas import success_response
from src.cli.agent import _build_parser, run


@pytest.fixture
def config_path(monkeypatch, tmp_path):
    monkeypatch.setenv("GAM_CONFIG", str(tmp_path / "config.json"))
    monkeypatch.setenv("GAM_DATA_ROOT", str(tmp_path))
    monkeypatch.setenv("GAM_DATA_MODE", "installed")
    return tmp_path / "config.json"


def _server(api=None):
    from backend.agent_control.server import AgentControlServer

    return AgentControlServer(None, api=api, port=0)


def test_layer_split_requires_cli_generation_permission(config_path):
    server = _server()
    result = server.operations.execute(
        {
            "request_id": "split-1",
            "operation": "layer.split",
            "payload": {"image_path": "/tmp/a.png", "out_dir": "/tmp/out"},
        }
    )
    assert result["error"]["code"] == "CLI_GENERATION_DISABLED"


def test_layer_split_validates_payload(config_path):
    from src.utils.app_config import save_app_config

    save_app_config({"cli_generation_enabled": True})
    server = _server()
    result = server.operations.execute(
        {"request_id": "split-2", "operation": "layer.split", "payload": {"image_path": 1}}
    )
    assert result["error"]["code"] == "INPUT_INVALID"


def test_layer_split_success_receipt(config_path):
    from src.utils.app_config import save_app_config

    save_app_config({"cli_generation_enabled": True})

    class FakeAPI:
        def seedream_split_layers(self, payload):
            return {
                "success": True,
                "summary": {
                    "usage": {"input_images": 1, "generated_images": 2},
                    "layers": [
                        {"file": "layer-00.png", "size": "1365x768", "pixels": 1365 * 768},
                        {"file": "layer-01.png", "size": "948x1106", "pixels": 948 * 1106},
                    ],
                },
                "billing": {"source": "api-key", "settled_credits": 90, "charged_credits": 0},
            }

    server = _server(api=FakeAPI())
    result = server.operations.execute(
        {
            "request_id": "split-3",
            "operation": "layer.split",
            "payload": {"image_path": "/tmp/a.png", "out_dir": "/tmp/out", "prompt": "拆出角色层"},
        }
    )
    assert result["ok"] is True
    assert result["data"]["summary"]["usage"]["generated_images"] == 2
    assert result["data"]["summary"]["layers"][1]["pixels"] == 948 * 1106
    assert result["data"]["billing"]["settled_credits"] == 90


def test_layer_split_backend_error_is_stable(config_path):
    from src.utils.app_config import save_app_config

    save_app_config({"cli_generation_enabled": True})

    class FakeAPI:
        def seedream_split_layers(self, payload):
            return {"success": False, "error": {"code": "PLATFORM_SPLIT_UNAVAILABLE", "message": "平台拆层暂未开放"}}

    server = _server(api=FakeAPI())
    result = server.operations.execute(
        {
            "request_id": "split-4",
            "operation": "layer.split",
            "payload": {"image_path": "/tmp/a.png", "out_dir": "/tmp/out"},
        }
    )
    assert result["ok"] is False
    assert result["error"]["code"] == "PLATFORM_SPLIT_UNAVAILABLE"


def test_generation_submit_still_validates_after_chain_edit(config_path):
    # Regression: the layer.split branch must not reroute generation.submit
    # into navigation-target validation.
    from src.utils.app_config import save_app_config

    save_app_config({"cli_generation_enabled": True})
    server = _server()
    result = server.operations.execute(
        {"request_id": "gen-1", "operation": "generation.submit", "payload": {"kind": "image"}}
    )
    assert result["error"]["code"] == "INPUT_INVALID"
    assert "navigation" not in result["error"]["message"].lower()


class _FakeService:
    calls = []

    def __init__(self):
        pass

    def layer_split(self, image_path, out_dir, prompt, request_id=None):
        _FakeService.calls.append((image_path, out_dir, prompt, request_id))
        return success_response("layer.split", {"usage": {"generated_images": 2}})

    def close(self):
        pass


def test_cli_layer_split_routes_to_service(monkeypatch):
    _FakeService.calls = []
    monkeypatch.setattr("src.cli.agent.AgentWorkflowService", _FakeService)
    args = _build_parser().parse_args(
        ["layer", "split", "--image", "frame.png", "--out", "split/", "--prompt", "拆出角色层", "--request-id", "r1"]
    )
    payload = run(args)
    assert payload["ok"] is True
    assert _FakeService.calls == [("frame.png", "split/", "拆出角色层", "r1")]
