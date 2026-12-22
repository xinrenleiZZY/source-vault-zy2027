"""产品列表 / 计算结果页 筛选口径回归测试

覆盖四类曾经踩过的坑：
1) 字符串列存数值（售价、各项费用）的区间筛选必须按数值比较，不能按字典序
2) 类目排名 / 小类排名是领星返回的 JSON 文本，区间筛选要按里面的排名数值比较
3) 计算结果的「产品等级 / 生命周期」展示值必须与「产品等级 / 生命周期」筛选口径同源
4) 下拉的「未定级 / 未分配 / 未知」要能筛出库里的 NULL/空串
"""

import csv
import io

import pytest
from fastapi.testclient import TestClient

from app.api.v1.products import EMPTY_FILTER_VALUE, _in_range, _json_rank
from app.main import app

API = "/api/v1"


# ── 单元：JSON 排名解析 ─────────────────────────────────

def test_json_rank_parses_object_and_array():
    assert _json_rank('{"category": "Kitchen & Dining", "rank": 170651}') == 170651
    # 小类排名是数组，取最优（数值最小）的排名
    assert _json_rank(
        '[{"category": "Christmas Snow Globes", "rank": 144},'
        ' {"category": "Home Décor Accents", "rank": 130946}]'
    ) == 144
    assert _json_rank("") is None
    assert _json_rank(None) is None
    assert _json_rank("not-json") is None
    assert _json_rank('[{"category": "X"}]') is None
    assert _in_range(_json_rank('[{"rank": 89}]'), "1", "1000") is True
    assert _in_range(_json_rank('[{"rank": 1200}]'), "1", "1000") is False


# ── 接口：字符串型数值列的区间筛选 ──────────────────────

def _levels_export(client: TestClient, **params) -> list[list[str]]:
    resp = client.get(
        f"{API}/products/export-asins",
        params={**params, "fields": "asin,price,referral_fee"},
    )
    assert resp.status_code == 200, resp.text
    return list(csv.reader(io.StringIO(resp.content.decode("utf-8-sig"))))[1:]


def _range(field: str, mn: str, mx: str) -> str:
    import json

    return json.dumps([{"field": field, "op": "range", "min": mn, "max": mx}], ensure_ascii=False)


def _in(field: str, values: list[str]) -> str:
    import json

    return json.dumps([{"field": field, "op": "in", "values": values}], ensure_ascii=False)


@pytest.mark.integration
def test_price_range_filters_numerically():
    """售价 5~10 必须返回区间内的产品（字符串比较时 "9.99" > "10" 会整片漏掉）"""
    with TestClient(app) as client:
        rows = _levels_export(client, filters=_range("price", "5", "10"))
        assert rows, "售价 5~10 不应为空"
        for asin, price, _ in rows:
            assert 5 <= float(price) <= 10, f"{asin} 售价 {price} 不在 5~10 内"

        # 抽样反证：区间外的高价产品不应出现在结果里
        asins = {r[0] for r in rows}
        all_rows = {r[0]: r[1] for r in _levels_export(client)}
        beyond = [a for a, p in all_rows.items() if p and float(p) > 10]
        assert not (asins & set(beyond))


@pytest.mark.integration
def test_fee_range_filters_numerically():
    """佣金 1~3：区间内的值都要命中（原先按字典序会漏 70 条）"""
    with TestClient(app) as client:
        rows = _levels_export(client, filters=_range("referral_fee", "1", "3"))
        assert rows
        for asin, _, fee in rows:
            assert 1 <= float(fee) <= 3, f"{asin} 佣金 {fee} 不在 1~3 内"


@pytest.mark.integration
def test_rank_range_filters_on_parsed_rank():
    """小类排名是 JSON 文本，1~1000 要筛出「最优小类排名在区间内」的产品"""
    with TestClient(app) as client:
        resp = client.get(
            f"{API}/products",
            params={"limit": 5, "filters": _range("small_rank", "1", "1000")},
        )
        assert resp.status_code == 200, resp.text
        body = resp.json()
        assert body["total"] > 0
        for item in body["items"]:
            assert 1 <= _json_rank(item["small_rank"]) <= 1000


