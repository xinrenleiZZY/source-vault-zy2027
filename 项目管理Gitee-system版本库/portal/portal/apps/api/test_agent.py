"""DeepSeek Tool Calling 智能体离线测试。"""
import asyncio
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.services import agent  # noqa: E402
from app.services import llm  # noqa: E402


def test_parse_args():
    assert agent._parse_args({"a": 1}) == {"a": 1}
    assert agent._parse_args('{"asin":"B0X"}') == {"asin": "B0X"}
    assert agent._parse_args("not json") == {}
    assert agent._parse_args(None) == {}


def test_user_message_content_supports_images():
    content = agent._user_message_content(
        "分析图片",
        ["data:image/png;base64,AAAA"],
    )
    assert isinstance(content, list)
    assert content[0] == {"type": "text", "text": "分析图片"}
    assert content[1]["type"] == "image_url"
    assert content[1]["image_url"]["url"].startswith("data:image/png")


def test_query_profit_supports_batch_asins():
    tool = next(
        t for t in agent.TOOLS
        if t["function"]["name"] == "query_profit"
    )
    props = tool["function"]["parameters"]["properties"]
    assert props["asins"]["type"] == "array"
    assert "asin" not in tool["function"]["parameters"]["required"]


def test_business_tool_enum_has_task_hall_and_overview():
    tool = next(
        t for t in agent.TOOLS
        if t["function"]["name"] == "query_business"
    )
    enum = tool["function"]["parameters"]["properties"]["tool"]["enum"]
    assert "task_hall_jobs" in enum
    assert "run_summary" in enum
    assert "system_overview" in enum


def test_replenishment_prompt_requires_authoritative_calc_detail():
    assert "query_business(tool=calc_detail)" in agent.SYSTEM_PROMPT
    assert "不得用自己计算" in agent.SYSTEM_PROMPT
    assert "is_stale=true" in agent.SYSTEM_PROMPT


def test_usage_tracking_matches_accounts_and_subtools():
    base = os.path.dirname(os.path.abspath(__file__))
    source = open(
        os.path.join(base, "app", "services", "xiaohui_usage.py"),
        encoding="utf-8",
    ).read()
    assert "FeishuBinding.open_id" in source
    assert "def trace_tool_details" in source
    assert '"by_tool_detail"' in source
    assert '"account_matched"' in source


def test_usage_event_list_api_is_wired():
    base = os.path.dirname(os.path.abspath(__file__))
    analytics_src = open(
        os.path.join(base, "app", "routers", "analytics.py"),
        encoding="utf-8",
    ).read()
    service_src = open(
        os.path.join(base, "app", "services", "xiaohui_usage.py"),
        encoding="utf-8",
    ).read()
    assert '@router.get("/xiaohui-usage/events")' in analytics_src
    assert "include_ids: bool" in analytics_src
    assert "async def usage_events(" in service_src
    assert "replenishment=replenishment" in analytics_src
    assert "category=category" in analytics_src
    assert '"profit",' in service_src


def test_account_history_single_table_wiring():
    base = os.path.dirname(os.path.abspath(__file__))
    router_src = open(
        os.path.join(base, "app", "routers", "search.py"),
        encoding="utf-8",
    ).read()
    history_src = open(
        os.path.join(base, "app", "services", "conversation_history.py"),
        encoding="utf-8",
    ).read()
    web_src = open(
        os.path.join(
            base, "..", "web", "src", "app", "app-center", "search", "page.tsx"
        ),
        encoding="utf-8",
    ).read()
    assert 'class AiConversation' in open(
        os.path.join(base, "app", "models", "analytics.py"),
        encoding="utf-8",
    ).read()
    assert '@router.get("/agent/conversations")' in router_src
    assert '@router.patch("/agent/conversations/{conversation_id}")' in router_src
    assert "async def begin_exchange(" in history_src
    assert "async def finish_exchange(" in history_src
    assert "conversation_id: agentConversationId" in web_src
    assert 'className="sr-history-drawer"' in web_src


def test_agent_loop_calls_tool_then_answers():
    calls = []
    executed = []

    async def fake_chat(messages, tools=None, tool_choice="auto", **kwargs):
        calls.append(tool_choice)
        assert tools is not None
        if len(calls) == 1:
            return {
                "content": "",
                "tool_calls": [{
                    "id": "call_1", "type": "function",
                    "function": {
                        "name": "search_lingxing_api",
                        "arguments": '{"query":"FBA库存"}',
                    },
                }],
            }
        return {"content": "FBA库存接口在库存与补货分类。", "tool_calls": []}

    async def executor(name, args):
        executed.append((name, args))
        return {"summary": "找到 FBA库存列表接口", "matches": []}

    original = llm.chat_message
    llm.chat_message = fake_chat
    try:
        result = asyncio.run(agent.run("FBA库存接口怎么用", [], executor))
    finally:
        llm.chat_message = original

    assert result["answer"].startswith("FBA库存")
    assert len(result["trace"]) == 1
    assert result["trace"][0]["tool"] == "search_lingxing_api"
    assert result["trace"][0]["args"] == {"query": "FBA库存"}
    assert executed == [("search_lingxing_api", {"query": "FBA库存"})]
    assert calls == ["auto", "auto"]


