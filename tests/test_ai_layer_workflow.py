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
