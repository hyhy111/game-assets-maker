"""SeedreamAPI platform-source layer split wiring (task 6.3)."""

from __future__ import annotations

import base64
import io
import json

import pytest
from PIL import Image
from platform_test_helpers import ajax_error, ajax_ok

from backend.api.seedream_api import SeedreamAPI
from backend.platform.config import PlatformConfig
from src.utils.app_config import save_app_config


@pytest.fixture
def config_path(monkeypatch, tmp_path):
    monkeypatch.setenv("GAM_CONFIG", str(tmp_path / "config.json"))
    monkeypatch.setenv("GAM_DATA_ROOT", str(tmp_path))
    monkeypatch.setenv("GAM_DATA_MODE", "installed")
    return tmp_path / "config.json"


def _png_bytes(mode: str, size: tuple[int, int], color) -> bytes:
    img = Image.new(mode, size, color)
    if mode == "RGBA" and color[3] == 0:
        for x in range(20, 44):
            for y in range(20, 44):
                img.putpixel((x, y), (20, 200, 90, 255))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


class FakeLayerHttpTransport:
    """Serves platform HTTP endpoints in-process (no real socket)."""

    def __init__(self, *, quote: int = 64, split_status: str = "SUCCEEDED", cos_mode: bool = False):
        self.quote = quote
        self.split_status = split_status
        self.cos_mode = cos_mode
        self.requests: list[tuple[str, str, dict | None]] = []
        self.cos_form_headers: list[dict] = []
        self.bg_url = "https://ark-cdn.test/bg-layer.png"
        self.fg_url = "https://ark-cdn.test/fg-layer.png"

    def request(self, method, url, headers, body, timeout):
        payload = (
            json.loads(body.decode("utf-8")) if body and headers.get("Content-Type") == "application/json" else None
        )
        self.requests.append((method, url, payload))
        if url.endswith("/app/gen/assets/cos-upload"):
            if not self.cos_mode:
                return ajax_error(404, "COS 直传未开启")
            return ajax_ok(
                {
                    "assetId": "8800123",
                    "uploadUrl": "https://cos-bucket.test/",
                    "contentType": "image/png",
                    "expireSeconds": 900,
                    "fields": {
                        "key": "gen-input/202612/1/8800123.png",
                        "Content-Type": "image/png",
                        "success_action_status": "200",
                        "policy": "pol",
                        "q-signature": "sig",
                    },
                }
            )
        if url == "https://cos-bucket.test/":
            self.cos_form_headers.append(dict(headers))
            from backend.platform.client import HttpResponse

            return HttpResponse(200, {}, b'<PostResponse><ETag>"abc"</ETag></PostResponse>')
        if url.endswith("/app/gen/assets/8800123/cos-complete"):
            return ajax_ok({"assetId": "8800123", "storageType": "cos"})
        if url.endswith("/app/gen/assets"):
            return ajax_ok({"assetId": "8800123"})
        if url.endswith("/app/image/layer-splits/capabilities"):
            return ajax_ok(
                {"models": [{"model": "srv-model-x", "displayName": "模型X", "sizes": ["2K", "auto"]}], "maxImages": 2}
            )
        if url.endswith("/app/image/layer-splits/quote-preview"):
            return ajax_ok(
                {"quote": self.quote, "baseCredits": self.quote, "canSubmit": True, "shortfall": 0, "message": "ok"}
            )
        if url.endswith("/app/image/layer-splits"):
            if self.split_status == "SUCCEEDED":
                return ajax_ok(
                    {
                        "jobId": "123456789",
                        "status": "SUCCEEDED",
                        "quote": self.quote,
                        "error": None,
                        "layers": [
                            {"url": self.bg_url, "size": "64x64", "zIndex": 0},
                            {
                                "url": self.fg_url,
                                "size": "64x64",
                                "zIndex": 1,
                                "boundingBox": {"normalized": [200, 200, 800, 800]},
                            },
                        ],
                    }
                )
            return ajax_ok(
                {
                    "jobId": "123456789",
                    "status": self.split_status,
                    "quote": 0,
                    "layers": [],
                    "error": {"message": "上游参数拒绝，已全额退还"},
                }
            )
        raise AssertionError(f"Unexpected request: {method} {url}")


@pytest.fixture
def fake_download(monkeypatch):
    import backend.platform.layer_split as mod

    class _DL:
        def download(self, url: str) -> bytes:
            if "fg-layer" in url:
                return _png_bytes("RGBA", (64, 64), (0, 0, 0, 0))
            return _png_bytes("RGBA", (64, 64), (10, 20, 30, 255))

    monkeypatch.setattr(mod, "UrllibFallbackTransport", _DL)


