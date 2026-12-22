"""
自动补货决策系统 · 查询版 API（只读 GET）工具集

依据文档《API查询版-AI机器人.md》：
1. 只允许 GET；不调用任何写接口（含 POST 版 period-profit）
2. 用户问具体 ASIN 时保留完整 ASIN；日期不擅自改成近 30 天
3. 采购结论以 calculation/results/{asin}/detail 为准
4. 金额/比例/销量必须来自接口返回值

能力：
    plan()          把自然语言映射成 1~2 个只读查询
    fetch_many()    并发执行（带缓存、错误隔离）
    format_summary() 给 LLM 的事实摘要
    build_display()  给前端/飞书卡片的结构化展示
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import os
import urllib.error
import urllib.parse
import urllib.request
from typing import Optional

from app.services.request_context import get_portal_authorization
from app.services.cache import get_json, set_json

YY021_API_BASE = (
    os.getenv("YY021_API_BASE")
    or os.getenv("ANALYSIS_API_BASE")
    or "http://192.168.40.34:9101"
).rstrip("/")
YY021_API_TOKEN = (
    os.getenv("YY021_API_TOKEN")
    or os.getenv("API_AUTH_TOKEN")
    or os.getenv("ANALYSIS_API_TOKEN", "")
)
YY021_TIMEOUT = float(os.getenv("YY021_TIMEOUT", "20"))
YY021_CACHE_TTL = float(os.getenv("YY021_CACHE_TTL", "60"))
YY021_MAX_CALLS = int(os.getenv("YY021_MAX_CALLS", "2"))
YY021_AUTH_MODE = os.getenv(
    "YY021_AUTH_MODE",
    "gateway" if ":9100" in YY021_API_BASE else "dual",
).lower()


class YY021Error(RuntimeError):
    """只读查询失败（鉴权 / 网络 / 上游报错）。"""


def is_configured() -> bool:
    return bool(YY021_API_BASE and YY021_API_TOKEN)


# ---------------------------------------------------------------------------
# 工具目录（路径与参数均按文档）
#   params: name -> (path|query, required)
# ---------------------------------------------------------------------------
TOOLS: dict[str, dict] = {
    "product_detail": {
        "path": "/api/v1/products/{asin}",
        "params": {"asin": ("path", True)},
        "label": "产品档案",
        "desc": "品名、负责人、等级、生命周期、当前售价、7/14/30天销量、FBA库存、可售天数",
    },
    "product_search": {
        "path": "/api/v1/products",
        "params": {
            "keyword": ("query", False),
            "operator": ("query", False),
            "limit": ("query", False),
        },
        "label": "产品筛选",
        "desc": "按名称/ASIN/负责人/等级/生命周期筛选产品",
    },
    "sales": {
        "path": "/api/v1/sales/{asin}",
        "params": {
            "asin": ("path", True),
            "start_date": ("query", False),
            "end_date": ("query", False),
            "limit": ("query", False),
        },
        "label": "每日销量",
        "desc": "某 ASIN 的逐日销量与销售额，可按日期区间",
    },
    "calc_detail": {
        "path": "/api/v1/calculation/results/{asin}/detail",
        "params": {"asin": ("path", True), "calc_date": ("query", False)},
        "label": "补货计算结果",
        "desc": "是否补货、建议数量、库存天数、评分、触发原因、AI 评估",
    },
    "calc_overview": {
        "path": "/api/v1/calculation/results/overview",
        "params": {
            "keyword": ("query", False),
            "operator": ("query", False),
            "purchase_level": ("query", False),
            "calc_date": ("query", False),
            "limit": ("query", False),
        },
        "label": "补货结果概览",
        "desc": "按负责人/等级/采购结论/日期批量筛选",
    },
    "daily_report": {
        "path": "/api/v1/calculation/daily-report",
        "params": {"include_results": ("query", False)},
        "label": "今日采购日报",
        "desc": "立即采购/观察/暂停数量、断货积压、重点提醒",
    },
    "inventory_health": {
        "path": "/api/v1/calculation/inventory-health",
        "params": {
            "keyword": ("query", False),
            "operator": ("query", False),
            "urgency": ("query", False),
            "limit": ("query", False),
        },
        "label": "库存健康",
        "desc": "库存天数、紧急程度、补货结论及阈值",
    },
    "risks": {
        "path": "/api/v1/calculation/risks",
        "params": {},
        "label": "采购风险",
        "desc": "断货、库存积压、负利润风险清单",
    },
    "task_hall_jobs": {
        "path": "/api/v1/calculation/task-hall/jobs",
        "params": {"limit": ("query", False)},
        "label": "任务大厅",
        "desc": "多 ASIN、单 ASIN 私发和成本导入任务的状态、进度与结果",
    },
    "task_detail": {
        "path": "/api/v1/calculation/jobs/{job_id}",
        "params": {"job_id": ("path", True)},
        "label": "任务详情",
        "desc": "单个任务的进度、结果和错误信息",
    },
    "task_hall_multi_latest": {
        "path": "/api/v1/calculation/task-hall/multi/latest",
        "params": {},
        "label": "多 ASIN 最新任务",
        "desc": "多 ASIN 任务大厅最新任务",
    },
    "task_hall_single": {
        "path": "/api/v1/calculation/task-hall/single",
        "params": {},
        "label": "单 ASIN 任务",
        "desc": "单 ASIN 私发任务列表",
    },
    "run_summary": {
        "path": "/api/v1/calculation/run-summary",
        "params": {"calc_date": ("query", False)},
        "label": "计算漏斗",
        "desc": "当日到期、实际计算、各闸门跳过数量与口径说明",
    },
    "cost_table": {
        "path": "/api/v1/calculation/cost-table/{asin}",
        "params": {"asin": ("path", True), "price": ("query", False)},
        "label": "三渠道成本表",
        "desc": "海运/空派/快递单件模拟利润与毛利率",
    },
    "calc_history": {
        "path": "/api/v1/calculation/results/{asin}/history",
        "params": {"asin": ("path", True)},
        "label": "历史补货结论",
        "desc": "该 ASIN 的历史评分、建议量、库存天数变化",
    },
    "ai_latest": {
        "path": "/api/v1/ai/latest/{asin}",
        "params": {"asin": ("path", True)},
        "label": "AI 采购评估",
        "desc": "最近一次 AI 采购建议与理由",
    },
    "sync_freshness": {
        "path": "/api/v1/ops/sync-freshness",
        "params": {"recent": ("query", False)},
        "label": "数据新鲜度",
        "desc": "关键表最新日期、滞后天数、异常同步",
    },
    "data_gate": {
        "path": "/api/v1/ops/data-gate",
        "params": {},
        "label": "数据门禁",
        "desc": "当前是否允许生成可靠采购建议",
    },
    "category_leadtimes": {
        "path": "/api/v1/category-leadtimes",
        "params": {"limit": ("query", False)},
        "label": "分类标准工期",
        "desc": "一级/二级分类的标准工期范围",
    },
    "festival_calendar": {
        "path": "/api/v1/festival-calendar",
        "params": {"limit": ("query", False)},
        "label": "节日日历",
        "desc": "节日、上架期、成长/成熟/下降阶段与热卖期",
    },
}

_BUSINESS_HINTS = (
    "补货", "采购", "库存", "销量", "毛利", "利润", "成本", "产品", "asin",
    "负责人", "等级", "生命周期", "日报", "风险", "断货", "积压", "同步",
    "数据", "门禁", "节日", "工期", "价格", "评估", "计算", "趋势", "卖得",
)


# ---------------------------------------------------------------------------
# 请求执行
# ---------------------------------------------------------------------------
def _cache_key(tenant_id: int, name: str, params: dict) -> str:
    raw = json.dumps(
        {
            "tenant_id": int(tenant_id),
            "name": name,
            "params": sorted((k, str(v)) for k, v in params.items()),
        },
        ensure_ascii=False,
        separators=(",", ":"),
    )
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()
    return f"portal:yy021:v2:{digest}"


async def _cache_get(key: str) -> Optional[dict]:
    value = await get_json(key)
    return value if isinstance(value, dict) else None


async def _cache_put(key: str, payload: dict) -> None:
    await set_json(key, payload, max(1, int(YY021_CACHE_TTL)))


def _coerce(name: str, value):
    if name in ("limit", "skip", "recent"):
        try:
            return int(value)
        except (TypeError, ValueError):
            return None
    if name == "include_results":
        if isinstance(value, bool):
            return "true" if value else "false"
        return str(value).lower()
    if name == "price":
        try:
            return float(value)
        except (TypeError, ValueError):
            return None
    return str(value)


def _build_url(name: str, params: dict) -> str:
    spec = TOOLS[name]
    path_params: dict[str, str] = {}
    query: dict[str, object] = {}
    for key, (where, required) in spec["params"].items():
        raw = params.get(key)
        if raw is None or (isinstance(raw, str) and not raw.strip()):
            if required:
                raise YY021Error(f"{spec['label']}缺少参数 {key}")
            continue
        if where == "path":
            path_params[key] = urllib.parse.quote(str(raw).strip(), safe="")
        else:
            value = _coerce(key, raw)
            if value is not None:
                query[key] = value
    try:
        path = spec["path"].format(**path_params)
    except KeyError as e:
        raise YY021Error(f"{spec['label']}参数不完整：缺少 {e}") from e
    url = f"{YY021_API_BASE}{path}"
    if query:
        url += "?" + urllib.parse.urlencode(query)
    return url


def _get_sync(name: str, params: dict, timeout: float) -> dict:
    if not YY021_API_TOKEN:
        raise YY021Error("未配置 YY021_API_TOKEN")
    url = _build_url(name, params)
    headers = {}
    portal_auth = get_portal_authorization()
    if portal_auth:
        headers["Authorization"] = portal_auth
    if YY021_AUTH_MODE != "gateway":
        headers["X-API-Token"] = YY021_API_TOKEN
    elif not portal_auth:
        raise YY021Error("缺少门户 JWT，无法通过 9100 网关鉴权")
    req = urllib.request.Request(
        url,
        headers=headers,
        method="GET",  # 只读：查询版文档禁止 AI 调用写接口
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        detail = ""
        try:
            detail = e.read().decode("utf-8", "ignore")[:200]
        except Exception:
            pass
        if e.code in (401, 403):
            low = detail.lower()
            if "未登录" in detail or "登录已过期" in detail or "jwt" in low:
                raise YY021Error("门户 JWT 缺失或已过期，请重新登录后重试") from e
            if "x-api-token" in low or "api token" in low:
                raise YY021Error("X-API-Token 无效或缺失") from e
            raise YY021Error(
                f"查询接口鉴权失败：{detail or e.code}"
            ) from e
        if e.code == 404:
            raise YY021Error("该产品/日期没有数据（404）") from e
        if e.code == 502:
            raise YY021Error("利润数据源暂不可用（502）") from e
        raise YY021Error(f"查询接口返回 HTTP {e.code} {detail}".strip()) from e
    except Exception as e:
        raise YY021Error(f"查询接口不可达：{type(e).__name__}: {e}") from e
    try:
        return json.loads(body)
    except Exception as e:
        raise YY021Error(f"查询接口返回非 JSON：{body[:120]}") from e


async def fetch_one(
    tenant_id: int,
    name: str,
    params: dict,
    timeout: Optional[float] = None,
) -> dict:
    key = _cache_key(tenant_id, name, params)
    cached = await _cache_get(key)
    if cached is not None:
        return cached
    data = await asyncio.to_thread(
        _get_sync, name, params, timeout or YY021_TIMEOUT
    )
    await _cache_put(key, data)
    return data


async def fetch_many(
    tenant_id: int, calls: list[dict]
) -> tuple[list[dict], list[str]]:
    if not calls:
        return [], []
    results = await asyncio.gather(
        *[
            fetch_one(tenant_id, c["tool"], c.get("params") or {})
            for c in calls
        ],
        return_exceptions=True,
    )
    items: list[dict] = []
    errors: list[str] = []
    for call, res in zip(calls, results):
        label = TOOLS[call["tool"]]["label"]
        if isinstance(res, BaseException):
            errors.append(f"{label}：{res}")
            continue
        items.append({"tool": call["tool"], "params": call.get("params") or {}, "data": res})
    return items, errors


# ---------------------------------------------------------------------------
# 规划：规则优先，规则未覆盖时让 LLM 从目录里选
# ---------------------------------------------------------------------------
def _call(name: str, **params) -> dict:
    return {"tool": name, "params": {k: v for k, v in params.items() if v not in (None, "")}}


def _rule_calls(query: str, asins: list[str]) -> Optional[list[dict]]:
    low = query.lower()
    if asins:
        a = asins[0]
        if any(k in query for k in ("毛利", "利润率", "区间利润", "经营利润")):
            return []  # 由 period-profit 工具负责
        if any(k in query for k in ("成本", "海运", "空派", "快递", "渠道")):
            return [_call("cost_table", asin=a)]
        if any(k in query for k in ("每日", "日销量", "每天", "趋势", "明细")):
            return [_call("sales", asin=a, limit=100)]
        if any(k in query for k in ("历史", "变化")):
            return [_call("calc_history", asin=a)]
        if any(k in query for k in ("补货", "采购", "建议", "为什么", "原因", "评分", "库存天数")):
            return [_call("calc_detail", asin=a)]
        if any(k in query for k in ("资料", "负责人", "价格", "等级", "生命周期", "档案", "fba", "库存")):
            return [_call("product_detail", asin=a)]
        return [
            _call("product_detail", asin=a),
            _call("calc_detail", asin=a),
        ]

    if "日报" in query:
        return [_call("daily_report", include_results=False)]
    if "任务大厅" in query or "任务" in query:
        return [_call("task_hall_jobs", limit=50)]
    if any(k in query for k in ("漏斗", "为什么没算", "计算运行", "跳过原因")):
        return [_call("run_summary")]
    if any(k in query for k in ("断货", "积压", "风险")):
        return [_call("risks")]
    if "库存" in query:
        return [_call("inventory_health", limit=30)]
    if any(k in query for k in ("立即采购", "需要采购", "哪些产品", "补货清单", "要补货")):
        return [_call("calc_overview", purchase_level="立即采购", limit=30)]
    if any(k in query for k in ("同步", "最新", "数据", "准确", "门禁")):
        return [_call("sync_freshness", recent=100), _call("data_gate")]
    if "工期" in query:
        return [_call("category_leadtimes", limit=100)]
    if any(k in query for k in ("节日", "热卖期")):
        return [_call("festival_calendar", limit=100)]
    if "负责人" in query and "产品" in query:
        return [_call("product_search", keyword=query, limit=30)]
    return None


def _parse_json(text: str) -> dict:
    text = text.strip()
    if text.startswith("```"):
        text = text.strip("`")
        if text.lower().startswith("json"):
            text = text[4:]
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        raise ValueError("no json")
    return json.loads(text[start : end + 1])


async def _llm_calls(
    query: str, history: Optional[list[dict]], exclude: set[str]
) -> list[dict]:
    from app.services import llm

    catalog_lines = []
    for name, spec in TOOLS.items():
        if name in exclude:
            continue
        params = ", ".join(
            f"{k}{'*' if req else ''}" for k, (_, req) in spec["params"].items()
        )
        catalog_lines.append(
            f"- {name}: GET {spec['path']} | 参数: {params} | {spec['desc']}"
        )
    prompt = (
        "你是企业数据查询路由器。根据用户问题，从下面的只读 GET 接口中选择 0~2 个最合适的。\n"
        "规则：只能选列表中的工具；不得编造参数；ASIN 必须原样保留；"
        "日期用 YYYY-MM-DD；没有合适的就返回空数组；不要调用任何写接口。\n"
        "输出 JSON：{\"calls\":[{\"tool\":\"名称\",\"params\":{...}}],\"reason\":\"简短理由\"}\n\n"
        "可用工具：\n" + "\n".join(catalog_lines) + f"\n\n用户问题：{query}\nJSON："
    )
    try:
        raw = await llm.chat(
            [{"role": "user", "content": prompt}],
            temperature=0.0,
            max_tokens=300,
            json_mode=True,
            timeout=20,
        )
        data = _parse_json(raw)
    except Exception as e:
        print(f"[yy021] select error: {e}")
        return []

    calls: list[dict] = []
    for item in (data.get("calls") or [])[:YY021_MAX_CALLS]:
        if not isinstance(item, dict):
            continue
        name = str(item.get("tool") or "").strip()
        if name not in TOOLS or name in exclude:
            continue
        params = item.get("params") or {}
        if not isinstance(params, dict):
            continue
        calls.append({"tool": name, "params": params})
    return calls[:YY021_MAX_CALLS]


async def plan(
    query: str,
    history: Optional[list[dict]] = None,
    exclude: Optional[set[str]] = None,
) -> list[dict]:
    """把问题映射为只读查询；无合适接口时返回空列表。"""
    if not is_configured():
        return []
    exclude = exclude or set()
    from app.services.analysis_api import extract_asins

    q = (query or "").strip()
    if not q:
        return []
    asins = extract_asins(q)
    ruled = _rule_calls(q, asins)
    if ruled is not None:
        return [c for c in ruled if c["tool"] not in exclude][:YY021_MAX_CALLS]
    if not any(h in q.lower() for h in _BUSINESS_HINTS):
        return []
    return await _llm_calls(q, history, exclude)


# ---------------------------------------------------------------------------
# 摘要与展示
# ---------------------------------------------------------------------------
def _num(value, digits: int = 2) -> str:
    if value is None or value == "":
        return "—"
    try:
        return f"{float(value):.{digits}f}"
    except (TypeError, ValueError):
        return str(value)


def _pct(value) -> str:
    if value is None or value == "":
        return "—"
    try:
        return f"{float(value) * 100:.2f}%"
    except (TypeError, ValueError):
        return str(value)


def _list_items(data) -> list[dict]:
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        items = data.get("items")
        if isinstance(items, list):
            return items
    return []


def _summary_lines(tool: str, data) -> list[str]:
    d = data if isinstance(data, dict) else {}
    if tool == "product_detail":
        return [
            f"ASIN {d.get('asin')}《{d.get('product_name') or '未命名'}》",
            f"负责人 {d.get('primary_operator') or d.get('operator') or '—'}；"
            f"等级 {d.get('product_level') or '—'}；生命周期 {d.get('life_cycle') or '—'}；"
            f"售价 {_num(d.get('price'))}",
            f"近7/14/30天销量 {d.get('seven_volume', '—')}/{d.get('fourteen_volume', '—')}/{d.get('thirty_volume', '—')}；"
            f"FBA可售 {d.get('afn_fulfillable_quantity', '—')}；可售天数 {d.get('fba_available_days', '—')}",
            f"近30天滚动毛利率 {_pct(d.get('profit_rate'))}"
            f"（补货系统产品快照，不是任意区间实际毛利率）",
        ]
    if tool == "calc_detail":
        lines = [
            f"计算日期 {d.get('calc_date') or '—'}（{'最新' if d.get('is_latest') else '历史/未标记'}）",
            f"采购结论 {d.get('purchase_level') or '—'}；建议数量 {d.get('suggested_qty', '—')}；"
            f"可用库存 {d.get('available_stock', '—')}；库存天数 {d.get('inventory_days', '—')}；"
            f"评分 {_num(d.get('purchase_score'), 1)}",
        ]
        if d.get("purchase_trigger"):
            lines.append(f"触发原因：{d['purchase_trigger']}")
        if d.get("is_stale"):
            reason = d.get("stale_reason") or "计算输入已更新"
            lines.append(f"数据状态：计算结果已过期，需要复核（{reason}）")
        ai = d.get("ai_evaluation")
        if isinstance(ai, dict) and ai.get("conclusion"):
            lines.append(f"AI 评估：{ai['conclusion']}")
        return lines
    if tool == "calc_overview":
        items = _list_items(data)
        lines = [f"匹配 {d.get('total', len(items))} 个产品（展示前 {min(len(items), 8)} 个）"]
        for it in items[:8]:
            lines.append(
                f"{it.get('asin')}《{it.get('product_name') or ''}》 "
                f"{it.get('operator') or it.get('primary_operator') or '—'} | "
                f"{it.get('product_level') or '—'} | {it.get('purchase_level') or '—'} | "
                f"建议 {it.get('suggested_qty', '—')} | 库存 {it.get('inventory_days', '—')} 天 | "
                f"{it.get('calc_date') or ''}"
            )
        return lines
    if tool == "daily_report":
        return [
            f"业务数据日期 {d.get('data_date') or '—'}（{d.get('data_scope') or '—'}）",
            f"纳入 {d.get('total_asins', '—')} 个；立即采购 {d.get('immediate_count', '—')}；"
            f"观察 {d.get('observe_count', '—')}；暂停 {d.get('pause_count', '—')}；"
            f"断货 {d.get('stockout_count', '—')}；积压 {d.get('overstock_count', '—')}",
            *[
                f"提醒 {a.get('asin')}：{a.get('reason') or a.get('purchase_level') or ''}"
                for a in (d.get("top_alerts") or [])[:5]
            ],
        ]
    if tool == "inventory_health":
        th = d.get("thresholds") or {}
        items = _list_items(data)
        lines = [
            f"阈值：危险<{th.get('danger', '—')} 天，偏低<{th.get('low', '—')}，健康<{th.get('healthy', '—')}",
            f"共 {d.get('total', len(items))} 个",
        ]
        for it in items[:8]:
            lines.append(
                f"{it.get('asin')} {it.get('urgency_level') or ''} | 库存 {it.get('inventory_days', '—')} 天 | "
                f"{it.get('purchase_level') or ''} | 建议 {it.get('suggested_qty', '—')}"
            )
        return lines
    if tool == "risks":
        lines = [f"风险日期 {d.get('date') or '—'}"]
        for key, label in (("stockout", "断货"), ("overstock", "积压"), ("profit", "负利润")):
            arr = d.get(key) or []
            lines.append(f"{label}风险 {len(arr)} 条")
            for it in arr[:3]:
                lines.append(f"  {it.get('asin')}：{it.get('reason') or ''}")
        return lines
    if tool == "task_hall_jobs":
        items = _list_items(d)
        status_counts: dict[str, int] = {}
        kind_counts: dict[str, int] = {}
        for it in items:
            status = str(it.get("status_label") or it.get("status") or "未知")
            kind = str(it.get("type_label") or it.get("kind") or "未知")
            status_counts[status] = status_counts.get(status, 0) + 1
            kind_counts[kind] = kind_counts.get(kind, 0) + 1
        lines = [
            f"任务共 {len(items)} 个",
            "状态：" + "，".join(f"{k} {v}" for k, v in status_counts.items()),
            "类型：" + "，".join(f"{k} {v}" for k, v in kind_counts.items()),
        ]
        for it in items[:8]:
            lines.append(
                f"{it.get('job_id')} | {it.get('type_label') or it.get('kind') or '—'} | "
                f"{it.get('status_label') or it.get('status') or '—'} | "
                f"{it.get('operator') or '—'} | {it.get('created_at') or ''}"
            )
        return lines
    if tool == "task_detail":
        return [
            f"任务 {d.get('job_id') or '—'}",
            f"状态 {d.get('status_label') or d.get('status') or '—'}；"
            f"进度 {json.dumps(d.get('progress'), ensure_ascii=False)[:200] if d.get('progress') else '—'}",
            f"结果 {json.dumps(d.get('result'), ensure_ascii=False)[:300] if d.get('result') else '—'}",
            f"错误 {d.get('error') or '—'}",
        ]
    if tool in ("task_hall_multi_latest", "task_hall_single"):
        items = _list_items(d)
        lines = [f"任务 {len(items)} 个"]
        for it in items[:8]:
            lines.append(
                f"{it.get('job_id') or it.get('id') or '—'} | "
                f"{it.get('status_label') or it.get('status') or '—'} | "
                f"{it.get('created_at') or ''}"
            )
        return lines
    if tool == "run_summary":
        skipped = d.get("skipped_by_gate") or {}
        lines = [
            f"计算日期 {d.get('date') or '—'}",
            f"启用产品 {d.get('enabled_products', '—')}；到期 {d.get('due', '—')}；"
            f"实际计算 {d.get('computed', '—')}",
            f"跳过统计 {json.dumps(skipped, ensure_ascii=False)[:300]}",
        ]
        for note in (d.get("notes") or [])[:4]:
            lines.append(f"说明：{note}")
        return lines
    if tool == "cost_table":
        ch = d.get("channels") or {}
        lines = [
            "口径：按当前成本/售价计算的三渠道单件模拟利润，不是实际经营毛利率",
            f"成本表 ASIN {d.get('asin') or '—'}；售价 {_num(d.get('price'))}；"
            f"可盈利渠道 {', '.join(d.get('profitable_modes') or []) or '—'}",
        ]
        for key, label in (("sea", "海运"), ("air", "空派"), ("express", "快递")):
            c = ch.get(key) or {}
            lines.append(
                f"{label}：单件利润 {_num(c.get('profit'))}，毛利率 {_pct(c.get('margin'))}，"
                f"{'盈利' if c.get('profitable') else '不盈利'}"
            )
        if d.get("conclusion"):
            lines.append(f"结论：{d['conclusion']}")
        return lines
    if tool == "calc_history":
        arr = _list_items(data)
        lines = [f"历史计算结果 {len(arr)} 条（展示最近 8 条）"]
        for it in arr[-8:]:
            lines.append(
                f"{it.get('calc_date')}：{it.get('purchase_level') or '—'}，"
                f"建议 {it.get('suggested_qty', '—')}，库存 {it.get('inventory_days', '—')} 天"
            )
        return lines
    if tool == "ai_latest":
        return [
            f"状态 {d.get('status') or '—'}",
            f"结论 {d.get('conclusion') or '—'}",
            f"理由 {d.get('reason') or '—'}",
        ]
    if tool == "sync_freshness":
        stale = d.get("stale_tables") or []
        return [
            f"整体健康：{'是' if d.get('healthy') else '否'}；过期表 {len(stale)} 张",
            *(f"过期 {s}" if isinstance(s, str) else f"过期 {s.get('table') or s}" for s in stale[:6]),
        ]
    if tool == "data_gate":
        return [
            f"门禁 {'通过' if d.get('ok') else '未通过'}",
            f"说明 {d.get('message') or d.get('reason') or d.get('detail') or '—'}",
        ]
    if tool == "sales":
        arr = _list_items(data)
        total = sum(int(it.get("sales_qty") or 0) for it in arr)
        dates = [it.get("date") for it in arr if it.get("date")]
        span = f"{min(dates)} 至 {max(dates)}" if dates else "—"
        return [f"共 {len(arr)} 天，合计销量 {total}，覆盖 {span}"]
    if tool == "product_search":
        items = _list_items(data)
        lines = [f"匹配 {d.get('total', len(items))} 个产品"]
        for it in items[:8]:
            lines.append(
                f"{it.get('asin')}《{it.get('product_name') or ''}》 "
                f"{it.get('primary_operator') or it.get('operator') or ''} | "
                f"{it.get('product_level') or ''} | {it.get('life_cycle') or ''}"
            )
        return lines
    if tool == "category_leadtimes":
        arr = _list_items(data)
        lines = [f"分类工期 {len(arr)} 条"]
        for it in arr[:8]:
            lines.append(
                f"{it.get('level1_category') or ''}/{it.get('level2_category') or ''}："
                f"{it.get('lead_time_min', '—')}~{it.get('lead_time_max', '—')} 天"
            )
        return lines
    if tool == "festival_calendar":
        arr = _list_items(data)
        lines = [f"节日日历 {len(arr)} 条"]
        for it in arr[:8]:
            lines.append(
                f"{it.get('festival') or ''}：{it.get('festival_date') or ''}，"
                f"热卖 {it.get('hot_start_month', '—')}~{it.get('hot_end_month', '—')} 月"
            )
        return lines
    return [str(data)[:300]]


def format_summary(results: list[dict], errors: list[str]) -> str:
    if not results and not errors:
        return ""
    lines = ["【自动补货决策系统（只读查询）】"]
    for r in results:
        lines.append(f"· {TOOLS[r['tool']]['label']}")
        for line in _summary_lines(r["tool"], r["data"]):
            lines.append(f"  {line}")
    if errors:
        lines.append("【查询失败】")
        for err in errors:
            lines.append(f"  - {err}")
    return "\n".join(lines)


SYSTEM_OVERVIEW_TEXT = """【自动补货决策系统】
可以查询以下内容：
- 补货建议：某个 ASIN 要不要补货、建议数量、库存天数、评分和原因
- 采购概览：哪些产品立即采购/观察/暂停
- 今日采购日报：整体采购结论、断货、积压和重点提醒
- 库存健康：危险/偏低/健康/过量分层
- 采购风险：断货、积压、负利润风险
- 产品档案与每日销量
- 三渠道成本、历史补货结论、AI 采购评估
- 任务大厅与任务详情：任务数、状态、完成/失败情况
- 计算漏斗：到期、实际计算、各闸门跳过数量
- 数据新鲜度、数据门禁、分类工期、节日日历

请告诉我想看哪一项，例如：
「今天的采购日报」「任务大厅现在有多少任务」「B0FH2HJBYQ 要不要补货」。
"""


def system_overview() -> str:
    return SYSTEM_OVERVIEW_TEXT


def build_display(results: list[dict], errors: list[str]) -> list[dict]:
    display = []
    for r in results:
        display.append({
            "tool": r["tool"],
            "title": TOOLS[r["tool"]]["label"],
            "lines": _summary_lines(r["tool"], r["data"])[:12],
        })
    if errors:
        display.append({
            "tool": "error",
            "title": "查询失败",
            "lines": errors[:5],
        })
    return display
