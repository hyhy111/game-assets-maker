"""AI layer results participate in the existing Step 2 and Step 3 workflow."""

import base64
import io
import json

import pytest
from PIL import Image

from backend.api.batch_trim_api import BatchTrimAPI
from backend.api.frame_api import FrameAPI
from backend.api.process_api import ProcessAPI
from backend.api.project_api import ProjectAPI
from backend.api.seedream_api import SeedreamAPI
from backend.core.frame_edit_history import current_frame_edit_generation
from src.utils.app_config import save_app_config

PROJECT_ID = "hero/idle"


def _png(mode, size, color):
    buffer = io.BytesIO()
    Image.new(mode, size, color).save(buffer, "PNG")
    return base64.b64encode(buffer.getvalue()).decode()


class FakeClient:
    def __init__(self, api_key):
        pass

    def generate_image(self, payload):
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


@pytest.fixture
def ai_project(tmp_path, monkeypatch):
    monkeypatch.setenv("GAM_CONFIG", str(tmp_path / "config.json"))
    monkeypatch.setenv("GAM_DATA_ROOT", str(tmp_path))
    monkeypatch.setenv("GAM_DATA_MODE", "installed")
    save_app_config({"seedance": {"api_key": "secret-key"}})
    project = tmp_path / PROJECT_ID
    frames = project / "output" / "01_frames"
    frames.mkdir(parents=True)
    (project / "cache").mkdir()
    Image.new("RGB", (40, 40), "white").save(frames / "frame_000000.png")
    (project / "cache" / "steps_config.json").write_text(
        json.dumps(
            {
                "step1": {"processed": True},
                "step2": {"model": "u2net", "processed": False},
                "step3": {"processed": False},
            }
        ),
        encoding="utf-8",
    )
    return project


def _publish_one_frame(api, project):
    frame = project / "output" / "01_frames" / "frame_000000.png"
    started = api.begin_layer_batch({"project_path": str(project), "frame_paths": [str(frame)], "prompt": "只拆两层"})
    batch_id = started["data"]["batch_id"]
    processed = api.process_layer_frame(
        {"project_path": str(project), "batch_id": batch_id, "image_path": str(frame), "box_only": True}
    )
    assert processed["success"] is True, processed
    published = api.publish_layer_batch({"project_path": str(project), "batch_id": batch_id})
    assert published["success"] is True, published
    return published["data"]


def test_ai_publish_becomes_current_step2_source(ai_project, tmp_path):
    result = _publish_one_frame(SeedreamAPI(client_factory=FakeClient), ai_project)

    params = ProcessAPI(projects_root=tmp_path).get_step_params(PROJECT_ID, 2)
    assert params["model"] == "ai-layer-split"
    assert params["active_layer_result"] == result["result_id"]
    assert params["processed"] is True
    steps = ProjectAPI(projects_root=tmp_path)._get_step_status(ai_project)
    assert steps["2"]["completed"] is True
    assert steps["2"]["count"] == 1
    assert steps["2"]["result_model"] == "ai-layer-split"
    frames = FrameAPI(projects_root=tmp_path).get_frames(PROJECT_ID, 2)
    assert frames["success"] is True
    assert frames["total"] == 1
    assert frames["frames"][0]["path"] == str(
        ai_project / "output" / "02_layers" / result["result_id"] / "frame_000000.png"
    )