class _CustomKeyArkClient:
    payloads = []

    def __init__(self, api_key: str):
        self.api_key = api_key

    def generate_image(self, payload):
        _CustomKeyArkClient.payloads.append(payload)
        return {
            "data": [
                {
                    "b64_json": base64.b64encode(_png_bytes("RGBA", (64, 64), (1, 2, 3, 255))).decode(),
                    "size": "64x64",
                    "z_index": 0,
                },
                {
                    "b64_json": base64.b64encode(_png_bytes("RGBA", (64, 64), (0, 0, 0, 0))).decode(),
                    "size": "64x64",
                    "z_index": 1,
                },
            ],
            "usage": {"input_images": 1, "generated_images": 2},
        }


def _frame(tmp_path, name="frame.png"):
    path = tmp_path / name
    Image.new("RGB", (64, 64), (10, 20, 30)).save(path, format="PNG")
    return path


def _project_frame(project, name="frame_001.png"):
    folder = project / "output" / "01_frames"
    folder.mkdir(parents=True, exist_ok=True)
    return _frame(folder, name)


def test_platform_split_layers_no_longer_unavailable_and_billed_by_quote(config_path, tmp_path, fake_download):
    save_app_config({"seedance": {"api_key": "custom-key"}})
    transport = FakeLayerHttpTransport(quote=64)
    config = PlatformConfig(transport=transport)
    config.set("http://platform.test", "jwt-token")
    _CustomKeyArkClient.payloads = []
    api = SeedreamAPI(client_factory=_CustomKeyArkClient, platform_config=config)

    result = api.split_layers(
        {
            "source": "forfuner-ai",
            "model": "srv-model-x",
            "size": "2K",
            "prompt": "拆出人物",
            "image_path": str(_frame(tmp_path)),
            "out_dir": str(tmp_path / "out"),
        }
    )

    assert result["success"] is True, result
    assert result["billing"] == {"source": "platform", "settled_credits": 64, "charged_credits": 64}
    assert [row["z_index"] for row in result["summary"]["layers"]] == [0, 1]
    assert (tmp_path / "out" / "layer-00.png").is_file()
    assert (tmp_path / "out" / "layer-01.png").is_file()

    urls = [(m, u) for m, u, _ in transport.requests]
    assert ("POST", "http://platform.test/app/gen/assets") in urls
    split_posts = [p for m, u, p in transport.requests if u.endswith("/app/image/layer-splits")]
    assert len(split_posts) == 1
    assert split_posts[0]["model"] == "srv-model-x"
    assert split_posts[0]["size"] == "2K"
    assert split_posts[0]["image"] == "8800123"
    assert split_posts[0]["idemKey"]
    # 自定义 Key 的 Ark 客户端绝不能被平台源调用
    assert _CustomKeyArkClient.payloads == []


def test_platform_split_layers_cos_direct_upload_keeps_str_asset_id(config_path, tmp_path, fake_download):
    save_app_config({"seedance": {"api_key": "custom-key"}})
    transport = FakeLayerHttpTransport(quote=64, cos_mode=True)
    config = PlatformConfig(transport=transport)
    config.set("http://platform.test", "jwt-token")
    api = SeedreamAPI(platform_config=config)

    result = api.split_layers(
        {
            "source": "forfuner-ai",
            "model": "srv-model-x",
            "size": "2K",
            "prompt": "拆出人物",
            "image_path": str(_frame(tmp_path)),
            "out_dir": str(tmp_path / "out"),
        }
    )

    assert result["success"] is True, result
    urls = [(m, u) for m, u, _ in transport.requests]
    assert ("POST", "http://platform.test/app/gen/assets/cos-upload") in urls
    assert ("POST", "https://cos-bucket.test/") in urls
    assert ("POST", "http://platform.test/app/gen/assets/8800123/cos-complete") in urls
    assert ("POST", "http://platform.test/app/gen/assets") not in urls
    # COS 直传请求绝不携带平台 JWT
    assert all("Authorization" not in h for h in transport.cos_form_headers)
    split_posts = [p for m, u, p in transport.requests if u.endswith("/app/image/layer-splits")]
    assert len(split_posts) == 1
    assert split_posts[0]["image"] == "8800123"
    assert isinstance(split_posts[0]["image"], str)


