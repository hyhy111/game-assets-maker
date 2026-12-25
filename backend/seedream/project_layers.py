"""Persistent project batches for immutable AI layers and complete restored results."""

import hashlib
import json
import os
import re
import shutil
import tempfile
import threading
from datetime import UTC, datetime
from functools import wraps
from pathlib import Path
from typing import Any
from uuid import uuid4

from backend.core.step_sources import (
    activate_layer_result,
    current_frame_fingerprint,
    frame_fingerprint,
    hidden_source_names,
    layer_matches,
    local_comparison_result,
    parameter_lock,
    step2_inputs,
    step2_source,
    write_config,
)
from backend.seedream.client import ArkAPIError
from backend.seedream.layers import layer_split_credits, save_split_result, submit_layer_split
from backend.seedream.models import LayerSplitRequest
from backend.seedream.restore import restore_layers

_active_batches: set[Path] = set()
_batch_lock = threading.Lock()


def _exclusive_batch(method):
    @wraps(method)
    def guarded(self, batch_id, *args, **kwargs):
        key = (self.batches / batch_id).resolve()
        with _batch_lock:
            if key in _active_batches:
                raise ValueError("Layer batch is busy")
            _active_batches.add(key)
        try:
            return method(self, batch_id, *args, **kwargs)
        finally:
            with _batch_lock:
                _active_batches.remove(key)

    return guarded


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _write_json(path: Path, data: dict[str, Any]) -> None:
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(temporary, path)


def _reuse_file(source: Path, target: Path) -> None:
    # Published layers are immutable. Keep each batch self-contained even on volumes without hard links.
    if not source.is_file() or source.is_symlink():
        raise ValueError("The selected cutout is missing saved layers")
    try:
        target.hardlink_to(source)
    except OSError:
        shutil.copy2(source, target)


