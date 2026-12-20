"""Small HTTP client for the ForFuner platform (ruoyi-app) generation APIs.

Follows the transport pattern of backend.seedance.client: the transport keeps
non-success responses so the client can classify errors itself. All endpoints
speak RuoYi AjaxResult ({code, msg, data}); code !== 200 raises PlatformError,
HTTP/body 401 raises PlatformUnauthorizedError so callers can trigger re-login.
"""

from __future__ import annotations

import json
import logging
import mimetypes
import re
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol
from uuid import uuid4

from backend.http_tls import create_ssl_context
from backend.platform.trace import trace_failure, trace_success
from src.utils.diagnostics import logged_urlopen, record_job_failure, record_network_error

_logger = logging.getLogger(__name__)

_DEFAULT_TIMEOUT_SECONDS = 30.0
_IMAGE_GENERATION_TIMEOUT_SECONDS = 1500.0  # sync endpoint can hold minutes
# 与 image_input.MAX_IMAGE_BYTES 同值同语义（服务端 GenAssetService 也是 10MB）
_MAX_ASSET_BYTES = 10 * 1024 * 1024


class _CosCapabilityUnavailable(Exception):
    """COS apply endpoint is missing (HTTP 404) or disabled (business code 404)."""


class _CosTransientUploadError(Exception):
    """COS form POST hit a network error/timeout or HTTP 5xx; eligible for one retry then fallback."""

    def __init__(self, cos_key: str, detail: str) -> None:
        self.cos_key = cos_key
        self.detail = detail
        super().__init__(detail)


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Return 3xx responses directly instead of following redirects."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _encode_multipart_form(
    fields: dict[str, str], file_field: str, filename: str, content_type: str, data: bytes
) -> tuple[bytes, str]:
    """Encode COS POST form: fields in dict order first, file part last with filename + Content-Type."""
    boundary = uuid4().hex
    safe_name = str(filename).replace("\r", "").replace("\n", "").replace('"', "_") or "image"
    chunks: list[bytes] = []
    for name, value in fields.items():
        safe_field = str(name).replace("\r", "").replace("\n", "").replace('"', "_")
        text_value = str(value).replace("\r", "").replace("\n", "")
        chunks.append(
            (
                f"--{boundary}\r\n"
                f'Content-Disposition: form-data; name="{safe_field}"\r\n'
                f"\r\n"
                f"{text_value}\r\n"
            ).encode("utf-8")
        )
    chunks.append(
        (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="{file_field}"; filename="{safe_name}"\r\n'
            f"Content-Type: {content_type}\r\n\r\n"
        ).encode("utf-8")
        + data
        + b"\r\n"
    )
    chunks.append(f"--{boundary}--\r\n".encode("ascii"))
    return b"".join(chunks), f"multipart/form-data; boundary={boundary}"


def _cos_error_summary(response: HttpResponse) -> tuple[str, str]:
    """Extract COS XML <Code>/<Message> (truncated to 200 chars) without touching request fields/policy."""
    text = response.body[:65536].decode("utf-8", errors="replace")
    code = ""
    message = ""
    stripped = text.lstrip()
    if stripped.startswith("<"):
        try:
            root = ET.fromstring(stripped)
            for child in root.iter():
                tag = child.tag.rsplit("}", 1)[-1] if isinstance(child.tag, str) else ""
                value = (child.text or "").strip()
                if tag == "Code" and value and not code:
                    code = value
                elif tag == "Message" and value and not message:
                    message = value
        except ET.ParseError:
            pass
    if not code:
        match = re.search(r"<Code>\s*([^<]+?)\s*</Code>", text)
        code = match.group(1) if match else f"HTTP_{response.status}"
    if not message:
        match = re.search(r"<Message>\s*([^<]+?)\s*</Message>", text)
        if match:
            message = match.group(1)
        elif not code.startswith("HTTP_"):
            message = text.strip()[:200]
    return code[:200], message[:200]


@dataclass(frozen=True, slots=True)
class HttpResponse:
    status: int
    headers: dict[str, str]
    body: bytes


class HttpTransport(Protocol):
    def request(
        self, method: str, url: str, headers: dict[str, str], body: bytes | None, timeout: float
    ) -> HttpResponse: ...


