"""平台源级操作的桥接门面。

与 SeedanceAPI / SeedreamAPI 的区别：那两个按**媒体域**组织，这个按**来源**组织——
可售能力清单回答的是"平台当前能卖什么"，对视频和图片是两个并列的分支，
不属于任何一个媒体域，因此单独放一处，也避免在两个 API 里各写一份。

返回信封与其它 API 保持一致：成功 `{success: True, data: ...}`，
失败 `{success: False, error: {code, message, field}}`。
"""

from __future__ import annotations

from typing import Any

from backend.platform.client import PlatformError, PlatformUnauthorizedError
from backend.platform.config import PlatformConfig


class PlatformFacade:
    """平台源级只读操作。"""

    def __init__(self, config: PlatformConfig) -> None:
        self._config = config

    def capabilities(self) -> dict[str, Any]:
        """可售能力清单（只读，无副作用）。

        客户端据此渲染平台源下的模型与参数选项；失败时**不返回任何兜底清单**
        ——回退到客户端预设表会把"必然失败的组合"重新放出来（design D3）。
        """
        if not self._config.configured():
            return _failure("PLATFORM_NOT_CONFIGURED", "请先登录 ForFuner 账户")
        try:
            return {"success": True, "data": self._config.client().get_capabilities()}
        except PlatformUnauthorizedError as error:
            return _failure("UNAUTHORIZED", error.message)
        except PlatformError as error:
            return _failure(error.code, error.message)
        except Exception as error:  # 网络异常等：原文透传，前端据此提示重试
            return _failure("INTERNAL_ERROR", str(error))

    def credit_account(self) -> dict[str, Any]:
        """顶部积分余额（只读）。与界面顶栏读取的是同一个账户接口。"""
        if not self._config.configured():
            return _failure("PLATFORM_NOT_CONFIGURED", "请先登录 ForFuner 账户")
        try:
            return {"success": True, "data": normalize_credit_account(self._config.client().get_credit_account())}
        except ValueError:
            return _failure("CREDIT_ACCOUNT_INVALID", "积分余额响应无法读取")
        except PlatformUnauthorizedError as error:
            return _failure("UNAUTHORIZED", error.message)
        except PlatformError as error:
            return _failure(error.code, error.message)
        except Exception as error:
            return _failure("INTERNAL_ERROR", str(error))

    def credit_concurrency(self) -> dict[str, Any]:
        """账号允许同时进行的生成任务数（只读）。"""
        if not self._config.configured():
            return _failure("PLATFORM_NOT_CONFIGURED", "请先登录 ForFuner 账户")
        try:
            return {"success": True, "data": normalize_credit_concurrency(self._config.client().get_concurrency())}
        except ValueError:
            return _failure("CREDIT_CONCURRENCY_INVALID", "并行任务数响应无法读取")
        except PlatformUnauthorizedError as error:
            return _failure("UNAUTHORIZED", error.message)
        except PlatformError as error:
            return _failure(error.code, error.message)
        except Exception as error:
            return _failure("INTERNAL_ERROR", str(error))

    def credit_quote(self, spec: dict[str, Any]) -> dict[str, Any]:
        """预计消耗（只读）。与输入框下方显示的是同一次报价。"""
        if not self._config.configured():
            return _failure("PLATFORM_NOT_CONFIGURED", "请先登录 ForFuner 账户")
        try:
            media, body, count = credit_quote_request(spec)
            payload = self._config.client().quote_credit(media, body)
            return {"success": True, "data": normalize_credit_quote(payload, count=count)}
        except CreditQuoteInputError as error:
            return _failure("INPUT_INVALID", str(error))
        except ValueError:
            return _failure("CREDIT_QUOTE_INVALID", "报价响应无法读取")
        except PlatformUnauthorizedError as error:
            return _failure("UNAUTHORIZED", error.message)
        except PlatformError as error:
            return _failure(error.code, error.message)
        except Exception as error:
            return _failure("INTERNAL_ERROR", str(error))


class CreditQuoteInputError(ValueError):
    """The quote request does not match the prompt-box parameters."""


