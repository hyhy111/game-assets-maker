"""Persist non-destructive frame visibility choices for a project."""

import json
from pathlib import Path

from backend.core.step_sources import hidden_frame_names, parameter_lock, write_config


def get_hidden_frame_names(project_path: Path) -> list[str]:
    config_path = project_path / "cache" / "steps_config.json"
    if not config_path.exists():
        return []

    try:
        config = json.loads(config_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []

    return hidden_frame_names(config)


def set_frame_hidden(project_path: Path, filename: str, hidden: bool) -> list[str]:
    if Path(filename).name != filename or Path(filename).suffix.lower() != ".png":
        raise ValueError("Invalid frame filename")

    return _update_visibility(project_path, filename, hidden)


def restore_hidden_frames(project_path: Path) -> list[str]:
    return _update_visibility(project_path, None, False)


def _update_visibility(project_path: Path, filename: str | None, hidden: bool) -> list[str]:
    config_path = project_path / "cache" / "steps_config.json"
    config_path.parent.mkdir(parents=True, exist_ok=True)
    with parameter_lock(config_path):
        config = json.loads(config_path.read_text(encoding="utf-8")) if config_path.exists() else {}
        names = hidden_frame_names(config)
        if filename is None:
            names = []
        elif hidden and filename not in names:
            names.append(filename)
        elif not hidden:
            names = [name for name in names if name != filename]
        config["hidden_frames"] = names
        write_config(config_path, config)
        return names
