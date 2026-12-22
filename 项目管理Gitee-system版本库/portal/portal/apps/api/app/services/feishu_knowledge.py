"""飞书知识库（Wiki）多应用查询。"""
from __future__ import annotations

import asyncio
import json
import os
import re
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.services.cache import get_json, set_json

FEISHU_BASE = "https://open.feishu.cn/open-apis"
SOURCES_FILE = Path(
    os.getenv(
        "FEISHU_KNOWLEDGE_SOURCES_FILE",
        "/run/secrets/feishu-knowledge-sources.json",
    )
)
MAX_NODES = int(os.getenv("FEISHU_KNOWLEDGE_MAX_NODES", "500"))
DEEP_SCAN_LIMIT = int(os.getenv("FEISHU_KNOWLEDGE_DEEP_SCAN_LIMIT", "30"))
TREE_TTL = int(os.getenv("FEISHU_KNOWLEDGE_CACHE_TTL", "300"))
CONTENT_TTL = int(os.getenv("FEISHU_KNOWLEDGE_CONTENT_TTL", "600"))


@dataclass(frozen=True)
class KnowledgeSource:
    name: str
    app_id: str
    app_secret: str
    open_id: str



def _mask(value: str, keep: int = 6) -> str:
    if not value:
        return ""
    return f"{value[:keep]}***{value[-4:]}" if len(value) > keep + 4 else f"{value[:3]}***"


def load_sources() -> list[KnowledgeSource]:
    if not SOURCES_FILE.exists():
        return []
    try:
        raw = json.loads(SOURCES_FILE.read_text(encoding="utf-8"))
    except Exception:
        return []
    result: list[KnowledgeSource] = []
    for item in raw if isinstance(raw, list) else []:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or "").strip()
        app_id = str(item.get("app_id") or "").strip()
        app_secret = str(item.get("app_secret") or "").strip()
        if name and app_id and app_secret:
            result.append(
                KnowledgeSource(
                    name=name,
                    app_id=app_id,
                    app_secret=app_secret,
                    open_id=str(item.get("open_id") or "").strip(),
                )
            )
    return result


def public_sources() -> list[dict]:
    return [
        {
            "name": source.name,
            "app_id_masked": _mask(source.app_id),
            "open_id_configured": bool(source.open_id),
            "open_id_masked": _mask(source.open_id),
        }
        for source in load_sources()
    ]


def _normalize_name(value: str) -> str:
    value = unicodedata.normalize("NFKC", value or "")
    return re.sub(r"\s+", "", value).lower()


def credential_records(
    names: list[str] | None = None,
    app_ids: list[str] | None = None,
    *,
    include_secret: bool = False,
) -> list[dict]:
    """受 API 令牌保护的身份记录；永不返回 App Secret。"""
    records = [
        {
            "name": source.name,
            "feishu_bot_name": source.name,
            "app_id": source.app_id,
            "feishu_app_id": source.app_id,
            "open_id": source.open_id or None,
            "open_id_configured": bool(source.open_id),
            "app_secret_configured": bool(source.app_secret),
            **(
                {"app_secret": source.app_secret}
                if include_secret
                else {}
            ),
        }
        for source in load_sources()
    ]
    requested_names = [_normalize_name(name) for name in (names or []) if name.strip()]
    requested_app_ids = [
        app_id.strip().lower() for app_id in (app_ids or []) if app_id.strip()
    ]
    if not requested_names and not requested_app_ids:
        return records
    result: list[dict] = []
    for query in requested_names:
        exact = [
            item for item in records
            if _normalize_name(item["name"]) == query
        ]
        matched = exact or [
            item for item in records
            if query in _normalize_name(item["name"])
        ]
        for item in matched:
            if item not in result:
                result.append(item)
    for query in requested_app_ids:
        exact = [
            item for item in records
            if str(item["app_id"]).lower() == query
        ]
        matched = exact or [
            item for item in records
            if query in str(item["app_id"]).lower()
        ]
        for item in matched:
            if item not in result:
                result.append(item)
    return result


