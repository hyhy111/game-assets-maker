"""Library errors stay distinct from a successful, empty scan."""

import json
from pathlib import Path

import pytest

from backend.api.project_api import ProjectAPI
from backend.api.project_paths import LEGACY_ROLE
from backend.core.step_sources import current_frame_fingerprint


def test_library_disconnect_and_recovery(tmp_path):
    root = tmp_path / "动画 library"
    api = ProjectAPI(root)
    assert api.get_projects() == []
    api.create_project("Hero", "Walk")
    disconnected = root.rename(tmp_path / "unmounted")
    with pytest.raises(FileNotFoundError):
        api.get_projects()
    disconnected.rename(root)
    assert [p["id"] for p in api.get_projects()] == ["Hero/Walk"]


@pytest.mark.parametrize("broken", [b"{", b"\xff", b"null", b'{"step2":[]}', b'{"step3":null}'])
def test_bad_step_config_is_isolated_and_recoverable(tmp_path, broken):
    from backend.api.process_api import ProcessAPI

    api = ProjectAPI(tmp_path)
    damaged = Path(api.create_project("Hero", "Walk")["path"])
    healthy = Path(api.create_project("Hero", "Idle")["path"])
    for project in (damaged, healthy):
        for folder in ("02_no_bg", "03_hole_punched"):
            (project / "output" / folder / "frame_000001.png").write_bytes(b"saved")
    config = damaged / "cache/steps_config.json"
    config.write_bytes(broken)

    projects = {p["id"]: p["steps"] for p in api.get_projects()}
    assert api.get_roles() == [{"name": "Hero", "projectCount": 2}]
    for step in ("2", "3"):
        assert projects["Hero/Idle"][step]["completed"]
        assert not projects["Hero/Walk"][step]["completed"]
        assert not projects["Hero/Walk"][step]["source_matches"]
    process = ProcessAPI(projects_root=tmp_path)
    try:
        for step in (1, 2, 3):
            assert process.get_step_params("Hero/Walk", step)
        assert config.read_bytes() == broken
        assert not process.save_step_params("Hero/Walk", 2, {"fps": 12})
        with pytest.raises(ValueError):
            process.start_processing("Hero/Walk", 1, {})
    finally:
        process.shutdown()
    assert config.read_bytes() == broken
    with pytest.raises(ValueError):
        api.create_project("Hero", "Walk")
    config.write_text("{}", encoding="utf-8")
    assert all(p["steps"]["3"]["completed"] for p in api.get_projects())


@pytest.mark.parametrize("content", ["{", "[]", '{"managed_video":true,"video_path":42}'])
def test_bad_project_metadata_preserves_the_directory_identity_in_listings(tmp_path, content):
    api = ProjectAPI(tmp_path)
    damaged = Path(api.create_project("Hero", "Walk")["path"])
    api.create_project("Mage", "Idle")
    path = damaged / "cache/global_params.json"
    path.write_text(content)
    projects = {project["id"]: project for project in api.get_projects()}
    assert set(projects) == {"Hero/Walk", "Mage/Idle"}
    assert projects["Hero/Walk"]["name"] == "Walk"
    assert path.read_text() == content


@pytest.mark.parametrize("content", ["{", "[]", "null"])
def test_legacy_migration_checks_all_metadata_before_moving_any_project(tmp_path, content):
    api = ProjectAPI(tmp_path)
    for name in ("Walk", "Idle"):
        (tmp_path / name / "cache").mkdir(parents=True)
    damaged = tmp_path / "Idle/cache/global_params.json"
    damaged.write_text(content)
    items = [{"projectId": name, "targetRole": "Hero"} for name in ("Walk", "Idle")]
    result = api.migrate_legacy_projects(items)
    assert not result["success"] and not result["migrated"]
    assert result["conflicts"][0]["projectId"] == "Idle"
    assert result["conflicts"][0]["reason"] == "INVALID_PROJECT_METADATA"
    assert (tmp_path / "Walk/cache").is_dir()
    assert damaged.read_text() == content
    assert not (tmp_path / "Hero").exists()
    damaged.write_text("{}")
    assert api.migrate_legacy_projects(items)["success"]


def test_damaged_layer_metadata_does_not_block_other_projects(tmp_path):
    api = ProjectAPI(tmp_path)
    path = Path(api.create_project("Hero", "Walk")["path"])
    api.create_project("Mage", "Idle")
    (path / "cache/steps_config.json").write_text('{"step2":{"model":"ai-layer-split","processed":true}}')
    layer = path / "output/02_layers/result-001"
    layer.mkdir(parents=True)
    (layer / "result.json").write_text("{")
    projects = {p["id"]: p for p in api.get_projects()}
    assert set(projects) == {"Hero/Walk", "Mage/Idle"}
    assert not projects["Hero/Walk"]["steps"]["2"]["completed"]


