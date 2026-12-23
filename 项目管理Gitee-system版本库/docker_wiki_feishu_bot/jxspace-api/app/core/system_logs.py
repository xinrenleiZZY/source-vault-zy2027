"""JXSpace 系统日志聚合。

容器标准输出通过 plugin-agent 只读获取；平台审计与发布状态由本模块读取，
不向浏览器暴露 Docker Socket 或容器环境变量。
"""
from __future__ import annotations

import json
import os
import re
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .catalog import read_registry_document
from .request_actor import actor_label

PROJECT_ROOT = Path(os.getenv("JXSPACE_PROJECT_DIR", "/app/project"))
DATA_ROOT = Path(
    os.getenv("JXSPACE_DATA_DIR", PROJECT_ROOT / "jxspace-framework")
)
EVENTS_PATH = DATA_ROOT / "logs" / "system-events.jsonl"
_EVENTS_LOCK = threading.RLock()

CATEGORY_LABELS = {
    "upload": "插件上传",
    "build": "镜像构建",
    "api": "API / Uvicorn",
    "proxy": "Next.js / Nginx 代理",
    "container": "容器 / Compose",
    "release": "发布状态",
}

_DOCKER_TIMESTAMP = re.compile(
    r"^(?P<timestamp>\d{4}-\d{2}-\d{2}T\S+?Z)\s+(?P<message>.*)$"
)
_SECRET_QUERY = re.compile(
    r"(?i)((?:token|password|passwd|secret|authorization|api[_-]?key)=)[^&\s]+"
)
_BEARER = re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/=-]+")
_ANSI = re.compile(r"\x1b\[[0-9;]*m")


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def record_system_event(
    category: str,
    level: str,
    message: str,
    *,
    source: str = "jxspace-api",
    **details: Any,
) -> None:
    """写入平台结构化事件，供系统日志页面统一检索。"""
    entry = {
        "timestamp": _utc_now(),
        "category": category,
        "level": level,
        "source": source,
        "message": _redact(message),
        **details,
    }
    line = json.dumps(entry, ensure_ascii=False, separators=(",", ":"))
    with _EVENTS_LOCK:
        try:
            EVENTS_PATH.parent.mkdir(parents=True, exist_ok=True)
            with EVENTS_PATH.open("a", encoding="utf-8") as handle:
                handle.write(line + "\n")
        except OSError:
            # 审计落盘失败不能反过来阻断正常业务请求。
            return


def _redact(text: str) -> str:
    clean = _ANSI.sub("", text).strip()
    clean = _SECRET_QUERY.sub(r"\1***", clean)
    clean = _BEARER.sub("Bearer ***", clean)
    return clean[:8000]


def _parse_timestamp(value: str) -> float:
    if not value:
        return 0.0
    try:
        return datetime.fromisoformat(
            value.replace("Z", "+00:00")
        ).timestamp()
    except ValueError:
        return 0.0


def _level_for(message: str) -> str:
    lower = message.lower()
    if any(
        marker in lower
        for marker in (
            "traceback",
            "error",
            "exception",
            "failed",
            " 500 ",
            "fatal",
        )
    ):
        return "error"
    if "warn" in lower:
        return "warning"
    return "info"


def _container_category(container: dict[str, Any]) -> str:
    service = str(container.get("service") or "").lower()
    name = str(container.get("name") or "").lower()
    if service == "jxspace-api":
        return "api"
    if service in {"jxspace-web", "nginx"} or "nginx" in name:
        return "proxy"
    if service == "plugin-agent":
        return "build"
    return "container"


def _should_hide_noise(category: str, message: str) -> bool:
    if "/api/health" in message:
        return True
    if "/api/logs/system" in message:
        return True
    if category == "build" and "GET /system-logs" in message:
        return True
    return False


