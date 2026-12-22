"""DeepSeek Tool Calling 智能体循环。

模型自己决定调用哪个工具、传什么参数，拿到工具结果后继续推理，
直到给出最终回答。外层只提供工具执行器，不预设关键词规则。
"""
from __future__ import annotations

import asyncio
import json
from typing import AsyncIterator, Awaitable, Callable, Optional

from app.services import llm

Executor = Callable[[str, dict], Awaitable[dict]]

TOOLS: list[dict] = [
    {
        "type": "function",
        "function": {
            "name": "search_portal",
            "description": "检索门户应用、虚拟机和外部数据库，适合查系统入口、IP、资源。",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "检索关键词或自然语言"},
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "query_business",
            "description": (
                "查询自动补货决策系统的业务数据（产品、补货、库存、风险、日报、成本等）。"
                "“某 ASIN 要不要补货”必须使用 calc_detail；product_detail 只能作辅助。"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "tool": {
                        "type": "string",
                        "enum": [
                            "product_detail", "product_search", "sales",
                            "calc_detail", "calc_overview", "daily_report",
                            "inventory_health", "risks", "cost_table",
                            "calc_history", "ai_latest", "sync_freshness",
                            "data_gate", "category_leadtimes", "festival_calendar",
                            "task_hall_jobs", "task_detail",
                            "task_hall_multi_latest", "task_hall_single",
                            "run_summary", "system_overview",
                        ],
                        "description": "业务工具名",
                    },
                    "params": {
                        "type": "object",
                        "description": "工具参数，如 asin/start_date/end_date/operator/limit",
                    },
                },
                "required": ["tool", "params"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_feishu_knowledge",
            "description": (
                "搜索企业飞书知识库/Wiki 文档。可按来源名称查询一个或多个虾掌柜知识库，"
                "返回文档标题、路径、摘要和正文。"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "知识库检索问题或关键词"},
                    "sources": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "可选来源名称，如“虾掌柜(新)”“二号虾掌柜(新)”；不填则查全部",
                    },
                    "limit": {
                        "type": "integer",
                        "minimum": 1,
                        "maximum": 20,
                        "description": "最多返回文档数",
                    },
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "query_profit",
            "description": (
                "查询一个或多个 ASIN 指定区间的毛利润、毛利率、销售额"
                "（默认 CNY，可指定 USD）。多个 ASIN 必须一次放进 asins 数组批量查询，不要逐个调用。"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "asin": {"type": "string", "description": "单个 ASIN（兼容字段）"},
                    "asins": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "多个 ASIN；与 asin 二选一，单次最多 100 个，系统自动按 20 个一批请求",
                    },
                    "start_date": {"type": "string", "description": "YYYY-MM-DD"},
                    "end_date": {"type": "string", "description": "YYYY-MM-DD"},
                    "currency": {"type": "string", "enum": ["CNY", "USD"]},
                    "monthly": {"type": "boolean", "description": "是否按自然月拆分"},
                },
                "required": ["start_date", "end_date"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_lingxing_api",
            "description": "查询领星API服务站的接口目录：接口名、分类、说明、参数模板和示例。只查帮助，不执行。",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "接口名或业务关键词，如 FBA库存、采购单看板、UPC"},
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "call_lingxing_api",
            "description": "按接口名调用领星API服务站的接口，参数原样透传。仅在用户明确要求执行接口，或已确认接口参数后使用。",
            "parameters": {
                "type": "object",
                "properties": {
                    "api_name": {"type": "string", "description": "接口库中的完整接口名"},
                    "params": {"type": "object", "description": "透传给领星的参数对象"},
                    "filter_days": {
                        "type": "number",
                        "description": "按返回行日期筛选最近 N 天；接口没有日期参数时使用",
                    },
                    "date_field": {
                        "type": "string",
                        "description": "日期字段名（如 create_time/creator_time），可省略自动识别",
                    },
                },
                "required": ["api_name", "params"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "query_monitor",
            "description": "查询图片上传监控或物流追踪。",
            "parameters": {
                "type": "object",
                "properties": {
                    "system": {"type": "string", "enum": ["image_upload", "logistics"]},
                    "query": {"type": "string", "description": "自然语言问题或 ASIN"},
                },
                "required": ["system", "query"],
            },
        },
    },
]

