"""Project-level AI layer batches preserve raw output and publish complete results."""

import base64
import hashlib
import io
from pathlib import Path

import pytest
from PIL import Image

from backend.api.frame_visibility import restore_hidden_frames, set_frame_hidden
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
        assert processed["data"]["billing"]["settled_credits"] == 60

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


def _start_batch(api, project, frames):
    request = {"project_path": str(project), "frame_paths": list(map(str, frames)), "prompt": "original"}
    started = api.begin_layer_batch(request)
    assert started["success"], started
    return {"project_path": str(project), "batch_id": started["data"]["batch_id"], "box_only": True}


@pytest.fixture
def retry_project(config_path, tmp_path):
    project = tmp_path / "角色 A" / "跑步"
    frames = _frames(project, 3)
    api = SeedreamAPI(client_factory=FakeProjectSplitClient)
    batch = _start_batch(api, project, frames)
    for frame in frames:
        assert api.process_layer_frame(dict(batch, image_path=str(frame)))["success"]
    base = api.publish_layer_batch(batch)["data"]
    request = {
        "project_path": str(project),
        "base_result_id": base["result_id"],
        "frame_paths": [str(frames[1])],
        "prompt": "original",
    }
    return frames, base, request


@pytest.mark.parametrize("hide_first", [False, True])
def test_retry_frame_only_submits_target_and_preserves_restorable_history(retry_project, hide_first):
    frames, base, request = retry_project
    project = Path(request["project_path"])
    if hide_first:
        set_frame_hidden(project, frames[0].name, True)
    original = Path(base["path"])
    raw = original.parent / "batches" / base["batch_id"]
    before = _raw_hashes(original), _raw_hashes(raw)
    calls = []

    class NewCutout(FakeProjectSplitClient):
        def generate_image(self, payload):
            calls.append(base64.b64decode(payload["image"].split(",", 1)[1]))
            result = super().generate_image(payload)
            result["data"][1]["b64_json"] = _png("RGBA", (20, 20), (0, 0, 255, 128))
            return result

    api = SeedreamAPI(client_factory=NewCutout)
    started = api.begin_layer_batch(request)
    assert started["success"], started
    batch = {"project_path": request["project_path"], "batch_id": started["data"]["batch_id"], "box_only": True}
    (pending,) = api.list_layer_results(batch)["data"]["pending_batches"]
    assert pending["remaining"] == [frames[1].name]
    assert pending["completed_count"] == 0 and pending["retry_frame"] == frames[1].name
    assert not api.process_layer_frame(dict(batch, image_path=str(frames[0])))["success"]
    assert api.process_layer_frame(dict(batch, image_path=str(frames[1])))["success"]
    updated = api.publish_layer_batch(batch)["data"]
    assert updated["result_id"] != base["result_id"]
    assert updated["source_matches"] and updated["frames"] == base["frames"]
    assert (_raw_hashes(original), _raw_hashes(raw)) == before
    if hide_first:
        restore_hidden_frames(project)
        assert all(item["source_matches"] for item in api.list_layer_results(batch)["data"]["results"])
    assert not api.begin_layer_batch(request)["success"]
    restored = api.restore_layer_result(dict(batch, result_id=updated["result_id"]))["data"]
    assert restored["source_matches"]
    changed = []
    for frame in frames:
        output = (Path(updated["path"]) / frame.name).read_bytes()
        if output != (original / frame.name).read_bytes():
            changed.append(frame)
        assert (Path(restored["path"]) / frame.name).read_bytes() == output
    assert changed == [frames[1]]
    assert calls == [frames[1].read_bytes()]


def test_retry_frame_rejects_multiple_hidden_or_stale_inputs(retry_project):
    frames, _, request = retry_project
    api = SeedreamAPI(client_factory=FakeProjectSplitClient)
    assert not api.begin_layer_batch(dict(request, frame_paths=list(map(str, frames))))["success"]
    assert not api.begin_layer_batch(dict(request, base_result_id="result-999"))["success"]
    project = Path(request["project_path"])
    set_frame_hidden(project, frames[1].name, True)
    assert not api.begin_layer_batch(request)["success"]
    restore_hidden_frames(project)
    Image.new("RGB", (40, 40), "white").save(frames[0])
    assert not api.begin_layer_batch(request)["success"]
    assert not api.list_layer_results(request)["data"]["pending_batches"]


