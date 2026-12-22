"""计算结果页筛选：多选（项内 OR / 项间 AND）、多项精确搜索、计算日期区间

对应 2026-10-16 的筛选交互改造：原先所有筛选项都是单选且改完立即生效，
现在改为「多选 + 点搜索才生效」，后端需要支持多值参数与 ASIN 精确列表。
"""

import csv
import io

import pytest
from fastapi.testclient import TestClient

from app.api.v1.calculation import ASIN_FILTER_LIMIT, _as_list
from app.main import app

API = "/api/v1"
OVERVIEW = f"{API}/calculation/results/overview"
EMPTY = "__empty__"


def _total(client: TestClient, params: list[tuple[str, str]]) -> int:
    resp = client.get(OVERVIEW, params=[("limit", "1"), *params])
    assert resp.status_code == 200, resp.text
    return resp.json()["total"]


def _asins(client: TestClient, params: list[tuple[str, str]]) -> set[str]:
    """分页读取全部 ASIN，避免结果超过单页 1000 条后被截断。"""
    out: set[str] = set()
    skip = 0
    while True:
        resp = client.get(OVERVIEW, params=[("limit", "1000"), ("skip", str(skip)), *params])
        assert resp.status_code == 200, resp.text
        body = resp.json()
        page = body["items"]
        out.update(i["asin"] for i in page)
        skip += len(page)
        if not page or skip >= body["total"]:
            return out


def test_as_list_normalizes_values():
    assert _as_list("立即采购") == ["立即采购"]
    assert _as_list(["立即采购", "观察"]) == ["立即采购", "观察"]
    assert _as_list("立即采购,观察，暂停") == ["立即采购", "观察", "暂停"]
    assert _as_list("A B\nC;D") == ["A", "B", "C", "D"]
    assert _as_list(["A", "A", ""]) == ["A"]
    assert _as_list(None) == []


@pytest.mark.integration
def test_multi_select_is_or_within_one_filter_and_and_across_filters():
    """同一筛选内多值 = 并集；不同筛选之间 = 交集"""
    with TestClient(app) as client:
        immediate = _total(client, [("purchase_level", "立即采购")])
        observe = _total(client, [("purchase_level", "观察")])
        both = _total(client, [("purchase_level", "立即采购"), ("purchase_level", "观察")])
        assert both == immediate + observe, "级别多选应为两档并集"

        # 逗号分隔写法等价
        assert _total(client, [("purchase_level", "立即采购,观察")]) == both

        # 跨筛选 AND：多选并集里再按负责人收窄，结果必须变少（或相等）
        narrowed = _total(client, [("purchase_level", "立即采购"), ("purchase_level", "观察"),
                                   ("operator", "何紫欣")])
        assert narrowed <= both


@pytest.mark.integration
def test_multi_select_level_and_lifecycle_with_empty_option():
    """等级/生命周期的多选与空值选项（未定级 / 未知）"""
    with TestClient(app) as client:
        s = _total(client, [("product_level", "S")])
        d = _total(client, [("product_level", "D")])
        assert _total(client, [("product_level", "S"), ("product_level", "D")]) == s + d

        empty_level = _total(client, [("product_level", EMPTY)])
        assert empty_level > 0
        assert _total(client, [("product_level", "S"), ("product_level", EMPTY)]) == s + empty_level

        heat = _total(client, [("life_cycle", "热卖期")])
        unknown = _total(client, [("life_cycle", "未知")])
        assert unknown > 0
        assert _total(client, [("life_cycle", "热卖期"), ("life_cycle", "未知")]) == heat + unknown


@pytest.mark.integration
def test_precise_asin_search_matches_exactly():
    """多项精确搜索：按 ASIN 精确命中，支持重复/大小写/脏分隔符，且与其它筛选 AND"""
    with TestClient(app) as client:
        all_items = client.get(OVERVIEW, params={"limit": 3}).json()["items"]
        sample = [i["asin"] for i in all_items]
        assert len(sample) >= 2

        got = _asins(client, [("asins", sample[0]), ("asins", sample[1])])
        assert got == set(sample[:2])

        # 逗号 / 换行 / 小写 混合输入
        mixed = f"{sample[0].lower()},\n {sample[1]} "
        assert _asins(client, [("asins", mixed)]) == set(sample[:2])

        # 不存在的 ASIN 直接为空
        assert _total(client, [("asins", "B000000000")]) == 0

        # 精确列表 + 其它筛选 = AND
        narrowed = _asins(client, [("asins", ",".join(sample)), ("purchase_level", "暂停")])
        assert narrowed <= set(sample)


