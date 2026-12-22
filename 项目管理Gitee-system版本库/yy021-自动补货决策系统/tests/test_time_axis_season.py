"""销售时间轴：季节类分支单元测试（2026-10 改造）

覆盖：
  · 季节类（名称以「类」结尾）识别（含显式 festival_kind 标记）
  · 季节类不做"已进入销售时间段即不可采购"的短路；需求基准日=季末
  · 季节类：季末已过 → 过季；季内热卖月 → 峰值；季内非热卖月 → 备货/增长
  · 普通节日：仍保持"销售时间段已开始或已结束 → 无法赶上"短路
  · 门禁运输时效口径文案（统一按当前物流淡旺季）
  · next_festival_date 对季节类按「季初」锚定（避免 180 天门禁误跳过）
"""

import asyncio
from datetime import date, datetime, timedelta
from types import SimpleNamespace

import pytest

from app.config import settings
from app.services import festival_lifecycle as fl
from app.services import time_axis as ta
from app.services.time_axis import (
    check_purchase_window,
    get_sales_phase,
    is_season_festival,
    timeline_judge_source,
    transport_basis_text,
)


class _FakeResult:
    def __init__(self, rows):
        self._rows = rows

    def scalars(self):
        return self

    def all(self):
        return self._rows


class _FakeSession:
    """仅实现 next_festival_date 用到的 execute(select(...)).scalars().all()"""

    def __init__(self, records):
        self._records = records

    async def execute(self, *args, **kwargs):
        return _FakeResult(self._records)


def _product(festival="冬季类", product_type="节日产品"):
    return SimpleNamespace(asin="BTESTSEASON", festival=festival, product_type=product_type,
                           category="涂色本", lead_time=17)


def _info(festival="冬季类", *, start=None, end=None, periods=None, hot=(12, 12)):
    return {
        "festival": festival,
        "listing_start": start,
        "festival_date": start,
        "festival_end": end,
        "hot_start_month": hot[0],
        "hot_end_month": hot[1],
        "hot_period": "12月中旬-1月上旬",
        "festival_periods": periods or [],
    }


def _patch_axis(monkeypatch, info, semantic="非装饰品", lead_time=17):
    async def fake_info(_festival, _session):
        return info

    async def fake_semantic(_session, _asin):
        return semantic

    async def fake_lead(_product, _session):
        return lead_time

    monkeypatch.setattr(ta, "get_festival_info", fake_info)
    monkeypatch.setattr(ta, "get_semantic_classification", fake_semantic)
    monkeypatch.setattr(ta, "resolve_lead_time", fake_lead)


class TestSeasonDetection:
    def test_name_suffix(self):
        assert is_season_festival("冬季类") is True
        assert is_season_festival("夏季类", {"festival": "夏季类"}) is True
        assert is_season_festival("万圣节") is False
        assert is_season_festival(None) is False

    def test_explicit_field_wins(self):
        rec = SimpleNamespace(festival_kind="季节类")
        assert is_season_festival("某个自定义名", record=rec) is True

    def test_festival_info_kind_field(self):
        """get_festival_info 返回的 festival_kind 优先（节日改名也不失效）"""
        assert is_season_festival("某个自定义名", {"festival": "某个自定义名", "festival_kind": "季节类"}) is True
        assert is_season_festival("万圣节", {"festival": "万圣节", "festival_kind": None}) is False


