"""广告活动报表抓取单元测试（全字段映射 / 汇总行 / 翻页 / ASIN 提取 / 档案ID解析）"""

import asyncio
import re
from datetime import date, datetime

import pytest
from sqlalchemy import inspect
from sqlalchemy.orm import class_mapper

from app.models.ad_campaign_stat import AdCampaignStat
from scripts.sync_ad_campaign_report import (
    DEFAULT_PROFILE_IDS,
    _bool,
    _build_payload,
    _d,
    _dt,
    _extract,
    _f,
    _report_date,
    _text,
    extract_asin,
    fetch_page_with_retry,
    page_records,
    resolve_profile_ids,
    split_page,
    sync_ad_campaign_report,
)

# 接口实测返回的全部字段（147 个），用于保证模型列与接口字段一一对应、不漏字段
API_KEYS = [
    "acos", "ad_group_creative_type", "ad_group_creative_type_count", "ad_units",
    "ad_units_percent", "ads_type", "applied_templates", "avg_impressions_frequency",
    "avg_over_budget_time", "bid", "bid_optimization", "bidding", "bidding_type", "bn_cvr",
    "bn_orders", "bn_orders_percentage", "bn_sales", "bn_sales_percentage", "bn_total_ad_clicks",
    "bn_total_ad_orders", "bn_total_ad_sales", "bn_total_ad_units", "bn_units",
    "bn_units_percentage", "branded_search", "budget", "budget_type", "budget_type_sc",
    "campaign_budget_suggestion_end_date", "campaign_budget_suggestion_percent_time_in_budget",
    "campaign_budget_suggestion_start_date", "campaign_id", "clicks", "clicks_percent",
    "complete_views", "cost_type", "cpa", "cpc", "creation_date", "creative_asins",
    "creative_type", "ctr", "cumulative_reach", "cvr", "daily_budget", "default_bid",
    "department_id", "direct_acos", "direct_orders", "direct_orders_percent", "direct_roas",
    "direct_sales", "direct_sales_percent", "direct_unit_price", "direct_units",
    "direct_units_percent", "dpv", "dpv_clicks", "end_date", "entity_level_hash",
    "fist_quartile_views", "goal", "impressions", "impressions_percent", "indirect_acos",
    "indirect_orders", "indirect_orders_of_orders_percent", "indirect_orders_percent",
    "indirect_roas", "indirect_sales", "indirect_sales_percent", "indirect_unit_price",
    "indirect_units", "indirect_units_percent", "is_apply_rule", "is_apply_time",
    "is_can_forecast", "is_multi_ad_groups_enabled", "key", "last_over_budget_at", "meta_uuid",
    "midpoint_views", "name", "oaOrders_percent", "oaSales_percent", "off_amazon_settings",
    "optimization_conditions", "optimization_entity_type", "optimization_rule_criteria_value",
    "optimization_rule_desc", "optimization_rule_id", "orders", "orders_percent",
    "over_budget_data", "placement_home", "placement_product_page", "placement_rest_of_search",
    "placement_top", "portfolio_id", "portfolio_name", "profile_id", "recommends", "roas",
    "rule_group_uuids", "sales", "sales_percent", "service_status", "serving", "serving_status",
    "site_restrictions", "site_restrictions_desc", "spends", "spends_percent", "sponsored_type",
    "start_date", "state", "step_budget_object_uuid", "step_budget_template_uuid",
    "store_country", "store_id", "store_name", "store_type", "suggestion_budget",
    "surplus_budget", "tactic", "tags", "target_type", "targeting_type", "third_quartile_views",
    "timing_base_value", "timing_tactic_ads_type", "timing_tactic_entity_type",
    "top_of_search_impression_share", "unit_price", "unmutes", "update_ex_at", "updated_at",
    "vcpm", "vcpm_clicks", "vcpm_impressions", "vcpm_spends", "vctr", "video_5second_views",
    "video_5second_views_rate", "view_impressions", "view_impressions_percent", "vtr",
]

DERIVED = ("id", "asin", "period_start", "period_end", "is_summary", "raw_data", "synced_at")


def _summary(**kw) -> dict:
    """每页首条汇总行：campaign_id / name 为空"""
    base = {"campaign_id": None, "name": None}
    base.update(kw)
    return base