class UrllibTransport:
    """HTTP transport that preserves non-success responses for the client."""

    def request(
        self, method: str, url: str, headers: dict[str, str], body: bytes | None, timeout: float
    ) -> HttpResponse:
        request = urllib.request.Request(url, data=body, headers=headers, method=method)
        try:
            with logged_urlopen(request, timeout=timeout, context=create_ssl_context()) as response:
                return HttpResponse(response.status, dict(response.headers.items()), response.read())
        except urllib.error.HTTPError as error:
            return HttpResponse(error.code, dict(error.headers.items()) if error.headers else {}, error.read())

    def post_form_upload(
        self,
        url: str,
        fields: dict[str, str],
        file_field: str,
        filename: str,
        content_type: str,
        data: bytes,
        timeout: float,
    ) -> HttpResponse:
        """POST multipart form to COS with credentials in fields and NO Authorization header.

        Redirects are never followed (3xx returned as-is). Body/fields (policy, q-signature)
        are never written to logs; only the query-free bucket URL is recorded on network errors.
        """
        body, form_content_type = _encode_multipart_form(fields, file_field, filename, content_type, data)
        headers = {
            "Content-Type": form_content_type,
            "Content-Length": str(len(body)),
        }
        opener = urllib.request.build_opener(
            _NoRedirectHandler(),
            urllib.request.HTTPSHandler(context=create_ssl_context()),
        )
        request = urllib.request.Request(url, data=body, headers=headers, method="POST")
        try:
            with opener.open(request, timeout=timeout) as response:
                return HttpResponse(response.status, dict(response.headers.items()), response.read())
        except urllib.error.HTTPError as error:
            return HttpResponse(error.code, dict(error.headers.items()) if error.headers else {}, error.read())
        except urllib.error.URLError as error:
            record_network_error("POST", url.split("?", 1)[0], error)
            raise


class PlatformError(RuntimeError):
    """A platform endpoint returned a business or HTTP error."""

    def __init__(self, status: int, code: str, message: str) -> None:
        self.status = status
        self.code = code
        self.message = message
        super().__init__(f"Platform API returned HTTP {status}: {code}: {message}")


class PlatformUnauthorizedError(PlatformError):
    """The app JWT is missing, expired, or invalid (HTTP/body 401)."""


class PlatformResponseError(ValueError):
    """The platform returned a success response that cannot be interpreted safely."""


def new_idem_key() -> str:
    """Fresh idempotency key (platform limit: 64 chars)."""
    return f"gam-{uuid4().hex}"


