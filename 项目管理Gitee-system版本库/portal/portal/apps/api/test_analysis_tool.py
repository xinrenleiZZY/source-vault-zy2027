"""
经营利润分析工具（yy021 period-profit）离线测试。

覆盖：ASIN/日期解析、请求构造（含 X-API-Token）、响应归一化与 ASIN 校验、
单条失败不影响其它 ASIN、摘要格式、以及小汇路由侧的接线。

运行：
    cd portal-api && python test_analysis_tool.py
"""
import asyncio
import json
import os
import sys
import urllib.error
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("ANALYSIS_API_TOKEN", "stub-token")

from app.services import analysis_api, request_context  # noqa: E402

ROUTER_SRC = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "app", "routers", "search.py"
)

RAW_OK = {
    "ASIN": "B076CD95WM",
    "品名": "Moon Boat-EA枫叶1100片 20版-亚拼希",
    "时间段": "2026-01-01 至 2026-04-25",
    "毛利润": 271.74,
    "毛利率": 0.2721,
    "销量": 58,
}


def test_extract_asins():
    text = "B076CD95WM 和 b0cxyz1234 的毛利，单号 2026010100 不是ASIN"
    assert analysis_api.extract_asins(text) == ["B076CD95WM", "B0CXYZ1234"]
    assert analysis_api.extract_asins("2026010100") == []       # 纯数字 10 位不算
    assert analysis_api.extract_asins("B076CD95W") == []        # 9 位
    assert analysis_api.extract_asins("没有ASIN") == []


def test_parse_period_absolute_and_spans():
    today = date(2026, 10, 27)
    assert analysis_api.parse_period(
        "2026-01-01 到 2026-04-25", today
    )[:2] == (date(2026, 1, 1), date(2026, 4, 25))

    # 第二个日期省略年份
    assert analysis_api.parse_period(
        "2026年1月1日至4月25日", today
    )[:2] == (date(2026, 1, 1), date(2026, 4, 25))

    # 年月范围
    assert analysis_api.parse_period(
        "2026年1月到4月", today
    )[:2] == (date(2026, 1, 1), date(2026, 4, 30))

    # 单个完整日期 → 当天
    assert analysis_api.parse_period(
        "2026-03-15 的销量", today
    )[:2] == (date(2026, 3, 15), date(2026, 3, 15))

    # 单个年月 → 整月
    assert analysis_api.parse_period(
        "2026年2月毛利", today
    )[:2] == (date(2026, 2, 1), date(2026, 2, 28))


def test_parse_period_relative_and_default():
    today = date(2026, 10, 27)
    assert analysis_api.parse_period("今年毛利", today)[:2] == (
        date(2026, 1, 1), today)
    assert analysis_api.parse_period("去年销量", today)[:2] == (
        date(2025, 1, 1), date(2025, 12, 31))
    assert analysis_api.parse_period("本月利润", today)[:2] == (
        date(2026, 10, 1), today)
    assert analysis_api.parse_period("上个月毛利", today)[:2] == (
        date(2026, 9, 1), date(2026, 9, 30))
    assert analysis_api.parse_period("近30天销量", today)[:2] == (
        date(2026, 9, 28), today)
    assert analysis_api.parse_period("最近3个月利润", today)[:2] == (
        date(2026, 8, 1), today)
    assert analysis_api.parse_period("第二季度毛利", today)[:2] == (
        date(2026, 4, 1), date(2026, 6, 30))

    # 没写时间 → 今年年初至今，并标记默认区间
    start, end, default = analysis_api.parse_period("B076CD95WM 毛利", today)
    assert (start, end, default) == (date(2026, 1, 1), today, True)

    # 未来日期被截到今天
    assert analysis_api.parse_period("2026-01-01 到 2026-12-31", today)[1] == today


def test_extract_analysis_requests():
    out = analysis_api.extract_analysis_requests("B076CD95WM 今年毛利", date(2026, 10, 27))
    assert out["reason"] is None
    req = out["requests"][0]
    assert req["asin"] == "B076CD95WM"
    assert req["start_date"] == "2026-01-01" and req["end_date"] == "2026-10-27"
    assert req["period_label"] == "2026-01-01 至 2026-10-27"

    assert analysis_api.extract_analysis_requests("长城在哪里")["reason"] == "no_asin"

    many = analysis_api.extract_analysis_requests(
        " ".join(
            f"B{i:09d}"
            for i in range(1, analysis_api.MAX_ASINS_PER_QUERY + 3)
        )
    )
    assert len(many["requests"]) == analysis_api.MAX_ASINS_PER_QUERY


