# -*- coding: utf-8 -*-
"""启动动画服务端配置：data_dir/boot.json 的读取、归一与原子落盘。

配置契约（docs/HCC-启动动画设计方案.md v2 的服务端扩展）：
    {"enabled": true, "mode": "daily", "style": "full", "allowSkip": true}

- 只认这四个键，未知键在 normalize 时丢弃；
- mode 仅允许 MODES，非法值回落 "daily"；
- style 仅允许 STYLES（full=完整五幕 / light=轻量三幕），非法值回落 "full"；
- bool 接受 true / "true" / 1 / "1" / "on" 等常见写法，其余按 false；
- 文件不存在 / JSON 损坏 / 内容非对象一律回落默认值，不抛异常；
- 写入用「临时文件 + os.replace」原子替换，容器里不会读到写了一半的文件。
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

DEFAULTS: dict[str, Any] = {
    "enabled": True,
    "mode": "daily",
    "style": "full",
    "allowSkip": True,
}
MODES = ("daily", "session", "always")
STYLES = ("full", "light")
CONFIG_NAME = "boot.json"

# 常见“真值”写法；不在集合内的字符串统一按 false 处理。
_TRUE_WORDS = frozenset({"true", "1", "yes", "on", "y", "t"})


def _coerce_bool(value: Any) -> bool:
    """布尔归一：true/"true"/1/"1"/"on" → True，其余（含无法识别）→ False。"""
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value != 0
    if isinstance(value, str):
        return value.strip().lower() in _TRUE_WORDS
    return False


def normalize(raw: Any) -> dict[str, Any]:
    """只保留契约字段并做类型归一；缺失键使用默认值，未知键丢弃。"""
    config = dict(DEFAULTS)
    if not isinstance(raw, dict):
        return config
    if "enabled" in raw:
        config["enabled"] = _coerce_bool(raw.get("enabled"))
    if "allowSkip" in raw:
        config["allowSkip"] = _coerce_bool(raw.get("allowSkip"))
    if "mode" in raw:
        mode = str(raw.get("mode") or "").strip().lower()
        config["mode"] = mode if mode in MODES else DEFAULTS["mode"]
    if "style" in raw:
        style = str(raw.get("style") or "").strip().lower()
        config["style"] = style if style in STYLES else DEFAULTS["style"]
    return config


def load(path: str | os.PathLike[str]) -> dict[str, Any]:
    """读取配置文件；不存在或损坏时返回默认配置（不抛异常）。"""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            raw = json.load(handle)
    except (OSError, ValueError):
        return dict(DEFAULTS)
    return normalize(raw)


def save(path: str | os.PathLike[str], config: dict[str, Any] | None = None
         ) -> dict[str, Any]:
    """归一后原子写入配置，返回实际落盘的配置。"""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    normalized = normalize(config or {})
    tmp = target.with_name(target.name + ".tmp")
    with open(tmp, "w", encoding="utf-8") as handle:
        json.dump(normalized, handle, ensure_ascii=False, indent=2)
    os.replace(tmp, target)
    return normalized


class BootStore:
    """基于 data_dir/boot.json 的配置仓库；按 mtime 缓存，避免每次请求都读盘。"""

    def __init__(self, data_dir: str | os.PathLike[str], name: str = CONFIG_NAME):
        self.data_dir = Path(data_dir)
        self.path = self.data_dir / name
        self._cache: dict[str, Any] | None = None
        self._mtime_ns: int | None = None

    def _current_mtime(self) -> int | None:
        try:
            return self.path.stat().st_mtime_ns
        except OSError:
            return None

    def load(self) -> dict[str, Any]:
        """读取当前配置；文件被外部改动（mtime 变化）时自动重读。"""
        mtime_ns = self._current_mtime()
        if self._cache is not None and mtime_ns == self._mtime_ns:
            return dict(self._cache)
        config = load(self.path)
        self._cache = config
        self._mtime_ns = mtime_ns
        return dict(config)

    def save(self, patch: dict[str, Any] | None = None) -> dict[str, Any]:
        """把 patch 合并进当前配置后原子落盘；patch 为 None 表示原样重写。"""
        merged = self.load()
        if isinstance(patch, dict):
            merged.update(patch)
        config = save(self.path, merged)
        self._cache = dict(config)
        self._mtime_ns = self._current_mtime()
        return dict(config)

    def reset(self) -> dict[str, Any]:
        """恢复默认配置并落盘。"""
        return self.save(dict(DEFAULTS))