def test_agent_stream_emits_tool_results_then_deltas():
    calls = {"n": 0}

    async def fake_chat(messages, tools=None, tool_choice="auto", **kwargs):
        calls["n"] += 1
        if calls["n"] == 1:
            return {
                "content": "",
                "tool_calls": [{
                    "id": "c1",
                    "type": "function",
                    "function": {
                        "name": "query_business",
                        "arguments": '{"tool":"system_overview","params":{}}',
                    },
                }],
            }
        return {"content": "", "tool_calls": []}

    async def fake_stream(messages, **kwargs):
        yield "你好"
        yield "，这是流式回答。"

    async def executor(name, args):
        return {"summary": "系统概览"}

    original_chat = llm.chat_message
    original_stream = llm.chat_stream
    llm.chat_message = fake_chat
    llm.chat_stream = fake_stream
    try:
        async def collect():
            return [
                item async for item in agent.run_stream(
                    "自动补货决策系统",
                    [],
                    executor,
                )
            ]
        events = asyncio.run(collect())
    finally:
        llm.chat_message = original_chat
        llm.chat_stream = original_stream

    assert [item["type"] for item in events] == [
        "results", "delta", "delta", "done"
    ]
    assert events[0]["tool_results"][0]["tool"] == "query_business"
    assert events[-1]["answer"] == "你好，这是流式回答。"


def test_agent_tool_error_is_returned_to_model():
    steps = {"n": 0}
    seen_error = {}

    async def fake_chat(messages, tools=None, tool_choice="auto", **kwargs):
        steps["n"] += 1
        if steps["n"] == 1:
            return {
                "content": "",
                "tool_calls": [{
                    "id": "c1", "type": "function",
                    "function": {"name": "call_lingxing_api",
                                "arguments": '{"api_name":"X","params":{}}'},
                }],
            }
        # 最后一轮应能看到 tool 消息里的错误
        seen_error["content"] = messages[-1]["content"]
        return {"content": "调用失败：Key 失效", "tool_calls": []}

    async def executor(name, args):
        return {"error": "MCP Key 已失效"}

    original = llm.chat_message
    llm.chat_message = fake_chat
    try:
        result = asyncio.run(agent.run("调用 X", [], executor))
    finally:
        llm.chat_message = original
    assert "调用失败" in result["answer"]
    assert "MCP Key 已失效" in seen_error["content"]


def test_build_display():
    trace = [{
        "tool": "search_lingxing_api",
        "args": {"query": "FBA"},
        "result": {"matches": [
            {"name": "FBA库存列表（get_fba_stock_list）", "category": "库存与补货",
             "params": {"search_field": "seller_sku", "search_value": "<msku>"}}
        ]},
    }]
    out = agent.build_display(trace)
    assert out[0]["title"].startswith("智能体工具")
    assert "FBA库存列表" in " ".join(out[0]["lines"])


def test_api_hint_blocks_unrelated_tools():
    executed = []
    calls = {"n": 0}

    async def fake_chat(messages, tools=None, tool_choice="auto", **kwargs):
        calls["n"] += 1
        if calls["n"] == 1:
            return {
                "content": "",
                "tool_calls": [{
                    "id": "c1", "type": "function",
                    "function": {"name": "query_business",
                                "arguments": '{"tool":"calc_overview","params":{}}'},
                }],
            }
        return {"content": "改用领星接口", "tool_calls": []}

    async def executor(name, args):
        executed.append(name)
        return {"summary": "不应执行"}

    original = llm.chat_message
    llm.chat_message = fake_chat
    try:
        result = asyncio.run(agent.run(
            "近三天的采购计划", [], executor,
            api_hint={"name": "采购计划（plan/listNew）", "category": "采购与订单", "params": {}},
        ))
    finally:
        llm.chat_message = original
    assert executed == []
    assert "call_lingxing_api" in result["trace"][0]["result"]["error"]
    assert "改用领星接口" in result["answer"]


def test_tool_calls_per_step_are_capped():
    executed = []
    calls = {"n": 0}

    async def fake_chat(messages, tools=None, tool_choice="auto", **kwargs):
        calls["n"] += 1
        if calls["n"] == 1:
            return {
                "content": "",
                "tool_calls": [
                    {
                        "id": f"c{i}", "type": "function",
                        "function": {
                            "name": "query_profit",
                            "arguments": json.dumps({
                                "asins": [f"B0000000{i:02d}"],
                                "start_date": "2026-10-01",
                                "end_date": "2026-10-29",
                            }),
                        },
                    }
                    for i in range(10)
                ],
            }
        return {"content": "完成", "tool_calls": []}

    async def executor(name, args):
        executed.append(name)
        return {"summary": "ok"}

    original = llm.chat_message
    llm.chat_message = fake_chat
    try:
        result = asyncio.run(agent.run("批量查询", [], executor))
    finally:
        llm.chat_message = original
    assert len(executed) == 8
    assert sum(1 for t in result["trace"] if t["result"].get("error")) == 2


def test_router_and_bot_wiring():
    base = os.path.dirname(os.path.abspath(__file__))
    router_src = open(os.path.join(base, "app", "routers", "search.py"), encoding="utf-8").read()
    assert '@router.post("/agent")' in router_src
    assert "agent.run(" in router_src
    assert "_make_agent_executor" in router_src
    assert "request_context.set_portal_authorization" in router_src
    assert "system_overview" in router_src
    # 工具执行器必须把会话租户传给毛利缓存和业务查询工具
    assert "tenant_id = current_tenant_id(current_user)" in router_src
    assert "user_query = query" in router_src
    assert "_replenishment_decision_asins(user_query)" in router_src
    assert "lingxing_proxy.fetch_many(\n                        tenant_id, reqs" in router_src
    assert "yy021_api.fetch_one(tenant_id, tool, params)" in router_src
    bot_src = open(
        os.path.join(base, "..", "bot", "main.py"),
        encoding="utf-8",
    ).read()
    assert "def ask_agent" in bot_src
    assert "/api/search/agent/stream" in bot_src
    assert "PORTAL_AGENT_ENABLED" in bot_src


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
