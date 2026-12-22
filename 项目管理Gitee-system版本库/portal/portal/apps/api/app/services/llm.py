"""
LLM 服务 — 基于 DeepSeek（OpenAI 兼容接口）

对外能力：
1. route_query          — 一次调用完成「意图判定 + 关键词提取 + 追问改写」
2. answer_grounded      — 基于门户内部检索结果作答（严格，不编造）
3. answer_general       — 通用 AI 回答（走模型自身知识，不依赖检索结果）
4. stream_grounded /
   stream_general       — 上面两个的流式版本（逐字返回）

设计说明：
    旧实现只有一个 generate_answer()，提示词要求「搜索结果中没有相关信息时必须
    回答『在当前数据源中未找到相关信息』」。于是像「长城在哪里」这类与企业内部
    数据无关的通用问题，用户只能拿到一句「未找到」，还白花了一次调用。
    现在先做意图判定：
      - 内部数据类问题   → 检索 → answer_grounded
      - 通用问题         → 跳过大表扫描 → answer_general
      - 内部数据没检索到 → answer_general（先说明未命中，再用通用知识正常回答）

    多轮：history 会参与意图判定（用于指代消解，产出 rewritten 独立问题）与
    通用回答；检索只用 rewritten，避免把「那第一个呢」这类指代词当关键词。

使用 urllib + asyncio.to_thread（/ 流式用生产者线程）实现，无需额外依赖。
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import urllib.error
import urllib.request
from typing import AsyncIterator, Iterable

# DeepSeek 配置（通过环境变量注入）
LLM_API_BASE = os.getenv("LLM_API_BASE", "https://api.deepseek.com/v1").rstrip("/")
LLM_API_KEY = os.getenv("LLM_API_KEY", "")
LLM_MODEL = os.getenv("LLM_MODEL", "deepseek-chat")
# 单次调用超时（秒）；意图判定用更短的超时，避免拖慢首字节
LLM_TIMEOUT = float(os.getenv("LLM_TIMEOUT", "60"))
LLM_ROUTE_TIMEOUT = float(os.getenv("LLM_ROUTE_TIMEOUT", "20"))

# 意图常量
INTENT_PORTAL = "portal"    # 与本单位内部资源 / 数据有关
INTENT_GENERAL = "general"  # 通用知识、闲聊、写作、编程等

# 回答模式（返回给前端用于区分标注）
MODE_PORTAL = "portal"                    # 强命中 → 基于门户内部数据回答
MODE_PORTAL_PARTIAL = "portal-partial"    # 弱命中 → 数据 + 通用知识补充
MODE_PORTAL_MISS = "portal-miss"          # 未命中 → 说明后用通用知识回答
MODE_GENERAL = "general"                  # 通用 AI 回答

# 多轮上下文上限
HISTORY_MAX_TURNS = int(os.getenv("LLM_HISTORY_MAX_TURNS", "3"))
HISTORY_MAX_CHARS = 1200


class LLMError(RuntimeError):
    """调用 DeepSeek 失败（网络 / 鉴权 / 限流等），message 带可读原因。"""


# ---------------------------------------------------------------------------
# 会话历史处理
# ---------------------------------------------------------------------------
def normalize_history(history: Iterable[dict] | None) -> list[dict]:
    """清洗前端传来的历史：只保留 user/assistant、限长限条数。"""
    if not history:
        return []
    cleaned: list[dict] = []
    for item in history:
        if not isinstance(item, dict):
            continue
        role = str(item.get("role", "")).strip()
        content = str(item.get("content", "")).strip()
        if role not in ("user", "assistant") or not content:
            continue
        cleaned.append({"role": role, "content": content[:HISTORY_MAX_CHARS]})
    return cleaned[-(HISTORY_MAX_TURNS * 2) :]


def _history_block(history: list[dict]) -> str:
    """把历史拼成提示词里的一段文本。"""
    if not history:
        return ""
    lines = ["对话历史（最近几轮，供理解指代与上下文）："]
    for m in history:
        who = "用户" if m["role"] == "user" else "助手"
        lines.append(f"{who}：{m['content']}")
    return "\n".join(lines) + "\n\n"


# ---------------------------------------------------------------------------
# 底层调用
# ---------------------------------------------------------------------------
def _build_request(
    messages: list[dict],
    temperature: float,
    max_tokens: int,
    json_mode: bool,
    stream: bool,
) -> urllib.request.Request:
    body: dict = {
        "model": LLM_MODEL,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    if json_mode:
        body["response_format"] = {"type": "json_object"}
    if stream:
        body["stream"] = True
    return urllib.request.Request(
        f"{LLM_API_BASE}/chat/completions",
        data=json.dumps(body).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {LLM_API_KEY}",
        },
        method="POST",
    )


def _http_error(e: urllib.error.HTTPError) -> LLMError:
    detail = ""
    try:
        detail = e.read().decode("utf-8", "ignore")[:300]
    except Exception:
        pass
    return LLMError(f"HTTP {e.code} {e.reason} {detail}".strip())


def _chat_sync(
    messages: list[dict],
    temperature: float = 0.3,
    max_tokens: int = 1000,
    json_mode: bool = False,
    timeout: float | None = None,
) -> str:
    """同步调用 DeepSeek chat completions API。"""
    if not LLM_API_KEY:
        raise LLMError("未配置 LLM_API_KEY")

    req = _build_request(messages, temperature, max_tokens, json_mode, stream=False)
    try:
        with urllib.request.urlopen(req, timeout=timeout or LLM_TIMEOUT) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        raise _http_error(e) from e
    except Exception as e:
        raise LLMError(f"{type(e).__name__}: {e}") from e

    try:
        return (data["choices"][0]["message"]["content"] or "").strip()
    except (KeyError, IndexError, TypeError) as e:
        raise LLMError(f"响应格式异常: {str(data)[:200]}") from e


async def chat(
    messages: list[dict],
    temperature: float = 0.3,
    max_tokens: int = 1000,
    json_mode: bool = False,
    timeout: float | None = None,
) -> str:
    """异步调用 LLM（一次性拿到完整回答）。"""
    return await asyncio.to_thread(
        _chat_sync, messages, temperature, max_tokens, json_mode, timeout
    )


def _chat_message_sync(
    messages: list[dict],
    tools: list[dict] | None = None,
    tool_choice: str = "auto",
    temperature: float = 0.2,
    max_tokens: int = 1500,
    timeout: float | None = None,
) -> dict:
    """调用 chat completions 并返回完整 message（含 tool_calls）。"""
    if not LLM_API_KEY:
        raise LLMError("未配置 LLM_API_KEY")
    body: dict = {
        "model": LLM_MODEL,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    if tools:
        body["tools"] = tools
        body["tool_choice"] = tool_choice
    req = urllib.request.Request(
        f"{LLM_API_BASE}/chat/completions",
        data=json.dumps(body).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {LLM_API_KEY}",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout or LLM_TIMEOUT) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        raise _http_error(e) from e
    except Exception as e:
        raise LLMError(f"{type(e).__name__}: {e}") from e
    try:
        return data["choices"][0]["message"] or {}
    except (KeyError, IndexError, TypeError) as e:
        raise LLMError(f"响应格式异常: {str(data)[:200]}") from e


async def chat_message(
    messages: list[dict],
    tools: list[dict] | None = None,
    tool_choice: str = "auto",
    temperature: float = 0.2,
    max_tokens: int = 1500,
    timeout: float | None = None,
) -> dict:
    """异步获取带 tool_calls 的 assistant message。"""
    return await asyncio.to_thread(
        _chat_message_sync,
        messages, tools, tool_choice, temperature, max_tokens, timeout,
    )


async def chat_stream(
    messages: list[dict],
    temperature: float = 0.3,
    max_tokens: int = 1000,
    timeout: float | None = None,
) -> AsyncIterator[str]:
    """异步流式调用 LLM，逐段 yield 文本增量。

    实现：阻塞的 urllib 读取放在工作线程里跑，增量通过线程安全的
    call_soon_threadsafe 投递到 asyncio 队列，由协程侧消费。
    中途异常会以 LLMError 形式在消费侧抛出（此前已 yield 的文本仍有效）。
    """
    if not LLM_API_KEY:
        raise LLMError("未配置 LLM_API_KEY")

    loop = asyncio.get_running_loop()
    queue: asyncio.Queue = asyncio.Queue()
    done_marker = object()

    def producer() -> None:
        try:
            req = _build_request(messages, temperature, max_tokens, False, stream=True)
            with urllib.request.urlopen(req, timeout=timeout or LLM_TIMEOUT) as resp:
                for raw in resp:
                    line = raw.decode("utf-8", "ignore").strip()
                    if not line or line.startswith(":") or not line.startswith("data:"):
                        continue
                    payload = line[5:].strip()
                    if payload == "[DONE]":
                        break
                    try:
                        obj = json.loads(payload)
                    except Exception:
                        continue
                    choices = obj.get("choices") or []
                    if not choices:
                        continue
                    delta = (choices[0].get("delta") or {}).get("content")
                    if delta:
                        loop.call_soon_threadsafe(queue.put_nowait, delta)
        except urllib.error.HTTPError as e:
            loop.call_soon_threadsafe(queue.put_nowait, _http_error(e))
        except Exception as e:
            loop.call_soon_threadsafe(
                queue.put_nowait, LLMError(f"{type(e).__name__}: {e}")
            )
        finally:
            loop.call_soon_threadsafe(queue.put_nowait, done_marker)

    loop.run_in_executor(None, producer)

    while True:
        item = await queue.get()
        if item is done_marker:
            return
        if isinstance(item, LLMError):
            raise item
        yield item


def is_available() -> bool:
    """LLM 是否可用（有 API Key）。"""
    return bool(LLM_API_KEY)


# ---------------------------------------------------------------------------
# 1. 意图判定 + 关键词提取 + 追问改写（合并为一次调用）
# ---------------------------------------------------------------------------
_ROUTE_PROMPT = """你是企业门户「小汇智能搜索」的查询理解模块。你的任务不是直接回答，而是先理解用户真实意图，判断该走哪条能力链路，并抽取槽位。