def test_step3_copies_selected_ai_result_without_modifying_it(ai_project, tmp_path):
    result = _publish_one_frame(SeedreamAPI(client_factory=FakeClient), ai_project)
    result_dir = ai_project / "output" / "02_layers" / result["result_id"]
    before = (result_dir / "frame_000000.png").read_bytes()
    process = ProcessAPI(projects_root=tmp_path)
    try:
        task_id = process.start_processing(PROJECT_ID, 3, {"enabled": False})
        process.tasks[task_id].future.result(timeout=5)
        assert process.get_task_status(task_id)["status"] == "completed"
        params = process.get_step_params(PROJECT_ID, 3)
    finally:
        process.shutdown()

    output = ai_project / "output" / "03_hole_punched" / "frame_000000.png"
    assert output.is_file()
    assert output.read_bytes() == before
    assert (result_dir / "frame_000000.png").read_bytes() == before
    assert params["source"] == {
        "kind": "ai",
        "result_id": result["result_id"],
        "source_fingerprint": result["source_fingerprint"],
    }
    steps = ProjectAPI(projects_root=tmp_path)._get_step_status(ai_project)
    assert steps["3"]["completed"] is True
    assert steps["3"]["source_matches"] is True


def test_history_selection_and_rerender_preserve_results_after_source_changes(ai_project, tmp_path):
    api = SeedreamAPI(client_factory=FakeClient)
    first = _publish_one_frame(api, ai_project)
    second = _publish_one_frame(api, ai_project)
    first_frame = ai_project / "output" / "02_layers" / first["result_id"] / "frame_000000.png"
    first_bytes = first_frame.read_bytes()

    selected = api.select_layer_result({"project_path": str(ai_project), "result_id": first["result_id"]})
    assert selected["success"] is True, selected
    process = ProcessAPI(projects_root=tmp_path)
    try:
        assert process.get_step_params(PROJECT_ID, 2)["active_layer_result"] == first["result_id"]
    finally:
        process.shutdown()

    Image.new("RGB", (40, 40), "black").save(ai_project / "output" / "01_frames" / "frame_000000.png")
    steps = ProjectAPI(projects_root=tmp_path)._get_step_status(ai_project)
    assert steps["2"]["completed"] is False
    assert steps["2"]["source_matches"] is False
    preview = FrameAPI(projects_root=tmp_path).get_frames(PROJECT_ID, 2)
    assert preview["total"] == 1
    assert preview["frames"][0]["path"] == str(first_frame)

    raw_dir = ai_project / "output" / "02_layers" / "batches" / first["batch_id"]
    raw_before = {str(path.relative_to(raw_dir)): path.read_bytes() for path in raw_dir.rglob("*.png")}
    restored = api.restore_layer_result(
        {"project_path": str(ai_project), "result_id": first["result_id"], "box_only": True}
    )

    assert restored["success"] is True, restored
    assert restored["data"]["result_id"] == "result-003"
    assert restored["data"]["source_matches"] is False
    assert restored["data"]["result_id"] != second["result_id"]
    assert first_frame.read_bytes() == first_bytes
    assert {str(path.relative_to(raw_dir)): path.read_bytes() for path in raw_dir.rglob("*.png")} == raw_before
    assert (ai_project / "output" / "02_layers" / "result-003" / "frame_000000.png").is_file()


def test_first_manual_step3_edit_uses_ai_source_without_modifying_result(ai_project, tmp_path):
    result = _publish_one_frame(SeedreamAPI(client_factory=FakeClient), ai_project)
    result_frame = ai_project / "output" / "02_layers" / result["result_id"] / "frame_000000.png"
    before = result_frame.read_bytes()
    api = FrameAPI(projects_root=tmp_path)
    opened = api.get_editable_frame(PROJECT_ID, "frame_000000.png", step=3)
    edited = Image.new("RGBA", (40, 40), (0, 0, 0, 0))
    buffer = io.BytesIO()
    edited.save(buffer, "PNG")
    data_url = "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode()

    process = ProcessAPI(projects_root=tmp_path)
    try:
        saved = api.save_frame_edit(
            PROJECT_ID,
            "frame_000000.png",
            data_url,
            opened["revision"],
            step=3,
            on_step3_published=lambda: process.record_step3_source(PROJECT_ID),
        )

        assert saved["success"] is True
        assert result_frame.read_bytes() == before
        assert (ai_project / "output" / "03_hole_punched" / "frame_000000.png").is_file()
        with Image.open(ai_project / "output" / "03_hole_punched" / "frame_000000.png") as output:
            assert output.getbbox() is None
        assert process.get_step_params(PROJECT_ID, 3)["source"] == {
            "kind": "ai",
            "result_id": result["result_id"],
            "source_fingerprint": result["source_fingerprint"],
        }
    finally:
        process.shutdown()