class TestSeasonPurchaseWindow:
    def test_in_season_not_blocked_by_period(self, monkeypatch):
        today = date.today()
        info = _info(start=today - timedelta(days=12), end=today + timedelta(days=110),
                     periods=[{"start": today - timedelta(days=12), "end": today + timedelta(days=110), "label": ""}])
        _patch_axis(monkeypatch, info)
        win = asyncio.run(check_purchase_window(_product(), None))
        assert win["can_purchase"] is True
        assert win["recommended_transport"] == "海运"
        sea_days = ta.effective_transport_days(today)["sea"]
        assert win["latest_purchase_date"] == today + timedelta(days=110 - 3 - (17 + sea_days + 3))
        # 关键：不能出现"销售时间段已开始或已结束"这句短路理由
        assert "销售时间段已开始或已结束" not in win["reason"]
        assert "最晚采购日" in win["reason"]
        assert timeline_judge_source(_product(), win).startswith("季节类")

    def test_season_ended_is_over(self, monkeypatch):
        today = date.today()
        info = _info(start=today - timedelta(days=200), end=today - timedelta(days=5),
                     periods=[{"start": today - timedelta(days=200), "end": today - timedelta(days=5), "label": ""}])
        _patch_axis(monkeypatch, info)
        win = asyncio.run(check_purchase_window(_product(), None))
        assert win["can_purchase"] is False
        assert win["recommended_transport"] == "无法赶上"
        assert "本季已于" in win["reason"]
        assert "季末已过" in timeline_judge_source(_product(), win)

    def test_normal_festival_keeps_short_circuit(self, monkeypatch):
        today = date.today()
        info = _info(festival="万圣节", start=today - timedelta(days=3), end=today + timedelta(days=3),
                     periods=[{"start": today - timedelta(days=3), "end": today + timedelta(days=3), "label": "万圣节"}])
        _patch_axis(monkeypatch, info)
        win = asyncio.run(check_purchase_window(_product(festival="万圣节"), None))
        assert win["can_purchase"] is False
        assert "销售时间段已开始或已结束" in win["reason"]
        assert timeline_judge_source(_product(festival="万圣节"), win).startswith("普通节日")

    def test_christmas_sea_cycle_matches_same_transport_days(self, monkeypatch):
        """最晚采购日与补货周期必须使用同一海运天数，不能一个30天、一个40天。"""
        today = date.today()
        christmas = today + timedelta(days=64)
        info = _info(festival="圣诞节", start=christmas, end=christmas, periods=[], hot=(11, 12))
        _patch_axis(monkeypatch, info, lead_time=17)
        win = asyncio.run(check_purchase_window(_product(festival="圣诞节"), None))

        sea_days = ta.effective_transport_days(today)["sea"]
        cycle = 17 + sea_days
        assert win["transport_options"]["sea"]["cycle_days"] == cycle
        assert win["transport_options"]["sea"]["arrival_date_if_ordered_today"] == str(
            today + timedelta(days=cycle)
        )
        expected_sea_latest = christmas - timedelta(days=3 + cycle + 3)
        assert win["transport_options"]["sea"]["latest_purchase_date"] == str(expected_sea_latest)
        # 当前已错过该口径下的海运最晚日，因此顶层应自动回退到更快方式。
        assert win["recommended_transport"] == "空派"


class TestSeasonPhase:
    def test_in_hot_month_is_peak(self, monkeypatch):
        fake_today = date.today().replace(month=12, day=15)

        class _FakeDate(date):
            @classmethod
            def today(cls):
                return fake_today

        # date 是不可变 C 类型，不能直接改 today；用子类替换模块内的 date 名字
        monkeypatch.setattr(ta, "date", _FakeDate)
        info = _info(start=fake_today - timedelta(days=60), end=fake_today + timedelta(days=45))
        _patch_axis(monkeypatch, info)
        phase = asyncio.run(get_sales_phase(_product(), None))
        assert phase["phase"] == ta.PHASE_PEAK
        assert "热卖期" in phase["reason"]

    def test_pre_season_is_prep(self, monkeypatch):
        real_today = date.today()
        # 热卖月份取"非当前月"，避免用例随执行月份飘
        other_month = (real_today.month % 12) + 1
        info = _info(start=real_today, end=real_today + timedelta(days=110), hot=(other_month, other_month))
        _patch_axis(monkeypatch, info)
        phase = asyncio.run(get_sales_phase(_product(), None))
        assert phase["phase"] == ta.PHASE_PREP
        assert "备货期" in phase["reason"]

    def test_ended_is_banned(self, monkeypatch):
        real_today = date.today()
        info = _info(start=real_today - timedelta(days=200), end=real_today - timedelta(days=3))
        _patch_axis(monkeypatch, info)
        phase = asyncio.run(get_sales_phase(_product(), None))
        assert phase["phase"] == ta.PHASE_BANNED
        assert "禁止采购" in phase["reason"]