def _select_sources(names: list[str] | None) -> tuple[list[KnowledgeSource], list[str]]:
    available = load_sources()
    if not names:
        return available, []
    lookup = {source.name: source for source in available}
    selected: list[KnowledgeSource] = []
    missing: list[str] = []
    for name in names:
        source = lookup.get(name)
        if source is None:
            missing.append(name)
        elif source not in selected:
            selected.append(source)
    return selected, missing


def _request_sync(
    method: str,
    url: str,
    *,
    token: str | None = None,
    payload: dict | None = None,
    timeout: int = 20,
) -> dict:
    headers = {"Accept": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = None
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json; charset=utf-8"
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
    try:
        return json.loads(raw)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"飞书知识库返回非 JSON：{raw[:200]}") from exc


async def _request(method: str, url: str, **kwargs) -> dict:
    return await asyncio.to_thread(_request_sync, method, url, **kwargs)


async def _tenant_token(source: KnowledgeSource) -> str:
    token_key = f"portal:feishu:tenant-token:v2:{source.app_id}"
    cached = await get_json(token_key)
    if isinstance(cached, str) and cached:
        return cached
    data = await _request(
        "POST",
        f"{FEISHU_BASE}/auth/v3/tenant_access_token/internal",
        payload={"app_id": source.app_id, "app_secret": source.app_secret},
    )
    if data.get("code") != 0 or not data.get("tenant_access_token"):
        raise RuntimeError(
            f"应用凭据无效：{data.get('msg')} (code={data.get('code')})"
        )
    token = str(data["tenant_access_token"])
    await set_json(
        token_key,
        token,
        max(1, int(data.get("expire") or 7200) - 120),
    )
    return token


async def _list_spaces(source: KnowledgeSource, token: str) -> list[dict]:
    spaces: list[dict] = []
    page_token = ""
    while True:
        query = {"page_size": 50}
        if page_token:
            query["page_token"] = page_token
        data = await _request(
            "GET",
            f"{FEISHU_BASE}/wiki/v2/spaces?{urllib.parse.urlencode(query)}",
            token=token,
        )
        if data.get("code") != 0:
            raise RuntimeError(f"读取知识空间失败：{data.get('msg')} (code={data.get('code')})")
        body = data.get("data") or {}
        spaces.extend(
            {
                "space_id": str(item.get("space_id") or ""),
                "name": str(item.get("name") or ""),
                "description": str(item.get("description") or ""),
                "space_type": item.get("space_type"),
            }
            for item in (body.get("items") or [])
            if item.get("space_id")
        )
        if not body.get("has_more") or not body.get("page_token"):
            break
        page_token = str(body["page_token"])
    return spaces


async def _list_nodes(
    source: KnowledgeSource,
    token: str,
    space_id: str,
    parent_token: str | None,
) -> list[dict]:
    nodes: list[dict] = []
    page_token = ""
    while True:
        query: dict[str, Any] = {"page_size": 50}
        if parent_token:
            query["parent_node_token"] = parent_token
        if page_token:
            query["page_token"] = page_token
        data = await _request(
            "GET",
            f"{FEISHU_BASE}/wiki/v2/spaces/{urllib.parse.quote(space_id)}/nodes?"
            f"{urllib.parse.urlencode(query)}",
            token=token,
        )
        if data.get("code") != 0:
            raise RuntimeError(f"读取知识节点失败：{data.get('msg')} (code={data.get('code')})")
        body = data.get("data") or {}
        nodes.extend(item for item in (body.get("items") or []) if item.get("node_token"))
        if not body.get("has_more") or not body.get("page_token"):
            break
        page_token = str(body["page_token"])
    return nodes


