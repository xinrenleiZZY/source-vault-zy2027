"""Persistence helpers for the account-scoped message-center read model."""

from __future__ import annotations

import json
import time
from typing import Any, Iterable

from . import store


def now_ms() -> int:
    return int(time.time() * 1000)


def _row(row: Any) -> dict[str, Any] | None:
    return dict(row) if row else None


def _rows(rows: Iterable[Any]) -> list[dict[str, Any]]:
    return [dict(row) for row in rows]


def _json(value: Any) -> str:
    try:
        return json.dumps(value or {}, ensure_ascii=False, separators=(",", ":"))
    except (TypeError, ValueError):
        return "{}"


def upsert_sync_health(
    account_id: str,
    health: dict[str, Any],
    *,
    status: str = "",
    error: str = "",
    reconcile: bool = False,
) -> None:
    now = now_ms()
    available = bool(health.get("available"))
    bound = bool(health.get("bound"))
    login_ok = bool(health.get("login"))
    resolved = status or (
        "ready" if available and bound and login_ok
        else ("login_required" if available and login_ok is False else "unavailable")
    )
    with store._connect() as conn:
        conn.execute(
            """
            INSERT INTO message_center_sync(
                account_id,source,sdk_version,status,login_ok,bound,queue_size,
                last_poll_at,last_reconcile_at,last_event_at,last_error,updated_at
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(account_id) DO UPDATE SET
                sdk_version=excluded.sdk_version,
                status=excluded.status,
                login_ok=excluded.login_ok,
                bound=excluded.bound,
                queue_size=excluded.queue_size,
                last_poll_at=excluded.last_poll_at,
                last_reconcile_at=CASE
                    WHEN ?=1 THEN excluded.last_reconcile_at
                    ELSE message_center_sync.last_reconcile_at END,
                last_event_at=excluded.last_event_at,
                last_error=excluded.last_error,
                updated_at=excluded.updated_at
            """,
            (
                account_id,
                "1688-webim",
                str(health.get("sdkVersion") or ""),
                resolved,
                1 if login_ok else 0,
                1 if bound else 0,
                int(health.get("queueSize") or 0),
                now,
                now,
                int(health.get("lastEventAt") or 0) or None,
                str(error or health.get("lastError") or "")[:2000],
                now,
                1 if reconcile else 0,
            ),
        )


def upsert_conversations(
    account_id: str,
    conversations: Iterable[dict[str, Any]],
) -> None:
    now = now_ms()
    with store._connect() as conn:
        for conv in conversations:
            key = str(conv.get("conv_key") or "").strip()
            if not key:
                continue
            conn.execute(
                """
                INSERT INTO message_center_conversations(
                    account_id,conv_key,conv_name,peer_name,self_name,
                    source_unread_count,last_message_id,last_message_preview,
                    last_message_role,last_message_at,source,raw_json,updated_at
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT(account_id,conv_key) DO UPDATE SET
                    conv_name=CASE WHEN excluded.conv_name<>'' THEN excluded.conv_name
                                   ELSE message_center_conversations.conv_name END,
                    peer_name=CASE WHEN excluded.peer_name<>'' THEN excluded.peer_name
                                   ELSE message_center_conversations.peer_name END,
                    self_name=CASE WHEN excluded.self_name<>'' THEN excluded.self_name
                                   ELSE message_center_conversations.self_name END,
                    source_unread_count=excluded.source_unread_count,
                    last_message_id=CASE WHEN excluded.last_message_at>=
                        message_center_conversations.last_message_at
                        THEN excluded.last_message_id
                        ELSE message_center_conversations.last_message_id END,
                    last_message_preview=CASE WHEN excluded.last_message_at>=
                        message_center_conversations.last_message_at
                        THEN excluded.last_message_preview
                        ELSE message_center_conversations.last_message_preview END,
                    last_message_role=CASE WHEN excluded.last_message_at>=
                        message_center_conversations.last_message_at
                        THEN excluded.last_message_role
                        ELSE message_center_conversations.last_message_role END,
                    last_message_at=CASE
                        WHEN excluded.last_message_at>
                             message_center_conversations.last_message_at
                        THEN excluded.last_message_at
                        ELSE message_center_conversations.last_message_at END,
                    source=excluded.source,
                    raw_json=CASE WHEN excluded.raw_json<>'{}' THEN excluded.raw_json
                                  ELSE message_center_conversations.raw_json END,
                    updated_at=excluded.updated_at
                """,
                (
                    account_id,
                    key,
                    str(conv.get("conv_name") or "")[:500],
                    str(conv.get("peer_name") or "")[:500],
                    str(conv.get("self_name") or "")[:500],
                    int(conv.get("source_unread_count") or 0),
                    str(conv.get("last_message_id") or ""),
                    str(conv.get("last_message_preview") or "")[:1000],
                    str(conv.get("last_message_role") or "")[:32],
                    int(conv.get("last_message_at") or 0),
                    str(conv.get("source") or "1688-webim"),
                    _json(conv.get("raw")),
                    now,
                ),
            )