def test_ai_result_is_readonly_through_step2_edit_api(ai_project, tmp_path):
    result = _publish_one_frame(SeedreamAPI(client_factory=FakeClient), ai_project)
    result_frame = ai_project / "output" / "02_layers" / result["result_id"] / "frame_000000.png"
    before = result_frame.read_bytes()
    api = FrameAPI(projects_root=tmp_path)
    opened = api.get_editable_frame(PROJECT_ID, "frame_000000.png", step=2)

    with pytest.raises(ValueError, match="AI_LAYER_RESULT_READONLY"):
        api.save_frame_edit(PROJECT_ID, "frame_000000.png", opened["image_data_url"], opened["revision"], step=2)

    assert result_frame.read_bytes() == before


def test_new_ai_source_marks_old_step3_stale_until_successful_replacement(ai_project, tmp_path):
    api = SeedreamAPI(client_factory=FakeClient)
    first = _publish_one_frame(api, ai_project)
    process = ProcessAPI(projects_root=tmp_path)
    try:
        task_id = process.start_processing(PROJECT_ID, 3, {"enabled": False})
        process.tasks[task_id].future.result(timeout=5)
        assert process.get_task_status(task_id)["status"] == "completed"
    finally:
        process.shutdown()
    old_output = ai_project / "output" / "03_hole_punched" / "frame_000000.png"
    assert old_output.is_file()

    second = _publish_one_frame(api, ai_project)

    steps = ProjectAPI(projects_root=tmp_path)._get_step_status(ai_project)
    assert steps["3"]["completed"] is False
    assert steps["3"]["source_matches"] is False
    assert old_output.is_file()
    assert BatchTrimAPI(projects_root=tmp_path)._get_source_dir(PROJECT_ID) == (
        ai_project / "output" / "02_layers" / second["result_id"]
    )
    assert first["result_id"] != second["result_id"]


def test_manual_step3_rolls_back_output_when_source_save_fails(ai_project, tmp_path):
    _publish_one_frame(SeedreamAPI(client_factory=FakeClient), ai_project)
    old_output = ai_project / "output" / "03_hole_punched" / "frame_000000.png"
    old_output.parent.mkdir(parents=True)
    Image.new("RGBA", (40, 40), (0, 0, 255, 255)).save(old_output)
    config_path = ai_project / "cache" / "steps_config.json"
    config = json.loads(config_path.read_text(encoding="utf-8"))
    config["step3"]["source"] = {
        "kind": "ai",
        "result_id": "result-old",
        "source_fingerprint": "old",
    }
    config_path.write_text(json.dumps(config), encoding="utf-8")
    before = old_output.read_bytes()
    generation_before = current_frame_edit_generation(ai_project, 3)
    api = FrameAPI(projects_root=tmp_path)
    opened = api.get_editable_frame(PROJECT_ID, "frame_000000.png", step=3)

    with pytest.raises(OSError, match="controlled source failure"):
        api.save_frame_edit(
            PROJECT_ID,
            "frame_000000.png",
            opened["image_data_url"],
            opened["revision"],
            step=3,
            on_step3_published=lambda: (_ for _ in ()).throw(OSError("controlled source failure")),
        )

    assert old_output.read_bytes() == before
    assert current_frame_edit_generation(ai_project, 3) == generation_before


@pytest.fixture
def processing(tmp_path):
    process = ProcessAPI(projects_root=tmp_path)
    try:
        yield process
    finally:
        process.shutdown()


def _run_post(process, expected="completed"):
    task = process.start_processing(PROJECT_ID, 3, {"enabled": False})
    process.tasks[task].future.result(timeout=5)
    assert process.get_task_status(task)["status"] == expected


