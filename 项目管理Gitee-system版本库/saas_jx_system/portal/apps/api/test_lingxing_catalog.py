"""领星接口目录：分类、检索、帮助、参数透传调用 离线测试。"""
import asyncio
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.services import lingxing_catalog as c  # noqa: E402
from app.services import lingxing_proxy  # noqa: E402

FAKE = [
    {
        "id": "a1", "name": "FBA库存列表（get_fba_stock_list）",
        "url": "https://openmcp.lingxing.com/mcp-servers/lingxing-mcp",
        "method": "POST", "kind": "mcp",
        "description": "FBA 库存列表（可售/预留/在途/库存天数）",
        "params": {"search_field": "msku", "search_value": "", "offset": 0, "length": 100},
    },
    {
        "id": "a2", "name": "广告活动报告（ad_campaign_report）",
        "url": "https://openmcp.lingxing.com/mcp-servers/lingxing-mcp",
        "method": "POST", "kind": "mcp",
        "description": "广告活动报告",
        "params": {"start_date": "", "end_date": "", "offset": 0, "length": 100},
    },
    {
        "id": "a3", "name": "订单利润报表（query_order_profit_list）",
        "url": "https://openmcp.lingxing.com/mcp-servers/lingxing-mcp",
        "method": "POST", "kind": "mcp",
        "description": "订单利润报表",
        "params": {"start_date": "", "end_date": "", "search_value": []},
    },
    {
        "id": "a4", "name": "采购单看板（purchaseOrderBoard）",
        "url": "https://huizhixin.lingxing.com/api/purchase_report/purchaseOrderBoard",
        "method": "POST", "kind": "web",
        "description": "采购单看板",
        "params": {"start_date": "", "end_date": "", "offset": 0, "length": 20},
    },
    {
        "id": "a5", "name": "UPC列表",
        "url": "https://huizhixin.lingxing.com/api/module/listingPublish/upc.manager/getList",
        "method": "GET", "kind": "web",
        "description": "UPC 池列表",
        "params": {"offset": 0, "length": 20, "search_code": ""},
    },
]


def setup():
    c._CATALOG = [c.normalize_api(x) for x in FAKE]
    c._CATALOG_AT = time.monotonic()


def test_categories():
    setup()
    by_name = {a["name"]: a["category"] for a in c.load_catalog()}
    assert by_name["FBA库存列表（get_fba_stock_list）"] == "库存与补货"
    assert by_name["广告活动报告（ad_campaign_report）"] == "广告与市场"
    assert by_name["订单利润报表（query_order_profit_list）"] == "销售与利润"
    assert by_name["采购单看板（purchaseOrderBoard）"] == "采购与订单"
    assert by_name["UPC列表"] == "商品与Listing"


def test_search():
    setup()
    hits = c.search("FBA库存")
    assert hits and hits[0]["name"].startswith("FBA库存")
    hits = c.search("广告")
    assert any("广告" in x["name"] for x in hits)


def test_help_query_detection():
    assert c.is_help_query("FBA库存接口怎么传参")
    assert c.is_help_query("领星有哪些库存接口")
    assert c.is_help_query("领星 API 支持哪些广告报表")
    assert not c.is_help_query("今天采购日报")
    assert not c.is_help_query("B0FH2HJBYQ 现在要不要补货")


def test_detect_explicit_api_by_tool_name():
    setup()
    q = "FBA库存列表（get_fba_stock_list）,获取3日内的列表数据"
    assert c.looks_like_api_query(q)
    api = c.detect_explicit_api(q)
    assert api and api["name"].startswith("FBA库存")
    api2 = c.detect_explicit_api("采购单看板怎么用")
    assert api2 and api2["name"].startswith("采购单看板")


def test_help_text_contains_params():
    setup()
    api = c.find_api("get_fba_stock_list")
    text = "\n".join(c.api_help_text(api))
    assert "FBA库存" in text and "search_field" in text
    assert "鉴权头由服务站自动注入" in text


def test_plan_help_mode():
    setup()
    plan = asyncio.run(c.plan("FBA库存接口怎么传参"))
    assert plan["mode"] == "detail"
    assert plan["api"]["name"].startswith("FBA库存")


def test_plan_groups_mode():
    setup()
    plan = asyncio.run(c.plan("领星接口有哪些分类"))
    assert plan["mode"] == "groups" and plan["groups"]
    text = c.groups_summary(plan["groups"])
    assert "库存与补货" in text and "商品与Listing" in text


def test_plan_detail_mode_purchase_board():
    setup()
    for q in ("采购单看板怎么传参数", "采购单看板怎么用"):
        plan = asyncio.run(c.plan(q))
        assert plan["mode"] == "detail", plan
        assert plan["api"]["name"].startswith("采购单看板")
        text = "\n".join(c.api_help_text(plan["api"]))
        assert "参数模板" in text and "start_date" in text
        assert "调用示例（小汇）" in text


def test_plan_call_mode_and_params():
    setup()
    plan = asyncio.run(
        c.plan("用领星接口查 B0FH2HJBYQ 2026-10-01 到 2026-10-29 的FBA库存")
    )
    assert plan["mode"] == "call"
    assert plan["api"]["name"].startswith("FBA库存")
    assert plan["params"]["search_value"] == "B0FH2HJBYQ"
    assert "start_date" not in plan["params"] or plan["params"]["start_date"] == ""


def test_execute_passes_api_name_and_params():
    setup()
    captured = {}

    async def fake_call(api_name=None, api_id=None, params=None):
        captured["name"] = api_name
        captured["params"] = params
        return {"success": True, "data": [{"msku": "X", "available": 10}], "total": 1}

    original = lingxing_proxy.call_named_api
    lingxing_proxy.call_named_api = fake_call
    try:
        api = c.find_api("get_fba_stock_list")
        api_obj, result, err = asyncio.run(
            c.execute({"api": api, "params": {"search_value": "B0X"}})
        )
    finally:
        lingxing_proxy.call_named_api = original
    assert err is None and result["success"] is True
    assert captured["name"].startswith("FBA库存")
    assert captured["params"]["search_value"] == "B0X"
    assert "FBA库存" in c.summarize_call(api_obj, result)


def test_execute_maps_invalid_mcp_key():
    setup()

    async def fake_call(api_name=None, api_id=None, params=None):
        return {"success": False, "message": "MCP Key无效或已失效"}

    original = lingxing_proxy.call_named_api
    lingxing_proxy.call_named_api = fake_call
    try:
        api = c.find_api("get_fba_stock_list")
        _, _, err = asyncio.run(c.execute({"api": api, "params": {}}))
    finally:
        lingxing_proxy.call_named_api = original
    assert err and "重新生成" in err


if __name__ == "__main__":
    import traceback

    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    failed = 0
    for fn in fns:
        try:
            fn()
            print(f"[PASS] {fn.__name__}")
        except Exception:
            failed += 1
            print(f"[FAIL] {fn.__name__}")
            traceback.print_exc()
    print(f"\n{len(fns) - failed}/{len(fns)} 通过")
    sys.exit(1 if failed else 0)
