"""领星API服务站直连（原生 CNY / 按月）离线测试。"""
import asyncio
import os
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.services import lingxing_proxy as lp  # noqa: E402


def test_payload_has_currency_and_monthly():
    body = lp._profit_payload("B0FH2HJBYQ", "2026-09-01", "2026-10-29", "CNY", True)
    assert body["currencyCode"] == "CNY"
    assert body["isMonthly"] is True
    assert body["searchValue"] == ["B0FH2HJBYQ"]
    assert body["orderStatus"] == "Disbursed"


def test_currency_defaults_to_cny():
    assert lp.currency_options("B0FH2HJBYQ 2026-10-01 到 2026-10-29 的毛利润") == ("CNY", False)
    assert lp.currency_options("B0FH2HJBYQ 按月毛利") == ("CNY", True)
    assert lp.currency_options("B0FH2HJBYQ 美元毛利") == ("USD", False)
    assert lp.currency_options("B0FH2HJBYQ USD 按月") == ("USD", True)


def test_month_chunks():
    assert lp.month_chunks("2026-10-01", "2026-10-29") == [
        ("2026-10-01", "2026-10-29", "2026-10")
    ]
    assert lp.month_chunks("2026-09-15", "2026-11-02") == [
        ("2026-09-15", "2026-09-30", "2026-09"),
        ("2026-10-01", "2026-10-31", "2026-10"),
        ("2026-11-01", "2026-11-02", "2026-11"),
    ]


def test_normalize_monthly_rows():
    rows = [
        {"asin": "B0FH2HJBYQ", "postedDateLocale": "2026-09", "grossProfit": 100,
         "grossProfitIncome": 1000, "grossRate": 0.1, "totalSalesQuantity": 10,
         "localName": "P", "storeName": "S"},
        {"asin": "B0FH2HJBYQ", "postedDateLocale": "2026-10", "grossProfit": 200,
         "grossProfitIncome": 1000, "grossRate": 0.2, "totalSalesQuantity": 20,
         "localName": "P", "storeName": "S"},
    ]
    out = lp.normalize_rows(rows, "B0FH2HJBYQ", "2026-09-01", "2026-10-29", "CNY", True)
    assert [x["period"] for x in out] == ["2026-09", "2026-10"]
    assert out[0]["gross_profit"] == 100.0 and out[0]["gross_margin_pct"] == 10.0
    assert out[1]["gross_profit"] == 200.0 and out[1]["gross_margin_pct"] == 20.0
    assert all(x["currency"] == "CNY" for x in out)


def test_normalize_aggregates_single_period():
    rows = [
        {"asin": "B0FH2HJBYQ", "grossProfit": 100, "grossProfitIncome": 1000,
         "totalSalesQuantity": 10, "localName": "P"},
        {"asin": "B0FH2HJBYQ", "grossProfit": 200, "grossProfitIncome": 1000,
         "totalSalesQuantity": 20, "localName": "P"},
    ]
    out = lp.normalize_rows(rows, "B0FH2HJBYQ", "2026-10-01", "2026-10-29", "CNY", False)
    assert len(out) == 1
    assert out[0]["gross_profit"] == 300.0
    assert out[0]["gross_margin_pct"] == 15.0
    assert out[0]["units"] == 30
    assert out[0]["period"] == "2026-10-01 至 2026-10-29"


def test_call_proxy_relogin_on_unauthorized():
    calls = {"proxy": 0, "login": 0}
    original = lp._http_json
    lp.LX_PROXY_PASSWORD = "pw"
    lp._TOKEN = "old"

    def fake(url, payload, headers=None, timeout=30):
        if url.endswith("/api/user/login"):
            calls["login"] += 1
            return {"success": True, "user_token": "new-token"}
        calls["proxy"] += 1
        if calls["proxy"] == 1:
            return {"success": False, "error": "unauthorized"}
        assert headers["X-User-Token"] == "new-token"
        return {"success": True, "data": []}

    lp._http_json = fake
    try:
        out = lp._call_proxy({"url": "x"})
    finally:
        lp._http_json = original
        lp._TOKEN = None
    assert out["success"] is True
    assert calls == {"proxy": 2, "login": 1}


def test_fetch_many_partial_error():
    async def fake_fetch(asin, start, end, currency="CNY", monthly=False):
        if asin == "B000000002":
            raise lp.LingxingProxyError("上游失败")
        return [{"asin": asin, "currency": currency, "period": "2026-10"}]

    original = lp.fetch_period_profit
    original_batch = lp.fetch_period_profit_batch

    async def fail_batch(*args, **kwargs):
        raise lp.LingxingProxyError("force per-asin fallback")

    lp.fetch_period_profit = fake_fetch
    lp.fetch_period_profit_batch = fail_batch
    try:
        items, errors = asyncio.run(
            lp.fetch_many(
                [
                    {"asin": "B000000001", "start_date": "2026-10-01",
                     "end_date": "2026-10-29", "period_label": "10月"},
                    {"asin": "B000000002", "start_date": "2026-10-01",
                     "end_date": "2026-10-29", "period_label": "10月"},
                ],
                "CNY",
                True,
            )
        )
    finally:
        lp.fetch_period_profit = original
        lp.fetch_period_profit_batch = original_batch
    assert len(items) == 1 and len(errors) == 1 and "B000000002" in errors[0]


