"""
小汇智能搜索 — 聚合搜索所有数据源

两条链路：
  GET  /search            纯检索（AI 问答关闭时用）
  GET  /search/llm        意图判定 + 检索 + DeepSeek 回答（一次性返回）
  POST /search/llm/stream 同上，但以 NDJSON 事件流逐字返回，支持多轮追问

检索支持分词搜索：将长查询拆分为多个关键词，多关键词 OR 匹配，按命中数排序；
结果按「用户 + 关键词集合」做 60s Redis 缓存，重复/连续请求不再重复扫库。
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import os
import re
import sqlite3
import time
import traceback
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import AsyncIterator, Optional

import asyncpg
from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.app import App
from app.models.vm import VirtualMachine
from app.models.user import User
from app.security import get_current_user
from app.iam.dependencies import require_permission
from app.services import (
    agent,
    analysis_api,
    capabilities as capability_catalog,
    conversation_history,
    feishu_knowledge,
    lingxing_catalog,
    lingxing_proxy,
    llm,
    monitor_apis,
    object_storage,
    profit_summary,
    request_context,
    row_filter,
    xiaohui_usage,
    yy021_api,
)
from app.services.resource_grants import current_tenant_id, visible_resource_ids
from app.services.cache import get_json, set_json

router = APIRouter(
    prefix="/search",
    tags=["search"],
    dependencies=[Depends(require_permission("portal:search:read"))],
)

_REPLENISH_DECISION_RE = re.compile(
    r"(?:要不要|需不需要|是否需要|该不该|是否要|需要补货|补货吗|补多少|补货建议)"
)

# 外部 SQLite 数据库路径配置（容器内路径，通过 docker-compose volumes 挂载）
EXTERNAL_DBS = [
    {
        "name": "领星智库",
        "path": r"/data/2026ZZY/领星智库/db/lingxing.db",
        "table": "lx_all_data",
        "search_cols": ["data"],
    },
    {
        "name": "领星API服务站",
        "path": r"/data/2026ZZY/领星API服务站/proxy_service/data/lx_data.db",
        "table": "lx_data_90136117059997696",
        "search_cols": ["api_url", "data"],
    },
]

# 外部 PostgreSQL 数据库配置
PG_DBS = [
    {
        "name": "Amazon Scraper",
        "dsn": "postgresql://admin:123456@host.docker.internal:5200/amazon_scraper",
    },
    {
        "name": "Amazon Image",
        "dsn": "postgresql://admin:123456@host.docker.internal:5400/amazon_image",
    },
    {
        # 模型健康监控中心（MHC）：模型用量与成本明细库
        # usage_entries 有 79 万行 / 641MB，不参与 LIKE 关键词扫描；
        # 只扫以下小表（机器清单、价格、余额、按日成本、Key 归属）。
        "name": "模型健康监控中心",
        "dsn": "postgresql://mhc:mhc2026@192.168.0.193:7602/mhc_monitor",
        "tables": [
            "usage_machines",
            "model_prices",
            "deepseek_balances",
            "deepseek_costs",
            "deepseek_key_owners",
        ],
    },
]

# 中文停用词（2字及常见无意义组合）
_STOP_WORDS = {
    "的", "了", "在", "是", "我", "有", "个", "这", "那", "和", "与", "或",
    "多少", "有没有", "是不是", "可以", "能", "什么", "怎么", "哪些", "哪个",
    "请", "帮", "给", "看", "查", "找", "搜索", "查找", "搜",
    "你", "他", "她", "它", "我们", "你们",
    "有多", "少个", "名前", "前有", "有多", "少个",
    "多少个", "有多少", "有多少个",
    "是不是", "有没有", "能不能", "可不可",
    "里面", "外面", "上面", "下面", "前面", "后面",
    "一些", "几个", "多少", "如何", "为何", "因为", "所以",
    "不过", "但是", "然而", "虽然", "即使",
    "这个", "那个", "这些", "那些",
    "告诉", "知道", "请问", "麻烦",
}


def tokenize(query: str) -> list[str]:
    """将搜索词分词，提取有意义的关键词。

    策略：
    1. 提取英文词（>=2字符）
    2. 提取数字（>=2位）
    3. 中文：连续段做 2~4 字滑窗，过滤停用词
    4. 如果整个查询很短（<=3字），直接整句作为一个 token
    """
    query = query.strip()
    if not query:
        return []

    # 短查询直接返回
    if len(query) <= 3:
        return [query]

    tokens: set[str] = set()

    # 1. 英文词（含数字后缀，如 ASIN2、B0CXYZ）
    for m in re.finditer(r"[a-zA-Z][a-zA-Z0-9_-]{1,}", query):
        tokens.add(m.group().lower())

    # 2. 纯数字（>=2位才有意义）
    for m in re.finditer(r"\d{2,}", query):
        tokens.add(m.group())

    # 3. 中文连续段 → 2字 + 3字滑窗
    for m in re.finditer(r"[\u4e00-\u9fff]+", query):
        seg = m.group()
        if len(seg) >= 2:
            # 完整段（2~4字直接用）
            if len(seg) <= 4 and seg not in _STOP_WORDS:
                tokens.add(seg)
            # 2字滑窗
            for i in range(len(seg) - 1):
                pair = seg[i : i + 2]
                if pair not in _STOP_WORDS:
                    tokens.add(pair)
            # 3字滑窗
            for i in range(len(seg) - 2):
                tri = seg[i : i + 3]
                if tri not in _STOP_WORDS:
                    tokens.add(tri)

    # 过滤：去掉长度 < 2 且非数字的
    tokens = {t for t in tokens if len(t) >= 2}
    result = sorted(tokens, key=lambda t: (-len(t), t))

    # 如果分词结果为空（全是停用词），回退到原查询
    if not result:
        return [query]

    return result


def _match_score(text: str, tokens: list[str]) -> int:
    """计算 text 命中多少个 token，返回命中数"""
    text_lower = text.lower()
    return sum(1 for t in tokens if t.lower() in text_lower)


# ---------------------------------------------------------------------------
# 检索结果缓存（Redis TTL 缓存）
#   目的：前端「先出结果、再出 AI 回答」是两次请求，关键词集合可能不同，
#        这里按 (用户, 角色, 关键词集合, 是否含大表) 缓存，避免重复扫库。
#   注意：key 里必须带用户与角色指纹，否则会串权限。
# ---------------------------------------------------------------------------
_RESULT_CACHE_TTL = 60


def _cache_key(user: User, tokens: list[str], include_pg: bool) -> str:
    roles = ",".join(
        sorted(str(value) for value in (getattr(user, "iam_role_ids", ()) or ()))
    )
    raw = "|".join(
        (
            str(user.id),
            str(int(getattr(user, "iam_tenant_id", 0) or 0)),
            roles,
            "1" if include_pg else "0",
            ",".join(sorted(t.lower() for t in tokens)),
        )
    )
    return f"portal:search:v2:{hashlib.sha256(raw.encode('utf-8')).hexdigest()}"


async def _cache_get(key: str) -> Optional[dict[str, list[dict]]]:
    value = await get_json(key)
    return value if isinstance(value, dict) else None


async def _cache_put(key: str, payload: dict[str, list[dict]]) -> None:
    await set_json(key, payload, _RESULT_CACHE_TTL)


async def _do_search(
    tokens: list[str],
    db: AsyncSession,
    current_user: User,
    include_pg: bool = True,
) -> dict[str, list[dict]]:
    """核心搜索逻辑：用 tokens 搜索所有数据源

    include_pg=False 时跳过外部 PostgreSQL 大表扫描（通用问题用不上，
    省掉 2~5s 的等待与数据库压力）。
    """
    cache_key = _cache_key(current_user, tokens, include_pg)
    cached = await _cache_get(cache_key)
    if cached is not None:
        return cached

    results: dict[str, list[dict]] = {
        "apps": [],
        "vms": [],
        "external": [],
    }

    tenant_id = current_tenant_id(current_user)
    visible_app_ids = await visible_resource_ids(db, current_user, "app")
    visible_vm_ids = await visible_resource_ids(db, current_user, "vm")

    # 1. 门户应用
    stmt = select(App).where(
        App.tenant_id == tenant_id,
        App.enabled.is_(True),
        App.id.in_(visible_app_ids) if visible_app_ids else False,
    )
    apps = list((await db.execute(stmt)).scalars().unique().all())
    for app in apps:
        text = f"{app.name} {app.description or ''} {app.category or ''} {app.url}"
        score = _match_score(text, tokens)
        if score > 0:
            results["apps"].append({
                "id": app.id, "name": app.name, "url": app.url,
                "icon": app.icon, "description": app.description,
                "category": app.category, "type": "app", "match_score": score,
            })

    # 2. 虚拟机
    stmt = select(VirtualMachine).where(
        VirtualMachine.enabled.is_(True),
        (
            VirtualMachine.id.in_(visible_vm_ids)
            if visible_vm_ids
            else False
        ),
    )
    vms = list((await db.execute(stmt)).scalars().unique().all())
    for vm in vms:
        text = f"{vm.name} {vm.ip} {vm.description or ''}"
        score = _match_score(text, tokens)
        if score > 0:
            results["vms"].append({
                "id": vm.id, "name": vm.name, "ip": vm.ip, "port": vm.port,
                "username": vm.username,
                "password_configured": bool(vm.password_cipher or vm.password),
                "description": vm.description, "type": "vm", "match_score": score,
            })

    # 3. SQLite 外部数据库
    for ext_db in EXTERNAL_DBS:
        db_path = ext_db["path"]
        if not os.path.exists(db_path):
            continue
        try:
            conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
            conn.row_factory = sqlite3.Row
            table = ext_db["table"]
            search_cols = ext_db["search_cols"]
            conditions = []
            params = []
            for col in search_cols:
                for tok in tokens:
                    conditions.append(f"{col} LIKE ?")
                    params.append(f"%{tok}%")
            where = " OR ".join(conditions)
            rows = conn.execute(f"SELECT * FROM [{table}] WHERE {where} LIMIT 10", params).fetchall()
            for row in rows:
                item = dict(row)
                row_text = " ".join(str(v) for v in item.values())
                score = _match_score(row_text, tokens)
                if "data" in item and isinstance(item["data"], str):
                    try:
                        parsed = json.loads(item["data"])
                        item["data_preview"] = json.dumps(parsed, ensure_ascii=False)[:300]
                    except Exception:
                        item["data_preview"] = item["data"][:300]
                item["source"] = ext_db["name"]
                item["type"] = "external"
                item["match_score"] = score
                results["external"].append(item)
            conn.close()
        except Exception:
            pass

    # 4. PostgreSQL 外部数据库（并发 + 单表超时 + 大表采样）
    async def search_pg(pg_db: dict) -> list[dict]:
        items: list[dict] = []
        try:
            conn = await asyncpg.connect(pg_db["dsn"], timeout=5)
            await conn.execute("SET statement_timeout = '2s'")
            tables = await conn.fetch(
                "SELECT c.relname AS table_name, c.reltuples::bigint AS est_rows "
                "FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
                "WHERE n.nspname = 'public' AND c.relkind = 'r' ORDER BY c.relname"
            )
            # 可按数据源白名单限制扫描的表（例如 MHC 的 usage_entries 太大，不参与）
            allowed_tables = set(pg_db.get("tables") or [])
            for t in tables:
                tname = t["table_name"]
                if allowed_tables and tname not in allowed_tables:
                    continue
                est_rows = t["est_rows"] or 0
                try:
                    cols = await conn.fetch(
                        "SELECT column_name FROM information_schema.columns "
                        "WHERE table_name=$1 AND data_type IN ('text','varchar','character varying','jsonb')",
                        tname,
                    )
                    text_cols = [c["column_name"] for c in cols]
                    if not text_cols:
                        continue
                    conditions = []
                    params_list = []
                    pi = 1
                    for col in text_cols:
                        for tok in tokens:
                            conditions.append(f'"{col}"::text ILIKE ${pi}')
                            params_list.append(f"%{tok}%")
                            pi += 1
                    where = " OR ".join(conditions)
                    if est_rows > 100_000:
                        sql = f'SELECT * FROM (SELECT * FROM "{tname}" LIMIT 10000) sub WHERE {where} LIMIT 5'
                    else:
                        sql = f'SELECT * FROM "{tname}" WHERE {where} LIMIT 5'
                    rows = await conn.fetch(sql, *params_list)
                    for row in rows:
                        item = dict(row)
                        for k, v in item.items():
                            if hasattr(v, "isoformat"):
                                item[k] = v.isoformat()
                            elif isinstance(v, bytes):
                                item[k] = f"<binary:{len(v)}bytes>"
                        row_text = " ".join(str(v) for v in item.values())
                        item["source"] = f"{pg_db['name']}/{tname}"
                        item["type"] = "external"
                        item["match_score"] = _match_score(row_text, tokens)
                        items.append(item)
                except Exception:
                    pass
            await conn.close()
        except Exception:
            pass
        return items

    if include_pg:
        pg_results = await asyncio.gather(
            *[search_pg(db) for db in PG_DBS], return_exceptions=True
        )
        for r in pg_results:
            if isinstance(r, list):
                results["external"].extend(r)

    # 按命中数降序排序
    for key in ("apps", "vms", "external"):
        if results[key]:
            results[key].sort(key=lambda x: x.get("match_score", 0), reverse=True)

    await _cache_put(cache_key, results)
    return results


def _build_search_summary(
    results: dict[str, list[dict]],
    analysis: Optional[list[dict]] = None,
    analysis_errors: Optional[list[str]] = None,
    tool_results: Optional[list[dict]] = None,
    tool_errors: Optional[list[str]] = None,
    monitor_results: Optional[list[dict]] = None,
    monitor_errors: Optional[list[str]] = None,
    catalog_summary: Optional[str] = None,
    max_items: int = 20,
) -> str:
    """将检索结果 + 经营分析工具结果构建为 LLM 可读的摘要文本"""
    lines: list[str] = []
    tool_summary = analysis_api.format_summary(analysis or [], analysis_errors or [])
    if tool_summary:
        lines.append(tool_summary)
    yy_summary = yy021_api.format_summary(tool_results or [], tool_errors or [])
    if yy_summary:
        lines.append(yy_summary)
    monitor_summary = monitor_apis.format_summary(
        monitor_results or [], monitor_errors or []
    )
    if monitor_summary:
        lines.append(monitor_summary)
    if catalog_summary:
        lines.append(catalog_summary)
    if results["apps"]:
        lines.append(f"【应用】({len(results['apps'])} 条)")
        for a in results["apps"][:5]:
            lines.append(f"  - {a['name']}: {a.get('description', '')}  URL: {a['url']}")
    if results["vms"]:
        lines.append(f"【虚拟机】({len(results['vms'])} 条)")
        for v in results["vms"][:5]:
            lines.append(f"  - {v['name']}: IP={v['ip']}  {v.get('description', '')}")
    if results["external"]:
        lines.append(f"【外部数据】({len(results['external'])} 条)")
        for e in results["external"][:10]:
            preview = e.get("data_preview") or e.get("api_url") or str(e)[:200]
            lines.append(f"  - [{e.get('source', '?')}] {preview[:150]}")
    return "\n".join(lines) if lines else "无搜索结果"


# 返回给前端的字段上限：业务 JSON（如领星 data）单条可达几十 KB~数 MB，
# 前端只渲染 data_preview / api_url，超长字段原样下发会把流式首字节拖慢
_MAX_FIELD_CHARS = 600


def _shrink_results(results: dict[str, list[dict]]) -> dict[str, list[dict]]:
    """裁剪超长字符串字段（只作用于响应，缓存里保留完整数据供 LLM 摘要使用）。"""
    shrunk: dict[str, list[dict]] = {}
    for group, items in results.items():
        slim_items: list[dict] = []
        for item in items:
            slim: dict = {}
            for key, value in item.items():
                if isinstance(value, str) and len(value) > _MAX_FIELD_CHARS:
                    slim[key] = value[:_MAX_FIELD_CHARS] + f"…（已截断，原长 {len(value)} 字符）"
                else:
                    slim[key] = value
            slim_items.append(slim)
        shrunk[group] = slim_items
    return shrunk


# ---------------------------------------------------------------------------
# 命中可信度评估：避免「沾边命中」就强行按数据作答
# ---------------------------------------------------------------------------
_STRONG_SCORE = int(os.getenv("SEARCH_STRONG_SCORE", "2"))


def _assess_hits(results: dict[str, list[dict]], tokens: list[str]) -> dict:
    """评估命中的可信度：none / weak / strong。

    LIKE 词面命中很宽松，业务 JSON 里偶尔出现同一个词也算命中。这种弱命中如果
    只按数据作答，用户会拿到一段答不到点上的话，所以单独分一档：
      - 无结果或最高命中分为 0                → none  （改用通用知识回答）
      - 最高命中分 >= SEARCH_STRONG_SCORE（2）→ strong（只依据数据回答）
      - 关键词本来就少（<=2 个）时 1 分也算 strong（单关键词查询靠的就是这次命中）
      - 其余                                   → weak （数据 + 标注后的通用知识补充）
    阈值可通过环境变量 SEARCH_STRONG_SCORE 调整。
    """
    scores = [
        int(item.get("match_score", 0))
        for group in results.values()
        for item in group
    ]
    total = len(scores)
    best = max(scores) if scores else 0
    if total == 0 or best <= 0:
        strength = "none"
    elif best >= _STRONG_SCORE or len(tokens) <= 2:
        strength = "strong"
    else:
        strength = "weak"
    return {"total": total, "best": best, "strength": strength}


# 门户数据未命中时给模型的前置说明
_DATA_NOTE_MISS = (
    "系统已检索门户内部数据源（门户应用、虚拟机、业务数据库），"
    "没有找到与该问题相关的记录。请先用一句话说明这一点，"
    "然后正常回答用户的问题。"
)


def _answer_plan(
    intent: str, strength: str, has_analysis: bool = False, has_tool: bool = False
) -> dict:
    """按「意图 + 命中共信度 + 工具结果」决定回答方式。

    经营分析工具返回了真实报表数据时，直接按「基于数据」作答——这是比 LIKE
    命中可靠得多的证据，不应因为业务库里没有对应记录而退回通用知识。
    """
    if has_analysis or has_tool:
        return {"mode": llm.MODE_PORTAL, "kind": "grounded", "allow_general": False}
    if intent == llm.INTENT_GENERAL:
        return {"mode": llm.MODE_GENERAL, "kind": "general", "allow_general": True}
    if strength == "none":
        return {"mode": llm.MODE_PORTAL_MISS, "kind": "general", "allow_general": True}
    if strength == "weak":
        return {"mode": llm.MODE_PORTAL_PARTIAL, "kind": "grounded", "allow_general": True}
    return {"mode": llm.MODE_PORTAL, "kind": "grounded", "allow_general": False}


async def _empty_results() -> dict[str, list[dict]]:
    """接口专属模式下不跑门户数据库检索。"""
    return {"apps": [], "vms": [], "external": []}


async def _prepare(
    keyword: str,
    mode: str,
    history: list[dict],
    db: AsyncSession,
    current_user: User,
) -> dict:
    """意图判定 → 检索 + 经营分析工具 → 命中共信度评估 → 回答方案。

    同步 / 流式端点共用这一套逻辑。
    """
    tenant_id = current_tenant_id(current_user)
    llm_available = llm.is_available()
    route = (
        await llm.route_query(keyword, history=history)
        if llm_available
        else {
            "intent": llm.INTENT_PORTAL,
            "keywords": [],
            "rewritten": keyword,
            "error": None,
        }
    )
    forced = mode in (llm.INTENT_PORTAL, llm.INTENT_GENERAL)
    intent = mode if forced else route["intent"]
    standalone = (route.get("rewritten") or "").strip() or keyword
    route_domain = route.get("domain") or (
        "general" if intent == llm.INTENT_GENERAL else "portal"
    )
    route_action = route.get("action") or "search"
    route_slots = route.get("slots") if isinstance(route.get("slots"), dict) else {}
    route_confidence = route.get("confidence") or 0.0
    # 默认人民币：不写币种也走原生 CNY；明确说 USD/美元才用美元
    native_currency, native_monthly = lingxing_proxy.currency_options(standalone)
    if route_slots.get("currency") in ("CNY", "USD"):
        native_currency = route_slots["currency"]
    if route_slots.get("monthly"):
        native_monthly = True

    # 用户直接点名接口/工具名时，AI 意图必须以接口调用为准（不被“库存”等词带偏）
    explicit_api = None
    if lingxing_catalog.looks_like_api_query(standalone) or route_domain == "lingxing_api":
        try:
            await asyncio.to_thread(lingxing_catalog.load_catalog)
            explicit_api = lingxing_catalog.detect_explicit_api(standalone)
        except Exception:
            explicit_api = None
    if explicit_api:
        route_domain = "lingxing_api"
        route_action = "help" if any(
            k in standalone for k in ("怎么", "如何", "参数", "传参", "用法", "使用", "说明")
        ) else "call"
        route_slots = dict(route_slots)
        route_slots["api_name"] = explicit_api["name"]

    # ---- 领星接口目录：接口帮助 / 通用接口调用 ----
    catalog_interest = route_domain == "lingxing_api" or lingxing_catalog.is_help_query(standalone) or any(
        w in standalone.lower()
        for w in ("用接口", "调用接口", "领星接口", "api查", "透传")
    )
    catalog_plan = None
    catalog_display: list[dict] = []
    catalog_summary = ""
    catalog_errors: list[str] = []
    if catalog_interest:
        try:
            await asyncio.to_thread(lingxing_catalog.load_catalog)
            hinted_api = (
                lingxing_catalog.find_api(str(route_slots.get("api_name") or ""))
                if route_slots.get("api_name")
                else None
            )
            if hinted_api and route_action == "help":
                catalog_plan = {
                    "mode": "detail",
                    "api": hinted_api,
                    "items": [hinted_api],
                    "query": standalone,
                }
            elif hinted_api and route_action == "call":
                merged_params = dict(hinted_api.get("params") or {})
                merged_params.update(route_slots.get("params") or {})
                catalog_plan = {
                    "mode": "call",
                    "api": hinted_api,
                    "params": merged_params,
                    "query": standalone,
                }
            else:
                catalog_plan = await lingxing_catalog.plan(standalone)
        except Exception as e:
            catalog_errors.append(f"领星接口目录获取失败：{e}")
    catalog_help = bool(
        catalog_plan and catalog_plan.get("mode") in ("help", "groups", "detail")
    )
    api_only = bool(catalog_plan) and route_domain == "lingxing_api"
    if catalog_help:
        mode = catalog_plan.get("mode")
        if mode == "detail":
            detail_api = catalog_plan.get("api")
            catalog_display = [lingxing_catalog.build_detail_display(detail_api)]
            catalog_summary = "\n".join(
                lingxing_catalog.api_help_text(detail_api)
            )
        elif mode == "groups":
            groups = catalog_plan.get("groups") or []
            catalog_display = [lingxing_catalog.build_groups_display(groups)]
            catalog_summary = lingxing_catalog.groups_summary(groups)
        else:
            help_items = catalog_plan.get("items") or []
            catalog_display = [
                lingxing_catalog.build_help_display(help_items, standalone)
            ]
            catalog_summary = lingxing_catalog.help_summary(help_items, standalone)

    # ---- 经营分析工具：识别 ASIN + 区间，决定是否调 period-profit ----
    # 优先从改写后的完整问题里取（追问「那它毛利呢」也能带上历史里的 ASIN）
    profit_interest = route_domain == "profit" or analysis_api.wants_period_profit(
        standalone
    )
    if profit_interest:
        tool_query = analysis_api.extract_analysis_requests(standalone)
    else:
        tool_query = {"requests": [], "reason": None}
    if (
        not tool_query["requests"]
        and standalone != keyword
        and analysis_api.wants_period_profit(keyword)
    ):
        tool_query = analysis_api.extract_analysis_requests(keyword)
    tool_requests = tool_query["requests"] if analysis_api.is_configured() else []
    if not tool_requests and route_domain == "profit":
        slot_asins = route_slots.get("asins") or analysis_api.extract_asins(standalone)
        start = route_slots.get("start_date")
        end = route_slots.get("end_date")
        if slot_asins and start and end:
            tool_requests = [
                {
                    "asin": asin,
                    "start_date": start,
                    "end_date": end,
                    "period_label": f"{start} 至 {end}",
                    "default_period": False,
                }
                for asin in slot_asins[:3]
            ]
    analysis_miss_reason = None
    if tool_query["requests"] and not analysis_api.is_configured():
        analysis_miss_reason = "经营分析接口未配置（ANALYSIS_API_TOKEN）"
    # ---- 只读查询工具：产品档案 / 补货建议 / 库存 / 风险 / 成本 / 日报 ----
    # 规则优先，规则覆盖不到的业务问题才让 LLM 从接口目录里选（只读 GET）
    monitor_calls = (
        monitor_apis.plan(standalone, analysis_api.extract_asins(standalone))
        if monitor_apis.is_configured()
        else []
    )
    # 纯图片/物流问题不要顺带跑「产品档案 + 补货结果」默认组合
    monitor_only = bool(monitor_calls) and not any(
        k in standalone for k in ("补货", "采购", "成本", "毛利", "利润", "销量", "库存")
    )
    planned_calls = (
        []
        if monitor_only
        else await yy021_api.plan(
            standalone,
            history,
            exclude={"period_profit"},
        )
    )
    if api_only:
        # 接口帮助/接口调用专属模式：不跑补货、库存、监控等其它工具
        tool_requests = []
        analysis_miss_reason = None
        planned_calls = []
        monitor_calls = []
    # 结合检索证据校正 AI 意图：接口目录命中/工具命中时，不把业务问题误判为 general
    catalog_evidence = bool(
        catalog_plan
        and (
            catalog_plan.get("items")
            or catalog_plan.get("groups")
            or catalog_plan.get("api")
        )
    )
    if route_domain == "general":
        if catalog_evidence:
            route_domain = "lingxing_api"
        elif monitor_calls:
            route_domain = "monitor"
        elif tool_requests:
            route_domain = "profit"
        elif planned_calls:
            route_domain = "replenishment"
    if not forced and (route_domain != "general" or catalog_help):
        # AI 判定为业务领域时，即使没命中工具也按门户数据链路回答
        intent = llm.INTENT_PORTAL
    if tool_query["requests"] or planned_calls or monitor_calls:
        # 命中工具说明用户问的是内部经营数据，意图按门户数据处理
        intent = llm.INTENT_PORTAL
    intent_source = "manual" if forced else (
        "tool" if (tool_query["requests"] or planned_calls or monitor_calls or catalog_interest) else "llm"
    )

    # 检索关键词 = 模型关键词 + 本地分词
    # 追问（有 history）优先用改写后的独立问题分词，避免把「那第一个呢」当关键词；
    # 首轮或本来就完整的问题，把原文分词也并进来保证召回
    tokens: list[str] = list(route.get("keywords") or [])
    tokens += tokenize(standalone)
    if not history or standalone == keyword:
        tokens += tokenize(keyword)
    tokens = list(dict.fromkeys(tokens))

    search_coro = (
        _empty_results()
        if api_only
        else _do_search(
            tokens, db, current_user, include_pg=(intent == llm.INTENT_PORTAL)
        )
    )

    # 数据库检索 + 经营分析 + 补货查询 + 系统监控并发执行
    search_task = asyncio.create_task(search_coro)
    use_native = bool(tool_requests) and lingxing_proxy.is_configured()
    if use_native:
        analysis_task = asyncio.create_task(
            lingxing_proxy.fetch_many(
                tenant_id, tool_requests, native_currency, native_monthly
            )
        )
    else:
        analysis_task = (
            asyncio.create_task(analysis_api.fetch_many(tenant_id, tool_requests))
            if tool_requests
            else None
        )
    yy_task = (
        asyncio.create_task(yy021_api.fetch_many(tenant_id, planned_calls))
        if planned_calls
        else None
    )
    monitor_task = (
        asyncio.create_task(monitor_apis.fetch_many(monitor_calls))
        if monitor_calls
        else None
    )
    catalog_task = (
        asyncio.create_task(lingxing_catalog.execute(catalog_plan))
        if catalog_plan and catalog_plan.get("mode") == "call"
        else None
    )

    results = await search_task
    if analysis_task:
        analysis, analysis_errors = await analysis_task
        if use_native and not analysis:
            # 直连失败时回退到 yy021 包装接口（美元），并明确提示口径
            fallback, fallback_errors = await analysis_api.fetch_many(
                tenant_id, tool_requests
            )
            if fallback:
                analysis = fallback
                analysis_errors = [
                    *analysis_errors,
                    "原生币种/按月查询失败，已回退为美元口径",
                ]
            else:
                analysis_errors = [*analysis_errors, *fallback_errors]
    else:
        analysis, analysis_errors = [], (
            [analysis_miss_reason] if analysis_miss_reason else []
        )
    if tool_requests and not use_native and native_currency == "CNY":
        analysis_errors = [
            *analysis_errors,
            "原生CNY通道未配置，已回退为美元口径",
        ]
    yy_results, yy_errors = await yy_task if yy_task else ([], [])
    monitor_results, monitor_errors = await monitor_task if monitor_task else ([], [])
    if catalog_task:
        catalog_api, catalog_result, catalog_error = await catalog_task
        if catalog_error:
            catalog_errors.append(catalog_error)
            if catalog_api:
                catalog_display = [{
                    "tool": "catalog_call",
                    "title": f"领星接口 · {catalog_api['name']}",
                    "lines": [f"调用失败：{catalog_error}"],
                }]
        elif catalog_api and catalog_result:
            catalog_display = [
                lingxing_catalog.build_call_display(catalog_api, catalog_result)
            ]
            catalog_summary = lingxing_catalog.summarize_call(
                catalog_api, catalog_result
            )

    hits = _assess_hits(results, tokens)
    if catalog_errors and not catalog_summary:
        catalog_summary = "【领星接口目录】" + "；".join(catalog_errors)

    return {
        "llm_available": llm_available,
        "intent": intent,
        "intent_source": intent_source,
        "keywords": route.get("keywords") or [],
        "rewritten": standalone,
        "tokens": tokens,
        "results": results,
        "hits": hits,
        "analysis": analysis,
        "analysis_errors": analysis_errors,
        "tool_results": yy_results,
        "tool_errors": yy_errors,
        "monitor_results": monitor_results,
        "monitor_errors": monitor_errors,
        "catalog_display": catalog_display,
        "catalog_summary": catalog_summary,
        "catalog_errors": catalog_errors,
        "intent_analysis": {
            "domain": route_domain,
            "action": route_action,
            "confidence": route_confidence,
            "slots": route_slots,
        },
        "plan": _answer_plan(
            intent,
            hits["strength"],
            has_analysis=bool(analysis),
            has_tool=bool(yy_results)
            or bool(monitor_results)
            or bool(catalog_display)
            or bool(catalog_errors),
        ),
        "llm_error": route.get("error"),
    }


def _answer_stream(prep: dict, history: list[dict]) -> AsyncIterator[str]:
    """按回答方案取出对应的流式生成器（同步端点也复用它，保证行为一致）。"""
    plan = prep["plan"]
    summary = _build_search_summary(
        prep["results"],
        prep.get("analysis"),
        prep.get("analysis_errors"),
        prep.get("tool_results"),
        prep.get("tool_errors"),
        prep.get("monitor_results"),
        prep.get("monitor_errors"),
        prep.get("catalog_summary"),
    )
    if plan["kind"] == "grounded":
        return llm.stream_grounded(
            prep["rewritten"],
            summary,
            history=history,
            allow_general=plan["allow_general"],
        )
    return llm.stream_general(
        prep["rewritten"],
        data_note=_DATA_NOTE_MISS if plan["mode"] == llm.MODE_PORTAL_MISS else None,
        extra_context=(
            summary
            if prep["hits"]["total"]
            or prep.get("analysis")
            or prep.get("analysis_errors")
            or prep.get("tool_results")
            or prep.get("tool_errors")
            or prep.get("monitor_results")
            or prep.get("monitor_errors")
            or prep.get("catalog_summary")
            or prep.get("catalog_errors")
            else None
        ),
        history=history,
    )


async def _collect_answer(prep: dict, history: list[dict]) -> tuple[str, Optional[str]]:
    """一次性拿到完整回答，返回 (回答, 错误)。"""
    llm_error = prep["llm_error"]
    if not prep["llm_available"]:
        return "", llm_error
    answer = ""
    try:
        async for delta in _answer_stream(prep, history):
            answer += delta
    except Exception as e:
        llm_error = f"{type(e).__name__}: {e}"
        print(f"[search] answer error: {e}")
    if not answer and not llm_error:
        llm_error = "AI 未返回内容"
    return answer, llm_error


def _trim_agent_value(value):
    if isinstance(value, str) and len(value) > 800:
        return value[:800] + "…"
    return value


def _trim_agent_data(data, depth: int = 0):
    if depth > 2:
        return "…"
    if isinstance(data, list):
        return [_trim_agent_data(item, depth + 1) for item in data[:20]]
    if isinstance(data, dict):
        return {
            k: (
                _trim_agent_data(v, depth + 1)
                if isinstance(v, (list, dict))
                else _trim_agent_value(v)
            )
            for k, v in data.items()
        }
    return _trim_agent_value(data)


def _replenishment_decision_asins(query: str) -> list[str]:
    """提取明确补货决策问题中的 ASIN。"""
    if "补货" not in query or not _REPLENISH_DECISION_RE.search(query):
        return []
    return list(dict.fromkeys(
        asin.strip().upper()
        for asin in analysis_api.extract_asins(query)
        if asin.strip()
    ))[:3]


def _usage_replenishment_asins(
    query: str,
    trace: list[dict] | None,
) -> list[str]:
    asins = set(_replenishment_decision_asins(query))
    for item in trace or []:
        if item.get("tool") != "query_business":
            continue
        args = item.get("args") if isinstance(item.get("args"), dict) else {}
        params = args.get("params") if isinstance(args.get("params"), dict) else {}
        asin = str(params.get("asin") or "").strip().upper()
        if asin:
            asins.add(asin)
    return sorted(asins)


def _usage_trace_for_record(query: str, trace: list[dict] | None) -> list[dict]:
    rows = list(trace or [])
    if (
        _replenishment_decision_asins(query)
        and not any(item.get("tool") == "query_business" for item in rows)
    ):
        # 模型直接作答时，后端仍已预取两组权威业务数据。
        rows.extend([
            {
                "tool": "query_business",
                "args": {"tool": "product_detail", "params": {}},
            },
            {
                "tool": "query_business",
                "args": {"tool": "calc_detail", "params": {}},
            },
        ])
    return rows


def _prep_usage_trace(prep: dict) -> list[dict]:
    """把经典检索/问答链路的结果转换成统一统计工具轨迹。"""
    trace: list[dict] = []
    for item in prep.get("tool_results") or []:
        trace.append({
            "tool": "query_business",
            "args": {
                "tool": item.get("tool"),
                "params": item.get("params") or {},
            },
        })
    if prep.get("monitor_results"):
        trace.append({"tool": "query_monitor", "args": {}})
    if prep.get("analysis"):
        trace.append({"tool": "query_profit", "args": {}})
    return trace


async def _replenishment_decision_context(
    tenant_id: int,
    query: str,
) -> str | None:
    """在模型开始推理前预取补货权威结论，避免网页/飞书各自猜测。"""
    asins = _replenishment_decision_asins(query)
    if not asins:
        return None
    calls = []
    for asin in asins:
        calls.extend([
            {"tool": "product_detail", "params": {"asin": asin}},
            {"tool": "calc_detail", "params": {"asin": asin}},
        ])
    try:
        items, errors = await yy021_api.fetch_many(tenant_id, calls)
    except Exception as exc:
        return (
            "本轮是补货决策问题，但预取 calc_detail 失败："
            f"{type(exc).__name__}: {exc}。不得用 product_detail 自行判断。"
        )
    facts = []
    for item in items:
        if item["tool"] != "calc_detail":
            continue
        data = item.get("data") or {}
        facts.append({
            "asin": data.get("asin") or item["params"].get("asin"),
            "purchase_level": data.get("purchase_level"),
            "suggested_qty": data.get("suggested_qty"),
            "inventory_days": data.get("inventory_days"),
            "purchase_trigger": data.get("purchase_trigger"),
            "calc_date": data.get("calc_date"),
            "is_stale": bool(data.get("is_stale")),
            "stale_reason": data.get("stale_reason"),
        })
    return (
        "【本轮补货决策的权威数据（预取）】\n"
        f"{json.dumps(facts, ensure_ascii=False)}\n"
        f"{yy021_api.format_summary(items, errors)}\n"
        "最终结论必须直接采用 calc_detail 的 purchase_level、suggested_qty、"
        "inventory_days 和 purchase_trigger；不得用自行计算的天数覆盖。"
        "is_stale=true 时必须提示结论需要复核。"
    )


def _make_agent_executor(
    db: AsyncSession,
    current_user: User,
    query: str,
):
    """给 DeepSeek 智能体提供真实工具；只返回压缩后的结果，避免上下文爆炸。"""
    tenant_id = current_tenant_id(current_user)
    # 嵌套执行器内部也有名为 query 的局部变量；这里用独立别名避免遮蔽外层用户问题。
    user_query = query
    portal_lock = asyncio.Lock()

    async def executor(name: str, args: dict) -> dict:
        if name == "search_portal":
            query = str(args.get("query") or "").strip()
            # AsyncSession 不能并发使用；同一智能体的门户检索串行执行
            async with portal_lock:
                results = await _do_search(tokenize(query), db, current_user)
            return {
                "summary": _build_search_summary(results),
                "results": _shrink_results(results),
            }

        if name == "query_business":
            tool = str(args.get("tool") or "").strip()
            if tool == "system_overview":
                return {
                    "summary": yy021_api.system_overview(),
                    "data": {"system": "自动补货决策系统"},
                }
            decision_asins = _replenishment_decision_asins(user_query)
            if decision_asins:
                calls = []
                for asin in decision_asins:
                    calls.extend([
                        {"tool": "product_detail", "params": {"asin": asin}},
                        {"tool": "calc_detail", "params": {"asin": asin}},
                    ])
                items, errors = await yy021_api.fetch_many(tenant_id, calls)
                decision_facts = []
                for item in items:
                    if item["tool"] != "calc_detail":
                        continue
                    data = item.get("data") or {}
                    decision_facts.append({
                        "asin": data.get("asin") or item["params"].get("asin"),
                        "purchase_level": data.get("purchase_level"),
                        "suggested_qty": data.get("suggested_qty"),
                        "inventory_days": data.get("inventory_days"),
                        "purchase_trigger": data.get("purchase_trigger"),
                        "is_stale": bool(data.get("is_stale")),
                        "stale_reason": data.get("stale_reason"),
                    })
                summary = yy021_api.format_summary(items, errors)
                summary += (
                    "\n【补货结论规则】最终补货结论必须直接采用 calc_detail 的 "
                    "purchase_level 和 suggested_qty；不得用自行计算的库存天数覆盖。"
                )
                return {
                    "summary": summary,
                    "data": _trim_agent_data(items),
                    "decision_facts": decision_facts,
                    "usage_tools": [
                        {
                            "category": "replenishment",
                            "tool": "query_business",
                            "detail": item["tool"],
                        }
                        for item in items
                    ],
                }
            if tool not in yy021_api.TOOLS:
                return {"error": f"未知业务工具：{tool}"}
            params = args.get("params") if isinstance(args.get("params"), dict) else {}
            try:
                data = await yy021_api.fetch_one(tenant_id, tool, params)
            except Exception as e:
                return {"error": f"{type(e).__name__}: {e}"}
            item = {"tool": tool, "params": params, "data": data}
            return {
                "summary": yy021_api.format_summary([item], []),
                "data": _trim_agent_data(data),
            }

        if name == "search_feishu_knowledge":
            query = str(args.get("query") or "").strip()
            source_names = [
                str(item).strip()
                for item in (args.get("sources") or [])
                if str(item).strip()
            ]
            try:
                limit = max(1, min(int(args.get("limit") or 8), 20))
            except (TypeError, ValueError):
                limit = 8
            if not query:
                return {"error": "缺少知识库查询关键词"}
            try:
                result = await feishu_knowledge.search(
                    [query],
                    source_names or None,
                    limit=limit,
                    include_content=False,
                    deep_search=True,
                )
            except Exception as e:
                return {"error": f"{type(e).__name__}: {e}"}
            group = result["queries"][0]
            return {
                "summary": result["summary"],
                "results": _trim_agent_data(group["results"]),
                "errors": group["errors"],
                "missing_sources": result["missing_sources"],
            }

        if name == "query_profit":
            raw_asins = args.get("asins") if isinstance(args.get("asins"), list) else []
            if args.get("asin"):
                raw_asins = [args.get("asin"), *raw_asins]
            asins = list(dict.fromkeys(
                str(a).strip().upper() for a in raw_asins if str(a).strip()
            ))[: analysis_api.MAX_ASINS_PER_QUERY]
            start = str(args.get("start_date") or "").strip()
            end = str(args.get("end_date") or "").strip()
            currency = str(args.get("currency") or "CNY").upper()
            monthly = bool(args.get("monthly"))
            if not asins or not start or not end:
                return {"error": "需要 asin/asins、start_date、end_date"}
            reqs = [{
                "asin": asin,
                "start_date": start,
                "end_date": end,
                "period_label": f"{start} 至 {end}",
                "default_period": False,
            } for asin in asins]
            try:
                if lingxing_proxy.is_configured():
                    items, errors = await lingxing_proxy.fetch_many(
                        tenant_id, reqs, currency, monthly
                    )
                else:
                    items, errors = await analysis_api.fetch_many(
                        tenant_id, reqs
                    )
            except Exception as e:
                return {"error": f"{type(e).__name__}: {e}"}
            if errors and not items:
                return {"error": "；".join(errors)}
            head, aggregate = profit_summary.format_batch(
                asins, items, errors, start, end, currency, monthly
            )
            warning = ""
            if not lingxing_proxy.is_configured() and currency == "CNY":
                warning = "\n提示：原生CNY通道未配置，已回退为美元口径"
            return {
                "summary": head
                + "\n"
                + analysis_api.format_summary(items, errors)
                + warning,
                "data": _trim_agent_data(items),
                "aggregate": aggregate,
            }

        if name == "search_lingxing_api":
            query = str(args.get("query") or "").strip()
            try:
                await asyncio.to_thread(lingxing_catalog.load_catalog)
                items = lingxing_catalog.search(query, limit=5)
            except Exception as e:
                return {"error": f"{type(e).__name__}: {e}"}
            matches = []
            for api in items:
                matches.append({
                    "name": api["name"],
                    "category": api["category"],
                    "method": api["method"],
                    "kind": api["kind"],
                    "description": api["description"],
                    "params": api["params"],
                    "usage": lingxing_catalog.api_help_text(api)[:26],
                })
            return {
                "matches": matches,
                "summary": lingxing_catalog.help_summary(items, query),
            }

        if name == "call_lingxing_api":
            api_name = str(args.get("api_name") or "").strip()
            params = args.get("params") if isinstance(args.get("params"), dict) else {}
            filter_days = args.get("filter_days")
            date_field = str(args.get("date_field") or "").strip() or None
            try:
                api = lingxing_catalog.find_api(api_name)
            except Exception as e:
                return {"error": f"{type(e).__name__}: {e}"}
            if not api:
                return {"error": f"接口不存在：{api_name}"}
            try:
                result = await lingxing_proxy.call_named_api(
                    api_name=api["name"], params=params
                )
            except Exception as e:
                return {"api_name": api["name"], "error": f"{type(e).__name__}: {e}"}
            if not result.get("success"):
                return {
                    "api_name": api["name"],
                    "error": result.get("message") or result.get("error") or "接口调用失败",
                }
            data = result.get("data")
            summary = lingxing_catalog.summarize_call(api, result)
            filter_info = None
            if filter_days:
                try:
                    days = max(1, min(int(filter_days), 365))
                except (TypeError, ValueError):
                    days = 1
                filtered, filter_info = row_filter.filter_recent_rows(
                    data, days, date_field
                )
                if filter_info.get("field"):
                    data = filtered
                    summary += (
                        f"\n按 {filter_info['field']} 筛选最近 {days} 天："
                        f"匹配 {filter_info['matched']}/{filter_info['total']} 条"
                        f"（接口总量 {result.get('total', '—')}，"
                        f"截止 {filter_info.get('cutoff')}）"
                    )
                else:
                    summary += (
                        "\n返回数据中没有可识别的日期字段，"
                        "未能按近 N 天筛选；请说明最新数据口径"
                    )
            return {
                "api_name": api["name"],
                "summary": summary,
                "data": _trim_agent_data(data),
                "filter": filter_info,
            }

        if name == "query_monitor":
            query = str(args.get("query") or "").strip()
            system = str(args.get("system") or "").strip()
            calls = monitor_apis.plan(query, analysis_api.extract_asins(query))
            if system == "logistics":
                calls = [c for c in calls if c["tool"].startswith("logistics")]
                if not calls:
                    calls = [{"tool": "logistics_summary", "params": {}}]
            elif system == "image_upload":
                calls = [c for c in calls if c["tool"].startswith("image")]
                if not calls:
                    calls = [
                        {"tool": "image_summary", "params": {}},
                        {"tool": "image_records", "params": {"page_size": 5}},
                    ]
            try:
                items, errors = await monitor_apis.fetch_many(calls[:2])
            except Exception as e:
                return {"error": f"{type(e).__name__}: {e}"}
            return {
                "summary": monitor_apis.format_summary(items, errors),
                "data": _trim_agent_data([
                    {"tool": i["tool"], "data": i["data"]} for i in items
                ]),
            }

        return {"error": f"未知工具：{name}"}

    return executor


@router.get("")
async def search_all(
    q: str = Query(..., min_length=1, description="搜索关键词"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    """聚合搜索（纯检索）：门户应用 + 虚拟机 + 外部数据库"""
    keyword = q.strip()
    tokens = tokenize(keyword)
    results = await _do_search(tokens, db, current_user)
    return {
        "query": keyword,
        "tokens": tokens,
        "total": sum(len(v) for v in results.values()),
        "results": _shrink_results(results),
    }


@router.get("/capabilities")
async def capabilities(
    category: Optional[str] = Query(
        None, description="分类 key：decision/product/profit/quality/basic/portal/general"
    ),
    current_user: User = Depends(get_current_user),
) -> dict:
    """小汇能力清单：分类、示例问题、数据源实时状态。"""
    sources = await asyncio.to_thread(capability_catalog.data_sources_status)
    return {
        "categories": capability_catalog.build_catalog(category),
        "data_sources": sources,
        "tips": [
            "带完整 ASIN 可以直接查补货建议、区间利润、每日销量和三渠道成本",
            "群聊里 @小汇助手 提问；发送「帮助」或「运营决策类帮助」查看该分类示例",
            "自动补货系统通过只读查询 API 接入（39 张业务表，不直接扫 11.7 GB 业务库）",
            "UPC、物流、图片上传、店铺绩效在另一台主机，需共享目录或开放只读端口后才能接入",
            "数据源状态为实时探测，不可用的源会被自动跳过，不会影响其它结果",
            "通用问题（如常识、写作）会走 DeepSeek 通用回答，并明确标注来源类型",
        ],
    }


@router.get("/llm")
async def search_llm(
    q: str = Query(..., min_length=1, description="自然语言问题"),
    mode: str = Query(
        "auto",
        pattern="^(auto|portal|general)$",
        description="auto=由模型判定意图；portal=强制只查内部数据；general=强制走通用 AI",
    ),
    request: Request = None,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    """LLM 增强搜索（一次性返回）：意图判定 → 检索内部数据 → 生成回答。

    回答分四种模式（见返回的 answer_mode）：
      portal          强命中 → 只依据门户内部数据回答
      portal-partial  弱命中 → 数据为主，不足处标注后补充通用知识
      portal-miss     未命中 → 说明未命中后，用通用知识正常回答
      general         通用问题 → 直接正常回答（不扫大表）

    多轮追问请用 POST /search/llm/stream（可带 history）。
    """
    started_at = time.monotonic()
    keyword = q.strip()
    tenant_id = current_tenant_id(current_user)
    usage_context = xiaohui_usage.build_usage_context(
        ChatClientContext(),
        current_user,
        tenant_id,
    )
    request_context.set_portal_authorization(
        request.headers.get("authorization") if request else ""
    )
    prep = await _prepare(keyword, mode, [], db, current_user)
    answer, llm_error = await _collect_answer(prep, [])
    trace = _prep_usage_trace(prep)
    await xiaohui_usage.safe_record(
        tenant_id=tenant_id,
        context=usage_context,
        query=keyword,
        trace=trace,
        replenishment_asins=_usage_replenishment_asins(keyword, trace),
        answer_mode=prep["plan"]["mode"],
        status="success" if answer.strip() else "failed",
        duration_ms=round((time.monotonic() - started_at) * 1000),
    )

    return {
        "query": keyword,
        "rewritten": prep["rewritten"],
        "intent": prep["intent"],
        "intent_source": prep["intent_source"],
        "intent_analysis": prep["intent_analysis"],
        "answer_mode": prep["plan"]["mode"],
        "data_hit": prep["hits"]["total"] > 0,
        "best_score": prep["hits"]["best"],
        "strength": prep["hits"]["strength"],
        "llm_keywords": prep["keywords"],
        "tokens": prep["tokens"],
        "answer": answer,
        "analysis": prep["analysis"],
        "analysis_error": "；".join(prep["analysis_errors"]) or None,
        "tool_results": yy021_api.build_display(
            prep["tool_results"], prep["tool_errors"]
        )
        + monitor_apis.build_display(prep["monitor_results"], prep["monitor_errors"])
        + prep["catalog_display"],
        "tool_error": "；".join(
            prep["tool_errors"] + prep["monitor_errors"] + prep["catalog_errors"]
        ) or None,
        "llm_available": prep["llm_available"],
        "llm_error": llm_error,
        "total": prep["hits"]["total"],
        "results": _shrink_results(prep["results"]),
    }


class ChatClientContext(BaseModel):
    source: str = Field("api", pattern="^(web|feishu|api)$")
    actor_open_id: str = Field("", max_length=128)
    actor_name: str = Field("", max_length=200)
    chat_id: str = Field("", max_length=128)
    bot_name: str = Field("", max_length=120)
    bot_app_id: str = Field("", max_length=100)
    message_id: str = Field("", max_length=128)


class LLMChatRequest(BaseModel):
    """流式问答请求体（支持多轮）。"""

    q: str = Field(..., min_length=1, description="用户问题")
    mode: str = Field("auto", description="auto=自动判定意图；portal / general=强制指定")
    history: list[dict] = Field(
        default_factory=list,
        description="最近几轮对话 [{'role':'user'|'assistant','content':str}]",
    )
    images: list[str] = Field(
        default_factory=list,
        max_length=4,
        description=(
            "最多 4 张图片，推荐使用 /search/agent/images 返回的 "
            "oss://bucket/key；兼容 Data URL"
        ),
    )
    conversation_id: int | None = Field(
        None,
        ge=1,
        description="续聊时传已有会话 ID；不传则自动新建",
    )
    client_message_id: str = Field(
        "",
        max_length=128,
        description="客户端生成的幂等 ID，重试时避免重复保存消息",
    )
    client: ChatClientContext = Field(default_factory=ChatClientContext)


class AgentConversationUpdate(BaseModel):
    title: str | None = Field(None, min_length=1, max_length=120)
    pinned: bool | None = None
    archived: bool | None = None


AGENT_IMAGE_MAX_BYTES = 8 * 1024 * 1024
AGENT_IMAGE_TYPES = {
    "image/png": ".png",
    "image/jpeg": ".jpg",
    "image/jpg": ".jpg",
    "image/webp": ".webp",
    "image/gif": ".gif",
}
AGENT_IMAGE_ALLOWED_MIMES = {
    "image/png",
    "image/jpeg",
    "image/webp",
    "image/gif",
}


@router.get("/agent/conversations")
async def list_agent_conversations(
    scope: str = Query("active", pattern="^(active|archived)$"),
    q: str = Query("", max_length=100),
    page: int = Query(1, ge=1),
    page_size: int = Query(30, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    """当前登录账号自己的小汇历史会话。"""
    return await conversation_history.list_conversations(
        db,
        tenant_id=current_tenant_id(current_user),
        user_id=int(current_user.id),
        scope=scope,
        q=q,
        page=page,
        page_size=page_size,
    )


@router.get("/agent/conversations/{conversation_id}")
async def get_agent_conversation(
    conversation_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    try:
        return await conversation_history.conversation_detail(
            db,
            tenant_id=current_tenant_id(current_user),
            user_id=int(current_user.id),
            conversation_id=conversation_id,
        )
    except conversation_history.ConversationNotFound as exc:
        raise HTTPException(404, str(exc)) from exc


@router.get("/agent/conversations/{conversation_id}/messages")
async def get_agent_conversation_messages(
    conversation_id: int,
    page: int = Query(1, ge=1),
    page_size: int = Query(30, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    try:
        return await conversation_history.conversation_messages(
            db,
            tenant_id=current_tenant_id(current_user),
            user_id=int(current_user.id),
            conversation_id=conversation_id,
            page=page,
            page_size=page_size,
        )
    except conversation_history.ConversationNotFound as exc:
        raise HTTPException(404, str(exc)) from exc


@router.patch("/agent/conversations/{conversation_id}")
async def update_agent_conversation(
    conversation_id: int,
    payload: AgentConversationUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    try:
        return await conversation_history.update_conversation(
            db,
            tenant_id=current_tenant_id(current_user),
            user_id=int(current_user.id),
            conversation_id=conversation_id,
            title=payload.title,
            pinned=payload.pinned,
            archived=payload.archived,
        )
    except conversation_history.ConversationNotFound as exc:
        raise HTTPException(404, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.delete("/agent/conversations/{conversation_id}")
async def delete_agent_conversation(
    conversation_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    try:
        await conversation_history.delete_conversation(
            db,
            tenant_id=current_tenant_id(current_user),
            user_id=int(current_user.id),
            conversation_id=conversation_id,
        )
        return {"ok": True}
    except conversation_history.ConversationNotFound as exc:
        raise HTTPException(404, str(exc)) from exc


def _agent_image_prefix(tenant_id: int, current_user: User) -> str:
    settings = object_storage.get_object_storage_settings()
    iam_user_id = int(getattr(current_user, "iam_user_id", current_user.id))
    return (
        f"{settings.agent_image_prefix}/"
        f"{tenant_id}/{iam_user_id}"
    )


def _conversation_images(images: list[str]) -> list[dict[str, str]]:
    """把已上传的 OSS 引用转换成历史消息中的安全图片元数据。"""
    result: list[dict[str, str]] = []
    for value in images:
        raw = str(value or "").strip()
        if not raw.startswith("oss://"):
            # 兼容旧 Data URL，但绝不把 Base64 写进历史表。
            continue
        bucket, separator, key = raw.removeprefix("oss://").partition("/")
        if not separator or not key:
            continue
        try:
            url = object_storage.object_public_url(key, bucket)
        except object_storage.ObjectStorageError:
            continue
        result.append({"ref": raw, "url": url})
    return result


def _detect_image_type(content: bytes) -> tuple[str, str]:
    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png", ".png"
    if content.startswith(b"\xff\xd8\xff"):
        return "image/jpeg", ".jpg"
    if content.startswith((b"GIF87a", b"GIF89a")):
        return "image/gif", ".gif"
    if (
        len(content) >= 12
        and content[:4] == b"RIFF"
        and content[8:12] == b"WEBP"
    ):
        return "image/webp", ".webp"
    raise HTTPException(400, "图片内容不是支持的 PNG/JPEG/WebP/GIF")


@router.post("/agent/images")
async def upload_agent_image(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
) -> dict:
    """Upload one chat image to OSS and return an opaque object reference."""
    content = await file.read(AGENT_IMAGE_MAX_BYTES + 1)
    if len(content) > AGENT_IMAGE_MAX_BYTES:
        raise HTTPException(400, "单张图片不能超过 8MB")
    if not content:
        raise HTTPException(400, "图片内容为空")

    detected_type, detected_ext = _detect_image_type(content)
    declared_type = (file.content_type or "").split(";", 1)[0].lower()
    if declared_type and declared_type not in {
        "application/octet-stream",
        *AGENT_IMAGE_TYPES.keys(),
    }:
        raise HTTPException(400, "不支持的图片格式")
    content_type = detected_type
    ext = detected_ext
    tenant_id = current_tenant_id(current_user)
    now = datetime.now(timezone.utc)
    object_key = (
        f"{_agent_image_prefix(tenant_id, current_user)}/"
        f"{now:%Y/%m}/{uuid.uuid4().hex}{ext}"
    )
    original_name = Path(file.filename or "粘贴图片").name[:200]
    try:
        stored = await object_storage.upload_object(
            key=object_key,
            content=content,
            content_type=content_type,
            filename=original_name,
            metadata={
                "source": "xiaohui-agent",
                "tenant_id": str(tenant_id),
                "user_id": str(getattr(current_user, "iam_user_id", current_user.id)),
            },
        )
    except object_storage.ObjectStorageError as exc:
        raise HTTPException(502, f"图片存储失败：{exc}") from exc

    return {
        "id": uuid.uuid4().hex,
        "name": original_name,
        "mime_type": content_type,
        "size": len(content),
        "bucket": stored["bucket"],
        "key": stored["key"],
        "ref": f"oss://{stored['bucket']}/{stored['key']}",
        "url": stored["public_url"],
    }


@router.post("/agent")
async def search_agent(
    payload: LLMChatRequest,
    request: Request = None,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    """DeepSeek Tool Calling 智能体：模型自主选工具、传参、多步执行。"""
    started_at = time.monotonic()
    query = payload.q.strip()
    tenant_id = current_tenant_id(current_user)
    usage_context = xiaohui_usage.build_usage_context(
        payload,
        current_user,
        tenant_id,
    )
    request_context.set_portal_authorization(
        request.headers.get("authorization") if request else ""
    )
    history = llm.normalize_history(payload.history)
    # 只报系统名时给固定概览，避免沿用上一轮“任务大厅”等上下文
    if re.fullmatch(
        r"(自动补货决策系统|补货系统|自动补货)[？?。.!！\s]*",
        query,
        re.IGNORECASE,
    ):
        overview = yy021_api.system_overview()
        overview_trace = [{
            "tool": "system_overview",
            "args": {},
            "summary": overview,
        }]
        await xiaohui_usage.safe_record(
            tenant_id=tenant_id,
            context=usage_context,
            query=query,
            trace=overview_trace,
            answer_mode="agent",
            image_count=len(payload.images),
            status="success",
            duration_ms=round((time.monotonic() - started_at) * 1000),
        )
        return {
            "query": query,
            "answer": overview,
            "steps": 0,
            "answer_mode": "agent",
            "tool_results": [{
                "tool": "system_overview",
                "title": "自动补货决策系统",
                "lines": overview.splitlines()[:12],
            }],
            "trace": overview_trace,
            "llm_available": llm.is_available(),
        }
    executor = _make_agent_executor(db, current_user, query)
    decision_context = await _replenishment_decision_context(tenant_id, query)
    images = await _validated_images(
        payload.images,
        allowed_prefix=_agent_image_prefix(tenant_id, current_user),
    )
    api_hint = None
    try:
        await asyncio.to_thread(lingxing_catalog.load_catalog)
        hinted = lingxing_catalog.detect_explicit_api(query)
        if hinted:
            api_hint = {
                "name": hinted["name"],
                "category": hinted["category"],
                "params": hinted["params"],
            }
    except Exception:
        api_hint = None
    try:
        result = await agent.run(
            query,
            history,
            executor,
            api_hint=api_hint,
            images=images,
            context_hint=decision_context,
        )
    except Exception as e:
        traceback.print_exc()
        await xiaohui_usage.safe_record(
            tenant_id=tenant_id,
            context=usage_context,
            query=query,
            trace=[],
            answer_mode="agent",
            image_count=len(payload.images),
            status="failed",
            duration_ms=round((time.monotonic() - started_at) * 1000),
        )
        return {
            "query": query,
            "answer": "",
            "steps": 0,
            "answer_mode": "agent",
            "tool_results": [],
            "trace": [],
            "error": f"{type(e).__name__}: {e}",
        }
    trace = result.get("trace") or []
    answer = result.get("answer") or ""
    await xiaohui_usage.safe_record(
        tenant_id=tenant_id,
        context=usage_context,
        query=query,
        trace=_usage_trace_for_record(query, trace),
        replenishment_asins=_usage_replenishment_asins(query, trace),
        answer_mode="agent",
        image_count=len(payload.images),
        status="success" if answer.strip() else "failed",
        duration_ms=round((time.monotonic() - started_at) * 1000),
    )
    return {
        "query": query,
        "answer": answer,
        "steps": result.get("steps") or 0,
        "answer_mode": "agent",
        "tool_results": agent.build_display(trace),
        "trace": [
            {
                "tool": item.get("tool"),
                "args": item.get("args") or {},
                "summary": (item.get("result") or {}).get("summary")
                or (item.get("result") or {}).get("error")
                or "",
            }
            for item in trace
        ],
        "llm_available": llm.is_available(),
    }


@router.post("/agent/stream")
async def search_agent_stream(
    payload: LLMChatRequest,
    request: Request = None,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> StreamingResponse:
    """智能体工具调用 + 最终回答逐字流式返回。"""
    started_at = time.monotonic()
    query = payload.q.strip()
    tenant_id = current_tenant_id(current_user)
    history_user_id = int(current_user.id)
    usage_context = xiaohui_usage.build_usage_context(
        payload,
        current_user,
        tenant_id,
    )
    request_context.set_portal_authorization(
        request.headers.get("authorization") if request else ""
    )
    payload_history = llm.normalize_history(payload.history)
    executor = _make_agent_executor(db, current_user, query)
    decision_context = await _replenishment_decision_context(tenant_id, query)
    images = await _validated_images(
        payload.images,
        allowed_prefix=_agent_image_prefix(tenant_id, current_user),
    )
    persist_history = (
        payload.client.source == "web"
        or payload.conversation_id is not None
    )
    conversation: dict | None = None
    if persist_history:
        try:
            conversation = await conversation_history.begin_exchange(
                tenant_id=tenant_id,
                user_id=history_user_id,
                conversation_id=payload.conversation_id,
                client_message_id=payload.client_message_id,
                query=query,
                images=_conversation_images(payload.images),
            )
        except conversation_history.ConversationNotFound as exc:
            raise HTTPException(404, str(exc)) from exc
        except Exception:
            traceback.print_exc()
            conversation = None
    history = (
        conversation["history"]
        if conversation is not None
        else payload_history
    )
    api_hint = None
    try:
        await asyncio.to_thread(lingxing_catalog.load_catalog)
        hinted = lingxing_catalog.detect_explicit_api(query)
        if hinted:
            api_hint = {
                "name": hinted["name"],
                "category": hinted["category"],
                "params": hinted["params"],
            }
    except Exception:
        api_hint = None

    async def events() -> AsyncIterator[str]:
        trace: list[dict] = []
        answer_mode = "agent"
        status = "failed"
        answer_parts: list[str] = []
        final_answer = ""
        if conversation is not None:
            yield _ndjson({
                "type": "conversation",
                "conversation": {
                    "id": conversation["id"],
                    "title": conversation["title"],
                    "pinned": conversation["pinned"],
                    "archived": conversation["archived"],
                    "message_count": conversation["message_count"],
                    "last_message_at": (
                        conversation["last_message_at"].isoformat()
                        if conversation["last_message_at"] is not None
                        else None
                    ),
                },
                "client_message_id": conversation["client_message_id"],
            })
        try:
            async for event in agent.run_stream(
                query,
                history,
                executor,
                api_hint=api_hint,
                images=images,
                context_hint=decision_context,
            ):
                event_type = event.get("type")
                if event_type == "results":
                    trace = event.get("trace") or trace
                elif event_type == "delta":
                    answer_parts.append(str(event.get("text") or ""))
                elif event_type == "done":
                    answer_mode = str(event.get("answer_mode") or "agent")
                    trace = event.get("trace") or trace
                    final_answer = str(event.get("answer") or "")
                    status = (
                        "success"
                        if final_answer.strip()
                        else "failed"
                    )
                yield _ndjson(event)
        except asyncio.CancelledError:
            status = "cancelled"
            raise
        except Exception as e:
            status = "failed"
            yield _ndjson({
                "type": "error",
                "message": f"{type(e).__name__}: {e}",
            })
        finally:
            usage_trace = _usage_trace_for_record(query, trace)
            duration_ms = round((time.monotonic() - started_at) * 1000)

            async def persist_audit() -> None:
                await xiaohui_usage.safe_record(
                    tenant_id=tenant_id,
                    context=usage_context,
                    query=query,
                    trace=usage_trace,
                    replenishment_asins=_usage_replenishment_asins(
                        query,
                        usage_trace,
                    ),
                    answer_mode=answer_mode,
                    image_count=len(payload.images),
                    status=status,
                    duration_ms=duration_ms,
                )
                if conversation is not None:
                    history_status = (
                        "success"
                        if status == "success"
                        else (
                            "interrupted"
                            if status == "cancelled"
                            else "failed"
                        )
                    )
                    try:
                        await conversation_history.finish_exchange(
                            tenant_id=tenant_id,
                            user_id=history_user_id,
                            conversation_id=int(conversation["id"]),
                            client_message_id=conversation["client_message_id"],
                            answer=final_answer or "".join(answer_parts),
                            tools=xiaohui_usage.trace_tool_details(usage_trace),
                            status=history_status,
                            answer_mode=answer_mode,
                            duration_ms=duration_ms,
                        )
                    except Exception:
                        traceback.print_exc()

            await asyncio.shield(persist_audit())

    return StreamingResponse(
        events(),
        media_type="application/x-ndjson",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "X-Accel-Buffering": "no",
        },
    )


async def _validated_images(
    images: list[str],
    *,
    allowed_prefix: str,
) -> list[str]:
    allowed = (
        "data:image/png;base64,",
        "data:image/jpeg;base64,",
        "data:image/jpg;base64,",
        "data:image/webp;base64,",
        "data:image/gif;base64,",
    )
    result = []
    for image in images[:4]:
        value = str(image or "").strip()
        if value.lower().startswith(allowed):
            if len(value) > 8 * 1024 * 1024:
                raise HTTPException(400, "单张图片不能超过 8MB")
            result.append(value)
            continue
        if not value.startswith("oss://"):
            raise HTTPException(
                400,
                "图片必须是 OSS 引用或 PNG/JPEG/WebP/GIF Data URL",
            )
        reference = value.removeprefix("oss://")
        bucket, separator, key = reference.partition("/")
        settings = object_storage.get_object_storage_settings()
        normalized_key = key.strip().lstrip("/")
        if (
            not separator
            or bucket != settings.bucket
            or not normalized_key.startswith(f"{allowed_prefix}/")
            or "/../" in f"/{normalized_key}/"
        ):
            raise HTTPException(400, "图片 OSS 引用无效")
        try:
            result.append(
                await object_storage.read_object_as_data_url(
                    key=normalized_key,
                    bucket=bucket,
                    max_bytes=AGENT_IMAGE_MAX_BYTES,
                )
            )
        except object_storage.ObjectStorageError as exc:
            raise HTTPException(400, str(exc)) from exc
    return result


def _ndjson(payload: dict) -> str:
    """一行一个 JSON 事件（NDJSON），前端按行解析即可。"""
    return json.dumps(payload, ensure_ascii=False) + "\n"


async def _llm_event_stream(prep: dict, history: list[dict]) -> AsyncIterator[str]:
    """事件序列：intent → results → delta* → done。

    检索在端点函数里已经完成（数据库会话交给流式生成器承担会有生命周期风险），
    这里只负责推流。
    """
    # 先发意图与检索结果，前端可以立刻渲染结果区，不必等模型生成
    yield _ndjson({
        "type": "intent",
        "intent": prep["intent"],
        "intent_source": prep["intent_source"],
        "domain": (prep.get("intent_analysis") or {}).get("domain"),
        "action": (prep.get("intent_analysis") or {}).get("action"),
        "confidence": (prep.get("intent_analysis") or {}).get("confidence"),
        "slots": (prep.get("intent_analysis") or {}).get("slots"),
        "keywords": prep["keywords"],
        "rewritten": prep["rewritten"],
    })
    yield _ndjson({
        "type": "results",
        "total": prep["hits"]["total"],
        "best_score": prep["hits"]["best"],
        "strength": prep["hits"]["strength"],
        "data_hit": prep["hits"]["total"] > 0,
        "results": _shrink_results(prep["results"]),
        "analysis": prep["analysis"],
        "analysis_error": "；".join(prep["analysis_errors"]) or None,
        "tool_results": yy021_api.build_display(
            prep["tool_results"], prep["tool_errors"]
        )
        + monitor_apis.build_display(prep["monitor_results"], prep["monitor_errors"])
        + prep["catalog_display"],
        "tool_error": "；".join(
            prep["tool_errors"] + prep["monitor_errors"] + prep["catalog_errors"]
        ) or None,
    })

    plan = prep["plan"]
    llm_error = prep["llm_error"]
    parts: list[str] = []
    if prep["llm_available"]:
        try:
            async for delta in _answer_stream(prep, history):
                parts.append(delta)
                yield _ndjson({"type": "delta", "text": delta})
        except asyncio.CancelledError:
            raise
        except Exception as e:
            llm_error = f"{type(e).__name__}: {e}"
            print(f"[search] stream error: {e}")
            traceback.print_exc()
        if not parts and not llm_error:
            llm_error = "AI 未返回内容"

    answer = "".join(parts)
    yield _ndjson({
        "type": "done",
        "answer": answer,               # 整段回答：前端没收到 delta 时用它兜底渲染
        "streamed": bool(parts),
        "answer_mode": plan["mode"],
        "strength": prep["hits"]["strength"],
        "llm_available": prep["llm_available"],
        "llm_error": llm_error,
    })


async def _error_stream(message: str) -> AsyncIterator[str]:
    """前置阶段（意图判定/检索）失败时的单事件流。"""
    yield _ndjson({"type": "error", "message": message})


@router.post("/llm/stream")
async def search_llm_stream(
    payload: LLMChatRequest,
    request: Request = None,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> StreamingResponse:
    """流式版 LLM 搜索：逐字返回，支持多轮追问。

    响应为 NDJSON（每行一个事件，换行分隔）：
      {"type":"intent", ...}  意图、关键词、改写后的独立问题
      {"type":"results", ...} 检索结果（前端可先渲染）
      {"type":"delta", ...}   回答文本增量
      {"type":"done", ...}    整段回答 + answer_mode + 错误信息
      {"type":"error", ...}   前置阶段失败
    """
    started_at = time.monotonic()
    keyword = payload.q.strip()
    tenant_id = current_tenant_id(current_user)
    usage_context = xiaohui_usage.build_usage_context(
        payload,
        current_user,
        tenant_id,
    )
    request_context.set_portal_authorization(
        request.headers.get("authorization") if request else ""
    )
    mode = payload.mode if payload.mode in (
        "auto", llm.INTENT_PORTAL, llm.INTENT_GENERAL
    ) else "auto"
    history = llm.normalize_history(payload.history)

    # 意图判定 + 检索在端点内完成：此时请求上下文与数据库会话都有效；
    # 之后生成器只做推流，不再碰数据库。
    try:
        prep = await _prepare(keyword, mode, history, db, current_user)
    except Exception as e:
        print(f"[search] prepare error: {e}")
        prep = None
        error_message = f"检索失败: {type(e).__name__}: {e}"

    trace = _prep_usage_trace(prep) if prep else []
    source_stream = (
        _llm_event_stream(prep, history) if prep else _error_stream(error_message)
    )

    async def tracked_stream() -> AsyncIterator[str]:
        status = "failed"
        answer_mode = (
            str((prep or {}).get("plan", {}).get("mode") or mode)
        )
        try:
            async for line in source_stream:
                try:
                    event = json.loads(line)
                except Exception:
                    event = {}
                if event.get("type") == "done":
                    answer_mode = str(event.get("answer_mode") or answer_mode)
                    status = (
                        "success"
                        if str(event.get("answer") or "").strip()
                        else "failed"
                    )
                elif event.get("type") == "error":
                    status = "failed"
                yield line
        except asyncio.CancelledError:
            status = "cancelled"
            raise
        finally:
            await asyncio.shield(
                xiaohui_usage.safe_record(
                    tenant_id=tenant_id,
                    context=usage_context,
                    query=keyword,
                    trace=trace,
                    replenishment_asins=_usage_replenishment_asins(
                        keyword,
                        trace,
                    ),
                    answer_mode=answer_mode,
                    image_count=len(payload.images),
                    status=status,
                    duration_ms=round((time.monotonic() - started_at) * 1000),
                )
            )

    return StreamingResponse(
        tracked_stream(),
        media_type="application/x-ndjson",
        headers={
            "Cache-Control": "no-cache, no-transform",
            # 关掉 nginx 类反向代理的缓冲，保证逐字下发
            "X-Accel-Buffering": "no",
        },
    )
