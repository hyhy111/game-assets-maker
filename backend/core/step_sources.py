"""Resolve the published Step 2 source and track Step 3 provenance."""

import hashlib
import json
import os
from pathlib import Path
from typing import Any

AI_LAYER_MODEL = "ai-layer-split"


def _write_config(path: Path, config: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(temporary, path)


def _config(project: Path) -> dict[str, Any]:
    path = project / "cache" / "steps_config.json"
    if not path.is_file():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def current_frame_fingerprint(project: Path) -> str | None:
    paths = sorted((project / "output" / "01_frames").glob("frame_*.png"))
    if not paths:
        return None
    digest = hashlib.sha256()
    for path in paths:
        digest.update(path.name.encode("utf-8"))
        digest.update(hashlib.sha256(path.read_bytes()).digest())
    return digest.hexdigest()


def step2_source(project: Path) -> dict[str, Any]:
    config = _config(project)
    step2 = config.get("step2", {})
    fingerprint = current_frame_fingerprint(project)
    if step2.get("model") == AI_LAYER_MODEL:
        result_id = step2.get("active_layer_result")
        if not result_id:
            candidates = sorted((project / "output" / "02_layers").glob("result-*"))
            result_id = candidates[-1].name if candidates else None
        result_dir = project / "output" / "02_layers" / str(result_id or "")
        metadata_path = result_dir / "result.json"
        metadata = json.loads(metadata_path.read_text(encoding="utf-8")) if metadata_path.is_file() else {}
        saved_fingerprint = metadata.get("source_fingerprint")
        return {
            "kind": "ai",
            "result_id": result_id,
            "path": result_dir,
            "source_fingerprint": saved_fingerprint,
            "source_matches": bool(result_id and saved_fingerprint and saved_fingerprint == fingerprint),
        }
    output = project / "output" / "02_no_bg"
    saved_fingerprint = step2.get("source_fingerprint")
    return {
        "kind": "local",
        "result_id": None,
        "path": output,
        "source_fingerprint": saved_fingerprint,
        "source_matches": saved_fingerprint is None or saved_fingerprint == fingerprint,
    }


def step3_source_matches(project: Path) -> bool:
    source = _config(project).get("step3", {}).get("source")
    if not isinstance(source, dict):
        return True
    current = step2_source(project)
    return (
        source.get("kind") == current["kind"]
        and source.get("result_id") == current["result_id"]
        and source.get("source_fingerprint") == current["source_fingerprint"]
        and current["source_matches"]
    )


def source_identity(source: dict[str, Any]) -> dict[str, Any]:
    return {
        "kind": source["kind"],
        "result_id": source["result_id"],
        "source_fingerprint": source["source_fingerprint"],
    }


def record_step3_source(project: Path) -> None:
    config = _config(project)
    config.setdefault("step3", {})["source"] = source_identity(step2_source(project))
    config["step3"]["processed"] = True
    _write_config(project / "cache" / "steps_config.json", config)


def activate_layer_result(project: Path, result: dict[str, Any]) -> None:
    config = _config(project)
    step2 = config.setdefault("step2", {})
    previous = {
        "kind": "ai" if step2.get("model") == AI_LAYER_MODEL else "local",
        "result_id": step2.get("active_layer_result"),
        "source_fingerprint": step2.get("source_fingerprint"),
    }
    step2.update(
        model=AI_LAYER_MODEL,
        result_model=AI_LAYER_MODEL,
        active_layer_result=result["result_id"],
        source_fingerprint=result["source_fingerprint"],
        processed=True,
    )
    current = source_identity(step2_source(project))
    if previous != current:
        config.setdefault("step3", {})["processed"] = False
    _write_config(project / "cache" / "steps_config.json", config)
