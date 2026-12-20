"""PlatformClient endpoint coverage: success / business error / 401 per endpoint."""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from platform_test_helpers import FakeTransport, ajax_error, ajax_ok, json_response

from backend.platform.client import (
    PlatformClient,
    PlatformError,
    PlatformResponseError,
    PlatformUnauthorizedError,
    UrllibTransport,
    new_idem_key,
)


def make_client(transport: FakeTransport) -> PlatformClient:
    return PlatformClient("http://platform.test", "token-1", transport=transport)


def test_new_idem_key_format_and_uniqueness():
    keys = {new_idem_key() for _ in range(50)}
    assert len(keys) == 50
    for key in keys:
        assert key.startswith("gam-")
        assert len(key) <= 64


def test_upload_asset_posts_multipart_and_returns_asset_id(png_file):
    """老后端（无 /cos-upload，返回 HTTP 404）自动回退老 multipart 上传。"""

    def handler(method, url, headers, body):
        if url.endswith("/app/gen/assets/cos-upload"):
            return ajax_error(404, "Not Found", status=404)
        return ajax_ok({"assetId": "7788", "format": "png", "width": 64, "height": 64})

    transport = FakeTransport(handler)
    client = make_client(transport)
    asset = client.upload_asset(png_file)

    method, url, headers, body = transport.last
    assert method == "POST"
    assert url == "http://platform.test/app/gen/assets"
    assert headers["Authorization"] == "Bearer token-1"
    assert headers["Content-Type"].startswith("multipart/form-data; boundary=")
    assert b'name="file"; filename="input.png"' in body
    assert asset["assetId"] == "7788"
    assert client._cos_upload_mode is False

    # 第二次上传直接走老通道，不再探测 cos-upload
    transport.requests.clear()
    client.upload_asset(png_file)
    assert len(transport.requests) == 1
    assert transport.last[1] == "http://platform.test/app/gen/assets"


@pytest.mark.parametrize("redirect_status", [302, 303])
def test_post_form_upload_never_sends_authorization_orders_file_last_and_ignores_redirect(
    tmp_path, monkeypatch, redirect_status
):
    monkeypatch.setenv("no_proxy", "127.0.0.1,localhost")
    monkeypatch.setenv("NO_PROXY", "127.0.0.1,localhost")
    received: list[tuple[str, dict, bytes]] = []
    redirect_hits: list[str] = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length)
            if self.path == "/redirect-target":
                redirect_hits.append(self.path)
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b"redirected")
                return
            received.append((self.path, dict(self.headers.items()), raw))
            self.send_response(redirect_status)
            self.send_header("Location", f"http://127.0.0.1:{self.server.server_port}/redirect-target")
            self.send_header("Content-Length", "0")
            self.end_headers()

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        url = f"http://127.0.0.1:{server.server_port}/"
        fields = {
            "key": "gen-input/202612/1/2.png",
            "Content-Type": "image/png",
            "success_action_status": "200",
            "policy": "eyJleHBpcmF0aW9uIjoidGVzdCJ9",
            "q-signature": "deadbeef",
        }
        data = b"\x89PNG\r\n\x1a\n" + b"payload-bytes" * 32
        resp = UrllibTransport().post_form_upload(
            url, fields, "file", "input.png", "image/png", data, 10.0
        )
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)

    assert resp.status == redirect_status
    assert len(received) == 1, "客户端必须只发 1 次请求，不跟随 302/303"
    assert redirect_hits == []

    _path, headers, body = received[0]
    lower_headers = {k.lower(): v for k, v in headers.items()}
    assert "authorization" not in lower_headers
    assert "cookie" not in lower_headers
    content_type = lower_headers["content-type"]
    assert content_type.startswith("multipart/form-data; boundary=")
    boundary = content_type.split("boundary=", 1)[1].encode()

    raw_parts = body.split(b"--" + boundary)
    parts = [p for p in raw_parts[1:-1] if p not in (b"\r\n", b"--\r\n")]
    assert len(parts) == len(fields) + 1
    for part, (name, value) in zip(parts[:-1], fields.items()):
        assert f'name="{name}"\r\n'.encode() in part
        assert not name.encode() == b"file"
        assert part.endswith(f"\r\n\r\n{value}\r\n".encode())
    last = parts[-1]
    assert b'name="file"; filename="input.png"\r\n' in last
    assert b"Content-Type: image/png\r\n\r\n" in last
    assert last.endswith(b"\r\n\r\n" + data + b"\r\n")


def test_upload_asset_rejects_oversized_file(tmp_path, monkeypatch):
    from backend.platform import client as client_module

    monkeypatch.setattr(client_module, "_MAX_ASSET_BYTES", 10)
    transport = FakeTransport()
    client = make_client(transport)
    oversized = tmp_path / "big.png"
    oversized.write_bytes(b"x" * 64)
    with pytest.raises(ValueError, match="10 MB"):
        client.upload_asset(oversized)