def test_retry_prepares_all_reused_files_before_accepting_a_paid_request(retry_project, monkeypatch):
    frames, base, request = retry_project
    api = SeedreamAPI(client_factory=FakeProjectSplitClient)
    original = Path(base["path"])
    report = original / "layers" / frames[-1].stem / "report.json"
    saved = report.read_bytes()
    report.unlink()
    assert not api.begin_layer_batch(request)["success"]
    assert not api.list_layer_results(request)["data"]["pending_batches"]
    assert not list((original.parent / ".staging").iterdir())

    def no_links(*args):
        raise OSError("Hard links are unavailable")

    report.write_bytes(saved)
    monkeypatch.setattr(Path, "hardlink_to", no_links)
    started = api.begin_layer_batch(request)["data"]
    staged = original.parent / ".staging" / started["batch_id"] / frames[0].name
    assert staged.read_bytes() == (original / frames[0].name).read_bytes()
    assert not staged.samefile(original / frames[0].name)


def test_failed_retry_frame_preserves_selection_and_previous_result(retry_project, monkeypatch):
    frames, base, request = retry_project
    config = Path(request["project_path"]) / "cache" / "steps_config.json"
    original = Path(base["path"])
    before = config.read_bytes(), _raw_hashes(original)
    api = SeedreamAPI(client_factory=FakeProjectSplitClient)
    started = api.begin_layer_batch(request)
    assert started["success"], started
    batch = {"project_path": request["project_path"], "batch_id": started["data"]["batch_id"]}
    monkeypatch.setattr(FakeProjectSplitClient, "fail_on", {frames[1].read_bytes()})
    assert not api.process_layer_frame(dict(batch, image_path=str(frames[1])))["success"]
    assert not api.publish_layer_batch(batch)["success"]
    assert (config.read_bytes(), _raw_hashes(original)) == before
    (only,) = api.list_layer_results(batch)["data"]["results"]
    assert only["result_id"] == base["result_id"] and only["source_matches"]


def test_resume_rejected_frame_after_restart_without_resubmitting_completed(config_path, tmp_path):
    from backend.seedream.client import ArkAPIError

    calls = []

    class RateLimited(FakeProjectSplitClient):
        def generate_image(self, payload):
            calls.append(base64.b64decode(payload["image"].split(",", 1)[1]))
            if len(calls) == 2:
                raise ArkAPIError(429, "RateLimit", "try later")
            return super().generate_image(payload)

    project = tmp_path / "project"
    frames = _frames(project, 3)
    api = SeedreamAPI(client_factory=RateLimited)
    batch = _start_batch(api, project, frames)
    assert api.process_layer_frame(dict(batch, image_path=str(frames[0])))["success"]
    assert not api.process_layer_frame(dict(batch, image_path=str(frames[1])))["success"]
    assert not api.publish_layer_batch(batch)["success"]
    api = SeedreamAPI(client_factory=RateLimited)
    (pending,) = api.list_layer_results(batch)["data"]["pending_batches"]
    assert pending["remaining"] == [frame.name for frame in frames[1:]]
    assert pending["prompt"] == "original"
    assert pending["unknown_frame"] is None
    assert not api.process_layer_frame(dict(batch, image_path=str(frames[0])))["success"]
    for frame in frames[1:]:
        assert api.process_layer_frame(dict(batch, image_path=str(frame)))["success"]
    assert calls == [frames[i].read_bytes() for i in (0, 1, 1, 2)]
    assert api.list_layer_results(batch)["data"]["pending_batches"][0]["remaining"] == []
    assert api.publish_layer_batch(batch)["success"]
    assert not api.list_layer_results(batch)["data"]["pending_batches"]


def test_resume_after_restore_failure_is_local(config_path, tmp_path, monkeypatch):
    project = tmp_path / "project"
    frames = _frames(project, 1)
    api = SeedreamAPI(client_factory=FakeProjectSplitClient)
    batch = _start_batch(api, project, frames)
    request = dict(batch, image_path=str(frames[0]))

    def fail(source, raw, out, **kwargs):
        out.mkdir(parents=True)
        raise OSError("disk full")

    with monkeypatch.context() as patch:
        patch.setattr("backend.seedream.project_layers.restore_layers", fail)
        assert not api.process_layer_frame(request)["success"]
    (pending,) = api.list_layer_results(batch)["data"]["pending_batches"]
    assert pending["local_frames"] == [frames[0].name]
    raw = project / "output/02_layers/batches" / batch["batch_id"]
    before = _raw_hashes(raw)
    monkeypatch.setattr(api, "_require_api_key", lambda: pytest.fail("unexpected paid request"))
    result = api.process_layer_frame(dict(request, local_only=True))
    assert result["success"], result
    assert result["data"]["billing"]["settled_credits"] == 0
    assert _raw_hashes(raw) == before
    assert api.publish_layer_batch(batch)["success"]