def test_ai_only_undo_reset_and_invalid_source(ai_project, processing, tmp_path):
    api = SeedreamAPI(client_factory=FakeClient)
    result = _publish_one_frame(api, ai_project)
    original = ai_project / "output/02_layers" / result["result_id"] / "frame_000000.png"
    before = original.read_bytes()
    _run_post(processing)
    assert api.select_layer_result({"project_path": str(ai_project), "result_id": result["result_id"]})["success"]
    assert processing.get_step_params(PROJECT_ID, 3)["processed"]
    _run_post(processing)
    assert processing.undo_post_processing(PROJECT_ID)
    assert ProjectAPI(projects_root=tmp_path)._get_step_status(ai_project)["3"]["completed"]
    assert processing.reset_post_processing(PROJECT_ID)
    assert BatchTrimAPI(projects_root=tmp_path)._get_source_dir(PROJECT_ID) == original.parent
    assert original.read_bytes() == before
    Image.new("RGB", (40, 40), "blue").save(ai_project / "output/01_frames" / original.name)
    with pytest.raises(ValueError, match="Step 2"):
        processing.reset_post_processing(PROJECT_ID)


@pytest.mark.parametrize("legacy", [False, True])
def test_cross_version_undo_does_not_relabel_old_pixels(ai_project, tmp_path, processing, legacy, monkeypatch):
    api = SeedreamAPI(client_factory=FakeClient)
    local = ai_project / "output/02_no_bg"
    local.mkdir()
    Image.new("RGBA", (40, 40), "green").save(local / "frame_000000.png")
    first = _publish_one_frame(api, ai_project)
    _run_post(processing)
    output = ai_project / "output/03_hole_punched/frame_000000.png"
    red = output.read_bytes()
    original = FakeClient.generate_image

    def blue(self, payload):
        data = original(self, payload)
        data["data"][1]["b64_json"] = _png("RGBA", (20, 20), (0, 0, 255, 128))
        return data

    monkeypatch.setattr(FakeClient, "generate_image", blue)
    second = _publish_one_frame(api, ai_project)
    assert not processing.get_step_params(PROJECT_ID, 3)["processed"]
    _run_post(processing)
    assert red != output.read_bytes()
    config = ai_project / "cache/steps_config.json"
    if legacy:
        data = json.loads(config.read_text())
        data["step3_undo"].pop("source")
        config.write_text(json.dumps(data))
    assert processing.undo_post_processing(PROJECT_ID)
    assert output.read_bytes() == red
    source = json.loads(config.read_text())["step3"].get("source")
    assert source is None if legacy else source["result_id"] == first["result_id"]
    steps = ProjectAPI(projects_root=tmp_path)._get_step_status(ai_project)
    assert not steps["3"]["completed"] and not steps["3"]["source_matches"]
    assert steps["2"]["result_id"] == second["result_id"]
    assert (
        BatchTrimAPI(projects_root=tmp_path)._get_source_dir(PROJECT_ID)
        == output.parent.parent / "02_layers" / second["result_id"]
    )


def test_incomplete_history_preview_only(ai_project, tmp_path, processing):
    api = SeedreamAPI(client_factory=FakeClient)
    folder = ai_project / "output/01_frames"
    for index in (1, 2):
        Image.new("RGB", (40, 40), "white").save(folder / f"frame_{index:06}.png")
    paths = list(folder.glob("*.png"))
    req = {"project_path": str(ai_project)}
    started = api.begin_layer_batch(dict(req, frame_paths=list(map(str, paths)), prompt="test"))
    req["batch_id"] = started["data"]["batch_id"]
    for frame in sorted(paths):
        assert api.process_layer_frame(dict(req, image_path=str(frame), box_only=True))["success"]
    result = api.publish_layer_batch(req)["data"]
    (ai_project / "output/02_layers" / result["result_id"] / paths[0].name).unlink()
    assert not ProjectAPI(projects_root=tmp_path)._get_step_status(ai_project)["2"]["completed"]
    assert FrameAPI(projects_root=tmp_path).get_frames(PROJECT_ID, 2)["total"] == 2
    assert not FrameAPI(projects_root=tmp_path).get_frames(PROJECT_ID, 3)["success"]
    assert not api.list_layer_results(req)["data"]["results"][0]["source_matches"]
    assert BatchTrimAPI(projects_root=tmp_path)._get_source_dir(PROJECT_ID) is None
    with pytest.raises(ValueError, match="FRAME_EDIT_NOT_FOUND"):
        FrameAPI(projects_root=tmp_path).get_editable_frame(PROJECT_ID, paths[1].name, step=3)
    _run_post(processing, "failed")