def test_quote_video_hits_preview_endpoint():
    transport = FakeTransport(lambda m, u, h, b: ajax_ok({"quote": 100, "baseCredits": 80, "multiplier": 1.25}))
    client = make_client(transport)
    body = {
        "model": "doubao-seedance-2-0-260128",
        "content": [{"type": "text", "text": "quote"}],
        "resolution": "720p",
        "ratio": "16:9",
        "duration": 5,
        "generate_audio": False,
    }
    data = client.quote_video(body)
    assert data["quote"] == 100
    method, url, headers, payload = transport.last
    assert (method, url) == ("POST", "http://platform.test/app/gen/jobs/quote-preview")
    assert json.loads(payload.decode("utf-8"))["model"] == "doubao-seedance-2-0-260128"


def test_create_video_job_returns_job_fields():
    transport = FakeTransport(
        lambda m, u, h, b: ajax_ok(
            {"jobId": "9001", "status": "QUEUED", "quote": 500, "quoteDetail": "{}", "idemReplay": False}
        )
    )
    client = make_client(transport)
    data = client.create_video_job({"idemKey": "gam-x", "model": "m", "content": []})
    assert data["jobId"] == "9001"
    assert transport.last[0] == "POST" and transport.last[1] == "http://platform.test/app/gen/jobs"


def test_get_job_quotes_job_id():
    transport = FakeTransport(lambda m, u, h, b: ajax_ok({"jobId": "9001", "status": "RUNNING"}))
    client = make_client(transport)
    client.get_job("9001")
    assert transport.last[0] == "GET"
    assert transport.last[1] == "http://platform.test/app/gen/jobs/9001"


def test_cancel_job_posts_to_cancel_path():
    transport = FakeTransport(lambda m, u, h, b: ajax_ok({"jobId": "9001", "status": "CANCELLED"}))
    client = make_client(transport)
    client.cancel_job("9001")
    assert transport.last[0] == "POST"
    assert transport.last[1] == "http://platform.test/app/gen/jobs/9001/cancel"


def test_generate_image_uses_sync_endpoint():
    transport = FakeTransport(
        lambda m, u, h, b: ajax_ok({"jobId": "42", "status": "SUCCEEDED", "quote": 30, "images": [], "error": None})
    )
    client = make_client(transport)
    client.generate_image({"idemKey": "gam-y", "model": "m", "prompt": "p", "size": "1k"})
    assert transport.last[0] == "POST"
    assert transport.last[1] == "http://platform.test/app/image/generations"


def test_business_error_raises_platform_error_with_message():
    transport = FakeTransport(lambda m, u, h, b: ajax_error(500, "该参数组合暂未定价"))
    client = make_client(transport)
    with pytest.raises(PlatformError) as caught:
        client.create_video_job({"idemKey": "k"})
    assert caught.value.message == "该参数组合暂未定价"
    assert not isinstance(caught.value, PlatformUnauthorizedError)


def test_401_raises_unauthorized():
    transport = FakeTransport(lambda m, u, h, b: ajax_error(401, "未登录"))
    client = make_client(transport)
    with pytest.raises(PlatformUnauthorizedError):
        client.get_job("9001")


def test_success_without_data_object_raises_response_error():
    transport = FakeTransport(lambda m, u, h, b: ajax_ok({}))
    client = make_client(transport)
    with pytest.raises(PlatformResponseError):
        client.get_job("9001")


def test_download_artifact_returns_bytes_on_success():
    transport = FakeTransport(lambda m, u, h, b: _binary(b"mp4-bytes"))
    client = make_client(transport)
    content = client.download_artifact("9001")
    assert content == b"mp4-bytes"
    assert transport.last[0] == "GET"
    assert transport.last[1] == "http://platform.test/app/artifact/9001/download"


def _binary(content: bytes):
    from backend.platform.client import HttpResponse

    return HttpResponse(200, {"Content-Type": "video/mp4"}, content)


def test_download_artifact_maps_expiry_error():
    transport = FakeTransport(lambda m, u, h, b: json_response({"code": 500, "msg": "成品已过有效期"}, status=410))
    client = make_client(transport)
    with pytest.raises(PlatformError) as caught:
        client.download_artifact("9001")
    assert caught.value.status == 410
    assert "过期" in caught.value.message


def test_download_artifact_401_raises_unauthorized():
    transport = FakeTransport(lambda m, u, h, b: json_response({"code": 401, "msg": "未登录"}, status=401))
    client = make_client(transport)
    with pytest.raises(PlatformUnauthorizedError):
        client.download_artifact("9001")


def test_token_updates_apply_to_subsequent_requests():
    transport = FakeTransport(lambda m, u, h, b: ajax_ok({"jobId": "1", "status": "QUEUED"}))
    client = make_client(transport)
    client.set_token("token-2")
    client.get_job("1")
    assert transport.last_authorization() == "Bearer token-2"
    client.set_token(None)
    client.get_job("1")
    assert transport.last_authorization() is None


def test_upload_asset_rejects_exactly_the_limit(tmp_path, monkeypatch):
    """恰好等于上限也拒：三处阈值统一用 >=。

    此前客户端预检用 > 而另两处用 >=，恰好 10MB 的图会被客户端放行、再被服务端拒绝。
    """
    from backend.platform import client as client_module

    monkeypatch.setattr(client_module, "_MAX_ASSET_BYTES", 10)
    client = make_client(FakeTransport())
    exact = tmp_path / "exact.png"
    exact.write_bytes(b"x" * 10)
    with pytest.raises(ValueError, match="10 MB"):
        client.upload_asset(exact)