class TestTransportBasisText:
    def test_decoration_uses_current_season_days(self, monkeypatch):
        monkeypatch.setattr(ta, "date", type("FakeDate", (), {
            "today": classmethod(lambda cls: date(2026, 10, 22)),
        }))
        text = transport_basis_text("装饰品")
        assert "装饰品" in text and "缓冲14天" in text
        assert f"海运{settings.SEA_PEAK_DAYS}天" in text
        assert f"空派{settings.AIR_PEAK_DAYS}天" in text
        assert f"快递{settings.EXPRESS_PEAK_DAYS}天" in text
        assert "当前旺季" in text

    def test_non_decoration_uses_same_current_season_days(self, monkeypatch):
        monkeypatch.setattr(ta, "date", type("FakeDate", (), {
            "today": classmethod(lambda cls: date(2026, 10, 22)),
        }))
        text = transport_basis_text("非装饰品")
        assert "非装饰品" in text and "缓冲3天" in text
        assert f"海运{settings.SEA_PEAK_DAYS}天" in text

    def test_off_season_uses_slow_days(self):
        days = ta.effective_transport_days(date(2026, 3, 1))
        assert days["sea"] == settings.SEA_SLOW_DAYS
        assert days["air"] == settings.AIR_SLOW_DAYS
        assert days["express"] == settings.EXPRESS_SLOW_DAYS


class TestNextFestivalDateSeason:
    """180 天门禁判据：季节类按「季初」锚定，季末已过 → 下一次季初（不应被跳过）"""

    def _run(self, monkeypatch, records, festival="夏季类"):
        async def fake_match(name, session):
            return name

        monkeypatch.setattr(fl, "match_festival_name", fake_match)
        product = SimpleNamespace(festival=festival, product_type="节日产品")
        return asyncio.run(fl.next_festival_date(product, _FakeSession(records)))

    def test_in_season_returns_today(self, monkeypatch):
        today = date.today()
        rec = SimpleNamespace(festival="夏季类", festival_kind=None,
                              listing_start=datetime.combine(today - timedelta(days=20), datetime.min.time()),
                              festival_date=datetime.combine(today + timedelta(days=60), datetime.min.time()),
                              festival_end=datetime.combine(today + timedelta(days=90), datetime.min.time()))
        name, nd = self._run(monkeypatch, [rec])
        assert nd == today

    def test_season_ended_rolls_to_next_start(self, monkeypatch):
        today = date.today()
        start = date(today.year - 1, 3, 1)
        rec = SimpleNamespace(festival="夏季类", festival_kind=None,
                              listing_start=datetime.combine(start, datetime.min.time()),
                              festival_date=datetime.combine(start + timedelta(days=150), datetime.min.time()),
                              festival_end=datetime.combine(start + timedelta(days=150), datetime.min.time()))
        name, nd = self._run(monkeypatch, [rec])
        assert nd is not None and nd > today
        assert (nd.month, nd.day) == (3, 1)          # 锚定季初，而不是顺延季末
        assert (nd - today).days <= 400

    def test_normal_festival_unchanged(self, monkeypatch):
        today = date.today()
        past = today - timedelta(days=40)
        rec = SimpleNamespace(festival="万圣节", festival_kind=None,
                              listing_start=None,
                              festival_date=datetime.combine(past, datetime.min.time()),
                              festival_end=datetime.combine(past, datetime.min.time()))
        name, nd = self._run(monkeypatch, [rec], festival="万圣节")
        assert nd is not None and nd > today
        assert (nd.month, nd.day) == (past.month, past.day)   # 普通节日仍按 festival_date 顺延
