"""PlatformClient COS direct upload 3-step flow and adaptive fallback matrix (task 8.2)."""

from __future__ import annotations

import json
import threading
import types
import urllib.error
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from platform_test_helpers import FakeTransport, ajax_error, ajax_ok

from backend.platform.client import (
    HttpResponse,
    PlatformClient,
    PlatformError,
    PlatformResponseError,
    PlatformUnauthorizedError,
    UrllibTransport,
)

TOKEN = "token-1"
LEGACY_URL = "http://platform.test/app/gen/assets"
APPLY_URL = "http://platform.test/app/gen/assets/cos-upload"
COS_UPLOAD_URL = "https://cos-bucket.test/"
ASSET_ID = "261000000000000001"
COMPLETE_URL = f"http://platform.test/app/gen/assets/{ASSET_ID}/cos-complete"
POLICY_SENTINEL = "SECRET-POLICY-VALUE-SHOULD-NEVER-BE-LOGGED"
SIG_SENTINEL = "signature-deadbeef-should-never-be-logged"


def make_apply(
    *,
    asset_id: str = ASSET_ID,
    upload_url: str = COS_UPLOAD_URL,
    signature: str = SIG_SENTINEL,
    content_type: str = "image/png",
) -> HttpResponse:
    return ajax_ok(
        {
            "assetId": asset_id,
            "uploadUrl": upload_url,
            "contentType": content_type,
            "expireSeconds": 900,
            "fields": {
                "key": f"gen-input/202612/42/{asset_id}.png",
                "Content-Type": content_type,
                "success_action_status": "200",
                "q-sign-algorithm": "sha1",
                "q-ak": "AKIDunit-test",
                "q-key-time": "1700000000;1700000900",
                "policy": POLICY_SENTINEL,
                "q-signature": signature,
            },
        }
    )


def make_complete() -> HttpResponse:
    return ajax_ok(
        {
            "assetId": ASSET_ID,
            "storageType": "cos",
            "uploadStatus": "READY",
            "format": "png",
            "width": 64,
            "height": 64,
            "byteSize": 185,
        }
    )


def cos_xml_error(code: str, message: str, status: int) -> HttpResponse:
    body = (
        f'<?xml version="1.0" encoding="utf-8"?><Error><Code>{code}</Code><Message>{message}</Message></Error>'.encode()
    )
    return HttpResponse(status, {"Content-Type": "application/xml"}, body)


def urls(transport: FakeTransport, target: str) -> list[tuple]:
    return [req for req in transport.requests if req[1] == target]


# ---- happy path ----


def test_cos_three_step_success_duck_typed_transport_without_authorization(png_file):
    apply_count = 0

    def handler(method, url, headers, body):
        nonlocal apply_count
        if url == APPLY_URL:
            apply_count += 1
            assert headers["Authorization"] == f"Bearer {TOKEN}"
            assert json.loads(body.decode("utf-8")) == {
                "byteSize": png_file.stat().st_size,
                "contentType": "image/png",
                "fileName": "input.png",
            }
            return make_apply(signature=f"{SIG_SENTINEL}-{apply_count}")
        if url == COS_UPLOAD_URL:
            assert method == "POST"
            assert "Authorization" not in headers
            assert "Cookie" not in headers
            assert headers["Content-Type"].startswith("multipart/form-data; boundary=")
            assert b'name="file"; filename="input.png"' in body
            assert png_file.read_bytes() in body
            assert POLICY_SENTINEL.encode() in body
            return HttpResponse(200, {}, b'<PostResponse><ETag>"etag-1"</ETag></PostResponse>')
        if url == COMPLETE_URL:
            assert headers["Authorization"] == f"Bearer {TOKEN}"
            assert body == b"{}"
            return make_complete()
        raise AssertionError(f"unexpected request {method} {url}")

    transport = FakeTransport(handler)
    client = PlatformClient("http://platform.test", TOKEN, transport=transport)

    first = client.upload_asset(png_file)
    second = client.upload_asset(png_file)
    assert first["assetId"] == ASSET_ID and isinstance(first["assetId"], str)
    assert first["storageType"] == "cos"
    assert second["assetId"] == ASSET_ID and isinstance(second["assetId"], str)
    assert client._cos_upload_mode is True
    assert len(urls(transport, APPLY_URL)) == 2
    assert len(urls(transport, COS_UPLOAD_URL)) == 2
    assert len(urls(transport, COMPLETE_URL)) == 2
    assert urls(transport, LEGACY_URL) == []


