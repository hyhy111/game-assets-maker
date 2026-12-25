"""Exercise local candidate edits, receipts and video handoff without submitting a job."""

from pathlib import Path
from types import SimpleNamespace

import pytest
from PIL import Image

from backend.agent_control.operations import AgentOperations
from backend.image_layout import edit_source_path, layout_path, read_generation_layout
from backend.main import API
from backend.seedance.models import SeedanceRequest
from backend.seedance.repository import TaskRepository
from backend.seedream.models import SeedreamRequest
from backend.seedream.repository import BatchRepository


@pytest.fixture
def candidate(tmp_path, monkeypatch):
    root = tmp_path / "用户 目录" / ".gam"
    monkeypatch.setenv("GAM_DATA_MODE", "installed")
    monkeypatch.setenv("GAM_DATA_ROOT", str(root))
    monkeypatch.setenv("GAM_CONFIG", str(root / "config.json"))
    api = API()
    repository = BatchRepository(api.storage_locations.ai_pic_cache_root)
    batch = repository.create_batch(SeedreamRequest(count=2))
    path = repository.resolve_asset(batch.local_id, "images/1.png")
    image = Image.new("RGB", (640, 400), "white")
    image.paste("red", (270, 40, 370, 360))
    image.save(path)

    def complete(record):
        record.attempts[1].local_path = "images/1.png"
        record.attempts[1].status = "succeeded"

    repository.update(batch.local_id, complete)
    payload = {
        "local_id": batch.local_id,
        "attempt_index": 1,
        "top": 40,
        "bottom": 360,
        "target_height": 240,
        "bottom_distance": 20,
    }
    request = {"request_id": "resize-1", "operation": "seedream.resize", "payload": payload}
    return api, path, request


def test_agent_resize_saved_candidate_reopens_and_becomes_video_input(candidate):
    api, path, request = candidate
    original = path.read_bytes()
    local_id = request["payload"]["local_id"]
    old_url = api.seedream_get_batch(local_id)["batch"]["attempts"][1]["image_url"]
    window = SimpleNamespace(evaluate_js=lambda script: operations.acknowledge("resize-1", {"ok": True}))
    operations = AgentOperations(window, api)
    result = operations.execute(request)
    assert result["ok"], result
    assert result["data"]["persisted"] and result["data"]["ui_sync"] == "applied"
    saved = result["data"]["result"]
    assert Path(saved["first_frame"]) == path
    assert saved["generation_layout"]["character_height_ratio"] == 0.6
    assert saved["generation_layout"]["bottom_margin_ratio"] == 0.05
    assert path.with_name("1.original.png").read_bytes() == original
    with Image.open(path) as resized, Image.open(edit_source_path(path)) as unscaled:
        assert resized.size == unscaled.size == (640, 400)
        assert resized.getpixel((320, 60)) == (255, 255, 255)
        assert unscaled.getpixel((320, 60)) == (255, 0, 0)
        assert resized.getpixel((320, 370)) == (255, 0, 0)

    reopened = API().seedream_get_batch(local_id)["batch"]["attempts"][1]
    assert reopened["generation_layout"] == saved["generation_layout"]
    assert reopened["image_url"] != old_url
    assert reopened["absolute_path"] == saved["first_frame"]
    tasks = TaskRepository(api.storage_locations.ai_video_cache_root)
    task = tasks.create_draft(SeedanceRequest(first_frame=Path(saved["first_frame"])))
    first = tasks.resolve_asset(task.local_id, task.input_paths["first_frame"])
    assert first.read_bytes() == path.read_bytes()
    assert read_generation_layout(first, width=640, height=400) == saved["generation_layout"]
    assert edit_source_path(first).read_bytes() == edit_source_path(path).read_bytes()
    assert operations.execute(request) == result
    retry = operations.execute({**request, "request_id": "another"})
    assert retry["error"]["code"] == "IMAGE_ALREADY_EDITED"
    assert api.seedream_restore_character(local_id, 1)["success"]
    assert path.read_bytes() == original
    assert not edit_source_path(path).exists() and not layout_path(path).exists()
    assert first.read_bytes() != original


@pytest.mark.parametrize("change", [{"top": True}, {"top": -1}, {"target_height": 320}, {"path": "elsewhere"}])
def test_invalid_agent_resize_leaves_candidate_unchanged(candidate, change):
    api, path, request = candidate
    original = path.read_bytes()
    request["payload"].update(change)
    result = AgentOperations(SimpleNamespace(), api).execute(request)
    assert result["error"]["code"] == "INPUT_INVALID"
    assert path.read_bytes() == original
    assert not path.with_name("1.original.png").exists()
    assert not edit_source_path(path).exists() and not layout_path(path).exists()


def test_existing_manual_edit_is_preserved(candidate):
    api, path, request = candidate
    original = path.read_bytes()
    manual = edit_source_path(path)
    Image.new("RGB", (640, 400), "blue").save(manual)
    before = manual.read_bytes()
    result = AgentOperations(SimpleNamespace(), api).execute(request)
    assert result["error"]["code"] == "IMAGE_ALREADY_EDITED"
    assert path.read_bytes() == original and manual.read_bytes() == before


def test_failed_image_replace_does_not_mark_candidate_as_edited(candidate, monkeypatch):
    import os

    api, path, request = candidate
    original = path.read_bytes()
    replace = os.replace

    def lock_image(src, dest):
        if dest == path:
            raise PermissionError("file is open")
        return replace(src, dest)

    monkeypatch.setattr(os, "replace", lock_image)
    result = AgentOperations(SimpleNamespace(), api).execute(request)
    assert not result["ok"]
    assert path.read_bytes() == original
    assert not edit_source_path(path).exists() and not layout_path(path).exists()
    assert not list(path.parent.glob("*.tmp"))
