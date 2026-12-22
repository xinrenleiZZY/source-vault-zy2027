"""
自动补货决策系统 · 只读查询工具离线测试。

运行：
    cd portal-api && python test_yy021_tools.py
可选真实联调（需要 ANALYSIS_API_TOKEN 环境变量）：
    python test_yy021_tools.py --live
"""
import asyncio
import json
import os
import sys
import urllib.error

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("ANALYSIS_API_TOKEN", "stub-token")

from app.services import request_context  # noqa: E402
from app.services import yy021_api as y  # noqa: E402


def test_build_url_path_and_query():
    url = y._build_url(
        "calc_detail", {"asin": "B076CD95WM", "calc_date": "2026-10-29", "evil": "x"}
    )
    assert url.endswith(
        "/api/v1/calculation/results/B076CD95WM/detail?calc_date=2026-10-29"
    ), url
    # 未在目录里的参数被丢弃（白名单）
    assert "evil" not in url


def test_build_url_rejects_missing_required():
    try:
        y._build_url("calc_detail", {})
        assert False, "缺少 asin 必须报错"
    except y.YY021Error as e:
        assert "asin" in str(e)


def test_rule_plans():
    assert y._rule_calls("B076CD95WM 毛利", ["B076CD95WM"]) == []
    assert y._rule_calls("B076CD95WM 现在要不要补货", ["B076CD95WM"])[0]["tool"] == "calc_detail"
    assert y._rule_calls("B076CD95WM 海运成本", ["B076CD95WM"])[0]["tool"] == "cost_table"
    assert y._rule_calls("B076CD95WM 最近每天卖多少", ["B076CD95WM"])[0]["tool"] == "sales"
    assert [c["tool"] for c in y._rule_calls("哪些产品需要立即采购", [])] == ["calc_overview"]
    assert [c["tool"] for c in y._rule_calls("今天采购日报", [])] == ["daily_report"]
    assert [c["tool"] for c in y._rule_calls("有哪些断货和积压风险", [])] == ["risks"]
    assert [c["tool"] for c in y._rule_calls("数据是不是最新的", [])] == [
        "sync_freshness", "data_gate"
    ]
    assert [c["tool"] for c in y._rule_calls("任务大厅现在有多少任务", [])] == [
        "task_hall_jobs"
    ]
    assert [c["tool"] for c in y._rule_calls("今天的计算漏斗", [])] == ["run_summary"]
    # 只给 ASIN → 产品档案 + 补货结论
    assert [c["tool"] for c in y._rule_calls("B076CD95WM", ["B076CD95WM"])] == [
        "product_detail", "calc_detail"
    ]


def test_get_only_and_token_header():
    captured = {}

    class Resp:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return json.dumps({"asin": "B076CD95WM", "product_name": "P"}).encode()

    def fake(req, timeout=None):
        captured["method"] = req.get_method()
        captured["url"] = req.full_url
        headers = {k.lower(): v for k, v in req.headers.items()}
        captured["token"] = headers.get("x-api-token")
        captured["authorization"] = headers.get("authorization")
        return Resp()

    orig = y.urllib.request.urlopen
    y.urllib.request.urlopen = fake
    request_context.set_portal_authorization("Bearer portal-jwt")
    try:
        out = y._get_sync("product_detail", {"asin": "B076CD95WM"}, 10)
    finally:
        y.urllib.request.urlopen = orig
        request_context.set_portal_authorization("")
    assert captured["method"] == "GET"
    assert captured["token"] == y.YY021_API_TOKEN
    assert captured["authorization"] == "Bearer portal-jwt"
    assert out["asin"] == "B076CD95WM"


def test_404_maps_to_no_data():
    def raise_404(req, timeout=None):
        raise urllib.error.HTTPError("u", 404, "Not Found", {}, None)

    orig = y.urllib.request.urlopen
    y.urllib.request.urlopen = raise_404
    try:
        try:
            y._get_sync("calc_detail", {"asin": "B000000000"}, 5)
            assert False
        except y.YY021Error as e:
            assert "没有数据" in str(e)
    finally:
        y.urllib.request.urlopen = orig


