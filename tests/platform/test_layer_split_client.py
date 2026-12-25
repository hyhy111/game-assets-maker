"""Mock-transport tests for PlatformClient layer-split endpoints (task 6.1)."""

from __future__ import annotations

import json

import pytest
from platform_test_helpers import ajax_error, ajax_ok

from backend.platform.client import PlatformClient, PlatformError, PlatformUnauthorizedError


class RecordingTransport:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def request(self, method, url, headers, body, timeout):
        self.calls.append((method, url, headers, body, timeout))
        return self.responses.pop(0)


def test_get_layer_split_capabilities_url_method_and_timeout():
    transport = RecordingTransport(
        [ajax_ok({"models": [{"model": "m5.5", "displayName": "5.5", "sizes": ["1K", "auto"]}], "maxImages": 2})]
    )
    client = PlatformClient("http://platform.test/", token="tok", transport=transport)

    data = client.get_layer_split_capabilities()

    assert data["maxImages"] == 2
    assert data["models"][0]["sizes"] == ["1K", "auto"]
    method, url, headers, body, timeout = transport.calls[0]
    assert method == "GET"
    assert url == "http://platform.test/app/image/layer-splits/capabilities"
    assert body is None
    assert headers["Authorization"] == "Bearer tok"
    assert timeout == 30.0


def test_quote_layer_split_url_method_body_and_timeout():
    transport = RecordingTransport([ajax_ok({"quote": 70, "baseCredits": 70, "canSubmit": True})])
    client = PlatformClient("http://platform.test", token="tok", transport=transport)

    data = client.quote_layer_split({"model": "m5.5", "size": "1K"})

    assert data["quote"] == 70
    method, url, _, body, timeout = transport.calls[0]
    assert method == "POST"
    assert url == "http://platform.test/app/image/layer-splits/quote-preview"
    assert json.loads(body.decode("utf-8")) == {"model": "m5.5", "size": "1K"}
    assert timeout == 300.0


def test_split_layer_url_method_body_and_timeout():
    transport = RecordingTransport(
        [ajax_ok({"jobId": "123", "status": "SUCCEEDED", "quote": 70, "layers": [], "error": None})]
    )
    client = PlatformClient("http://platform.test", token="tok", transport=transport)
    payload = {"idemKey": "gam-abc", "model": "m5.5", "prompt": "p", "size": "2K", "image": "999"}

    data = client.split_layer(payload)

    assert data["jobId"] == "123"
    method, url, _, body, timeout = transport.calls[0]
    assert method == "POST"
    assert url == "http://platform.test/app/image/layer-splits"
    assert json.loads(body.decode("utf-8")) == payload
    assert timeout == 300.0


def test_split_layer_business_error_raises_platform_error():
    transport = RecordingTransport([ajax_error(500, "该参数组合暂未定价")])
    client = PlatformClient("http://platform.test", token="tok", transport=transport)

    with pytest.raises(PlatformError) as info:
        client.split_layer({"idemKey": "k", "model": "m", "size": "1K"})
    assert "暂未定价" in info.value.message


def test_layer_split_endpoints_propagate_401():
    transport = RecordingTransport(
        [
            ajax_error(401, "未登录"),
            ajax_error(401, "未登录"),
            ajax_error(401, "未登录"),
        ]
    )
    client = PlatformClient("http://platform.test", token="expired", transport=transport)

    for call in (
        client.get_layer_split_capabilities,
        lambda: client.quote_layer_split({"model": "m", "size": "1K"}),
        lambda: client.split_layer({"idemKey": "k", "model": "m", "size": "1K"}),
    ):
        with pytest.raises(PlatformUnauthorizedError):
            call()
