"""Layer-split submission and result handling for Seedream 5.5."""

import base64
import json
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from backend.seedream.client import ArkClient, ArkResponseError
from backend.seedream.models import LAYER_SPLIT_MAX_IMAGES, LayerSplitRequest

_INPUT_IMAGE_FALLBACK = 1

# Credit pricing mirrors the official Ark billing formula: per input image,
# plus each output image tiered by its own pixel count (base image included).
LAYER_SPLIT_INPUT_CREDITS = 10
_PIXEL_TIER_LOW = 2_610_000
_PIXEL_TIER_MID = 4_630_000


@dataclass(slots=True)
class LayerImage:
    index: int
    size: str
    width: int
    height: int
    pixels: int
    data: bytes
    z_index: int = 0
    bounding_box: dict[str, Any] | None = None


@dataclass(slots=True)
class LayerSplitResult:
    usage: dict[str, int]
    layers: list[LayerImage]

    @property
    def pixel_counts(self) -> list[int]:
        return [layer.pixels for layer in self.layers]


def output_image_credits(pixels: int) -> int:
    """Credit price of one output image by its actual pixel count."""
    if pixels <= 0:
        raise ValueError(f"Output image pixels must be positive: {pixels}")
    if pixels <= _PIXEL_TIER_LOW:
        return 25
    if pixels <= _PIXEL_TIER_MID:
        return 90
    return 150


def layer_split_credits(input_images: int, output_pixels: Iterable[int]) -> int:
    """Settled credit cost of one split: inputs plus per-output tier pricing."""
    return LAYER_SPLIT_INPUT_CREDITS * input_images + sum(output_image_credits(p) for p in output_pixels)


def layer_split_precharge(max_output_pixels: int = _PIXEL_TIER_LOW) -> int:
    """Worst-case pre-deduct for one split under the 1080p import cap.

    Frames within the cap map to size 1K/1.5K, whose outputs stay in the
    <=2.61MP tier, so the pre-deduct is 1 input + max outputs at tier 25.
    """
    return layer_split_credits(_INPUT_IMAGE_FALLBACK, [max_output_pixels] * LAYER_SPLIT_MAX_IMAGES)


def parse_split_response(response: dict[str, Any]) -> LayerSplitResult:
    data_list = response.get("data")
    if not isinstance(data_list, list) or not data_list:
        raise ArkResponseError("Layer split response missing image data")
    layers: list[LayerImage] = []
    for index, entry in enumerate(data_list):
        if not isinstance(entry, dict):
            raise ArkResponseError(f"Layer split response entry {index} is not an object")
        b64 = entry.get("b64_json")
        if not isinstance(b64, str) or not b64:
            raise ArkResponseError(f"Layer split response missing b64 data for image {index}")
        size = entry.get("size")
        if not isinstance(size, str) or "x" not in size:
            raise ArkResponseError(f"Layer split response has invalid size for image {index}: {size!r}")
        try:
            width, height = (int(part) for part in size.split("x"))
        except ValueError:
            raise ArkResponseError(f"Layer split response has invalid size for image {index}: {size!r}") from None
        raw = base64.b64decode(b64, validate=True)
        bounding_box = entry.get("bounding_box")
        layers.append(
            LayerImage(
                index=index,
                size=size,
                width=width,
                height=height,
                pixels=width * height,
                data=raw,
                z_index=int(entry.get("z_index") or index),
                bounding_box=bounding_box if isinstance(bounding_box, dict) else None,
            )
        )
    usage_raw = response.get("usage")
    usage_raw = usage_raw if isinstance(usage_raw, dict) else {}
    usage = {
        "input_images": int(usage_raw.get("input_images") or _INPUT_IMAGE_FALLBACK),
        "generated_images": int(usage_raw.get("generated_images") or len(layers)),
    }
    return LayerSplitResult(usage=usage, layers=layers)


def submit_layer_split(
    client: ArkClient,
    request: LayerSplitRequest,
    image: bytes,
    *,
    width: int,
    height: int,
) -> LayerSplitResult:
    """Submit one frame for layer splitting with the caller's own Ark key."""
    payload = request.to_ark_payload(width=width, height=height)
    payload["image"] = "data:image/png;base64," + base64.b64encode(image).decode("ascii")
    response = client.generate_image(payload)
    return parse_split_response(response)


def save_split_result(result: LayerSplitResult, out_dir: str | Path) -> dict[str, Any]:
    """Persist layer PNGs and a summary with per-image pixel counts for billing reconciliation."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    records = []
    for layer in result.layers:
        filename = f"layer-{layer.index:02d}.png"
        (out / filename).write_bytes(layer.data)
        record: dict[str, Any] = {
            "file": filename,
            "size": layer.size,
            "pixels": layer.pixels,
            "z_index": layer.z_index,
        }
        if layer.bounding_box is not None:
            record["bounding_box"] = layer.bounding_box
        records.append(record)
    summary = {"usage": result.usage, "layers": records}
    (out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    return summary
