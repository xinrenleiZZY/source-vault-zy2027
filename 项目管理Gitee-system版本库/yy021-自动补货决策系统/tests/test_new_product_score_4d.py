"""新品四维评分（2026-10-10 替代六维评分）单元测试

四项：① 广告指标30% ② 近30天产品毛利率30% ③ 成本表单件Profit 20% ④ 到货后剩余售卖天数20%
门槛：总分 ≥ 85 才触发采购；毛利为负时需在分析中提示人工审核。
"""

import pytest

from app.services import new_product_policy as np
from app.services.calc.score import (
    _ad_dim_score,
    _cost_profit_dim_score,
    _gross_profit_dim_score,
    _remaining_days_dim_score,
    calc_new_product_score_4d,
)


@pytest.fixture(autouse=True)
def _reset_cfg():
    """重置全局配置（其他测试会覆盖汇率），保证本套件断言稳定"""
    np._CFG["usd_cny_rate"] = 7.2
    np._CFG["cost_exchange_rate"] = 7.2
    np._CFG["pass_score"] = 85
    yield
    np._CFG["pass_score"] = 85


class _P:
    price = "30"
    cost_price = "19.1450"
    box_quantity = 60
    fba_fee = "5.91"
    referral_fee = "2.55"
    length_cm = 30
    width_cm = 20
    height_cm = 10
    weight_kg = 0.25
    acos_30d = None
    festival = None
    profit_rate = None


class TestDimensions:
    def test_ad_dim_boundary_55pct(self):
        assert _ad_dim_score(0.55, 0.55)[0] == 100      # 恰好 55% 算达标
        assert _ad_dim_score(0.5501, 0.55)[0] == 0
        assert _ad_dim_score(0.20, 0.55)[0] == 100
        assert _ad_dim_score(None, 0.55)[0] == 100      # 无数据按达标放行（与 check_acos 一致）

    def test_gross_profit_bands(self):
        cases = [(0.25, 100), (0.10, 100), (0.08, 90), (0.05, 90), (0.03, 80), (0.01, 80),
                 (0.0, 60), (-0.05, 60), (-0.06, 50), (-0.10, 50), (-0.11, 0), (-0.5, 0)]
        for rate, expect in cases:
            assert _gross_profit_dim_score(rate)[0] == expect, f"毛利率{rate}"
        assert _gross_profit_dim_score(None)[0] == 100   # 无数据放行

    def test_cost_profit_dim(self):
        assert _cost_profit_dim_score(1.23, "海运")[0] == 100
        assert _cost_profit_dim_score(0.0, "海运")[0] == 0
        assert _cost_profit_dim_score(-0.6, "空派")[0] == 0
        assert _cost_profit_dim_score(None, "快递")[0] == 100

    def test_remaining_days_dim(self):
        assert _remaining_days_dim_score(15, 14)[0] == 100
        assert _remaining_days_dim_score(14, 14)[0] == 0   # 需“超14天”
        assert _remaining_days_dim_score(3, 14)[0] == 0
        assert _remaining_days_dim_score(None, 14)[0] == 100


class TestTotalAndThreshold:
    def test_weights_and_total_all_full(self):
        s = calc_new_product_score_4d(acos=0.30, gross_rate=0.20, transport_label="海运",
                                      transport_profit=2.0, remaining_days=30)
        assert s["total"] == 100.0
        assert s["pass"] is True
        balances = [s["dimensions"][k]["balance"] for k in
                    ("ad_score", "gross_profit_score", "cost_profit_score", "remaining_days_score")]
        assert balances == [30.0, 30.0, 20.0, 20.0]
        assert round(sum(s["dimensions"][k]["weight"] for k in s["dimensions"]), 3) == 1.0

    def test_exactly_85_passes(self):
        """广告100 + 毛利50(-10%~-5%) + 成本表100 + 剩余天数100 = 30+15+20+20 = 85 → 通过"""
        s = calc_new_product_score_4d(acos=0.4, gross_rate=-0.08, transport_profit=1.0,
                                      transport_label="海运", remaining_days=20)
        assert s["total"] == 85.0
        assert s["pass"] is True

    def test_70_below_threshold_fails(self):
        """广告100 + 毛利0(<-10%) + 成本表100 + 剩余天数100 = 70 → 不通过"""
        s = calc_new_product_score_4d(acos=0.4, gross_rate=-0.5, transport_profit=1.0,
                                      transport_label="海运", remaining_days=20)
        assert s["total"] == 70.0
        assert s["pass"] is False

    def test_ads_fail_caps_total_below_threshold(self):
        """广告不达标（0分）时最高 70 分，无论如何都达不到 85 → 不触发采购"""
        s = calc_new_product_score_4d(acos=0.9, gross_rate=0.3, transport_profit=5.0,
                                      transport_label="海运", remaining_days=60)
        assert s["total"] == 70.0 and s["pass"] is False

    def test_pass_score_configurable(self):
        s = calc_new_product_score_4d(acos=0.4, gross_rate=-0.08, transport_profit=1.0,
                                      transport_label="海运", remaining_days=20, pass_score=90)
        assert s["total"] == 85.0 and s["pass"] is False

    def test_missing_data_all_pass(self):
        s = calc_new_product_score_4d()
        assert s["total"] == 100.0 and s["pass"] is True
        assert len(s["missing"]) == 4


