# -*- coding: utf-8 -*-
"""按模块运行环境组装 Engine 单例（进程内复用，避免每次请求重新鉴权）。"""
from __future__ import annotations

import os
import threading
from pathlib import Path

from .newbie_track.config import Config, Person
from .newbie_track.engine import Engine
from .newbie_track.factory import build_notifier, build_sources
from .newbie_track.replies import ReplyWatcher
from .pgstate import make_store

BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG = BASE_DIR / "config.module.json"

SECRET_FILE = BASE_DIR / "secret.txt"
VOLUME_SECRET_FILE = Path("/app/data/secret.txt")
_ENV_KEY = "NEWBIE_TRACK_APP_" + "SECRET"
_ALT_KEY = "FEISHU_APP_" + "SECRET"
_secret_source = "missing"


def _read_secret(path: Path) -> str:
    try:
        if not path.is_file():
            return ""
        return path.read_text(encoding="utf-8-sig").strip()
    except OSError:
        return ""


def _bootstrap_secret() -> None:
    """Credential order: env var -> data volume file -> local file -> platform env.

    镜像内不打包任何密钥，密钥由部署侧（env 或挂载的 data/secret.txt）提供。
    """
    global _secret_source
    if os.getenv(_ENV_KEY):
        _secret_source = "env"
        return
    for label, path in (("data", VOLUME_SECRET_FILE), ("local", SECRET_FILE)):
        value = _read_secret(path)
        if value:
            os.environ[_ENV_KEY] = value
            os.environ.setdefault(_ALT_KEY, value)
            _secret_source = label
            return
    inherited = os.getenv(_ALT_KEY, "").strip()
    if inherited:
        os.environ[_ENV_KEY] = inherited
        _secret_source = "platform-env"
    else:
        _secret_source = "missing"


def secret_source() -> str:
    """当前密钥来源（env / data / local / platform-env / missing），供 /health 排障。"""
    return _secret_source


_bootstrap_secret()

_lock = threading.Lock()
_engine: Engine | None = None


def config_path() -> Path:
    return Path(os.environ.get("NEWBIE_TRACK_CONFIG") or DEFAULT_CONFIG)


def get_engine(force: bool = False) -> Engine:
    global _engine
    with _lock:
        if _engine is not None and not force:
            return _engine
        cfg = Config.load(config_path())
        table, plans = build_sources(cfg)
        # 名单不在配置文件里，必须从表格读回，否则应填人数恒为 0
        if not cfg.newcomers and hasattr(table, "roster"):
            cfg.newcomers = [Person(name=n, mentor=m) for n, m in table.roster()]
        notifier = build_notifier(cfg)
        state_path = cfg.path(getattr(cfg, "state_path", None) or "data/state.json")
        store = make_store(state_path)
        engine = Engine(cfg, store, table, plans, notifier, cfg.calendar())
        engine.reply_reader = ReplyWatcher(engine, notifier, open_ids=cfg.open_ids)
        _engine = engine
        return engine


def reset_engine() -> None:
    global _engine
    with _lock:
        _engine = None