@pytest.mark.integration
def test_products_exact_asins_and_multi_select_or_semantics():
    """产品页精确 ASIN 与多选列筛选：项内 OR，并与默认在售状态同时生效。"""
    with TestClient(app) as client:
        sample = client.get(f"{API}/products", params={"limit": 3}).json()["items"]
        assert len(sample) >= 2
        wanted = [sample[0]["asin"], sample[1]["asin"]]
        resp = client.get(
            f"{API}/products",
            params=[("limit", "10"), ("asins", wanted[0]), ("asins", wanted[1])],
        )
        assert resp.status_code == 200, resp.text
        assert {item["asin"] for item in resp.json()["items"]} == set(wanted)
        exported = client.get(
            f"{API}/products/export-asins",
            params=[("fields", "asin"), ("asins", wanted[0]), ("asins", wanted[1])],
        )
        assert exported.status_code == 200, exported.text
        rows = list(csv.reader(io.StringIO(exported.content.decode("utf-8-sig"))))[1:]
        assert [row[0] for row in rows] == sorted(wanted)

        s_count = client.get(
            f"{API}/products", params={"limit": 1, "filters": _in("product_level", ["S"])},
        ).json()["total"]
        d_count = client.get(
            f"{API}/products", params={"limit": 1, "filters": _in("product_level", ["D"])},
        ).json()["total"]
        both = client.get(
            f"{API}/products", params={"limit": 1, "filters": _in("product_level", ["S", "D"])},
        ).json()["total"]
        assert both == s_count + d_count


# ── 接口：空值下拉（未定级 / 未分配 / 未知）──────────────

@pytest.mark.integration
def test_empty_value_filters():
    """未定级 / 未分配 / 未知 应匹配库里的 NULL 或空串"""
    import json

    def filt(field: str, value: str) -> str:
        return json.dumps([{"field": field, "op": "eq", "value": value}], ensure_ascii=False)

    with TestClient(app) as client:
        for field, value in [
            ("product_level", EMPTY_FILTER_VALUE),
            ("primary_operator", EMPTY_FILTER_VALUE),
            ("life_cycle", EMPTY_FILTER_VALUE),
            # 计算结果页的「未知」走字面量，也要等同空值
            ("life_cycle", "未知"),
        ]:
            resp = client.get(f"{API}/products", params={"limit": 5, "filters": filt(field, value)})
            assert resp.status_code == 200, resp.text
            body = resp.json()
            for item in body["items"]:
                shown = (item.get(field) or "").strip()
                # 生命周期的「未知」兼容 NULL / 空串 / 旧数据字面量「未知」。
                if field == "life_cycle":
                    assert shown in ("", "未知"), f"{field} 应为未识别：{item['asin']}"
                else:
                    assert not shown, f"{field} 应为空：{item['asin']}"

        resp = client.get(
            f"{API}/calculation/results/overview",
            params={"limit": 5, "life_cycle": "未知"},
        )
        assert resp.status_code == 200, resp.text
        for item in resp.json()["items"]:
            assert not (item.get("life_cycle") or "").strip()


# ── 接口：计算结果页展示值与筛选口径一致 ─────────────────

@pytest.mark.integration
def test_overview_level_and_lifecycle_display_matches_filter():
    """筛「产品等级=S」「生命周期=热卖期」，列表里该列必须就是筛选值"""
    with TestClient(app) as client:
        for params, field, value in [
            ({"product_level": "S"}, "product_level", "S"),
            ({"product_level": "D"}, "product_level", "D"),
            ({"life_cycle": "热卖期"}, "life_cycle", "热卖期"),
            ({"life_cycle": "下降期"}, "life_cycle", "下降期"),
        ]:
            resp = client.get(
                f"{API}/calculation/results/overview", params={**params, "limit": 200}
            )
            assert resp.status_code == 200, resp.text
            body = resp.json()
            if body["total"] == 0:
                continue
            for item in body["items"]:
                assert (item.get(field) or "") == value, (
                    f"{item['asin']} 筛选 {field}={value} 但展示为 {item.get(field)}"
                )
