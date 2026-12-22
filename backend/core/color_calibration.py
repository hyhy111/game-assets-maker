"""Local palette matching for animation previews and trim exports."""

from collections.abc import Iterable
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np

from backend.core.background_color import sample_edge_pixels


def read_image(path: Path) -> np.ndarray:
    data = np.fromfile(path, np.uint8)
    image = cv2.imdecode(data, cv2.IMREAD_UNCHANGED) if data.size else None
    if image is None:
        raise ValueError(f"Cannot read color source: {path.name}")
    if image.ndim == 2:
        image = cv2.cvtColor(image, cv2.COLOR_GRAY2BGR)
    return image


def foreground(image: np.ndarray) -> np.ndarray:
    """Exclude a solid backdrop only when the image has no effective transparency."""
    peak = peak_value(image)
    alpha = alpha_channel(image)
    if alpha is not None and np.any(alpha < peak):
        return image
    bgr = image[:, :, :3]
    sample = cv2.convertScaleAbs(bgr, alpha=255 / peak)
    background = np.median(sample_edge_pixels(sample), axis=0)
    # Allow for small JPEG and video compression errors around a solid color.
    mask = cv2.inRange(sample, background - 18, background + 18)
    # Keep enclosed details that happen to match the backdrop. Ignore the
    # chroma-subsampled fringe when there is enough interior to sample.
    _, labels = cv2.connectedComponents(mask)
    border = np.unique(np.concatenate((labels[0], labels[-1], labels[:, 0], labels[:, -1])))
    subject = (~np.isin(labels, border[border != 0])).astype(np.uint8)
    interior = cv2.erode(subject, np.ones((5, 5), dtype=np.uint8))
    if np.count_nonzero(interior) > np.count_nonzero(subject) / 2:
        subject = interior
    return np.dstack((bgr, subject.astype(image.dtype) * peak))


def peak_value(image):
    if image.dtype not in (np.uint8, np.uint16):
        raise ValueError(f"Only 8-bit and 16-bit images are supported: {image.dtype}")
    return int(np.iinfo(image.dtype).max)


def alpha_channel(image):
    return image[:, :, 3] if image.ndim == 3 and image.shape[2] == 4 else None


def visible_pixels(image, *, sample=False):
    """Return foreground coordinates and height relative to the visible subject."""
    peak = peak_value(image)
    if image.ndim != 3 or image.shape[2] not in (3, 4):
        raise ValueError("Use RGB or RGBA images")
    alpha = alpha_channel(image)
    mask = alpha > 0 if alpha is not None else np.ones(image.shape[:2], bool)
    if sample and alpha is not None:
        solid = alpha > 200 / 255 * peak
        if solid.any():
            mask = solid
    y, x = np.nonzero(mask)
    height = (y - y[0]) / max(1, y[-1] - y[0]) if y.size else y
    return y, x, height.astype(np.float32)


def palette(images: Iterable[np.ndarray], count: int, *, spatial=True):
    """Sample frames evenly so long sequences do not require keeping every image."""
    samples = []
    limit = max(1, 48000 // count)
    for image in images:
        y, x, height = visible_pixels(image, sample=True)
        if not y.size:
            continue
        indices = np.linspace(0, y.size - 1, min(limit, y.size), dtype=int)
        rgb = image[y[indices], x[indices], :3][:, ::-1].astype(np.float32)
        rgb *= 255 / peak_value(image)
        samples.append(np.column_stack((rgb, height[indices] * 65)))
    if not samples:
        raise ValueError("The reference or action contains no visible pixels")
    data = np.concatenate(samples)
    # A weak vertical feature separates similar colors on the upper and lower body.
    cv2.setRNGSeed(42)
    if len(data) == 1 or (not spatial and np.ptp(data[:, :3], axis=0).max() <= 10):
        return np.array([[*np.median(data[:, :3], axis=0), 0.5, 1]], dtype=np.float32)
    _, labels, centers = cv2.kmeans(
        data,
        min(16, len(data)),
        None,
        (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_MAX_ITER, 40, 0.1),
        3,
        cv2.KMEANS_PP_CENTERS,
    )
    rows = []
    for i, center in enumerate(centers):
        group = data[labels.ravel() == i]
        rows.append([*np.median(group[:, :3], axis=0), center[3] / 65, len(group) / len(data)])
    return np.array(sorted(rows, key=lambda row: -row[4]), dtype=np.float32)


def match_palette(source, reference):
    # Reward a similar area and vertical position, but keep color the strongest signal.
    rgb = source[:, None, :3] - reference[None, :, :3]
    height = source[:, None, 3] - reference[None, :, 3]
    # A large source region is unlikely to correspond to a tiny accent or outline.
    area = np.log(source[:, None, 4] / reference[None, :, 4])
    cost = (rgb**2).sum(axis=2) + (height * 80) ** 2 + (area * np.where(area > 0, 34, 16)) ** 2
    return reference[cost.argmin(axis=1), :3]


def apply_transform(image, source, targets, strength):
    result = image.copy()
    if not strength:
        return result
    y, x, height = visible_pixels(image)
    scale = 255 / peak_value(image)
    if len(source) == 1:
        height.fill(0.5)
    # Bound temporary arrays for large PNGs. All frames use the same control points.
    for start in range(0, y.size, 65536):
        part = slice(start, start + 65536)
        pos = y[part], x[part]
        rgb = image[pos][:, :3][:, ::-1].astype(np.float32) * scale
        shift = np.zeros_like(rgb)
        weights = np.zeros(len(rgb), dtype=np.float32)
        for point, target in zip(source, targets, strict=True):
            distance = ((rgb - point[:3]) ** 2).sum(axis=1)
            weight = np.exp(-0.5 * (distance / 16**2 + ((height[part] - point[3]) / 0.21) ** 2))
            weight *= np.sqrt(point[4])
            weights += weight
            shift += weight[:, None] * (target - point[:3])
        # Fade correction away from known colors instead of flattening outlines.
        mapped = rgb + strength * shift / np.maximum(weights[:, None], 0.12)
        result[pos[0], pos[1], :3] = np.rint(np.clip(mapped, 0, 255)[:, ::-1] / scale)
    return result


# Only cache the small palette, never the decoded images or rendered frames.
@lru_cache(maxsize=64)
def _palette(files: tuple[tuple[Path, int, int], ...], reference: bool, spatial: bool) -> np.ndarray:
    images = (read_image(path) for path, _, _ in files)
    if reference:
        return palette((foreground(image) for image in images), 1, spatial=False)
    return palette(images, len(files), spatial=spatial)


def image_palette(paths: list[Path], *, reference: bool = False, spatial: bool = True) -> np.ndarray:
    files = []
    for path in paths:
        stat = path.stat()
        files.append((path, stat.st_mtime_ns, stat.st_size))
    return _palette(tuple(files), reference, spatial)


@dataclass(frozen=True)
class ColorMapping:
    reference: Path
    strength: float
    source: np.ndarray
    targets: np.ndarray

    @classmethod
    def build(cls, paths: list[Path], reference: Path, strength: float) -> "ColorMapping":
        colors = image_palette([reference], reference=True)
        source = image_palette(paths, spatial=len(colors) > 1)
        return cls(reference, strength, source, match_palette(source, colors))

    def apply(self, path: Path, image: np.ndarray) -> np.ndarray:
        if path == self.reference:
            return image
        return apply_transform(image, self.source, self.targets, self.strength)
