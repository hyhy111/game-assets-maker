"""Small HTTP client for Ark Seedream image generations."""

import json
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any, Protocol

from backend.ark_audit import ArkAudit, provider_request_id, response_fields
from src.utils.ark_provider import ARK_BASE_URLS, VOLCENGINE, provider_payload, validate_provider
from src.utils.diagnostics import logged_urlopen, record_network_error

_DEFAULT_TIMEOUT_SECONDS = 1500.0  # 25 minutes
_MAX_WAIT_TIMEOUT_MS = "300000"  # 5 minutes server-side queue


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
            with logged_urlopen(request, timeout=timeout) as response:
                return HttpResponse(response.status, dict(response.headers.items()), response.read())
        except urllib.error.HTTPError as error:
            return HttpResponse(error.code, dict(error.headers.items()) if error.headers else {}, error.read())


class ArkAPIError(RuntimeError):
    def __init__(self, status: int, code: str, message: str, request_id: str | None = None) -> None:
        self.status = status
        self.code = code
        self.message = message
        self.request_id = request_id
        super().__init__(f"Ark API returned HTTP {status}: {code}: {message}")


class SubmissionUnknownError(RuntimeError):
    """The submission may have reached Ark, but its response was not received."""


class ArkResponseError(ValueError):
    """Ark returned a success response that cannot be interpreted safely."""


class ArkClient:
    def __init__(
        self,
        api_key: str,
        *,
        provider: str = VOLCENGINE,
        transport: HttpTransport | None = None,
        timeout: float = _DEFAULT_TIMEOUT_SECONDS,
        audit: ArkAudit | None = None,
    ) -> None:
        self._api_key = api_key
        self.provider = validate_provider(provider)
        self._images_url = f"{ARK_BASE_URLS[self.provider]}/images/generations"
        self._transport = transport or UrllibTransport()
        self._timeout = timeout
        self.audit = audit

    def generate_image(self, payload: dict[str, Any]) -> dict[str, Any]:
        payload = provider_payload(payload, self.provider)
        body = self._json_body(payload)
        call = self.audit.begin("image.create", payload=payload, paid=True) if self.audit else None
        try:
            response = self._transport.request("POST", self._images_url, self._headers(), body, self._timeout)
        except OSError as error:
            record_network_error("POST", self._images_url, error, secrets=(self._api_key,))
            if call:
                call.event("failure", error_type=type(error).__name__, errno=error.errno)
            raise SubmissionUnknownError("Ark image generation outcome is unknown") from error
        if call:
            call.event(
                "http_response",
                http_status=response.status,
                request_id=provider_request_id(response.headers, response.body, self._api_key),
                response_bytes=len(response.body),
            )
        try:
            parsed = self._parse_response(response)
        except ArkResponseError as error:
            record_network_error("POST", self._images_url, error, secrets=(self._api_key,), http_status=response.status)
            if call:
                call.event("failure", error_type=type(error).__name__, http_status=response.status)
            raise SubmissionUnknownError("Ark image generation outcome is unknown") from error
        except ArkAPIError as error:
            record_network_error(
                "POST", self._images_url, error, secrets=(self._api_key,), http_status=error.status, code=error.code
            )
            if call:
                call.event("failure", http_status=error.status, error_code=error.code)
            raise
        if call:
            call.event("parsed_response", **response_fields("image.create", parsed))
        return parsed

    def _parse_response(self, response: HttpResponse) -> dict[str, Any]:
        if not 200 <= response.status < 300:
            raise self._api_error(response)
        try:
            data = json.loads(response.body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise ArkResponseError("Ark API success response is not valid JSON") from error
        if not isinstance(data, dict):
            raise ArkResponseError("Ark API success response must be a JSON object")
        data_list = data.get("data")
        if not isinstance(data_list, list) or not data_list:
            raise ArkResponseError("Ark API response missing image data")
        for index, entry in enumerate(data_list):
            detail = entry.get("error") if isinstance(entry, dict) else None
            if isinstance(detail, dict):
                error = ArkAPIError(
                    response.status,
                    str(detail.get("code") or "IMAGE_GENERATION_FAILED"),
                    str(detail.get("message") or "Image generation failed"),
                    self._extract_request_id(response),
                )
                record_network_error(
                    "POST",
                    self._images_url,
                    error,
                    secrets=(self._api_key,),
                    http_status=response.status,
                    code=error.code,
                    image_index=index,
                )
        return data

    def _api_error(self, response: HttpResponse) -> ArkAPIError:
        request_id = self._extract_request_id(response)
        fallback_code = f"HTTP_{response.status}"
        fallback_message = f"Ark API returned HTTP {response.status}"
        try:
            data = json.loads(response.body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return ArkAPIError(response.status, fallback_code, fallback_message, request_id)

        error = data.get("error") if isinstance(data, dict) else None
        if not isinstance(error, dict):
            return ArkAPIError(response.status, fallback_code, fallback_message, request_id)
        code = error.get("code")
        message = error.get("message")
        if not isinstance(code, str) or not isinstance(message, str):
            return ArkAPIError(response.status, fallback_code, fallback_message, request_id)
        return ArkAPIError(
            response.status,
            self._redact_secret(code),
            self._redact_secret(message),
            request_id,
        )

    @staticmethod
    def _extract_request_id(response: HttpResponse) -> str | None:
        """Extract Request ID from response headers or error body, if provided."""
        for key, value in response.headers.items():
            if key.lower() in ("x-request-id", "request-id") and isinstance(value, str) and value:
                return value
        try:
            data = json.loads(response.body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return None
        if isinstance(data, dict):
            rid = data.get("request_id")
            if isinstance(rid, str) and rid:
                return rid
            error = data.get("error")
            if isinstance(error, dict):
                rid = error.get("request_id")
                if isinstance(rid, str) and rid:
                    return rid
        return None

    def _redact_secret(self, value: str) -> str:
        return value.replace(self._api_key, "[REDACTED]") if self._api_key else value

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
            "X-Ark-Max-Wait-Timeout-Ms": _MAX_WAIT_TIMEOUT_MS,
        }

    @staticmethod
    def _json_body(payload: dict[str, Any]) -> bytes:
        return json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
