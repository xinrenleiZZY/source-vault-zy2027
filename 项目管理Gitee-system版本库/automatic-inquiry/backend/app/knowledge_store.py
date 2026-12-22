"""宿主侧知识库：PostgreSQL 定义库 + 原子运行时快照。

本模块只由宿主代理或原生单体进程调用。容器里的 API 不会直接连接 PostgreSQL，
而是通过宿主代理访问，避免 Docker 跨网络写入和文件权限不一致。
"""

from __future__ import annotations

import contextlib
import json
import os
import re
import tempfile
import time
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Iterator

import psycopg2
from psycopg2.extras import RealDictCursor

from . import config

RULE_KINDS = {"faq", "redline"}
FAQ_ACTIONS = {"auto_reply", "human", "block", "ignore", "drop"}
REDLINE_ACTIONS = {"human", "block"}
RISK_LEVELS = {"low", "medium", "high"}
ACTION_FALLBACKS = {"human", "block"}
ID_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_.-]{1,79}$")
PLACEHOLDER_RE = re.compile(r"\{([a-z_]+)\}", re.I)


class KnowledgeError(ValueError):
    """可安全返回给接口层的知识库业务错误。"""


def _dsn() -> str:
    if config.KB_DATABASE_URL:
        return config.KB_DATABASE_URL
    return (
        f"host={config.KB_DB_HOST} port={config.KB_DB_PORT} "
        f"dbname={config.KB_DB_NAME} user={config.KB_DB_USER} "
        f"password={config.KB_DB_PASSWORD} connect_timeout=5"
    )


@contextlib.contextmanager
def connect() -> Iterator["PGConnection"]:
    raw = psycopg2.connect(_dsn(), cursor_factory=RealDictCursor)
    conn = PGConnection(raw)
    try:
        raw.autocommit = False
        yield conn
    finally:
        raw.close()


class PGConnection:
    """psycopg2 的极小 execute 适配层，避免每条 SQL 都手写 cursor。"""

    def __init__(self, raw) -> None:
        self.raw = raw

    def execute(self, query: str, params=None):
        cur = self.raw.cursor()
        cur.execute(query, params)
        return cur

    def commit(self) -> None:
        self.raw.commit()

    def rollback(self) -> None:
        self.raw.rollback()

    def close(self) -> None:
        self.raw.close()


SCHEMA = """
CREATE TABLE IF NOT EXISTS kb_rule (
    id                    TEXT PRIMARY KEY,
    kind                  TEXT NOT NULL CHECK (kind IN ('faq','redline')),
    intent                TEXT NOT NULL DEFAULT '',
    match_any             JSONB NOT NULL DEFAULT '[]'::jsonb,
    action                TEXT NOT NULL,
    risk_level            TEXT NOT NULL DEFAULT 'low',
    required_slots        JSONB NOT NULL DEFAULT '[]'::jsonb,
    template              TEXT NOT NULL DEFAULT '',
    reason                TEXT NOT NULL DEFAULT '',
    max_auto_replies      INTEGER,
    on_missing            TEXT NOT NULL DEFAULT '',
    on_repeat             TEXT NOT NULL DEFAULT '',
    exact_template_only   BOOLEAN NOT NULL DEFAULT FALSE,
    enabled               BOOLEAN NOT NULL DEFAULT TRUE,
    archived              BOOLEAN NOT NULL DEFAULT FALSE,
    priority              INTEGER NOT NULL DEFAULT 100,
    sort_order            INTEGER NOT NULL DEFAULT 100,
    created_at            TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at            TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_by            TEXT NOT NULL DEFAULT ''
);

CREATE INDEX IF NOT EXISTS idx_kb_rule_active
    ON kb_rule(kind, archived, enabled, priority, sort_order);

CREATE TABLE IF NOT EXISTS kb_section_item (
    section      TEXT NOT NULL,
    item_key     TEXT NOT NULL,
    value_json   JSONB NOT NULL,
    sort_order   INTEGER NOT NULL DEFAULT 100,
    updated_at   TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_by   TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (section, item_key)
);

CREATE TABLE IF NOT EXISTS kb_state (
    singleton                     BOOLEAN PRIMARY KEY DEFAULT TRUE CHECK (singleton),
    draft_revision                BIGINT NOT NULL DEFAULT 1,
    active_revision_id            BIGINT,
    last_published_draft_revision BIGINT,
    updated_at                    TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
INSERT INTO kb_state(singleton) VALUES (TRUE) ON CONFLICT DO NOTHING;

CREATE TABLE IF NOT EXISTS kb_revision (
    id                BIGSERIAL PRIMARY KEY,
    revision_no       BIGINT NOT NULL UNIQUE,
    version           TEXT NOT NULL,
    snapshot_json     JSONB NOT NULL,
    sop_snapshot_json JSONB NOT NULL,
    source_revision   BIGINT,
    created_by        TEXT NOT NULL DEFAULT '',
    note              TEXT NOT NULL DEFAULT '',
    created_at        TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS kb_publish_request (
    id                  TEXT PRIMARY KEY,
    safe_scope          TEXT NOT NULL CHECK (safe_scope IN ('job','flow')),
    status              TEXT NOT NULL CHECK (status IN ('pending','applying','applied','failed','canceled')),
    snapshot_json       JSONB NOT NULL,
    sop_snapshot_json   JSONB NOT NULL,
    source_revision     BIGINT NOT NULL,
    requested_by        TEXT NOT NULL DEFAULT '',
    note                TEXT NOT NULL DEFAULT '',
    error               TEXT NOT NULL DEFAULT '',
    active_revision_id  BIGINT,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    applied_at          TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS idx_kb_publish_pending
    ON kb_publish_request(status, created_at);

CREATE TABLE IF NOT EXISTS kb_audit (
    id          BIGSERIAL PRIMARY KEY,
    at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    actor       TEXT NOT NULL DEFAULT '',
    action      TEXT NOT NULL,
    target      TEXT NOT NULL DEFAULT '',
    detail      JSONB NOT NULL DEFAULT '{}'::jsonb,
    result      TEXT NOT NULL DEFAULT ''
);
"""


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def _row_value(value: Any) -> Any:
    if isinstance(value, datetime):
        return value.isoformat()
    return value


