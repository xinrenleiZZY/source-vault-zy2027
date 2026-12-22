# -*- coding: utf-8 -*-
"""运行态存储：有 DATABASE_URL 用 PostgreSQL，否则回退本地文件。

只存一份「今天发过没」的去重状态，单行 payload 足够。
"""
from __future__ import annotations

import json
import os
from pathlib import Path

KEY = "singleton"
TABLE = "it_remind_state"


class StateStore:
    def __init__(self, path: Path, dsn: str | None = None):
        self.path = path
        self.dsn = (dsn if dsn is not None else os.getenv("DATABASE_URL", "")).strip()

    def backend(self) -> str:
        return "postgres" if self.dsn else "file"

    def ping(self) -> bool:
        if self.dsn:
            try:
                self._pg_query("select 1", fetch=False)
                return True
            except Exception:
                return False
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            return os.access(self.path.parent, os.W_OK)
        except Exception:
            return False

    def load(self) -> dict:
        if self.dsn:
            try:
                return self._pg_load()
            except Exception:
                pass  # 远端抖动时退回本地，保证发送不中断
        return self._file_load()

    def save(self, state: dict) -> None:
        if self.dsn:
            try:
                self._pg_save(state)
                return
            except Exception:
                pass
        self._file_save(state)

    # ---------- 文件 ----------
    def _file_load(self) -> dict:
        try:
            return json.loads(self.path.read_text(encoding="utf-8"))
        except Exception:
            return {}

    def _file_save(self, state: dict) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, self.path)

    # ---------- PostgreSQL ----------
    def _connect(self):
        import psycopg2

        return psycopg2.connect(self.dsn, connect_timeout=5)

    def _pg_query(self, sql: str, params=None, fetch: bool = True):
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(sql, params)
                if fetch:
                    return cur.fetchone()
        return None

    def _pg_load(self) -> dict:
        self._ensure_table()
        row = self._pg_query(f"select payload from {TABLE} where key = %s", (KEY,))
        if not row:
            return {}
        payload = row[0]
        return json.loads(payload) if isinstance(payload, str) else (payload or {})

    def _pg_save(self, state: dict) -> None:
        self._ensure_table()
        self._pg_query(
            f"insert into {TABLE} (key, payload, updated_at) values (%s, %s, now()) "
            f"on conflict (key) do update set payload = excluded.payload, updated_at = now()",
            (KEY, json.dumps(state, ensure_ascii=False)),
            fetch=False,
        )

    def _ensure_table(self) -> None:
        self._pg_query(
            f"create table if not exists {TABLE} ("
            "  key text primary key,"
            "  payload jsonb not null,"
            "  updated_at timestamptz not null default now()"
            ")",
            fetch=False,
        )