domain（业务领域，必须选一个）：
- portal：门户应用、虚拟机、主机/IP、系统入口、内部系统资料
- replenishment：补货建议、采购、库存、库存天数、采购风险、采购日报、负责人/等级筛选
- product：产品档案、每日销量、历史补货结论、AI 采购评估
- profit：毛利润、毛利率、销售额、经营利润（按日期区间）
- monitor：图片上传、物流追踪、到货时间
- lingxing_api：领星API服务站的接口目录、接口参数、接口用法、用接口执行查询
- general：常识、地理、历史、写作、翻译、编程、闲聊
- mixed：同时涉及多个领域

action（动作，必须选一个）：
- search：检索门户资源或业务数据
- help：询问接口名、参数、怎么用、有哪些接口（不执行接口）
- call：明确要求用某个接口执行查询
- answer：通用回答或解释

强规则：
- 用户直接写出接口名/工具名（如 get_fba_stock_list、采购单看板、UPC列表）时，
  domain 必须是 lingxing_api；问"怎么用/参数/传参"是 help，直接要求取数是 call。
- 用户明确点名领星接口时，不要再把问题归类为 replenishment/product 等普通业务问题。

slots（槽位，没有就给 null/空）：
- asins：完整 ASIN 数组（10 位，保留原值）
- start_date / end_date：用户明确说出的日期，YYYY-MM-DD；没写就 null
- currency：CNY / USD / null
- monthly：boolean（用户说按月/月度/每月时为 true）
- api_name：领星接口名，如"采购单看板"（仅 lingxing_api 相关）
- params：用户明确给出的接口参数对象（没有就 {}）
- operator / level / category：可选筛选条件
- keywords：用于检索内部数据的实体词，最多 5 个；general 时返回 []