def _campaign(cid: str, name: str = "广告活动-B07K81R16X-test", **kw) -> dict:
    return _summary(campaign_id=cid, name=name, **kw)


class TestSchemaCoverage:
    def test_all_api_fields_have_columns(self):
        cols = {c.name for c in AdCampaignStat.__table__.columns}
        assert set(API_KEYS) - cols == set(), "模型缺少接口字段"

    def test_no_unexpected_columns(self):
        cols = {c.name for c in AdCampaignStat.__table__.columns}
        assert cols - set(API_KEYS) == set(DERIVED), "模型列名与接口字段不一致"

    def test_column_count(self):
        assert len(AdCampaignStat.__table__.columns) == len(API_KEYS) + len(DERIVED)

    def test_migration_matches_model(self):
        """迁移文件里的建表 DDL 列必须与模型列一致（防止两边漂移）"""
        sql = open("alembic/versions/0006_ad_campaign_stats.py", encoding="utf-8").read()
        block = sql.split("CREATE TABLE IF NOT EXISTS ad_campaign_stats (", 1)[1].split("\n        )", 1)[0]
        ddl_cols = set()
        for raw in block.splitlines():
            line = raw.strip()
            if not line or line.split()[0].upper() in {"CONSTRAINT", "UNIQUE", "PRIMARY", "FOREIGN", "CHECK"}:
                continue
            name = line.split()[0]
            ddl_cols.add(name.replace('"', ""))
        assert ddl_cols == {c.name for c in AdCampaignStat.__table__.columns}

    def test_record_keys_map_to_model_attributes(self):
        """落库字典的键必须是 ORM 属性名（批量 insert 依赖这一点）"""
        attrs = {a.key for a in class_mapper(AdCampaignStat).attrs}
        for rec in (
            _extract(_campaign("c1"), date(2026, 9, 11), date(2026, 10, 10)),
            _extract(_summary(), date(2026, 9, 11), date(2026, 10, 10), is_summary=True),
        ):
            assert set(rec) <= attrs
        assert "synced_at" in attrs
        assert {c.name for c in inspect(AdCampaignStat).columns} == {c.name for c in AdCampaignStat.__table__.columns}


class TestScalars:
    def test_float_formats(self):
        assert _f("1,234.56") == 1234.56
        assert _f("28.83%") == 28.83
        assert _f("45010") == 45010.0
        assert _f(237988) == 237988.0
        assert _f("") is None and _f(None) is None and _f("--") is None
        assert _f(True) is None          # 布尔不当作数值

    def test_bool_formats(self):
        assert _bool(True) is True and _bool(False) is False
        assert _bool("false") is False and _bool("1") is True
        assert _bool(None) is None

    def test_date_and_datetime(self):
        assert _d("2025-11-06") == date(2025, 11, 6)
        assert _d("") is None and _d("--") is None
        assert _dt("2026-10-10 17:07:37") == datetime(2026, 10, 10, 17, 7, 37)
        assert _dt(None) is None

    def test_text_json(self):
        assert _text(["VIDEO"]) == '["VIDEO"]'
        assert _text({"a": 1}) == '{"a": 1}'
        assert _text("") is None and _text(None) is None


class TestAsin:
    def test_extract_from_name(self):
        assert extract_asin("11.7suggest-kw+人群-B07K81R16X-juan") == "B07K81R16X"
        assert extract_asin("B08DNLTQQ3-sug-halloween-xin") == "B08DNLTQQ3"

    def test_no_asin(self):
        assert extract_asin("纯中文活动名") is None
        assert extract_asin(None) is None


class TestPayload:
    def test_report_date_and_profile_ids(self):
        payload = _build_payload(["a", "b"], date(2026, 9, 11), date(2026, 10, 10), page=2, length=50)
        assert payload["report_date"] == "2026-09-11 - 2026-10-10"
        assert payload["profile_id"] == "a"           # 单数取列表首个
        assert payload["profile_ids"] == ["a", "b"]
        assert payload["page"] == 2 and payload["length"] == 50
        assert payload["only_over_budget"] == 0 and payload["ads_strategy"] == []

    def test_report_date_helper(self):
        assert _report_date(date(2026, 9, 11), date(2026, 10, 10)) == "2026-09-11 - 2026-10-10"


