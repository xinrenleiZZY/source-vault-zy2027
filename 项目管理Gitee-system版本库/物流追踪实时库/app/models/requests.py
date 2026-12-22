"""对外请求模型（Pydantic v2）。

外部输入一律经模型校验（SR-4.1）；模型只负责形状与类型，
语义校验（必填业务字段、日期可解析）由 services 负责，以便逐条给出拒绝原因。
"""

from __future__ import annotations

import datetime as dt

from pydantic import BaseModel, Field, field_validator

from app.constants import (
    DEFAULT_MAX_ASINS,
    DEFAULT_MAX_PUSH_RECORDS,
    DEFAULT_SOURCE_MAX_LENGTH,
)

ScalarValue = str | int | float | dt.date | dt.datetime | None


def normalize_asin(value: object) -> str:
    text = str(value or "").strip().upper()
    if not text:
        raise ValueError("ASIN 不能为空")
    return text


class AsinQuery(BaseModel):
    """POST 查询：支持单个或多个 ASIN。"""

    asins: list[str] = Field(min_length=1, max_length=DEFAULT_MAX_ASINS)

    @field_validator("asins")
    @classmethod
    def _normalize(cls, value: list[str]) -> list[str]:
        seen: set[str] = set()
        out: list[str] = []
        for raw in value:
            text = normalize_asin(raw)
            if text not in seen:
                seen.add(text)
                out.append(text)
        if not out:
            raise ValueError("asins 不能为空")
        return out


class PushRecord(BaseModel):
    """推送记录：JSON 使用中文表头作为主字段，兼容英文别名。"""

    model_config = {"extra": "ignore"}

    品名: ScalarValue = None
    product_name: ScalarValue = None
    ASIN: ScalarValue = None
    asin: ScalarValue = None
    货件单号: ScalarValue = None
    shipment_id: ScalarValue = None
    发货量: ScalarValue = None
    quantity: ScalarValue = None
    物流渠道: ScalarValue = None
    channel: ScalarValue = None
    跟踪编号: ScalarValue = None
    tracking_numbers: ScalarValue = None
    开船时间: ScalarValue = None
    sailing_date: ScalarValue = None
    预计到港时间: ScalarValue = None
    eta_date: ScalarValue = None
    是否查验: ScalarValue = None
    inspection: ScalarValue = None

    @staticmethod
    def _pick(primary: ScalarValue, fallback: ScalarValue) -> str | None:
        for candidate in (primary, fallback):
            if candidate is None:
                continue
            text = str(candidate).strip()
            if text:
                return text
        return None

    def raw_fields(self) -> dict[str, str | None]:
        """把中文/英文别名收敛成统一的原始字段（不做类型转换与日期解析）。"""
        return {
            "product_name": self._pick(self.品名, self.product_name),
            "asin": self._pick(self.ASIN, self.asin),
            "shipment_id": self._pick(self.货件单号, self.shipment_id),
            "quantity": self._pick(self.发货量, self.quantity),
            "channel": self._pick(self.物流渠道, self.channel),
            "tracking_numbers": self._pick(self.跟踪编号, self.tracking_numbers),
            "sailing_date": self._pick(self.开船时间, self.sailing_date),
            "eta_date": self._pick(self.预计到港时间, self.eta_date),
            "inspection": self._pick(self.是否查验, self.inspection),
        }


class PushBatchRequest(BaseModel):
    """JSON 推送请求体。"""

    source: str = Field(min_length=1, max_length=DEFAULT_SOURCE_MAX_LENGTH)
    push_id: str | None = Field(default=None, max_length=DEFAULT_SOURCE_MAX_LENGTH)
    table_name: str | None = Field(default=None, max_length=DEFAULT_SOURCE_MAX_LENGTH)
    data_date: ScalarValue = None
    records: list[PushRecord] = Field(min_length=1, max_length=DEFAULT_MAX_PUSH_RECORDS)

    @field_validator("source")
    @classmethod
    def _strip_source(cls, value: str) -> str:
        text = value.strip()
        if not text:
            raise ValueError("source 不能为空")
        return text


__all__ = ["AsinQuery", "PushBatchRequest", "PushRecord", "ScalarValue", "normalize_asin"]
