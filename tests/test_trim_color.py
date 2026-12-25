import base64
import json
from pathlib import Path

import cv2
import numpy as np
import pytest
from PIL import Image

from backend.api.batch_trim_api import BatchTrimAPI
from backend.core.color_calibration import foreground, image_palette, read_image
from backend.seedance.models import SeedanceRequest
from backend.seedance.repository import TaskRepository


def animation(root, name, color, task=None):
    path = root / "角色 A" / name
    cache = path / "cache"
    cache.mkdir(parents=True)
    video = str(task / "output/video.mp4") if task else "local.mp4"
    (cache / "global_params.json").write_text(json.dumps({"video_path": video}))
    (cache / "steps_config.json").write_text(json.dumps({"hidden_frames": ["hidden.png"]}))
    frames = path / "output/03_hole_punched"
    frames.mkdir(parents=True)
    for i in (1, 2):
        image = Image.new("RGBA", (48, 48))
        image.paste(color, (i, i, 29, 40))
        image.putpixel((12, 12), (*color, 123))
        image.save(frames / f"{i}.png")
    image.save(frames / "hidden.png")
    return f"角色 A/{name}"


def task(cache, name, ext="jpg"):
    folder = cache / "tasks" / name
    (folder / "input").mkdir(parents=True)
    (folder / "output").mkdir()
    (folder / "output/video.mp4").touch()
    relative = "input/first_frame." + ext
    image = Image.new("RGB", (128, 128), (0, 255, 0))
    image.paste((123, 70, 85), (32, 32, 96, 96))
    image.save(folder / relative, quality=95)
    (folder / "task.json").write_text(
        json.dumps({"input_paths": {"first_frame": relative}, "output_paths": {"video": "output/video.mp4"}})
    )
    return folder


@pytest.mark.parametrize("ext", ["png", "jpg", "jpeg", "webp"])
def test_reference_ignores_opaque_solid_background(tmp_path, ext):
    folder = task(tmp_path, "seed", ext)
    path = folder / f"input/first_frame.{ext}"
    image = read_image(path)
    mask = foreground(image)
    assert mask[0, 0, 3] == 0 and mask[64, 64, 3] == 255
    colors = image_palette([path], reference=True)
    assert not np.any(colors[:, 1] > 200)
    assert np.allclose(colors[0, :3], [123, 70, 85], atol=5)
    opaque = cv2.cvtColor(image, cv2.COLOR_BGR2BGRA)
    assert foreground(opaque)[0, 0, 3] == 0
    opaque[0, 0, 3] = 0
    assert foreground(opaque) is opaque


def test_catalog_uses_project_video_deduplicates_and_excludes_hidden(tmp_path):
    cache = tmp_path / "video cache"
    api = BatchTrimAPI(tmp_path, video_cache=cache)
    ids = [animation(tmp_path, i, (50, 60, 70), task(cache, i)) for i in ("idle", "walk")]
    ids.append(animation(tmp_path, "run", (12, 23, 34)))
    catalog = api.colors.references(ids, "http://localhost:9000")
    assert len(catalog["seeds"]) == 1
    seed = catalog["seeds"][0]
    assert seed["actions"] == ["idle", "walk"]
    assert seed["url"].startswith("data:image/png;base64,")
    assert seed["width"] == 128
    frames = catalog["actions"][0]["frames"]
    assert [x["key"] for x in frames] == ["1.png", "2.png"]
    assert "/project-media/%E8%A7%92%E8%89%B2%20A/idle/" in frames[0]["url"]
    options = {"projectIds": ids, "reference": {"kind": "seed", "projectId": ids[0], "key": seed["key"]}}
    assert api.colors.preview(ids[1], "1.png", options)["adjusted"]
    (cache / "tasks/idle/input/first_frame.jpg").unlink()
    with pytest.raises(ValueError, match="Reference unavailable"):
        api.colors.preview(ids[1], "1.png", options)
    assert api.colors.references(ids, "")["seeds"][0]["actions"] == ["walk"]


