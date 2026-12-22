"""飞书机器人账号读取与选择。"""
from __future__ import annotations

import json
import os
from pathlib import Path

import jxspace_storage


def find_settings_file():
    """按部署目录优先级查找 settings.json。"""
    project_dir = os.environ.get("JXSPACE_PROJECT_DIR", "")
    data_dir = os.environ.get("JXSPACE_DATA_DIR", "")
    database_settings = jxspace_storage.path(
        "framework",
        "settings.json",
        local_root=data_dir or "/app/data",
    )
    if database_settings.exists():
        return database_settings
    if jxspace_storage.database_enabled():
        return None
    candidates = [
        os.path.join(data_dir, "settings.json") if data_dir else "",
        os.path.join(project_dir, "jxspace-api", "data", "settings.json")
        if project_dir
        else "",
        os.path.join(project_dir, "settings.json") if project_dir else "",
        "/app/project/jxspace-api/data/settings.json",
        "/app/project/settings.json",
        str(
            Path(__file__).resolve().parents[2]
            / "data"
            / "settings.json"
        ),
    ]
    for candidate in candidates:
        if candidate and os.path.exists(candidate):
            return candidate
    return None


def load_bot_accounts(*, include_secrets: bool = False) -> list[dict]:
    """返回已配置的机器人。

    默认不返回 app_secret，供 API 和前端安全使用。
    """
    settings_file = find_settings_file()
    if not settings_file:
        return []
    try:
        with settings_file.open("r", encoding="utf-8") as file:
            settings = json.load(file)
    except (OSError, ValueError):
        return []

    accounts: list[dict] = []
    seen: set[str] = set()
    for item in settings.get("bot_accounts") or []:
        if not isinstance(item, dict):
            continue
        app_id = str(item.get("app_id") or "").strip()
        app_secret = str(item.get("app_secret") or "")
        if not app_id.startswith("cli_") or app_id in seen:
            continue
        seen.add(app_id)
        account = {
            "app_id": app_id,
            "name": str(item.get("name") or app_id).strip(),
            "is_default": not accounts,
            "configured": bool(app_secret),
        }
        if include_secrets:
            account["app_secret"] = app_secret
        accounts.append(account)
    return accounts


def get_default_bot(*, include_secrets: bool = True) -> dict | None:
    accounts = load_bot_accounts(include_secrets=include_secrets)
    return accounts[0] if accounts else None


def get_bot_by_app_id(
    app_id: str | None,
    *,
    include_secrets: bool = True,
) -> dict | None:
    requested = str(app_id or "").strip()
    accounts = load_bot_accounts(include_secrets=include_secrets)
    if requested:
        for account in accounts:
            if account["app_id"] == requested:
                return account
    return accounts[0] if accounts else None
