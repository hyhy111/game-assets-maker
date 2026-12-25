"""Custom-key layer-split submission and result persistence."""

import base64
import json

import pytest

from backend.seedream.client import ArkClient, ArkResponseError, HttpResponse
from backend.seedream.layers import (
    parse_split_response,
    save_split_result,
    submit_layer_split,
)
from backend.seedream.models import LayerSplitRequest


class FakeTransport:
    def __init__(self, response: HttpResponse):
        self._response = response
        self.calls = []

    def request(self, method, url, headers, body, timeout):
        self.calls.append((method, url, headers, body, timeout))
        return self._response


def _split_response() -> HttpResponse:
    body = {
        "created": 1700000000,
        "data": [
            {"b64_json": base64.b64encode(b"base-png").decode(), "size": "1365x768", "z_index": 0},
            {"b64_json": base64.b64encode(b"fg-png").decode(), "size": "948x1106", "z_index": 1},
        ],
        "usage": {"input_images": 1, "generated_images": 2, "total_tokens": 8190},
    }
    return HttpResponse(200, {}, json.dumps(body).encode("utf-8"))


@pytest.mark.parametrize(
    ("provider", "expected_model"),
    [("volcengine", "doubao-seedream-5-5-261028"), ("byteplus", "dola-seedream-5-5-261028")],
)
def test_submit_layer_split_posts_forced_payload_and_parses_usage(provider, expected_model):
    transport = FakeTransport(_split_response())
    client = ArkClient("secret-key", transport=transport, provider=provider)
    request = LayerSplitRequest.from_dict({"prompt": "拆出角色层", "max_images": 16, "size": "2K"})

    result = submit_layer_split(client, request, b"frame-bytes", width=1920, height=1080)

    sent = json.loads(transport.calls[0][3])
    assert sent["model"] == expected_model
    assert sent["layer_decomposition"] is True
    assert sent["layer_decomposition_options"] == {"max_images": 2}
    assert sent["size"] == "1.5K"
    assert sent["response_format"] == "b64_json"
    assert sent["image"].startswith("data:image/png;base64,")
    assert base64.b64decode(sent["image"].split(",", 1)[1]) == b"frame-bytes"

    assert result.usage == {"input_images": 1, "generated_images": 2}
    assert [layer.size for layer in result.layers] == ["1365x768", "948x1106"]
    assert result.pixel_counts == [1365 * 768, 948 * 1106]
    assert [layer.data for layer in result.layers] == [b"base-png", b"fg-png"]


def test_parse_split_response_defaults_usage_when_missing():
    response = {
        "data": [{"b64_json": base64.b64encode(b"x").decode(), "size": "1024x1024"}],
    }
    result = parse_split_response(response)
    assert result.usage == {"input_images": 1, "generated_images": 1}


def test_parse_split_response_rejects_missing_b64():
    with pytest.raises(ArkResponseError, match="b64"):
        parse_split_response({"data": [{"size": "1024x1024"}]})


def test_parse_split_response_rejects_invalid_size():
    response = {"data": [{"b64_json": base64.b64encode(b"x").decode(), "size": "big"}]}
    with pytest.raises(ArkResponseError, match="invalid size"):
        parse_split_response(response)


def test_save_split_result_writes_layers_and_summary(tmp_path):
    result = parse_split_response(json.loads(_split_response().body))
    summary = save_split_result(result, tmp_path)

    assert (tmp_path / "layer-00.png").read_bytes() == b"base-png"
    assert (tmp_path / "layer-01.png").read_bytes() == b"fg-png"
    on_disk = json.loads((tmp_path / "summary.json").read_text(encoding="utf-8"))
    assert on_disk == summary
    assert on_disk["usage"]["generated_images"] == 2
    assert on_disk["layers"] == [
        {"file": "layer-00.png", "size": "1365x768", "pixels": 1365 * 768, "z_index": 0},
        {"file": "layer-01.png", "size": "948x1106", "pixels": 948 * 1106, "z_index": 1},
    ]


def test_save_split_result_preserves_bounding_box(tmp_path):
    response = {
        "data": [
            {"b64_json": base64.b64encode(b"base").decode(), "size": "1365x768", "z_index": 0},
            {
                "b64_json": base64.b64encode(b"fg").decode(),
                "size": "948x1106",
                "z_index": 1,
                "bounding_box": {"absolute": [453, 148, 984, 768], "normalized": [332, 193, 721, 1000]},
            },
        ],
        "usage": {"input_images": 1, "generated_images": 2},
    }
    result = parse_split_response(response)
    summary = save_split_result(result, tmp_path)
    assert summary["layers"][1]["bounding_box"]["absolute"] == [453, 148, 984, 768]
    assert "bounding_box" not in summary["layers"][0]