class TestSplitPage:
    def test_splits_summary_and_rows(self):
        items = [_summary(spends="230890.56"), _campaign("c1"), _campaign("c2")]
        summary, rows = split_page(items)
        assert summary["spends"] == "230890.56"
        assert [r["campaign_id"] for r in rows] == ["c1", "c2"]

    def test_page_without_rows(self):
        summary, rows = split_page([_summary()])
        assert summary is not None and rows == []


class TestPageRecords:
    def test_summary_row_saved_only_once_across_pages(self):
        """接口每页都返回汇总行，落库只保留首屏那条（否则唯一键冲突）"""
        seen: set[str] = set()
        saved = False
        all_records = []
        for items in (
            [_summary(spends="100"), _campaign("c1"), _campaign("c2")],
            [_summary(spends="100"), _campaign("c3")],
            [_summary(spends="100")],
        ):
            recs, saved = page_records(items, date(2026, 9, 11), date(2026, 10, 10), seen, saved)
            all_records.extend(recs)
        assert sum(1 for r in all_records if r["is_summary"]) == 1
        assert [r["campaign_id"] for r in all_records if not r["is_summary"]] == ["c1", "c2", "c3"]


class TestExtract:
    def test_full_field_mapping(self):
        item = _campaign(
            "433144105538486", "11.7suggest-kw-juan-B07K81R16X",
            profile_id="3111436977130149", store_name="Jollylife Direct-US", store_country="US",
            store_id=361418765, department_id="90136117059997696", key="433144105538486",
            spends="2,587.71", sales="6262.78", acos="41.32", roas="2.42", ctr="1.45", cvr="10.59",
            orders="365", clicks=3448, impressions=237988, ad_units=389, budget="150.00",
            direct_acos="41.52", indirect_acos="8352.84", is_apply_rule=False,
            tags=[], bidding={"adjustments": []}, state="enabled",
            start_date="2025-11-06", end_date=None, creation_date="2025-11-07 15:22:24",
            updated_at="2026-10-10 17:07:37",
        )
        rec = _extract(item, date(2026, 9, 11), date(2026, 10, 10))

        # 接口字段全覆盖：每列都有值键（缺字段写 None，不报错）
        assert set(rec) == set(API_KEYS) | (set(DERIVED) - {"id", "synced_at"})
        assert rec["campaign_id"] == "433144105538486"
        assert rec["name"] == "11.7suggest-kw-juan-B07K81R16X"
        assert rec["asin"] == "B07K81R16X"
        assert rec["is_summary"] is False
        # 数值/字符串/JSON/布尔/日期各类转换
        assert rec["spends"] == 2587.71
        assert rec["acos"] == 41.32                  # 接口原值（百分数），不做换算
        assert rec["direct_acos"] == 41.52
        assert rec["orders"] == 365.0
        assert rec["store_id"] == "361418765"        # 大整数 ID 存文本，避免精度丢失
        assert rec["department_id"] == "90136117059997696"
        assert rec["tags"] == "[]"                   # 数组存 JSON 原文
        assert rec["bidding"] == '{"adjustments": []}'
        assert rec["is_apply_rule"] is False
        assert rec["start_date"] == date(2025, 11, 6)
        assert rec["end_date"] is None
        assert rec["creation_date"] == datetime(2025, 11, 7, 15, 22, 24)
        assert rec["period_start"] == date(2026, 9, 11)
        assert rec["period_end"] == date(2026, 10, 10)
        assert "B07K81R16X" in rec["raw_data"]

    def test_missing_fields_become_none(self):
        rec = _extract(_campaign("c1"), date(2026, 9, 11), date(2026, 10, 10))
        assert rec["spends"] is None and rec["acos"] is None and rec["tags"] is None

    def test_summary_row_marked(self):
        rec = _extract(_summary(spends="230890.56", acos="28.83"),
                       date(2026, 9, 11), date(2026, 10, 10), is_summary=True)
        assert rec["is_summary"] is True
        assert rec["asin"] is None
        assert rec["profile_id"] == "" and rec["campaign_id"] == ""   # 唯一键占位
        assert rec["spends"] == 230890.56 and rec["acos"] == 28.83


