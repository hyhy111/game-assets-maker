"""Persistent project batches for immutable AI layers and complete restored results."""

import hashlib
import json
import os
import re
import shutil
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from backend.core.step_sources import activate_layer_result, current_frame_fingerprint
from backend.seedream.layers import layer_split_credits, save_split_result, submit_layer_split
from backend.seedream.models import LayerSplitRequest
from backend.seedream.restore import restore_layers


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _write_json(path: Path, data: dict[str, Any]) -> None:
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(temporary, path)


def _frame_fingerprint(frames: list[dict[str, str]]) -> str:
    digest = hashlib.sha256()
    for frame in frames:
        digest.update(frame["name"].encode("utf-8"))
        digest.update(bytes.fromhex(frame["sha256"]))
    return digest.hexdigest()


class LayerProjectStore:
    def __init__(self, project_path: str | Path):
        self.project = Path(project_path)
        self.root = self.project / "output" / "02_layers"
        self.batches = self.root / "batches"
        self.staging = self.root / ".staging"

    def begin(self, frame_paths: list[str], prompt: str) -> dict[str, Any]:
        if not frame_paths or not prompt.strip():
            raise ValueError("Frames and a prompt are required")
        paths = [Path(value) for value in frame_paths]
        names = [path.name for path in paths]
        if len(set(names)) != len(names) or any(not path.is_file() for path in paths):
            raise ValueError("Input frames must be existing files with unique names")
        if any(path.suffix.lower() != ".png" for path in paths):
            raise ValueError("Input frames must be PNG files")
        frames = [{"name": path.name, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()} for path in paths]
        batch_id = self._next_id(self.batches, "batch")
        raw = self.batches / batch_id
        raw.mkdir(parents=True)
        manifest = {
            "batch_id": batch_id,
            "created_at": _now(),
            "status": "in_progress",
            "prompt": prompt,
            "frames": frames,
            "source_fingerprint": _frame_fingerprint(frames),
            "completed_frames": [],
        }
        _write_json(raw / "manifest.json", manifest)
        return {**manifest, "raw_dir": str(raw)}

    def process_frame(
        self,
        batch_id: str,
        source: Path,
        client,
        *,
        box_only: bool = False,
    ) -> dict[str, Any]:
        raw, manifest = self._batch(batch_id)
        if manifest["status"] != "in_progress":
            raise ValueError("Layer batch is not accepting frames")
        record = next((frame for frame in manifest["frames"] if frame["name"] == source.name), None)
        if record is None or not source.is_file():
            raise ValueError("Source frame does not belong to this batch")
        digest = hashlib.sha256(source.read_bytes()).hexdigest()
        if digest != record["sha256"]:
            raise ValueError("Source frame changed after the batch started")
        frame_raw = raw / source.stem
        if frame_raw.exists():
            raise ValueError("Raw frame layers already exist; immutable batches cannot be overwritten")
        from backend.image_input import read_image_metadata

        _, width, height = read_image_metadata(source)
        request = LayerSplitRequest.from_dict({"prompt": manifest["prompt"]})
        result = submit_layer_split(client, request, source.read_bytes(), width=width, height=height)
        summary = save_split_result(result, frame_raw)
        shutil.copy2(source, frame_raw / "source.png")
        _write_json(
            frame_raw / "request.json",
            {"input_sha256": digest, "created_at": _now()},
        )
        stage = self.staging / batch_id
        restored = stage / "layers" / source.stem
        report = restore_layers(source, frame_raw, restored, refine=not box_only)
        shutil.copy2(restored / "foreground.png", stage / source.name)
        manifest["completed_frames"].append(source.name)
        _write_json(raw / "manifest.json", manifest)
        settled = layer_split_credits(result.usage["input_images"], result.pixel_counts)
        return {
            "summary": summary,
            "report": report,
            "billing": {"source": "api-key", "settled_credits": settled, "charged_credits": 0},
        }

    def publish(self, batch_id: str) -> dict[str, Any]:
        raw, manifest = self._batch(batch_id)
        expected = {frame["name"] for frame in manifest["frames"]}
        if manifest["status"] != "in_progress" or set(manifest["completed_frames"]) != expected:
            raise ValueError("Layer batch is incomplete")
        stage = self.staging / batch_id
        for name in expected:
            if not (stage / name).is_file() or not (stage / "layers" / Path(name).stem / "report.json").is_file():
                raise ValueError("Layer batch has incomplete restored output")
        result = self._result_record(manifest, self._next_id(self.root, "result"))
        return self._publish_result(stage, manifest, result, raw=raw)

    @staticmethod
    def _result_record(
        manifest: dict[str, Any],
        result_id: str,
        *,
        restored_from: str | None = None,
    ) -> dict[str, Any]:
        result = {
            "result_id": result_id,
            "batch_id": manifest["batch_id"],
            "created_at": _now(),
            "status": "complete",
            "frame_count": len(manifest["frames"]),
            "frames": [frame["name"] for frame in manifest["frames"]],
            "source_fingerprint": manifest["source_fingerprint"],
        }
        if restored_from is not None:
            result["restored_from"] = restored_from
        return result

    def _publish_result(
        self,
        stage: Path,
        manifest: dict[str, Any],
        result: dict[str, Any],
        *,
        raw: Path | None = None,
    ) -> dict[str, Any]:
        _write_json(stage / "result.json", result)
        destination = self.root / result["result_id"]
        config_path = self.project / "cache" / "steps_config.json"
        previous_config = config_path.read_bytes() if config_path.exists() else None
        manifest_path = raw / "manifest.json" if raw is not None else None
        previous_manifest = manifest_path.read_bytes() if manifest_path is not None else None
        stage.rename(destination)
        try:
            if raw is not None and manifest_path is not None:
                manifest["status"] = "published"
                manifest["result_id"] = result["result_id"]
                _write_json(manifest_path, manifest)
            activate_layer_result(self.project, result)
        except BaseException:
            if previous_config is None:
                config_path.unlink(missing_ok=True)
            else:
                config_path.write_bytes(previous_config)
            if manifest_path is not None and previous_manifest is not None:
                manifest_path.write_bytes(previous_manifest)
            destination.rename(stage)
            raise
        return {
            **result,
            "path": str(destination),
            "source_matches": result["source_fingerprint"] == current_frame_fingerprint(self.project),
        }

    def select_result(self, result_id: str) -> dict[str, Any]:
        metadata_path = self._result_metadata(result_id)
        result = json.loads(metadata_path.read_text(encoding="utf-8"))
        activate_layer_result(self.project, result)
        return {
            **result,
            "path": str(metadata_path.parent),
            "source_matches": result["source_fingerprint"] == current_frame_fingerprint(self.project),
        }

    def restore_result(self, result_id: str, *, box_only: bool = False) -> dict[str, Any]:
        metadata_path = self._result_metadata(result_id)
        previous = json.loads(metadata_path.read_text(encoding="utf-8"))
        raw, manifest = self._batch(previous["batch_id"])
        self.staging.mkdir(parents=True, exist_ok=True)
        stage = Path(tempfile.mkdtemp(prefix=f".{previous['batch_id']}-restore-", dir=self.staging))
        try:
            for frame in manifest["frames"]:
                name = frame["name"]
                frame_raw = raw / Path(name).stem
                source = frame_raw / "source.png"
                if not source.is_file():
                    raise ValueError("Raw batch is missing its source frame")
                restored = stage / "layers" / Path(name).stem
                restore_layers(source, frame_raw, restored, refine=not box_only)
                shutil.copy2(restored / "foreground.png", stage / name)
            result = self._result_record(
                manifest,
                self._next_id(self.root, "result"),
                restored_from=result_id,
            )
            return self._publish_result(stage, manifest, result)
        except BaseException:
            shutil.rmtree(stage, ignore_errors=True)
            raise

    def list_results(self) -> dict[str, Any]:
        fingerprint = current_frame_fingerprint(self.project)
        results = []
        for metadata_path in sorted(self.root.glob("result-*/result.json")):
            data = json.loads(metadata_path.read_text(encoding="utf-8"))
            if data.get("status") != "complete":
                continue
            results.append(
                {
                    **data,
                    "path": str(metadata_path.parent),
                    "source_matches": data.get("source_fingerprint") == fingerprint,
                }
            )
        return {"results": results}

    def _result_metadata(self, result_id: str) -> Path:
        if not re.fullmatch(r"result-\d{3,}", result_id):
            raise ValueError("Invalid result id")
        path = self.root / result_id / "result.json"
        if not path.is_file():
            raise FileNotFoundError("Layer result was not found")
        return path

    def _batch(self, batch_id: str) -> tuple[Path, dict[str, Any]]:
        if not re.fullmatch(r"batch-\d{3,}", batch_id):
            raise ValueError("Invalid batch id")
        raw = self.batches / batch_id
        manifest_path = raw / "manifest.json"
        if not manifest_path.is_file():
            raise FileNotFoundError("Layer batch was not found")
        return raw, json.loads(manifest_path.read_text(encoding="utf-8"))

    @staticmethod
    def _next_id(root: Path, prefix: str) -> str:
        numbers = [
            int(match.group(1))
            for path in root.glob(f"{prefix}-*")
            if (match := re.fullmatch(rf"{prefix}-(\d+)", path.name))
        ]
        return f"{prefix}-{max(numbers, default=0) + 1:03d}"
