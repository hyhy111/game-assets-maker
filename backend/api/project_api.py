"""Project API - Project management endpoints"""

import json
import re
import shutil
import tempfile
import threading
from collections.abc import Iterator
from datetime import datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

from backend.api.project_paths import (
    LEGACY_ROLE,
    UNKNOWN_ROLE,
    is_legacy_import_project_dir,
    is_project_dir,
    make_project_id,
    project_video_path,
    resolve_project_path,
    sanitize_segment,
    split_project_id,
)
from backend.api.project_preview_cache import preview_cache_cleanup, visible_preview_frames
from backend.core.step_sources import read_step_config, step2_source, step3_source_matches
from src.utils.app_config import default_projects_root
from src.utils.file_operations import move_to_trash, rename_path


class ProjectAPI:
    """API for project CRUD operations"""

    def __init__(self, projects_root: Path | None = None, *, initialize_root: bool = True):
        self._projects_root = projects_root if projects_root is not None else default_projects_root()
        if initialize_root:
            self._projects_root.mkdir(parents=True, exist_ok=True)
        self._rename_lock = threading.RLock()

    def _get_project_path(self, project_id: str) -> Path:
        """Get full path to project directory"""
        return resolve_project_path(self._projects_root, project_id)

    def _load_project_meta(self, project_path: Path) -> dict[str, Any] | None:
        """Load project metadata from cache directory"""
        meta_path = project_path / "cache" / "global_params.json"
        if meta_path.exists():
            with open(meta_path, encoding="utf-8") as f:
                meta = json.load(f)
            if not isinstance(meta, dict) or not isinstance(meta.get("video_path") or "", str):
                raise ValueError("Invalid global_params.json")
            return meta
        return None

    def _project_to_dict(self, project_path: Path, role: str, action: str, legacy: bool) -> dict[str, Any]:
        # Keep the directory visible for recovery without rewriting damaged metadata.
        try:
            meta = self._load_project_meta(project_path)
        except (OSError, ValueError):
            meta = None
        modified_at = datetime.fromtimestamp(project_path.stat().st_mtime).isoformat()
        project_id = action if legacy else make_project_id(role, action)

        return {
            "id": project_id,
            "role": role,
            "action": action,
            "legacy": legacy,
            "name": meta.get("project_name", action) if meta else action,
            "path": str(project_path),
            "video_path": project_video_path(project_path, meta or {}),
            "frame_interval": meta.get("frame_interval", 1) if meta else 1,
            "created_at": meta.get("timestamp", "") if meta else "",
            "modified_at": modified_at,
            "steps": self._get_step_status(project_path, for_library=True),
        }

    def _project_directories(self) -> Iterator[tuple[Path, str, bool]]:
        # Let missing or unreadable roots surface as errors instead of an empty library.
        for first_level in sorted(self._projects_root.iterdir(), key=lambda x: x.stat().st_mtime, reverse=True):
            if not first_level.is_dir():
                continue

            if is_project_dir(first_level):
                yield first_level, LEGACY_ROLE, True
                continue

            for action_dir in sorted(first_level.iterdir(), key=lambda x: x.stat().st_mtime, reverse=True):
                if action_dir.is_dir() and is_project_dir(action_dir):
                    yield action_dir, first_level.name, False

    def get_projects(self) -> list[dict[str, Any]]:
        """Get list of all action projects with metadata."""
        return [
            self._project_to_dict(path, role, path.name, legacy) for path, role, legacy in self._project_directories()
        ]

    def get_roles(self) -> list[dict[str, Any]]:
        """Get role list with project counts for selectors."""
        role_counts: dict[str, int] = {}
        for _, role, _ in self._project_directories():
            role_counts[role] = role_counts.get(role, 0) + 1

        return [
            {"name": role, "projectCount": count}
            for role, count in sorted(role_counts.items(), key=lambda item: item[0].lower())
        ]

    def get_preview_cleanup_plan(self, created_from: str, created_to: str) -> dict[str, Any]:
        return preview_cache_cleanup(self._projects_root, self.get_projects(), created_from, created_to)

    def clean_project_preview_frames(
        self, created_from: str, created_to: str, project_ids: list[str]
    ) -> dict[str, Any]:
        if not isinstance(project_ids, list) or any(not isinstance(project_id, str) for project_id in project_ids):
            raise ValueError("INVALID_PREVIEW_PROJECTS")
        return preview_cache_cleanup(
            self._projects_root, self.get_projects(), created_from, created_to, set(project_ids)
        )

    def get_project(self, project_id: str) -> dict[str, Any] | None:
        """Get single project by ID"""
        project_path = self._get_project_path(project_id)

        if not project_path.exists():
            return None

        role, action = split_project_id(project_id)
        legacy = role is None
        if legacy:
            action = action or project_id
            role = LEGACY_ROLE

        meta = self._load_project_meta(project_path)

        result = {
            "id": project_id,
            "role": role,
            "action": action,
            "legacy": legacy,
            "name": meta.get("project_name", action) if meta else action,
            "path": str(project_path),
            "video_path": project_video_path(project_path, meta or {}),
            "frame_interval": meta.get("frame_interval", 1) if meta else 1,
            "created_at": meta.get("timestamp", "") if meta else "",
            "modified_at": datetime.fromtimestamp(project_path.stat().st_mtime).isoformat(),
            "output_path": str(project_path / "output"),
            "cache_path": str(project_path / "cache"),
            "steps": self._get_step_status(project_path),
        }

        return result

    def _get_step_status(self, project_path: Path, *, for_library: bool = False) -> dict[str, Any]:
        """Get completion status for each step based on unified config"""
        steps = {
            "1": {"completed": False, "data_ready": False, "count": 0, "processed": False},
            "2": {"completed": False, "data_ready": False, "count": 0, "processed": False, "source_matches": False},
            "3": {"completed": False, "data_ready": False, "count": 0, "processed": False, "source_matches": False},
        }

        # A missing config is a legacy project. A damaged one cannot establish output provenance.
        config_path = project_path / "cache" / "steps_config.json"
        has_unified_config = config_path.exists()
        try:
            config = read_step_config(project_path)
            source = step2_source(project_path, config, for_library=for_library)
        except (OSError, ValueError) as error:
            print(f"Cannot read step status for {project_path.name}: {error}")
            return steps

        # Check processed flag for each step (primary switch for navigation)
        for step_num in ["1", "2", "3"]:
            step_key = f"step{step_num}"
            if step_key in config and config[step_key].get("processed", False):
                steps[step_num]["processed"] = True
                steps[step_num]["completed"] = True

        # Step 1: Check cache/01_frames_cache and output/01_frames
        step1_output = project_path / "output" / "01_frames"
        cache_frames = visible_preview_frames(project_path)
        output_frames = list(step1_output.glob("frame_*.png")) if step1_output.exists() else []
        # New projects use the processed flag for navigation. File existence means
        # preview data is available, not that Step 1 has been accepted.
        if not has_unified_config and not steps["1"]["completed"]:
            steps["1"]["completed"] = len(output_frames) > 0
        steps["1"]["data_ready"] = len(cache_frames) > 0
        steps["1"]["count"] = len(output_frames) if len(output_frames) > 0 else len(cache_frames)

        # Step 2: Read the selected local or AI published result.
        step2_output = source["path"]
        if step2_output.exists():
            frames = list(step2_output.glob("*.png"))
            if not steps["2"]["completed"]:
                steps["2"]["completed"] = len(frames) > 0
            steps["2"]["count"] = len(frames)
            if frames:
                params = config.get("step2", {})
                if source["kind"] == "ai":
                    steps["2"].update(result_model="ai-layer-split", result_id=source["result_id"])
                else:
                    model = params.get("local_result_model", params.get("result_model", "u2net"))
                    steps["2"]["result_model"] = model if model != "ai-layer-split" else "local"
        steps["2"]["source_matches"] = source["source_matches"]
        if steps["2"]["count"] == 0:
            steps["2"]["completed"] = False
        if not source["source_matches"] or (source["kind"] == "ai" and not config.get("step2", {}).get("processed")):
            steps["2"]["completed"] = False
        if not steps["2"]["completed"]:
            steps["2"]["processed"] = False

        # Step 3: Check output/03_hole_punched (new location)
        step3_output = project_path / "output" / "03_hole_punched"
        if step3_output.exists():
            frames = list(step3_output.glob("*.png"))
            if not steps["3"]["completed"]:
                steps["3"]["completed"] = len(frames) > 0
            steps["3"]["count"] = len(frames)
            if frames and steps["2"]["completed"] and config.get("step3_undo"):
                steps["3"]["can_undo_processing"] = True
        steps["3"]["source_matches"] = step3_source_matches(project_path, source, config=config)
        if not steps["3"]["source_matches"]:
            steps["3"]["completed"] = False
            steps["3"]["processed"] = False

        return steps

    def create_project(
        self,
        role: str,
        action: str,
        video_path: str = "",
        frame_interval: int = 1,
        *,
        copy_video: bool = False,
        strict_names: bool = False,
    ) -> dict[str, Any]:
        """Create a new action project under a role."""
        # Backward compatibility with the old signature: (name, video_path, frame_interval)
        if isinstance(video_path, int) and not strict_names:
            video_path = action
            action = role
            role = UNKNOWN_ROLE

        if strict_names or copy_video:
            safe_role = self._validate_rename_name(role)
            safe_action = self._validate_rename_name(action)
        else:
            safe_role = sanitize_segment(role, UNKNOWN_ROLE)
            safe_action = self._sanitize_name(action)
        project_id = make_project_id(safe_role, safe_action)

        # Check for duplicate action in the same role (case-insensitive)
        for path, existing_role, legacy in self._project_directories():
            if not legacy and existing_role.lower() == safe_role.lower() and path.name.lower() == safe_action.lower():
                raise ValueError(f"角色 '{safe_role}' 下的动作 '{action}' 已存在，请使用其他名称")

        # Create directory structure
        project_path = self._get_project_path(project_id)
        if copy_video:
            if not project_path.resolve().is_relative_to(self._projects_root.resolve()):
                raise ValueError("Invalid project destination")
            project_path.mkdir(parents=True, exist_ok=False)
            try:
                source = Path(video_path)
                destination = project_path / "input" / f"source{source.suffix.lower()}"
                destination.parent.mkdir()
                shutil.copyfile(source, destination)
                video_path = str(destination)
            except OSError:
                shutil.rmtree(project_path, ignore_errors=True)
                raise
        (project_path / "cache").mkdir(parents=True)
        (project_path / "output" / "01_frames").mkdir(parents=True)
        (project_path / "output" / "02_no_bg").mkdir(parents=True)
        (project_path / "output" / "03_hole_punched").mkdir(parents=True)
        (project_path / "cache" / "01_frames_cache").mkdir(parents=True)

        # Determine actual last frame and fps for default step1 params
        end_frame = -1
        fps = 30  # Default fallback
        if video_path and Path(video_path).exists():
            from backend.core.video_utils import (
                validate_video,
            )

            try:
                vinfo = validate_video(str(video_path))
                if vinfo.get("frame_count"):
                    end_frame = int(vinfo["frame_count"]) - 1
                if vinfo.get("fps"):
                    # Round to integer as requested
                    fps = int(round(float(vinfo["fps"])))
            except Exception:
                pass

        # Save metadata
        meta = {
            "project_name": action,
            "role": safe_role,
            "action": safe_action,
            "video_path": video_path,
            "fps": fps,
            "frame_interval": 1,
            "timestamp": datetime.now().isoformat(),
        }
        if copy_video:
            meta["managed_video"] = True

        with open(project_path / "cache" / "global_params.json", "w", encoding="utf-8") as f:
            json.dump(meta, f, ensure_ascii=False, indent=2)

        # Save unified steps config (new structure)
        steps_config = {
            "step1": {
                "frame_interval": 1,
                "start_frame": 0,
                "end_frame": end_frame,
                "fps": fps,
                "processed": False,
                "processing_time": 0,
            },
            "background_color": None,  # Will be set after step 1
            "step2": {
                # Step 2: Background removal only (rembg parameters)
                "alpha_matting": True,
                "alpha_matting_erode_size": 5,
                "alpha_matting_background_threshold": 120,
                "alpha_matting_foreground_threshold": 240,
                "edge_erode": 1,
                "fps": 10,  # Playback fps for preview
                "processed": False,
            },
            "step3": {
                # Step 3: Post-processing (hole punching + alignment)
                "green_intensity": 3,
                "feather_radius": 3,
                "min_hole_size": 5,
                "align_enabled": False,  # Alignment disabled by default
                "align_h": False,  # Horizontal centering (default off)
                "align_v": False,  # Vertical bottom alignment (default off)
                "use_padding": True,  # Use bottom padding
                "padding_bottom": 10,  # Bottom padding pixels
                "fps": 10,  # Playback fps for preview
                "processed": False,
            },
        }
        with open(project_path / "cache" / "steps_config.json", "w", encoding="utf-8") as f:
            json.dump(steps_config, f, ensure_ascii=False, indent=2)

        # Extract frames to cache immediately - save ALL frames (frame_interval = 1)
        if video_path and Path(video_path).exists():
            from backend.core.video_utils import process_video_to_cache

            cache_dir = project_path / "cache" / "01_frames_cache"
            try:
                print(f"[DEBUG] Starting frame extraction for project: {project_id}")
                # Extract all frames (frame_interval = 1)
                result = process_video_to_cache(str(video_path), str(cache_dir), frame_interval=1)
                print(f"[DEBUG] Frame extraction completed: {result}")

                # After extraction, calculate background color from cache frames
                print("[DEBUG] Starting background color calculation...")
                bg_hsv = self._calculate_background_color_from_cache(str(cache_dir))
                if bg_hsv:
                    print(f"[DEBUG] Background color calculated: {bg_hsv}, updating config...")
                    update_result = self._update_background_color_in_config(str(project_path), bg_hsv)
                    print(f"[DEBUG] Background color update result: {update_result}")
                else:
                    print("[WARNING] Failed to calculate background color")
            except Exception as e:
                print(f"Error extracting frames during project creation: {e}")
                import traceback

                traceback.print_exc()

        return {
            "id": project_id,
            "role": safe_role,
            "action": safe_action,
            "legacy": False,
            "name": action,
            "path": str(project_path),
            "video_path": video_path,
            "frame_interval": 1,
            "created_at": meta["timestamp"],
            "steps": self._get_step_status(project_path),
        }

    def _sanitize_name(self, name: str) -> str:
        """Sanitize project name for filesystem"""
        # Remove invalid characters
        invalid_chars = '<>:"/\\|?*'
        for char in invalid_chars:
            name = name.replace(char, "_")
        # Strip whitespace
        name = name.strip()
        # Ensure not empty
        if not name:
            name = "untitled_project"
        return name

    def _calculate_background_color_from_cache(self, cache_dir: str, sample_count: int = 3) -> tuple | None:
        """Use the same edge-patch estimator as extraction and hole punching."""
        from backend.core.background_color import detect_background_hsv

        try:
            return detect_background_hsv(cache_dir, sample_count)
        except (OSError, ValueError):
            return None

    def _update_background_color_in_config(self, project_path: str, bg_hsv: tuple) -> bool:
        """
        Update background color in steps_config.json

        Args:
            project_path: Path to project directory
            bg_hsv: Background color as (H, S, V) tuple

        Returns:
            True if successful, False otherwise
        """
        import cv2
        import numpy as np

        config_path = Path(project_path) / "cache" / "steps_config.json"
        print(f"[DEBUG] Updating background color in: {config_path}")
        print(f"[DEBUG] bg_hsv: {bg_hsv}")

        try:
            # Load existing config
            config = {}
            if config_path.exists():
                try:
                    with open(config_path, encoding="utf-8") as f:
                        config = json.load(f)
                    print(f"[DEBUG] Loaded existing config with keys: {list(config.keys())}")
                except Exception as e:
                    print(f"[Warning] Failed to read existing config: {e}")
                    # If read fails, we still have empty config
            else:
                print("[DEBUG] Config file does not exist, creating new one")

            # Ensure step configs exist
            for step_num in [1, 2, 3]:
                step_key = f"step{step_num}"
                if step_key not in config:
                    config[step_key] = (
                        {"frame_interval": 1, "start_frame": 0, "end_frame": -1, "fps": 30, "processed": False}
                        if step_num == 1
                        else {
                            "alpha_matting": True,
                            "alpha_matting_erode_size": 5,
                            "alpha_matting_background_threshold": 120,
                            "alpha_matting_foreground_threshold": 240,
                            "edge_erode": 1,
                            "fps": 10,
                            "processed": False,
                        }
                        if step_num == 2
                        else {
                            "enabled": True,
                            "green_intensity": 3,
                            "feather_radius": 3,
                            "min_hole_size": 5,
                            "align_enabled": False,
                            "align_h": False,
                            "align_v": False,
                            "use_padding": True,
                            "padding_bottom": 10,
                            "fps": 10,
                            "processed": False,
                        }
                    )

            # Convert HSV to RGB for display
            hsv_array = np.uint8([[list(bg_hsv)]])
            rgb_array = cv2.cvtColor(hsv_array, cv2.COLOR_HSV2RGB)[0][0]
            rgb = tuple(int(x) for x in rgb_array)

            # Update background color
            config["background_color"] = {
                "hsv": [int(x) for x in bg_hsv],
                "rgb": [int(x) for x in rgb],
                "sampled_from": "edge_patches",
            }
            print(f"[DEBUG] Updated config background_color: {config['background_color']}")

            # Save back
            with open(config_path, "w", encoding="utf-8") as f:
                json.dump(config, f, ensure_ascii=False, indent=2)
            print("[DEBUG] Config saved successfully")

            return True
        except Exception as e:
            print(f"[Error] Failed to update background color: {e}")
            import traceback

            traceback.print_exc()
            return False

    def delete_project(self, project_id: str) -> bool:
        return self.delete_library_item("project", project_id)["success"]

    def delete_role(self, role: str) -> bool:
        return self.delete_library_item("role", role)["success"]

    def delete_library_item(self, kind: str, identifier: str) -> dict[str, Any]:
        """Move complete directories to system trash and report partial legacy moves."""
        deleted = 0
        try:
            if kind == "role" and identifier == LEGACY_ROLE:
                targets = [path for path in self._projects_root.iterdir() if path.is_dir() and is_project_dir(path)]
            elif kind in {"role", "project"}:
                targets = [self._checked_library_source(identifier, role=kind == "role")]
            else:
                return {"success": False, "code": "invalid", "deletedCount": 0}
            for path in targets:
                if path.is_symlink() or path.is_junction():
                    raise ValueError("Invalid library link")
                move_to_trash(path)
                deleted += 1
            if deleted:
                return {"success": True, "deletedCount": deleted}
            code = "missing"
        except ValueError:
            code = "invalid"
        except FileNotFoundError:
            code = "missing"
        except OSError as error:
            winerror = (getattr(error, "winerror", None) or 0) & 0xFFFF
            if winerror in (32, 33):
                code = "busy"
            elif isinstance(error, PermissionError) or winerror == 5:
                code = "permission"
            else:
                code = "failed"
        return {"success": False, "code": code, "deletedCount": deleted}

    @staticmethod
    def _validate_rename_name(value: str) -> str:
        if not isinstance(value, str):
            raise ValueError("RENAME_INVALID: 名称必须是文字")
        name = value.strip()
        reserved = re.fullmatch(r"(?:CON|PRN|AUX|NUL|COM[1-9¹²³]|LPT[1-9¹²³])(?:\..*)?", name, re.IGNORECASE)
        if (
            not name
            or any(ord(char) < 32 or ord(char) == 127 for char in value)
            or name in {".", "..", LEGACY_ROLE}
            or any(char in '<>:"/\\|?*' or ord(char) < 32 or ord(char) == 127 for char in name)
            or name.endswith((".", " "))
            or reserved
            or len(name.encode("utf-8")) > 240
        ):
            raise ValueError("RENAME_INVALID: 名称为空、包含不支持的字符或使用了保留名称")
        return name

    def _checked_library_source(self, identifier: str, *, role: bool) -> Path:
        if not isinstance(identifier, str):
            raise ValueError("RENAME_INVALID: 无效的项目标识")
        parts = identifier.split("/")
        if len(parts) not in ((1,) if role else (1, 2)) or any(
            not part or part in {".", ".."} or "\\" in part or Path(part).drive for part in parts
        ):
            raise ValueError("RENAME_INVALID: 无效的项目标识")
        source = self._projects_root.joinpath(*parts)
        root = self._projects_root.resolve()
        segments = (self._projects_root.joinpath(*parts[:index]) for index in range(1, len(parts) + 1))
        if root not in source.resolve().parents or any(path.is_symlink() or path.is_junction() for path in segments):
            raise ValueError("RENAME_INVALID: 不能重命名链接或项目目录之外的数据")
        if not source.is_dir() or (not role and not is_project_dir(source)) or (role and is_project_dir(source)):
            raise FileNotFoundError(identifier)
        return source

    def _checked_rename_source(self, identifier: str, *, role: bool = False) -> Path:
        try:
            source = self._checked_library_source(identifier, role=role)
        except FileNotFoundError as error:
            raise ValueError("RENAME_NOT_FOUND: 角色或动画不存在，请刷新列表") from error
        if any(path.is_symlink() for path in source.rglob("*")):
            raise ValueError("RENAME_INVALID: 项目中存在链接，不能安全重命名")
        return source

    @staticmethod
    def _write_rename_metadata(path: Path, content: bytes) -> None:
        temporary = path.with_name(f".{path.name}.{uuid4().hex}.tmp")
        try:
            temporary.write_bytes(content)
            rename_path(temporary, path, replace=True)
        finally:
            temporary.unlink(missing_ok=True)

    def rename_role(self, role: str, new_name: str) -> dict[str, Any]:
        """Rename one role directory and every child project's identity."""
        with self._rename_lock:
            if role == LEGACY_ROLE:
                raise ValueError("RENAME_INVALID: 未迁移是虚拟分组，不能重命名")
            source = self._checked_rename_source(role, role=True)
            name = self._validate_rename_name(new_name)
            projects = [project for project in self.get_projects() if project["role"] == role and not project["legacy"]]
            if not projects:
                raise ValueError("RENAME_NOT_FOUND: 角色不存在，请刷新列表")
            return self._rename_directory(source, name, projects, role_name=name)

    def rename_project(self, project_id: str, new_name: str) -> dict[str, Any]:
        """Rename one nested or legacy project without changing its layout."""
        with self._rename_lock:
            source = self._checked_rename_source(project_id)
            name = self._validate_rename_name(new_name)
            return self._rename_directory(source, name, [self.get_project(project_id)], action_name=name)

    def _rename_directory(
        self, source: Path, name: str, projects: list[dict[str, Any]], *, role_name: str = "", action_name: str = ""
    ) -> dict[str, Any]:
        target = source.with_name(name)
        if any(
            item.name != source.name and item.name.casefold() == name.casefold() for item in source.parent.iterdir()
        ):
            raise ValueError("RENAME_CONFLICT: 名称已存在，请使用其他名称")
        mapping = {
            project["id"]: (
                action_name
                if project["legacy"]
                else make_project_id(role_name or project["role"], action_name or project["action"])
            )
            for project in projects
        }
        if source.name == name:
            return {
                "projects": [self.get_project(value) for value in mapping.values()],
                "roles": self.get_roles(),
                "idMap": mapping,
            }

        snapshots = []
        for project in projects:
            metadata_path = Path(project["path"]) / "cache" / "global_params.json"
            original = metadata_path.read_bytes() if metadata_path.exists() else None
            metadata = json.loads(original) if original is not None else {}
            if not isinstance(metadata, dict):
                raise ValueError("RENAME_INVALID: 项目元数据无效，未执行重命名")
            metadata["role"] = role_name or project["role"]
            metadata["action"] = action_name or project["action"]
            if action_name:
                metadata["project_name"] = action_name
            # Only known project-local paths move; external inputs remain untouched.
            for key in ("video_path", "project_path", "output_path", "cache_path"):
                value = metadata.get(key)
                if isinstance(value, str) and Path(value).is_absolute():
                    try:
                        relative = Path(value).resolve().relative_to(source.resolve())
                    except ValueError:
                        continue
                    metadata[key] = str(target.absolute() / relative)
            snapshots.append(
                (
                    metadata_path.relative_to(source),
                    original,
                    json.dumps(metadata, ensure_ascii=False, indent=2).encode("utf-8"),
                )
            )

        current = source
        written = []
        try:
            if source.name.casefold() == name.casefold():
                temporary = source.with_name(f".rename-{uuid4().hex}")
                rename_path(source, temporary)
                current = temporary
            rename_path(current, target)
            current = target
            for relative, original, content in snapshots:
                written.append((relative, original))
                self._write_rename_metadata(target / relative, content)
            return {
                "projects": [self.get_project(value) for value in mapping.values()],
                "roles": self.get_roles(),
                "idMap": mapping,
            }
        except Exception as error:
            recovery_errors = []
            for relative, original in reversed(written):
                try:
                    if original is None:
                        (current / relative).unlink(missing_ok=True)
                    else:
                        self._write_rename_metadata(current / relative, original)
                except OSError as recovery_error:
                    recovery_errors.append(str(recovery_error))
            if current != source:
                try:
                    rename_path(current, source)
                    current = source
                except OSError as recovery_error:
                    recovery_errors.append(str(recovery_error))
            if recovery_errors:
                raise RuntimeError(
                    f"RENAME_RECOVERY: 重命名未完成，部分数据未能恢复。保留位置：{current}；请勿删除该目录"
                ) from error
            raise RuntimeError("RENAME_FAILED: 重命名失败，已保留原目录和数据，请检查文件权限后重试") from error

    def update_project(self, project_id: str, data: dict[str, Any]) -> dict[str, Any]:
        """Update project metadata"""
        project_path = self._get_project_path(project_id)

        if not project_path.exists():
            raise ValueError(f"Project {project_id} not found")

        meta_path = project_path / "cache" / "global_params.json"

        # Load existing meta
        meta = {}
        if meta_path.exists():
            with open(meta_path, encoding="utf-8") as f:
                meta = json.load(f)

        # Update fields
        if "name" in data:
            new_name = data["name"]
            # Check for duplicate name (excluding current project)
            existing_projects = self.get_projects()
            for project in existing_projects:
                if project["id"] != project_id and project["name"].lower() == new_name.lower():
                    raise ValueError(f"项目 '{new_name}' 已存在，请使用其他名称")
            meta["project_name"] = new_name
        if "fps" in data:
            meta["fps"] = data["fps"]

        # Save back
        with open(meta_path, "w", encoding="utf-8") as f:
            json.dump(meta, f, ensure_ascii=False, indent=2)

        return self.get_project(project_id)

    def migrate_legacy_projects(self, migrations: Any = UNKNOWN_ROLE) -> dict[str, Any]:
        """Move legacy flat project directories into role/action targets.

        Backward compatibility: passing a string still migrates every legacy
        project under that one role. New callers should pass a list of
        {projectId, targetRole, targetAction} mappings.
        """
        legacy_dirs = (
            [path for path in self._projects_root.iterdir() if path.is_dir() and is_project_dir(path)]
            if self._projects_root.exists()
            else []
        )
        legacy_by_id = {path.name: path for path in legacy_dirs}

        if isinstance(migrations, str):
            safe_role = sanitize_segment(migrations, UNKNOWN_ROLE)
            migrations = [
                {
                    "projectId": legacy_dir.name,
                    "targetRole": safe_role,
                    "targetAction": legacy_dir.name,
                }
                for legacy_dir in legacy_dirs
                if legacy_dir.name != safe_role
            ]

        normalized = []
        conflicts = []
        seen_targets = set()

        for item in migrations or []:
            project_id = sanitize_segment(str(item.get("projectId", "")), "")
            source_path = legacy_by_id.get(project_id)
            safe_role = sanitize_segment(str(item.get("targetRole", "")), UNKNOWN_ROLE)
            safe_action = sanitize_segment(str(item.get("targetAction", project_id)), project_id or "untitled_project")
            target_root = self._projects_root / safe_role
            target_path = target_root / safe_action
            target_id = make_project_id(safe_role, safe_action)

            if not source_path:
                conflicts.append({"projectId": project_id, "targetPath": str(target_path), "reason": "旧项目不存在"})
                continue

            if target_root.exists() and is_project_dir(target_root):
                conflicts.append(
                    {"projectId": project_id, "targetPath": str(target_root), "reason": "目标角色名与旧项目目录冲突"}
                )
                continue

            if target_id in seen_targets:
                conflicts.append(
                    {"projectId": project_id, "targetPath": str(target_path), "reason": "多个旧项目指向同一目标"}
                )
                continue

            if target_path.exists():
                conflicts.append({"projectId": project_id, "targetPath": str(target_path), "reason": "目标目录已存在"})
                continue

            try:
                metadata = self._load_project_meta(source_path) or {}
            except (OSError, ValueError):
                conflicts.append(
                    {"projectId": project_id, "targetPath": str(target_path), "reason": "INVALID_PROJECT_METADATA"}
                )
                continue

            seen_targets.add(target_id)
            normalized.append(
                {
                    "projectId": project_id,
                    "sourcePath": source_path,
                    "metadata": metadata,
                    "targetRole": safe_role,
                    "targetAction": safe_action,
                    "targetPath": target_path,
                    "targetId": target_id,
                }
            )

        if conflicts:
            return {"success": False, "migrated": [], "conflicts": conflicts}

        migrated = []
        for item in normalized:
            target_path = item["targetPath"]
            target_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(item["sourcePath"]), str(target_path))

            meta_path = target_path / "cache" / "global_params.json"
            meta = item["metadata"]
            meta["role"] = item["targetRole"]
            meta["action"] = item["targetAction"]
            meta["project_name"] = item["targetAction"]
            with open(meta_path, "w", encoding="utf-8") as f:
                json.dump(meta, f, ensure_ascii=False, indent=2)

            migrated.append({"from": item["projectId"], "to": item["targetId"], "path": str(target_path)})

        return {"success": True, "migrated": migrated, "conflicts": []}

    def _resolve_legacy_import_source(self, selected_root: Path) -> tuple[Path, list[Path]] | None:
        """Resolve the actual legacy project root from the user-selected directory.

        Checks the selected directory first, then its direct ``project/``
        subdirectory, without recursing any further. Returns the resolved
        root together with the frozen list of valid legacy projects, or None
        when no candidate contains valid legacy projects.
        """
        for candidate in (selected_root, selected_root / "project"):
            if not candidate.is_dir():
                continue
            projects = sorted(
                (path for path in candidate.iterdir() if path.is_dir() and is_legacy_import_project_dir(path)),
                key=lambda path: path.name.casefold(),
            )
            if projects:
                return candidate, projects
        return None

    def import_legacy_project_directory(self, source_directory: str) -> dict[str, Any]:
        """Copy valid projects from a user-selected legacy project directory."""
        selected_root = Path(source_directory).expanduser().resolve()
        if not selected_root.is_dir():
            raise ValueError("所选旧项目目录不存在")

        resolved = self._resolve_legacy_import_source(selected_root)
        if resolved is None:
            return {
                "success": False,
                "source": str(selected_root),
                "imported": [],
                "skipped": [],
                "failed": [{"projectId": "", "reason": "所选目录中没有有效的旧项目"}],
            }

        source_root, source_projects = resolved
        if source_root.resolve() == self._projects_root.resolve():
            raise ValueError("所选目录已经是当前项目目录")

        existing_names = {path.name.casefold() for path in self._projects_root.iterdir() if path.is_dir()}
        imported: list[dict[str, str]] = []
        skipped: list[dict[str, str]] = []
        failed: list[dict[str, str]] = []

        for source_project in source_projects:
            project_id = sanitize_segment(source_project.name, "")
            if not project_id:
                failed.append({"projectId": source_project.name, "reason": "项目目录名无效"})
                continue
            target = self._projects_root / project_id
            if project_id.casefold() in existing_names:
                skipped.append({"projectId": project_id, "reason": "同名项目已存在"})
                continue

            staging = Path(tempfile.mkdtemp(prefix=".gam-import-", dir=self._projects_root))
            try:
                shutil.copytree(source_project, staging, dirs_exist_ok=True)
                if not is_legacy_import_project_dir(staging):
                    raise ValueError("复制后的项目校验失败")
                staging.replace(target)
                existing_names.add(project_id.casefold())
                imported.append({"projectId": project_id, "path": str(target)})
            except Exception as error:
                failed.append({"projectId": project_id, "reason": str(error)})
            finally:
                if staging.exists():
                    shutil.rmtree(staging)

        return {
            "success": not failed,
            "source": str(source_root),
            "imported": imported,
            "skipped": skipped,
            "failed": failed,
        }
