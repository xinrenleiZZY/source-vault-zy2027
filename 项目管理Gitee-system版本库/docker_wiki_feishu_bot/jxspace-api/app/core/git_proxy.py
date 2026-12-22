"""JXSpace Git 拉取代理配置。

用户名和密码不会回传浏览器；密码使用保存在数据目录中的独立 Fernet 密钥加密。
"""
from __future__ import annotations

import json
import os
import re
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import quote

PROJECT_ROOT = Path(os.getenv("JXSPACE_PROJECT_DIR", "/app/project"))
DATA_ROOT = Path(
    os.getenv("JXSPACE_DATA_DIR", PROJECT_ROOT / "jxspace-framework")
)
PROXY_CONFIG_PATH = DATA_ROOT / "git_proxy.json"
PROXY_KEY_PATH = DATA_ROOT / ".secrets" / "git_proxy.key"
_LOCK = threading.RLock()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _encryption_key() -> bytes:
    with _LOCK:
        if PROXY_KEY_PATH.is_file():
            return PROXY_KEY_PATH.read_bytes().strip()
        from cryptography.fernet import Fernet

        PROXY_KEY_PATH.parent.mkdir(parents=True, exist_ok=True)
        key = Fernet.generate_key()
        PROXY_KEY_PATH.write_bytes(key)
        try:
            os.chmod(PROXY_KEY_PATH, 0o600)
        except OSError:
            pass
        return key


def _encrypt(value: str) -> str:
    if not value:
        return ""
    from cryptography.fernet import Fernet

    return Fernet(_encryption_key()).encrypt(value.encode("utf-8")).decode(
        "ascii"
    )


def _decrypt(value: str) -> str:
    if not value:
        return ""
    from cryptography.fernet import Fernet

    try:
        return Fernet(_encryption_key()).decrypt(
            value.encode("ascii")
        ).decode("utf-8")
    except Exception:  # noqa: BLE001
        return ""


def _load_raw() -> dict[str, Any]:
    if not PROXY_CONFIG_PATH.is_file():
        return {}
    try:
        payload = json.loads(PROXY_CONFIG_PATH.read_text(encoding="utf-8"))
        return payload if isinstance(payload, dict) else {}
    except (OSError, ValueError):
        return {}


def _write_raw(payload: dict[str, Any]) -> None:
    DATA_ROOT.mkdir(parents=True, exist_ok=True)
    temp = PROXY_CONFIG_PATH.with_suffix(".json.tmp")
    temp.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    temp.replace(PROXY_CONFIG_PATH)
    try:
        os.chmod(PROXY_CONFIG_PATH, 0o600)
    except OSError:
        pass


def public_proxy_config() -> dict[str, Any]:
    with _LOCK:
        raw = _load_raw()
        return {
            "enabled": bool(raw.get("enabled")),
            "host": str(raw.get("host") or ""),
            "port": int(raw.get("port") or 0),
            "username": str(raw.get("username") or ""),
            "password_configured": bool(raw.get("password_encrypted")),
            "updated_at": str(raw.get("updated_at") or ""),
        }


def update_proxy_config(payload: dict[str, Any]) -> dict[str, Any]:
    enabled = bool(payload.get("enabled"))
    host = str(payload.get("host") or "").strip()
    raw_port = payload.get("port")
    try:
        port = int(raw_port or 0)
    except (TypeError, ValueError) as exc:
        raise ValueError("代理端口必须是整数") from exc
    username = str(payload.get("username") or "").strip()
    password = str(payload.get("password") or "")
    clear_password = bool(payload.get("clear_password"))

    if enabled and not host:
        raise ValueError("启用代理时必须填写代理地址")
    if host and (
        "://" in host
        or "/" in host
        or any(char.isspace() for char in host)
        or not re.fullmatch(r"[A-Za-z0-9._:-]+", host)
    ):
        raise ValueError("代理地址只填写主机名或 IP，不要包含协议和路径")
    if enabled and not 1 <= port <= 65535:
        raise ValueError("代理端口必须在 1-65535 之间")

    with _LOCK:
        existing = _load_raw()
        if clear_password:
            encrypted = ""
        elif password:
            encrypted = _encrypt(password)
        else:
            encrypted = str(existing.get("password_encrypted") or "")
        raw = {
            "enabled": enabled,
            "host": host,
            "port": port,
            "username": username,
            "password_encrypted": encrypted,
            "updated_at": _now(),
        }
        _write_raw(raw)
        return public_proxy_config()


def git_proxy_environment() -> dict[str, str]:
    with _LOCK:
        raw = _load_raw()
        if not raw.get("enabled") or not raw.get("host") or not raw.get("port"):
            return {}
        host = str(raw["host"])
        port = int(raw["port"])
        username = str(raw.get("username") or "")
        password = _decrypt(str(raw.get("password_encrypted") or ""))
        auth = ""
        if username or password:
            auth = f"{quote(username, safe='')}:{quote(password, safe='')}@"
        proxy_url = f"http://{auth}{host}:{port}"
        return {
            "HTTP_PROXY": proxy_url,
            "HTTPS_PROXY": proxy_url,
            "http_proxy": proxy_url,
            "https_proxy": proxy_url,
        }