class PlatformClient:
    """REST wrapper over ruoyi-app C-end generation endpoints."""

    def __init__(
        self,
        base_url: str,
        token: str | None = None,
        *,
        transport: HttpTransport | None = None,
        timeout: float = _DEFAULT_TIMEOUT_SECONDS,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._token = token
        self._transport = transport or UrllibTransport()
        self._timeout = timeout
        # None=未探测；True=后端支持 COS 直传；False=本实例内固定走老 multipart 上传
        self._cos_upload_mode: bool | None = None

    @property
    def base_url(self) -> str:
        return self._base_url

    @property
    def token(self) -> str | None:
        return self._token

    def set_token(self, token: str | None) -> None:
        self._token = token if isinstance(token, str) and token else None

    def configured(self) -> bool:
        return bool(self._base_url and self._token)

    # ---- assets ----

    def upload_asset(self, path: Path) -> dict[str, Any]:
        """Upload a local image and return the AppGenAsset record (assetId as str).

        Prefers COS direct upload when the server supports it; falls back to legacy
        server multipart strictly per the adaptive fallback matrix (never to bypass
        401/parameter/format/size/confirm validation errors).
        """
        file_path = Path(path)
        size = file_path.stat().st_size
        if size <= 0:
            raise ValueError("Upload asset is empty")
        if size >= _MAX_ASSET_BYTES:
            # 与另两处统一用 ">="：恰好等于上限的图不应通过客户端预检、却被服务端拒绝
            raise ValueError("Upload asset must be smaller than 10 MB")
        if self._cos_upload_mode is False:
            return self._upload_asset_multipart_legacy(file_path)
        for attempt in range(2):
            try:
                result = self._try_cos_upload(file_path, size)
            except _CosCapabilityUnavailable:
                self._cos_upload_mode = False
                _logger.info("COS 直传不可用（接口 404 或未开启），本实例后续直接使用 multipart 上传")
                return self._upload_asset_multipart_legacy(file_path)
            except _CosTransientUploadError as error:
                if attempt == 0:
                    _logger.warning("COS 直传失败（key=%s），重新申请签名重试一次：%s", error.cos_key, error.detail)
                    continue
                # 不置 _cos_upload_mode=False：仅本次回退，下次上传仍优先 COS
                _logger.warning("COS 直传重试仍失败，本次回退服务器上传（保留 COS 能力缓存）：%s", error.detail)
                return self._upload_asset_multipart_legacy(file_path)
            self._cos_upload_mode = True
            return result
        return self._upload_asset_multipart_legacy(file_path)

    def _upload_asset_multipart_legacy(self, path: Path) -> dict[str, Any]:
        file_path = Path(path)
        content_type = mimetypes.guess_type(file_path.name)[0] or "application/octet-stream"
        boundary = uuid4().hex
        head = (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="file"; filename="{file_path.name}"\r\n'
            f"Content-Type: {content_type}\r\n\r\n"
        ).encode()
        body = head + file_path.read_bytes() + f"\r\n--{boundary}--\r\n".encode()
        headers = self._headers()
        headers["Content-Type"] = f"multipart/form-data; boundary={boundary}"
        data = self._request("POST", "/app/gen/assets", body=body, headers=headers, timeout=max(self._timeout, 120.0))
        asset_id = data.get("assetId")
        if not isinstance(asset_id, str) or not asset_id:
            raise PlatformResponseError("Platform asset response has no assetId")
        return data

    def _try_cos_upload(self, file_path: Path, size: int) -> dict[str, Any]:
        content_type = mimetypes.guess_type(file_path.name)[0] or "application/octet-stream"
        try:
            apply_data = self._apply_cos_upload(file_path, size, content_type)
        except PlatformError as error:
            if not isinstance(error, PlatformUnauthorizedError) and (
                error.status == 404 or str(error.code) == "404"
            ):
                raise _CosCapabilityUnavailable(str(error)) from error
            raise

        asset_id = apply_data.get("assetId")
        if isinstance(asset_id, int) and not isinstance(asset_id, bool):
            asset_id = str(asset_id)
        upload_url = apply_data.get("uploadUrl")
        fields = apply_data.get("fields")
        cos_content_type = apply_data.get("contentType")
        if not isinstance(asset_id, str) or not asset_id:
            raise PlatformResponseError("COS apply response has no assetId")
        if (
            not isinstance(upload_url, str)
            or not upload_url
            or urllib.parse.urlsplit(upload_url).scheme not in {"http", "https"}
        ):
            raise PlatformResponseError("COS apply response has invalid uploadUrl")
        if (
            not isinstance(fields, dict)
            or not fields
            or not all(isinstance(k, str) and isinstance(v, str) for k, v in fields.items())
        ):
            raise PlatformResponseError("COS apply response has invalid fields")
        if not isinstance(cos_content_type, str) or not cos_content_type:
            cos_content_type = content_type

        self._cos_upload_mode = True
        cos_key = fields.get("key", "")
        upload_timeout = max(self._timeout, 120.0)
        raw = file_path.read_bytes()
        try:
            post_form = getattr(self._transport, "post_form_upload", None)
            if callable(post_form):
                response = post_form(
                    upload_url, fields, "file", file_path.name, cos_content_type, raw, upload_timeout
                )
            else:
                # 测试替身只有 request() 时的鸭子类型回退：headers 只有 Content-Type，绝不带 Authorization
                form_body, form_content_type = _encode_multipart_form(
                    fields, "file", file_path.name, cos_content_type, raw
                )
                response = self._transport.request(
                    "POST", upload_url, {"Content-Type": form_content_type}, form_body, upload_timeout
                )
        except urllib.error.HTTPError as error:
            response = HttpResponse(
                error.code, dict(error.headers.items()) if error.headers else {}, error.read()
            )
        except (urllib.error.URLError, TimeoutError, OSError) as error:
            raise _CosTransientUploadError(
                cos_key, f"COS 表单上传网络异常 {type(error).__name__}: {error}"
            ) from error

        if not (200 <= response.status < 300):
            code, message = _cos_error_summary(response)
            summary = f"COS 表单上传失败 HTTP {response.status}: {code} {message}".strip()
            if response.status >= 500:
                raise _CosTransientUploadError(cos_key, summary)
            # 4xx/3xx（如策略拒收、签名不符、重定向）绝不回退绕过
            raise PlatformError(response.status, code, summary)

        data = self._request(
            "POST",
            f"/app/gen/assets/{urllib.parse.quote(asset_id, safe='')}/cos-complete",
            body=b"{}",
            headers=self._headers(),
            timeout=self._timeout,
        )
        confirmed_id = data.get("assetId")
        if isinstance(confirmed_id, int) and not isinstance(confirmed_id, bool):
            confirmed_id = str(confirmed_id)
            data = {**data, "assetId": confirmed_id}
        if not isinstance(confirmed_id, str) or not confirmed_id:
            raise PlatformResponseError("COS complete response has no assetId")
        return data

    def _apply_cos_upload(self, file_path: Path, size: int, content_type: str) -> dict[str, Any]:
        path = "/app/gen/assets/cos-upload"
        body = self._json_body({"byteSize": size, "contentType": content_type, "fileName": file_path.name})
        try:
            response = self._transport.request("POST", self._url(path), self._headers(), body, self._timeout)
            if response.status == 404:
                raise _CosCapabilityUnavailable("COS apply returned HTTP 404")
            data = self._json_body_response(response)
            if data.get("code") != 200:
                raise self._ajax_error(response, data)
            payload = data.get("data")
            if not isinstance(payload, dict) or not payload:
                raise PlatformResponseError("Platform COS apply response has no data object")
        except Exception as error:
            trace_failure("POST", path, type(error).__name__, str(error), secret=self._token)
            record_network_error(
                "POST",
                self._url(path),
                error,
                secrets=(self._token,),
                code=getattr(error, "code", None),
                http_status=getattr(error, "status", None),
            )
            raise
        trace_success("POST", path, response.status, data.get("code"), payload, secret=self._token)
        return payload

    # ---- video jobs ----

    def quote_video(self, request_json: dict[str, Any]) -> dict[str, Any]:
        return self._request("POST", "/app/gen/jobs/quote-preview", body=self._json_body(request_json))

    def quote_image(self, request_json: dict[str, Any]) -> dict[str, Any]:
        """Image quote preview (read-only); only model + size are required."""
        return self._request("POST", "/app/image/quote-preview", body=self._json_body(request_json))

    # ---- capabilities ----

    def get_capabilities(self) -> dict[str, Any]:
        """可售能力清单（只读）：平台源下渲染模型与参数选项的唯一来源。

        返回 `{video:{models:[{model,resolutions,durations}],ratios:[...]}, image:{models:[{model,sizes}]}}`。
        """
        return self._request("GET", "/app/gen/capabilities")

    def get_credit_account(self) -> dict[str, Any]:
        """Header credit balance (read-only). Same account the desktop shows at the top."""
        return self._request("GET", "/app/credit/v2/account")

    def get_concurrency(self) -> dict[str, Any]:
        """How many generation tasks this account may run at once."""
        return self._request("GET", "/app/credit/concurrency")

    def quote_credit(self, media: str, body: dict[str, Any]) -> dict[str, Any]:
        """Quote shown under the prompt box. ``media`` is ``image`` or ``video``."""
        if media not in {"image", "video"}:
            raise ValueError("media")
        return self._request("POST", f"/app/credit/v2/quote/{media}", body=self._json_body(body))

    def create_video_job(self, request_json: dict[str, Any]) -> dict[str, Any]:
        return self._request("POST", "/app/gen/jobs", body=self._json_body(request_json))

    def get_job(self, job_id: str) -> dict[str, Any]:
        return self._request("GET", f"/app/gen/jobs/{urllib.parse.quote(str(job_id), safe='')}")

    def list_jobs(self, page: int = 1, size: int = 10) -> dict[str, Any]:
        query = urllib.parse.urlencode({"page": page, "size": size})
        return self._request("GET", f"/app/gen/jobs?{query}")

    def cancel_job(self, job_id: str) -> dict[str, Any]:
        return self._request("POST", f"/app/gen/jobs/{urllib.parse.quote(str(job_id), safe='')}/cancel")

    # ---- image generation (sync) ----

    def generate_image(self, request_json: dict[str, Any]) -> dict[str, Any]:
        return self._request(
            "POST",
            "/app/image/generations",
            body=self._json_body(request_json),
            timeout=_IMAGE_GENERATION_TIMEOUT_SECONDS,
        )

    # ---- artifact download ----

    def download_artifact(self, job_id: str) -> bytes:
        """Download a finished artifact; error bodies map to PlatformError."""
        path = f"/app/artifact/{urllib.parse.quote(str(job_id), safe='')}/download"
        try:
            response = self._transport.request("GET", self._url(path), self._headers(), None, max(self._timeout, 300.0))
        except Exception as error:
            trace_failure("GET", path, type(error).__name__, str(error), secret=self._token)
            record_network_error("GET", self._url(path), error, secrets=(self._token,), job_id=job_id)
            raise
        if 200 <= response.status < 300:
            if not response.body:
                trace_failure("GET", path, "PlatformResponseError", "empty artifact body", secret=self._token)
                error = PlatformResponseError("Platform artifact download is empty")
                record_network_error(
                    "GET", self._url(path), error, secrets=(self._token,), http_status=response.status, job_id=job_id
                )
                raise error
            trace_success("GET", path, response.status, "200", f"{len(response.body)} bytes", secret=self._token)
            return response.body
        error = self._artifact_error(response)
        trace_failure("GET", path, type(error).__name__, error.message, secret=self._token)
        record_network_error(
            "GET",
            self._url(path),
            error,
            secrets=(self._token,),
            http_status=response.status,
            code=error.code,
            job_id=job_id,
        )
        raise error

    # ---- plumbing ----

    def _request(
        self,
        method: str,
        path: str,
        *,
        body: bytes | None = None,
        headers: dict[str, str] | None = None,
        timeout: float | None = None,
    ) -> dict[str, Any]:
        # 整段包住：网络异常、非 JSON、业务错误、缺 data 都落到同一个出口记日志后重抛。
        try:
            response = self._transport.request(
                method, self._url(path), headers or self._headers(), body, timeout or self._timeout
            )
            data = self._json_body_response(response)
            if data.get("code") != 200:
                raise self._ajax_error(response, data)
            payload = data.get("data")
            if not isinstance(payload, dict) or not payload:
                raise PlatformResponseError("Platform success response has no data object")
        except Exception as error:
            trace_failure(method, path, type(error).__name__, str(error), secret=self._token)
            record_network_error(
                method,
                self._url(path),
                error,
                secrets=(self._token,),
                code=getattr(error, "code", None),
                http_status=getattr(error, "status", None),
            )
            raise
        record_job_failure(method, self._url(path), payload, secrets=(self._token,))
        trace_success(method, path, response.status, data.get("code"), payload, secret=self._token)
        return payload

    def _url(self, path: str) -> str:
        return f"{self._base_url}{path}"

    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self._token:
            headers["Authorization"] = f"Bearer {self._token}"
        return headers

    def _json_body(self, payload: dict[str, Any]) -> bytes:
        return json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")

    def _json_body_response(self, response: HttpResponse) -> dict[str, Any]:
        try:
            data = json.loads(response.body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise PlatformResponseError("Platform API response is not valid JSON") from error
        if not isinstance(data, dict):
            raise PlatformResponseError("Platform API response must be a JSON object")
        return data

    def _ajax_error(self, response: HttpResponse, data: dict[str, Any]) -> PlatformError:
        code = data.get("code")
        message = data.get("msg")
        error_code = str(code) if code is not None else f"HTTP_{response.status}"
        error_message = (
            message if isinstance(message, str) and message else f"Platform API returned HTTP {response.status}"
        )
        if response.status == 401 or code == 401:
            return PlatformUnauthorizedError(response.status, error_code, error_message)
        return PlatformError(response.status, error_code, error_message)

    def _artifact_error(self, response: HttpResponse) -> PlatformError:
        message: str | None = None
        try:
            data = json.loads(response.body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            data = None
        if isinstance(data, dict) and isinstance(data.get("msg"), str):
            message = data["msg"]
        canonical = {
            401: "登录已过期，请重新登录",
            403: "无权访问该成品",
            404: "成品尚未就绪或已不存在",
            410: "成品已过期，无法下载",
        }.get(response.status)
        if canonical:
            # Canonical message wins; keep the server detail only when it adds information.
            message = canonical if not message or message in canonical else f"{canonical}（{message}）"
        if not message:
            message = f"Platform artifact download failed (HTTP {response.status})"
        code = "ARTIFACT_UNAUTHORIZED" if response.status == 401 else f"HTTP_{response.status}"
        if response.status == 401:
            return PlatformUnauthorizedError(response.status, code, message)
        return PlatformError(response.status, code, message)

    # ---- AI layer split (platform) ----

    _LAYER_SPLIT_TIMEOUT_SECONDS = 300.0  # 大于服务端默认拆层超时 240s

    def get_layer_split_capabilities(self) -> dict[str, Any]:
        """Platform layer-split capabilities: `{models:[{model,displayName,sizes}], maxImages}`.

        Models and size tiers are DB-configured on the server; an empty `models`
        list means the platform has no active split price rows (never fall back).
        """
        return self._request("GET", "/app/image/layer-splits/capabilities")

    def quote_layer_split(self, request_json: dict[str, Any]) -> dict[str, Any]:
        """Layer-split quote preview (read-only); body needs only model + size."""
        return self._request(
            "POST",
            "/app/image/layer-splits/quote-preview",
            body=self._json_body(request_json),
            timeout=self._LAYER_SPLIT_TIMEOUT_SECONDS,
        )

    def split_layer(self, request_json: dict[str, Any]) -> dict[str, Any]:
        """Execute one layer-split task synchronously on the platform."""
        return self._request(
            "POST",
            "/app/image/layer-splits",
            body=self._json_body(request_json),
            timeout=self._LAYER_SPLIT_TIMEOUT_SECONDS,
        )
