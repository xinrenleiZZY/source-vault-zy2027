"""插件运行时的配置与工作目录入口（本地 `.env`、页面保存、容器环境变量共用一套键名）。

取值优先级：`进程环境变量（平台注入）` > `页面保存的 settings.json` > `项目根 .env`。
工作目录交给 `WORK_DIR`（容器挂卷 `/app/data`，页面保存的配置落在 `<work>/settings.json`）。
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Mapping

__all__ = [
    "ROOT",
    "config_sources",
    "load_settings",
    "read_env",
    "save_settings",
    "settings_path",
    "work_root",
]

ROOT = Path(__file__).resolve().parent.parent
_SETTINGS_NAME = "settings.json"


def _read_dotenv(path: Path) -> dict[str, str]:
    """读 `.env`（`KEY=VALUE`），键统一大写；文件不存在返回空字典。"""
    values: dict[str, str] = {}
    if not path.is_file():
        return values
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        text = line.strip()
        if not text or text.startswith("#") or "=" not in text:
            continue
        key, value = text.split("=", 1)
        values[key.strip().upper()] = value.strip()
    return values


def read_env(path: Path) -> dict[str, str]:
    """读 `.env` → 叠页面保存的配置 → 叠进程环境变量（后者优先）；键统一大写。

    Args:
        path: `.env` 路径（不存在时只用页面配置与环境变量）。

    Returns:
        键值字典。
    """
    values = _read_dotenv(path)
    values.update(load_settings())
    for key, value in os.environ.items():
        values[key.strip().upper()] = value.strip()
    return values


def work_root() -> Path:
    """工作目录：`WORK_DIR` 环境变量优先，默认项目根 `_work`。

    Returns:
        工作目录路径（不保证已存在，调用方自己 `mkdir`）。
    """
    raw = os.environ.get("WORK_DIR", "").strip()
    return Path(raw) if raw else ROOT / "_work"


def settings_path() -> Path:
    """页面保存的配置路径：`<work>/settings.json`。"""
    return work_root() / _SETTINGS_NAME


def load_settings(path: Path | None = None) -> dict[str, str]:
    """读页面保存的配置（不存在或坏了返回空字典）。

    Args:
        path: 设置文件路径；None 用 `<work>/settings.json`。

    Returns:
        `键(大写) → 值`。
    """
    target = path or settings_path()
    if not target.is_file():
        return {}
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    return {str(k).strip().upper(): str(v) for k, v in data.items() if str(k).strip()}


def save_settings(updates: Mapping[str, str]) -> dict[str, str]:
    """把页面填的配置并入 settings.json（只写非空值，改完立刻对下一轮生效）。

    Args:
        updates: `键 → 值`（空值忽略，不清掉旧值）。

    Returns:
        保存后的全部配置。
    """
    current = load_settings()
    for key, value in updates.items():
        text = str(value or "").strip()
        if text:
            current[str(key).strip().upper()] = text
    target = settings_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(current, ensure_ascii=False, indent=2), encoding="utf-8")
    try:
        target.chmod(0o600)
    except OSError:
        pass
    return current


def config_sources(path: Path) -> dict[str, str]:
    """每个键现在的取值来源（页面展示用，不含值）：平台环境变量 / 页面保存 / .env 文件。

    Args:
        path: `.env` 路径。

    Returns:
        `键 → 来源`；未配置的键不在结果里。
    """
    from_file = _read_dotenv(path)
    saved = load_settings()
    sources: dict[str, str] = {}
    for key, value in from_file.items():
        if value:
            sources[key] = ".env 文件"
    for key, value in saved.items():
        if value:
            sources[key] = "页面保存"
    for key, value in os.environ.items():
        if str(value).strip():
            sources[key.strip().upper()] = "平台环境变量"
    return sources