SYSTEM_PROMPT = """你是企业门户「小汇」智能体，服务对象是本单位同事。
你的工作方式：
1. 先理解用户真正想做什么（查数据、问接口用法、执行接口、通用问答）。
2. 需要事实时调用工具，不要凭记忆编造内部数据；可以多步调用。
3. 用户点名领星接口时用 call_lingxing_api；问接口参数/用法时用 search_lingxing_api。
4. 补货、库存、风险、日报、成本用 query_business；区间毛利用 query_profit（默认 CNY）。
5. 门户应用/虚拟机用 search_portal；图片上传/物流用 query_monitor。
5.1 飞书知识库、Wiki、虾掌柜文档用 search_feishu_knowledge；用户指定来源时必须传入 sources。
6. 工具失败就如实说明原因和缺少的凭据，不要用无关工具的数据替代。
7. 最终回答用中文，简洁直接，引用数据日期/来源；不要展示原始 JSON、内部 ID 或冗长参数。
8. 采购计划、采购单看板、库存明细、在线商品、UPC、销售统计、刊登 属于领星接口，
   必须用 search_lingxing_api / call_lingxing_api，不要用 query_business 代替。
9. 用户要"近 N 天"而接口没有日期参数时，调用 call_lingxing_api 传 filter_days=N，
   由工具按返回行的创建/更新时间筛选，并在回答中说明筛选字段。
10. 工具结果里的 filter.field 是实际筛选字段，回答必须原样使用该字段名，
    不要替换成接口参数模板里的同义字段（例如 creator_time 与 create_time）。
11. 用户只说了"自动补货决策系统/补货系统"这类系统名或问题过于含糊时，不要沿用
    上一轮的具体问题；调用 query_business(system_overview)，然后询问具体想看哪一项。
12. "任务大厅/任务数/完成情况"用 task_hall_jobs；"计算漏斗/为什么没算"用 run_summary。
13. 用户问某 ASIN“要不要/需不需要/是否补货、补多少”时，必须调用
    query_business(tool=calc_detail)。product_detail 只能作辅助，不能据此自行判断补货结论。
14. calc_detail 返回的 purchase_level、suggested_qty、inventory_days、purchase_trigger
    是系统权威结论，最终回答必须直接采用，不得用自己计算的库存天数或销量趋势覆盖。
    如果 is_stale=true，必须说明计算结果基于的输入已更新、结论需要复核，但仍先报告系统结论。
"""


def _parse_args(raw) -> dict:
    if isinstance(raw, dict):
        return raw
    if not raw:
        return {}
    try:
        data = json.loads(raw)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _user_message_content(query: str, images: list[str] | None) -> str | list[dict]:
    if not images:
        return query
    parts: list[dict] = [{
        "type": "text",
        "text": query or "请分析这些图片，并给出清晰的中文结论。",
    }]
    parts.extend({
        "type": "image_url",
        "image_url": {"url": image},
    } for image in images[:4])
    return parts