def test_comparison_lists_last_local_output_separately_without_activating_it(ai_project, processing):
    api = SeedreamAPI(client_factory=FakeClient)
    request = {"project_path": str(ai_project)}
    assert api.list_layer_results(request)["data"]["local_result"] is None
    path = ai_project / "output/02_no_bg"
    path.mkdir()
    for index in (2, 0):
        Image.new("RGBA", (40, 40), "green").save(path / f"frame_{index:06}.png")
    processing.save_step_params(
        PROJECT_ID, 2, {"model": "u2net", "result_model": "birefnet-comfy", "source_fingerprint": "old"}
    )
    local = api.list_layer_results(request)["data"]["local_result"]
    assert local == {
        "result_id": "local",
        "local_model": "birefnet-comfy",
        "frame_count": 2,
        "frames": ["frame_000000.png", "frame_000002.png"],
        "path": str(path),
        "source_fingerprint": "old",
    }
    result = _publish_one_frame(api, ai_project)
    config = ai_project / "cache/steps_config.json"
    before = config.read_bytes()
    data = api.list_layer_results(request)["data"]
    assert data["local_result"] == local
    assert [item["result_id"] for item in data["results"]] == [result["result_id"]]
    assert not api.select_layer_result({**request, "result_id": "local"})["success"]
    assert config.read_bytes() == before


def test_legacy_local_output_not_reused_after_ai_selection(ai_project, tmp_path, processing):
    for folder in ("02_no_bg", "03_hole_punched"):
        path = ai_project / "output" / folder
        path.mkdir()
        Image.new("RGBA", (40, 40), "green").save(path / "frame_000000.png")
    trim = BatchTrimAPI(projects_root=tmp_path)
    assert trim._get_source_dir(PROJECT_ID) == path
    processing.save_step_params(PROJECT_ID, 2, {"model": "birefnet-comfy"})
    projects = ProjectAPI(projects_root=tmp_path)
    assert projects._get_step_status(ai_project)["2"]["result_model"] == "u2net"
    first = _publish_one_frame(SeedreamAPI(client_factory=FakeClient), ai_project)
    assert trim._get_source_dir(PROJECT_ID).name == first["result_id"]
    processing.save_step_params(PROJECT_ID, 2, {"model": "birefnet-comfy"})
    assert projects._get_step_status(ai_project)["2"]["result_model"] == "u2net"


