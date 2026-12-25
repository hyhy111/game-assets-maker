"""Resolve trim references from visible animation frames and their Seedance inputs."""

import base64
import hashlib
import json
import re
from pathlib import Path
from typing import TYPE_CHECKING, Any
from urllib.parse import quote

import cv2
import numpy as np

from backend.api.project_paths import project_video_path
from backend.core.color_calibration import ColorMapping, read_image

if TYPE_CHECKING:
    from backend.api.batch_trim_api import BatchTrimAPI


TRIM_IMAGE_EXTENSIONS = (".png", ".jpg", ".jpeg", ".webp")


def _preview(image: np.ndarray) -> str:
    height, width = image.shape[:2]
    scale = min(1, 960 / width, 720 / height)
    if scale < 1:
        image = cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    ok, data = cv2.imencode(".png", image, [cv2.IMWRITE_PNG_COMPRESSION, 2])
    if not ok:
        raise ValueError("Cannot encode color preview")
    return "data:image/png;base64," + base64.b64encode(data).decode("ascii")


def _generation_input(project: Path, cache: Path | None) -> Path | None:
    """Only use the input of the task that owns this project's video."""
    if cache is None:
        return None
    try:
        metadata = json.loads((project / "cache/global_params.json").read_text("utf-8"))
        video = Path(project_video_path(project, metadata)).resolve()
        task = video.parent.parent
        if video.parent.name != "output":
            return None
        # Follow only the project's exact video in the flat or account-scoped Seedance layout.
        scope = task.parent.relative_to((cache / "tasks").resolve())
        if scope.parts and not re.fullmatch(r"\.accounts/[0-9a-f]{64}", scope.as_posix()):
            return None
        record = json.loads((task / "task.json").read_text("utf-8"))
        if video != (task / record["output_paths"]["video"]).resolve():
            return None
        image = (task / record["input_paths"]["first_frame"]).resolve()
        if image.parent == task / "input" and image.suffix.lower() in TRIM_IMAGE_EXTENSIONS and image.is_file():
            return image
    except (OSError, ValueError, AttributeError, KeyError, TypeError):
        # Local videos, removed tasks and older projects still have sequence frames.
        return None
    return None


class TrimColors:
    def __init__(self, trim: "BatchTrimAPI", video_cache: Path | None):
        self.trim = trim
        self.video_cache = video_cache

    def _selection(self, ids: list[str]) -> None:
        if not isinstance(ids, list) or not ids:
            raise ValueError("Select animations to calibrate")
        for identifier in ids:
            if (
                not isinstance(identifier, str)
                or any(part in {"", ".", ".."} or "\\" in part or ":" in part for part in identifier.split("/"))
                or len(identifier.split("/")) > 2
            ):
                raise ValueError("Invalid animation ID")
            project = self.trim._get_project_info(identifier)[2]
            if not project.resolve().is_relative_to(self.trim._projects_root.resolve()):
                raise ValueError("Invalid project location")
        if len({self.trim._get_project_info(i)[0] for i in ids}) != 1 or len(set(ids)) != len(ids):
            raise ValueError("Select distinct animations of one character")

    def _frames(self, project_id: str) -> list[Path]:
        source = self.trim._get_source_dir(project_id)
        if source is None:
            return []
        paths = [source / name for name in self.trim._get_visible_image_files(project_id, source)]
        root = self.trim._projects_root.resolve()
        if any(not p.resolve().is_relative_to(root) for p in paths):
            raise ValueError("Invalid source frame location")
        return paths

    def references(self, ids: list[str], base_url: str | None) -> dict[str, Any]:
        self._selection(ids)
        seeds: dict[str, dict] = {}
        actions = []
        for identifier in ids:
            _, name, project = self.trim._get_project_info(identifier)
            frames = []
            for path in self._frames(identifier):
                if base_url is None:
                    frames.append({"key": path.name, "path": str(path.resolve())})
                    continue
                relative = quote(path.relative_to(self.trim._projects_root).as_posix())
                url = f"{base_url}/project-media/{relative}?t={path.stat().st_mtime_ns}"
                frames.append({"key": path.name, "url": url})
            actions.append({"projectId": identifier, "name": name, "frames": frames})
            image = _generation_input(project, self.video_cache)
            if not image:
                continue
            try:
                key = hashlib.sha256(image.read_bytes()).hexdigest()
                if key not in seeds:
                    original = read_image(image)
                    seeds[key] = {
                        "key": key,
                        "projectId": identifier,
                        "actions": [],
                        **({"path": str(image)} if base_url is None else {"url": _preview(original)}),
                        "width": original.shape[1],
                        "height": original.shape[0],
                    }
                seeds[key]["actions"].append(name)
            except (OSError, ValueError, cv2.error):
                continue
        return {"actions": actions, "seeds": list(seeds.values())}

    def _reference(self, ids: list[str], ref: dict, frames: dict[str, list[Path]]) -> Path:
        if not isinstance(ref, dict) or ref.get("projectId") not in ids:
            raise ValueError("Invalid reference animation")
        identifier = ref["projectId"]
        if ref.get("kind") == "seed":
            project = self.trim._get_project_info(identifier)[2]
            path = _generation_input(project, self.video_cache)
            if path and hashlib.sha256(path.read_bytes()).hexdigest() == ref.get("key"):
                return path
        elif ref.get("kind") == "frame":
            paths = frames[identifier] if identifier in frames else self._frames(identifier)
            for path in paths:
                if path.name == ref.get("key"):
                    return path
        raise ValueError("Reference unavailable. Select another frame.")

    def _prepare(self, project_ids: list[str], options: dict) -> tuple[dict[str, list[Path]], dict[str, ColorMapping]]:
        if not isinstance(options, dict):
            raise ValueError("Invalid calibration settings")
        # Failed-only retries still need the original reference and selection.
        ids = options.get("projectIds")
        self._selection(ids)
        self._selection(project_ids)
        skipped = options.get("skipped", [])
        if not isinstance(skipped, list) or any(i not in ids for i in [*project_ids, *skipped]):
            raise ValueError("Invalid calibration selection")
        strength = options.get("strength", 1)
        if type(strength) not in (int, float) or not 0 <= strength <= 1:
            raise ValueError("Invalid calibration strength")
        frames = {identifier: self._frames(identifier) for identifier in project_ids}
        reference = self._reference(ids, options.get("reference"), frames)
        mappings = {}
        for identifier, paths in frames.items():
            if paths and identifier not in skipped and strength:
                mappings[identifier] = ColorMapping.build(paths, reference, strength)
        return frames, mappings

    def mappings(self, project_ids: list[str], options: dict) -> dict[str, ColorMapping]:
        return self._prepare(project_ids, options)[1]

    def preview(self, project_id: str, filename: str, options: dict) -> dict[str, str]:
        frames, mappings = self._prepare([project_id], options)
        mapping = mappings.get(project_id)
        path = next((p for p in frames[project_id] if p.name == filename), None)
        if not path:
            raise ValueError("Frame unavailable")
        image = read_image(path)
        original = _preview(image)
        return {"original": original, "adjusted": _preview(mapping.apply(path, image)) if mapping else original}
