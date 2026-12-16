"""Project-level AI layer batches preserve raw output and publish complete results."""

import base64
import hashlib
import io
from pathlib import Path

import pytest
from PIL import Image

from backend.api.seedream_api import SeedreamAPI
from src.utils.app_config import save_app_config


@pytest.fixture
def config_path(monkeypatch, tmp_path):
    monkeypatch.setenv("GAM_CONFIG", str(tmp_path / "config.json"))
    monkeypatch.setenv("GAM_DATA_ROOT", str(tmp_path))
    monkeypatch.setenv("GAM_DATA_MODE", "installed")
    save_app_config({"seedance": {"api_key": "secret-key"}})
    return tmp_path / "config.json"


def _png(mode, size, color):
    buffer = io.BytesIO()
    Image.new(mode, size, color).save(buffer, "PNG")
    return base64.b64encode(buffer.getvalue()).decode()


class FakeProjectSplitClient:
    fail_on = set()

    def __init__(self, api_key):
        self.api_key = api_key

    def generate_image(self, payload):
        source = base64.b64decode(payload["image"].split(",", 1)[1])
        if source in self.fail_on:
            raise RuntimeError("controlled split failure")
        return {
            "data": [
                {"b64_json": _png("RGB", (40, 40), "white"), "size": "40x40", "z_index": 0},
                {
                    "b64_json": _png("RGBA", (20, 20), (255, 0, 0, 128)),
                    "size": "20x20",
                    "z_index": 1,
                    "bounding_box": {"normalized": [250, 250, 750, 750]},
                },
            ],
            "usage": {"input_images": 1, "generated_images": 2},
        }


def _frames(project: Path, count=2):
    paths = []
    for index in range(count):
        path = project / "output" / "01_frames" / f"frame_{index:06d}.png"
        path.parent.mkdir(parents=True, exist_ok=True)
        Image.new("RGB", (40, 40), (index * 40, 0, 0)).save(path)
        paths.append(path)
    return paths


def _raw_hashes(batch: Path):
    return {
        str(path.relative_to(batch)): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in batch.rglob("*")
        if path.is_file() and path.name != "manifest.json"
    }


def test_project_layer_batch_publishes_complete_result(config_path, tmp_path):
    project = tmp_path / "project" / "hero" / "idle"
    frames = _frames(project)
    api = SeedreamAPI(client_factory=FakeProjectSplitClient)

    started = api.begin_layer_batch(
        {
            "project_path": str(project),
            "frame_paths": [str(path) for path in frames],
            "prompt": "只拆两层",
        }
    )
    assert started["success"] is True
    batch_id = started["data"]["batch_id"]
    assert batch_id == "batch-001"

    for frame in frames:
        processed = api.process_layer_frame(
            {"project_path": str(project), "batch_id": batch_id, "image_path": str(frame), "box_only": True}
        )
        assert processed["success"] is True, processed
        assert processed["data"]["billing"]["settled_credits"] == 90

    published = api.publish_layer_batch({"project_path": str(project), "batch_id": batch_id})

    assert published["success"] is True, published
    result = published["data"]
    assert result["result_id"] == "result-001"
    assert result["frame_count"] == 2
    result_dir = project / "output" / "02_layers" / "result-001"
    assert sorted(path.name for path in result_dir.glob("frame_*.png")) == [path.name for path in frames]
    assert (result_dir / "result.json").is_file()
    for frame in frames:
        assert (result_dir / "layers" / frame.stem / "layer-01.png").is_file()
        assert (result_dir / "layers" / frame.stem / "report.json").is_file()
    raw_dir = project / "output" / "02_layers" / "batches" / batch_id
    before = _raw_hashes(raw_dir)
    listed = api.list_layer_results({"project_path": str(project)})
    assert [item["result_id"] for item in listed["data"]["results"]] == ["result-001"]
    assert listed["data"]["results"][0]["source_matches"] is True
    assert _raw_hashes(raw_dir) == before
    assert not (project / "output" / "02_no_bg").exists()


