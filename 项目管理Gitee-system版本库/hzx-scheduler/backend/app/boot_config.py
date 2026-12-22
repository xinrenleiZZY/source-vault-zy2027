"""启动动画配置存储：data_dir/boot.json。"""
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
_TRUE_WORDS = frozenset({"true", "1", "yes", "on", "y", "t"})


def _coerce_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value != 0
    if isinstance(value, str):
        return value.strip().lower() in _TRUE_WORDS
    return False


def normalize(raw: Any) -> dict[str, Any]:
    config = dict(DEFAULTS)
    if not isinstance(raw, dict):
        return config
    if "enabled" in raw:
        config["enabled"] = _coerce_bool(raw["enabled"])
    if "allowSkip" in raw:
        config["allowSkip"] = _coerce_bool(raw["allowSkip"])
    if "mode" in raw:
        mode = str(raw["mode"] or "").strip().lower()
        config["mode"] = mode if mode in MODES else DEFAULTS["mode"]
    if "style" in raw:
        style = str(raw["style"] or "").strip().lower()
        config["style"] = style if style in STYLES else DEFAULTS["style"]
    return config


def _load(path: Path) -> dict[str, Any]:
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return normalize(json.load(handle))
    except (OSError, ValueError):
        return dict(DEFAULTS)


def _save(path: Path, config: dict[str, Any]) -> dict[str, Any]:
    path.parent.mkdir(parents=True, exist_ok=True)
    normalized = normalize(config)
    temporary = path.with_name(path.name + ".tmp")
    with open(temporary, "w", encoding="utf-8") as handle:
        json.dump(normalized, handle, ensure_ascii=False, indent=2)
    os.replace(temporary, path)
    return normalized


class BootStore:
    def __init__(self, data_dir: str | os.PathLike[str], name: str = "boot.json"):
        self.path = Path(data_dir) / name
        self._cache: dict[str, Any] | None = None
        self._mtime_ns: int | None = None

    def _current_mtime(self) -> int | None:
        try:
            return self.path.stat().st_mtime_ns
        except OSError:
            return None

    def load(self) -> dict[str, Any]:
        mtime_ns = self._current_mtime()
        if self._cache is not None and mtime_ns == self._mtime_ns:
            return dict(self._cache)
        self._cache = _load(self.path)
        self._mtime_ns = mtime_ns
        return dict(self._cache)

    def save(self, patch: dict[str, Any] | None = None) -> dict[str, Any]:
        merged = self.load()
        if isinstance(patch, dict):
            merged.update(patch)
        self._cache = _save(self.path, merged)
        self._mtime_ns = self._current_mtime()
        return dict(self._cache)

    def reset(self) -> dict[str, Any]:
        return self.save(dict(DEFAULTS))
