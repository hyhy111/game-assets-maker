"""Layer-split request model: server-enforced max_images and size mapping."""

import pytest

from backend.seedream.models import (
    LAYER_SPLIT_MAX_IMAGES,
    LayerSplitRequest,
    layer_split_size,
)


class TestLayerSplitSize:
    def test_720p_maps_to_1k(self):
        assert layer_split_size(1280, 720) == "1K"
        assert layer_split_size(720, 1280) == "1K"

    def test_below_720_maps_to_1k(self):
        assert layer_split_size(854, 480) == "1K"

    def test_1080p_maps_to_1_5k(self):
        assert layer_split_size(1920, 1080) == "1.5K"
        assert layer_split_size(1080, 1920) == "1.5K"
        assert layer_split_size(1080, 1080) == "1.5K"

    def test_above_1080p_rejected(self):
        with pytest.raises(ValueError, match="1080p"):
            layer_split_size(3840, 2160)
        with pytest.raises(ValueError, match="1080p"):
            layer_split_size(1440, 2560)


class TestLayerSplitRequest:
    def test_caller_cannot_override_limits(self):
        request = LayerSplitRequest.from_dict(
            {
                "prompt": "拆出角色层",
                "max_images": 16,
                "size": "2K",
                "layer_decomposition": False,
            }
        )
        payload = request.to_ark_payload(width=1920, height=1080)
        assert payload["size"] == "1.5K"
        assert payload["layer_decomposition"] is True
        assert payload["layer_decomposition_options"] == {"max_images": LAYER_SPLIT_MAX_IMAGES}
        assert payload["layer_decomposition_options"]["max_images"] == 2

    def test_payload_shape(self):
        payload = LayerSplitRequest(prompt="拆出角色层").to_ark_payload(width=1280, height=720)
        assert payload["model"] == "doubao-seedream-5-5-261028"
        assert payload["size"] == "1K"
        assert payload["output_format"] == "png"
        assert payload["watermark"] is False
        assert payload["layer_decomposition"] is True

    def test_from_dict_rejects_non_object(self):
        with pytest.raises(ValueError):
            LayerSplitRequest.from_dict("not-a-dict")