def conversation_watermarks(account_id: str) -> dict[str, str]:
    with store._connect() as conn:
        rows = _rows(conn.execute(
            "SELECT conv_key,history_message_id FROM message_center_conversations "
            "WHERE account_id=?",
            (account_id,),
        ).fetchall())
    return {
        str(row.get("conv_key") or ""): str(row.get("history_message_id") or "")
        for row in rows
    }


def mark_conversation_history_synced(account_id: str, conv_key: str) -> str:
    now = now_ms()
    with store._connect() as conn:
        row = _row(conn.execute(
            "SELECT last_message_id FROM message_center_conversations "
            "WHERE account_id=? AND conv_key=?",
            (account_id, conv_key),
        ).fetchone()) or {}
        watermark = str(row.get("last_message_id") or "")
        conn.execute(
            "UPDATE message_center_conversations SET "
            "history_message_id=?,history_synced_at=?,updated_at=? "
            "WHERE account_id=? AND conv_key=?",
            (watermark, now, now, account_id, conv_key),
        )
    return watermark


def _touch_conversation_from_message(
    conn,
    account_id: str,
    item: dict[str, Any],
) -> None:
    now = now_ms()
    preview = str(item.get("text_content") or "").strip()
    if not preview and item.get("image_url"):
        preview = "[图片]"
    if not preview and item.get("link_url"):
        preview = str(item.get("link_url") or "")
    preview = preview[:1000]
    conn.execute(
        """
        INSERT INTO message_center_conversations(
            account_id,conv_key,conv_name,peer_name,self_name,
            source_unread_count,last_message_id,last_message_preview,
            last_message_role,last_message_at,source,raw_json,updated_at
        ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)
        ON CONFLICT(account_id,conv_key) DO UPDATE SET
            last_message_id=CASE WHEN excluded.last_message_at>=
                message_center_conversations.last_message_at
                THEN excluded.last_message_id
                ELSE message_center_conversations.last_message_id END,
            last_message_preview=CASE WHEN excluded.last_message_at>=
                message_center_conversations.last_message_at
                THEN excluded.last_message_preview
                ELSE message_center_conversations.last_message_preview END,
            last_message_role=CASE WHEN excluded.last_message_at>=
                message_center_conversations.last_message_at
                THEN excluded.last_message_role
                ELSE message_center_conversations.last_message_role END,
            last_message_at=CASE
                WHEN excluded.last_message_at>
                     message_center_conversations.last_message_at
                THEN excluded.last_message_at
                ELSE message_center_conversations.last_message_at END,
            updated_at=excluded.updated_at
        """,
        (
            account_id,
            item["conv_key"],
            "",
            "",
            "",
            0,
            item["message_id"],
            preview,
            item["role"],
            int(item.get("sent_at") or 0),
            item.get("source") or "1688-webim",
            "{}",
            now,
        ),
    )


