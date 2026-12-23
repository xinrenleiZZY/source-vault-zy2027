"""兼容旧调用方的版本化插件发布入口。

具体发布、健康切换、回滚和退役逻辑位于 ``plugin_releases``。保留本模块是为了
避免现有路由、脚本和运维接口在升级期间失效。
"""
from __future__ import annotations

import os
from pathlib import Path

from .plugin_releases import (
    DEFAULT_DRAIN_SECONDS,
    DEFAULT_SOURCE_ROOT,
    MODULE_ADMIN_TOKEN,
    PluginReleaseService,
    plugin_releases,
)

SOURCE_ROOT = Path(
    os.getenv("JXSPACE_MODULE_SOURCE_ROOT", str(DEFAULT_SOURCE_ROOT))
)
DRAIN_SECONDS = DEFAULT_DRAIN_SECONDS


def list_source_modules() -> list[dict]:
    return plugin_releases.list_source_modules()


def install_source_module(module_id: str, *, actor: dict | None = None) -> dict:
    return plugin_releases.install_source_module(module_id, actor=actor)


def uninstall_source_module(module_id: str, *, actor: dict | None = None) -> dict:
    return plugin_releases.uninstall_source_module(module_id, actor=actor)


def list_releases(module_id: str) -> dict:
    return plugin_releases.get_releases(module_id)


def rollback_release(
    module_id: str,
    release_id: str,
    *,
    actor: dict | None = None,
) -> dict:
    return plugin_releases.rollback(module_id, release_id, actor=actor)


def retire_release(
    module_id: str,
    release_id: str,
    *,
    actor: dict | None = None,
) -> dict:
    return plugin_releases.retire_release(module_id, release_id, actor=actor)


def cleanup_releases(module_id: str) -> dict:
    return plugin_releases.cleanup_releases(module_id)


__all__ = [
    "DRAIN_SECONDS",
    "MODULE_ADMIN_TOKEN",
    "PluginReleaseService",
    "SOURCE_ROOT",
    "cleanup_releases",
    "install_source_module",
    "list_releases",
    "list_source_modules",
    "retire_release",
    "rollback_release",
    "uninstall_source_module",
]
