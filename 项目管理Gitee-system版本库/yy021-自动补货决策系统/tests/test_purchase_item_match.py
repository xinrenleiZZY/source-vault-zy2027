from decimal import Decimal

import pytest

from app.services.config_service import PARAM_DEFS
from app.services.purchase_item_match import (
    is_excluded_purchase_detail_name,
    is_price_below_discard_threshold,
    parse_price_discard_threshold,
    should_discard_purchase_detail,
    split_exclude_keywords,
)
from scripts import sync_purchase_sources


class _Rows:
    def __init__(self, rows):
        self._rows = rows

    def all(self):
        return self._rows


class _Session:
    def __init__(self, rows):
        self._rows = rows

    async def execute(self, _query):
        return _Rows(self._rows)


def test_purchase_detail_exclude_param_and_parser():
    assert "purchase_detail_name_exclude_keywords" in PARAM_DEFS
    assert "说明书" in PARAM_DEFS["purchase_detail_name_exclude_keywords"][0]
    assert split_exclude_keywords(" 说明书, 背卡\nADD ONS；说明书 ") == (
        "说明书",
        "背卡",
        "add ons",
    )
    assert is_excluded_purchase_detail_name("子件-说明书", "说明书,背卡")
    assert not is_excluded_purchase_detail_name("圣诞精灵DIY相框", "说明书,背卡")
    assert not is_excluded_purchase_detail_name("子件-说明书", "")


def test_purchase_detail_price_threshold():
    assert "purchase_detail_price_discard_threshold" in PARAM_DEFS
    assert PARAM_DEFS["purchase_detail_price_discard_threshold"][0] == "1"
    threshold = parse_price_discard_threshold("1")
    assert threshold == Decimal("1")
    assert is_price_below_discard_threshold("0.99", threshold)
    assert not is_price_below_discard_threshold("1", threshold)
    assert not is_price_below_discard_threshold(None, threshold)
    assert should_discard_purchase_detail("主产品", "0.50", "", threshold)
    assert not should_discard_purchase_detail("主产品", "1.00", "", threshold)


@pytest.mark.asyncio
async def test_plan_wait_discards_invalid_and_cancelled_details(monkeypatch):
    async def _get_param(_session, key):
        return {
            "purchase_detail_name_exclude_keywords": "说明书,背卡",
            "purchase_detail_price_discard_threshold": "1",
        }[key]

    monkeypatch.setattr(sync_purchase_sources, "get_param", _get_param)
    rows = [
        ("PP_EXCLUDED_ONLY", Decimal("0.045"), 1000, "子-说明书", "已完成"),
        ("PP_MAIN", Decimal("4.40"), 500, "主产品相框", "待到货"),
        ("PP_MAIN", Decimal("0.10"), 1000, "子-说明书", "待到货"),
        ("PP_BACKCARD_ONLY", Decimal("0.20"), 800, "子-背卡", "已完成"),
        ("PP_LOW_PRICE_ONLY", Decimal("0.50"), 900, "普通主产品", "已完成"),
        ("PP_AT_THRESHOLD", Decimal("1.00"), 120, "等于阈值产品", "待到货"),
        ("PP_CANCELLED", Decimal("6.80"), 500, "主产品相框", "已作废"),
    ]

    wait_by_plan, excluded_count, cancelled_count = await sync_purchase_sources._item_wait_by_plan(
        _Session(rows)
    )

    assert wait_by_plan == {"PP_MAIN": 500, "PP_AT_THRESHOLD": 120}
    assert excluded_count == 4
    assert cancelled_count == 1
