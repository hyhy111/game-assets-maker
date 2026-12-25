import json
from unittest.mock import Mock
from uuid import UUID

import pytest

from src.agent_tools.schemas import error_response, success_response
from src.agent_tools.ui_client import AgentUIClient
from src.cli.agent import installed_main

RESIZE = ["seedream", "resize", "--id", "batch-1", "--top", "10", "--bottom", "80"]
RESIZE += ["--target-height", "60", "--bottom-distance", "5"]


@pytest.fixture
def desktop(tmp_path, monkeypatch):
    root = tmp_path / "安装 数据"
    root.mkdir()
    config = root / "config.json"
    config.write_text(json.dumps({"project_dir": "custom projects"}), encoding="utf-8")
    monkeypatch.setenv("GAM_DATA_MODE", "installed")
    monkeypatch.setenv("GAM_DATA_ROOT", str(root))
    monkeypatch.setenv("GAM_CONFIG", str(config))
    operation = Mock()
    monkeypatch.setattr(AgentUIClient, "operation", operation)
    return root, operation


def test_seedream_resize_forwards_only_saved_candidate_and_guides(desktop, capsys):
    root, operation = desktop
    operation.return_value = success_response("seedream.resize", {"persisted": True, "ui_sync": "applied"})
    assert installed_main([*RESIZE, "--attempt-index", "2", "--request-id", "resize-1"]) == 0
    assert json.loads(capsys.readouterr().out) == operation.return_value
    operation.assert_called_once_with(
        {
            "request_id": "resize-1",
            "operation": "seedream.resize",
            "projects_root": str(root.resolve() / "custom projects"),
            "payload": {
                "local_id": "batch-1",
                "attempt_index": 2,
                "top": 10,
                "bottom": 80,
                "target_height": 60,
                "bottom_distance": 5,
            },
        }
    )


def test_seedream_resize_requires_desktop_and_does_not_retry(desktop, capsys):
    _, operation = desktop
    operation.return_value = error_response("seedream.resize", "UI_NOT_RUNNING", "Run GAM")
    assert installed_main(RESIZE) == 1
    assert json.loads(capsys.readouterr().out) == operation.return_value
    operation.assert_called_once()
    request = operation.call_args.args[0]
    assert UUID(request["request_id"]).version == 4
    assert request["payload"]["attempt_index"] == 0


@pytest.mark.parametrize("args", [RESIZE[:-2], [*RESIZE[:-1], "0.5"]])
def test_seedream_resize_requires_integer_pixel_guides(desktop, args):
    _, operation = desktop
    with pytest.raises(SystemExit) as exc:
        installed_main(args)
    assert exc.value.code == 2
    operation.assert_not_called()