def test_cos_three_step_end_to_end_with_real_urllib_transport(png_file, monkeypatch):
    """真实 UrllibTransport（含 post_form_upload 专用 opener）打本地 HTTP 服务跑通三步。"""
    monkeypatch.setenv("no_proxy", "127.0.0.1,localhost")
    monkeypatch.setenv("NO_PROXY", "127.0.0.1,localhost")
    seen: list[tuple[str, dict, bytes]] = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length)
            seen.append((self.path, dict(self.headers.items()), raw))
            if self.path == "/app/gen/assets/cos-upload":
                port = self.server.server_port
                body = json.dumps(
                    {
                        "code": 200,
                        "data": {
                            "assetId": ASSET_ID,
                            "uploadUrl": f"http://127.0.0.1:{port}/cos-post",
                            "contentType": "image/png",
                            "expireSeconds": 900,
                            "fields": {
                                "key": "gen-input/202612/42/a.png",
                                "Content-Type": "image/png",
                                "success_action_status": "200",
                                "policy": POLICY_SENTINEL,
                                "q-signature": SIG_SENTINEL,
                            },
                        },
                    }
                ).encode("utf-8")
            elif self.path == "/cos-post":
                body = b'<PostResponse><ETag>"e"</ETag></PostResponse>'
            elif self.path == f"/app/gen/assets/{ASSET_ID}/cos-complete":
                assert json.loads(raw.decode("utf-8") or "{}") == {}
                body = json.dumps({"code": 200, "data": {"assetId": ASSET_ID, "storageType": "cos"}}).encode("utf-8")
            else:
                self.send_response(404)
                self.end_headers()
                return
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        client = PlatformClient(f"http://127.0.0.1:{server.server_port}", TOKEN, transport=UrllibTransport())
        result = client.upload_asset(png_file)
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)

    assert result["assetId"] == ASSET_ID and isinstance(result["assetId"], str)
    assert [p for p, _, _ in seen] == [
        "/app/gen/assets/cos-upload",
        "/cos-post",
        f"/app/gen/assets/{ASSET_ID}/cos-complete",
    ]
    assert json.loads(seen[0][2]) == {
        "byteSize": png_file.stat().st_size,
        "contentType": "image/png",
        "fileName": png_file.name,
    }
    cos_headers = {k.lower(): v for k, v in seen[1][1].items()}
    assert "authorization" not in cos_headers
    assert png_file.read_bytes() in seen[1][2]
    # policy 字段出现在表单体内但绝不出现在请求行 URL 中
    assert POLICY_SENTINEL not in seen[1][0]
    assert "Authorization" in {k: v for k, v in seen[0][1].items()}


# ---- allowed fallbacks ----


@pytest.mark.parametrize("kind", ["http_404_json", "http_404_html", "biz_404"])
def test_apply_404_or_business_404_falls_back_and_caches_mode_false(png_file, kind):
    def routed(method, url, headers, body):
        if url == LEGACY_URL:
            return ajax_ok({"assetId": "7788", "storageType": "local"})
        if url == APPLY_URL:
            if kind == "http_404_json":
                return ajax_error(404, "Not Found", status=404)
            if kind == "http_404_html":
                return HttpResponse(404, {"Content-Type": "text/html"}, b"<html>404 Not Found</html>")
            return ajax_error(404, "COS 直传未开启")  # HTTP 200, body code=404（如 us 区未开启）
        raise AssertionError(f"unexpected {url}")

    transport = FakeTransport(routed)
    client = PlatformClient("http://platform.test", TOKEN, transport=transport)

    asset1 = client.upload_asset(png_file)
    assert asset1["assetId"] == "7788" and isinstance(asset1["assetId"], str)
    assert asset1["storageType"] == "local"
    assert client._cos_upload_mode is False
    assert len(urls(transport, APPLY_URL)) == 1
    assert len(urls(transport, LEGACY_URL)) == 1

    asset2 = client.upload_asset(png_file)
    assert asset2["assetId"] == "7788"
    assert len(urls(transport, APPLY_URL)) == 1  # 缓存 False 后不再探测
    assert len(urls(transport, LEGACY_URL)) == 2
    assert urls(transport, COS_UPLOAD_URL) == []