字段规则：
- rewritten：改写成不依赖上下文也能读懂的完整问题；追问必须结合历史补全，保留实体名词。
- confidence：0~1 的置信度。
- intent：兼容旧字段；domain=general 时为 general，否则为 portal。

只输出 JSON，不要解释，格式：
{"intent":"portal","domain":"profit","action":"search","confidence":0.92,"rewritten":"B0FH2HJBYQ 2026-01-01 到 2026-04-25 的毛利率","keywords":["B0FH2HJBYQ","毛利率"],"slots":{"asins":["B0FH2HJBYQ"],"start_date":"2026-01-01","end_date":"2026-04-25","currency":null,"monthly":false,"api_name":"","params":{},"operator":"","level":"","category":""}}

示例：
用户：采购单看板怎么传参数 → domain=lingxing_api, action=help, api_name=采购单看板
用户：用领星接口查 UPC列表 → domain=lingxing_api, action=call, api_name=UPC列表
用户：领星有哪些库存接口 → domain=lingxing_api, action=help
用户：B0FH2HJBYQ 现在要不要补货 → domain=replenishment, action=search
用户：B0FH2HJBYQ 今年1到4月毛利，单位CNY，按月 → domain=profit, action=search, currency=CNY, monthly=true
用户：B0FH2HJBYQ 图片上传到哪一步了 → domain=monitor, action=search
用户：长城在哪里 → domain=general, action=answer
用户：帮我写一封请假邮件 → domain=general, action=answer
（历史：问过"模型健康监控中心有哪些机器"）
用户：那第一台的IP是多少 → domain=portal, action=search, rewritten="模型健康监控中心第一台机器的IP是多少"
"""


def _parse_json_object(text: str) -> dict:
    """从模型输出里抠出 JSON 对象（容忍 ```json 包裹和前后废话）。"""
    text = text.strip()
    if text.startswith("```"):
        text = text.strip("`")
        if text.lower().startswith("json"):
            text = text[4:]
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end == -1 or end < start:
        raise ValueError(f"未找到 JSON 对象: {text[:120]}")
    return json.loads(text[start : end + 1])


