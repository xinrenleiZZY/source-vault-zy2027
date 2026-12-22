# -*- coding: utf-8 -*-
"""组装：读配置 + 取密钥 + 建 Feishu/Reminder 单例。"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

from .reminder.feishu import Feishu
from .reminder.service import Reminder

DEFAULT_CONFIG = Path(__file__).resolve().parent.parent / "config.module.json"
_reminder: Reminder | None = None
_probe: dict = {"at": 0.0, "ok": False, "detail": "未探测"}
PROBE_TTL = float(os.getenv("IT_REMIND_PROBE_TTL", "300"))


def config_path() -> Path:
    override = (os.getenv("IT_REMIND_CONFIG") or "").strip()
    return Path(override) if override else DEFAULT_CONFIG


def load_config() -> dict:
    path = config_path()
    if not path.exists():
        raise RuntimeError(f"配置文件不存在：{path}")
    return json.loads(path.read_text(encoding="utf-8"))


def secret_source() -> str:
    """返回密钥来自哪个环境变量名（绝不返回值本身）。"""
    cfg = load_config()
    names = [cfg["source"].get("secret_env"), "IT_REMIND_APP_SECRET", "FEISHU_APP_SECRET"]
    for name in names:
        if name and (os.getenv(name) or "").strip():
            return name
    return ""


def _secret() -> str:
    name = secret_source()
    if not name:
        raise RuntimeError("未找到飞书应用密钥：请设置 IT_REMIND_APP_SECRET")
    return os.environ[name].strip()


def get_reminder() -> Reminder:
    global _reminder
    if _reminder is None:
        cfg = load_config()
        feishu = Feishu(cfg["source"]["app_id"], _secret())
        _reminder = Reminder(cfg, feishu)
    return _reminder


def reset_reminder() -> None:
    global _reminder
    _reminder = None


def probe(reminder: Reminder | None = None) -> dict:
    """真实依赖探针：换令牌 + 读群成员。结果缓存 PROBE_TTL 秒，避免健康检查打爆飞书。"""
    now = time.time()
    if now - _probe["at"] < PROBE_TTL:
        return dict(_probe)
    try:
        target = reminder or get_reminder()
        target.feishu.token()
        members = target.feishu.chat_members(target.cfg["notify"]["chat_id"])
        _probe.update(at=now, ok=True, detail=f"群成员 {len(members)} 人")
    except Exception as exc:
        _probe.update(at=now, ok=False, detail=f"{type(exc).__name__}: {exc}")
    return dict(_probe)


def storage_ready() -> bool:
    """运行态存储：有 DATABASE_URL 时探 PostgreSQL，否则探本地目录可写。"""
    try:
        return get_reminder().store.ping()
    except Exception:
        return False


def storage_backend() -> str:
    try:
        return get_reminder().store.backend()
    except Exception:
        return "unknown"