def test_platform_process_layer_frame_success_and_failure(config_path, tmp_path, fake_download):
    save_app_config({"seedance": {"api_key": "custom-key"}})
    transport = FakeLayerHttpTransport(quote=58)
    config = PlatformConfig(transport=transport)
    config.set("http://platform.test", "jwt-token")
    api = SeedreamAPI(platform_config=config)
    project = tmp_path / "proj"
    frame1 = _project_frame(project, "frame_001.png")

    batch = api.begin_layer_batch({"project_path": str(project), "frame_paths": [str(frame1)], "prompt": "p"})
    assert batch["success"] is True
    batch_id = batch["data"]["batch_id"]

    processed = api.process_layer_frame(
        {
            "source": "forfuner-ai",
            "model": "srv-model-x",
            "size": "1K",
            "project_path": str(project),
            "batch_id": batch_id,
            "image_path": str(frame1),
        }
    )
    assert processed["success"] is True, processed
    assert processed["data"]["billing"] == {"source": "platform", "settled_credits": 58, "charged_credits": 58}
    assert processed["data"]["summary"]

    # 另一个项目的帧上游拒绝：返回结构化失败且不含 PLATFORM_SPLIT_UNAVAILABLE
    project2 = tmp_path / "proj2"
    frame2 = _project_frame(project2, "frame_001.png")
    transport.split_status = "FAILED"
    b2 = api.begin_layer_batch({"project_path": str(project2), "frame_paths": [str(frame2)], "prompt": "p"})["data"][
        "batch_id"
    ]
    failed = api.process_layer_frame(
        {
            "source": "forfuner-ai",
            "model": "srv-model-x",
            "size": "1K",
            "project_path": str(project2),
            "batch_id": b2,
            "image_path": str(frame2),
        }
    )
    assert failed["success"] is False
    assert failed["error"]["code"] != "PLATFORM_SPLIT_UNAVAILABLE"
    assert "已全额退还" in failed["error"]["message"]
    assert not (project2 / "output" / "02_layers" / "batches" / b2 / "frame_001").exists()
    manifest2 = json.loads(
        (project2 / "output" / "02_layers" / "batches" / b2 / "manifest.json").read_text(encoding="utf-8")
    )
    assert manifest2["pending_request"] is None


def test_platform_unconfigured_still_returns_platform_not_configured(config_path, tmp_path):
    save_app_config({"seedance": {"api_key": "custom-key"}})
    api = SeedreamAPI(client_factory=_CustomKeyArkClient, platform_config=None)
    r = api.split_layers(
        {
            "source": "forfuner-ai",
            "model": "m",
            "size": "1K",
            "image_path": str(_frame(tmp_path)),
            "out_dir": str(tmp_path / "o"),
        }
    )
    assert r["success"] is False
    assert r["error"]["code"] == "PLATFORM_NOT_CONFIGURED"


def test_custom_key_source_still_uses_api_key_billing_and_formula(config_path, tmp_path):
    save_app_config({"seedance": {"api_key": "custom-key"}})
    transport = FakeLayerHttpTransport()
    config = PlatformConfig(transport=transport)
    config.set("http://platform.test", "jwt-token")
    _CustomKeyArkClient.payloads = []
    api = SeedreamAPI(client_factory=_CustomKeyArkClient, platform_config=config)

    result = api.split_layers(
        {
            "source": "api-key",
            "prompt": "自定义key拆层",
            "image_path": str(_frame(tmp_path)),
            "out_dir": str(tmp_path / "custom-out"),
            "size": "2K",
            "model": "whatever-client-sent",
        }
    )
    assert result["success"] is True
    assert result["billing"]["source"] == "api-key"
    from backend.seedream.layers import layer_split_credits

    assert result["billing"]["settled_credits"] == layer_split_credits(1, [64 * 64, 64 * 64])
    assert result["billing"]["charged_credits"] == 0
    assert _CustomKeyArkClient.payloads[0]["size"] == "1K"
    # 自定义 Key 绝不访问平台拆层接口
    assert not any(u.endswith("/app/image/layer-splits") for _, u, _ in transport.requests)


def test_layer_split_capabilities_and_quote_bridge_methods(config_path):
    save_app_config({"seedance": {}})
    transport = FakeLayerHttpTransport(quote=71)
    config = PlatformConfig(transport=transport)
    config.set("http://platform.test", "jwt-token")
    api = SeedreamAPI(platform_config=config)

    cap = api.layer_split_capabilities()
    assert cap["success"] is True
    assert cap["data"]["maxImages"] == 2
    assert cap["data"]["models"][0]["sizes"] == ["2K", "auto"]
    assert transport.requests[-1][0] == "GET"
    assert transport.requests[-1][1].endswith("/app/image/layer-splits/capabilities")

    q = api.quote_layer_split({"model": "srv-model-x", "size": "2K"})
    assert q["success"] is True
    assert q["data"]["quote"] == 71
    assert transport.requests[-1][2] == {"model": "srv-model-x", "size": "2K"}
    assert transport.requests[-1][1].endswith("/app/image/layer-splits/quote-preview")

    class _ErrTransport:
        def request(self, method, url, headers, body, timeout):
            return ajax_error(500, "该参数组合暂未定价")

    bad_cfg = PlatformConfig(transport=_ErrTransport())
    bad_cfg.set("http://platform.test", "jwt-token")
    api_bad = SeedreamAPI(platform_config=bad_cfg)
    err_q = api_bad.quote_layer_split({"model": "m", "size": "9K"})
    assert err_q["success"] is False
    assert "暂未定价" in err_q["error"]["message"]