class TestNegativeGrossProfitNote:

    def test_long_term_remaining_days_note_in_detail(self):
        """长期/无节日新品：第④项用补货周期天数，并在维度明细与分析步骤中注释口径"""
        s = calc_new_product_score_4d(
            acos=0.4, gross_rate=0.12, transport_profit=1.0, transport_label="海运",
            remaining_days=50, remaining_note="长期产品按补货周期50天计到货后可售卖天数",
        )
        dim = s["dimensions"]["remaining_days_score"]
        assert dim["value"] == 100
        assert "长期产品按补货周期50天计到货后可售卖天数" in dim["detail"]
        assert "长期产品按补货周期50天计到货后可售卖天数" in s["detail_text"]

    def test_note_when_negative(self):
        s = calc_new_product_score_4d(acos=0.4, gross_rate=-0.063, transport_profit=1.0,
                                      transport_label="海运", remaining_days=20)
        assert s["notes"] == ["最近30天产品毛利润为负数-6.3%，需人工审核是否需要加订"]

    def test_no_note_when_positive_or_zero(self):
        assert calc_new_product_score_4d(acos=0.4, gross_rate=0.05)["notes"] == []
        assert calc_new_product_score_4d(acos=0.4, gross_rate=0.0)["notes"] == []
        assert calc_new_product_score_4d(acos=0.4, gross_rate=None)["notes"] == []


class TestDecisionIntegration:
    """四维评分接入新品决策：门槛、观察降级、毛利为负提示"""

    def _decide(self, *, acos=0.4, gross_rate=None):
        return np.new_product_decision(
            _P(), [6, 7, 8], acos, 300, 12, "热卖期", None, False, 20,
            gross_rate=gross_rate, gross_source="经营利润报表(2026-10-09)",
        )

    def test_pass_keeps_purchase(self):
        d = self._decide(gross_rate=0.12)      # 毛利≥10% → 100分 → 总分100
        assert d["level"] == "建议采购"
        assert d["suggested_qty"] > 0
        assert d["score_4d"]["total"] == 100.0
        assert d["score_4d"]["pass"] is True
        names = [s["name"] for s in d["steps"]]
        assert "四维评分（采购门槛）" in names

    def test_below_threshold_downgrades_to_observe(self):
        d = self._decide(gross_rate=-0.30)     # 毛利率<-10% → 0分 → 总分 30+0+20+20 = 70
        assert d["level"] == "观察"
        assert d["suggested_qty"] == 0
        assert d["score_4d"]["total"] == 70.0
        assert "四维评分" in d["reason"] and "85" in d["reason"]
        # 毛利为负 → 分析中额外说明
        assert any("需人工审核是否需要加订" in (s.get("reason") or "") for s in d["steps"])
        assert "最近30天产品毛利润为负数" in d["reason"]

    def test_negative_profit_still_purchasable_at_85_with_note(self):
        """毛利 -10%~-5% → 50分 → 30+15+20+20 = 85，仍可采购，但必须带人工审核提示"""
        d = self._decide(gross_rate=-0.08)
        assert d["score_4d"]["total"] == 85.0
        assert d["level"] == "建议采购"
        assert d["suggested_qty"] > 0
        assert "需人工审核是否需要加订" in d["reason"]
        assert d["score_4d"]["notes"] == ["最近30天产品毛利润为负数-8.0%，需人工审核是否需要加订"]

    def test_acos_fail_terminates_before_scoring(self):
        d = self._decide(acos=0.8, gross_rate=0.2)
        assert d["level"] == "终止"
        assert "ACOS" in d["reason"]

    def test_long_term_decision_annotates_remaining_days_basis(self):
        """长期新品（无节日）：分析报告需注明第④项按补货周期天数计"""
        d = self._decide(gross_rate=0.12)
        assert d["remaining_days"] is None            # 长期无销售窗口
        assert d["remaining_days_note"] == "长期产品按补货周期50天计到货后可售卖天数"
        step_names = [s["name"] for s in d["steps"]]
        assert "剩余售卖天数口径说明（长期产品）" in step_names
        note_step = next(s for s in d["steps"] if s["name"] == "剩余售卖天数口径说明（长期产品）")
        assert "补货周期50天" in note_step["reason"]
        assert "补货周期50天" in d["score_4d"]["dimensions"]["remaining_days_score"]["detail"]
