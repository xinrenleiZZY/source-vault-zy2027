"""
系统监控只读 API 工具：
  - 图片上传监控系统  http://192.168.40.34:7701（无需令牌）
  - 物流追踪实时库    http://192.168.40.34:7650（需要 X-API-Token）

两个系统的数据都存在 SQLite 里，但服务已提供 HTTP 接口；走接口比共享 E: 盘更安全，
也不需要把 .db 文件挂到门户容器。
"""
from __future__ import annotations

import asyncio
import json
import os
import urllib.error
import urllib.parse
import urllib.request
from typing import Optional

IMAGE_BASE = os.getenv("IMAGE_MONITOR_API_BASE", "http://192.168.40.34:7701").rstrip("/")
LOGISTICS_BASE = os.getenv("LOGISTICS_API_BASE", "http://192.168.40.34:7650").rstrip("/")
LOGISTICS_TOKEN = os.getenv("LOGISTICS_API_TOKEN", "")
MONITOR_TIMEOUT = float(os.getenv("MONITOR_API_TIMEOUT", "15"))
MONITOR_CACHE_TTL = float(os.getenv("MONITOR_CACHE_TTL", "60"))


class MonitorAPIError(RuntimeError):
    pass


TOOLS: dict[str, dict] = {
    "image_summary": {
        "base": IMAGE_BASE,
        "path": "/api/v1/summary",
        "params": {},
        "label": "图片上传概览",
        "desc": "发布记录总数、成功/失败、最近轮询与今日消息",
    },
    "image_records": {
        "base": IMAGE_BASE,
        "path": "/api/ui/records",
        "params": {"asin": "query", "keyword": "query", "page_size": "query"},
        "label": "图片上传记录",
        "desc": "ASIN 的图片上传状态、店铺、失败原因",
    },
    "image_polls": {
        "base": IMAGE_BASE,
        "path": "/api/ui/poll-runs",
        "params": {"limit": "query"},
        "label": "图片轮询记录",
        "desc": "最近轮询批次、抓取/更新/成功/失败数量",
    },
    "image_feishu": {
        "base": IMAGE_BASE,
        "path": "/api/ui/feishu/messages",
        "params": {"limit": "query"},
        "label": "图片飞书消息",
        "desc": "图片上传成功/失败通知与发送状态",
    },
    "logistics_summary": {
        "base": LOGISTICS_BASE,
        "path": "/api/v1/summary",
        "params": {},
        "label": "物流追踪概览",
        "desc": "物流记录、运单、推送批次概览",
        "auth": True,
    },
    "logistics_arrival": {
        "base": LOGISTICS_BASE,
        "path": "/api/v1/arrival/query",
        "params": {"asins": "query", "upcoming_only": "query"},
        "label": "物流到货时间",
        "desc": "按 ASIN 查到货时间",
        "auth": True,
    },
}

def is_configured() -> bool:
    return bool(IMAGE_BASE or (LOGISTICS_BASE and LOGISTICS_TOKEN))


def _url(name: str, params: dict) -> str:
    spec = TOOLS[name]
    query = {k: v for k, v in params.items() if k in spec["params"] and v not in (None, "")}
    url = f"{spec['base']}{spec['path']}"
    if query:
        url += "?" + urllib.parse.urlencode(query)
    return url


def _get_sync(name: str, params: dict, timeout: float) -> dict:
    spec = TOOLS[name]
    headers = {}
    if spec.get("auth"):
        if not LOGISTICS_TOKEN:
            raise MonitorAPIError("物流接口未配置访问令牌，请联系管理员开通")
        headers["X-API-Token"] = LOGISTICS_TOKEN
    req = urllib.request.Request(_url(name, params), headers=headers, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):
            raise MonitorAPIError(
                f"{spec['label']}鉴权失败（缺少或错误的 X-API-Token）"
            ) from e
        detail = ""
        try:
            detail = e.read().decode("utf-8", "ignore")[:160]
        except Exception:
            pass
        raise MonitorAPIError(f"{spec['label']}返回 HTTP {e.code} {detail}".strip()) from e
    except Exception as e:
        raise MonitorAPIError(f"{spec['label']}不可达：{type(e).__name__}: {e}") from e
    try:
        data = json.loads(body)
    except Exception as e:
        raise MonitorAPIError(f"{spec['label']}返回非 JSON：{body[:120]}") from e
    # 图片系统统一 {code,message,data}
    if isinstance(data, dict) and data.get("code") == 0 and "data" in data:
        return data["data"]
    return data


async def fetch_many(calls: list[dict]) -> tuple[list[dict], list[str]]:
    if not calls:
        return [], []
    results = await asyncio.gather(
        *[
            asyncio.to_thread(_get_sync, c["tool"], c.get("params") or {}, MONITOR_TIMEOUT)
            for c in calls
        ],
        return_exceptions=True,
    )
    items, errors = [], []
    for call, res in zip(calls, results):
        label = TOOLS[call["tool"]]["label"]
        if isinstance(res, BaseException):
            errors.append(f"{label}：{res}")
            continue
        items.append({"tool": call["tool"], "params": call.get("params") or {}, "data": res})
    return items, errors


