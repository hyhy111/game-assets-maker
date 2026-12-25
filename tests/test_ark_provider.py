"""Exercise the desktop bridge and direct Ark clients without network calls."""

import json

import pytest
from PIL import Image

from backend.api.seedance_api import SeedanceAPI
from backend.api.seedream_api import SeedreamAPI
from backend.seedance import client as video
from backend.seedream import client as image
from src.utils.app_config import load_app_config, public_app_config, save_app_config

CN = "https://ark.cn-beijing.volces.com/api/v3"
AP = "https://ark.ap-southeast.bytepluses.com/api/v3"


@pytest.fixture
def calls(monkeypatch):
    requests = []

    def request(self, method, url, headers, body, timeout):
        requests.append((method, url, headers["Authorization"], json.loads(body) if body else {}))
        if url.endswith("/images/generations"):
            return image.HttpResponse(200, {}, b'{"data":[{"b64_json":"YQ==","size":"64x64"}]}')
        return video.HttpResponse(200, {}, b'{"id":"test-id","status":"queued","items":[]}')

    monkeypatch.setattr(video.UrllibTransport, "request", request)
    monkeypatch.setattr(image.UrllibTransport, "request", request)
    return requests


def test_connection_checks_only_the_chosen_provider_without_saving(calls):
    api = SeedanceAPI()
    assert "api_key_provider" not in api.get_settings()
    api.save_settings({"api_key": "existing-cn"})
    saved = load_app_config()
    assert api.get_settings()["api_key_provider"] == "volcengine"
    assert api.test_connection(None, "byteplus")["error"]["code"] == "API_KEY_NOT_CONFIGURED"
    assert not api.test_connection("draft", "https://example.org")["success"]
    assert not api.save_settings({"api_key_provider": "unknown", "api_key": "draft"})["success"]
    assert api.test_connection(" draft ", "byteplus")["success"]
    assert api.test_connection()["success"]
    assert calls == [
        ("GET", AP + "/contents/generations/tasks?page_size=1", "Bearer draft", {}),
        ("GET", CN + "/contents/generations/tasks?page_size=1", "Bearer existing-cn", {}),
    ]
    assert load_app_config() == saved


def test_switch_and_clear_preserve_separate_keys_and_redact_both(calls):
    api = SeedanceAPI()
    save_app_config({"seedance": {"api_key": "existing-cn"}})
    result = api.save_settings({"api_key_provider": "byteplus", "api_key": "new-ap"})
    assert result["settings"]["api_key_configured"]
    assert result["settings"]["configured_providers"] == ["volcengine", "byteplus"]
    for data in (
        result,
        public_app_config(load_app_config()),
        api._decorate_task({"request": {"text": "existing-cn new-ap"}}),
        SeedreamAPI()._decorate_batch({"request": {"text": "existing-cn new-ap"}}),
    ):
        assert "existing-cn" not in json.dumps(data)
        assert "new-ap" not in json.dumps(data)
        assert "byteplus_api_key" not in json.dumps(data)

    assert api.save_settings({"api_key": " "})["settings"]["api_key_configured"]
    assert api.test_connection()["success"]
    assert calls[-1][2] == "Bearer new-ap"
    assert not api.save_settings({"api_key": None})["settings"]["api_key_configured"]
    assert api.test_connection()["error"]["code"] == "API_KEY_NOT_CONFIGURED"
    assert api.save_settings({"api_key_provider": "volcengine"})["settings"]["api_key_configured"]
    assert api.test_connection()["success"]
    assert calls[-1][2] == "Bearer existing-cn"


def test_desktop_switch_refreshes_both_clients_and_preserves_existing_tasks(isolated_workspace, calls):
    from backend.main import API

    api = API()
    frame = isolated_workspace / "input.png"
    Image.new("RGB", (320, 320)).save(frame)
    try:
        assert api.seedance_save_settings({"api_key": "existing-cn"})["success"]
        images = api._seedream_api._ensure_manager()
        video_task = api._seedance_api.create_task({"first_frame": str(frame)})["task"]
        assert calls[-1][1].startswith(CN)
        snapshot = api.get_config()
        result = api.storage_save_settings({"seedance": {"api_key_provider": "byteplus", "api_key": "new-ap"}})
        assert result == {"success": True, "migration_required": False}
        assert api.save_config(snapshot)
        assert api.seedance_test_connection()["success"]
        assert calls[-1][1:3] == (AP + "/contents/generations/tasks?page_size=1", "Bearer new-ap")
        assert images._client.provider == "byteplus"
        result = api._seedream_api.split_layers({"image_path": str(frame), "out_dir": str(isolated_workspace / "out")})
        assert result["success"], result
        assert calls[-1][1:3] == (AP + "/images/generations", "Bearer new-ap")
        assert calls[-1][3]["model"] == "dola-seedream-5-5-261028"
        assert api._seedance_api.cancel_task(video_task["local_id"])["success"]
        assert calls[-1][:3] == ("DELETE", CN + "/contents/generations/tasks/test-id", "Bearer existing-cn")
        task = api._seedance_api.create_task({"first_frame": str(frame)})["task"]
        assert calls[-1][1:3] == (AP + "/contents/generations/tasks", "Bearer new-ap")
        assert calls[-1][3]["model"] == "dreamina-seedance-2-0-260128"
        assert api.seedance_save_settings({"api_key_provider": "volcengine"})["success"]
        assert images._client.provider == "volcengine"
        saved = api._seedance_api.get_task(task["local_id"])["task"]["request"]
        assert saved["model"] == "standard"
        assert saved["model_id"] == "dreamina-seedance-2-0-260128"
    finally:
        api._seedance_api.shutdown()
        api._seedream_api.shutdown()