def test_wants_period_profit_gate():
    assert analysis_api.wants_period_profit("B076CD95WM 的毛利润")
    assert analysis_api.wants_period_profit("B076CD95WM 今年销量")
    assert analysis_api.wants_period_profit("B076CD95WM 2026-01-01 到 2026-04-25 销量")
    # 补货/库存/成本问题不应该顺带查区间利润
    assert not analysis_api.wants_period_profit("B076CD95WM 现在要不要补货")
    assert not analysis_api.wants_period_profit("B076CD95WM 库存多少")
    assert not analysis_api.wants_period_profit("B076CD95WM 销量")


def test_normalize_result_percent_and_nulls():
    out = analysis_api.normalize_result(RAW_OK, "B076CD95WM")
    assert out["gross_profit"] == 271.74
    assert out["gross_margin"] == 0.2721
    assert out["gross_margin_pct"] == 27.21      # 小数口径换算成百分数
    assert out["units"] == 58
    assert out["product_name"].startswith("Moon Boat")

    empty = analysis_api.normalize_result(
        {"ASIN": "B076CD95WM", "品名": "", "时间段": "", "毛利润": None,
         "毛利率": None, "销量": None},
        "B076CD95WM",
    )
    assert empty["gross_profit"] is None and empty["gross_margin_pct"] is None
    assert empty["units"] is None

    try:
        analysis_api.normalize_result({**RAW_OK, "ASIN": "B000000000"}, "B076CD95WM")
        assert False, "ASIN 不一致必须报错"
    except analysis_api.AnalysisAPIError as e:
        assert "不一致" in str(e)


def _patch_urlopen(handler):
    captured = {}

    def fake(req, timeout=None):
        captured["url"] = req.full_url
        captured["method"] = req.get_method()
        captured["headers"] = {k.lower(): v for k, v in req.headers.items()}
        captured["body"] = json.loads(req.data.decode("utf-8")) if req.data else None
        captured["timeout"] = timeout
        return handler()

    analysis_api.urllib.request.urlopen = fake
    return captured


class _Resp:
    def __init__(self, payload):
        self._payload = json.dumps(payload, ensure_ascii=False).encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def read(self):
        return self._payload


def test_get_request_contract():
    """查询版文档要求 AI 只用 GET（POST 保留为兼容开关）。"""
    analysis_api.ANALYSIS_API_TOKEN = "stub-token"
    analysis_api.ANALYSIS_HTTP_METHOD = "GET"
    captured = _patch_urlopen(lambda: _Resp(RAW_OK))
    request_context.set_portal_authorization("Bearer portal-jwt")
    try:
        out = analysis_api._fetch_sync("B076CD95WM", "2026-01-01", "2026-04-25", 25)
    finally:
        request_context.set_portal_authorization("")

    assert "/api/v1/analysis/period-profit?" in captured["url"]
    assert captured["method"] == "GET"
    assert "asin=B076CD95WM" in captured["url"]
    assert "start_date=2026-01-01" in captured["url"]
    assert "end_date=2026-04-25" in captured["url"]
    assert captured["body"] is None
    assert captured["headers"].get("x-api-token") == "stub-token"
    assert captured["headers"].get("authorization") == "Bearer portal-jwt"
    assert out["ASIN"] == "B076CD95WM"


def test_post_fallback_still_available():
    """老部署仍可用 POST：显式切换后请求体保持不变。"""
    analysis_api.ANALYSIS_API_TOKEN = "stub-token"
    analysis_api.ANALYSIS_HTTP_METHOD = "POST"
    captured = _patch_urlopen(lambda: _Resp(RAW_OK))
    analysis_api._fetch_sync("B076CD95WM", "2026-01-01", "2026-04-25", 25)
    assert captured["method"] == "POST"
    assert captured["body"] == {
        "asin": "B076CD95WM",
        "start_date": "2026-01-01",
        "end_date": "2026-04-25",
    }
    analysis_api.ANALYSIS_HTTP_METHOD = "GET"


