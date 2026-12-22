"""PostgreSQL-backed AI usage queries and aggregations."""

from __future__ import annotations

import time
from typing import Any

from . import config, db


def _where(
    *,
    frm: int | None = None,
    to: int | None = None,
    provider_id: str = "",
    model_config_id: int | None = None,
    source: str = "",
    account_id: str = "",
    portal_username: str = "",
    status: str = "",
) -> tuple[str, list[Any]]:
    clauses = ["1=1"]
    args: list[Any] = []
    if frm is not None:
        clauses.append("epoch>=?")
        args.append(int(frm))
    if to is not None:
        clauses.append("epoch<=?")
        args.append(int(to))
    if provider_id:
        clauses.append("provider_id=?")
        args.append(provider_id)
    if model_config_id:
        clauses.append("model_config_id=?")
        args.append(int(model_config_id))
    if source:
        clauses.append("source=?")
        args.append(source)
    if account_id:
        clauses.append("account_id=?")
        args.append(account_id)
    if status:
        clauses.append("status=?")
        args.append(status)
    if portal_username:
        clauses.append(
            "(portal_username=? OR (COALESCE(portal_username,'')='' AND "
            "campaign_id IN (SELECT campaign_id FROM ops.campaign_metadata "
            "WHERE created_by=? OR launched_by=?)))"
        )
        args.extend([portal_username, portal_username, portal_username])
    return " AND ".join(clauses), args


def _recent_defaults(frm: int | None, to: int | None) -> tuple[int, int]:
    if to is None:
        to = int(time.time() * 1000)
    if frm is None:
        frm = to - 30 * 24 * 60 * 60 * 1000
    return int(frm), int(to)


def usage_overview(
    *,
    frm: int | None = None,
    to: int | None = None,
    provider_id: str = "",
    model_config_id: int | None = None,
    source: str = "",
    account_id: str = "",
    portal_username: str = "",
    status: str = "",
) -> dict[str, Any]:
    if not db.enabled():
        return {
            "summary": {
                "calls": 0, "success_calls": 0, "failed_calls": 0,
                "prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0,
                "estimated_cost": 0, "avg_elapsed_ms": 0,
            },
            "by_day": [], "by_provider": [], "by_model": [], "by_source": [],
            "by_account": [],
        }
    frm, to = _recent_defaults(frm, to)
    where, args = _where(
        frm=frm, to=to, provider_id=provider_id,
        model_config_id=model_config_id, source=source,
        account_id=account_id, portal_username=portal_username, status=status,
    )
    with db.connect_pg(config.BUSINESS_DB_SCHEMA) as conn:
        summary = conn.execute(
            f"""
            SELECT COUNT(*) AS calls,
              COUNT(*) FILTER (WHERE status='success') AS success_calls,
              COUNT(*) FILTER (WHERE status<>'success') AS failed_calls,
              COALESCE(SUM(prompt_tokens),0) AS prompt_tokens,
              COALESCE(SUM(completion_tokens),0) AS completion_tokens,
              COALESCE(SUM(total_tokens),0) AS total_tokens,
              COALESCE(SUM(estimated_cost),0) AS estimated_cost,
              COALESCE(ROUND(AVG(elapsed_ms)),0) AS avg_elapsed_ms
            FROM ai_calls WHERE {where}
            """,
            args,
        ).fetchone()
        by_day = conn.execute(
            f"""
            SELECT to_char(to_timestamp(epoch/1000.0), 'YYYY-MM-DD') AS day,
              COUNT(*) AS calls,
              COALESCE(SUM(total_tokens),0) AS total_tokens,
              COALESCE(SUM(estimated_cost),0) AS estimated_cost
            FROM ai_calls WHERE {where}
            GROUP BY 1 ORDER BY 1
            """,
            args,
        ).fetchall()
        by_provider = conn.execute(
            f"""
            SELECT provider_id,COALESCE(MAX(provider_name),provider_id,'未知') AS provider_name,
              COUNT(*) AS calls,COALESCE(SUM(total_tokens),0) AS total_tokens,
              COALESCE(SUM(estimated_cost),0) AS estimated_cost
            FROM ai_calls WHERE {where}
            GROUP BY provider_id ORDER BY calls DESC
            """,
            args,
        ).fetchall()
        by_model = conn.execute(
            f"""
            SELECT model_config_id,provider_id,
              COALESCE(MAX(provider_name),provider_id,'未知') AS provider_name,
              model,COUNT(*) AS calls,
              COALESCE(SUM(total_tokens),0) AS total_tokens,
              COALESCE(SUM(estimated_cost),0) AS estimated_cost
            FROM ai_calls WHERE {where}
            GROUP BY model_config_id,provider_id,model ORDER BY calls DESC
            """,
            args,
        ).fetchall()
        by_source = conn.execute(
            f"""
            SELECT source,COUNT(*) AS calls,
              COALESCE(SUM(total_tokens),0) AS total_tokens,
              COALESCE(SUM(estimated_cost),0) AS estimated_cost
            FROM ai_calls WHERE {where}
            GROUP BY source ORDER BY calls DESC
            """,
            args,
        ).fetchall()
        by_account = conn.execute(
            f"""
            SELECT account_id,COUNT(*) AS calls,
              COALESCE(SUM(total_tokens),0) AS total_tokens,
              COALESCE(SUM(estimated_cost),0) AS estimated_cost
            FROM ai_calls WHERE {where}
            GROUP BY account_id ORDER BY calls DESC
            """,
            args,
        ).fetchall()
    return {
        "range": {"from": frm, "to": to},
        "summary": dict(summary or {}),
        "by_day": [dict(row) for row in by_day],
        "by_provider": [dict(row) for row in by_provider],
        "by_model": [dict(row) for row in by_model],
        "by_source": [dict(row) for row in by_source],
        "by_account": [dict(row) for row in by_account],
    }


def list_calls(
    *,
    limit: int = 100,
    frm: int | None = None,
    to: int | None = None,
    provider_id: str = "",
    model_config_id: int | None = None,
    source: str = "",
    account_id: str = "",
    portal_username: str = "",
    status: str = "",
    campaign_id: int | None = None,
    conv_key: str = "",
    job_id: str = "",
) -> list[dict[str, Any]]:
    if not db.enabled():
        return []
    where, args = _where(
        frm=frm, to=to, provider_id=provider_id,
        model_config_id=model_config_id, source=source,
        account_id=account_id, portal_username=portal_username, status=status,
    )
    if campaign_id is not None:
        where += " AND campaign_id=?"
        args.append(int(campaign_id))
    if conv_key:
        where += " AND conv_key=?"
        args.append(conv_key)
    if job_id:
        where += " AND job_id=?"
        args.append(job_id)
    args.append(max(1, min(int(limit), 1000)))
    with db.connect_pg(config.BUSINESS_DB_SCHEMA) as conn:
        rows = conn.execute(
            f"SELECT * FROM ai_calls WHERE {where} "
            "ORDER BY epoch DESC,id DESC LIMIT ?",
            args,
        ).fetchall()
    return [dict(row) for row in rows]
