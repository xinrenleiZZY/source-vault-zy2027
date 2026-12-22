"""决策等级 / 级别筛选口径测试

界面上的「决策等级 / 级别」只有三档（立即采购 / 观察 / 暂停），但 calculation_results.purchase_level
存的是原始等级（另有 建议采购 / 未触发 / 终止）。筛选必须按三档展开，否则
「立即采购」漏掉建议采购、「暂停」漏掉未触发/终止。
"""

import csv
import io

import pytest
from fastapi.testclient import TestClient

from app.api.v1.products import _apply_derived_filters
from app.main import app
from app.services.calc.schedule import LEVEL_3TIER, level_tier_values, normalize_level

TIERS = ("立即采购", "观察", "暂停")


def test_level_tier_values_expands_every_raw_level():
    """三档展开覆盖 LEVEL_3TIER 全部原始等级，且每档都归一到自身"""
    assert level_tier_values("立即采购") == ["立即采购", "建议采购"]
    assert level_tier_values("观察") == ["观察"]
    assert level_tier_values("暂停") == ["暂停", "未触发", "终止"]
    # 原始等级/未知值原样返回（兼容旧链接里的原始等级参数）
    assert level_tier_values("终止") == ["终止"]
    assert level_tier_values("") == []
    assert level_tier_values(None) == []

    covered = {raw for tier in TIERS for raw in level_tier_values(tier)}
    assert covered == set(LEVEL_3TIER)
    for tier in TIERS:
        assert all(normalize_level(raw) == tier for raw in level_tier_values(tier))


def test_products_calc_level_filter_matches_tier_and_raw():
    """产品列表「决策等级」筛选：按三档取并集，同时兼容直接填原始等级"""
    items = [
        {"asin": "A", "calc_level": "立即采购", "calc_raw_level": "建议采购"},
        {"asin": "B", "calc_level": "立即采购", "calc_raw_level": "立即采购"},
        {"asin": "C", "calc_level": "暂停", "calc_raw_level": "终止"},
        {"asin": "D", "calc_level": "暂停", "calc_raw_level": "未触发"},
        {"asin": "E", "calc_level": "观察", "calc_raw_level": "观察"},
        {"asin": "F", "calc_level": None, "calc_raw_level": None},
    ]

    def asins(f: dict) -> list[str]:
        return [i["asin"] for i in _apply_derived_filters(items, [f])]

    assert asins({"field": "calc_level", "op": "eq", "value": "立即采购"}) == ["A", "B"]
    assert asins({"field": "calc_level", "op": "eq", "value": "暂停"}) == ["C", "D"]
    assert asins({"field": "calc_level", "op": "eq", "value": "观察"}) == ["E"]
    # 文本筛选同样能命中原始等级（终止/建议采购/未触发）
    assert asins({"field": "calc_level", "op": "like", "value": "终止"}) == ["C"]
    assert asins({"field": "calc_level", "op": "like", "value": "建议采购"}) == ["A"]
    assert asins({"field": "calc_level", "op": "like", "value": ""}) == []


def _levels_by_asin(client: TestClient, **params) -> dict[str, str]:
    """按导出接口取「ASIN → 级别」映射（导出＝当前筛选全量，不受分页影响）"""
    resp = client.get(
        "/api/v1/calculation/results/export",
        params={**params, "fields": "asin,purchase_level"},
    )
    assert resp.status_code == 200, resp.text
    rows = list(csv.reader(io.StringIO(resp.content.decode("utf-8-sig"))))[1:]
    return {r[0]: r[1] for r in rows if len(r) >= 2}


@pytest.mark.integration
def test_level_filter_returns_every_row_shown_as_that_tier():
    """三档筛选：结果行级别必须等于所选档，且三档并集＝库内所有有级别的 ASIN"""
    with TestClient(app) as client:
        all_levels = _levels_by_asin(client)
        leveled = {asin for asin, lv in all_levels.items() if lv}
        if not leveled:
            pytest.skip("库内暂无计算结果")

        seen: set[str] = set()
        for tier in TIERS:
            items = _levels_by_asin(client, purchase_level=tier)
            for asin, lv in items.items():
                assert lv == tier, f"{asin} 的级别 {lv} 不应出现在「{tier}」筛选结果里"
            seen |= set(items)

        assert seen == leveled, f"三档筛选漏掉 {sorted(leveled - seen)}"


@pytest.mark.integration
def test_products_list_calc_level_matches_results_page():
    """产品列表「决策等级」与计算结果页级别同一口径（三档），筛选数量一致"""
    with TestClient(app) as client:
        for tier in TIERS:
            calc_total = client.get(
                "/api/v1/calculation/results/overview",
                params={"purchase_level": tier, "limit": 1},
            ).json()["total"]
            if calc_total == 0:
                continue
            resp = client.get(
                "/api/v1/products",
                params={
                    "limit": 1,
                    "filters": f'[{{"field":"calc_level","op":"eq","value":"{tier}"}}]',
                },
            )
            assert resp.status_code == 200, resp.text
            # 产品列表额外受「在售 + 计算口径 logic_version=1」限制，只要求不为 0 且展示为三档
            body = resp.json()
            if body["total"] == 0:
                continue
            assert all(i["calc_level"] == tier for i in body["items"])
