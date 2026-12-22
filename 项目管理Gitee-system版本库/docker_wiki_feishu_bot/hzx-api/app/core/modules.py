"""统一功能目录、第三方模块注册和健康检查。"""
from __future__ import annotations

import os
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from typing import Any

from fastapi import HTTPException

from .catalog import (
    BUILTIN_MODULES,
    all_modules,
    resolve_module_id,
)
from .http import ModuleClient


def _menu(module: dict[str, Any]) -> list[dict[str, str]]:
    return [
        {
            "path": str(page.get("path") or ""),
            "label": str(page.get("label") or ""),
            "icon": str(page.get("icon") or "🧩"),
        }
        for page in module.get("pages") or []
        if page.get("path") and page.get("label")
    ]


def _public_module(module: dict[str, Any]) -> dict[str, Any]:
    return {
        **module,
        "menu": _menu(module),
    }


MODULES = [_public_module(module) for module in BUILTIN_MODULES]
MODULE_INDEX = {module["id"]: module for module in MODULES}


def _check_module(module: dict[str, Any]) -> dict[str, Any]:
    external = bool(module.get("external"))
    backend_env = str(module.get("backend_env") or "")
    backend = os.getenv(backend_env, "service").strip().lower() if backend_env else "service"
    result = {
        "id": module["id"],
        "name": module["name"],
        "department": module["department"],
        "description": module.get("description", ""),
        "backend": backend,
        "status": "legacy" if backend != "service" else "checking",
        "version": "内置" if backend != "service" else module.get("version"),
        "api_version": module.get("api_version"),
        "menu": module.get("menu") or _menu(module),
        "pages": module.get("pages", []),
        "tasks": module.get("tasks", []),
        "ui": module.get("ui", {"mode": "platform"}),
        "kind": module.get("kind", ""),
        "plugin_type": module.get("plugin_type", "service"),
        "permission": module.get(
            "permission",
            f"hzx:plugin:{module.get('id')}",
        ),
        "release_id": module.get("release_id"),
        "artifact_digest": module.get("artifact_digest"),
        "external": external,
        "health": None,
        "error": None,
    }
    if backend != "service":
        return result

    if external:
        base_url = str(module.get("service_url") or "")
        token = os.getenv(str(module.get("token_env") or ""), "")
    else:
        base_url = os.getenv(
            str(module["url_env"]),
            str(module["default_url"]),
        )
        token = os.getenv(str(module["token_env"]), "")

    client = ModuleClient(
        name=module["name"],
        base_url=base_url,
        token=token,
        timeout=float(os.getenv("MODULE_HEALTH_TIMEOUT", "3")),
    )
    try:
        health = client.get("/health")
        result.update(
            {
                "status": "ok" if health.get("status") == "ok" else "degraded",
                "health": health,
            }
        )
        try:
            meta = client.get("/meta")
            if isinstance(meta, dict):
                result["version"] = meta.get("version") or result["version"]
                result["api_version"] = meta.get("api_version") or result["api_version"]
                if meta.get("name"):
                    result["name"] = meta["name"]
                if meta.get("description"):
                    result["description"] = meta["description"]
        except Exception:
            # 健康接口已成功时，/meta 的额外信息缺失不应让模块整体下线。
            pass
    except HTTPException as exc:
        result["status"] = "down"
        result["error"] = str(exc.detail)
    except Exception as exc:  # noqa: BLE001
        result["status"] = "down"
        result["error"] = f"{type(exc).__name__}: {exc}"
    return result


def _all_public_modules() -> list[dict[str, Any]]:
    return [_public_module(module) for module in all_modules()]


def list_modules() -> dict[str, Any]:
    modules = _all_public_modules()
    results: list[dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=max(1, len(modules))) as pool:
        futures = [pool.submit(_check_module, module) for module in modules]
        for future in as_completed(futures):
            results.append(future.result())

    order = {module["id"]: index for index, module in enumerate(modules)}
    results.sort(key=lambda item: order.get(item["id"], 999))
    summary = {
        "total": len(results),
        "ok": sum(item["status"] == "ok" for item in results),
        "degraded": sum(item["status"] == "degraded" for item in results),
        "down": sum(item["status"] == "down" for item in results),
        "legacy": sum(item["status"] == "legacy" for item in results),
    }
    return {
        "modules": results,
        "summary": summary,
        "checked_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }


def get_module(module_id: str) -> dict[str, Any] | None:
    canonical = resolve_module_id(module_id)
    module = next(
        (item for item in _all_public_modules() if item.get("id") == canonical),
        None,
    )
    if not module:
        return None
    return _check_module(module)