def test_account_scoped_video_uses_its_generation_input_for_trim(tmp_path):
    cache = tmp_path / "视频 cache"
    api = BatchTrimAPI(tmp_path, video_cache=cache)
    repository = TaskRepository(cache, account="platform:test")
    first = tmp_path / "first.png"
    image = Image.new("RGB", (128, 128), "green")
    image.paste((123, 70, 85), (32, 32, 96, 96))
    image.save(first)
    ids = []
    for name in ("idle", "walk"):
        draft = repository.create_draft(SeedanceRequest(first_frame=first, source="forfuner-ai"))
        video = repository.resolve_asset(draft.local_id, "output/video.mp4")
        video.touch()
        repository.update(draft.local_id, lambda row: row.output_paths.update(video="output/video.mp4"))
        ids.append(animation(tmp_path, name, (50, 60, 70), video.parent.parent))

    (seed,) = api.colors.references(ids, "")["seeds"]
    assert seed["actions"] == ["idle", "walk"]
    assert seed["url"].startswith("data:image/png;base64,")
    options = {"projectIds": ids, "reference": {"kind": "seed", "projectId": ids[0], "key": seed["key"]}}
    assert api.colors.preview(ids[1], "1.png", options)["adjusted"]
    results = api.execute_trim({"projectIds": ids, "mode": "individual", "calibration": options})
    assert [result["status"] for result in results] == ["success", "success"]


@pytest.mark.parametrize("scope", ["other", ".accounts/invalid", ".accounts/" + "a" * 64 + "/extra"])
def test_unrecognized_task_directories_are_not_trim_references(tmp_path, scope):
    cache = tmp_path / "video cache"
    api = BatchTrimAPI(tmp_path, video_cache=cache)
    project = animation(tmp_path, "idle", (50, 60, 70), task(cache, f"{scope}/seed"))
    assert not api.colors.references([project], "")["seeds"]


@pytest.mark.parametrize("mode", ["global", "individual"])
def test_export_matches_preview_preserves_reference_alpha_offsets_and_skip(tmp_path, mode):
    api = BatchTrimAPI(tmp_path)
    ids = [
        animation(tmp_path, name, color)
        for name, color in [("idle", (128, 86, 95)), ("walk", (93, 68, 87)), ("jump", (83, 53, 75))]
    ]
    options = {
        "projectIds": ids,
        "reference": {"kind": "frame", "projectId": ids[0], "key": "1.png"},
        "strength": 0.8,
        "skipped": [ids[2]],
    }
    params = {"projectIds": ids, "mode": mode}
    original = api.execute_trim(params)
    preview = api.colors.preview(ids[1], "1.png", options)
    assert preview["original"] != preview["adjusted"]
    expected = cv2.imdecode(np.frombuffer(base64.b64decode(preview["adjusted"].split(",")[1]), np.uint8), -1)
    results = api.execute_trim({**params, "calibration": options})
    for index, (before, after) in enumerate(zip(original, results, strict=True)):
        assert after["status"] == "success" and after["frameCount"] == 2
        a, b = Path(before["outputPath"]), Path(after["outputPath"])
        assert a != b
        x, y = [read_image(next(p.glob("*001.png"))) for p in (a, b)]
        assert np.array_equal(x[:, :, 3], y[:, :, 3])
        if index == 1:
            assert not np.array_equal(x, y)
            assert np.array_equal(y, expected[1:40, 1:29])
        else:
            assert np.array_equal(x, y)
        if mode == "individual":
            assert (a / "_frame_data.json").read_bytes() == (b / "_frame_data.json").read_bytes()
    retry = api.execute_trim({**params, "projectIds": ids[1:2], "calibration": options})
    assert retry[0]["status"] == "success"
    assert np.array_equal(read_image(next(Path(retry[0]["outputPath"]).glob("*001.png"))), expected[1:40, 1:29])


