# -*- coding: utf-8 -*-
"""Step7 采购触发判断优先于打分系统（2026-10-15 用户确认口径）

问题（B075RPYNJF，老品节日产品）：
  Step7 已判定「无需采购」（节日窗口 remaining=0，库存＋在途已覆盖）→ Step10 打分 80 分
  → 等级「立即采购」→ 三裁判之「规则裁判」= 采购；与 AI 的「观察」1:1 时按规则裁判为准
  → 被翻成「需要采购」并兜底出建议量 150。
口径：Step7 的「库存已覆盖销售窗口」为权威结论 → 打分系统的采购裁定失效（分数照常展示）。
"""

import pytest

from app.services.calc.inventory import _arbitrate_verdicts, _step7_authoritative
from app.services.calc.suggest import _calc_purchase_trigger


class _P:
    life_cycle = "增长期"
    festival = "圣诞节"
    box_quantity = 75


def _festival_window(remaining: int) -> dict:
    return {
        "window_months": [10, 11, 12],
        "window_estimate": 858,
        "remaining": remaining,
        "coverage_days": 71,
        "coverage_until": "2026-12-25",
        "coverage_demand_total": 858,
        "coverage_months": [],
        "g": -0.2197,
    }


def _inventory(**kw) -> dict:
    inv = {"available_stock": 2692, "life_cycle": "增长期", "lx_used": False}
    inv.update(kw)
    return inv


def test_festival_window_covered_marks_coverage():
    """节日窗口 remaining=0（库存＋在途已覆盖）→ 无需采购 + 打 coverage_covered 标记"""
    inv = _inventory(festival_window=_festival_window(0))
    trig = _calc_purchase_trigger({}, inv, _P(), 20)
    assert trig["purchase_trigger"] == "无需采购"
    assert trig["coverage_covered"] is True


def test_festival_window_not_covered_no_marker():
    """窗口仍有缺口 → 需要采购，不打标记（打分系统照常参与裁定）"""
    inv = _inventory(festival_window=_festival_window(300))
    trig = _calc_purchase_trigger({}, inv, _P(), 20)
    assert trig["purchase_trigger"] == "需要采购"
    assert "coverage_covered" not in trig


def test_inventory_days_over_cycle_marks_coverage():
    """长期/统一分支：库存覆盖天数高于补货周期 → 同样是「已覆盖」权威结论"""
    inv = _inventory(long_term_window={
        "coverage_days": 365,
        "coverage_until": "2027-10-15",
        "coverage_demand_total": 100,
        "coverage_months": [],
        "window_start": "2026-10-16",
        "window_end": "2026-12-31",
    })
    trig = _calc_purchase_trigger({}, inv, _P(), 20)
    assert trig["purchase_trigger"] == "无需采购"
    assert trig["coverage_covered"] is True


@pytest.mark.parametrize("trigger,special,expected", [
    ({"purchase_trigger": "无需采购", "coverage_covered": True}, False, True),
    ({"purchase_trigger": "无需采购"}, False, False),          # 无覆盖事实（如无有效库存天数）不打标
    ({"purchase_trigger": "需要采购", "coverage_covered": True}, False, False),
    ({"purchase_trigger": "无需采购", "coverage_covered": True}, True, False),  # 特例加订已改写
    ({"purchase_trigger": "无需采购", "coverage_covered": False}, False, False),
    ({}, False, False),
    (None, False, False),
])
def test_step7_authoritative_boundaries(trigger, special, expected):
    assert _step7_authoritative(trigger, special) is expected


def test_arbitration_observation_wins_after_step7_override():
    """规则裁判被校正为「观察」后，与 AI「观察」两票一致 → 观察（80 分不再翻成采购）"""
    verdict, _reason, _votes = _arbitrate_verdicts("观察", None, "观察")
    assert verdict == "观察"


def test_arbitration_purchase_verdict_would_win_without_override():
    """反证（修复前的错误行为）：规则裁判「采购」与 AI「观察」1:1 → 按规则裁判判「采购」"""
    verdict, _reason, _votes = _arbitrate_verdicts("采购", None, "观察")
    assert verdict == "采购"
