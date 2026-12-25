"""Fixed direct Ark endpoints and their separate credentials."""

from typing import Any

VOLCENGINE = "volcengine"
BYTEPLUS = "byteplus"
ARK_BASE_URLS = {
    VOLCENGINE: "https://ark.cn-beijing.volces.com/api/v3",
    BYTEPLUS: "https://ark.ap-southeast.bytepluses.com/api/v3",
}
# Preserve the existing key field for domestic clients, including downgrades.
KEY_FIELDS = {VOLCENGINE: "api_key", BYTEPLUS: "byteplus_api_key"}

_BYTEPLUS_MODELS = {
    "doubao-seedance-2-0-260128": "dreamina-seedance-2-0-260128",
    "doubao-seedance-2-0-fast-260128": "dreamina-seedance-2-0-fast-260128",
    "doubao-seedance-2-0-mini-260615": "dreamina-seedance-2-0-mini-260615",
    "doubao-seedream-5-5-261028": "dola-seedream-5-5-261028",
    "doubao-seedream-5-0-pro-260628": "dola-seedream-5-0-pro-260628",
    "doubao-seedream-5-0-flash-260915": "dola-seedream-5-0-flash-260915",
}


def validate_provider(provider: str) -> str:
    if not isinstance(provider, str) or provider not in ARK_BASE_URLS:
        raise ValueError("Unsupported Ark provider")
    return provider


def api_key_provider(settings: dict[str, Any]) -> str:
    provider = settings.get("api_key_provider")
    return VOLCENGINE if provider is None else validate_provider(provider)


def provider_api_key(settings: dict[str, Any], provider: str | None = None) -> str:
    selected = api_key_provider(settings) if provider is None else validate_provider(provider)
    value = settings.get(KEY_FIELDS[selected])
    return value if isinstance(value, str) else ""


def configured_api_keys(settings: dict[str, Any]) -> tuple[str, ...]:
    keys = (provider_api_key(settings, provider) for provider in KEY_FIELDS)
    return tuple(sorted(filter(None, keys), key=len, reverse=True))


def byteplus_model_id(model: str) -> str:
    return _BYTEPLUS_MODELS.get(model, model)


def provider_payload(payload: dict[str, Any], provider: str) -> dict[str, Any]:
    """Translate only direct requests. Local drafts and platform model IDs stay unchanged."""
    model = payload.get("model")
    if provider == BYTEPLUS and isinstance(model, str):
        return {**payload, "model": byteplus_model_id(model)}
    return payload
