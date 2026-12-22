"""Library errors stay distinct from a successful, empty scan."""

from pathlib import Path

import pytest

from backend.api.project_api import ProjectAPI
from backend.api.project_paths import LEGACY_ROLE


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