def test_401_missing_jwt_has_clear_message():
    def raise_401(req, timeout=None):
        raise urllib.error.HTTPError(
            "u", 401, "Unauthorized", {},
            __import__("io").BytesIO(
                '{"detail":"未登录或登录已过期"}'.encode("utf-8")
            ),
        )

    orig = y.urllib.request.urlopen
    y.urllib.request.urlopen = raise_401
    try:
        try:
            y._get_sync("calc_detail", {"asin": "B076CD95WM"}, 5)
            assert False
        except y.YY021Error as e:
            assert "JWT" in str(e) and "登录" in str(e)
    finally:
        y.urllib.request.urlopen = orig


def test_gateway_mode_uses_jwt_only():
    captured = {}

    class Resp:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return json.dumps({"asin": "B076CD95WM"}).encode()

    def fake(req, timeout=None):
        captured["headers"] = {k.lower(): v for k, v in req.headers.items()}
        return Resp()

    old_mode = y.YY021_AUTH_MODE
    orig = y.urllib.request.urlopen
    y.YY021_AUTH_MODE = "gateway"
    y.urllib.request.urlopen = fake
    request_context.set_portal_authorization("Bearer portal-jwt")
    try:
        y._get_sync("product_detail", {"asin": "B076CD95WM"}, 10)
    finally:
        y.urllib.request.urlopen = orig
        y.YY021_AUTH_MODE = old_mode
        request_context.set_portal_authorization("")
    assert captured["headers"].get("authorization") == "Bearer portal-jwt"
    assert "x-api-token" not in captured["headers"]


def test_summary_calc_detail():
    data = {
        "calc_date": "2026-10-29", "is_latest": True, "purchase_level": "立即采购",
        "suggested_qty": 120, "available_stock": 30, "inventory_days": 12,
        "purchase_score": 88.5, "purchase_trigger": "库存覆盖不足且总分达到门槛",
        "ai_evaluation": {"conclusion": "建议立即补货"},
    }
    lines = y._summary_lines("calc_detail", data)
    text = "\n".join(lines)
    assert "立即采购" in text and "120" in text and "12" in text
    assert "库存覆盖不足" in text and "建议立即补货" in text


def test_summary_task_hall_and_run_summary():
    jobs = {"items": [{
        "job_id": "j1", "type_label": "多ASIN任务",
        "status_label": "成功", "operator": "张三",
    }]}
    text = "\n".join(y._summary_lines("task_hall_jobs", jobs))
    assert "任务共 1 个" in text and "成功 1" in text and "j1" in text

    summary = {
        "date": "2026-11-13", "enabled_products": 1673,
        "due": 1441, "computed": 13,
        "skipped_by_gate": {"节日门禁": 100},
        "notes": ["口径说明"],
    }
    text = "\n".join(y._summary_lines("run_summary", summary))
    assert "1673" in text and "1441" in text and "13" in text
    assert "节日门禁" in text and "口径说明" in text


def test_summary_risks_and_cost():
    risk = {
        "date": "2026-10-29",
        "stockout": [{"asin": "B1", "reason": "库存仅覆盖12天"}],
        "overstock": [], "profit": [],
    }
    text = "\n".join(y._summary_lines("risks", risk))
    assert "断货风险 1 条" in text and "B1" in text

    cost = {
        "asin": "B1", "price": 20,
        "channels": {
            "sea": {"profit": 4.2, "margin": 0.21, "profitable": True},
            "air": {"profit": -1.0, "margin": -0.05, "profitable": False},
            "express": {"profit": -2.0, "margin": -0.1, "profitable": False},
        },
        "profitable_modes": ["sea"], "conclusion": "仅海运盈利",
    }
    text = "\n".join(y._summary_lines("cost_table", cost))
    assert "海运" in text and "21.00%" in text and "仅海运盈利" in text


def test_display_shape():
    out = y.build_display(
        [{"tool": "risks", "params": {}, "data": {"date": "2026-10-29", "stockout": [], "overstock": [], "profit": []}}],
        [],
    )
    assert out[0]["title"] == "采购风险" and out[0]["lines"]


def _live() -> None:
    print("\n--- live ---")
    for q, calls in [
        ("B076CD95WM 现在要不要补货，补多少", [{"tool": "calc_detail", "params": {"asin": "B076CD95WM"}}]),
        ("B076CD95WM 产品资料", [{"tool": "product_detail", "params": {"asin": "B076CD95WM"}}]),
    ]:
        results, errors = asyncio.run(y.fetch_many(calls))
        print(q)
        print(y.format_summary(results, errors)[:800])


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
    if "--live" in sys.argv and os.getenv("ANALYSIS_API_TOKEN", "") not in ("", "stub-token"):
        _live()
    sys.exit(1 if failed else 0)