async def run(
    query: str,
    history: list[dict] | None,
    executor: Executor,
    max_steps: int = 4,
    api_hint: Optional[dict] = None,
    images: list[str] | None = None,
    context_hint: str | None = None,
) -> dict:
    messages: list[dict] = [
        {"role": "system", "content": SYSTEM_PROMPT},
        *llm.normalize_history(history),
        {"role": "user", "content": _user_message_content(query, images)},
    ]
    if context_hint:
        messages.insert(1, {
            "role": "system",
            "content": context_hint,
        })
    if api_hint:
        param_keys = ", ".join(list((api_hint.get("params") or {}).keys())[:20]) or "无"
        messages.insert(1, {
            "role": "system",
            "content": (
                f"本轮用户明确点名领星接口「{api_hint.get('name')}」"
                f"（分类：{api_hint.get('category') or '未知'}）。"
                "必须使用 call_lingxing_api 执行该接口；如需确认参数可先调用 "
                "search_lingxing_api。禁止用 query_business 或其它系统数据替代。"
                f"参数模板键：{param_keys}。"
            ),
        })
    trace: list[dict] = []

    for step in range(max_steps):
        msg = await llm.chat_message(
            messages,
            tools=TOOLS,
            tool_choice="auto",
            temperature=0.0,
            max_tokens=1800,
            timeout=90,
        )
        content = (msg.get("content") or "").strip()
        tool_calls = msg.get("tool_calls") or []
        if not tool_calls:
            return {"answer": content, "trace": trace, "steps": step + 1}

        messages.append({
            "role": "assistant",
            "content": content,
            "tool_calls": tool_calls,
        })
        async def run_one(call: dict):
            name = ((call.get("function") or {}).get("name") or "")
            args = _parse_args((call.get("function") or {}).get("arguments"))
            if api_hint and name not in ("search_lingxing_api", "call_lingxing_api"):
                result = {
                    "error": (
                        f"用户点名了领星接口「{api_hint.get('name')}」，"
                        f"请使用 call_lingxing_api，不要用 {name}"
                    )
                }
            else:
                try:
                    result = await executor(name, args)
                except Exception as e:
                    result = {"error": f"{type(e).__name__}: {e}"}
            return call, name, args, result

        results = await asyncio.gather(
            *(run_one(call) for call in tool_calls[:8])
        )
        for call, name, args, result in results:
            trace.append({"tool": name, "args": args, "result": result})
            messages.append({
                "role": "tool",
                "tool_call_id": call.get("id") or "",
                "content": json.dumps(result, ensure_ascii=False)[:6000],
            })
        for call in tool_calls[8:]:
            name = ((call.get("function") or {}).get("name") or "")
            args = _parse_args((call.get("function") or {}).get("arguments"))
            result = {"error": "单轮最多执行 8 个工具调用；多 ASIN 请使用批量参数"}
            trace.append({"tool": name, "args": args, "result": result})
            messages.append({
                "role": "tool",
                "tool_call_id": call.get("id") or "",
                "content": json.dumps(result, ensure_ascii=False),
            })

    # 步数用尽，要求基于已有工具结果收口
    messages.append({
        "role": "user",
        "content": "请基于已经获得的工具结果，直接给出最终回答；不要再调用工具。",
    })
    msg = await llm.chat_message(
        messages, tools=TOOLS, tool_choice="none",
        temperature=0.0, max_tokens=1200, timeout=60,
    )
    return {
        "answer": (msg.get("content") or "").strip(),
        "trace": trace,
        "steps": max_steps,
    }


