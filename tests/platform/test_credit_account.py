"""Header credit balance: platform account plus the CLI control operation."""

from __future__ import annotations

from platform_test_helpers import FakeTransport, ajax_error, ajax_ok

from backend.agent_control.server import AgentControlServer
from backend.api.platform_api import PlatformFacade
from backend.main import API
from backend.platform.client import PlatformClient
from backend.platform.config import PlatformConfig

ACCOUNT = {
    "totalAvailable": 1280,
    "buckets": [
        {
            "bucket": {
                "bucketId": "bonus-1",
                "sourceType": "BONUS",
                "totalAmount": 300,
                "remainAmount": 280,
                "effectiveFrom": "2026-12-01 00:00:00",
                "expireTime": "2026-12-31 23:59:59",
                "status": "ACTIVE",
                "skuName": "赠送积分",
            }
        }
    ],
}


def test_client_get_credit_account_hits_the_header_endpoint():
    transport = FakeTransport(lambda m, u, h, b: ajax_ok(ACCOUNT))
    client = PlatformClient("http://platform.test", "token-1", transport=transport)

    assert client.get_credit_account() == ACCOUNT
    method, url, headers, body = transport.last
    assert (method, url, body) == ("GET", "http://platform.test/app/credit/v2/account", None)
    assert headers["Authorization"] == "Bearer token-1"


def _facade(transport: FakeTransport, token: str | None = "token-1") -> PlatformFacade:
    config = PlatformConfig(transport=transport)
    config.set("http://platform.test", token)
    return PlatformFacade(config)


def test_facade_returns_the_header_total_and_flattened_buckets():
    transport = FakeTransport(lambda m, u, h, b: ajax_ok(ACCOUNT))
    result = _facade(transport).credit_account()

    assert result["success"] is True
    assert result["data"]["total_available"] == 1280
    assert result["data"]["buckets"] == [
        {
            "bucket_id": "bonus-1",
            "source_type": "BONUS",
            "total_amount": 300,
            "remain_amount": 280,
            "effective_from": "2026-12-01 00:00:00",
            "expire_time": "2026-12-31 23:59:59",
            "status": "ACTIVE",
            "sku_name": "赠送积分",
        }
    ]


def test_facade_requires_login_without_calling_platform():
    transport = FakeTransport()
    result = _facade(transport, token=None).credit_account()
    assert result["success"] is False
    assert result["error"]["code"] == "PLATFORM_NOT_CONFIGURED"
    assert transport.requests == []


def test_facade_rejects_a_balance_that_is_not_an_integer():
    transport = FakeTransport(lambda m, u, h, b: ajax_ok({"totalAvailable": "1280", "buckets": []}))
    result = _facade(transport).credit_account()
    assert result["success"] is False
    assert result["error"]["code"] == "CREDIT_ACCOUNT_INVALID"


def test_facade_maps_unauthorized_without_a_fallback_balance():
    transport = FakeTransport(lambda m, u, h, b: ajax_error(401, "未登录"))
    result = _facade(transport).credit_account()
    assert result["success"] is False
    assert result["error"]["code"] == "UNAUTHORIZED"
    assert "data" not in result


def test_control_operation_reads_the_running_account():
    class RunningApi:
        def get_credit_account(self):
            return {"success": True, "data": {"total_available": 40, "buckets": []}}

    server = AgentControlServer(None, api=RunningApi(), port=0)
    result = server.operations.execute({"request_id": "balance", "operation": "credit.account", "payload": {}})
    assert result["ok"] is True
    assert result["data"]["total_available"] == 40


def test_control_operation_reports_logged_out_app(monkeypatch, tmp_path):
    monkeypatch.setenv("GAM_CONFIG", str(tmp_path / "config.json"))
    monkeypatch.setenv("GAM_DATA_ROOT", str(tmp_path))
    monkeypatch.setenv("GAM_DATA_MODE", "installed")
    server = AgentControlServer(None, api=API(), port=0)
    result = server.operations.execute({"request_id": "logged-out", "operation": "credit.account", "payload": {}})
    assert result["ok"] is False
    assert result["error"]["code"] == "PLATFORM_NOT_CONFIGURED"


def test_client_get_concurrency_hits_the_account_endpoint():
    transport = FakeTransport(lambda m, u, h, b: ajax_ok({"concurrency": 1}))
    client = PlatformClient("http://platform.test", "token-1", transport=transport)

    assert client.get_concurrency() == {"concurrency": 1}
    method, url, _headers, body = transport.last
    assert (method, url, body) == ("GET", "http://platform.test/app/credit/concurrency", None)


def test_facade_returns_the_parallel_task_limit():
    transport = FakeTransport(lambda m, u, h, b: ajax_ok({"concurrency": 2}))
    result = _facade(transport).credit_concurrency()
    assert result["success"] is True
    assert result["data"] == {"concurrency": 2}


def test_facade_rejects_a_concurrency_that_is_not_a_count():
    transport = FakeTransport(lambda m, u, h, b: ajax_ok({"concurrency": "1"}))
    result = _facade(transport).credit_concurrency()
    assert result["success"] is False
    assert result["error"]["code"] == "CREDIT_CONCURRENCY_INVALID"


def test_control_operation_reads_the_parallel_task_limit():
    class RunningApi:
        def get_credit_concurrency(self):
            return {"success": True, "data": {"concurrency": 1}}

    server = AgentControlServer(None, api=RunningApi(), port=0)
    result = server.operations.execute({"request_id": "parallel", "operation": "credit.concurrency", "payload": {}})
    assert result["ok"] is True
    assert result["data"]["concurrency"] == 1


def test_control_operation_requires_the_application_api():
    server = AgentControlServer(None, api=None, port=0)
    result = server.operations.execute({"request_id": "offline", "operation": "credit.account", "payload": {}})
    assert result["error"]["code"] == "UI_NOT_RUNNING"