class LayerProjectStore:
    def __init__(self, project_path: str | Path):
        self.project = Path(project_path)
        self.root = self.project / "output" / "02_layers"
        self.batches = self.root / "batches"
        self.staging = self.root / ".staging"

    def begin(self, frame_paths: list[str], prompt: str, *, base_result_id: str | None = None) -> dict[str, Any]:
        if not frame_paths or not prompt.strip():
            raise ValueError("Frames and a prompt are required")
        paths = sorted((Path(value).resolve() for value in frame_paths), key=lambda path: path.name)
        inputs = step2_inputs(self.project.resolve())
        names = [path.name for path in paths]
        if len({name.casefold() for name in names}) != len(names) or any(not path.is_file() for path in paths):
            raise ValueError("Input frames must be existing files with unique names")
        if any(path.suffix.lower() != ".png" for path in paths):
            raise ValueError("Input frames must be PNG files")
        if base_result_id is not None:
            if len(paths) != 1 or paths[0] not in inputs.visible:
                raise ValueError("Choose one visible Step 1 frame to retry")
            current = self._retry_source(base_result_id)
            base = json.loads(self._result_metadata(base_result_id).read_text(encoding="utf-8"))
            base_raw, previous = self._batch(base["batch_id"])
            frames = previous["frames"]
            if (
                previous["source_fingerprint"] != current["source_fingerprint"]
                or [frame["name"] for frame in frames] != base["frames"]
                or names[0] not in base["frames"]
            ):
                raise ValueError("The selected cutout has incomplete layer data")
            fingerprint = current["source_fingerprint"]
            skipped = base.get("skipped_frames", [])
            prompt = previous["prompt"]
        else:
            if paths != inputs.visible:
                raise ValueError("Select all visible Step 1 frames")
            # Keep the original sequence fingerprint, even when only visible frames are billed.
            originals = [
                {"name": path.name, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
                for path in inputs.originals
            ]
            fingerprint = frame_fingerprint(originals)
            skipped = inputs.skipped
            visible = set(names)
            frames = [frame for frame in originals if frame["name"] in visible]
        batch_id = self._next_id(self.batches, "batch")
        raw = self.batches / batch_id
        raw.mkdir(parents=True)
        manifest = {
            "batch_id": batch_id,
            "batch_uuid": uuid4().hex,
            "created_at": _now(),
            "status": "in_progress",
            "prompt": prompt,
            "frames": frames,
            "skipped_frames": skipped,
            "source_fingerprint": fingerprint,
            "completed_frames": [],
            "pending_request": None,
        }
        stage = None
        try:
            if base_result_id is not None:
                (self.staging / batch_id).mkdir(parents=True)
                stage = self.staging / batch_id
                manifest["retry_frame"] = names[0]
                manifest["base_result_id"] = base_result_id
                for name in base["frames"]:
                    if name == names[0]:
                        continue
                    self._reuse_frame(current["path"], base_raw, stage, raw, name)
                    manifest["completed_frames"].append(name)
            _write_json(raw / "manifest.json", manifest)
        except BaseException:
            if stage is not None:
                shutil.rmtree(stage, ignore_errors=True)
            shutil.rmtree(raw, ignore_errors=True)
            raise
        return {**manifest, "raw_dir": str(raw)}

    def _retry_source(self, result_id: str) -> dict[str, Any]:
        current = step2_source(self.project)
        if current["result_id"] != result_id or not current["source_matches"]:
            raise ValueError("The selected cutout has changed. Refresh before retrying.")
        return current

    def _check_batch_source(self, manifest: dict[str, Any]) -> None:
        if "base_result_id" in manifest:
            fingerprint = self._retry_source(manifest["base_result_id"])["source_fingerprint"]
        else:
            fingerprint = current_frame_fingerprint(self.project)
        if fingerprint != manifest["source_fingerprint"]:
            raise ValueError("Step 1 frames changed. Refresh before resuming.")

    @staticmethod
    def _reuse_frame(base: Path, base_raw: Path, stage: Path, raw: Path, name: str) -> None:
        stem = Path(name).stem
        layers = Path("layers") / stem
        (stage / layers).mkdir(parents=True)
        (raw / stem).mkdir()
        _reuse_file(base / name, stage / name)
        for file in ("foreground.png", "layer-01.png", "report.json"):
            _reuse_file(base / layers / file, stage / layers / file)
        for file in ("source.png", "summary.json", "request.json", "layer-00.png", "layer-01.png"):
            _reuse_file(base_raw / stem / file, raw / stem / file)

    def _visibility_matches(self, manifest: dict[str, Any]) -> bool:
        hidden = hidden_source_names(self.project)
        if not hidden.issuperset(manifest.get("skipped_frames", [])):
            return False
        if "retry_frame" in manifest:
            # A frame hidden after the original run still has a reusable cutout.
            return manifest["retry_frame"] not in hidden
        return not any(frame["name"] in hidden for frame in manifest["frames"])

    def _pending_batch(self, raw: Path, manifest: dict[str, Any]) -> dict[str, Any]:
        if not self._visibility_matches(manifest):
            raise ValueError("Frame visibility changed. Refresh before processing.")
        done = set(manifest["completed_frames"])
        remaining = [frame["name"] for frame in manifest["frames"] if frame["name"] not in done]
        pending = manifest.get("pending_request")
        local = []
        # Older clients did not record requests before submission.
        unknown = remaining[0] if remaining and "pending_request" not in manifest else None
        # Submission is sequential. Only the first unfinished frame can have raw output.
        if remaining:
            name = remaining[0]
            folder = raw / Path(name).stem
            if (folder / "request.json").is_file():
                local.append(name)
                if unknown == name:
                    unknown = None
            elif folder.exists() or pending == name:
                unknown = name
        return {
            "batch_id": raw.name,
            "created_at": manifest.get("created_at", ""),
            "prompt": manifest["prompt"],
            "completed_count": int(manifest["retry_frame"] in done) if "retry_frame" in manifest else len(done),
            "retry_frame": manifest.get("retry_frame"),
            "base_result_id": manifest.get("base_result_id"),
            "remaining": remaining,
            "local_frames": local,
            "unknown_frame": unknown,
        }

    @_exclusive_batch
    def process_frame(
        self,
        batch_id: str,
        source: Path,
        client_factory,
        *,
        box_only: bool = False,
        local_only: bool = False,
        resume: bool = False,
    ) -> dict[str, Any]:
        raw, manifest = self._batch(batch_id)
        if manifest["status"] != "in_progress":
            raise ValueError("Layer batch is not accepting frames")
        if resume or "retry_frame" in manifest:
            self._check_batch_source(manifest)
        pending = self._pending_batch(raw, manifest)
        if pending["unknown_frame"]:
            raise ValueError("Previous submission outcome unknown. Check usage before starting a new batch.")
        if not pending["remaining"] or source.name != pending["remaining"][0]:
            raise ValueError("Expected the next unfinished frame")
        if source.resolve() != (self.project / "output" / "01_frames" / source.name).resolve():
            raise ValueError("Source frame does not belong to this project")
        record = next(frame for frame in manifest["frames"] if frame["name"] == source.name)
        image = source.read_bytes()
        digest = hashlib.sha256(image).hexdigest()
        if digest != record["sha256"]:
            raise ValueError("Source frame changed after the batch started")
        frame_raw = raw / source.stem
        settled = 0
        if source.name in pending["local_frames"]:
            summary = json.loads((frame_raw / "summary.json").read_text(encoding="utf-8"))
        else:
            if local_only:
                raise ValueError("Saved layers unavailable")
            from backend.image_input import read_image_metadata

            _, width, height = read_image_metadata(source)
            request = LayerSplitRequest.from_dict({"prompt": manifest["prompt"]})
            client = client_factory()
            # Persist uncertainty before any paid call, including a client crash.
            manifest["pending_request"] = source.name
            _write_json(raw / "manifest.json", manifest)
            try:
                result = submit_layer_split(client, request, image, width=width, height=height)
            except ArkAPIError as error:
                if error.status in {400, 401, 403, 404, 413, 422, 429}:
                    manifest["pending_request"] = None
                    _write_json(raw / "manifest.json", manifest)
                raise
            summary = save_split_result(result, frame_raw)
            (frame_raw / "source.png").write_bytes(image)
            _write_json(frame_raw / "request.json", {"input_sha256": digest, "created_at": _now()})
            settled = layer_split_credits(result.usage["input_images"], result.pixel_counts)

        stage = self.staging / batch_id
        restored = stage / "layers" / source.stem
        if restored.exists():
            shutil.rmtree(restored)
        report = restore_layers(frame_raw / "source.png", frame_raw, restored, refine=not box_only)
        shutil.copy2(restored / "foreground.png", stage / source.name)
        manifest["completed_frames"].append(source.name)
        manifest["pending_request"] = None
        _write_json(raw / "manifest.json", manifest)
        return {
            "summary": summary,
            "report": report,
            "billing": {"source": "api-key", "settled_credits": settled, "charged_credits": 0},
        }

    @_exclusive_batch
    def publish(self, batch_id: str) -> dict[str, Any]:
        raw, manifest = self._batch(batch_id)
        expected = {frame["name"] for frame in manifest["frames"]}
        if manifest["status"] != "in_progress" or set(manifest["completed_frames"]) != expected:
            raise ValueError("Layer batch is incomplete")
        if not self._visibility_matches(manifest):
            raise ValueError("Step 1 frames changed. Refresh before processing.")
        self._check_batch_source(manifest)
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
            "skipped_frames": manifest.get("skipped_frames", []),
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
            if manifest_path is not None and previous_manifest is not None:
                manifest_path.write_bytes(previous_manifest)
            destination.rename(stage)
            raise
        return {
            **result,
            "path": str(destination),
            "source_matches": layer_matches(destination, result, current_frame_fingerprint(self.project)),
        }

    def select_result(self, result_id: str) -> dict[str, Any]:
        metadata_path = self._result_metadata(result_id)
        result = json.loads(metadata_path.read_text(encoding="utf-8"))
        activate_layer_result(self.project, result)
        return {
            **result,
            "path": str(metadata_path.parent),
            "source_matches": layer_matches(metadata_path.parent, result, current_frame_fingerprint(self.project)),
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

    def _names(self) -> dict[str, str]:
        path = self.project / "cache" / "layer_names.json"
        return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}

    def rename_result(self, result_id: str, name: str) -> dict[str, str]:
        self._result_metadata(result_id)
        if not isinstance(name, str) or len(name.strip()) > 60:
            raise ValueError("Expected a name up to 60 characters")
        path = self.project / "cache" / "layer_names.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        with parameter_lock(path):
            names = self._names()
            if name.strip():
                names[result_id] = name.strip()
            else:
                names.pop(result_id, None)
            write_config(path, names)
        return {"name": name.strip()}

    def calibration(self, result_id: str) -> dict[str, str]:
        metadata = self._result_metadata(result_id)
        statuses = {}
        for name in json.loads(metadata.read_text(encoding="utf-8")).get("frames", []):
            report = metadata.parent / "layers" / Path(name).stem / "report.json"
            try:
                layer = json.loads(report.read_text(encoding="utf-8"))["layers"][0]
                status = layer["status"]
                if status not in {
                    "box_only",
                    "refined",
                    "insufficient_matches",
                    "insufficient_spread",
                    "unsafe_shift",
                    "no_reliable_gain",
                }:
                    status = "unknown"
            except (OSError, ValueError, KeyError, TypeError, IndexError):
                status = "unknown"
            statuses[name] = status
        return statuses

    def list_results(self) -> dict[str, Any]:
        if not self.root.is_dir():
            return {"results": [], "pending_batches": [], "local_result": local_comparison_result(self.project)}
        names = self._names()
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
                    "name": names.get(metadata_path.parent.name, ""),
                    "available_frames": sorted(
                        p.name for p in metadata_path.parent.glob("frame_*.png") if p.is_file() and not p.is_symlink()
                    ),
                    "source_matches": layer_matches(metadata_path.parent, data, fingerprint),
                }
            )
        batches = []
        for path in self.batches.glob("batch-*/manifest.json"):
            try:
                manifest = json.loads(path.read_text(encoding="utf-8"))
                if manifest["status"] == "in_progress" and manifest["source_fingerprint"] == fingerprint:
                    batches.append(self._pending_batch(path.parent, manifest))
            except (OSError, ValueError, KeyError, TypeError):
                continue
        return {
            "results": results,
            "pending_batches": sorted(batches, key=lambda item: item["batch_id"], reverse=True),
            "local_result": local_comparison_result(self.project),
        }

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
