from dataclasses import asdict, dataclass, fields
from typing import Any

SEEDREAM_55 = "seedream-5.5"

MODEL_CAPABILITIES = {
    SEEDREAM_55: {
        "id": "doubao-seedream-5-5-261028",
        "resolutions": ("1K", "1.5K", "2K"),
    },
    "pro": {
        "id": "doubao-seedream-5-0-pro-260628",
        "resolutions": ("1K", "1.5K", "2K"),
    },
    "flash": {
        "id": "doubao-seedream-5-0-flash-260915",
        "resolutions": ("1K", "1.5K", "2K"),
    },
}


def platform_model_id(model: str) -> str:
    """平台源下发给上游的模型标识。

    平台源下 model 有两类取值：直连模式的本地短键（"pro", "flash", "lite"），
    以及能力清单返回的上游 ID。这里把两者统一归一到上游 ID，
    且**上游 ID 原样透传**——否则运营上新模型时，客户端会因本地表查不到而失败。
    """
    capability = MODEL_CAPABILITIES.get(model)
    return capability["id"] if capability else model


def supports_transparent_background(model: str) -> bool:
    """是否支持原生 RGBA 透明背景（Seedream 5.5 系列，直连短键与平台上游 ID 通用）。"""
    return platform_model_id(model).startswith("doubao-seedream-5-5-")


@dataclass(slots=True)
class SeedreamRequest:
    prompt: str = ""
    model: str = "pro"
    resolution: str = "2K"
    ratio: str = "16:9"
    count: int = 1
    reference_image: str | None = None
    # 'api-key' = direct Ark with the user's own key; 'forfuner-ai' = platform.
    source: str = "api-key"
    transparent_background: bool = False

    def to_dict(self) -> dict[str, Any]:
        values = asdict(self)
        if not self.transparent_background:
            values.pop("transparent_background")
        return values

    @classmethod
    def from_dict(cls, values: dict[str, Any]) -> "SeedreamRequest":
        if not isinstance(values, dict):
            raise ValueError("Seedream request must be an object")
        allowed = {field.name for field in fields(cls)}
        data = {key: value for key, value in values.items() if key in allowed}
        return cls(**data)


LAYER_SPLIT_MAX_IMAGES = 2
LAYER_SPLIT_MODEL = SEEDREAM_55


def layer_split_size(width: int, height: int) -> str:
    """Map an input frame to a Seedream size tier for layer splitting.

    1K and 1.5K outputs stay in the same <=2.61MP billing tier, so 1080p
    sources use 1.5K to keep detail without jumping a price tier. Frames
    above the 1080p import cap are rejected here as a second line of defense.
    """
    short_side = min(width, height)
    if short_side > 1080:
        raise ValueError(f"Frame exceeds the 1080p limit for layer splitting: {width}x{height}")
    return "1K" if short_side <= 720 else "1.5K"


@dataclass(slots=True)
class LayerSplitRequest:
    """Layer-split request with server-enforced limits.

    Callers cannot set max_images or size: max_images is fixed at 2
    (base + foreground) and size is derived from the input frame.
    """

    prompt: str = ""
    model: str = LAYER_SPLIT_MODEL

    @classmethod
    def from_dict(cls, values: dict[str, Any]) -> "LayerSplitRequest":
        if not isinstance(values, dict):
            raise ValueError("Layer split request must be an object")
        allowed = {field.name for field in fields(cls)}
        data = {key: value for key, value in values.items() if key in allowed}
        return cls(**data)

    def to_ark_payload(self, *, width: int, height: int) -> dict[str, Any]:
        return {
            "model": platform_model_id(self.model),
            "prompt": self.prompt,
            "size": layer_split_size(width, height),
            "output_format": "png",
            "response_format": "b64_json",
            "watermark": False,
            "layer_decomposition": True,
            "layer_decomposition_options": {"max_images": LAYER_SPLIT_MAX_IMAGES},
        }


@dataclass(slots=True)
class ImageAttempt:
    local_id: str
    index: int
    status: str
    request: dict[str, Any]
    response: dict[str, Any]
    local_path: str | None
    created_at: str
    updated_at: str
    finished_at: str | None
    error: dict[str, Any] | None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, values: dict[str, Any]) -> "ImageAttempt":
        if not isinstance(values, dict):
            raise ValueError("Image attempt must be an object")
        required = {field.name for field in fields(cls)}
        missing = sorted(required - values.keys())
        if missing:
            raise ValueError(f"Missing required Image attempt field: {missing[0]}")
        return cls(**{key: values[key] for key in required})


@dataclass(slots=True)
class ImageBatch:
    local_id: str
    request: dict[str, Any]
    attempts: list[ImageAttempt]
    created_at: str
    updated_at: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "local_id": self.local_id,
            "request": self.request,
            "attempts": [attempt.to_dict() for attempt in self.attempts],
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }

    @classmethod
    def from_dict(cls, values: dict[str, Any]) -> "ImageBatch":
        if not isinstance(values, dict):
            raise ValueError("Image batch must be an object")
        attempts = [
            ImageAttempt.from_dict(item) if isinstance(item, dict) else item for item in values.get("attempts", [])
        ]
        return cls(
            local_id=values["local_id"],
            request=values["request"],
            attempts=attempts,
            created_at=values["created_at"],
            updated_at=values["updated_at"],
        )
