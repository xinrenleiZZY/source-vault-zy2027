"""应用·插件的介绍、图标、分类和待发布版本管理。"""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .catalog import (
    BUILTIN_BY_ID,
    MODULE_ID_PATTERN,
    get_catalog_module,
    mutate_registry_document,
)
from .plugin_intake import SOURCE_ROOT, read_source_metadata
from .plugin_releases import plugin_releases

_METADATA_FIELDS = {
    "name",
    "description",
    "icon",
    "category",
    "department",
    "tags",
    "author",
    "homepage",
    "version",
}


def _source_directory(plugin_id: str) -> Path | None:
    aliases = {
        "purchase-monitor": "monitor-service",
        "product-purchase-progress": "purchase-service",
        "product-design-reminder": "product-service",
    }
    target_name = aliases.get(plugin_id, f"{plugin_id}-service")
    candidate = SOURCE_ROOT / target_name
    if candidate.is_dir():
        try:
            loaded_id = _load_manifest(candidate).get("id")
            if loaded_id == plugin_id:
                return candidate
        except ValueError:
            pass
    if plugin_id == "product-dev-issues":
        candidate = SOURCE_ROOT.parent / "开发部日常问题记录表汇总自动化"
        if candidate.is_dir():
            try:
                if _load_manifest(candidate).get("id") == plugin_id:
                    return candidate
            except ValueError:
                pass
    return None


def _load_manifest(source: Path) -> dict[str, Any]:
    try:
        data = json.loads(
            (source / "module.json").read_text(encoding="utf-8")
        )
    except (OSError, ValueError) as exc:
        raise ValueError("module.json 不存在或格式错误") from exc
    return data if isinstance(data, dict) else {}


def _page_source_status(
    source: Path | None,
    manifest: dict[str, Any],
) -> list[dict[str, Any]]:
    if source is None:
        return []
    ui = manifest.get("ui") or {}
    if str(ui.get("mode") or "platform") != "platform":
        return []
    result = []
    frontend_app_root = SOURCE_ROOT.parent / "jxspace-web" / "src" / "app"
    for page in manifest.get("pages") or []:
        route = str(page.get("path") or "").strip("/")
        candidates = (
            source / "web" / route,
            source / "frontend" / "src" / "app" / route,
            source / "web" / "src" / "app" / route,
        )
        found = next(
            (
                candidate
                for candidate in candidates
                if candidate.is_dir() and any(candidate.rglob("page.tsx"))
            ),
            None,
        )
        main_site_found = bool(
            route
            and (frontend_app_root / route).is_dir()
            and any((frontend_app_root / route).rglob("page.tsx"))
        )
        source_kind = (
            "plugin"
            if found is not None
            else "main_site"
            if main_site_found
            else "missing"
        )
        result.append(
            {
                "route": f"/{route}" if route else "/",
                "found": found is not None,
                "main_site_found": main_site_found,
                "source_kind": source_kind,
                "source_path": str(found.relative_to(source)) if found else "",
                "target_path": f"src/app/{route}" if route else "",
            }
        )
    return result


def get_plugin_detail(plugin_id: str) -> dict[str, Any]:
    if not MODULE_ID_PATTERN.fullmatch(plugin_id):
        raise ValueError("插件 ID 不合法")
    source = _source_directory(plugin_id)
    manifest = _load_manifest(source) if source else {}
    registered = get_catalog_module(plugin_id)
    releases = plugin_releases.get_releases(plugin_id)
    if plugin_id in BUILTIN_BY_ID:
        management_mode = "builtin"
    elif releases.get("releases"):
        management_mode = "versioned"
    elif registered and registered.get("external"):
        management_mode = "external"
    else:
        management_mode = "recognized"
    return {
        "id": plugin_id,
        "management_mode": management_mode,
        "source_found": source is not None,
        "source_kind": read_source_metadata(plugin_id).get(
            "source_kind", "local"
        ),
        "source_metadata": read_source_metadata(plugin_id),
        "manifest": manifest,
        "registered": registered,
        "page_sources": _page_source_status(source, manifest),
        "releases": releases,
    }


def _normalized_value(field: str, value: Any) -> Any:
    if field == "tags":
        if isinstance(value, str):
            return [
                item.strip()
                for item in re.split(r"[\n,]+", value)
                if item.strip()
            ]
        if isinstance(value, list):
            return [str(item).strip() for item in value if str(item).strip()]
        raise ValueError("tags 必须为字符串数组")
    text = str(value or "").strip()
    if field == "name" and not text:
        raise ValueError("应用名称不能为空")
    if field == "homepage" and text and not text.startswith(
        ("https://", "http://")
    ):
        raise ValueError("主页地址必须以 http:// 或 https:// 开头")
    if field == "version" and text and not re.fullmatch(
        r"[A-Za-z0-9][A-Za-z0-9._-]{0,40}", text
    ):
        raise ValueError("版本号格式不合法")
    if field == "icon" and len(text) > 500:
        raise ValueError("图标地址过长")
    return text


def _write_manifest(source: Path, manifest: dict[str, Any]) -> None:
    target = source / "module.json"
    temp = target.with_suffix(".json.tmp")
    temp.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    temp.replace(target)


def _update_registry_metadata(
    plugin_id: str,
    metadata: dict[str, Any],
) -> None:
    def update(document: dict[str, Any]) -> None:
        document.setdefault("metadata_overrides", {})[plugin_id] = {
            **document.get("metadata_overrides", {}).get(plugin_id, {}),
            **metadata,
        }
        for module in document.get("modules", []):
            if module.get("id") != plugin_id:
                continue
            for field in (
                "name",
                "description",
                "icon",
                "category",
                "department",
                "tags",
                "keywords",
                "author",
                "homepage",
                "owner",
                "created_by",
                "updated_by",
            ):
                if field in metadata:
                    module[field] = metadata[field]
            return

    mutate_registry_document(update)


def update_plugin_metadata(
    plugin_id: str,
    payload: dict[str, Any],
    *,
    actor: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if not MODULE_ID_PATTERN.fullmatch(plugin_id):
        raise ValueError("插件 ID 不合法")
    source = _source_directory(plugin_id)
    manifest = _load_manifest(source) if source else {}
    metadata: dict[str, Any] = {}
    for field in _METADATA_FIELDS:
        if field not in payload:
            continue
        value = _normalized_value(field, payload[field])
        manifest[field] = value
        if field != "version":
            metadata[field] = value
            if field == "tags":
                manifest["keywords"] = value
                metadata["keywords"] = value
    actor_data = dict(actor or {})
    if source is None and not get_catalog_module(plugin_id):
        raise ValueError("插件不存在")
    if source is not None:
        if not manifest.get("created_by"):
            manifest["created_by"] = actor_data
        if not manifest.get("owner"):
            manifest["owner"] = str(
                actor_data.get("display_name")
                or actor_data.get("username")
                or ""
            )
        manifest["updated_by"] = actor_data
        manifest["updated_at"] = datetime.now(timezone.utc).isoformat(
            timespec="seconds"
        )
        metadata.update(
            {
                "owner": manifest.get("owner", ""),
                "created_by": manifest.get("created_by", {}),
                "updated_by": actor_data,
            }
        )
        _write_manifest(source, manifest)
    _update_registry_metadata(plugin_id, metadata)
    return get_plugin_detail(plugin_id)


def list_marketplaces() -> list[dict[str, Any]]:
    from .plugin_intake import list_marketplaces as _list

    return _list()