def _audit(conn, actor: str, action: str, target: str, detail: Any = None,
           result: str = "ok") -> None:
    conn.execute(
        """
        INSERT INTO kb_audit(actor, action, target, detail, result)
        VALUES (%s,%s,%s,%s::jsonb,%s)
        """,
        (actor or "", action, target, _json(detail or {}), result),
    )


def _bump_draft(conn) -> int:
    row = conn.execute(
        """
        UPDATE kb_state SET draft_revision=draft_revision+1, updated_at=NOW()
        WHERE singleton=TRUE RETURNING draft_revision
        """
    ).fetchone()
    return int(row["draft_revision"])


def _check_expected_revision(conn, expected: int | None) -> None:
    if expected is None:
        return
    current = int(get_state(conn)["draft_revision"])
    if int(expected) != current:
        raise KnowledgeError(
            f"草稿已被其他操作更新（页面 r{expected}，当前 r{current}），请刷新后重试"
        )


def _read_json(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def _section_rows(data: dict, section: str, values: list[Any]) -> list[tuple]:
    rows = []
    for i, value in enumerate(values):
        key = str(value.get("id") or value.get("key") or f"{section}-{i + 1}") if isinstance(value, dict) else f"{section}-{i + 1}"
        rows.append((section, key, _json(value), i * 10, ""))
    return rows


def _seed(conn) -> None:
    exists = conn.execute("SELECT COUNT(*) AS n FROM kb_rule").fetchone()["n"]
    if int(exists):
        return
    kb = _read_json(config.KB_RUNTIME_FILE)
    sop = _read_json(config.SOP_RUNTIME_FILE)
    if not kb:
        raise KnowledgeError(f"知识库种子文件不存在或无法解析：{config.KB_RUNTIME_FILE}")

    now = datetime.now()
    for kind, key in (("faq", "faq_rules"), ("redline", "redlines")):
        for i, rule in enumerate(kb.get(key) or []):
            clean = validate_rule({**rule, "kind": kind}, partial=False)
            conn.execute(
                """
                INSERT INTO kb_rule(
                    id,kind,intent,match_any,action,risk_level,required_slots,template,
                    reason,max_auto_replies,on_missing,on_repeat,exact_template_only,
                    enabled,archived,priority,sort_order,created_at,updated_at,updated_by
                ) VALUES (
                    %(id)s,%(kind)s,%(intent)s,%(match_any)s::jsonb,%(action)s,%(risk_level)s,
                    %(required_slots)s::jsonb,%(template)s,%(reason)s,%(max_auto_replies)s,
                    %(on_missing)s,%(on_repeat)s,%(exact_template_only)s,TRUE,FALSE,
                    %(priority)s,%(sort_order)s,NOW(),NOW(),'migration'
                )
                """,
                {
                    **clean,
                    "match_any": _json(clean["match_any"]),
                    "required_slots": _json(clean["required_slots"]),
                    "priority": 100,
                    "sort_order": i * 10,
                },
            )

    section_values: list[tuple[str, str, Any, int]] = []
    for section, key in (
        ("principle", "principles"),
        ("parsing_rule", "parsing_rules"),
    ):
        for i, value in enumerate(kb.get(key) or []):
            section_values.append((section, f"{section}-{i + 1}", value, i * 10))
    for key, value in (kb.get("field_mappings") or {}).items():
        section_values.append(("field_mapping", str(key), value, 0))
    for key, value in (kb.get("guards") or {}).items():
        section_values.append(("guard", str(key), value, 0))
    section_values.extend([
        ("kb_meta", "version", kb.get("version") or "", 0),
        ("kb_meta", "source", kb.get("source") or "", 0),
    ])

    for section, item_key, value, order in section_values:
        conn.execute(
            """
            INSERT INTO kb_section_item(section,item_key,value_json,sort_order,updated_by)
            VALUES (%s,%s,%s::jsonb,%s,'migration')
            """,
            (section, item_key, _json(value), int(order)),
        )

    for section, key in (
        ("sop_required_field", "required_fields"),
        ("sop_judgment_rule", "judgment_rules"),
        ("sop_exception", "exceptions"),
    ):
        for i, value in enumerate(sop.get(key) or []):
            item_key = (
                str(value.get("key") or value.get("id"))
                if isinstance(value, dict) and (value.get("key") or value.get("id"))
                else f"{section}-{i + 1}"
            )
            conn.execute(
                """
                INSERT INTO kb_section_item(section,item_key,value_json,sort_order,updated_by)
                VALUES (%s,%s,%s::jsonb,%s,'migration')
                """,
                (section, item_key, _json(value), i * 10),
            )
    if sop.get("evidence_rule"):
        conn.execute(
            """
            INSERT INTO kb_section_item(section,item_key,value_json,sort_order,updated_by)
            VALUES ('sop_evidence_rule','evidence_rule',%s::jsonb,0,'migration')
            """,
            (_json(sop["evidence_rule"]),),
        )
    for key in ("_说明", "_来源", "version", "updated"):
        if key in sop:
            conn.execute(
                """
                INSERT INTO kb_section_item(section,item_key,value_json,sort_order,updated_by)
                VALUES ('sop_meta',%s,%s::jsonb,0,'migration')
                """,
                (key, _json(sop[key])),
            )
    _audit(conn, "migration", "kb.seed", "all", {
        "kb_file": str(config.KB_RUNTIME_FILE),
        "sop_file": str(config.SOP_RUNTIME_FILE),
        "at": int(time.time() * 1000),
    })


def init_db() -> dict:
    """建表并只在空库导入现有 JSON。返回初始化摘要。"""
    with connect() as conn:
        conn.execute(SCHEMA)
        _seed(conn)
        # 迁移时首次导入的旧规则保持与历史匹配口径一致：
        # 默认优先级全部相同，再按命中词长度选最具体规则。用户显式设置过
        # priority 的规则会更新 updated_by，不会被这里改写。
        conn.execute(
            "UPDATE kb_rule SET priority=100 "
            "WHERE updated_by='migration' AND priority<>100"
        )
        conn.commit()
        state = get_state(conn=conn)
        counts = conn.execute(
            "SELECT kind, COUNT(*) AS n FROM kb_rule WHERE NOT archived GROUP BY kind"
        ).fetchall()
    return {
        "ok": True,
        "state": state,
        "counts": {str(r["kind"]): int(r["n"]) for r in counts},
    }


def validate_rule(raw: dict, *, partial: bool = False) -> dict:
    data = dict(raw or {})
    required_top = ("id", "kind", "action")
    if not partial:
        missing = [k for k in required_top if not str(data.get(k) or "").strip()]
        if missing:
            raise KnowledgeError("缺少必填字段：" + "、".join(missing))

    rid = str(data.get("id") or "").strip()
    if rid and not ID_RE.fullmatch(rid):
        raise KnowledgeError("规则 ID 只能包含字母、数字、点、下划线和短横线，且必须以字母开头")
    kind = str(data.get("kind") or "").strip().lower()
    if kind and kind not in RULE_KINDS:
        raise KnowledgeError("kind 只能是 faq / redline")

    match_any = data.get("match_any")
    if match_any is None:
        match_any = []
    if not isinstance(match_any, list):
        raise KnowledgeError("match_any 必须是字符串数组")
    match_any = list(dict.fromkeys(str(x).strip() for x in match_any if str(x).strip()))
    if not partial and not match_any:
        raise KnowledgeError("至少需要一个触发词")

    required_slots = data.get("required_slots")
    if required_slots is None:
        required_slots = []
    if not isinstance(required_slots, list):
        raise KnowledgeError("required_slots 必须是字符串数组")
    required_slots = list(dict.fromkeys(str(x).strip() for x in required_slots if str(x).strip()))

    action = str(data.get("action") or "").strip().lower()
    allowed = REDLINE_ACTIONS if kind == "redline" else FAQ_ACTIONS
    if action and action not in allowed:
        raise KnowledgeError(f"{kind or '规则'} 不支持动作：{action}")
    risk = str(data.get("risk_level") or "low").strip().lower()
    if risk not in RISK_LEVELS:
        raise KnowledgeError("risk_level 只能是 low / medium / high")
    template = str(data.get("template") or "").strip()
    reason = str(data.get("reason") or "").strip()
    if action == "auto_reply":
        if not template:
            raise KnowledgeError("固定回复规则必须填写 template")
        slots = set(required_slots)
        missing_slots = sorted({x for x in PLACEHOLDER_RE.findall(template) if x not in slots})
        if missing_slots:
            raise KnowledgeError("模板槽位必须在 required_slots 中：" + "、".join(missing_slots))
    if action in {"human", "block", "ignore", "drop"} and not reason:
        raise KnowledgeError(f"动作 {action} 必须填写原因")

    max_auto = data.get("max_auto_replies")
    if max_auto in ("", None):
        max_auto = None
    else:
        try:
            max_auto = int(max_auto)
        except (TypeError, ValueError) as exc:
            raise KnowledgeError("max_auto_replies 必须是整数") from exc
        if max_auto < 0 or max_auto > 20:
            raise KnowledgeError("max_auto_replies 必须在 0-20 之间")

    on_missing = str(data.get("on_missing") or "").strip().lower()
    on_repeat = str(data.get("on_repeat") or "").strip().lower()
    for label, value in (("on_missing", on_missing), ("on_repeat", on_repeat)):
        if value and value not in ACTION_FALLBACKS:
            raise KnowledgeError(f"{label} 只能是 human / block")

    priority = data.get("priority", 100)
    sort_order = data.get("sort_order", 100)
    try:
        priority = int(priority)
        sort_order = int(sort_order)
    except (TypeError, ValueError) as exc:
        raise KnowledgeError("priority / sort_order 必须是整数") from exc

    return {
        "id": rid,
        "kind": kind,
        "intent": str(data.get("intent") or "").strip(),
        "match_any": match_any,
        "action": action,
        "risk_level": risk,
        "required_slots": required_slots,
        "template": template,
        "reason": reason,
        "max_auto_replies": max_auto,
        "on_missing": on_missing,
        "on_repeat": on_repeat,
        "exact_template_only": bool(data.get("exact_template_only", False)),
        "priority": priority,
        "sort_order": sort_order,
    }


def _rule_from_row(row: dict) -> dict:
    out = {
        "id": row["id"],
        "kind": row["kind"],
        "intent": row["intent"],
        "match_any": row["match_any"] or [],
        "action": row["action"],
        "risk_level": row["risk_level"],
        "required_slots": row["required_slots"] or [],
        "enabled": bool(row["enabled"]),
        "archived": bool(row["archived"]),
        "priority": int(row["priority"]),
        "sort_order": int(row["sort_order"]),
        "updated_at": _row_value(row["updated_at"]),
        "updated_by": row["updated_by"],
    }
    for key in (
        "template", "reason", "max_auto_replies", "on_missing", "on_repeat",
        "exact_template_only",
    ):
        value = row.get(key)
        if value is not None and value != "" and not (
            key == "exact_template_only" and value is False
        ):
            out[key] = value
    return out


def get_state(conn=None) -> dict:
    own = conn is None
    if own:
        conn = PGConnection(psycopg2.connect(_dsn(), cursor_factory=RealDictCursor))
    try:
        state = conn.execute(
            """
            SELECT s.*, r.version AS active_version, r.created_at AS active_published_at
              FROM kb_state s
              LEFT JOIN kb_revision r ON r.id=s.active_revision_id
             WHERE s.singleton=TRUE
            """
        ).fetchone() or {}
        return {
            **{k: _row_value(v) for k, v in state.items()},
            "has_unpublished_changes": (
                state.get("draft_revision") != state.get("last_published_draft_revision")
            ),
        }
    finally:
        if own:
            conn.close()


def list_rules(*, include_archived: bool = False, kind: str | None = None) -> list[dict]:
    clauses = []
    args: list[Any] = []
    if not include_archived:
        clauses.append("NOT archived")
    if kind:
        clauses.append("kind=%s")
        args.append(kind)
    where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    with connect() as conn:
        rows = conn.execute(
            f"SELECT * FROM kb_rule {where} ORDER BY kind, priority, sort_order, id",
            args,
        ).fetchall()
    return [_rule_from_row(dict(r)) for r in rows]


def get_rule(rule_id: str, *, include_archived: bool = True) -> dict | None:
    with connect() as conn:
        row = conn.execute("SELECT * FROM kb_rule WHERE id=%s", (rule_id,)).fetchone()
    if not row or (not include_archived and row["archived"]):
        return None
    return _rule_from_row(dict(row))


def save_rule(raw: dict, *, actor: str, create: bool = False,
              expected_revision: int | None = None) -> dict:
    clean = validate_rule(raw, partial=not create)
    rid = str(raw.get("id") or "").strip()
    if not rid:
        raise KnowledgeError("修改规则时 id 不能为空")
    with connect() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(20261028)")
        _check_expected_revision(conn, expected_revision)
        old = conn.execute("SELECT * FROM kb_rule WHERE id=%s FOR UPDATE", (rid,)).fetchone()
        if create and old:
            raise KnowledgeError(f"规则 ID 已存在：{rid}")
        if not create and not old:
            raise KnowledgeError(f"规则不存在：{rid}")
        merged = {
            **({"id": rid, "kind": old["kind"], **dict(old)} if old else {}),
            **clean,
        }
        if old and str(merged.get("kind")) != old["kind"]:
            raise KnowledgeError("规则创建后不能修改 kind；请新建规则")
        validate_rule(merged, partial=False)
        values = {
            **merged,
            "id": rid,
            "match_any": _json(merged["match_any"]),
            "required_slots": _json(merged["required_slots"]),
            "actor": actor,
        }
        if create:
            conn.execute(
                """
                INSERT INTO kb_rule(
                    id,kind,intent,match_any,action,risk_level,required_slots,template,
                    reason,max_auto_replies,on_missing,on_repeat,exact_template_only,
                    enabled,archived,priority,sort_order,updated_by
                ) VALUES (
                    %(id)s,%(kind)s,%(intent)s,%(match_any)s::jsonb,%(action)s,%(risk_level)s,
                    %(required_slots)s::jsonb,%(template)s,%(reason)s,%(max_auto_replies)s,
                    %(on_missing)s,%(on_repeat)s,%(exact_template_only)s,TRUE,FALSE,
                    %(priority)s,%(sort_order)s,%(actor)s
                )
                """,
                values,
            )
        else:
            conn.execute(
                """
                UPDATE kb_rule SET
                  intent=%(intent)s, match_any=%(match_any)s::jsonb, action=%(action)s,
                  risk_level=%(risk_level)s, required_slots=%(required_slots)s::jsonb,
                  template=%(template)s, reason=%(reason)s,
                  max_auto_replies=%(max_auto_replies)s, on_missing=%(on_missing)s,
                  on_repeat=%(on_repeat)s, exact_template_only=%(exact_template_only)s,
                  priority=%(priority)s, sort_order=%(sort_order)s,
                  updated_at=NOW(), updated_by=%(actor)s
                WHERE id=%(id)s
                """,
                values,
            )
        rev = _bump_draft(conn)
        _audit(conn, actor, "rule.create" if create else "rule.update", rid,
               {"before": _rule_from_row(dict(old)) if old else None,
                "after": _rule_from_row({**dict(old or {}), **values, "updated_at": datetime.now(),
                                          "updated_by": actor}) if old else values})
        conn.commit()
        row = conn.execute("SELECT * FROM kb_rule WHERE id=%s", (rid,)).fetchone()
        result = _rule_from_row(dict(row))
        result["draft_revision"] = rev
        return result


def set_rule_archived(rule_id: str, *, archived: bool, actor: str,
                      reason: str = "", expected_revision: int | None = None) -> dict:
    with connect() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(20261028)")
        _check_expected_revision(conn, expected_revision)
        row = conn.execute("SELECT * FROM kb_rule WHERE id=%s FOR UPDATE", (rule_id,)).fetchone()
        if not row:
            raise KnowledgeError(f"规则不存在：{rule_id}")
        conn.execute(
            """
            UPDATE kb_rule SET archived=%s, enabled=%s,
              updated_at=NOW(), updated_by=%s WHERE id=%s
            """,
            (bool(archived), not bool(archived), actor, rule_id),
        )
        rev = _bump_draft(conn)
        _audit(conn, actor, "rule.archive" if archived else "rule.restore", rule_id,
               {"archived": bool(archived), "reason": reason})
        conn.commit()
        saved = conn.execute("SELECT * FROM kb_rule WHERE id=%s", (rule_id,)).fetchone()
    out = _rule_from_row(dict(saved))
    out["draft_revision"] = rev
    return out


def delete_rule_draft(rule_id: str, *, actor: str, reason: str = "") -> dict:
    """物理删除只允许已经归档的草稿规则。"""
    with connect() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(20261028)")
        row = conn.execute("SELECT * FROM kb_rule WHERE id=%s FOR UPDATE", (rule_id,)).fetchone()
        if not row:
            raise KnowledgeError(f"规则不存在：{rule_id}")
        if not row["archived"]:
            raise KnowledgeError("生产规则只能先归档；再次确认后才能彻底删除")
        conn.execute("DELETE FROM kb_rule WHERE id=%s", (rule_id,))
        rev = _bump_draft(conn)
        _audit(conn, actor, "rule.delete", rule_id,
               {"before": _rule_from_row(dict(row)), "reason": reason})
        conn.commit()
    return {"deleted": True, "id": rule_id, "draft_revision": rev}


def list_sections() -> list[dict]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT * FROM kb_section_item ORDER BY section, sort_order, item_key"
        ).fetchall()
    return [
        {
            "section": r["section"],
            "item_key": r["item_key"],
            "value": r["value_json"],
            "sort_order": int(r["sort_order"]),
            "updated_at": _row_value(r["updated_at"]),
            "updated_by": r["updated_by"],
        }
        for r in rows
    ]