def _container_entries(
    containers: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    entries: list[dict[str, Any]] = []
    inventory: list[dict[str, str]] = []
    for container in containers:
        if not isinstance(container, dict):
            continue
        name = str(container.get("name") or "unknown")
        service = str(container.get("service") or name)
        status = str(container.get("status") or "")
        base_category = _container_category(container)
        inventory.append(
            {
                "name": name,
                "service": service,
                "status": status,
                "image": str(container.get("image") or ""),
                "category": base_category,
            }
        )
        raw_logs = str(container.get("logs") or "")
        for index, raw_line in enumerate(raw_logs.splitlines()):
            if not raw_line.strip():
                continue
            match = _DOCKER_TIMESTAMP.match(raw_line)
            timestamp = match.group("timestamp") if match else ""
            message = match.group("message") if match else raw_line
            clean_message = _redact(message)
            category = base_category
            if "plugin-intake/upload" in clean_message:
                category = "upload"
                clean_message = f"HTTP 上传：{clean_message}"
            elif service == "plugin-agent" and (
                "[plugin-build" in clean_message
                or "插件镜像构建" in clean_message
            ):
                category = "build"
            if _should_hide_noise(category, clean_message):
                continue
            entries.append(
                {
                    "id": f"container:{name}:{index}:{timestamp}",
                    "timestamp": timestamp,
                    "category": category,
                    "level": _level_for(clean_message),
                    "source": name,
                    "container": name,
                    "service": service,
                    "message": clean_message,
                }
            )
    return entries, inventory


def _release_entries() -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = []
    document = read_registry_document()
    for plugin_id, releases in document.get("releases", {}).items():
        if not isinstance(releases, list):
            continue
        for release in releases:
            if not isinstance(release, dict):
                continue
            release_id = str(release.get("release_id") or "")
            version = str(release.get("version") or "")
            base = f"{plugin_id} {version} ({release_id})"

            _add_release_entry(
                entries,
                plugin_id=plugin_id,
                release_id=release_id,
                base=base,
                timestamp=release.get("created_at"),
                action="创建候选版本",
                actor=release.get("published_by"),
            )
            _add_release_entry(
                entries,
                plugin_id=plugin_id,
                release_id=release_id,
                base=base,
                timestamp=release.get("activated_at"),
                action="激活版本",
                actor=release.get("published_by"),
            )
            _add_release_entry(
                entries,
                plugin_id=plugin_id,
                release_id=release_id,
                base=base,
                timestamp=release.get("superseded_at"),
                action="版本被新版本替代",
                actor=release.get("published_by"),
            )
            last_action = release.get("last_action")
            _add_release_entry(
                entries,
                plugin_id=plugin_id,
                release_id=release_id,
                base=base,
                timestamp=release.get("retired_at"),
                action="旧版本退役",
                actor=(
                    last_action.get("by")
                    if isinstance(last_action, dict)
                    else {}
                ),
            )
            if isinstance(last_action, dict):
                action_type = str(last_action.get("type") or "")
                labels = {
                    "rollback": "回滚版本",
                    "disable": "停用插件",
                    "retire": "停止旧实例",
                }
                if action_type in labels:
                    _add_release_entry(
                        entries,
                        plugin_id=plugin_id,
                        release_id=release_id,
                        base=base,
                        timestamp=last_action.get("at"),
                        action=labels[action_type],
                        actor=last_action.get("by"),
                    )
            if release.get("error"):
                _add_release_entry(
                    entries,
                    plugin_id=plugin_id,
                    release_id=release_id,
                    base=base,
                    timestamp=(
                        release.get("published_at")
                        or release.get("created_at")
                    ),
                    action="发布失败",
                    actor=release.get("published_by"),
                    level="error",
                    detail=str(release.get("error")),
                )
    return entries


def _add_release_entry(
    entries: list[dict[str, Any]],
    *,
    plugin_id: str,
    release_id: str,
    base: str,
    timestamp: Any,
    action: str,
    actor: Any,
    level: str = "info",
    detail: str = "",
) -> None:
    if not timestamp:
        return
    message = f"{action}：{base}"
    if detail:
        message += f"；{detail}"
    by = actor_label(actor if isinstance(actor, dict) else {})
    entries.append(
        {
            "id": f"release:{release_id}:{action}",
            "timestamp": str(timestamp),
            "category": "release",
            "level": level,
            "source": "plugin-release",
            "plugin_id": plugin_id,
            "release_id": release_id,
            "message": f"{message}；操作人：{by}",
        }
    )


def _stored_event_entries() -> list[dict[str, Any]]:
    if not EVENTS_PATH.is_file():
        return []
    entries: list[dict[str, Any]] = []
    try:
        lines = EVENTS_PATH.read_text(
            encoding="utf-8",
            errors="replace",
        ).splitlines()[-2000:]
    except OSError:
        return []
    for index, line in enumerate(lines):
        try:
            item = json.loads(line)
        except ValueError:
            continue
        if not isinstance(item, dict):
            continue
        message = _redact(str(item.get("message") or ""))
        entries.append(
            {
                "id": f"event:{index}:{item.get('timestamp', '')}",
                "timestamp": str(item.get("timestamp") or ""),
                "category": str(item.get("category") or "container"),
                "level": str(item.get("level") or "info"),
                "source": str(item.get("source") or "platform"),
                "message": message,
                **{
                    key: value
                    for key, value in item.items()
                    if key
                    not in {
                        "timestamp",
                        "category",
                        "level",
                        "source",
                        "message",
                    }
                },
            }
        )
    return entries


def collect_system_logs(
    *,
    runtime: Any | None = None,
    limit: int = 500,
    offset: int = 0,
    category: str = "all",
    source: str = "",
    search: str = "",
    container_tail: int = 250,
) -> dict[str, Any]:
    entries: list[dict[str, Any]] = []
    warnings: list[str] = []
    containers: list[dict[str, str]] = []

    if runtime is None:
        agent_url = os.getenv("JXSPACE_PLUGIN_AGENT_URL", "").strip()
        if agent_url:
            from .plugin_agent_client import PluginAgentRuntime

            runtime = PluginAgentRuntime(
                agent_url,
                os.getenv("JXSPACE_PLUGIN_AGENT_TOKEN", "").strip(),
            )
    try:
        if runtime is None:
            raise RuntimeError("插件部署节点未配置")
        payload = runtime.system_logs(tail=container_tail)
        raw_containers = payload.get("containers", [])
        if isinstance(raw_containers, list):
            container_entries, containers = _container_entries(raw_containers)
            entries.extend(container_entries)
    except Exception as exc:  # noqa: BLE001
        warnings.append(f"容器日志暂不可用：{exc}")

    entries.extend(_stored_event_entries())
    entries.extend(_release_entries())
    entries.sort(
        key=lambda item: (
            _parse_timestamp(str(item.get("timestamp") or "")),
            str(item.get("id") or ""),
        ),
        reverse=True,
    )

    counts: dict[str, int] = {}
    for item in entries:
        key = str(item.get("category") or "container")
        counts[key] = counts.get(key, 0) + 1

    clean_category = category.strip().lower()
    clean_source = source.strip().lower()
    clean_search = search.strip().lower()
    filtered = [
        item
        for item in entries
        if (
            clean_category in {"", "all"}
            or str(item.get("category") or "").lower() == clean_category
        )
        and (
            not clean_source
            or str(item.get("source") or "").lower() == clean_source
        )
        and (
            not clean_search
            or clean_search
            in " ".join(
                str(item.get(key) or "")
                for key in ("source", "message", "plugin_id", "release_id")
            ).lower()
        )
    ]
    safe_limit = max(1, min(int(limit), 500))
    safe_offset = max(0, int(offset))
    total = len(filtered)
    total_pages = (
        (total + safe_limit - 1) // safe_limit if total else 0
    )
    return {
        "generated_at": _utc_now(),
        "entries": filtered[safe_offset : safe_offset + safe_limit],
        "total": total,
        "page": safe_offset // safe_limit + 1,
        "page_size": safe_limit,
        "offset": safe_offset,
        "total_pages": total_pages,
        "categories": [
            {
                "id": key,
                "label": CATEGORY_LABELS.get(key, key),
                "count": counts.get(key, 0),
            }
            for key in CATEGORY_LABELS
        ],
        "sources": sorted(
            {
                str(item.get("source") or "")
                for item in entries
                if item.get("source")
            }
        ),
        "containers": sorted(
            containers,
            key=lambda item: item.get("name", ""),
        ),
        "warnings": warnings,
    }