def plan(query: str, asins: list[str]) -> list[dict]:
    q = (query or "").strip()
    ql = q.lower()
    calls: list[dict] = []
    if "图片" in q or "上传" in q:
        if asins:
            calls.append({"tool": "image_records", "params": {"asin": asins[0], "page_size": 5}})
        elif "飞书" in q:
            calls.append({"tool": "image_feishu", "params": {"limit": 5}})
        elif "轮询" in q:
            calls.append({"tool": "image_polls", "params": {"limit": 3}})
        else:
            calls.append({"tool": "image_summary", "params": {}})
            calls.append({"tool": "image_records", "params": {"page_size": 5}})
    if any(k in q for k in ("物流", "到货", "到港", "运单")) or "eta" in ql:
        if asins:
            calls.append(
                {"tool": "logistics_arrival", "params": {"asins": ",".join(asins[:5]), "upcoming_only": "true"}}
            )
        else:
            calls.append({"tool": "logistics_summary", "params": {}})
    return calls[:2]


def _items(data) -> list[dict]:
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        for key in ("items", "records", "list"):
            if isinstance(data.get(key), list):
                return data[key]
    return []


def _summary_lines(tool: str, data) -> list[str]:
    d = data if isinstance(data, dict) else {}
    if tool == "image_summary":
        sc = d.get("status_counts") or {}
        return [
            f"累计发布记录 {d.get('records_total', '—')} 条，涉及 {d.get('asins_total', '—')} 个 ASIN",
            f"累计状态：成功 {sc.get('success', '—')}，失败 {sc.get('failed', '—')}，处理中 {sc.get('processing', '—')}",
            f"最近轮询 {d.get('last_poll_at') or '—'}（{'成功' if d.get('last_poll_ok_at') else '未成功'}）",
            f"今日飞书通知 {d.get('messages_today', '—')} 条，其中发送失败 {d.get('messages_failed', '—')} 条",
        ]
    if tool == "image_records":
        items = _items(data)
        lines = [f"记录 {len(items)} 条"]
        for it in items[:6]:
            lines.append(
                f"{it.get('parent_asin') or it.get('child_asin') or '—'} "
                f"{it.get('item_name') or ''} | {it.get('status_name') or it.get('status_text') or '—'}"
                + (f" | 失败原因：{it.get('failure_reason')}" if it.get("failure_reason") else "")
            )
        return lines
    if tool == "image_polls":
        items = _items(data)
        lines = []
        for it in items[:3]:
            lines.append(
                f"{it.get('started_at') or ''} {it.get('status') or ''}：抓取 {it.get('fetched', '—')}，"
                f"更新 {it.get('updated', '—')}，成功 {it.get('success', '—')}，失败 {it.get('failed', '—')}"
            )
        return lines or ["暂无轮询记录"]
    if tool == "image_feishu":
        items = _items(data)
        lines = [f"最近消息 {len(items)} 条"]
        for it in items[:5]:
            lines.append(
                f"{it.get('created_at') or ''} {it.get('content') or ''} "
                f"（{'成功' if it.get('ok') else '失败'}）"
            )
        return lines
    if tool == "logistics_summary":
        lines = []
        for k, v in list(d.items())[:8]:
            if not isinstance(v, (dict, list)):
                lines.append(f"{k}: {v}")
        return lines or ["物流接口返回空概览"]
    if tool == "logistics_arrival":
        items = _items(data)
        if not items:
            return ["未查到到货记录"]
        lines = [f"到货记录 {len(items)} 条"]
        for it in items[:6]:
            lines.append(
                f"{it.get('asin') or it.get('ASIN') or '—'}："
                f"预计到货 {it.get('eta') or it.get('arrival_date') or it.get('expected_arrival') or '—'}"
            )
        return lines
    return [str(data)[:300]]


def format_summary(results: list[dict], errors: list[str]) -> str:
    if not results and not errors:
        return ""
    lines = ["【系统监控（只读）】"]
    for r in results:
        lines.append(f"· {TOOLS[r['tool']]['label']}")
        for line in _summary_lines(r["tool"], r["data"]):
            lines.append(f"  {line}")
    if errors:
        for e in errors:
            lines.append(f"  - {e}")
    return "\n".join(lines)


def build_display(results: list[dict], errors: list[str]) -> list[dict]:
    out = [
        {
            "tool": r["tool"],
            "title": TOOLS[r["tool"]]["label"],
            "lines": _summary_lines(r["tool"], r["data"])[:10],
        }
        for r in results
    ]
    if errors:
        out.append({"tool": "error", "title": "系统监控查询失败", "lines": errors[:5]})
    return out