def update_section_item(section: str, item_key: str, value: Any, *,
                        sort_order: int = 100, actor: str = "",
                        expected_revision: int | None = None) -> dict:
    if not section.strip() or not item_key.strip():
        raise KnowledgeError("section / item_key 不能为空")
    with connect() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(20261028)")
        _check_expected_revision(conn, expected_revision)
        old = conn.execute(
            "SELECT * FROM kb_section_item WHERE section=%s AND item_key=%s FOR UPDATE",
            (section, item_key),
        ).fetchone()
        conn.execute(
            """
            INSERT INTO kb_section_item(section,item_key,value_json,sort_order,updated_by)
            VALUES (%s,%s,%s::jsonb,%s,%s)
            ON CONFLICT(section,item_key) DO UPDATE SET
              value_json=excluded.value_json, sort_order=excluded.sort_order,
              updated_at=NOW(), updated_by=excluded.updated_by
            """,
            (section, item_key, _json(value), int(sort_order), actor),
        )
        rev = _bump_draft(conn)
        _audit(conn, actor, "section.update", f"{section}/{item_key}",
               {"before": old["value_json"] if old else None, "after": value})
        conn.commit()
    return {
        "section": section, "item_key": item_key, "value": value,
        "draft_revision": rev,
    }


def build_snapshot(conn=None, *, meta_kind: str = "draft") -> tuple[dict, dict]:
    own = conn is None
    if own:
        conn = PGConnection(psycopg2.connect(_dsn(), cursor_factory=RealDictCursor))
    try:
        state = get_state(conn)
        rule_rows = conn.execute(
            """
            SELECT * FROM kb_rule
             WHERE archived=FALSE AND enabled=TRUE
             ORDER BY kind, priority, sort_order, id
            """
        ).fetchall()
        sections = conn.execute(
            "SELECT * FROM kb_section_item ORDER BY section, sort_order, item_key"
        ).fetchall()
        grouped: dict[str, list] = {}
        for row in sections:
            grouped.setdefault(str(row["section"]), []).append(row)

        rules = [_rule_from_row(dict(r)) for r in rule_rows]
        faq = []
        redlines = []
        for rule in rules:
            clean = {k: v for k, v in rule.items() if k not in {
                "kind", "enabled", "archived", "updated_at", "updated_by", "sort_order",
            }}
            (redlines if rule["kind"] == "redline" else faq).append(clean)

        kb_meta = {str(r["item_key"]): r["value_json"] for r in grouped.get("kb_meta", [])}
        sop_meta = {str(r["item_key"]): r["value_json"] for r in grouped.get("sop_meta", [])}
        snapshot = {
            "_meta": {
                "kind": meta_kind,
                "draft_revision": int(state["draft_revision"]),
                "generated_at": int(time.time() * 1000),
            },
            "version": str(kb_meta.get("version") or "draft"),
            "source": str(kb_meta.get("source") or "PostgreSQL"),
            "principles": [r["value_json"] for r in grouped.get("principle", [])],
            "faq_rules": faq,
            "redlines": redlines,
            "field_mappings": {
                str(r["item_key"]): r["value_json"] for r in grouped.get("field_mapping", [])
            },
            "parsing_rules": [r["value_json"] for r in grouped.get("parsing_rule", [])],
            "guards": {
                str(r["item_key"]): r["value_json"] for r in grouped.get("guard", [])
            },
        }
        sop = {
            "_meta": {
                "kind": meta_kind,
                "draft_revision": int(state["draft_revision"]),
                "generated_at": int(time.time() * 1000),
            },
            **sop_meta,
            "required_fields": [r["value_json"] for r in grouped.get("sop_required_field", [])],
            "judgment_rules": [r["value_json"] for r in grouped.get("sop_judgment_rule", [])],
            "exceptions": [r["value_json"] for r in grouped.get("sop_exception", [])],
            "evidence_rule": (
                grouped.get("sop_evidence_rule", [{}])[0].get("value_json", {})
                if grouped.get("sop_evidence_rule") else {}
            ),
        }
        return snapshot, sop
    finally:
        if own:
            conn.close()