async def run_stream(
    query: str,
    history: list[dict] | None,
    executor: Executor,
    max_steps: int = 4,
    api_hint: Optional[dict] = None,
    images: list[str] | None = None,
    context_hint: str | None = None,
) -> AsyncIterator[dict]:
    """先完成工具调用，再流式生成最终回答。"""
    messages: list[dict] = [
        {"role": "system", "content": SYSTEM_PROMPT},
        *llm.normalize_history(history),
        {"role": "user", "content": _user_message_content(query, images)},
    ]
    if context_hint:
        messages.insert(1, {
            "role": "system",
            "content": context_hint,
        })
    if api_hint:
        param_keys = ", ".join(list((api_hint.get("params") or {}).keys())[:20]) or "无"
        messages.insert(1, {
            "role": "system",
            "content": (
                f"本轮用户明确点名领星接口「{api_hint.get('name')}」"
                f"（分类：{api_hint.get('category') or '未知'}）。"
                "必须使用 call_lingxing_api 执行该接口；如需确认参数可先调用 "
                "search_lingxing_api。禁止用 query_business 或其它系统数据替代。"
                f"参数模板键：{param_keys}。"
            ),
        })

    trace: list[dict] = []
    step = 0
    for step in range(max_steps):
        msg = await llm.chat_message(
            messages,
            tools=TOOLS,
            tool_choice="auto",
            temperature=0.0,
            max_tokens=1800,
            timeout=90,
        )
        content = (msg.get("content") or "").strip()
        tool_calls = msg.get("tool_calls") or []
        if not tool_calls:
            break

        messages.append({
            "role": "assistant",
            "content": content,
            "tool_calls": tool_calls,
        })

        async def run_one(call: dict):
            name = ((call.get("function") or {}).get("name") or "")
            args = _parse_args((call.get("function") or {}).get("arguments"))
            if api_hint and name not in ("search_lingxing_api", "call_lingxing_api"):
                result = {
                    "error": (
                        f"用户点名了领星接口「{api_hint.get('name')}」，"
                        f"请使用 call_lingxing_api，不要用 {name}"
                    )
                }
            else:
                try:
                    result = await executor(name, args)
                except Exception as e:
                    result = {"error": f"{type(e).__name__}: {e}"}
            return call, name, args, result

        results = await asyncio.gather(
            *(run_one(call) for call in tool_calls[:8])
        )
        for call, name, args, result in results:
            trace.append({"tool": name, "args": args, "result": result})
            messages.append({
                "role": "tool",
                "tool_call_id": call.get("id") or "",
                "content": json.dumps(result, ensure_ascii=False)[:6000],
            })
        for call in tool_calls[8:]:
            name = ((call.get("function") or {}).get("name") or "")
            args = _parse_args((call.get("function") or {}).get("arguments"))
            result = {"error": "单轮最多执行 8 个工具调用；多 ASIN 请使用批量参数"}
            trace.append({"tool": name, "args": args, "result": result})
            messages.append({
                "role": "tool",
                "tool_call_id": call.get("id") or "",
                "content": json.dumps(result, ensure_ascii=False),
            })

    messages.append({
        "role": "user",
        "content": (
            "请基于现有工具结果直接给出最终回答，不要再调用工具。"
            "必须使用中文，结论清晰，并说明数据日期和来源。"
        ),
    })
    yield {
        "type": "results",
        "tool_results": build_display(trace),
        "trace": trace,
    }
    answer_parts: list[str] = []
    async for delta in llm.chat_stream(
        messages,
        temperature=0.0,
        max_tokens=1400,
        timeout=90,
    ):
        answer_parts.append(delta)
        yield {"type": "delta", "text": delta}
    yield {
        "type": "done",
        "answer": "".join(answer_parts).strip(),
        "trace": trace,
        "steps": min(step + 1, max_steps),
        "answer_mode": "agent",
    }


def build_display(trace: list[dict]) -> list[dict]:
    """把智能体工具调用转成前端/飞书展示行。"""
    out: list[dict] = []
    for item in trace:
        result = item.get("result") or {}
        lines: list[str] = []
        if result.get("error"):
            lines.append(f"失败：{result['error']}")
        elif item["tool"] == "search_lingxing_api":
            for api in (result.get("matches") or [])[:4]:
                lines.append(f"[{api.get('category')}] {api.get('name')}")
                if api.get("params"):
                    lines.append("  参数：" + ", ".join(list(api["params"])[:10]))
        elif item["tool"] == "call_lingxing_api":
            lines.append(f"接口：{result.get('api_name') or item['args'].get('api_name')}")
            summary = result.get("summary") or result.get("message") or ""
            if summary:
                lines.append(str(summary)[:400])
        else:
            summary = result.get("summary") or result.get("message") or ""
            if summary:
                lines.append(str(summary)[:400])
        if not lines:
            lines.append("已执行")
        out.append({
            "tool": item["tool"],
            "title": f"智能体工具 · {item['tool']}",
            "lines": lines[:10],
        })
    return out
