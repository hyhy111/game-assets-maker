"""SeedreamAPI.split_layers: server-enforced entry for step-2 AI matting."""

import base64

import pytest
from PIL import Image

from backend.api.seedream_api import SeedreamAPI
from src.utils.app_config import save_app_config


@pytest.fixture
def config_path(monkeypatch, tmp_path):
    monkeypatch.setenv("GAM_CONFIG", str(tmp_path / "config.json"))
    monkeypatch.setenv("GAM_DATA_ROOT", str(tmp_path))
    monkeypatch.setenv("GAM_DATA_MODE", "installed")
    return tmp_path / "config.json"


class _FakeSplitClient:
    instances = []

    def __init__(self, api_key: str):
        self.api_key = api_key
        self.payloads = []
        _FakeSplitClient.instances.append(self)

    def generate_image(self, payload):
        self.payloads.append(payload)
        return {
            "data": [
                {"b64_json": base64.b64encode(b"base-png").decode(), "size": "1365x768", "z_index": 0},
                {"b64_json": base64.b64encode(b"fg-png").decode(), "size": "948x1106", "z_index": 1},
            ],
            "usage": {"input_images": 1, "generated_images": 2, "total_tokens": 8190},
        }


def _frame(path, width=1280, height=720):
    Image.new("RGB", (width, height), (40, 160, 60)).save(path)


def test_split_layers_custom_key_success(config_path, tmp_path):
    save_app_config({"seedance": {"api_key": "secret-key"}})
    _FakeSplitClient.instances = []
    frame = tmp_path / "frame.png"
    _frame(frame)
    out_dir = tmp_path / "split"
    api = SeedreamAPI(client_factory=_FakeSplitClient)

    result = api.split_layers(
        {
            "prompt": "拆出角色层",
            "image_path": str(frame),
            "out_dir": str(out_dir),
            "max_images": 16,
            "size": "2K",
        }
    )

    assert result["success"] is True
    assert result["summary"]["usage"] == {"input_images": 1, "generated_images": 2}
    assert result["summary"]["layers"] == [
        {"file": "layer-00.png", "size": "1365x768", "pixels": 1365 * 768, "z_index": 0},
        {"file": "layer-01.png", "size": "948x1106", "pixels": 948 * 1106, "z_index": 1},
    ]
    assert (out_dir / "layer-00.png").read_bytes() == b"base-png"
    assert (out_dir / "layer-01.png").read_bytes() == b"fg-png"
    assert result["billing"] == {"source": "api-key", "settled_credits": 90, "charged_credits": 0}

    payload = _FakeSplitClient.instances[0].payloads[0]
    assert payload["layer_decomposition"] is True
    assert payload["layer_decomposition_options"] == {"max_images": 2}
    assert payload["size"] == "1K"


def test_split_layers_requires_api_key(config_path, tmp_path):
    save_app_config({"seedance": {}})
    frame = tmp_path / "frame.png"
    _frame(frame)
    api = SeedreamAPI(client_factory=_FakeSplitClient)

    result = api.split_layers({"image_path": str(frame), "out_dir": str(tmp_path / "split")})

    assert result["success"] is False
    assert result["error"]["code"] == "API_KEY_NOT_CONFIGURED"


def test_split_layers_platform_source_rejected_until_platform_ready(config_path, tmp_path):
    save_app_config({"seedance": {"api_key": "secret-key"}})
    frame = tmp_path / "frame.png"
    _frame(frame)
    api = SeedreamAPI(client_factory=_FakeSplitClient)

    result = api.split_layers({"source": "forfuner-ai", "image_path": str(frame), "out_dir": str(tmp_path / "split")})

    assert result["success"] is False
    assert result["error"]["code"] in {"PLATFORM_NOT_CONFIGURED", "PLATFORM_SPLIT_UNAVAILABLE"}


def test_split_layers_missing_frame(config_path, tmp_path):
    save_app_config({"seedance": {"api_key": "secret-key"}})
    api = SeedreamAPI(client_factory=_FakeSplitClient)

    result = api.split_layers({"image_path": str(tmp_path / "none.png"), "out_dir": str(tmp_path / "split")})

    assert result["success"] is False
    assert result["error"]["code"] == "IMAGE_NOT_FOUND"


def test_split_layers_rejects_frame_above_1080p(config_path, tmp_path):
    save_app_config({"seedance": {"api_key": "secret-key"}})
    frame = tmp_path / "frame.png"
    _frame(frame, width=2560, height=1440)
    api = SeedreamAPI(client_factory=_FakeSplitClient)

    result = api.split_layers({"image_path": str(frame), "out_dir": str(tmp_path / "split")})

    assert result["success"] is False
    assert result["error"]["code"] == "INVALID_REQUEST"
    assert not (tmp_path / "split").exists()
