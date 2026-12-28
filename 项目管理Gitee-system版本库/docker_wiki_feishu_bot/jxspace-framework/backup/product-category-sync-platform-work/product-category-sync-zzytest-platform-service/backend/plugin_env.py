"""插件运行时的配置与工作目录入口（本地 `.env` 与容器环境变量共用一套键名）。

容器里没有 `.env`（配置由平台 `.env` 注入成环境变量）；本地开发仍用项目根 `.env`。
两者合并，**进程环境变量优先**。工作目录交给 `WORK_DIR`（容器挂卷 `/app/data`）。
"""

from __future__ import annotations

import os
from pathlib import Path

__all__ = ["ROOT", "read_env", "work_root"]

ROOT = Path(__file__).resolve().parent.parent


def read_env(path: Path) -> dict[str, str]:
    """读 `.env`（`KEY=VALUE`）并叠加进程环境变量（环境变量优先）；键统一大写。

    Args:
        path: `.env` 路径（不存在时只用环境变量）。

    Returns:
        键值字典。
    """
    values: dict[str, str] = {}
    if path.is_file():
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            text = line.strip()
            if not text or text.startswith("#") or "=" not in text:
                continue
            key, value = text.split("=", 1)
            values[key.strip().upper()] = value.strip()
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