def test_unknown_submission_never_retried(config_path, tmp_path):
    from backend.seedream.client import SubmissionUnknownError

    calls = []

    class Unknown(FakeProjectSplitClient):
        def generate_image(self, payload):
            calls.append(payload)
            raise SubmissionUnknownError("timeout")

    project = tmp_path / "project"
    frames = _frames(project)
    api = SeedreamAPI(client_factory=Unknown)
    batch = _start_batch(api, project, frames)
    request = dict(batch, image_path=str(frames[0]))
    assert not api.process_layer_frame(request)["success"]
    api = SeedreamAPI(client_factory=Unknown)
    (pending,) = api.list_layer_results(batch)["data"]["pending_batches"]
    assert pending["unknown_frame"] == frames[0].name
    assert pending["created_at"]
    assert not api.process_layer_frame(request)["success"]
    assert len(calls) == 1


def test_incomplete_or_changed_sources_cannot_publish(config_path, tmp_path):
    project = tmp_path / "project"
    frames = _frames(project)
    api = SeedreamAPI(client_factory=FakeProjectSplitClient)
    assert not api.begin_layer_batch(
        {"project_path": str(project), "frame_paths": [str(frames[0])], "prompt": "split"}
    )["success"]
    batch = _start_batch(api, project, frames)
    for frame in frames:
        assert api.process_layer_frame(dict(batch, image_path=str(frame)))["success"]
    Image.new("RGB", (40, 40), "white").save(frames[0])
    assert not api.list_layer_results(batch)["data"]["pending_batches"]
    assert not api.publish_layer_batch(batch)["success"]


def test_resume_checks_already_processed_inputs_before_spending(config_path, tmp_path, monkeypatch):
    project = tmp_path / "project"
    frames = _frames(project)
    api = SeedreamAPI(client_factory=FakeProjectSplitClient)
    batch = _start_batch(api, project, frames)
    assert api.process_layer_frame(dict(batch, image_path=str(frames[0])))["success"]
    Image.new("RGB", (40, 40), "white").save(frames[0])
    monkeypatch.setattr(api, "_require_api_key", lambda: pytest.fail("unexpected paid request"))
    assert not api.process_layer_frame(dict(batch, image_path=str(frames[1]), resume=True))["success"]


def test_order_case_and_unicode_paths(config_path, tmp_path):
    project = tmp_path / "角色 A" / "受伤 1"
    frames = _frames(project)
    api = SeedreamAPI(client_factory=FakeProjectSplitClient)
    batch = _start_batch(api, project, reversed(frames))
    for frame in frames:
        assert api.process_layer_frame(dict(batch, image_path=str(frame)))["success"]
    assert api.publish_layer_batch(batch)["data"]["source_matches"]
    upper = frames[0].with_name("frame_A.png")
    lower = frames[0].with_name("frame_a.png")
    upper.write_bytes(frames[0].read_bytes())
    lower.write_bytes(frames[0].read_bytes())
    assert not api.begin_layer_batch(
        {"project_path": str(project), "prompt": "test", "frame_paths": list(map(str, [*frames, upper, lower]))}
    )["success"]


def test_layer_names_calibration_and_missing_reports(config_path, tmp_path):
    project = tmp_path / "project"
    api = SeedreamAPI(client_factory=FakeProjectSplitClient)
    frames = _frames(project, 4)
    batch = _start_batch(api, project, frames)
    for frame in frames:
        assert api.process_layer_frame(dict(batch, image_path=str(frame)))["success"]
    result = api.publish_layer_batch(batch)["data"]
    request = dict(batch, result_id=result["result_id"])
    directory = Path(result["path"])
    config = project / "cache/steps_config.json"
    before = config.read_bytes(), _raw_hashes(directory)
    assert api.rename_layer_result(dict(request, name="  版本 一  "))["success"]
    reopened = SeedreamAPI(client_factory=FakeProjectSplitClient)
    assert reopened.list_layer_results(batch)["data"]["results"][0]["name"] == "版本 一"
    assert not reopened.rename_layer_result(dict(request, name="x" * 61))["success"]
    assert (config.read_bytes(), _raw_hashes(directory)) == before
    reports = [directory / "layers" / frame.stem / "report.json" for frame in frames]
    reports[1].write_text('{"layers":[{"status":"unsafe_shift"}]}')
    reports[2].write_text('{"layers":[{}]}')
    reports[3].unlink()
    assert list(reopened.layer_calibration(request)["data"].values()) == [
        "box_only",
        "unsafe_shift",
        "unknown",
        "unknown",
    ]
    assert reopened.rename_layer_result(dict(request, name=""))["success"]
    assert reopened.list_layer_results(batch)["data"]["results"][0]["name"] == ""