def test_failed_batch_preserves_raw_and_never_publishes_partial_result(config_path, tmp_path):
    project = tmp_path / "project" / "hero" / "idle"
    frames = _frames(project)
    api = SeedreamAPI(client_factory=FakeProjectSplitClient)
    started = api.begin_layer_batch(
        {"project_path": str(project), "frame_paths": [str(path) for path in frames], "prompt": "只拆两层"}
    )
    batch_id = started["data"]["batch_id"]
    first = api.process_layer_frame(
        {"project_path": str(project), "batch_id": batch_id, "image_path": str(frames[0]), "box_only": True}
    )
    assert first["success"] is True
    raw_dir = project / "output" / "02_layers" / "batches" / batch_id
    before = _raw_hashes(raw_dir)
    FakeProjectSplitClient.fail_on = {frames[1].read_bytes()}

    failed = api.process_layer_frame({"project_path": str(project), "batch_id": batch_id, "image_path": str(frames[1])})
    incomplete = api.publish_layer_batch({"project_path": str(project), "batch_id": batch_id})
    duplicate = api.process_layer_frame(
        {"project_path": str(project), "batch_id": batch_id, "image_path": str(frames[0])}
    )

    assert failed["success"] is False
    assert incomplete["success"] is False
    assert duplicate["success"] is False
    assert _raw_hashes(raw_dir) == before
    assert not list((project / "output" / "02_layers").glob("result-*"))
    assert api.list_layer_results({"project_path": str(project)})["data"]["results"] == []
    FakeProjectSplitClient.fail_on = set()


def test_successful_batches_increment_results_and_stale_sources_remain_listed(config_path, tmp_path):
    project = tmp_path / "project" / "hero" / "idle"
    frames = _frames(project)
    api = SeedreamAPI(client_factory=FakeProjectSplitClient)

    for expected in ("result-001", "result-002"):
        started = api.begin_layer_batch(
            {"project_path": str(project), "frame_paths": [str(path) for path in frames], "prompt": "只拆两层"}
        )
        batch_id = started["data"]["batch_id"]
        for frame in frames:
            processed = api.process_layer_frame(
                {"project_path": str(project), "batch_id": batch_id, "image_path": str(frame), "box_only": True}
            )
            assert processed["success"] is True
        published = api.publish_layer_batch({"project_path": str(project), "batch_id": batch_id})
        assert published["data"]["result_id"] == expected

    Image.new("RGB", (40, 40), "white").save(frames[0])
    listed = api.list_layer_results({"project_path": str(project)})["data"]["results"]
    assert [item["result_id"] for item in listed] == ["result-001", "result-002"]
    assert [item["source_matches"] for item in listed] == [False, False]
    assert all((project / "output" / "02_layers" / item["result_id"] / "frame_000000.png").is_file() for item in listed)


def test_publish_rolls_back_result_manifest_and_selection_on_late_failure(config_path, tmp_path, monkeypatch):
    project = tmp_path / "project" / "hero" / "idle"
    frames = _frames(project)
    api = SeedreamAPI(client_factory=FakeProjectSplitClient)
    started = api.begin_layer_batch(
        {"project_path": str(project), "frame_paths": [str(path) for path in frames], "prompt": "只拆两层"}
    )
    batch_id = started["data"]["batch_id"]
    for frame in frames:
        processed = api.process_layer_frame(
            {"project_path": str(project), "batch_id": batch_id, "image_path": str(frame), "box_only": True}
        )
        assert processed["success"] is True
    manifest_path = project / "output" / "02_layers" / "batches" / batch_id / "manifest.json"
    before = manifest_path.read_bytes()
    monkeypatch.setattr(
        "backend.seedream.project_layers.activate_layer_result",
        lambda *_args: (_ for _ in ()).throw(OSError("controlled config failure")),
    )

    published = api.publish_layer_batch({"project_path": str(project), "batch_id": batch_id})

    assert published["success"] is False
    assert manifest_path.read_bytes() == before
    assert not list((project / "output" / "02_layers").glob("result-*"))
    assert api.list_layer_results({"project_path": str(project)})["data"]["results"] == []
    assert not (project / "cache" / "steps_config.json").exists()
