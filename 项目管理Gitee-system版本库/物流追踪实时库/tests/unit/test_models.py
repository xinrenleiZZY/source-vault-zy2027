"""请求模型测试：外部输入校验（SR-4.1）。"""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.models.requests import AsinQuery, PushBatchRequest, PushRecord


def test_push_record_prefers_chinese_fields() -> None:
    record = PushRecord(**{"ASIN": "b08dnltqq3", "asin": "OTHER", "货件单号": "FBA1"})
    fields = record.raw_fields()
    assert fields["asin"] == "b08dnltqq3"
    assert fields["shipment_id"] == "FBA1"


def test_push_record_ignores_unknown_fields() -> None:
    record = PushRecord(**{"ASIN": "B1", "未知字段": "忽略"})
    assert record.raw_fields()["asin"] == "B1"


def test_asin_query_dedups_and_uppercases() -> None:
    query = AsinQuery(asins=["b01", "B01", " c02 "])
    assert query.asins == ["B01", "C02"]


def test_asin_query_rejects_blank() -> None:
    with pytest.raises(ValidationError):
        AsinQuery(asins=["   "])


def test_push_batch_requires_source_and_records() -> None:
    with pytest.raises(ValidationError):
        PushBatchRequest(source="", records=[])


def test_push_batch_rejects_dict_field() -> None:
    """字段类型异常必须在校验层被挡住（不会再进业务层变成字符串）。"""
    with pytest.raises(ValidationError):
        PushBatchRequest(
            source="s",
            records=[{"ASIN": "B1", "货件单号": "F1", "发货量": {"nested": 1}}],
        )
