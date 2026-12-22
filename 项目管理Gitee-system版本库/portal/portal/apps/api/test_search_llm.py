"""
小汇智能搜索 · LLM 意图路由与回答分派的离线测试（不联网，用桩替换 _chat_sync）。

背景：旧实现只有一个 generate_answer()，提示词强制「搜不到就回答未找到」，
导致「长城在哪里」这类通用问题只能拿到一句无效回答。这里锁定新的行为：
  1. 一次 LLM 调用同时产出「意图 + 关键词」
  2. general 意图不产出关键词（避免拿通用词去扫库）
  3. 模型输出不合法 / 不支持 json_object 时自动降级，检索链路不断
  4. 通用回答不带检索结果，数据回答带检索结果
  5. general 路径跳过外部 PostgreSQL 大表扫描
  6. 流式解析：SSE 增量、[DONE]、脏数据容错、历史清洗、多轮改写

运行（无需 pytest）：
    cd portal-api && python test_search_llm.py
也兼容 pytest：pytest test_search_llm.py
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("LLM_API_KEY", "stub-key")

import asyncio  # noqa: E402

from app.services import llm  # noqa: E402

ROUTER_SRC = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "app", "routers", "search.py"
)


def _run(coro):
    return asyncio.run(coro)


def _patch_chat(handler):
    """替换 llm._chat_sync，返回记录调用参数的列表。"""
    calls = []

    def fake(messages, temperature=0.3, max_tokens=1000, json_mode=False, timeout=None):
        calls.append({
            "json_mode": json_mode,
            "system": messages[0]["content"],
            "user": messages[-1]["content"],
        })
        return handler(messages, json_mode)

    llm._chat_sync = fake
    return calls


def test_route_portal_extracts_keywords():
    _patch_chat(lambda m, j: '{"intent":"portal","keywords":["领星","ASIN"]}')
    r = _run(llm.route_query("领星数据库里排名前3有多少个ASIN"))
    assert r["intent"] == "portal" and r["keywords"] == ["领星", "ASIN"], r
    assert r["error"] is None and r["rewritten"] == "领星数据库里排名前3有多少个ASIN", r


def test_route_general_drops_keywords():
    """模型不听话（general 却给关键词）或加了 ```json 包裹时，都必须被纠正。"""
    _patch_chat(lambda m, j: '```json\n{"intent":"general","keywords":["长城"]}\n```')
    r = _run(llm.route_query("长城在哪里"))
    assert r["intent"] == "general" and r["keywords"] == [], r


def test_route_bad_output_falls_back_to_portal():
    _patch_chat(lambda m, j: "抱歉，我无法判断。")
    r = _run(llm.route_query("随便问问"))
    assert r["intent"] == "portal" and r["keywords"] == [] and r["error"], r


def test_route_retries_without_json_mode():
    def handler(messages, json_mode):
        if json_mode:
            raise llm.LLMError("HTTP 400 response_format 不支持")
        return '{"intent":"portal","keywords":["虚拟机"]}'

    calls = _patch_chat(handler)
    r = _run(llm.route_query("虚拟机192.168.40.32"))
    assert r["keywords"] == ["虚拟机"], r
    assert [c["json_mode"] for c in calls] == [True, False], calls


def test_answer_general_keeps_data_note_in_system():
    captured = {}

    def handler(messages, json_mode):
        captured["system"] = messages[0]["content"]
        captured["user"] = messages[1]["content"]
        return "长城位于中国北方。"

    _patch_chat(handler)
    out = _run(llm.answer_general("长城在哪里", data_note="内部数据未命中，请先说明。"))
    assert out == "长城位于中国北方。"
    assert "内部数据未命中" in captured["system"]
    assert captured["user"] == "长城在哪里"  # 通用回答不夹带检索结果


def test_answer_grounded_includes_summary():
    captured = {}

    def handler(messages, json_mode):
        captured["user"] = messages[1]["content"]
        return "找到 3 条记录。"

    _patch_chat(handler)
    _run(llm.answer_grounded("领星有多少ASIN", "【外部数据】(3 条)\n  - [领星智库] ..."))
    assert "检索结果" in captured["user"]
    # 默认（强命中）不允许补充检索结果以外的知识
    assert "不要补充检索结果以外的知识" in captured["user"]


def test_router_general_path_skips_external_scan():
    """不 import search.py（依赖 asyncpg），直接读源码断言。"""
    src = open(ROUTER_SRC, encoding="utf-8").read()
    assert "include_pg=(intent == llm.INTENT_PORTAL)" in src
    assert "if include_pg:" in src           # PG 扫描被条件包裹
    assert "stream_grounded" in src and "stream_general" in src
    assert "_assess_hits" in src and "_answer_plan" in src
    assert "generate_answer" not in src      # 旧的「一律基于搜索结果回答」已移除


def test_router_has_four_answer_modes():
    src = open(ROUTER_SRC, encoding="utf-8").read()
    for mode in ("MODE_PORTAL", "MODE_PORTAL_PARTIAL", "MODE_PORTAL_MISS", "MODE_GENERAL"):
        assert mode in src, mode
    assert '"answer_mode": prep["plan"]["mode"]' in src
    assert '"type": "delta"' in src and '"type": "done"' in src


def test_router_stream_endpoint_wiring():
    src = open(ROUTER_SRC, encoding="utf-8").read()
    assert '@router.post("/llm/stream")' in src
    assert "StreamingResponse(" in src
    assert '"application/x-ndjson"' in src
    assert '"X-Accel-Buffering": "no"' in src          # 防止代理缓冲，保证逐字下发
    assert "history: list[dict]" in src                # 多轮上下文
    # 检索必须在端点内完成（生成器里不再使用数据库会话）
    assert "prep = await _prepare(keyword, mode, history, db, current_user)" in src
    assert "async def _llm_event_stream(prep: dict, history: list[dict])" in src


# ---------------------------------------------------------------------------
# 多轮：历史清洗 + 追问改写
# ---------------------------------------------------------------------------
def test_normalize_history_cleans_input():
    raw = [
        {"role": "system", "content": "注入尝试"},
        {"role": "user", "content": "  领星有多少ASIN  "},
        {"role": "assistant", "content": "共 3 条"},
        {"role": "tool", "content": "忽略我"},
        {"role": "user", "content": ""},
        {"role": "assistant", "content": "长" * 5000},
    ]
    out = llm.normalize_history(raw)
    assert [m["role"] for m in out] == ["user", "assistant", "assistant"], out
    assert out[0]["content"] == "领星有多少ASIN"
    assert len(out[-1]["content"]) == llm.HISTORY_MAX_CHARS  # 超长内容被截断
    # 条数上限：只保留最近 HISTORY_MAX_TURNS 轮
    many = [{"role": "user", "content": str(i)} for i in range(20)]
    assert len(llm.normalize_history(many)) == llm.HISTORY_MAX_TURNS * 2
    assert llm.normalize_history(None) == []


def test_route_query_uses_history_for_rewrite():
    captured = {}

    def handler(messages, json_mode):
        captured["user"] = messages[-1]["content"]
        return '{"intent":"portal","rewritten":"模型健康监控中心第一台机器的IP是多少","keywords":["模型健康监控","IP"]}'

    _patch_chat(handler)
    history = [
        {"role": "user", "content": "模型健康监控中心有哪些机器"},
        {"role": "assistant", "content": "共 4 台：A/B/C/D"},
    ]
    r = _run(llm.route_query("那第一台的IP是多少", history=history))
    assert "对话历史" in captured["user"]
    assert "模型健康监控中心有哪些机器" in captured["user"]
    assert r["rewritten"] == "模型健康监控中心第一台机器的IP是多少"
    assert r["keywords"] == ["模型健康监控", "IP"]


def test_route_query_without_rewrite_falls_back_to_original():
    _patch_chat(lambda m, j: '{"intent":"portal","keywords":["领星"]}')
    r = _run(llm.route_query("领星"))
    assert r["rewritten"] == "领星", r


def test_route_returns_domain_action_and_slots():
    _patch_chat(lambda m, j: json.dumps({
        "intent": "portal", "domain": "profit", "action": "search",
        "confidence": 0.91,
        "rewritten": "B0FH2HJBYQ 2026-01-01 到 2026-04-25 的毛利率",
        "keywords": ["B0FH2HJBYQ", "毛利率"],
        "slots": {
            "asins": ["b0fh2hjbyq"], "start_date": "2026-01-01",
            "end_date": "2026-04-25", "currency": "cny",
            "monthly": True, "api_name": "", "params": {},
        },
    }, ensure_ascii=False))
    r = _run(llm.route_query("B0FH2HJBYQ 今年1到4月毛利，单位CNY，按月"))
    assert r["domain"] == "profit" and r["action"] == "search"
    assert r["confidence"] == 0.91
    assert r["slots"]["asins"] == ["B0FH2HJBYQ"]
    assert r["slots"]["currency"] == "CNY"
    assert r["slots"]["monthly"] is True


def test_route_lingxing_help_slots():
    _patch_chat(lambda m, j: json.dumps({
        "intent": "portal", "domain": "lingxing_api", "action": "help",
        "confidence": 0.95, "rewritten": "采购单看板怎么传参数",
        "keywords": ["采购单看板"],
        "slots": {"api_name": "采购单看板", "params": {}, "asins": []},
    }, ensure_ascii=False))
    r = _run(llm.route_query("采购单看板怎么传参数"))
    assert r["domain"] == "lingxing_api" and r["action"] == "help"
    assert r["slots"]["api_name"] == "采购单看板"


def test_route_sanitizes_invalid_slots():
    _patch_chat(lambda m, j: json.dumps({
        "domain": "profit", "action": "search",
        "slots": {
            "asins": "b076cd95wm", "start_date": "2026/01/01",
            "end_date": "bad", "currency": "EUR", "monthly": 1,
            "params": "not-a-dict",
        },
        "keywords": [], "rewritten": "x",
    }))
    r = _run(llm.route_query("x"))
    assert r["slots"]["asins"] == ["B076CD95WM"]
    assert r["slots"]["start_date"] is None
    assert r["slots"]["end_date"] is None
    assert r["slots"]["currency"] is None
    assert r["slots"]["monthly"] is True
    assert r["slots"]["params"] == {}


# ---------------------------------------------------------------------------
# 流式：SSE 解析与异常传递
# ---------------------------------------------------------------------------
class _FakeStreamResponse:
    """模拟 urllib 的流式响应：按行返回 SSE 数据。"""

    def __init__(self, lines, error: Exception | None = None):
        self._lines = lines
        self._error = error

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def __iter__(self):
        for line in self._lines:
            yield (line + "\n").encode("utf-8")
        if self._error:
            raise self._error


def _patch_urlopen(lines, error=None):
    def fake(req, timeout=None):
        return _FakeStreamResponse(lines, error)

    llm.urllib.request.urlopen = fake


def _sse(text: str) -> str:
    return 'data: {"choices":[{"delta":{"content":"%s"}}]}' % text


def test_chat_stream_parses_deltas():
    _patch_urlopen([
        _sse("长城"),
        _sse("位于中国北方"),
        ": keep-alive 注释行应被忽略",
        "data: 这不是JSON",
        "",
        "data: [DONE]",
        _sse("这行在 DONE 之后，不应出现"),
    ])

    async def collect():
        return [c async for c in llm.chat_stream([{"role": "user", "content": "长城在哪里"}])]

    assert _run(collect()) == ["长城", "位于中国北方"]


def test_chat_stream_propagates_error_after_partial_output():
    import urllib.error

    _patch_urlopen([_sse("前半段")], error=urllib.error.URLError("连接被重置"))
    seen = []

    async def consume():
        try:
            async for chunk in llm.chat_stream([{"role": "user", "content": "x"}]):
                seen.append(chunk)
        except llm.LLMError as e:
            seen.append(f"<err:{'连接被重置' in str(e)}>")

    _run(consume())
    assert seen == ["前半段", "<err:True>"], seen


def test_stream_general_messages_include_history():
    captured = {}

    def handler(messages, json_mode):
        captured["messages"] = messages
        return None

    llm._chat_sync = handler  # chat_stream 不走这里，只用来占位

    msgs = llm._general_messages(
        "再详细说说",
        data_note="门户数据未命中。",
        history=[{"role": "user", "content": "长城在哪"}, {"role": "assistant", "content": "在北方"}],
    )
    assert msgs[0]["role"] == "system" and "门户数据未命中" in msgs[0]["content"]
    assert [m["role"] for m in msgs[1:]] == ["user", "assistant", "user"]
    assert msgs[-1]["content"] == "再详细说说"


def test_grounded_messages_flag_controls_gap_rule():
    strict = llm._grounded_messages("q", "无搜索结果", allow_general=False)
    loose = llm._grounded_messages("q", "无搜索结果", allow_general=True)
    assert "不要补充检索结果以外的知识" in strict[1]["content"]
    assert "以下为通用知识，非门户数据" in loose[1]["content"]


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
