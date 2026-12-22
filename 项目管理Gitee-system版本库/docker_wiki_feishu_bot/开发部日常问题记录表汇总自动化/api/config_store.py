"""开发部 `.env` 配置文件的读取、校验与安全保存。"""

from __future__ import annotations

import hashlib
import re
from datetime import datetime
from pathlib import Path
from threading import RLock
from typing import Any

from pydantic import ValidationError

from . import paths

KEY_PATTERN = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
SECRET_MARKERS = ("SECRET", "TOKEN", "PASSWORD", "PRIVATE_KEY", "API_KEY")
RESTART_PREFIX = "KFW_"
MAX_CONFIG_BYTES = 256 * 1024
_WRITE_LOCK = RLock()


class ConfigConflictError(RuntimeError):
    """配置文件已被其他操作更新。"""


def _read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        return ""


def _revision(content: str) -> str:
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def _updated_at(path: Path) -> str:
    try:
        return datetime.fromtimestamp(path.stat().st_mtime).astimezone().isoformat(
            timespec="seconds"
        )
    except OSError:
        return ""


def _is_secret(key: str) -> bool:
    upper = key.upper()
    return any(marker in upper for marker in SECRET_MARKERS)


def _parse_entries(content: str, *, validate: bool) -> tuple[list[dict[str, Any]], list[str]]:
    entries: list[dict[str, Any]] = []
    values: list[str] = []
    seen: set[str] = set()

    if "\x00" in content:
        raise ValueError("配置内容包含非法空字符")
    if len(content.encode("utf-8")) > MAX_CONFIG_BYTES:
        raise ValueError("配置文件过大，最大允许 256 KB")

    for line_number, raw_line in enumerate(content.splitlines(), start=1):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if "=" not in line:
            raise ValueError(f"第 {line_number} 行缺少等号")
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip()
        if not KEY_PATTERN.fullmatch(key):
            raise ValueError(f"第 {line_number} 行变量名不合法：{key or '(空)'}")
        if key in seen:
            raise ValueError(f"变量名重复：{key}")
        seen.add(key)
        values.append(value)
        entries.append(
            {
                "key": key,
                "is_secret": _is_secret(key),
                "line": line_number,
            }
        )

    if validate:
        _validate_settings(entries, values)
    return entries, values


def _validate_settings(entries: list[dict[str, Any]], values: list[str]) -> None:
    raw = {
        entry["key"]: value
        for entry, value in zip(entries, values, strict=False)
    }
    lowered = {key.lower(): value for key, value in raw.items()}
    try:
        from config import Settings

        Settings.model_validate(lowered)
    except ValidationError as exc:
        problems = [
            f"{'.'.join(str(part) for part in item.get('loc', []))}: {item.get('msg', '取值不合法')}"
            for item in exc.errors()
        ]
        raise ValueError("配置校验失败：" + "；".join(problems)) from exc


def get_config() -> dict[str, Any]:
    path = paths.CORE_ENV_FILE
    content = _read(path)
    entries, _ = _parse_entries(content, validate=False)
    restart_keys = [
        entry["key"]
        for entry in entries
        if entry["key"].upper().startswith(RESTART_PREFIX)
    ]
    return {
        "path": str(path),
        "file_name": path.name,
        "content": content,
        "revision": _revision(content),
        "updated_at": _updated_at(path),
        "variables": entries,
        "variable_count": len(entries),
        "secret_count": sum(bool(entry["is_secret"]) for entry in entries),
        "restart_required": restart_keys,
    }


def update_config(content: str, revision: str) -> dict[str, Any]:
    path = paths.CORE_ENV_FILE
    _parse_entries(content, validate=True)

    with _WRITE_LOCK:
        current = _read(path)
        if revision and revision != _revision(current):
            raise ConfigConflictError("配置文件已被其他人修改，请刷新后重试")

        backup_dir = paths.work_dir() / "config-backups"
        backup_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        backup = backup_dir / f".env.{stamp}.bak"
        if path.exists():
            backup.write_bytes(path.read_bytes())

        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            # `os.replace` 在 Docker 单文件 bind mount 上可能返回 EBUSY，
            # 因此先保留备份，再对挂载目标做截断写入。
            path.write_text(content, encoding="utf-8")
        except OSError:
            if backup.exists():
                path.write_bytes(backup.read_bytes())
            raise

        result = get_config()
        result["backup"] = str(backup) if backup.exists() else ""
        return result


__all__ = ["ConfigConflictError", "get_config", "update_config"]