def test_client_concurrency_cap():
    """客户端并发阀门：8 个任务同时发起，实际最多 2 个在途。"""
    state = {"active": 0, "max": 0}
    lock = threading.Lock()
    original_call = lp._call_proxy
    original_batch = lp.fetch_period_profit_batch
    original_cache = dict(lp._CACHE)
    original_conc = lp.LX_PROXY_CONCURRENCY
    original_sem = lp._SEM

    def fake_call(payload):
        asin = payload["body"]["searchValue"][0]
        with lock:
            state["active"] += 1
            state["max"] = max(state["max"], state["active"])
        time.sleep(0.2)
        with lock:
            state["active"] -= 1
        return {
            "success": True,
            "data": [{
                "asin": asin, "grossProfit": 1, "grossProfitIncome": 10,
                "grossRate": 0.1, "totalSalesQuantity": 1,
            }],
        }

    lp._CACHE.clear()
    async def fail_batch(*args, **kwargs):
        raise lp.LingxingProxyError("force per-asin fallback")

    lp.fetch_period_profit_batch = fail_batch
    lp._call_proxy = fake_call
    lp.LX_PROXY_CONCURRENCY = 2
    lp._SEM = None
    try:
        reqs = [
            {"asin": f"B00000000{i}", "start_date": "2026-10-01",
             "end_date": "2026-10-29", "period_label": "10月"}
            for i in range(1, 9)
        ]
        items, errors = asyncio.run(lp.fetch_many(reqs, "CNY", False))
    finally:
        lp._call_proxy = original_call
        lp.fetch_period_profit_batch = original_batch
        lp._CACHE.clear()
        lp._CACHE.update(original_cache)
        lp.LX_PROXY_CONCURRENCY = original_conc
        lp._SEM = original_sem

    assert len(items) == 8 and not errors
    assert state["max"] <= 2, state


def test_batch_profit_uses_one_upstream_request():
    """多个 ASIN 应合并为一次 searchValue 数组请求。"""
    calls = []
    original_call = lp._call_proxy
    original_cache = dict(lp._CACHE)

    def fake_call(payload):
        calls.append(payload)
        asins = payload["body"]["searchValue"]
        return {
            "success": True,
            "data": [{
                "asin": asin,
                "localName": f"P-{asin}",
                "grossProfit": 10,
                "grossProfitIncome": 100,
                "grossRate": 0.1,
                "totalSalesQuantity": 1,
            } for asin in asins],
        }

    lp._CACHE.clear()
    lp._call_proxy = fake_call
    try:
        reqs = [
            {"asin": f"B00000000{i}", "start_date": "2026-10-01",
             "end_date": "2026-10-29", "period_label": "10月"}
            for i in range(1, 4)
        ]
        items, errors = asyncio.run(lp.fetch_many(reqs, "CNY", False))
    finally:
        lp._call_proxy = original_call
        lp._CACHE.clear()
        lp._CACHE.update(original_cache)
    assert len(calls) == 1
    assert calls[0]["body"]["searchValue"] == [
        "B000000001", "B000000002", "B000000003"
    ]
    assert len(items) == 3 and not errors


def test_batch_pagination_by_total():
    offsets = []
    original_call = lp._call_proxy

    def fake_call(payload):
        offset = payload["body"]["offset"]
        offsets.append(offset)
        if offset == 0:
            data = [
                {"asin": "A", "grossProfit": 1, "grossProfitIncome": 10},
                {"asin": "B", "grossProfit": 1, "grossProfitIncome": 10},
            ]
        else:
            data = [{"asin": "C", "grossProfit": 1, "grossProfitIncome": 10}]
        return {"success": True, "data": data, "total": 3}

    lp._call_proxy = fake_call
    try:
        rows = asyncio.run(lp._fetch_batch_rows(
            ["A", "B", "C"], "2026-10-01", "2026-10-29", "CNY"
        ))
    finally:
        lp._call_proxy = original_call
    assert len(rows) == 3
    assert offsets[0] == 0 and len(offsets) == 2


def test_sixty_asins_split_into_three_batches():
    calls = []
    original = lp.fetch_period_profit_batch

    async def fake_batch(asins, start, end, currency="CNY", monthly=False):
        calls.append(list(asins))
        return [{
            "asin": asin, "currency": currency, "period": "2026-10",
            "gross_profit": 1.0, "gross_margin": 0.1,
            "gross_margin_pct": 10.0, "units": 1,
        } for asin in asins]

    lp.fetch_period_profit_batch = fake_batch
    try:
        reqs = [
            {"asin": f"B{i:09d}", "start_date": "2026-10-01",
             "end_date": "2026-10-29", "period_label": "10月"}
            for i in range(1, 61)
        ]
        items, errors = asyncio.run(lp.fetch_many(reqs, "CNY", False))
    finally:
        lp.fetch_period_profit_batch = original
    assert [len(c) for c in calls] == [20, 20, 20]
    assert len(items) == 60 and not errors


def test_router_uses_native_proxy():
    path = os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "app", "routers", "search.py"
    )
    src = open(path, encoding="utf-8").read()
    assert "lingxing_proxy.fetch_many" in src
    assert "lingxing_proxy.currency_options" in src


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