def upsert_message(account_id: str, item: dict[str, Any]) -> dict[str, Any]:
    """Insert or update one canonical message and merge local pending replies."""
    now = now_ms()
    conv_key = str(item.get("conv_key") or "")
    message_id = str(item.get("message_id") or "")
    if not conv_key or not message_id:
        return {"action": "ignored", "message": item}

    with store._connect() as conn:
        existing = _row(conn.execute(
            "SELECT * FROM message_center_messages "
            "WHERE account_id=? AND message_id=?",
            (account_id, message_id),
        ).fetchone())

        if (
            not existing
            and item.get("source") == "1688-webim"
            and item.get("role") == "buyer"
            and item.get("message_type") == "text"
            and item.get("text_content")
        ):
            sent_at = int(item.get("sent_at") or now)
            existing = _row(conn.execute(
                """
                SELECT * FROM message_center_messages
                WHERE account_id=? AND conv_key=? AND source='ais-manual'
                  AND role='buyer' AND send_status IN ('pending','sent')
                  AND message_type='text' AND text_content=?
                  AND sent_at BETWEEN ? AND ?
                ORDER BY sent_at DESC LIMIT 1
                """,
                (
                    account_id,
                    conv_key,
                    str(item.get("text_content") or ""),
                    sent_at - 10 * 60 * 1000,
                    sent_at + 10 * 60 * 1000,
                ),
            ).fetchone())
            if existing:
                conn.execute(
                    """
                    UPDATE message_center_messages SET
                        source_message_id=?,client_message_id=?,source='ais-manual',
                        sender_id=?,sender_name=?,receiver_id=?,receiver_name=?,
                        sent_at=?,message_type=?,image_url=?,link_url=?,raw_type=?,raw_json=?,
                        send_status='sent',updated_at=?
                    WHERE account_id=? AND message_id=?
                    """,
                    (
                        str(item.get("source_message_id") or ""),
                        str(item.get("client_message_id") or ""),
                        str(item.get("sender_id") or ""),
                        str(item.get("sender_name") or ""),
                        str(item.get("receiver_id") or ""),
                        str(item.get("receiver_name") or ""),
                        sent_at,
                        str(item.get("message_type") or "text"),
                        str(item.get("image_url") or ""),
                        str(item.get("link_url") or "")[:4000],
                        str(item.get("raw_type") or ""),
                        _json(item.get("raw")),
                        now,
                        account_id,
                        existing["message_id"],
                    ),
                )
                merged = {
                    **existing,
                    **item,
                    "message_id": existing["message_id"],
                    "send_status": "sent",
                    "updated_at": now,
                }
                _touch_conversation_from_message(conn, account_id, merged)
                return {"action": "merged", "message": merged}

        payload = (
            account_id,
            conv_key,
            message_id,
            str(item.get("source_message_id") or ""),
            str(item.get("client_message_id") or ""),
            str(item.get("source") or "1688-webim"),
            str(item.get("role") or "supplier"),
            str(item.get("sender_id") or ""),
            str(item.get("sender_name") or "")[:500],
            str(item.get("receiver_id") or ""),
            str(item.get("receiver_name") or "")[:500],
            int(item.get("sent_at") or 0),
            str(item.get("message_type") or "text"),
            str(item.get("text_content") or "")[:50000],
            str(item.get("image_url") or "")[:4000],
            str(item.get("link_url") or "")[:4000],
            str(item.get("raw_type") or "")[:100],
            _json(item.get("raw")),
            str(item.get("send_status") or "received"),
            now,
            now,
        )
        if existing:
            conn.execute(
                """
                UPDATE message_center_messages SET
                    source_message_id=?,client_message_id=?,source=?,role=?,
                    sender_id=?,sender_name=?,receiver_id=?,receiver_name=?,
                    sent_at=?,message_type=?,text_content=?,image_url=?,link_url=?,
                    raw_type=?,raw_json=?,send_status=?,updated_at=?
                WHERE account_id=? AND message_id=?
                """,
                (
                    payload[3], payload[4], payload[5], payload[6],
                    payload[7], payload[8], payload[9], payload[10],
                    payload[11], payload[12], payload[13], payload[14],
                    payload[15], payload[16], payload[17],
                    "sent" if existing.get("send_status") in ("sent", "failed")
                    else payload[18],
                    payload[20], account_id, message_id,
                ),
            )
            action = "updated"
            saved = {**existing, **item, "message_id": message_id, "updated_at": now}
        else:
            conn.execute(
                """
                INSERT INTO message_center_messages(
                    account_id,conv_key,message_id,source_message_id,client_message_id,
                    source,role,sender_id,sender_name,receiver_id,receiver_name,
                    sent_at,message_type,text_content,image_url,link_url,raw_type,raw_json,
                    send_status,created_at,updated_at
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                payload,
            )
            action = "inserted"
            saved = {**item, "account_id": account_id, "message_id": message_id,
                     "created_at": now, "updated_at": now}
        _touch_conversation_from_message(conn, account_id, saved)
        return {"action": action, "message": saved}


def list_conversations(
    *,
    account_id: str = "",
    keyword: str = "",
    limit: int = 5000,
    offset: int = 0,
) -> list[dict[str, Any]]:
    where = ["1=1"]
    args: list[Any] = []
    if account_id:
        where.append("c.account_id=?")
        args.append(account_id)
    if keyword.strip():
        where.append("(c.conv_name LIKE ? OR c.peer_name LIKE ? OR c.last_message_preview LIKE ?)")
        like = f"%{keyword.strip()}%"
        args.extend([like, like, like])
    sql = f"""
        SELECT c.*,
               COALESCE(s.local_read_at,0) AS local_read_at,
               COALESCE(s.manual_takeover,0) AS manual_takeover,
               COALESCE(s.manual_takeover_by,'') AS manual_takeover_by,
               COALESCE(s.manual_takeover_at,0) AS manual_takeover_at,
               CASE WHEN COALESCE(s.local_read_at,0)>=c.last_message_at
                    THEN 0 ELSE c.source_unread_count END AS unread_count
        FROM message_center_conversations c
        LEFT JOIN message_center_state s
          ON s.account_id=c.account_id AND s.conv_key=c.conv_key
        WHERE {' AND '.join(where)}
        ORDER BY c.last_message_at DESC, c.conv_key ASC
        LIMIT ? OFFSET ?
    """
    args.extend([int(limit), int(offset)])
    with store._connect() as conn:
        return _rows(conn.execute(sql, args).fetchall())


def get_conversation(account_id: str, conv_key: str) -> dict[str, Any] | None:
    with store._connect() as conn:
        row = conn.execute(
            """
            SELECT c.*,
                   COALESCE(s.local_read_at,0) AS local_read_at,
                   COALESCE(s.manual_takeover,0) AS manual_takeover,
                   COALESCE(s.manual_takeover_by,'') AS manual_takeover_by,
                   COALESCE(s.manual_takeover_at,0) AS manual_takeover_at,
                   CASE WHEN COALESCE(s.local_read_at,0)>=c.last_message_at
                        THEN 0 ELSE c.source_unread_count END AS unread_count
            FROM message_center_conversations c
            LEFT JOIN message_center_state s
              ON s.account_id=c.account_id AND s.conv_key=c.conv_key
            WHERE c.account_id=? AND c.conv_key=?
            """,
            (account_id, conv_key),
        ).fetchone()
    return _row(row)


def get_messages(
    account_id: str,
    conv_key: str,
    *,
    limit: int = 200,
) -> list[dict[str, Any]]:
    with store._connect() as conn:
        rows = _rows(conn.execute(
            """
            SELECT * FROM message_center_messages
            WHERE account_id=? AND conv_key=?
            ORDER BY sent_at DESC, created_at DESC, message_id DESC
            LIMIT ?
            """,
            (account_id, conv_key, max(1, min(1000, int(limit)))),
        ).fetchall())
    rows.reverse()
    return rows


def get_message(account_id: str, message_id: str) -> dict[str, Any] | None:
    with store._connect() as conn:
        return _row(conn.execute(
            "SELECT * FROM message_center_messages "
            "WHERE account_id=? AND message_id=?",
            (account_id, message_id),
        ).fetchone())


def oldest_message_sent_at(account_id: str, conv_key: str) -> int:
    with store._connect() as conn:
        row = conn.execute(
            "SELECT MIN(sent_at) AS at FROM message_center_messages "
            "WHERE account_id=? AND conv_key=?",
            (account_id, conv_key),
        ).fetchone()
    return int(row["at"] or 0) if row else 0


def mark_read(account_id: str, conv_key: str, message_id: str = "") -> dict[str, Any]:
    now = now_ms()
    with store._connect() as conn:
        conversation = _row(conn.execute(
            "SELECT last_message_at FROM message_center_conversations "
            "WHERE account_id=? AND conv_key=?",
            (account_id, conv_key),
        ).fetchone()) or {}
        row = _row(conn.execute(
            "SELECT COALESCE(MAX(sent_at),0) AS at FROM message_center_messages "
            "WHERE account_id=? AND conv_key=?",
            (account_id, conv_key),
        ).fetchone()) or {}
        read_at = max(
            int(conversation.get("last_message_at") or 0),
            int(row.get("at") or 0),
            now if not message_id and not conversation and not row else 0,
        )
        conn.execute(
            """
            INSERT INTO message_center_state(
                account_id,conv_key,local_read_at,last_read_message_id,
                manual_takeover,manual_takeover_by,manual_takeover_at,updated_at
            ) VALUES (?,?,?,?,0,'',NULL,?)
            ON CONFLICT(account_id,conv_key) DO UPDATE SET
                local_read_at=excluded.local_read_at,
                last_read_message_id=excluded.last_read_message_id,
                updated_at=excluded.updated_at
            """,
            (account_id, conv_key, read_at, message_id, now),
        )
    return {"ok": True, "local_read_at": read_at}


def set_manual_takeover(
    account_id: str,
    conv_key: str,
    *,
    enabled: bool,
    username: str,
) -> dict[str, Any]:
    now = now_ms()
    with store._connect() as conn:
        conn.execute(
            """
            INSERT INTO message_center_state(
                account_id,conv_key,local_read_at,last_read_message_id,
                manual_takeover,manual_takeover_by,manual_takeover_at,updated_at
            ) VALUES (?,?,0,'',?,?,?,?)
            ON CONFLICT(account_id,conv_key) DO UPDATE SET
                manual_takeover=excluded.manual_takeover,
                manual_takeover_by=excluded.manual_takeover_by,
                manual_takeover_at=excluded.manual_takeover_at,
                updated_at=excluded.updated_at
            """,
            (
                account_id,
                conv_key,
                1 if enabled else 0,
                username if enabled else "",
                now if enabled else None,
                now,
            ),
        )
    return {"ok": True, "manual_takeover": bool(enabled)}


def manual_takeover_keys(account_id: str) -> set[str]:
    with store._connect() as conn:
        rows = conn.execute(
            "SELECT conv_key FROM message_center_state "
            "WHERE account_id=? AND manual_takeover=1",
            (account_id,),
        ).fetchall()
    return {str(row["conv_key"]) for row in rows}


def mark_message_status(
    account_id: str,
    message_id: str,
    *,
    status: str,
    error: str = "",
    result: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    now = now_ms()
    with store._connect() as conn:
        existing = _row(conn.execute(
            "SELECT * FROM message_center_messages "
            "WHERE account_id=? AND message_id=?",
            (account_id, message_id),
        ).fetchone())
        if not existing:
            return None
        try:
            old_raw = json.loads(existing.get("raw_json") or "{}")
        except (TypeError, ValueError):
            old_raw = {}
        old_raw["send_result"] = result or {}
        old_raw["send_error"] = str(error or "")
        conn.execute(
            """
            UPDATE message_center_messages
            SET send_status=?,raw_json=?,updated_at=?,
                sent_at=CASE WHEN ?='sent' AND sent_at=0 THEN ? ELSE sent_at END
            WHERE account_id=? AND message_id=?
            """,
            (status, _json(old_raw), now, status, now, account_id, message_id),
        )
    return existing


def add_outbox(
    *,
    outbox_id: str,
    kind: str,
    account_id: str,
    conv_key: str,
    message_id: str,
    campaign_id: int = 0,
    payload: dict[str, Any],
) -> None:
    now = now_ms()
    with store._connect() as conn:
        conn.execute(
            """
            INSERT INTO message_center_outbox(
                id,kind,campaign_id,account_id,conv_key,message_id,payload_json,
                status,attempts,next_attempt_at,last_error,created_at,processed_at
            ) VALUES (?,?,?,?,?,?,?, 'pending',0,0,'',?,NULL)
            ON CONFLICT(id) DO NOTHING
            """,
            (
                outbox_id,
                kind,
                int(campaign_id or 0),
                account_id,
                conv_key,
                message_id,
                _json(payload),
                now,
            ),
        )


def due_outbox(limit: int = 20) -> list[dict[str, Any]]:
    now = now_ms()
    with store._connect() as conn:
        return _rows(conn.execute(
            """
            SELECT * FROM message_center_outbox
            WHERE status='pending' AND next_attempt_at<=?
            ORDER BY created_at ASC LIMIT ?
            """,
            (now, max(1, min(100, int(limit)))),
        ).fetchall())


def finish_outbox(outbox_id: str, *, status: str, error: str = "") -> None:
    now = now_ms()
    with store._connect() as conn:
        conn.execute(
            "UPDATE message_center_outbox SET status=?,attempts=attempts+1,"
            "last_error=?,processed_at=? WHERE id=?",
            (status, str(error or "")[:2000], now if status in ("done", "skipped") else None, outbox_id),
        )


def retry_outbox(outbox_id: str, error: str) -> tuple[int, int]:
    now = now_ms()
    with store._connect() as conn:
        row = _row(conn.execute(
            "SELECT attempts FROM message_center_outbox WHERE id=?",
            (outbox_id,),
        ).fetchone()) or {}
        attempts = int(row.get("attempts") or 0) + 1
        delay = min(300_000, 5_000 * (2 ** min(max(0, attempts - 1), 6)))
        status = "failed" if attempts >= 5 else "pending"
        conn.execute(
            "UPDATE message_center_outbox SET status=?,attempts=?,last_error=?,"
            "next_attempt_at=? WHERE id=?",
            (
                status,
                attempts,
                str(error or "")[:2000],
                now + delay if status == "pending" else 0,
                outbox_id,
            ),
        )
    return attempts, now + delay


def sync_statuses(account_ids: list[str]) -> list[dict[str, Any]]:
    placeholders = ",".join("?" for _ in account_ids)
    if not placeholders:
        return []
    with store._connect() as conn:
        return _rows(conn.execute(
            f"SELECT * FROM message_center_sync WHERE account_id IN ({placeholders}) "
            "ORDER BY account_id",
            account_ids,
        ).fetchall())


def counts() -> dict[str, int]:
    with store._connect() as conn:
        conversations = int(conn.execute(
            "SELECT COUNT(*) AS n FROM message_center_conversations"
        ).fetchone()["n"])
        messages = int(conn.execute(
            "SELECT COUNT(*) AS n FROM message_center_messages"
        ).fetchone()["n"])
        pending_sends = int(conn.execute(
            "SELECT COUNT(*) AS n FROM message_center_messages "
            "WHERE send_status='pending'"
        ).fetchone()["n"])
    return {
        "conversations": conversations,
        "messages": messages,
        "pending_sends": pending_sends,
    }


def mutation_signature() -> str:
    """Cross-instance change token used by SSE streams.

    The system currently runs more than one API replica. The in-process hub is
    therefore only an optimization; SSE reads this database signature so a
    browser connected through nginx to a non-leader replicas still refreshes.
    """
    with store._connect() as conn:
        row = conn.execute(
            """
            SELECT
              (SELECT COALESCE(MAX(updated_at),0) FROM message_center_messages) AS messages_at,
              (SELECT COALESCE(MAX(updated_at),0) FROM message_center_conversations) AS conversations_at,
              (SELECT COALESCE(MAX(updated_at),0) FROM message_center_state) AS state_at,
              (SELECT COUNT(*) FROM message_center_messages) AS message_count,
              (SELECT COUNT(*) FROM message_center_conversations) AS conversation_count
            """
        ).fetchone()
    values = [
        int(row["messages_at"] or 0),
        int(row["conversations_at"] or 0),
        int(row["state_at"] or 0),
        int(row["message_count"] or 0),
        int(row["conversation_count"] or 0),
    ]
    return ":".join(str(value) for value in values)

