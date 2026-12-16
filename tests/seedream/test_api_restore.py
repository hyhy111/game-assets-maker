"""SeedreamAPI.restore_layers: client-owned layer positioning and calibration."""

import hashlib
import json
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from backend.api.seedream_api import SeedreamAPI


def _write_raw_layers(folder: Path) -> None:
    folder.mkdir(parents=True)
    Image.new("RGB", (20, 20), "white").save(folder / "layer-00.png")
    Image.new("RGBA", (20, 20), (255, 0, 0, 128)).save(folder / "layer-01.png")
    summary = {
        "usage": {"input_images": 1, "generated_images": 2},
        "layers": [
            {"file": "layer-00.png", "size": "20x20", "pixels": 400, "z_index": 0},
            {
                "file": "layer-01.png",
                "size": "20x20",
                "pixels": 400,
                "z_index": 1,
                "bounding_box": {"normalized": [250, 250, 750, 750]},
            },
        ],
    }
    (folder / "summary.json").write_text(json.dumps(summary), encoding="utf-8")


def _hashes(folder: Path) -> dict[str, str]:
    return {path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in folder.iterdir()}


def test_restore_layers_places_fixed_two_layers_without_modifying_raw(tmp_path):
    source = tmp_path / "原 帧.png"
    raw = tmp_path / "split"
    out = tmp_path / "aligned"
    Image.new("RGB", (80, 60), "white").save(source)
    _write_raw_layers(raw)
    before = _hashes(raw)
    api = SeedreamAPI()

    result = api.restore_layers(
        {"image_path": str(source), "layers_dir": str(raw), "out_dir": str(out), "box_only": True}
    )

    assert result["success"] is True
    assert result["data"]["size"] == [80, 60]
    assert result["data"]["layers"] == [
        {
            "box": [20.0, 15.0, 60.0, 45.0],
            "status": "box_only",
            "file": "layer-01.png",
            "z_index": 1,
        }
    ]
    with Image.open(out / "foreground.png") as foreground:
        assert foreground.mode == "RGBA"
        assert foreground.size == (80, 60)
        assert foreground.getbbox() == (20, 15, 60, 45)
        assert foreground.getpixel((30, 30)) == (255, 0, 0, 128)
    with Image.open(out / "layer-01.png") as layer:
        assert layer.size == (80, 60)
    report = json.loads((out / "report.json").read_text(encoding="utf-8"))
    assert report["input_sha256"] == hashlib.sha256(source.read_bytes()).hexdigest()
    assert result["data"]["report_path"] == str(out / "report.json")
    assert _hashes(raw) == before


def test_restore_layers_refines_slightly_inaccurate_bounds(tmp_path):
    source = tmp_path / "frame.png"
    raw_dir = tmp_path / "split"
    out = tmp_path / "aligned"
    raw_dir.mkdir()
    pixels = np.random.default_rng(1).integers(0, 256, (140, 140), dtype=np.uint8)
    rgba = np.full((140, 140, 4), 254, dtype=np.uint8)
    rgba[:, :, :3] = pixels[:, :, None]
    raw = Image.fromarray(rgba, "RGBA")
    raw.save(raw_dir / "layer-01.png")
    Image.new("RGB", (140, 140), "white").save(raw_dir / "layer-00.png")
    reference = Image.new("RGB", (220, 220), "black")
    reference.paste(raw.convert("RGB"), (40, 40))
    reference.save(source)
    summary = {
        "layers": [
            {"file": "layer-00.png", "size": "220x220", "z_index": 0},
            {
                "file": "layer-01.png",
                "size": "140x140",
                "z_index": 1,
                "bounding_box": {"absolute": [42, 41, 182, 181]},
            },
        ]
    }
    (raw_dir / "summary.json").write_text(json.dumps(summary), encoding="utf-8")

    result = SeedreamAPI().restore_layers({"image_path": str(source), "layers_dir": str(raw_dir), "out_dir": str(out)})

    assert result["success"] is True, result
    layer = result["data"]["layers"][0]
    assert layer["status"] == "refined"
    assert layer["corrected_box"] == pytest.approx([40, 40, 180, 180], abs=0.2)


def test_restore_layers_rejects_extra_layers_without_creating_output(tmp_path):
    source = tmp_path / "frame.png"
    raw = tmp_path / "split"
    out = tmp_path / "aligned"
    Image.new("RGB", (80, 60), "white").save(source)
    _write_raw_layers(raw)
    summary = json.loads((raw / "summary.json").read_text(encoding="utf-8"))
    summary["layers"].append(dict(summary["layers"][1], z_index=2))
    (raw / "summary.json").write_text(json.dumps(summary), encoding="utf-8")

    result = SeedreamAPI().restore_layers({"image_path": str(source), "layers_dir": str(raw), "out_dir": str(out)})

    assert result["success"] is False
    assert result["error"]["code"] == "INVALID_REQUEST"
    assert not out.exists()


def test_restore_layers_verifies_source_hash_and_requires_new_output(tmp_path):
    source = tmp_path / "frame.png"
    raw = tmp_path / "split"
    out = tmp_path / "aligned"
    Image.new("RGB", (80, 60), "white").save(source)
    _write_raw_layers(raw)
    (raw / "request.json").write_text(json.dumps({"input_sha256": "different"}), encoding="utf-8")

    mismatch = SeedreamAPI().restore_layers({"image_path": str(source), "layers_dir": str(raw), "out_dir": str(out)})
    assert mismatch["success"] is False
    assert "hash mismatch" in mismatch["error"]["message"]
    assert not out.exists()

    (raw / "request.json").unlink()
    out.mkdir()
    existing = SeedreamAPI().restore_layers({"image_path": str(source), "layers_dir": str(raw), "out_dir": str(out)})
    assert existing["success"] is False


def test_restore_layers_reports_insufficient_feature_matches(tmp_path):
    source = tmp_path / "frame.png"
    raw = tmp_path / "split"
    Image.new("RGB", (80, 60), "white").save(source)
    _write_raw_layers(raw)

    result = SeedreamAPI().restore_layers(
        {"image_path": str(source), "layers_dir": str(raw), "out_dir": str(tmp_path / "aligned")}
    )

    assert result["success"] is True
    assert result["data"]["layers"][0]["status"] == "insufficient_matches"
