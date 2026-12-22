"""acos_30d 回填单元测试（唯一来源：广告活动报表 ad_campaign_stats 的清洗规则）"""

import asyncio
from datetime import date

from scripts.sync_acos import (
    ad_campaign_sync_running,
    aggregate_acos,
    compute_acos,
    fetch_asin_totals,
)


class _FakeResult:
    def __init__(self, row):
        self._row = row

    def first(self):
        return self._row


class _FakeSession:
    """只实现 guard 用到的 execute().first()"""

    def __init__(self, row):
        self._row = row

    async def execute(self, *args, **kwargs):
        return _FakeResult(self._row)


class _CaptureResult:
    def __init__(self, rows):
        self._rows = rows

    def all(self):
        return self._rows


class _CaptureSession:
    def __init__(self, rows):
        self.statement = None
        self._rows = rows

    async def execute(self, statement):
        self.statement = statement
        return _CaptureResult(self._rows)


class TestSyncRunningGuard:
    def test_true_when_ad_campaign_running(self):
        assert asyncio.run(ad_campaign_sync_running(_FakeSession((1,)))) is True

    def test_false_when_no_running_log(self):
        assert asyncio.run(ad_campaign_sync_running(_FakeSession(None))) is False


class TestComputeAcos:
    def test_ratio_decimal(self):
        # 28.83% 场景：花费 2587.71 / 销售额 6262.78 ≈ 0.4132
        assert compute_acos(2587.71, 6262.78) == round(2587.71 / 6262.78, 6)
        assert compute_acos("100", "400") == 0.25

    def test_zero_or_missing_sales_returns_none(self):
        assert compute_acos(100, 0) is None
        assert compute_acos(100, None) is None
        assert compute_acos(100, -5) is None

    def test_missing_or_bad_spends(self):
        assert compute_acos(None, 100) == 0.0     # 无花费=ACOS 0
        assert compute_acos(-1, 100) is None
        assert compute_acos("abc", 100) is None


class TestAggregateAcos:
    def test_sums_across_rows_then_divides(self):
        """同一 ASIN 多行广告组：先分别汇总花费与销售额，再相除（不是逐行 ACOS 求平均）"""
        rows = [
            {"asin": "B01", "spends": 100, "sales": 400},
            {"asin": "B01", "spends": 300, "sales": 600},
        ]
        # (100+300) / (400+600) = 0.4；若按行平均会是 (0.25+0.5)/2=0.375
        assert aggregate_acos(rows) == {"B01": 0.4}

    def test_multiple_asins(self):
        rows = [
            {"asin": "B01", "spends": 10, "sales": 100},
            {"asin": "B02", "spends": 50, "sales": 100},
        ]
        assert aggregate_acos(rows) == {"B01": 0.1, "B02": 0.5}

    def test_asins_with_zero_sales_are_dropped(self):
        rows = [
            {"asin": "B01", "spends": 10, "sales": 100},
            {"asin": "B02", "spends": 88, "sales": 0},      # 有花费无销售额 → 不产出
            {"asin": "B03", "spends": None, "sales": None},
        ]
        assert aggregate_acos(rows) == {"B01": 0.1}

    def test_rows_without_asin_ignored(self):
        rows = [{"asin": None, "spends": 10, "sales": 100}, {"asin": "", "spends": 5, "sales": 50}]
        assert aggregate_acos(rows) == {}

    def test_string_numbers_supported(self):
        rows = [{"asin": "B01", "spends": "100", "sales": "250"}]
        assert aggregate_acos(rows) == {"B01": 0.4}


class TestFetchAsinTotals:
    def test_does_not_filter_current_campaign_state(self):
        session = _CaptureSession([])

        asyncio.run(fetch_asin_totals(session, date(2026, 9, 30), date(2026, 10, 29)))

        sql = str(session.statement)
        assert "ad_campaign_stats.state" not in sql
        assert "ad_campaign_stats.is_summary" in sql
        assert "ad_campaign_stats.asin IS NOT NULL" in sql