def test_library_hashes_only_changed_frames_and_roles_never_load_steps(tmp_path, monkeypatch):
    api = ProjectAPI(tmp_path)
    root = Path(api.create_project("hero", "Idle")["path"])
    (tmp_path / "Legacy/cache").mkdir(parents=True)
    api.create_project("Archer", "Attack")
    frames = [root / "output/01_frames" / f"frame_{index:06}.png" for index in range(2)]
    for frame in frames:
        frame.write_bytes(b"original")
    (root / "output/02_no_bg" / frames[0].name).write_bytes(b"output")
    fingerprint = current_frame_fingerprint(root)
    reads = []
    original = Path.read_bytes

    def track_reads(path):
        if path in frames:
            reads.append(path)
        return original(path)

    def status():
        return next(p for p in api.get_projects() if p["id"] == "hero/Idle")["steps"]["2"]

    monkeypatch.setattr(Path, "read_bytes", track_reads)
    assert status()["completed"]
    assert reads == []
    config = root / "cache/steps_config.json"
    config.write_text(json.dumps({"step2": {"source_fingerprint": fingerprint}}))
    assert api.get_roles() == [{"name": name, "projectCount": 1} for name in ("Archer", "hero", LEGACY_ROLE)]
    assert reads == []
    assert status()["completed"]
    assert status()["completed"]
    assert reads == frames
    reads.clear()
    frames[0].write_bytes(b"changed source")
    assert not status()["completed"]
    assert reads == frames[:1]
    reads.clear()
    assert not api.get_project("hero/Idle")["steps"]["2"]["source_matches"]
    assert reads == frames


def test_legacy_delete_reports_partial_failure(tmp_path, monkeypatch):
    root = tmp_path / "projects"
    api = ProjectAPI(root)
    for name in ("first", "second"):
        (root / name / "cache").mkdir(parents=True)
    destination = tmp_path / "test-trash"
    removed = []

    def fail_second(path):
        if removed:
            raise PermissionError("read-only")
        path.rename(destination)
        removed.append(path)

    monkeypatch.setattr("backend.api.project_api.move_to_trash", fail_second)
    result = api.delete_library_item("role", LEGACY_ROLE)
    assert result == {"success": False, "code": "permission", "deletedCount": 1}
    assert len(api.get_projects()) == 1


@pytest.mark.usefixtures("isolated_trash")
def test_delete_failure_codes_and_legacy_boolean_bridge(tmp_path, monkeypatch):
    api = ProjectAPI(tmp_path)
    api.create_project("Hero", "Walk")
    assert api.delete_library_item("project", "Hero/Missing")["code"] == "missing"
    assert api.delete_library_item("role", "..")["code"] == "invalid"
    assert api.delete_project("Hero/Missing") is False

    def locked(path):
        error = PermissionError("sharing violation")
        error.winerror = 32
        raise error

    with monkeypatch.context() as patch:
        patch.setattr("backend.api.project_api.move_to_trash", locked)
        assert api.delete_library_item("project", "Hero/Walk")["code"] == "busy"
        assert api.delete_role("Hero") is False
    assert api.delete_role("Hero") is True


def test_trash_moves_whole_project_and_role_without_touching_the_source(tmp_path, isolated_trash):
    api = ProjectAPI(tmp_path / "library")
    source = tmp_path / "原视频.mp4"
    source.write_bytes(b"original")
    project = api.create_project("骑士", "idle")
    api.create_project("骑士", "walk")
    edited = Path(project["path"]) / "retouch.png"
    edited.write_bytes(b"saved frame")
    assert api.delete_library_item("project", project["id"])["success"]
    assert (isolated_trash / "0-idle" / "retouch.png").read_bytes() == b"saved frame"
    assert api.delete_role("骑士")
    assert (isolated_trash / "1-骑士" / "walk").is_dir()
    assert source.read_bytes() == b"original"


def test_trash_rejects_a_project_under_a_role_junction(tmp_path, monkeypatch, isolated_trash):
    api = ProjectAPI(tmp_path / "library")
    project = api.create_project("hero", "idle")
    action = Path(project["path"])
    monkeypatch.setattr(Path, "is_junction", lambda path: path == action.parent)
    assert api.delete_library_item("project", project["id"])["code"] == "invalid"
    assert action.is_dir()
    assert not list(isolated_trash.iterdir())


def test_trash_failure_never_falls_back_to_permanent_deletion(tmp_path, monkeypatch):
    api = ProjectAPI(tmp_path)
    project = api.create_project("hero", "idle")

    def unsupported(path):
        raise OSError("trash unavailable")

    monkeypatch.setattr("backend.api.project_api.move_to_trash", unsupported)
    assert api.delete_library_item("project", project["id"])["code"] == "failed"
    assert Path(project["path"], "cache", "global_params.json").is_file()


def test_strict_preview_read_reports_missing_files_and_keeps_the_old_default(tmp_path):
    from backend.api.frame_api import FrameAPI

    frames = FrameAPI(projects_root=tmp_path)
    missing = str(tmp_path / "missing.png")
    assert frames.get_frame_image(missing)
    with pytest.raises(FileNotFoundError):
        frames.get_frame_image(missing, strict=True)
