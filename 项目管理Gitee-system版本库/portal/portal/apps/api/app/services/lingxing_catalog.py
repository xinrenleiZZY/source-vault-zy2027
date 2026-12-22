"""
领星API服务站接口目录：分类、检索、帮助、通用调用。

服务站的 /api/api-lib/list 返回 36 个接口（web + MCP），每个接口包含
name/url/method/params/description/kind。小汇用它来：
  1. 回答"领星有哪些 XX 接口 / 某接口怎么传参"
  2. 按接口名 + 透传参数调用（服务站自动合并默认参数与鉴权头）
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import time
from datetime import date, timedelta
from typing import Optional

from redis import Redis

from app.services import analysis_api, lingxing_proxy, llm

YING_CACHE_TTL = float(os.getenv("LINGXING_CATALOG_TTL", "600"))

CATEGORIES: list[tuple[str, tuple[str, ...]]] = [
    ("广告与市场", ("广告", "关键词", "市场", "sif", "ads", "campaign", "keyword", "market")),
    ("销售与利润", ("销售", "利润", "毛利", "表现", "sales", "profit", "gross", "performance")),
    ("库存与补货", ("库存", "补货", "fba", "仓储", "inventory", "storage", "replenish")),
    ("采购与订单", ("采购", "订单", "purchase", "order")),
    ("商品与Listing", ("商品", "产品", "刊登", "upc", "标签", "listing", "product", "publish", "tag")),
    ("店铺与系统", ("店铺", "账号", "store", "sid")),
]

_CATALOG: Optional[list[dict]] = None
_CATALOG_AT = 0.0
_CATALOG_REDIS_KEY = "portal:lingxing:catalog:v2"


def _redis_client() -> Redis | None:
    try:
        return Redis.from_url(
            os.getenv("REDIS_URL", "redis://redis:6379/0"),
            decode_responses=True,
        )
    except Exception:
        return None


def infer_category(api: dict) -> str:
    """名称优先分类，描述只做兜底，避免「自动补货-」前缀把所有接口带偏。"""
    name = str(api.get("name") or "").lower()
    name_rules = (
        ("采购与订单", ("采购",)),
        ("库存与补货", ("库存", "补货", "fba", "仓储")),
        ("广告与市场", ("广告", "关键词", "sif", "市场")),
        ("销售与利润", ("利润", "毛利", "销售", "表现", "订单利润")),
        ("商品与Listing", ("商品", "产品", "刊登", "upc", "标签", "listing", "showonline")),
        ("店铺与系统", ("店铺", "账号", "store", "sid")),
    )
    for category, keywords in name_rules:
        if any(k in name for k in keywords):
            return category

    text = " ".join(
        str(api.get(k) or "")
        for k in ("description", "url")
    ).lower()
    for name, keywords in CATEGORIES:
        if any(k in text for k in keywords):
            return name
    return "其他"


def normalize_api(api: dict) -> dict:
    params = api.get("params") if isinstance(api.get("params"), dict) else {}
    return {
        "id": api.get("id"),
        "name": api.get("name") or "",
        "url": api.get("url") or "",
        "method": (api.get("method") or "POST").upper(),
        "kind": (api.get("kind") or "web").lower(),
        "description": (api.get("description") or "").strip(),
        "params": params,
        "category": infer_category(api),
    }


def load_catalog(force: bool = False) -> list[dict]:
    global _CATALOG, _CATALOG_AT
    if not force:
        client = _redis_client()
        if client is not None:
            try:
                raw = client.get(_CATALOG_REDIS_KEY)
                if raw:
                    catalog = json.loads(raw)
                    if isinstance(catalog, list):
                        _CATALOG = catalog
                        _CATALOG_AT = time.monotonic()
                        return catalog
            except Exception:
                pass
    if not force and _CATALOG is not None and time.monotonic() - _CATALOG_AT < YING_CACHE_TTL:
        return _CATALOG
    raw = lingxing_proxy.list_api_catalog(force=force)
    _CATALOG = [normalize_api(a) for a in raw]
    _CATALOG_AT = time.monotonic()
    client = _redis_client()
    if client is not None:
        try:
            client.set(
                _CATALOG_REDIS_KEY,
                json.dumps(_CATALOG, ensure_ascii=False, separators=(",", ":")),
                ex=max(1, int(YING_CACHE_TTL)),
            )
        except Exception:
            pass
    return _CATALOG


def grouped_catalog() -> list[dict]:
    groups: dict[str, list[dict]] = {}
    for api in load_catalog():
        groups.setdefault(api["category"], []).append(api)
    order = [name for name, _ in CATEGORIES] + ["其他"]
    return [
        {"name": name, "items": groups[name]}
        for name in order if groups.get(name)
    ]


def groups_summary(groups: list[dict]) -> str:
    lines = [f"【领星接口分类】共 {len(load_catalog())} 个接口，{len(groups)} 个分类："]
    for g in groups:
        names = "、".join(a["name"] for a in g["items"][:8])
        lines.append(f"- {g['name']}（{len(g['items'])} 个）：{names}")
    return "\n".join(lines)


def build_groups_display(groups: list[dict]) -> dict:
    lines = []
    for g in groups:
        lines.append(f"{g['name']}（{len(g['items'])} 个）")
        lines.append("  " + "、".join(a["name"] for a in g["items"][:10]))
    return {"tool": "catalog_groups", "title": "领星接口分类", "lines": lines}


def _tokens(text: str) -> list[str]:
    q = (text or "").lower()
    words = [w for w in q.replace("，", " ").replace(",", " ").split() if len(w) >= 2]
    # 中文双字/三字补充，方便「FBA库存接口」这类短语
    chinese = "".join(ch for ch in q if "\u4e00" <= ch <= "\u9fff")
    for i in range(len(chinese) - 1):
        words.append(chinese[i:i + 2])
    for i in range(len(chinese) - 2):
        words.append(chinese[i:i + 3])
    return list(dict.fromkeys(words))[:60]


def search(query: str, category: Optional[str] = None, limit: int = 10) -> list[dict]:
    items = load_catalog()
    if category:
        items = [a for a in items if a["category"] == category]
    toks = _tokens(query)
    scored: list[tuple[int, dict]] = []
    for api in items:
        name = api["name"].lower()
        desc = api["description"].lower()
        url = api["url"].lower()
        score = 0
        if query and query.lower() in name:
            score += 12
        for t in toks:
            if t in name:
                score += 3
            if t in desc:
                score += 1
            if t in url:
                score += 1
            if t in " ".join(api["params"].keys()).lower():
                score += 1
        if score > 0:
            scored.append((score, api))
    scored.sort(key=lambda x: (-x[0], x[1]["name"]))
    return [a for _, a in scored[:limit]]


def find_api(name: str) -> Optional[dict]:
    for api in load_catalog():
        if api["name"] == name or api.get("id") == name:
            return api
    # 宽松匹配（LLM 可能只返回短名）
    for api in load_catalog():
        if name and (name.lower() in api["name"].lower() or api["name"].lower() in name.lower()):
            return api
    return None


def looks_like_api_query(text: str) -> bool:
    q = (text or "").lower()
    if any(w in q for w in ("接口", "api", "参数", "传参")):
        return True
    return bool(re.search(
        r"\b(?:get|query|ad_campaign|market_get|ops_get|purchase|storage|showonline)"
        r"[a-z0-9_]{3,}\b",
        q,
    ))


def detect_explicit_api(text: str) -> Optional[dict]:
    """用户直接点名接口名/工具名时精确识别（如 get_fba_stock_list、采购单看板）。"""
    q = (text or "").lower()
    best: Optional[dict] = None
    best_len = 0
    for api in load_catalog():
        name = api["name"]
        candidates = [name, name.split("（")[0], api.get("id") or ""]
        for cand in candidates:
            c = (cand or "").strip().lower()
            if len(c) >= 4 and c in q and len(c) > best_len:
                best = api
                best_len = len(c)
    if best:
        return best
    tokens = re.findall(r"[a-z][a-z0-9_]{4,}", q)
    for api in load_catalog():
        hay = (api["name"] + " " + (api.get("id") or "")).lower()
        if any(tok in hay for tok in tokens):
            return api
    return None


def is_help_query(text: str) -> bool:
    q = (text or "").strip()
    if not q:
        return False
    api_words = ("接口", "api", "参数", "怎么调用", "怎么传参", "怎么用", "文档", "支持哪些", "有哪些")
    if not any(w in q.lower() for w in api_words):
        return False
    help_words = ("怎么", "如何", "参数", "文档", "有哪些", "支持哪些", "用法", "说明", "帮助", "是什么")
    if any(w in q for w in help_words):
        return True
    exec_words = ("用接口", "调用接口", "用领星接口", "api查", "透传")
    if any(w in q.lower() for w in exec_words):
        return False
    return "接口" in q or "api" in q.lower()


def _type_name(value) -> str:
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, list):
        return "array"
    if isinstance(value, dict):
        return "object"
    if isinstance(value, (int, float)):
        return "number"
    return "string"


def _short(value, limit: int = 60) -> str:
    if isinstance(value, str):
        text = json.dumps(value, ensure_ascii=False)
    elif isinstance(value, (dict, list)):
        text = json.dumps(value, ensure_ascii=False)
    else:
        text = str(value)
    return text if len(text) <= limit else text[:limit] + "…"


def _clean_query(text: str) -> str:
    q = text or ""
    for word in ("怎么传参", "怎么用", "怎么调用", "如何调用", "如何使用",
                 "传参", "参数", "用法", "使用", "调用", "接口", "说明", "一下",
                 "请问", "请", "帮我", "怎么", "如何"):
        q = q.replace(word, " ")
    return re.sub(r"\s+", " ", q).strip()


def usage_params(api: dict) -> dict:
    """生成一份可直接用的参数示例（日期按最近 7 天，分页缩到 20）。"""
    params = json.loads(json.dumps(api.get("params") or {}))
    today = date.today()
    start = (today - timedelta(days=6)).isoformat()
    end = today.isoformat()
    for sk, ek in (("start_date", "end_date"), ("startDate", "endDate"),
                   ("start_time", "end_time")):
        if sk in params and ek in params:
            params[sk] = start
            params[ek] = end
    if "offset" in params:
        params["offset"] = 0
    if "length" in params:
        params["length"] = 20
    return params


def param_notes(api: dict) -> list[str]:
    keys = list((api.get("params") or {}).keys())
    clauses = re.split(r"[；;。]", api.get("description") or "")
    return [
        c.strip() for c in clauses
        if c.strip() and any(k in c for k in keys)
    ][:10]


def api_help_text(api: dict, include_all_params: bool = True) -> list[str]:
    lines = [
        f"【{api['name']}】分类：{api['category']}",
        f"接口：{api['method']} {api['url']}（{api['kind']}）",
    ]
    if api.get("description"):
        lines.append(f"说明：{api['description']}")
    notes = param_notes(api)
    if notes:
        lines.append("参数说明：")
        for note in notes:
            lines.append(f"  · {note}")
    params = list(api.get("params", {}).items())
    if params:
        lines.append("参数模板（名称 = 默认值，类型）：")
        for key, value in (params if include_all_params else params[:12]):
            lines.append(f"  - {key} = {_short(value)}（{_type_name(value)}）")
        if not include_all_params and len(params) > 12:
            lines.append(f"  … 其余 {len(params) - 12} 个参数略")
    else:
        lines.append("参数：无（可直接调用，或按业务需要透传）")
    if api.get("kind") == "mcp":
        lines.append(
            "MCP 说明：领星 MCP 通过网关 action(toolId, params) 调用；"
            "需要接口库中配置有效的 MCP Key。"
        )
    example = usage_params(api)
    lines.append(
        "调用示例（小汇）：用接口「"
        + api["name"]
        + "」，参数 "
        + json.dumps(example, ensure_ascii=False)
    )
    lines.append("调用方式：用接口名 + params 透传；鉴权头由服务站自动注入，无需填写。")
    return lines


def help_summary(items: list[dict], query: str) -> str:
    if not items:
        return f"【领星接口目录】没有找到与「{query}」匹配的接口。"
    lines = [f"【领星接口目录】匹配 {len(items)} 个接口："]
    for api in items[:5]:
        lines.append(
            f"- [{api['category']}] {api['name']}（{api['method']}，{api['kind']}）："
            f"{api['description'][:90]}"
        )
        if api["params"]:
            keys = ", ".join(list(api["params"].keys())[:8])
            lines.append(f"  主要参数：{keys}")
    return "\n".join(lines)


def build_help_display(items: list[dict], query: str) -> dict:
    lines: list[str] = []
    for api in items[:5]:
        lines.append(f"[{api['category']}] {api['name']}（{api['method']}/{api['kind']}）")
        lines.append(f"  {api['description'][:120]}")
        if api["params"]:
            lines.append("  参数：" + ", ".join(list(api["params"].keys())[:10]))
    return {"tool": "catalog_help", "title": "领星接口目录", "lines": lines}


def build_detail_display(api: dict) -> dict:
    return {
        "tool": "catalog_detail",
        "title": f"领星接口 · {api['name']}",
        "lines": api_help_text(api)[:32],
    }


def _fill_params(api: dict, query: str) -> dict:
    """按常见字段自动填充，未识别的保留默认模板。"""
    params = dict(api.get("params") or {})
    asins = analysis_api.extract_asins(query)
    if asins:
        for key in ("searchValue", "search_value", "asins", "asin"):
            if key in params:
                params[key] = asins if key in ("searchValue", "asins") else asins[0]
                break
    start, end, default = analysis_api.parse_period(query)
    if not default:
        for sk, ek in (("startDate", "endDate"), ("start_date", "end_date"),
                       ("start_time", "end_time")):
            if sk in params:
                params[sk] = start.isoformat()
            if ek in params:
                params[ek] = end.isoformat()
    return params


_RULES = (
    ("fba库存", "get_fba_stock_list"),
    ("补货建议", "query_fba_valid_list"),
    ("广告活动", "ad_campaign_report"),
    ("广告商品", "ad_campaign_product_report"),
    ("关键词排名", "query_erp_keyword_ranking_asin"),
    ("店铺列表", "get_my_sids"),
    ("在线商品", "showOnline"),
    ("upc", "UPC列表"),
    ("产品表现", "query_product_performance_asin_lists"),
    ("市场画像", "market_get_asin_profile"),
    ("订单利润", "query_order_profit_list"),
    ("毛利报表", "query_order_profit_list_gross_profit"),
)


async def _llm_pick(query: str, candidates: list[dict]) -> Optional[dict]:
    lines = []
    for api in candidates:
        keys = ", ".join(list(api["params"].keys())[:20]) or "无"
        lines.append(f"- {api['name']} [{api['category']}] {api['description'][:90]} | 参数: {keys}")
    prompt = (
        "从候选领星接口中选择一个最适合回答用户问题的接口，并填写参数。\n"
        "只输出 JSON：{\"api_name\":\"接口名\",\"params\":{...},\"reason\":\"...\"}\n"
        "规则：只能选候选接口；参数键必须来自该接口的参数模板；日期 YYYY-MM-DD；"
        "ASIN 原样保留；没有合适接口时 api_name 返回空字符串。\n\n"
        "候选：\n" + "\n".join(lines) + f"\n\n用户问题：{query}\nJSON："
    )
    try:
        raw = await llm.chat(
            [{"role": "user", "content": prompt}],
            temperature=0.0,
            max_tokens=400,
            json_mode=True,
            timeout=25,
        )
        data = llm._parse_json_object(raw)
    except Exception as e:
        print(f"[lx-catalog] select error: {e}")
        return None
    return data


async def plan(query: str) -> Optional[dict]:
    """返回 {mode: help|call, ...}；无接口意图时返回 None。"""
    q = (query or "").strip()
    if not q:
        return None
    if is_help_query(q):
        if any(k in q for k in ("分类", "哪几类", "类别", "各类")):
            return {"mode": "groups", "groups": grouped_catalog(), "query": q}
        if any(k in q for k in ("怎么", "如何", "传参", "参数", "用法", "使用", "调用", "说明")):
            cleaned = _clean_query(q)
            api = find_api(cleaned) if cleaned else None
            if api is None:
                hits = search(cleaned or q, limit=1)
                api = hits[0] if hits else None
            if api is not None:
                return {
                    "mode": "detail",
                    "api": api,
                    "items": search(cleaned or q, limit=4),
                    "query": q,
                }
        category = next((name for name, _ in CATEGORIES if name in q), None)
        items = search(q, category=category, limit=8)
        return {"mode": "help", "items": items, "query": q}

    explicit = any(w in q.lower() for w in ("用接口", "调用接口", "领星接口", "api查", "透传"))
    if not explicit:
        return None

    api = None
    for keyword, name in _RULES:
        if keyword in q.lower():
            api = find_api(name)
            if api:
                break
    candidates = search(q, limit=10)
    if api is None and candidates:
        picked = await _llm_pick(q, candidates)
        if picked and picked.get("api_name"):
            api = find_api(str(picked["api_name"]))
            params = picked.get("params") if isinstance(picked.get("params"), dict) else {}
            if api:
                merged = _fill_params(api, q)
                merged.update({k: v for k, v in params.items() if k in api["params"]})
                return {"mode": "call", "api": api, "params": merged, "query": q}
    if api is None:
        return {"mode": "help", "items": candidates, "query": q}
    return {"mode": "call", "api": api, "params": _fill_params(api, q), "query": q}


def _rows(data) -> list[dict]:
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        for key in ("list", "items", "records", "rows", "data"):
            if isinstance(data.get(key), list):
                return data[key]
    return []


def summarize_call(api: dict, result: dict) -> str:
    data = result.get("data")
    rows = _rows(data)
    lines = [f"【领星接口 · {api['name']}】"]
    if isinstance(data, dict):
        scalar = [f"{k}: {_short(v, 80)}" for k, v in data.items()
                  if not isinstance(v, (dict, list))][:6]
        lines.extend(scalar)
    if rows:
        lines.append(f"返回 {result.get('total', len(rows))} 条（展示前 {min(len(rows), 6)} 条）")
        for row in rows[:6]:
            parts = [f"{k}={_short(v, 40)}" for k, v in row.items()
                     if not isinstance(v, (dict, list))][:6]
            lines.append("  " + " | ".join(parts))
    elif data is not None and not isinstance(data, (dict, list)):
        lines.append(str(data)[:200])
    if result.get("message") and result.get("message") != "success":
        lines.append(f"提示：{result['message']}")
    return "\n".join(lines)


def build_call_display(api: dict, result: dict) -> dict:
    text = summarize_call(api, result)
    return {
        "tool": "catalog_call",
        "title": f"领星接口 · {api['name']}",
        "lines": text.splitlines()[1:11],
    }


async def execute(plan_data: dict) -> tuple[Optional[dict], Optional[dict], Optional[str]]:
    """执行 call 计划，返回 (api, result, error)。"""
    api = plan_data.get("api")
    if not api:
        return None, None, "未找到匹配接口"
    try:
        result = await lingxing_proxy.call_named_api(
            api_name=api["name"], params=plan_data.get("params") or {}
        )
    except Exception as e:
        return api, None, f"{api['name']}：{e}"
    if not result.get("success"):
        msg = str(result.get("message") or result.get("error") or "")
        if "MCP Key" in msg or "MCP Key无效" in msg:
            msg = "MCP Key 已失效，请到 MCP 服务管理页重新生成 Key 并更新接口库"
        return api, result, f"{api['name']}：{msg}"
    return api, result, None
