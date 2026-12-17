"""Credit formula for layer splitting: per official Ark billing, in credits."""

import pytest

from backend.seedream.layers import (
    layer_split_credits,
    layer_split_precharge,
    output_image_credits,
)


class TestOutputImageCredits:
    @pytest.mark.parametrize(
        ("pixels", "credits"),
        [
            (1280 * 720, 25),  # 720p
            (1365 * 768, 25),  # 1K base from a real split
            (1920 * 1080, 25),  # 1080p cap boundary is still the low tier
            (2_610_000, 25),  # exact tier boundary
            (2_610_001, 90),
            (2560 * 1440, 90),
            (4_630_000, 90),
            (4_630_001, 150),
            (3840 * 2160, 150),  # 4K
        ],
    )
    def test_pixel_tiers(self, pixels, credits):
        assert output_image_credits(pixels) == credits

    def test_rejects_non_positive_pixels(self):
        with pytest.raises(ValueError):
            output_image_credits(0)


class TestLayerSplitCredits:
    def test_two_outputs_same_tier(self):
        # 720p frame: 1 input + base + foreground, both <=2.61MP.
        assert layer_split_credits(1, [1365 * 768, 948 * 1106]) == 60

    def test_per_image_tier_settlement(self):
        # Base and layer land in different tiers: priced per image, then summed.
        assert layer_split_credits(1, [2048 * 2048, 1024 * 1024]) == 10 + 90 + 25

    def test_fewer_outputs_than_cap_settles_lower(self):
        # Pre-deduct 60, model returned one output: settle 35, refund 25.
        settled = layer_split_credits(1, [1365 * 768])
        assert settled == 35
        assert layer_split_precharge() - settled == 25

    def test_failed_task_bills_nothing(self):
        assert layer_split_credits(0, []) == 0

    def test_4k_frame_worst_case(self):
        # Above the import cap (defense in depth): 1 input + 2 outputs at 150.
        assert layer_split_credits(1, [3840 * 2160, 3840 * 2160]) == 310


class TestLayerSplitPrecharge:
    def test_precharge_is_60_under_1080p_cap(self):
        assert layer_split_precharge() == 60