def credit_quote_request(spec: dict[str, Any]) -> tuple[str, dict[str, Any], int]:
    """Build the same body the create page posts for the line under the prompt."""
    if not isinstance(spec, dict):
        raise CreditQuoteInputError("报价参数无效")
    kind = spec.get("kind")
    model = spec.get("model")
    if kind not in {"image", "video"}:
        raise CreditQuoteInputError("报价需要 image 或 video")
    if not isinstance(model, str) or not model.strip():
        raise CreditQuoteInputError("报价需要模型")
    model = model.strip()
    if kind == "image":
        size = spec.get("size")
        count = spec.get("count", 1)
        if not isinstance(size, str) or not size.strip():
            raise CreditQuoteInputError("图片报价需要分辨率")
        if type(count) is not int or count not in {1, 2, 3, 4}:
            raise CreditQuoteInputError("图片生成数量须为 1 到 4")
        return "image", {"model": model, "size": size.strip()}, count
    resolution = spec.get("resolution")
    ratio = spec.get("ratio")
    duration = spec.get("duration")
    audio = spec.get("generate_audio")
    if not isinstance(resolution, str) or not resolution.strip():
        raise CreditQuoteInputError("视频报价需要分辨率")
    if not isinstance(ratio, str) or not ratio.strip():
        raise CreditQuoteInputError("视频报价需要画面比例")
    if type(duration) is not int or duration < 1:
        raise CreditQuoteInputError("视频报价需要时长")
    if type(audio) is not bool:
        raise CreditQuoteInputError("视频报价需要生成音频开关")
    return (
        "video",
        {
            "model": model,
            "resolution": resolution.strip(),
            "duration": duration,
            "ratio": ratio.strip(),
            "generate_audio": audio,
            "content": [{"type": "text", "text": "quote"}],
        },
        1,
    )


def normalize_credit_quote(payload: dict[str, Any], *, count: int) -> dict[str, Any]:
    """Return the unit price and the total shown as 预计消耗."""
    quote = payload.get("quote")
    can_submit = payload.get("canSubmit")
    bonus = payload.get("bonusPayment")
    general = payload.get("generalPayment")
    message = payload.get("message", "")
    reason_code = payload.get("reasonCode")
    reason_codes = payload.get("reasonCodes", [])
    if type(quote) is not int or quote < 0 or type(can_submit) is not bool:
        raise ValueError("quote")
    if type(bonus) is not int or bonus < 0 or type(general) is not int or general < 0:
        raise ValueError("payment")
    if not isinstance(message, str):
        raise ValueError("message")
    if reason_code is not None and not isinstance(reason_code, str):
        raise ValueError("reasonCode")
    if not isinstance(reason_codes, list) or any(not isinstance(item, str) for item in reason_codes):
        raise ValueError("reasonCodes")
    return {
        "quote": quote,
        "count": count,
        "total": quote * count,
        "can_submit": can_submit,
        "bonus_payment": bonus,
        "general_payment": general,
        "message": message,
        "reason_code": reason_code,
        "reason_codes": reason_codes,
    }


def normalize_credit_concurrency(payload: dict[str, Any]) -> dict[str, Any]:
    """Return the account's simultaneous generation limit."""
    value = payload.get("concurrency")
    if type(value) is not int or value < 0:
        raise ValueError("concurrency")
    return {"concurrency": value}


def normalize_credit_account(payload: dict[str, Any]) -> dict[str, Any]:
    """Return the header total and the bucket rows shown in the credit popover."""
    total = payload.get("totalAvailable")
    if type(total) is not int or total < 0:
        raise ValueError("totalAvailable")
    raw_buckets = payload.get("buckets", [])
    if not isinstance(raw_buckets, list):
        raise ValueError("buckets")
    return {"total_available": total, "buckets": [_public_bucket(item) for item in raw_buckets]}


def _public_bucket(item: Any) -> dict[str, Any]:
    if not isinstance(item, dict):
        raise ValueError("bucket")
    bucket = item.get("bucket", item)
    if not isinstance(bucket, dict):
        raise ValueError("bucket")
    public: dict[str, Any] = {}
    for source_key, output_key, expected in _BUCKET_FIELDS:
        if source_key not in bucket:
            continue
        value = bucket[source_key]
        if type(value) is not expected:
            raise ValueError(source_key)
        public[output_key] = value
    if type(public.get("remain_amount")) is not int:
        raise ValueError("remainAmount")
    return public


_BUCKET_FIELDS = (
    ("bucketId", "bucket_id", str),
    ("sourceType", "source_type", str),
    ("totalAmount", "total_amount", int),
    ("remainAmount", "remain_amount", int),
    ("effectiveFrom", "effective_from", str),
    ("expireTime", "expire_time", str),
    ("status", "status", str),
    ("skuName", "sku_name", str),
)


def _failure(code: str, message: str) -> dict[str, Any]:
    return {"success": False, "error": {"code": code, "message": message, "field": None}}
