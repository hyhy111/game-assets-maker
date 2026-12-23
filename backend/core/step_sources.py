"""Resolve the published Step 2 source and track Step 3 provenance."""

import hashlib
import json
import re
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from filelock import FileLock

from src.utils.file_operations import rename_path

AI_LAYER_MODEL = "ai-layer-split"


def parameter_lock(path: Path) -> FileLock:
    return FileLock(str(path.resolve()) + ".lock", timeout=10, is_singleton=True)


def write_config(path: Path, config: dict[str, Any]) -> None:
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
            dir=path.parent, prefix=".steps-", mode="w", encoding="utf-8", delete=False
        ) as stream:
            temporary = Path(stream.name)
            json.dump(config, stream, ensure_ascii=False, indent=2)
        rename_path(temporary, path, replace=True)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def _config(project: Path) -> dict[str, Any]:
    path = project / "cache" / "steps_config.json"
    if not path.is_file():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def export_step_config(project: Path) -> dict[str, Any]:
    """Read pre-migration projects without changing their settings during export."""
    config = _config(project)
    if "step2" not in config and "step3" not in config:
        for key in ("step2", "step3"):
            legacy = project / "cache" / f"{key}_params.json"
            try:
                params = json.loads(legacy.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if isinstance(params, dict):
                config[key] = params
    return config


def output_preview_fps(config: dict[str, Any]) -> int | float:
    """Steps 2 and 3 share a rate. Prefer Step 2 if older saves disagree."""
    for key in ("step2", "step3"):
        value = config.get(key, {}).get("fps")
        if type(value) in (int, float) and 1 <= value <= 60:
            return value
    return 10


def source_frames(project: Path) -> list[Path]:
    return sorted((project / "output" / "01_frames").glob("frame_*.png"), key=lambda path: path.name)


def hidden_frame_names(config: dict) -> list[str]:
    hidden = config.get("hidden_frames", [])
    if not isinstance(hidden, list):
        return []
    return list(dict.fromkeys(name for name in hidden if isinstance(name, str)))


def hidden_source_names(project: Path, config: dict | None = None) -> set[str]:
    return set(hidden_frame_names(_config(project) if config is None else config))


@dataclass(frozen=True)
class Step2Inputs:
    originals: list[Path]
    visible: list[Path]
    skipped: list[str]


def step2_inputs(project: Path, config: dict | None = None) -> Step2Inputs:
    originals = source_frames(project)
    hidden = hidden_source_names(project, config)
    return Step2Inputs(
        originals,
        [frame for frame in originals if frame.name not in hidden],
        [frame.name for frame in originals if frame.name in hidden],
    )


def frame_fingerprint(frames: list[dict[str, str]]) -> str:
    digest = hashlib.sha256()
    for frame in frames:
        digest.update(frame["name"].encode("utf-8"))
        digest.update(bytes.fromhex(frame["sha256"]))
    return digest.hexdigest()


def current_frame_fingerprint(project: Path) -> str | None:
    paths = source_frames(project)
    if not paths:
        return None
    return frame_fingerprint(
        [{"name": path.name, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()} for path in paths]
    )


def _complete_sequence(directory: Path, expected: list[str]) -> bool:
    paths = list(directory.glob("*.png"))
    return (
        bool(expected)
        and not directory.is_symlink()
        and len(paths) == len(expected)
        and sorted(p.name for p in paths if p.is_file() and not p.is_symlink()) == expected
    )


def layer_matches(directory: Path, metadata: dict, fingerprint: str | None) -> bool:
    names = metadata.get("frames")
    if not fingerprint or metadata.get("source_fingerprint") != fingerprint or not isinstance(names, list):
        return False
    project = directory.parents[2]
    skipped = metadata.get("skipped_frames", [])
    if not isinstance(skipped, list) or not all(isinstance(name, str) for name in skipped):
        return False
    if skipped and not hidden_source_names(project).issuperset(skipped):
        return False
    expected = [p.name for p in source_frames(project) if p.name not in skipped]
    return (
        metadata.get("status") == "complete"
        and metadata.get("result_id") == directory.name
        and metadata.get("frame_count") == len(expected)
        and names == expected
        and _complete_sequence(directory, expected)
    )


def local_comparison_result(project: Path) -> dict[str, Any] | None:
    """Read the last published local cutout without changing the active Step 2 source."""
    directory = project / "output" / "02_no_bg"
    if not directory.is_dir() or directory.is_symlink():
        return None
    frames = sorted(p.name for p in directory.glob("frame_*.png") if p.is_file() and not p.is_symlink())
    if not frames:
        return None
    step2 = _config(project).get("step2", {})
    model = step2.get("local_result_model", step2.get("result_model", "u2net"))
    fingerprint = step2.get("local_fingerprint")
    if step2.get("result_model") != AI_LAYER_MODEL:
        fingerprint = step2.get("source_fingerprint")
    return {
        "result_id": "local",
        "local_model": model if model != AI_LAYER_MODEL else "local",
        "path": str(directory),
        "frames": frames,
        "frame_count": len(frames),
        "source_fingerprint": fingerprint,
    }


def step2_source(project: Path, config: dict | None = None) -> dict[str, Any]:
    if config is None:
        config = _config(project)
    step2 = config.get("step2", {})
    fingerprint = current_frame_fingerprint(project)
    if step2.get("model") == AI_LAYER_MODEL:
        result_id = step2.get("active_layer_result")
        if not result_id:
            candidates = sorted((project / "output" / "02_layers").glob("result-*"))
            result_id = candidates[-1].name if candidates else None
        if not re.fullmatch(r"result-\d{3,}", str(result_id)):
            result_id = None
        result_dir = project / "output" / "02_layers" / str(result_id or "")
        metadata_path = result_dir / "result.json"
        metadata = json.loads(metadata_path.read_text(encoding="utf-8")) if metadata_path.is_file() else {}
        saved_fingerprint = metadata.get("source_fingerprint")
        return {
            "kind": "ai",
            "result_id": result_id,
            "path": result_dir,
            "source_fingerprint": saved_fingerprint,
            "source_matches": bool(result_id and layer_matches(result_dir, metadata, fingerprint)),
        }
    output = project / "output" / "02_no_bg"
    saved_fingerprint = step2.get("local_fingerprint", step2.get("source_fingerprint"))
    matches = saved_fingerprint is None or saved_fingerprint == fingerprint
    skipped = step2.get("local_skipped_frames", [])
    if skipped:
        # Further hiding is reversible. Restoring an unprocessed frame needs a new cutout.
        matches = (
            matches
            and isinstance(skipped, list)
            and all(isinstance(name, str) for name in skipped)
            and hidden_source_names(project, config).issuperset(skipped)
            and _complete_sequence(output, [p.name for p in source_frames(project) if p.name not in skipped])
        )
    return {
        "kind": "local",
        "result_id": None,
        "path": output,
        "source_fingerprint": saved_fingerprint,
        "source_matches": matches,
    }


def step3_source_matches(project: Path, current: dict | None = None) -> bool:
    source = _config(project).get("step3", {}).get("source")
    current = current or step2_source(project)
    if not isinstance(source, dict):
        # Legacy Step 3 outputs predate AI results and can only belong to local matting.
        return current["kind"] == "local" and current["source_matches"]
    return (
        source.get("kind") == current["kind"]
        and source.get("result_id") == current["result_id"]
        and source.get("source_fingerprint") == current["source_fingerprint"]
        and current["source_matches"]
        and (
            current["kind"] != "ai"
            or _complete_sequence(
                project / "output" / "03_hole_punched",
                sorted(path.name for path in current["path"].glob("frame_*.png")),
            )
        )
    )


def source_identity(source: dict[str, Any]) -> dict[str, Any]:
    return {
        "kind": source["kind"],
        "result_id": source["result_id"],
        "source_fingerprint": source["source_fingerprint"],
    }


def activate_layer_result(project: Path, result: dict[str, Any]) -> None:
    path = project / "cache" / "steps_config.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    with parameter_lock(path):
        config = _config(project)
        step2 = config.setdefault("step2", {})
        previous = step2.get("active_layer_result") if step2.get("model") == AI_LAYER_MODEL else None
        if step2.get("result_model") != AI_LAYER_MODEL:
            step2["local_result_model"] = step2.get("result_model", "u2net")
            step2["local_fingerprint"] = step2.get("source_fingerprint")
        step2.update(
            model=AI_LAYER_MODEL,
            result_model=AI_LAYER_MODEL,
            active_layer_result=result["result_id"],
            source_fingerprint=result["source_fingerprint"],
        )
        current = step2_source(project, config)
        step2["processed"] = current["source_matches"]
        if previous != current["result_id"] or not current["source_matches"]:
            config.setdefault("step3", {})["processed"] = False
        write_config(path, config)