@pytest.mark.parametrize("failure_kind", ["5xx", "url_error", "timeout"])
def test_cos_5xx_or_network_error_retries_once_then_falls_back_without_poisoning_cache(png_file, failure_kind):
    calls = {"apply": 0, "cos": 0, "complete": 0, "legacy": 0}

    def handler(method, url, headers, body):
        if url == APPLY_URL:
            calls["apply"] += 1
            return make_apply(signature=f"sig-attempt-{calls['apply']}")
        if url == COS_UPLOAD_URL:
            calls["cos"] += 1
            if failure_kind == "5xx":
                return cos_xml_error("InternalError", "cos backend busy", 503)
            if failure_kind == "url_error":
                raise urllib.error.URLError("connection reset")
            raise TimeoutError("cos socket timed out")
        if url == COMPLETE_URL:
            calls["complete"] += 1
            return make_complete()
        if url == LEGACY_URL:
            calls["legacy"] += 1
            assert headers["Authorization"] == f"Bearer {TOKEN}"
            return ajax_ok({"assetId": "99001", "storageType": "local"})
        raise AssertionError(f"unexpected {url}")

    transport = FakeTransport(handler)
    client = PlatformClient("http://platform.test", TOKEN, transport=transport)

    asset = client.upload_asset(png_file)
    assert asset["assetId"] == "99001"
    assert calls["apply"] == 2, "网络错误/5xx 应重新申请新签名重试一次"
    assert calls["cos"] == 2
    assert calls["complete"] == 0
    assert calls["legacy"] == 1
    assert client._cos_upload_mode is True, "仅本次回退，不能污染全局 COS 能力缓存"


def test_cos_5xx_then_success_on_retry_succeeds_without_fallback(png_file):
    calls = {"apply": 0, "cos": 0, "complete": 0, "legacy": 0}

    def handler(method, url, headers, body):
        if url == APPLY_URL:
            calls["apply"] += 1
            return make_apply(signature=f"fresh-sig-{calls['apply']}")
        if url == COS_UPLOAD_URL:
            calls["cos"] += 1
            if calls["cos"] == 1:
                return cos_xml_error("SlowDown", "reduce your request rate", 503)
            return HttpResponse(200, {}, b'<PostResponse><ETag>"e2"</ETag></PostResponse>')
        if url == COMPLETE_URL:
            calls["complete"] += 1
            return make_complete()
        if url == LEGACY_URL:
            calls["legacy"] += 1
            return ajax_ok({"assetId": "1"})
        raise AssertionError(f"unexpected {url}")

    transport = FakeTransport(handler)
    client = PlatformClient("http://platform.test", TOKEN, transport=transport)
    asset = client.upload_asset(png_file)
    assert asset["assetId"] == ASSET_ID
    assert calls == {"apply": 2, "cos": 2, "complete": 1, "legacy": 0}
    assert client._cos_upload_mode is True

    # 下一次上传缓存仍为 True，直接走 COS 且成功
    asset2 = client.upload_asset(png_file)
    assert asset2["assetId"] == ASSET_ID
    assert calls["legacy"] == 0


# ---- forbidden fallbacks ----


@pytest.mark.parametrize("status,as_body", [(401, False), (401, True)])
def test_apply_401_never_falls_back(png_file, status, as_body):
    transport = FakeTransport(lambda m, u, h, b: ajax_error(401, "登录已过期", status=200 if as_body else status))
    client = PlatformClient("http://platform.test", TOKEN, transport=transport)
    with pytest.raises(PlatformUnauthorizedError):
        client.upload_asset(png_file)
    assert urls(transport, LEGACY_URL) == []
    assert urls(transport, COS_UPLOAD_URL) == []


@pytest.mark.parametrize(
    "response_factory",
    [
        lambda: ajax_error(500, "图片格式不支持，仅支持 PNG/JPEG/WebP"),
        lambda: ajax_error(500, "图片大小不能超过 10MB"),
        lambda: ajax_error(403, "无权操作该素材"),
    ],
)
def test_apply_parameter_or_permission_rejection_never_falls_back(png_file, response_factory):
    transport = FakeTransport(lambda m, u, h, b: response_factory())
    client = PlatformClient("http://platform.test", TOKEN, transport=transport)
    with pytest.raises(PlatformError) as caught:
        client.upload_asset(png_file)
    assert not isinstance(caught.value, PlatformUnauthorizedError)
    assert urls(transport, LEGACY_URL) == []
    assert urls(transport, COS_UPLOAD_URL) == []


@pytest.mark.parametrize(
    "complete_response",
    [
        ajax_error(500, "图片尺寸不符合要求"),
        ajax_error(500, "实际上传大小与申报不符"),
        ajax_error(404, "素材不存在"),  # complete 的 404 也不能当“接口不存在”回退
        ajax_error(401, "登录已过期"),
    ],
)
def test_complete_errors_never_fall_back(png_file, complete_response):
    def handler(method, url, headers, body):
        if url == APPLY_URL:
            return make_apply()
        if url == COS_UPLOAD_URL:
            return HttpResponse(200, {}, b"<PostResponse/>")
        if url == COMPLETE_URL:
            return complete_response
        raise AssertionError(f"unexpected {url}")

    transport = FakeTransport(handler)
    client = PlatformClient("http://platform.test", TOKEN, transport=transport)
    with pytest.raises(PlatformError):
        client.upload_asset(png_file)
    assert len(urls(transport, APPLY_URL)) == 1
    assert len(urls(transport, COS_UPLOAD_URL)) == 1
    assert len(urls(transport, COMPLETE_URL)) == 1
    assert urls(transport, LEGACY_URL) == []