def test_invalid_or_external_references_never_create_export(tmp_path):
    api = BatchTrimAPI(tmp_path)
    project = animation(tmp_path, "idle", (90, 80, 70))
    ref = {"kind": "frame", "projectId": project, "key": "1.png"}
    options = {"projectIds": [project], "reference": ref}
    for bad in [
        {"reference": {**ref, "key": "hidden.png"}},
        {"reference": {**ref, "key": "../1.png"}},
        {"reference": {**ref, "kind": "upload"}},
        {"reference": {**ref, "projectId": "other/role"}},
        {"strength": 1.1},
        {"strength": float("nan")},
        {"skipped": ["other/role"]},
        {"projectIds": ["../escape"]},
    ]:
        with pytest.raises(ValueError):
            api.execute_trim({"projectIds": [project], "calibration": {**options, **bad}})
    assert not list(tmp_path.glob("*/batch-trim*"))


@pytest.mark.parametrize("online", [False, True])
def test_agent_calibration_uses_gam_preview_and_export(api, tmp_path, monkeypatch, capsys, online):
    import tempfile

    from backend.agent_control.operations import AgentOperations
    from src.agent_tools.ui_client import AgentUIClient
    from src.cli.agent import main

    class Window:
        def evaluate_js(self, script):
            request, _ = json.JSONDecoder().raw_decode(script.split("detail: ", 1)[1])
            assert request["operation"] == "batch.calibrate"
            control.acknowledge(request["request_id"], {"ok": True})

    control = AgentOperations(Window(), api=api, timeout=0)
    monkeypatch.setattr(AgentUIClient, "status", lambda self: {"connected": online})
    monkeypatch.setattr(AgentUIClient, "operation", lambda self, request: control.execute(request))
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    monkeypatch.setenv("GAM_DATA_ROOT", str(tmp_path))
    root = api.storage_locations.projects_root
    seed = task(api.storage_locations.ai_video_cache_root, "seed")
    idle = animation(root, "Idle", (128, 86, 95), seed)
    walk = animation(root, "Walk", (93, 68, 87))
    capsys.readouterr()

    def invoke(*flags, success=True):
        code = main(["batch-trim", "--projects", idle, walk, *flags])
        receipt = json.loads(capsys.readouterr().out)
        assert receipt["ok"] is success and code == int(not success), receipt
        return receipt["data"] if success else receipt["error"]

    catalog = invoke("--list-references")
    frames = catalog["actions"][0]["frames"]
    assert [f["key"] for f in frames] == ["1.png", "2.png"]
    assert Path(frames[0]["path"]).is_file()
    assert Path(catalog["seeds"][0]["path"]).is_file()
    seed_args = ["--reference-seed", idle, catalog["seeds"][0]["key"]]
    assert Path(invoke(*seed_args, "--preview", walk, "1.png")["adjusted"]).is_file()
    ref = ["--reference-frame", idle, "1.png"]
    for invalid in [
        ["--strength", "0.5"],
        [*ref, "--strength", "nan"],
        [*ref, "--skip", idle, "--skip", walk],
        ["--reference-frame", idle, "hidden.png"],
        ["--reference-seed", idle, "stale"],
    ]:
        assert invoke(*invalid, success=False)["code"] == "INPUT_INVALID"
    options = [*ref, "--strength", "0.8", "--skip", idle]
    preview = invoke(*options, "--preview", walk, "1.png")
    assert not list(root.glob("*/batch-trim*"))
    before, after = (read_image(Path(preview[k])) for k in ("original", "adjusted"))
    assert not np.array_equal(before, after)
    assert np.array_equal(before[:, :, 3], after[:, :, 3])
    result = invoke(*options, "--mode", "individual")
    if online:
        assert result["ui_sync"] == "applied"
        result = result["result"]
    assert result["final"] and result["calibration"]["skipped"] == [idle]
    assert result["calibration"]["strength"] == 0.8
    item = result["results"][1]
    assert item["frame_count"] == 2 and Path(item["offset_data_path"]).is_file()
    assert np.array_equal(read_image(next(Path(item["final_frames_dir"]).glob("*001.png"))), after[1:40, 1:29])
