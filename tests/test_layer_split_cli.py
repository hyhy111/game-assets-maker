"""CLI `layer split`: permission gate, payload validation, and routing."""

import json

import pytest
from PIL import Image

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
                "billing": {"source": "api-key", "settled_credits": 60, "charged_credits": 0},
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
    assert result["data"]["billing"]["settled_credits"] == 60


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

    def layer_restore(self, image_path, layers_dir, out_dir, box_only=False, request_id=None):
        _FakeService.calls.append((image_path, layers_dir, out_dir, box_only, request_id))
        return success_response("layer.restore", {"report_path": "aligned/report.json"})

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


def test_layer_restore_uses_client_without_generation_permission(config_path):
    from src.utils.app_config import save_app_config

    save_app_config({"cli_generation_enabled": False})

    class FakeAPI:
        def seedream_restore_layers(self, payload):
            assert payload == {
                "image_path": "/tmp/frame.png",
                "layers_dir": "/tmp/split",
                "out_dir": "/tmp/aligned",
                "box_only": True,
            }
            return {
                "success": True,
                "data": {
                    "size": [80, 60],
                    "layers": [{"status": "box_only", "file": "layer-01.png", "z_index": 1}],
                    "out_dir": "/tmp/aligned",
                    "report_path": "/tmp/aligned/report.json",
                },
            }

    result = _server(api=FakeAPI()).operations.execute(
        {
            "request_id": "restore-1",
            "operation": "layer.restore",
            "payload": {
                "image_path": "/tmp/frame.png",
                "layers_dir": "/tmp/split",
                "out_dir": "/tmp/aligned",
                "box_only": True,
            },
        }
    )

    assert result["ok"] is True
    assert result["data"]["report_path"] == "/tmp/aligned/report.json"
    assert result["data"]["layers"][0]["status"] == "box_only"


def test_cli_layer_restore_routes_to_service(monkeypatch):
    _FakeService.calls = []
    monkeypatch.setattr("src.cli.agent.AgentWorkflowService", _FakeService)
    args = _build_parser().parse_args(
        [
            "layer",
            "restore",
            "frame.png",
            "--layers",
            "split/",
            "--out",
            "aligned/",
            "--box-only",
            "--request-id",
            "restore-r1",
        ]
    )

    payload = run(args)

    assert payload["ok"] is True
    assert _FakeService.calls == [("frame.png", "split/", "aligned/", True, "restore-r1")]


def test_cli_restore_runs_through_real_control_socket(config_path, tmp_path, monkeypatch):
    from backend.agent_control.server import AgentControlServer
    from backend.api.seedream_api import SeedreamAPI
    from src.agent_tools.service import AgentWorkflowService
    from src.agent_tools.ui_client import AgentUIClient

    source = tmp_path / "frame.png"
    raw = tmp_path / "split"
    out = tmp_path / "aligned"
    Image.new("RGB", (40, 40), "white").save(source)
    raw.mkdir()
    Image.new("RGB", (20, 20), "white").save(raw / "layer-00.png")
    Image.new("RGBA", (20, 20), (255, 0, 0, 128)).save(raw / "layer-01.png")
    (raw / "summary.json").write_text(
        json.dumps(
            {
                "layers": [
                    {"file": "layer-00.png", "size": "20x20", "z_index": 0},
                    {
                        "file": "layer-01.png",
                        "size": "20x20",
                        "z_index": 1,
                        "bounding_box": {"normalized": [0, 0, 1000, 1000]},
                    },
                ]
            }
        ),
        encoding="utf-8",
    )
    service = AgentWorkflowService(root=tmp_path, ui_client=AgentUIClient(port=0))
    api = SeedreamAPI()
    service.ui_client.port = None

    class FakeAPI:
        storage_locations = service._storage_locations

        @staticmethod
        def seedream_restore_layers(payload):
            return api.restore_layers(payload)

    server = AgentControlServer(None, api=FakeAPI(), port=0)
    try:
        server.start()
        service.ui_client.port = server.port
        monkeypatch.setattr("src.cli.agent.AgentWorkflowService", lambda: service)
        args = _build_parser().parse_args(
            [
                "layer",
                "restore",
                str(source),
                "--layers",
                str(raw),
                "--out",
                str(out),
                "--box-only",
            ]
        )
        receipt = run(args)
    finally:
        server.stop()

    assert receipt["ok"] is True
    assert receipt["data"]["report_path"] == str(out / "report.json")
    assert (out / "foreground.png").is_file()
    assert (out / "report.json").is_file()
