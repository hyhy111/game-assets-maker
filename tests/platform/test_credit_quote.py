"""Prompt-box credit quote: the same request the create page shows as 预计消耗."""

from __future__ import annotations

import json

from platform_test_helpers import FakeTransport, ajax_ok

from backend.agent_control.server import AgentControlServer
from backend.api.platform_api import PlatformFacade
from backend.platform.client import PlatformClient
from backend.platform.config import PlatformConfig

IMAGE_QUOTE = {
    "quote": 110,
    "canSubmit": True,
    "message": "",
    "bonusPayment": 0,
    "generalPayment": 110,
    "reasonCode": None,
    "reasonCodes": [],
}


def test_client_posts_the_prompt_box_image_quote():
    transport = FakeTransport(lambda m, u, h, b: ajax_ok(IMAGE_QUOTE))
    client = PlatformClient("http://platform.test", "token-1", transport=transport)

    assert client.quote_credit("image", {"model": "doubao-seedream-5-0-pro-260628", "size": "2K"}) == IMAGE_QUOTE
    method, url, headers, body = transport.last
    assert (method, url) == ("POST", "http://platform.test/app/credit/v2/quote/image")
    assert headers["Authorization"] == "Bearer token-1"
    assert json.loads(body.decode("utf-8")) == {"model": "doubao-seedream-5-0-pro-260628", "size": "2K"}


def test_facade_multiplies_the_image_unit_by_count():
    transport = FakeTransport(lambda m, u, h, b: ajax_ok(IMAGE_QUOTE))
    config = PlatformConfig(transport=transport)
    config.set("http://platform.test", "token-1")
    result = PlatformFacade(config).credit_quote(
        {"kind": "image", "model": "doubao-seedream-5-0-pro-260628", "size": "2K", "count": 2}
    )

    assert result["success"] is True
    assert result["data"]["quote"] == 110
    assert result["data"]["total"] == 220
    assert result["data"]["can_submit"] is True
    assert result["data"]["general_payment"] == 110


def test_facade_posts_the_video_quote_with_audio():
    transport = FakeTransport(lambda m, u, h, b: ajax_ok({**IMAGE_QUOTE, "quote": 80, "generalPayment": 80}))
    config = PlatformConfig(transport=transport)
    config.set("http://platform.test", "token-1")
    result = PlatformFacade(config).credit_quote(
        {
            "kind": "video",
            "model": "doubao-seedance-2-0-mini-260615",
            "resolution": "720p",
            "ratio": "16:9",
            "duration": 4,
            "generate_audio": True,
        }
    )

    assert result["data"]["total"] == 80
    sent = json.loads(transport.last[3].decode("utf-8"))
    assert transport.last[1] == "http://platform.test/app/credit/v2/quote/video"
    assert sent["generate_audio"] is True
    assert sent["content"] == [{"type": "text", "text": "quote"}]
    assert sent["duration"] == 4


def test_facade_requires_login_without_calling_platform():
    transport = FakeTransport()
    config = PlatformConfig(transport=transport)
    config.set("http://platform.test", None)
    result = PlatformFacade(config).credit_quote({"kind": "image", "model": "m", "size": "2K"})
    assert result["error"]["code"] == "PLATFORM_NOT_CONFIGURED"
    assert transport.requests == []


def test_facade_rejects_a_video_quote_without_the_audio_switch():
    transport = FakeTransport()
    config = PlatformConfig(transport=transport)
    config.set("http://platform.test", "token-1")
    result = PlatformFacade(config).credit_quote(
        {"kind": "video", "model": "m", "resolution": "720p", "ratio": "16:9", "duration": 4}
    )
    assert result["error"]["code"] == "INPUT_INVALID"
    assert transport.requests == []


def test_control_operation_returns_the_displayed_total():
    class RunningApi:
        def get_credit_quote(self, spec):
            assert spec["size"] == "2K"
            return {"success": True, "data": {"quote": 110, "count": 1, "total": 110, "can_submit": True}}

    server = AgentControlServer(None, api=RunningApi(), port=0)
    result = server.operations.execute(
        {
            "request_id": "quote",
            "operation": "credit.quote",
            "payload": {"kind": "image", "model": "doubao-seedream-5-0-pro-260628", "size": "2K", "count": 1},
        }
    )
    assert result["ok"] is True
    assert result["data"]["total"] == 110
