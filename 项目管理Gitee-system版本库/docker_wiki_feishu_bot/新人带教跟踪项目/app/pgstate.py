# -*- coding: utf-8 -*-
"""状态存储：优先 PostgreSQL，无 DATABASE_URL 时回退本地 JSON。

接口与 newbie_track.state.StateStore 完全一致，Engine 无需改动。
"""
from __future__ import annotations

import json
import os

from sqlalchemy import create_engine, text

from .newbie_track.state import StateStore

DDL = """
CREATE TABLE IF NOT EXISTS newbie_track_state (
    id text PRIMARY KEY,
    payload jsonb NOT NULL,
    updated_at timestamptz NOT NULL DEFAULT now()
)
"""


class PgStateStore(StateStore):
    """把 state 整体存成一行 JSONB，避免引入额外 ORM 模型。"""

    def __init__(self, url: str, path, persist: bool = True):
        self.url = url
        self._engine = create_engine(url, pool_pre_ping=True, future=True)
        self._ready = False
        super().__init__(path, persist)

    def _ensure(self) -> None:
        if self._ready:
            return
        with self._engine.begin() as conn:
            conn.execute(text(DDL))
        self._ready = True

    def load(self) -> None:
        self._ensure()
        with self._engine.begin() as conn:
            row = conn.execute(
                text("SELECT payload FROM newbie_track_state WHERE id = 'default'")
            ).first()
        if not row:
            return
        raw = row[0]
        if isinstance(raw, str):
            raw = json.loads(raw)
        for key in ("slots", "asks", "seen"):
            if key in raw:
                self.data[key] = raw[key]
        if not isinstance(self.data["seen"], list):
            self.data["seen"] = list(self.data["seen"] or [])

    def save(self) -> None:
        if not self.persist:
            return
        payload = json.dumps(self.data, ensure_ascii=False)
        with self._engine.begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO newbie_track_state (id, payload, updated_at) "
                    "VALUES ('default', CAST(:p AS jsonb), now()) "
                    "ON CONFLICT (id) DO UPDATE "
                    "SET payload = EXCLUDED.payload, updated_at = now()"
                ),
                {"p": payload},
            )

    def ping(self) -> bool:
        try:
            with self._engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            return True
        except Exception:
            return False


def make_store(path):
    url = os.environ.get("DATABASE_URL", "").strip()
    if url:
        return PgStateStore(url, path)
    return StateStore(path)