class TestProfileIds:
    def test_default(self, monkeypatch):
        monkeypatch.delenv("LX_AD_PROFILE_IDS", raising=False)
        assert resolve_profile_ids(None) == DEFAULT_PROFILE_IDS

    def test_env_override(self, monkeypatch):
        monkeypatch.setenv("LX_AD_PROFILE_IDS", " a1 , a2 ,, ")
        assert resolve_profile_ids(None) == ["a1", "a2"]

    def test_arg_overrides_env(self, monkeypatch):
        monkeypatch.setenv("LX_AD_PROFILE_IDS", "env1")
        assert resolve_profile_ids("arg1,arg2") == ["arg1", "arg2"]


class TestSyncFlow:
    """用假 fetch_page 覆盖整条链路（不联网、不写库）"""

    def test_page_retry_succeeds_after_transient_error(self, monkeypatch):
        import scripts.sync_ad_campaign_report as m
        calls = {"n": 0}

        def flaky(*a, **k):
            calls["n"] += 1
            if calls["n"] < 3:
                raise ConnectionError("station timeout")
            return [_summary(), _campaign("c1")]

        monkeypatch.setattr(m, "fetch_page", flaky)
        items = fetch_page_with_retry(["p1"], date(2026, 9, 11), date(2026, 10, 10), 1, 100, sleep_sec=0)
        assert calls["n"] == 3
        assert len(items) == 2

    def test_page_retry_raises_after_all_attempts(self, monkeypatch):
        import scripts.sync_ad_campaign_report as m
        calls = {"n": 0}

        def always_fail(*a, **k):
            calls["n"] += 1
            raise ConnectionError("station down")

        monkeypatch.setattr(m, "fetch_page", always_fail)
        with pytest.raises(ConnectionError):
            fetch_page_with_retry(["p1"], date(2026, 9, 11), date(2026, 10, 10), 1, 100,
                                  retries=2, sleep_sec=0)
        assert calls["n"] == 2

    def _install(self, monkeypatch, pages: dict[int, list[dict]]):
        import scripts.sync_ad_campaign_report as m
        seen_pages: list[int] = []

        def fake_fetch(profile_ids, start, end, page=1, length=100):
            seen_pages.append(page)
            return pages.get(page, [])

        monkeypatch.setattr(m, "fetch_page", fake_fetch)
        return seen_pages

    def test_dry_run_full_pages(self, monkeypatch):
        pages = {
            1: [_summary(spends="100", sales="400", acos="25")] + [_campaign(f"c{i}") for i in range(1, 101)],
            2: [_summary(spends="100", sales="400", acos="25")] + [_campaign(f"c{i}") for i in range(101, 151)],
        }
        seen = self._install(monkeypatch, pages)
        stats = asyncio.run(sync_ad_campaign_report(
            start="2026-09-11", end="2026-10-10", profile_ids=["p1"], dry_run=True,
        ))
        assert seen == [1, 2]                    # 第2页不足一页 → 停止
        assert stats["pages"] == 2
        assert stats["total"] == 152             # 101 + 51，含每页汇总行
        assert stats["written"] == 0             # dry-run 不写库
        assert stats["summary_spends"] == 100.0
        assert stats["summary_acos"] == 25.0

    def test_dedupes_campaign_ids(self, monkeypatch):
        pages = {
            1: [_summary()] + [_campaign("c1"), _campaign("c2")],
            2: [_summary()] + [_campaign("c2"), _campaign("c3")],
            3: [_summary()],
        }
        seen = self._install(monkeypatch, pages)
        stats = asyncio.run(sync_ad_campaign_report(
            start="2026-09-11", end="2026-10-10", profile_ids=["p1"], dry_run=True, page_size=2,
        ))
        assert seen == [1, 2, 3]
        assert stats["total"] == 7               # 3 + 3 + 1（含每页汇总行）

    def test_empty_first_page_keeps_data(self, monkeypatch):
        seen = self._install(monkeypatch, {1: []})
        stats = asyncio.run(sync_ad_campaign_report(
            start="2026-09-11", end="2026-10-10", profile_ids=["p1"],
        ))
        assert seen == [1]
        assert stats["written"] == 0 and stats["errors"] == []

    def test_fetch_error_recorded(self, monkeypatch):
        import scripts.sync_ad_campaign_report as m
        monkeypatch.setattr(m, "fetch_page", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom")))
        stats = asyncio.run(sync_ad_campaign_report(
            start="2026-09-11", end="2026-10-10", profile_ids=["p1"],
        ))
        assert stats["written"] == 0
        assert stats["errors"] and "boom" in stats["errors"][0]
