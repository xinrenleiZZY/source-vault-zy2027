# -*- coding: utf-8 -*-
"""按配置组装数据源与消息出口（CSV / 飞书）。"""
from __future__ import annotations

import os
from pathlib import Path

from .feishu_notify import FeishuNotifier
from .feishu_source import FeishuPlans, FeishuTable
from .notify import ConsoleNotifier, JsonlNotifier, Notifier
from .sources import build_plans, build_table


def _cred(conf: dict, secret_file: str = "") -> str:
    if secret_file:
        return Path(secret_file).read_text(encoding="utf-8-sig").strip()
    env_name = conf.get("secret_env") or "FEISHU_LONGXIA_SECRET"
    return os.environ.get(env_name, "")


def build_sources(cfg, secret_file: str = ""):
    src = cfg.source or {}
    if src.get("type") == "feishu":
        cred = _cred(src, secret_file)
        if not cred:
            raise RuntimeError("缺少飞书凭证：设置 secret_env 或传 --secret-file")
        table = FeishuTable(src["app_id"], cred, src["wiki_token"])
        return table, FeishuPlans(table)

    cfg.table.setdefault("columns", cfg.columns)
    return build_table(cfg.table), build_plans(cfg.plans)


def build_notifier(cfg, dry_run: bool = False, out: str = "", secret_file: str = "") -> Notifier:
    if dry_run:
        return ConsoleNotifier()
    conf = cfg.notify or {}
    kind = conf.get("type") or "console"
    if kind == "feishu":
        cred = _cred(conf, secret_file)
        if not cred:
            raise RuntimeError("缺少飞书凭证：设置 secret_env 或传 --secret-file")
        return FeishuNotifier(conf["app_id"], cred, conf["chat_id"], cfg.open_ids)
    if kind == "jsonl":
        return JsonlNotifier(conf.get("path") or out or "messages.jsonl")
    if out:
        return JsonlNotifier(out)
    return ConsoleNotifier()