@pytest.mark.integration
def test_precise_asin_search_rejects_over_limit():
    """超过上限直接 400 报错，不静默截断"""
    with TestClient(app) as client:
        too_many = [f"B{idx:09d}" for idx in range(ASIN_FILTER_LIMIT + 1)]
        resp = client.get(OVERVIEW, params=[("limit", "1"), ("asins", ",".join(too_many))])
        assert resp.status_code == 400, resp.text
        assert str(ASIN_FILTER_LIMIT) in resp.json()["detail"]


@pytest.mark.integration
def test_calc_date_range_window():
    """计算日期区间：窗口内有结果的 ASIN，展示窗口内最新一条；单日等价于当天"""
    with TestClient(app) as client:
        # 取库内最近两个有计算结果的日期
        days = _recent_calc_days(client)
        if len(days) < 2:
            pytest.skip("库内计算日期不足两天")
        latest, prev = days[0], days[1]

        latest_only = _asins(client, [("calc_date", latest)])
        assert latest_only, f"{latest} 应有计算结果"
        for asin in list(latest_only)[:5]:
            item = next(i for i in client.get(
                OVERVIEW, params=[("limit", "1000"), ("calc_date", latest)]
            ).json()["items"] if i["asin"] == asin)
            assert str(item["calc_date"])[:10] == latest, "单日筛选应展示当天的结果"

        window = _asins(client, [("calc_date_from", prev), ("calc_date_to", latest)])
        assert latest_only <= window, "区间应包含单日结果"
        # 区间内展示的是窗口内最新一条
        items = client.get(
            OVERVIEW, params=[("limit", "1000"), ("calc_date_from", prev), ("calc_date_to", latest)]
        ).json()["items"]
        for item in items[:20]:
            d = str(item["calc_date"])[:10]
            assert prev <= d <= latest, f"{item['asin']} 展示日期 {d} 超出窗口"


@pytest.mark.integration
def test_export_scope_matches_multi_select_filters():
    """导出范围 = 当前多选/精确筛选的全量结果"""
    with TestClient(app) as client:
        params = [("purchase_level", "立即采购"), ("purchase_level", "观察")]
        total = _total(client, params)
        resp = client.get(
            f"{API}/calculation/results/export",
            params=[*params, ("fields", "asin,purchase_level")],
        )
        assert resp.status_code == 200, resp.text
        rows = list(csv.reader(io.StringIO(resp.content.decode("utf-8-sig"))))[1:]
        assert len(rows) == total
        assert {r[1] for r in rows} <= {"立即采购", "观察"}


@pytest.mark.integration
def test_export_center_job_supports_multi_value_and_asins():
    """导出中心工单：多值筛选 + 精确 ASIN 列表要跟列表同口径（"导出的就是当前筛选"）"""
    import time

    jobs_api = f"{API}/export-center/jobs"
    with TestClient(app) as client:
        items = client.get(OVERVIEW, params={"limit": 3}).json()["items"]
        sample = ",".join(i["asin"] for i in items[:2])
        params = {"asins": sample, "purchase_level": ["暂停", "观察"]}
        expect = _total(client, [("asins", sample), ("purchase_level", "暂停,观察")])

        resp = client.post(jobs_api, json={
            "source": "calculation",
            "params": params,
            "fields": ["asin", "purchase_level"],
            "summary": "精确 2 个 ASIN ｜ 级别 暂停 / 观察",
            "source_path": "/calculation",
        })
        assert resp.status_code == 200, resp.text
        job_id = resp.json()["job_id"]

        detail = {}
        deadline = time.time() + 60
        while time.time() < deadline:
            detail = client.get(f"{jobs_api}/{job_id}").json()
            if detail["status"] in ("done", "failed"):
                break
            time.sleep(0.3)
        assert detail.get("status") == "done", detail.get("error_message")
        assert detail["total_rows"] == expect

        dl = client.get(f"{jobs_api}/{job_id}/download")
        assert dl.status_code == 200, dl.text
        rows = list(csv.reader(io.StringIO(dl.content.decode("utf-8-sig"))))[1:]
        assert {r[0] for r in rows} <= set(sample.split(","))
        assert {r[1] for r in rows} <= {"暂停", "观察"}
        client.delete(f"{jobs_api}/{job_id}")


def _recent_calc_days(client: TestClient) -> list[str]:
    """库内最近有计算结果的日期（降序，去重）"""
    resp = client.get(f"{API}/calculation/run-summary")
    assert resp.status_code == 200, resp.text
    days: list[str] = []
    skip = 0
    while True:
        body = client.get(OVERVIEW, params={"limit": 1000, "skip": skip}).json()
        items = body["items"]
        for item in items:
            d = item.get("calc_date")
            if d and str(d)[:10] not in days:
                days.append(str(d)[:10])
        skip += len(items)
        if not items or skip >= body["total"]:
            break
    return sorted(days, reverse=True)