async def _source_tree(
    source: KnowledgeSource,
    explicit_space_ids: list[str] | None = None,
) -> tuple[list[dict], list[dict]]:
    tree_key = f"portal:feishu:knowledge:tree:v2:{source.name}"
    if not explicit_space_ids:
        cached = await get_json(tree_key)
        if (
            isinstance(cached, dict)
            and isinstance(cached.get("spaces"), list)
            and isinstance(cached.get("nodes"), list)
        ):
            spaces, nodes = cached["spaces"], cached["nodes"]
            return spaces, nodes

    token = await _tenant_token(source)
    if explicit_space_ids:
        spaces = [{"space_id": sid, "name": sid, "description": "", "space_type": None} for sid in explicit_space_ids]
    else:
        spaces = await _list_spaces(source, token)
    if not spaces:
        raise RuntimeError(
            "没有可访问的知识空间；请把该飞书应用机器人加入知识库成员并授予阅读权限"
        )

    all_nodes: list[dict] = []
    for space in spaces:
        space_id = str(space["space_id"])
        queue: list[tuple[str | None, str]] = [(None, "")]
        seen_parents: set[str] = set()
        while queue and len(all_nodes) < MAX_NODES:
            parent_token, parent_path = queue.pop(0)
            items = await _list_nodes(source, token, space_id, parent_token)
            for raw in items:
                if len(all_nodes) >= MAX_NODES:
                    break
                title = str(raw.get("title") or "")
                path = f"{parent_path} / {title}" if parent_path else title
                node = {
                    "space_id": space_id,
                    "space_name": space.get("name") or space_id,
                    "node_token": str(raw.get("node_token") or ""),
                    "obj_token": str(raw.get("obj_token") or ""),
                    "obj_type": str(raw.get("obj_type") or ""),
                    "parent_node_token": str(raw.get("parent_node_token") or ""),
                    "title": title,
                    "path": path,
                    "url": str(raw.get("url") or ""),
                    "updated_at": raw.get("obj_edit_time"),
                    "has_child": bool(raw.get("has_child")),
                }
                all_nodes.append(node)
                if node["has_child"] and node["node_token"] not in seen_parents:
                    seen_parents.add(node["node_token"])
                    queue.append((node["node_token"], path))
    await set_json(
        tree_key,
        {"spaces": spaces, "nodes": all_nodes},
        max(1, TREE_TTL),
    )
    return spaces, all_nodes


async def _document_content(source: KnowledgeSource, node: dict) -> str:
    if node.get("obj_type") != "docx" or not node.get("obj_token"):
        return ""
    key = (
        f"portal:feishu:knowledge:content:v2:"
        f"{source.name}:{node['obj_token']}"
    )
    cached = await get_json(key)
    if isinstance(cached, str):
        return cached
    token = await _tenant_token(source)
    data = await _request(
        "GET",
        f"{FEISHU_BASE}/docx/v1/documents/{urllib.parse.quote(str(node['obj_token']))}/raw_content",
        token=token,
    )
    if data.get("code") != 0:
        raise RuntimeError(
            f"读取文档「{node.get('title')}」失败：{data.get('msg')} (code={data.get('code')})"
        )
    content = str((data.get("data") or {}).get("content") or "")
    await set_json(key, content, max(1, CONTENT_TTL))
    return content


def _terms(query: str) -> list[str]:
    q = query.strip().lower()
    terms = {q} if q else set()
    for segment in re.findall(r"[\u4e00-\u9fff]+", q):
        if len(segment) <= 4:
            terms.add(segment)
        else:
            terms.update(segment[index : index + 2] for index in range(len(segment) - 1))
    terms.update(re.findall(r"[a-zA-Z0-9_-]{2,}", q))
    return [term for term in terms if term]


def _score(query: str, node: dict, content: str = "") -> int:
    q = query.strip().lower()
    title = str(node.get("title") or "").lower()
    path = str(node.get("path") or "").lower()
    score = 0
    if q and q == title:
        score += 1000
    elif q and q in title:
        score += 500
    elif q and q in path:
        score += 250
    for term in _terms(query):
        if term in title:
            score += 40
        elif term in path:
            score += 15
        if content and term in content.lower():
            score += 8
    return score