def test_selection_serializes_with_gui_and_preserves_failed_write(ai_project, processing, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor

    api = SeedreamAPI(client_factory=FakeClient)
    first = _publish_one_frame(api, ai_project)
    second = _publish_one_frame(api, ai_project)
    request = {"project_path": str(ai_project), "result_id": first["result_id"]}
    with ThreadPoolExecutor() as pool:
        with processing.parameter_transaction(PROJECT_ID):
            selection = pool.submit(api.select_layer_result, request)
            assert processing.save_step_params(PROJECT_ID, 2, {"fps": 17})
            assert not selection.done()
        assert selection.result(timeout=5)["success"]
    assert processing.get_step_params(PROJECT_ID, 2)["fps"] == 17
    config = ai_project / "cache/steps_config.json"
    before = config.read_bytes()

    def fail(*args, **kwargs):
        raise OSError("full")

    monkeypatch.setattr("backend.core.step_sources.rename_path", fail)
    assert not api.select_layer_result(dict(request, result_id=second["result_id"]))["success"]
    assert config.read_bytes() == before


def test_partial_ai_postprocessing_falls_back_to_original(ai_project, tmp_path, processing):
    result = _publish_one_frame(SeedreamAPI(client_factory=FakeClient), ai_project)
    _run_post(processing)
    output = ai_project / "output/03_hole_punched"
    (output / "frame_000000.png").rename(output / "frame_wrong.png")
    assert not ProjectAPI(projects_root=tmp_path)._get_step_status(ai_project)["3"]["completed"]
    assert BatchTrimAPI(projects_root=tmp_path)._get_source_dir(PROJECT_ID).name == result["result_id"]
    preview = FrameAPI(projects_root=tmp_path).get_frames(PROJECT_ID, 3)
    assert preview["frames"][0]["filename"] == "frame_000000.png"


def test_hide_before_cloud_cutout_skips_payment_preserves_timeline_and_invalidates_on_restore(ai_project, tmp_path):
    api = SeedreamAPI(client_factory=FakeClient)
    frames = FrameAPI(projects_root=tmp_path)
    projects = ProjectAPI(projects_root=tmp_path)
    original = ai_project / "output" / "01_frames" / "frame_000000.png"
    skipped = original.with_name("frame_000001.png")
    skipped.write_bytes(original.read_bytes())
    frames.set_frame_hidden(PROJECT_ID, skipped.name)
    assert frames.get_frames(PROJECT_ID, 1, use_cache=False)["total"] == 2
    assert not api.begin_layer_batch(
        {"project_path": str(ai_project), "frame_paths": [str(original), str(skipped)], "prompt": "cutout"}
    )["success"]
    result = _publish_one_frame(api, ai_project)
    assert result["frame_count"] == 1
    assert not (ai_project / "output" / "02_layers" / "batches" / result["batch_id"] / skipped.stem).exists()
    assert projects._get_step_status(ai_project)["2"]["completed"]
    preview = frames.get_frames(PROJECT_ID, 2)
    assert preview["total"] == 1 and preview["timeline_total"] == 2
    assert preview["hidden_previews"][0]["filename"] == skipped.name
    process = ProcessAPI(projects_root=tmp_path)
    try:
        task_id = process.start_processing(PROJECT_ID, 3, {"enabled": False})
        process.tasks[task_id].future.result(timeout=5)
        assert projects._get_step_status(ai_project)["3"]["completed"]
    finally:
        process.shutdown()
    frames.restore_hidden_frames(PROJECT_ID)
    steps = projects._get_step_status(ai_project)
    assert not steps["2"]["completed"] and not steps["3"]["completed"]
    assert skipped.read_bytes() == original.read_bytes()
    frames.set_frame_hidden(PROJECT_ID, skipped.name)
    assert projects._get_step_status(ai_project)["2"]["completed"]


def test_visibility_change_stops_pending_cloud_requests(ai_project, tmp_path):
    frames = FrameAPI(projects_root=tmp_path)
    api = SeedreamAPI(client_factory=FakeClient)
    frame = ai_project / "output" / "01_frames" / "frame_000000.png"
    started = api.begin_layer_batch({"project_path": str(ai_project), "frame_paths": [str(frame)], "prompt": "cutout"})
    request = {"project_path": str(ai_project), "batch_id": started["data"]["batch_id"], "image_path": str(frame)}
    frames.set_frame_hidden(PROJECT_ID, frame.name)
    assert not api.process_layer_frame(request)["success"]
    assert not api.list_layer_results(request)["data"]["pending_batches"]
    frames.restore_hidden_frames(PROJECT_ID)
    assert api.list_layer_results(request)["data"]["pending_batches"][0]["remaining"] == [frame.name]