async def route_query(query: str, history: list[dict] | None = None) -> dict:
    """一次调用同时完成意图判定、关键词提取与追问改写。

    返回 {"intent","keywords","rewritten","error"}
    任何异常都降级为 portal + 空关键词 + 原问题（由调用方本地分词兜底），
    保证检索链路不中断。
    """
    hist = normalize_history(history)
    fallback = {
        "intent": INTENT_PORTAL,
        "domain": "portal",
        "action": "search",
        "confidence": 0.0,
        "slots": {},
        "keywords": [],
        "rewritten": query,
        "error": None,
    }
    if not LLM_API_KEY:
        return fallback

    messages = [
        {
            "role": "system",
            "content": (
                "你是查询理解模块，只输出合法 JSON，字段为 "
                "intent、domain、action、confidence、slots、rewritten、keywords。"
            ),
        },
        {
            "role": "user",
            "content": (
                f"{_history_block(hist)}{_ROUTE_PROMPT}\n用户：{query}\nJSON："
            ),
        },
    ]

    raw = ""
    try:
        # 优先用 json_object 模式，个别代理不支持时自动回退到纯文本模式
        try:
            raw = await chat(
                messages, temperature=0.0, max_tokens=450,
                json_mode=True, timeout=LLM_ROUTE_TIMEOUT,
            )
        except LLMError:
            raw = await chat(
                messages, temperature=0.0, max_tokens=450,
                json_mode=False, timeout=LLM_ROUTE_TIMEOUT,
            )
        data = _parse_json_object(raw)
    except Exception as e:
        print(f"[LLM] route_query error: {e} | raw={raw[:160]!r}")
        return {**fallback, "error": str(e)}

    domains = {
        "portal", "replenishment", "product", "profit", "monitor",
        "lingxing_api", "general", "mixed",
    }
    actions = {"search", "help", "call", "answer"}
    domain = str(data.get("domain") or "").strip().lower()
    if domain not in domains:
        raw_intent = str(data.get("intent", "")).strip().lower()
        domain = INTENT_GENERAL if raw_intent == INTENT_GENERAL else "portal"
    action = str(data.get("action") or "").strip().lower()
    if action not in actions:
        action = "answer" if domain == "general" else "search"

    raw_slots = data.get("slots") if isinstance(data.get("slots"), dict) else {}
    asins = raw_slots.get("asins") or []
    if isinstance(asins, str):
        asins = [asins]
    asins = [str(a).strip().upper() for a in asins if str(a).strip()][:5]

    def _date_value(key: str) -> str | None:
        value = raw_slots.get(key)
        if isinstance(value, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", value.strip()):
            return value.strip()
        return None

    currency = str(raw_slots.get("currency") or "").strip().upper()
    slots = {
        "asins": asins,
        "start_date": _date_value("start_date"),
        "end_date": _date_value("end_date"),
        "currency": currency if currency in ("CNY", "USD") else None,
        "monthly": bool(raw_slots.get("monthly")),
        "api_name": str(raw_slots.get("api_name") or "").strip(),
        "params": raw_slots.get("params") if isinstance(raw_slots.get("params"), dict) else {},
        "operator": str(raw_slots.get("operator") or "").strip(),
        "level": str(raw_slots.get("level") or "").strip(),
        "category": str(raw_slots.get("category") or "").strip(),
    }

    try:
        confidence = float(data.get("confidence", 0.0))
    except (TypeError, ValueError):
        confidence = 0.0
    confidence = max(0.0, min(1.0, confidence))

    intent = INTENT_GENERAL if domain == "general" else INTENT_PORTAL

    rewritten = str(data.get("rewritten") or "").strip() or query

    keywords = data.get("keywords") or []
    if isinstance(keywords, str):
        keywords = [keywords]
    keywords = [str(k).strip() for k in keywords if str(k).strip()][:5]
    if intent == INTENT_GENERAL:
        keywords = []

    return {
        "intent": intent,
        "domain": domain,
        "action": action,
        "confidence": confidence,
        "slots": slots,
        "keywords": keywords,
        "rewritten": rewritten,
        "error": None,
    }


# ---------------------------------------------------------------------------
# 2. 基于内部数据的作答
# ---------------------------------------------------------------------------
_GROUNDED_SYSTEM = (
    "你是企业门户「小汇智能搜索」的数据分析助手，服务对象是本单位同事。"
    "你只能依据系统给出的检索结果作答，用中文，简洁直接，先给结论再给依据。"
)


def _grounded_messages(
    query: str,
    search_summary: str,
    history: list[dict] | None = None,
    allow_general: bool = False,
) -> list[dict]:
    """构造「基于数据作答」的消息序列。

    allow_general=True（弱命中场景）时，允许模型在标注后补充通用知识；
    False（强命中）时严格要求只依据检索结果。
    """
    gap_rule = (
        "3. 检索结果不足以回答时：先说明门户数据里能确认什么、还缺什么；"
        "若属于通用常识，可用你自己的知识补充，但必须另起一段并以"
        "「（以下为通用知识，非门户数据）」开头\n"
        if allow_general
        else "3. 检索结果不足以回答时，直接说明还缺什么，不要编造，也不要补充检索结果以外的知识\n"
    )
    prompt = (
        "以下是系统从门户内部数据源（门户应用、虚拟机、业务数据库）检索到的结果。\n"
        "要求：\n"
        "1. 先给结论再给依据，引用具体的名称、IP、数据值与来源\n"
        "2. 检索结果是内部数据的唯一事实来源，不得编造记录或数值\n"
        f"{gap_rule}"
        "4. 不要复述「用户问题」，直接给答案\n\n"
        f"{_history_block(normalize_history(history))}"
        f"用户问题：{query}\n\n"
        f"检索结果：\n{search_summary}\n\n"
        "请回答："
    )
    return [
        {"role": "system", "content": _GROUNDED_SYSTEM},
        {"role": "user", "content": prompt},
    ]


async def answer_grounded(
    query: str,
    search_summary: str,
    history: list[dict] | None = None,
    allow_general: bool = False,
) -> str:
    """根据门户内部检索结果生成回答（严格基于数据，不编造）。"""
    if not LLM_API_KEY:
        return ""
    try:
        return await chat(
            _grounded_messages(query, search_summary, history, allow_general),
            temperature=0.2,
            max_tokens=800,
        )
    except Exception as e:
        print(f"[LLM] answer_grounded error: {e}")
        return ""


async def stream_grounded(
    query: str,
    search_summary: str,
    history: list[dict] | None = None,
    allow_general: bool = False,
) -> AsyncIterator[str]:
    """answer_grounded 的流式版本。"""
    async for chunk in chat_stream(
        _grounded_messages(query, search_summary, history, allow_general),
        temperature=0.2,
        max_tokens=800,
    ):
        yield chunk


# ---------------------------------------------------------------------------
# 3. 通用 AI 回答（不依赖检索结果）
# ---------------------------------------------------------------------------
_GENERAL_SYSTEM = (
    "你是企业门户「小汇智能搜索」的 AI 助手。用中文回答，先给结论再补充说明，"
    "条理清晰、不说套话。你不知道的就直说不知道，不要编造。"
)


def _general_messages(
    query: str,
    data_note: str | None = None,
    extra_context: str | None = None,
    history: list[dict] | None = None,
) -> list[dict]:
    """构造通用回答的消息序列：system（+ 数据说明）+ 历史 + 当前问题。"""
    system = _GENERAL_SYSTEM
    if data_note:
        system += f"\n\n注意：{data_note}"
    if extra_context:
        system += (
            "\n\n另外，系统在门户内部数据源中顺带检索到了以下记录；"
            "若与问题确实相关，可在回答末尾用一行提及，不相关就忽略：\n"
            f"{extra_context}"
        )
    return [
        {"role": "system", "content": system},
        *normalize_history(history),
        {"role": "user", "content": query},
    ]


async def answer_general(
    query: str,
    data_note: str | None = None,
    extra_context: str | None = None,
    history: list[dict] | None = None,
    temperature: float = 0.6,
    max_tokens: int = 1200,
) -> str:
    """通用 AI 回答。

    参数：
      data_note     — 需要模型在回答前先交代的数据检索情况（如「内部数据未命中」）
      extra_context — 顺带检索到的内部数据摘要，供模型判断是否相关
      history       — 最近几轮对话，用于多轮追问
    """
    if not LLM_API_KEY:
        return ""
    try:
        return await chat(
            _general_messages(query, data_note, extra_context, history),
            temperature=temperature,
            max_tokens=max_tokens,
        )
    except Exception as e:
        print(f"[LLM] answer_general error: {e}")
        return ""


async def stream_general(
    query: str,
    data_note: str | None = None,
    extra_context: str | None = None,
    history: list[dict] | None = None,
    temperature: float = 0.6,
    max_tokens: int = 1200,
) -> AsyncIterator[str]:
    """answer_general 的流式版本。"""
    async for chunk in chat_stream(
        _general_messages(query, data_note, extra_context, history),
        temperature=temperature,
        max_tokens=max_tokens,
    ):
        yield chunk


# ---------------------------------------------------------------------------
# 兼容旧接口
# ---------------------------------------------------------------------------
async def extract_keywords(query: str) -> list[str]:
    """（兼容保留）仅返回关键词。新代码请直接用 route_query()。"""
    return (await route_query(query)).get("keywords") or []