def draft_catalog() -> dict:
    snapshot, _ = build_snapshot(meta_kind="draft")
    return snapshot


def _atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_name, path)
    finally:
        try:
            os.unlink(tmp_name)
        except FileNotFoundError:
            pass


def write_runtime_snapshots(snapshot: dict, sop_snapshot: dict) -> dict:
    _atomic_write(config.KB_RUNTIME_FILE, json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n")
    _atomic_write(config.SOP_RUNTIME_FILE, json.dumps(sop_snapshot, ensure_ascii=False, indent=2) + "\n")
    return {
        "kb_file": str(config.KB_RUNTIME_FILE),
        "sop_file": str(config.SOP_RUNTIME_FILE),
        "kb_revision": (snapshot.get("_meta") or {}).get("revision_no"),
        "sop_revision": (sop_snapshot.get("_meta") or {}).get("revision_no"),
    }


def create_publish_request(*, safe_scope: str, actor: str, note: str = "") -> dict:
    if safe_scope not in {"job", "flow"}:
        raise KnowledgeError("safe_scope 只能是 job / flow")
    with connect() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(20261028)")
        snapshot, sop = build_snapshot(conn, meta_kind="pending")
        state = get_state(conn)
        request_id = "kbp_" + uuid.uuid4().hex[:16]
        conn.execute(
            """
            INSERT INTO kb_publish_request(
                id,safe_scope,status,snapshot_json,sop_snapshot_json,
                source_revision,requested_by,note
            ) VALUES (%s,%s,'pending',%s::jsonb,%s::jsonb,%s,%s,%s)
            """,
            (request_id, safe_scope, _json(snapshot), _json(sop),
             int(state["draft_revision"]), actor, note),
        )
        _audit(conn, actor, "publish.request", request_id,
               {"safe_scope": safe_scope, "source_revision": state["draft_revision"],
                "note": note})
        conn.commit()
    return get_publish_request(request_id) or {}


def get_publish_request(request_id: str) -> dict | None:
    with connect() as conn:
        row = conn.execute(
            "SELECT * FROM kb_publish_request WHERE id=%s", (request_id,)
        ).fetchone()
    if not row:
        return None
    data = dict(row)
    for key in ("created_at", "updated_at", "applied_at"):
        data[key] = _row_value(data[key])
    data.pop("snapshot_json", None)
    data.pop("sop_snapshot_json", None)
    return data


def list_publish_requests(*, status: str | None = None, limit: int = 50) -> list[dict]:
    sql_text = "SELECT * FROM kb_publish_request"
    args: list[Any] = []
    if status:
        sql_text += " WHERE status=%s"
        args.append(status)
    sql_text += " ORDER BY created_at DESC LIMIT %s"
    args.append(max(1, min(200, int(limit))))
    with connect() as conn:
        rows = conn.execute(sql_text, args).fetchall()
    out = []
    for row in rows:
        data = dict(row)
        data.pop("snapshot_json", None)
        data.pop("sop_snapshot_json", None)
        for key in ("created_at", "updated_at", "applied_at"):
            data[key] = _row_value(data[key])
        out.append(data)
    return out


def cancel_publish_request(request_id: str, *, actor: str, reason: str = "") -> dict:
    with connect() as conn:
        row = conn.execute(
            "SELECT * FROM kb_publish_request WHERE id=%s FOR UPDATE", (request_id,)
        ).fetchone()
        if not row:
            raise KnowledgeError("发布申请不存在")
        if row["status"] != "pending":
            raise KnowledgeError(f"当前状态不能取消：{row['status']}")
        conn.execute(
            "UPDATE kb_publish_request SET status='canceled',error=%s,updated_at=NOW() WHERE id=%s",
            (reason or "用户取消", request_id),
        )
        _audit(conn, actor, "publish.cancel", request_id, {"reason": reason})
        conn.commit()
    return get_publish_request(request_id) or {}


def apply_publish_request(request_id: str, *, actor: str = "") -> dict:
    """在调用方已经取得队列安全点后执行。数据库事务与文件替换同时校验。"""
    old_kb = config.KB_RUNTIME_FILE.read_bytes() if config.KB_RUNTIME_FILE.exists() else None
    old_sop = config.SOP_RUNTIME_FILE.read_bytes() if config.SOP_RUNTIME_FILE.exists() else None
    with connect() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(20261028)")
        req = conn.execute(
            "SELECT * FROM kb_publish_request WHERE id=%s FOR UPDATE", (request_id,)
        ).fetchone()
        if not req:
            raise KnowledgeError("发布申请不存在")
        if req["status"] != "pending":
            raise KnowledgeError(f"发布申请状态不是 pending：{req['status']}")
        next_no = int(conn.execute(
            "SELECT COALESCE(MAX(revision_no),0)+1 AS n FROM kb_revision"
        ).fetchone()["n"])
        version = f"{datetime.now().strftime('%Y.%m.%d')}-r{next_no}"
        snapshot = dict(req["snapshot_json"])
        sop = dict(req["sop_snapshot_json"])
        snapshot["_meta"] = {
            **(snapshot.get("_meta") or {}),
            "kind": "published",
            "version": version,
            "revision_no": next_no,
            "source_revision": int(req["source_revision"]),
            "published_at": int(time.time() * 1000),
            "published_by": actor or req["requested_by"],
        }
        snapshot["version"] = version
        sop["_meta"] = {
            **(sop.get("_meta") or {}),
            "kind": "published",
            "version": version,
            "revision_no": next_no,
            "source_revision": int(req["source_revision"]),
            "published_at": snapshot["_meta"]["published_at"],
            "published_by": actor or req["requested_by"],
        }
        try:
            conn.execute(
                "UPDATE kb_publish_request SET status='applying',updated_at=NOW() WHERE id=%s",
                (request_id,),
            )
            rev = conn.execute(
                """
                INSERT INTO kb_revision(
                    revision_no,version,snapshot_json,sop_snapshot_json,
                    source_revision,created_by,note
                ) VALUES (%s,%s,%s::jsonb,%s::jsonb,%s,%s,%s)
                RETURNING id
                """,
                (next_no, version, _json(snapshot), _json(sop),
                 int(req["source_revision"]), actor or req["requested_by"], req["note"]),
            ).fetchone()
            write_runtime_snapshots(snapshot, sop)
            # 回滚发布的是历史快照，而 PostgreSQL 草稿仍可能是更新的内容；
            # 因此不能把“当前草稿”标记成已发布，否则页面会错误提示没有未发布修改。
            is_rollback = "rollback_from_revision" in (snapshot.get("_meta") or {})
            conn.execute(
                """
                UPDATE kb_state SET active_revision_id=%s,
                  last_published_draft_revision=%s,updated_at=NOW()
                 WHERE singleton=TRUE
                """,
                (rev["id"], None if is_rollback else int(req["source_revision"])),
            )
            conn.execute(
                """
                UPDATE kb_publish_request SET status='applied',active_revision_id=%s,
                  applied_at=NOW(),updated_at=NOW(),error=''
                 WHERE id=%s
                """,
                (rev["id"], request_id),
            )
            _audit(conn, actor or req["requested_by"], "publish.apply", request_id,
                   {"revision_no": next_no, "version": version,
                    "safe_scope": req["safe_scope"], "source_revision": req["source_revision"]})
            conn.commit()
        except Exception:
            try:
                conn.rollback()
            except Exception:
                pass
            try:
                if old_kb is not None:
                    _atomic_write(config.KB_RUNTIME_FILE, old_kb.decode("utf-8"))
                if old_sop is not None:
                    _atomic_write(config.SOP_RUNTIME_FILE, old_sop.decode("utf-8"))
            finally:
                with connect() as err_conn:
                    err_conn.execute(
                        """
                        UPDATE kb_publish_request SET status='failed',updated_at=NOW(),error=%s
                         WHERE id=%s
                        """,
                        ("发布应用失败，已恢复旧快照", request_id),
                    )
                    _audit(err_conn, actor or req["requested_by"], "publish.fail",
                           request_id, {}, "failed")
                    err_conn.commit()
            raise
    return {
        "request": get_publish_request(request_id),
        "revision": {
            "id": rev["id"], "revision_no": next_no, "version": version,
        },
        "state": get_state(),
    }


def list_versions(limit: int = 50) -> list[dict]:
    with connect() as conn:
        rows = conn.execute(
            """
            SELECT id,revision_no,version,source_revision,created_by,note,created_at
              FROM kb_revision ORDER BY revision_no DESC LIMIT %s
            """,
            (max(1, min(200, int(limit))),),
        ).fetchall()
    return [{**dict(r), "created_at": _row_value(r["created_at"])} for r in rows]


def create_rollback_request(revision_id: int, *, safe_scope: str, actor: str,
                            note: str = "") -> dict:
    if safe_scope not in {"job", "flow"}:
        raise KnowledgeError("safe_scope 只能是 job / flow")
    with connect() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(20261028)")
        rev = conn.execute(
            "SELECT * FROM kb_revision WHERE id=%s", (int(revision_id),)
        ).fetchone()
        if not rev:
            raise KnowledgeError("目标版本不存在")
        snapshot = dict(rev["snapshot_json"])
        sop = dict(rev["sop_snapshot_json"])
        snapshot["_meta"] = {
            **(snapshot.get("_meta") or {}),
            "kind": "pending",
            "rollback_from_revision": int(rev["revision_no"]),
        }
        sop["_meta"] = {
            **(sop.get("_meta") or {}),
            "kind": "pending",
            "rollback_from_revision": int(rev["revision_no"]),
        }
        state = get_state(conn)
        request_id = "kbp_" + uuid.uuid4().hex[:16]
        conn.execute(
            """
            INSERT INTO kb_publish_request(
                id,safe_scope,status,snapshot_json,sop_snapshot_json,
                source_revision,requested_by,note
            ) VALUES (%s,%s,'pending',%s::jsonb,%s::jsonb,%s,%s,%s)
            """,
            (request_id, safe_scope, _json(snapshot), _json(sop),
             int(state["draft_revision"]), actor,
             note or f"回滚到 {rev['version']}"),
        )
        _audit(conn, actor, "publish.rollback.request", request_id,
               {"revision_no": rev["revision_no"], "safe_scope": safe_scope})
        conn.commit()
    return get_publish_request(request_id) or {}


def health() -> dict:
    started = time.time()
    with connect() as conn:
        row = conn.execute(
            """
            SELECT current_database() AS database,
                   (SELECT COUNT(*) FROM kb_rule WHERE NOT archived) AS rules,
                   (SELECT COUNT(*) FROM kb_revision) AS revisions
            """
        ).fetchone()
    return {
        "ok": True,
        "database": row["database"],
        "rules": int(row["rules"]),
        "revisions": int(row["revisions"]),
        "elapsed_ms": int((time.time() - started) * 1000),
    }
