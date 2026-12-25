"""Use saved step parameters with validated explicit overrides."""

from contextlib import nullcontext
from pathlib import Path
from typing import Any

from backend.core.alpha_refine import validate_alpha_refine_params
from backend.core.edge_shrink import validate_edge_shrink_params
from backend.core.model_preloader import validate_background_model

MIN_AGENT_START_FRAME = 5

FIELDS = {
    1: {"frame_interval": (1, None), "start_frame": (0, None), "end_frame": (-1, None)},
    2: {
        "alpha_matting": bool,
        "alpha_matting_erode_size": (0, 20),
        "alpha_matting_foreground_threshold": (100, 250),
        "alpha_matting_background_threshold": (0, 255),
    },
    3: {
        "enabled": bool,
        "green_intensity": (1, 5),
        "feather_radius": (0, 10),
        "min_hole_size": (0, 500),
        "edge_shrink_enabled": bool,
        "align_enabled": bool,
        "align_h": bool,
        "align_v": bool,
    },
}
EXTRA_FIELDS = {
    1: {"frame_overrides"},
    2: {
        "model",
        "alpha_contrast",
        "alpha_threshold",
        "defringe_enabled",
        "defringe_px",
        "defringe_amount",
        "min_foreground_area",
        "fill_holes_max_size",
    },
    3: {"edge_shrink_px", "edge_feather_px"},
}


def merge_params(
    saved: dict[str, Any], step: int, patch: dict[str, Any], *, operation: str = "step.run"
) -> dict[str, Any]:
    if type(step) is not int or step not in FIELDS or not isinstance(patch, dict):
        raise ValueError("INPUT_INVALID")
    if set(patch) - (FIELDS[step].keys() | EXTRA_FIELDS[step] | {"fps"}):
        raise ValueError("Unsupported step parameter")
    merged = {**saved, **patch}
    if "fps" in patch and (type(patch["fps"]) is not int or not 1 <= patch["fps"] <= 60):
        raise ValueError("fps must be between 1 and 60")
    if step == 2:
        validate_background_model(merged.setdefault("model", "u2net"))
        merged.update(validate_alpha_refine_params(merged))
    if step == 3:
        merged.setdefault("edge_shrink_enabled", False)
        merged.setdefault("edge_shrink_px", 0)
        merged.setdefault("edge_feather_px", 0)
        validate_edge_shrink_params(merged)
    for name, rule in FIELDS[step].items():
        value = merged.get(name)
        if rule is bool:
            valid = type(value) is bool
        else:
            low, high = rule
            valid = type(value) is int and value >= low and (high is None or value <= high)
        if not valid:
            raise ValueError(f"Invalid step parameter: {name}")
    if step == 1:
        # Reads and preview-only edits must preserve desktop and legacy selections.
        selecting = operation == "step.run" or (operation == "step.set" and bool(patch.keys() - {"fps"}))
        if selecting and merged["start_frame"] < MIN_AGENT_START_FRAME:
            if "start_frame" in patch:
                raise ValueError(f"CLI start_frame must be at least {MIN_AGENT_START_FRAME} (zero-based)")
            if saved.get("frame_overrides") and "frame_overrides" not in patch:
                raise ValueError(
                    f"Set start_frame >= {MIN_AGENT_START_FRAME} and review saved frame_overrides before extraction"
                )
            merged["start_frame"] = MIN_AGENT_START_FRAME
        if merged["end_frame"] != -1 and merged["end_frame"] < merged["start_frame"]:
            raise ValueError("end_frame must not precede start_frame")
        if "frame_overrides" not in patch and any(
            merged[name] != saved.get(name) for name in ("start_frame", "end_frame", "frame_interval")
        ):
            merged["frame_overrides"] = {}
    if (
        step == 2
        and merged["model"] == "u2net"
        and merged["alpha_matting_background_threshold"] >= merged["alpha_matting_foreground_threshold"]
    ):
        raise ValueError("background threshold must be smaller than foreground threshold")
    return merged


class StepControl:
    """Wrap the existing project and processing APIs, without another processor."""

    def __init__(self, project_api, process_api):
        self.projects = project_api
        self.process = process_api
        self._mutation_lock = getattr(project_api, "_project_mutation_lock", nullcontext())

    def apply(self, operation: str, payload: dict[str, Any]) -> dict[str, Any]:
        with self._mutation_lock:
            return self._apply(operation, payload)

    def _apply(self, operation: str, payload: dict[str, Any]) -> dict[str, Any]:
        if operation == "step.status":
            status = self.process.get_task_status(payload.get("task_id", ""))
            if not status.get("success"):
                raise ValueError("TASK_NOT_FOUND")
            task = self.process.tasks.get(payload.get("task_id", ""))
            if task is not None:
                status.update(
                    project_id=task.project_id,
                    params_used=dict(task.params),
                    output_dir=str(
                        self.process._get_project_path(task.project_id)
                        / "output"
                        / {1: "01_frames", 2: "02_no_bg", 3: "03_hole_punched"}[task.step]
                    ),
                )
            return status
        project_id, step = payload.get("project_id"), payload.get("step")
        if not isinstance(project_id, str) or type(step) is not int or step not in FIELDS:
            raise ValueError("INPUT_INVALID")
        project = self.projects.get_project(project_id)
        if not project:
            raise ValueError("PROJECT_NOT_FOUND")
        with self.process.parameter_transaction(project_id):
            return self._apply_to_project(operation, payload, project_id, step, project)

    def _apply_to_project(self, operation, payload, project_id, step, project):
        saved = self.process.get_step_params(project_id, step)
        params = merge_params(saved, step, payload.get("patch", {}), operation=operation)
        data = {
            "project_id": project_id,
            "step": step,
            "params_used": params,
            "output_dir": str(
                Path(project["path"]) / "output" / {1: "01_frames", 2: "02_no_bg", 3: "03_hole_punched"}[step]
            ),
        }
        if operation == "step.get":
            return data
        if self.process.has_active_writes():
            raise ValueError("PROCESSING_ACTIVE")
        if operation == "step.run":
            if step > 1 and not project.get("steps", {}).get(str(step - 1), {}).get("completed"):
                raise ValueError("STEP_INPUT_MISSING")
            if step == 2 and self.process.get_model_status(params.get("model", "u2net"))["phase"] != "ready":
                raise ValueError("MODEL_NOT_READY")
            if step == 1 and not self.process.save_step_params(project_id, step, params):
                raise ValueError("SAVE_FAILED")
            execution = {**params, "processed": True}
            if step == 1:
                execution["video_path"] = project.get("video_path")
            data["task_id"] = self.process.start_processing(project_id, step, execution)
            data["status"] = "pending"
        elif operation == "step.set":
            if not self.process.save_step_params(project_id, step, params):
                raise ValueError("SAVE_FAILED")
        else:
            raise ValueError("INPUT_INVALID")
        data["persisted"] = operation == "step.set" or step == 1
        return data