def test_gateway_mode_uses_jwt_only():
    old_mode = analysis_api.ANALYSIS_AUTH_MODE
    analysis_api.ANALYSIS_AUTH_MODE = "gateway"
    captured = _patch_urlopen(lambda: _Resp(RAW_OK))
    request_context.set_portal_authorization("Bearer portal-jwt")
    try:
        analysis_api._fetch_sync("B076CD95WM", "2026-01-01", "2026-04-25", 25)
    finally:
        request_context.set_portal_authorization("")
        analysis_api.ANALYSIS_AUTH_MODE = old_mode
    assert captured["headers"].get("authorization") == "Bearer portal-jwt"
    assert "x-api-token" not in captured["headers"]


def test_post_auth_error_message():
    def raise_401():
        raise urllib.error.HTTPError(
            "u", 401, "Unauthorized", {}, __import__("io").BytesIO(b'{"detail":"bad token"}')
        )

    _patch_urlopen(raise_401)
    try:
        analysis_api._fetch_sync("B076CD95WM", "2026-01-01", "2026-04-25", 5)
        assert False, "401 应抛错"
    except analysis_api.AnalysisAPIError as e:
        assert "鉴权失败" in str(e), e


def test_fetch_many_partial_failure():
    async def fake_fetch(asin, start, end, timeout=None):
        if asin == "B000000002":
            raise analysis_api.AnalysisAPIError("上游超时")
        return {"asin": asin, "product_name": "P", "period": f"{start} 至 {end}",
                "gross_profit": 1.0, "gross_margin": 0.5, "gross_margin_pct": 50.0,
                "units": 2, "source": "x"}

    analysis_api.fetch_period_profit = fake_fetch
    reqs = [
        {"asin": "B000000001", "start_date": "2026-01-01", "end_date": "2026-01-31",
         "period_label": "2026-01-01 至 2026-01-31"},
        {"asin": "B000000002", "start_date": "2026-01-01", "end_date": "2026-01-31",
         "period_label": "2026-01-01 至 2026-01-31"},
    ]
    items, errors = asyncio.run(analysis_api.fetch_many(reqs))
    assert len(items) == 1 and items[0]["asin"] == "B000000001"
    assert len(errors) == 1 and "B000000002" in errors[0]
    assert items[0]["period_label"] == "2026-01-01 至 2026-01-31"


def test_summary_contains_contract_facts():
    out = analysis_api.normalize_result(RAW_OK, "B076CD95WM")
    out["period_label"] = "2026-01-01 至 2026-04-25"
    text = analysis_api.format_summary([out], ["B000000009（区间）：鉴权失败"])
    assert "271.74" in text
    assert "27.21%" in text and "0.2721" in text   # 同时给百分数和小数口径
    assert "销量 58" in text
    assert "领星经营利润报表" in text
    assert "B000000009" in text


def test_router_wires_tool():
    src = open(ROUTER_SRC, encoding="utf-8").read()
    assert "from app.services import" in src and "analysis_api" in src
    assert "extract_analysis_requests" in src
    assert "analysis_api.fetch_many" in src
    assert "asyncio.create_task(" in src           # 工具与检索并发
    assert '"analysis": prep["analysis"]' in src   # 同步响应
    assert '"analysis": analysis' in src            # 经营数据列表
    assert '"intent_analysis": {' in src            # AI 意图分析单独字段
    assert "explicit_api" in src                  # 点名接口强识别
    assert "api_only" in src                      # 接口专属模式
    assert "_empty_results" in src                # 不混跑其它工具
    assert "api_hint" in src                      # 点名接口约束
    assert "row_filter.filter_recent_rows" in src  # 近 N 天筛选
    assert "filter_days" in src
    assert analysis_api.MAX_ASINS_PER_QUERY >= 60
    assert '"type": "results"' in src              # 流式事件里带分析结果
    # 响应只下发裁剪后的结果，避免整块业务 JSON 拖慢流式首字节
    assert "def _shrink_results(" in src
    assert '"results": _shrink_results(results)' in src
    assert '"results": _shrink_results(prep["results"])' in src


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