def _snippet(content: str, query: str, size: int = 500) -> str:
    if not content:
        return ""
    lower = content.lower()
    index = lower.find(query.strip().lower())
    if index < 0:
        return content[:size].strip()
    start = max(0, index - size // 3)
    return content[start : start + size].strip()


def _summary(results: list[dict], errors: list[dict]) -> str:
    lines: list[str] = []
    if results:
        lines.append(f"飞书知识库命中 {len(results)} 条：")
        for item in results[:8]:
            lines.append(f"- [{item['source']}] {item['path']}")
            if item.get("snippet"):
                lines.append(f"  {item['snippet'][:180]}")
    else:
        lines.append("飞书知识库未命中相关文档。")
    if errors:
        lines.extend(
            f"- {item['source']}：{item['error']}" for item in errors
        )
    return "\n".join(lines)


async def search(
    queries: list[str],
    source_names: list[str] | None = None,
    *,
    space_ids: list[str] | None = None,
    limit: int = 10,
    include_content: bool = False,
    deep_search: bool = False,
    max_content_chars: int = 6000,
) -> dict:
    clean_queries = [query.strip() for query in queries if query and query.strip()][:10]
    if not clean_queries:
        raise ValueError("至少提供一个查询关键词")
    sources, missing_sources = _select_sources(source_names)
    per_query: list[dict] = []

    for query in clean_queries:
        results: list[dict] = []
        errors: list[dict] = []
        for source in sources:
            try:
                _spaces, nodes = await _source_tree(source, space_ids)
                scored = sorted(
                    ((_score(query, node), node) for node in nodes),
                    key=lambda item: (item[0], item[1].get("updated_at") or 0),
                    reverse=True,
                )
                candidates = [node for score, node in scored if score > 0]
                if deep_search:
                    existing = {node["node_token"] for node in candidates}
                    extras = [
                        node
                        for node in nodes
                        if node.get("obj_type") == "docx"
                        and node["node_token"] not in existing
                    ][:DEEP_SCAN_LIMIT]
                    candidates.extend(extras)

                source_results: list[dict] = []
                for node in candidates[: max(limit, DEEP_SCAN_LIMIT if deep_search else limit)]:
                    content = ""
                    try:
                        content = await _document_content(source, node)
                    except Exception as exc:
                        errors.append({
                            "source": source.name,
                            "node": node.get("title"),
                            "error": str(exc),
                        })
                    score = _score(query, node, content)
                    if score <= 0:
                        continue
                    source_results.append({
                        **node,
                        "source": source.name,
                        "score": score,
                        "snippet": _snippet(content, query),
                        **(
                            {"content": content[:max_content_chars]}
                            if include_content
                            else {}
                        ),
                    })
                results.extend(sorted(source_results, key=lambda item: item["score"], reverse=True)[:limit])
            except Exception as exc:
                errors.append({"source": source.name, "error": str(exc)})
        per_query.append({
            "query": query,
            "results": sorted(results, key=lambda item: item["score"], reverse=True)[:limit],
            "errors": errors,
        })

    return {
        "queries": per_query,
        "summary": _summary(
            [item for group in per_query for item in group["results"]],
            [item for group in per_query for item in group["errors"]],
        ),
        "missing_sources": missing_sources,
        "source_count": len(sources),
    }


async def source_health() -> list[dict]:
    result: list[dict] = []
    sources = load_sources()
    meta = {item["name"]: item for item in public_sources()}
    for source in sources:
        try:
            spaces, nodes = await _source_tree(source)
            result.append({
                **meta.get(source.name, {"name": source.name}),
                "status": "ok",
                "space_count": len(spaces),
                "node_count": len(nodes),
            })
        except Exception as exc:
            result.append({
                **meta.get(source.name, {"name": source.name}),
                "status": "error",
                "error": str(exc),
            })
    return result
