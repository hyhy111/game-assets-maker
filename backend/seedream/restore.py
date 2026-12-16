"""Restore fixed two-layer Seedream output onto the source frame canvas."""

import hashlib
import json
from pathlib import Path
from typing import Any

import cv2 as cv
import numpy as np
from PIL import Image


def _bounds(box: dict[str, Any], base: tuple[int, int], size: tuple[int, int]) -> np.ndarray:
    absolute = box.get("absolute")
    rect = np.asarray(absolute if absolute is not None else box["normalized"], dtype=float)
    extent = np.tile(base if absolute is not None else (1000, 1000), 2)
    if rect.shape != (4,) or not np.all((rect >= 0) & (rect <= extent)) or not np.all(rect[2:] > rect[:2]):
        raise ValueError("Invalid bounding box")
    return rect.reshape(2, 2) * size / extent[:2]


def _render(raw: Image.Image, rect: np.ndarray, size: tuple[int, int]) -> Image.Image:
    scale = raw.size / (rect[1] - rect[0])
    a, b = scale
    x, y = -rect[0] * scale
    return (
        raw.convert("RGBa")
        .transform(size, Image.Transform.AFFINE, (a, 0, x, 0, b, y), Image.Resampling.BICUBIC)
        .convert("RGBA")
    )


def _measure(gray: np.ndarray, canvas: Image.Image) -> tuple[np.ndarray, np.ndarray, dict[str, Any]] | None:
    mask = cv.erode(np.uint8(np.asarray(canvas)[:, :, 3] > 220), np.ones((7, 7), np.uint8))
    points = cv.goodFeaturesToTrack(gray, 500, 0.02, 6, mask=mask)
    if points is None or len(points) < 20:
        return None
    destination, ok, error = cv.calcOpticalFlowPyrLK(
        gray, np.asarray(canvas.convert("L")), points, None, winSize=(25, 25)
    )
    keep = (ok.ravel() > 0) & (error.ravel() < 24)
    if keep.sum() < max(20, len(points) * 0.4):
        return None
    source = points[keep, 0]
    delta = destination[keep, 0] - source
    median, p90 = np.percentile(np.linalg.norm(delta, axis=1), [50, 90])
    return source, delta, {"points": len(source), "median_px": float(median), "p90_px": float(p90)}


def _calibrate(
    gray: np.ndarray, raw: Image.Image, rect: np.ndarray, refine: bool
) -> tuple[Image.Image, dict[str, Any]]:
    size = gray.shape[::-1]
    initial = _render(raw, rect, size)
    report: dict[str, Any] = {"box": rect.ravel().tolist(), "status": "box_only"}
    if not refine:
        return initial, report
    before = _measure(gray, initial)
    if before is None:
        return initial, {**report, "status": "insufficient_matches"}
    points, delta, report["before"] = before
    center = rect.mean(axis=0)
    coefficients = []
    for x, y in zip((points + 0.5 - center).T, delta.T, strict=True):
        if np.ptp(x) < 12:
            return initial, {**report, "status": "insufficient_spread"}
        design = np.column_stack([x, np.ones_like(x)])
        weights = np.ones((len(x), 1))
        for _ in range(8):
            fit = np.linalg.lstsq(design * weights, y * weights[:, 0], rcond=None)[0]
            weights = (1 + ((design @ fit - y) / 0.15) ** 2)[:, None] ** (-0.25)
        coefficients.append(fit)
    scale, offset = np.array(coefficients).T
    if np.max(abs(scale)) > 0.025 or np.max(abs(offset)) > 8:
        return initial, {**report, "status": "unsafe_shift"}
    corrected = (rect - center - offset) / (1 + scale) + center
    candidate = _render(raw, corrected, size)
    after = _measure(gray, candidate)
    if after is not None:
        metrics = after[2]
        report["candidate"] = metrics
        if (
            metrics["points"] >= 0.9 * len(points)
            and metrics["median_px"] < report["before"]["median_px"]
            and metrics["p90_px"] <= report["before"]["p90_px"]
        ):
            return candidate, {
                **report,
                "status": "refined",
                "corrected_box": corrected.ravel().tolist(),
            }
    return initial, {**report, "status": "no_reliable_gain"}


def _summary_rows(folder: Path) -> list[dict[str, Any]]:
    data = json.loads((folder / "summary.json").read_text(encoding="utf-8"))
    rows = data.get("layers", []) if isinstance(data, dict) else []
    if not isinstance(rows, list):
        raise ValueError("Layer summary must contain a layers array")
    return sorted(rows, key=lambda row: row["z_index"])


def restore_layers(
    source: str | Path,
    folder: str | Path,
    out_dir: str | Path,
    *,
    refine: bool = True,
) -> dict[str, Any]:
    source_path = Path(source)
    input_folder = Path(folder)
    out = Path(out_dir)
    digest = hashlib.sha256(source_path.read_bytes()).hexdigest()
    request_path = input_folder / "request.json"
    if request_path.exists():
        request = json.loads(request_path.read_text(encoding="utf-8"))
        if request.get("input_sha256", digest) != digest:
            raise ValueError("Source frame hash mismatch")

    rows = _summary_rows(input_folder)
    if len(rows) != 2 or [row["z_index"] for row in rows] != [0, 1]:
        raise ValueError("Expected exactly base z_index=0 and one foreground z_index=1")
    try:
        base = tuple(map(int, rows[0]["size"].split("x")))
    except (KeyError, AttributeError, ValueError) as error:
        raise ValueError("Invalid base size") from error
    if len(base) != 2 or min(base) <= 0:
        raise ValueError("Invalid base size")

    with Image.open(source_path, formats=["PNG"]) as frame:
        gray = np.asarray(frame.convert("L"))
        size = frame.size
    out.mkdir(parents=True)
    combined = Image.new("RGBA", size)
    records = []
    for row in rows[1:]:
        path = (input_folder / row["file"]).resolve()
        if not path.is_relative_to(input_folder.resolve()):
            raise ValueError("Layer outside input folder")
        rect = _bounds(row["bounding_box"], base, size)
        with Image.open(path, formats=["PNG"]) as raw:
            raw.load()
            if raw.mode != "RGBA" or raw.getchannel("A").getextrema() in ((0, 0), (255, 255)):
                raise ValueError("Expected a visible transparent RGBA layer")
            canvas, report = _calibrate(gray, raw, rect, refine)
        name = f"layer-{row['z_index']:02}.png"
        canvas.save(out / name)
        combined.alpha_composite(canvas)
        records.append({**report, "file": name, "z_index": row["z_index"]})
    combined.save(out / "foreground.png")
    report = {"input_sha256": digest, "size": list(size), "layers": records}
    (out / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report