@pytest.mark.parametrize(
    "cos_response",
    [
        cos_xml_error("EntityTooLarge", "Your proposed upload exceeds the maximum allowed size", 400),
        cos_xml_error("SignatureDoesNotMatch", "The Signature you specified is invalid", 403),
        HttpResponse(302, {"Location": "https://evil.example.com/"}, b"redirect"),
    ],
)
def test_cos_4xx_or_3xx_never_retries_or_falls_back_and_never_leaks_policy(png_file, caplog, cos_response):
    transport = FakeTransport(
        lambda m, u, h, b: (
            make_apply() if u == APPLY_URL else (cos_response if u == COS_UPLOAD_URL else make_complete())
        )
    )
    client = PlatformClient("http://platform.test", TOKEN, transport=transport)
    with caplog.at_level("DEBUG"), pytest.raises(PlatformError) as caught:
        client.upload_asset(png_file)
    assert urls(transport, LEGACY_URL) == []
    assert len(urls(transport, COS_UPLOAD_URL)) == 1, "COS 4xx/3xx 不重试"
    assert urls(transport, COMPLETE_URL) == []
    assert POLICY_SENTINEL not in str(caught.value)
    assert SIG_SENTINEL not in str(caught.value)
    assert TOKEN not in str(caught.value)
    assert POLICY_SENTINEL not in caplog.text
    assert SIG_SENTINEL not in caplog.text
    assert TOKEN not in caplog.text


def test_malformed_apply_success_payload_is_not_silently_rewritten(png_file):
    transport = FakeTransport(
        lambda m, u, h, b: ajax_ok({"assetId": ASSET_ID, "uploadUrl": COS_UPLOAD_URL, "fields": {}})
    )
    client = PlatformClient("http://platform.test", TOKEN, transport=transport)
    with pytest.raises(PlatformResponseError):
        client.upload_asset(png_file)
    assert urls(transport, LEGACY_URL) == []


# ---- three business callers all receive str assetId ----


def test_three_business_callers_receive_string_asset_id_from_cos(png_file, monkeypatch, tmp_path):
    from backend.platform.layer_split import platform_split_frame
    from backend.seedance.manager import SeedanceTaskManager
    from backend.seedream.manager import SeedreamBatchManager

    def handler(method, url, headers, body):
        if url == APPLY_URL:
            return make_apply()
        if url == COS_UPLOAD_URL:
            return HttpResponse(200, {}, b"<PostResponse/>")
        if url == COMPLETE_URL:
            return make_complete()
        raise AssertionError(f"unexpected {url}")

    transport = FakeTransport(handler)
    client = PlatformClient("http://platform.test", TOKEN, transport=transport)

    # 1) 视频首尾帧（SeedanceManager._upload_platform_asset）
    video_asset_id = SeedanceTaskManager._upload_platform_asset(types.SimpleNamespace(_platform=client), png_file)
    assert isinstance(video_asset_id, str) and video_asset_id == ASSET_ID

    # 2) 图片参考图（SeedreamManager._build_platform_payload）
    request = types.SimpleNamespace(
        model="pro",
        prompt="一只猫",
        ratio="1:1",
        resolution="2K",
        reference_image=str(png_file),
        transparent_background=False,
    )
    image_payload = SeedreamBatchManager._build_platform_payload(types.SimpleNamespace(_platform=client), request)
    assert isinstance(image_payload["image"], str) and image_payload["image"] == ASSET_ID

    # 3) 图层拆分（platform_split_frame）
    captured: list[dict] = []

    def fake_split(payload):
        captured.append(payload)
        return {"status": "SUCCEEDED", "jobId": "j1", "quote": 10, "layers": [{"url": "u"}]}

    monkeypatch.setattr(client, "split_layer", fake_split)
    monkeypatch.setattr("backend.platform.layer_split._build_layer_items", lambda entries, transport=None: ["layer"])
    monkeypatch.setattr(
        "backend.platform.layer_split.save_split_result",
        lambda result, out: {"layers": [{"z_index": 0}, {"z_index": 1}]},
    )
    platform_split_frame(client, png_file, model="m", size="2K", prompt="拆层", out_dir=tmp_path)
    assert captured and isinstance(captured[0]["image"], str) and captured[0]["image"] == ASSET_ID
