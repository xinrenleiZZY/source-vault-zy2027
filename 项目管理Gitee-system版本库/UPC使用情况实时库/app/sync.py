"""UPC 使用情况同步服务

- 每小时自动同步（启动后由调度循环触发）
- 每个业务 API 请求触发一次同步（见 routers/open_api.py 的依赖）
- 每次同步对比旧快照：有 remark / 使用状态变化时写入 usage_records
"""

from __future__ import annotations

import asyncio
import json
import logging
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional

from app import db
from app.config import settings
from app.lingxing import fetch_upc_all, normalize_upsert_item
from app.services import expire_overdue_passes

logger = logging.getLogger("upc.sync")

# 领星/业务均以北京时间（UTC+8，无夏令时）为准，固定偏移避免依赖系统 tzdata
LOCAL_TZ = timezone(timedelta(hours=8))


def _json(value) -> str:
    """asyncpg JSONB 需要 JSON 字符串"""
    return json.dumps(value, ensure_ascii=False, default=str)

_sync_lock = asyncio.Lock()
_last_success_at: Optional[datetime] = None
_last_attempt_at: Optional[datetime] = None
_last_result: Optional[dict] = None


def _parse_dt(value) -> Optional[datetime]:
    """解析领星时间字符串为带 Asia/Shanghai 时区的 datetime"""
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        dt = value
    else:
        text = str(value).strip()
        dt = None
        for fmt in (
            "%Y-%m-%d %H:%M:%S",
            "%Y-%m-%dT%H:%M:%S",
            "%Y-%m-%d %H:%M",
            "%Y/%m/%d %H:%M:%S",
            "%Y-%m-%d",
        ):
            try:
                dt = datetime.strptime(text, fmt)
                break
            except ValueError:
                continue
        if dt is None:
            logger.warning("无法解析时间: %r", value)
            return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=LOCAL_TZ)
    return dt.astimezone(LOCAL_TZ)


async def _insert_sync_run(reason: str) -> int:
    row = await db.fetchrow(
        "INSERT INTO sync_runs (reason, status) VALUES ($1, 'running') RETURNING id",
        reason,
    )
    return int(row["id"])


async def _finish_sync_run(run_id: int, status: str, fetched: int, changed: int, error: Optional[str] = None):
    await db.execute(
        """
        UPDATE sync_runs
           SET status = $2, fetched = $3, changed = $4, error = $5,
               finished_at = now()
         WHERE id = $1
        """,
        run_id,
        status,
        fetched,
        changed,
        error,
    )


async def _do_sync(reason: str) -> dict:
    """执行一次真实同步并入库（调用方需已持有 _sync_lock）"""
    started = datetime.now(LOCAL_TZ)
    global _last_attempt_at
    _last_attempt_at = started
    run_id = await _insert_sync_run(reason)
    fetched_count = 0
    changed_count = 0

    try:
        raw_items = await fetch_upc_all()
        fetched_count = len(raw_items)

        items: List[dict] = []
        seen: set = set()
        for raw in raw_items:
            row = normalize_upsert_item(raw)
            code = row["commodity_code"]
            if not code or code in seen:
                continue
            seen.add(code)
            row["use_time"] = _parse_dt(raw.get("use_time"))
            row["gmt_create"] = _parse_dt(raw.get("gmt_create"))
            items.append(row)

        async with db.transaction() as conn:
            old_rows = await conn.fetch(
                "SELECT commodity_code, is_used_desc, remark FROM upc_items"
            )
            old_map: Dict[str, dict] = {r["commodity_code"]: dict(r) for r in old_rows}

            upsert_sql = """
                INSERT INTO upc_items (
                    commodity_code, lingxing_id, code_type, is_used, is_used_desc,
                    remark, use_time, gmt_create, use_user_name, created_user_name,
                    first_seen_at, last_synced_at, last_change_at
                ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, now(), now(), now())
                ON CONFLICT (commodity_code) DO UPDATE SET
                    lingxing_id = EXCLUDED.lingxing_id,
                    code_type = EXCLUDED.code_type,
                    is_used = EXCLUDED.is_used,
                    is_used_desc = EXCLUDED.is_used_desc,
                    remark = EXCLUDED.remark,
                    use_time = EXCLUDED.use_time,
                    gmt_create = EXCLUDED.gmt_create,
                    use_user_name = EXCLUDED.use_user_name,
                    created_user_name = EXCLUDED.created_user_name,
                    last_synced_at = now(),
                    last_change_at = CASE
                        WHEN upc_items.is_used_desc IS DISTINCT FROM EXCLUDED.is_used_desc
                          OR upc_items.remark IS DISTINCT FROM EXCLUDED.remark
                        THEN now() ELSE upc_items.last_change_at END
            """
            for row in items:
                old = old_map.pop(row["commodity_code"], None)
                await conn.execute(
                    upsert_sql,
                    row["commodity_code"],
                    row["lingxing_id"],
                    row["code_type"],
                    row["is_used"],
                    row["is_used_desc"],
                    row["remark"],
                    row["use_time"],
                    row["gmt_create"],
                    row["use_user_name"],
                    row["created_user_name"],
                )

                if old is None:
                    changed_count += 1
                    await conn.execute(
                        """
                        INSERT INTO usage_records (
                            event_type, asin, upc, source, remark_new, is_used_new, detail
                        ) VALUES ('sync_created', NULL, $1, 'sync', $2, $3, $4)
                        """,
                        row["commodity_code"],
                        row["remark"],
                        row["is_used_desc"],
                        _json({"reason": reason, "sync_run_id": run_id}),
                    )
                elif (
                    (old.get("remark") or None) != row["remark"]
                    or (old.get("is_used_desc") or "") != row["is_used_desc"]
                ):
                    changed_count += 1
                    await conn.execute(
                        """
                        INSERT INTO usage_records (
                            event_type, asin, upc, source,
                            remark_prev, remark_new, is_used_prev, is_used_new, detail
                        ) VALUES ('sync_change', NULL, $1, 'sync', $2, $3, $4, $5, $6)
                        """,
                        row["commodity_code"],
                        old.get("remark"),
                        row["remark"],
                        old.get("is_used_desc"),
                        row["is_used_desc"],
                        _json({"reason": reason, "sync_run_id": run_id}),
                    )
                    # UPC 被释放（之前已使用/有备注 → 现在未使用且备注空白）：
                    # 自动作废该 UPC 的进行中/已确认通行证，使其可被再次分配
                    new_blank = (
                        row["is_used_desc"] == "未使用" and not row["remark"]
                    )
                    old_used = bool(old.get("remark")) or (
                        old.get("is_used_desc") == "已使用"
                    )
                    if new_blank and old_used:
                        freed = await conn.fetch(
                            """
                            SELECT id, asin, pass_token, status
                              FROM allocation_passes
                             WHERE upc = $1 AND status IN ('allocated', 'confirmed')
                            """,
                            row["commodity_code"],
                        )
                        if freed:
                            await conn.execute(
                                """
                                UPDATE allocation_passes
                                   SET status = 'voided',
                                       fail_reason = 'upc_freed_by_sync',
                                       audit_payload = COALESCE(audit_payload, '{}'::jsonb)
                                           || jsonb_build_object(
                                                'voided_at', now(),
                                                'void_reason', 'upc_freed_by_sync')
                                 WHERE upc = $1 AND status IN ('allocated', 'confirmed')
                                """,
                                row["commodity_code"],
                            )
                            for p in freed:
                                await conn.execute(
                                    """
                                    INSERT INTO usage_records (
                                        event_type, asin, upc, source, detail
                                    ) VALUES ('pass_invalidated', $1, $2, 'sync', $3)
                                    """,
                                    p["asin"],
                                    row["commodity_code"],
                                    _json(
                                        {
                                            "reason": "upc_freed_by_sync",
                                            "pass_token": str(p["pass_token"]),
                                            "old_pass_status": p["status"],
                                            "sync_run_id": run_id,
                                        }
                                    ),
                                )

            # 历史兜底：UPC 当前已是“未使用且备注空白”时，作废历史 confirmed 通行证
            # （仅处理 confirmed，避免误伤仍在等待写备注的 allocated 预分配）
            stale_confirmed = await conn.fetch(
                """
                UPDATE allocation_passes p
                   SET status = 'voided',
                       fail_reason = 'upc_freed_by_sync',
                       audit_payload = COALESCE(p.audit_payload, '{}'::jsonb)
                           || jsonb_build_object(
                                'voided_at', now(),
                                'void_reason', 'upc_freed_by_sync')
                  FROM upc_items u
                 WHERE p.upc = u.commodity_code
                   AND p.status = 'confirmed'
                   AND u.is_used_desc = '未使用'
                   AND btrim(coalesce(u.remark, '')) = ''
                 RETURNING p.id, p.asin, p.pass_token, p.upc
                """
            )
            for p in stale_confirmed:
                await conn.execute(
                    """
                    INSERT INTO usage_records (
                        event_type, asin, upc, source, detail
                    ) VALUES ('pass_invalidated', $1, $2, 'sync', $3)
                    """,
                    p["asin"],
                    p["upc"],
                    _json(
                        {
                            "reason": "upc_freed_by_sync",
                            "pass_token": str(p["pass_token"]),
                            "old_pass_status": "confirmed",
                            "source": "historical_cleanup",
                            "sync_run_id": run_id,
                        }
                    ),
                )

            # 通行证超过有效期（默认 12 小时）未完成审核：自动过期释放 UPC
            expired_count = await expire_overdue_passes(conn)
            if expired_count:
                logger.info("[同步] 已自动过期 %s 个超时通行证并释放 UPC", expired_count)

        await _finish_sync_run(run_id, "success", fetched_count, changed_count, None)
        global _last_success_at, _last_result
        _last_success_at = datetime.now(LOCAL_TZ)
        result = {
            "run_id": run_id,
            "reason": reason,
            "status": "success",
            "fetched": fetched_count,
            "changed": changed_count,
            "started_at": started.isoformat(),
            "finished_at": datetime.now(LOCAL_TZ).isoformat(),
            "error": None,
        }
        _last_result = result
        logger.info(
            "[同步] %s 完成: 拉取 %s 条，变化 %s 条（run_id=%s）",
            reason,
            fetched_count,
            changed_count,
            run_id,
        )
        return result

    except Exception as exc:
        error = f"{type(exc).__name__}: {exc}"
        await _finish_sync_run(run_id, "failed", fetched_count, changed_count, error)
        _last_result = {
            "run_id": run_id,
            "reason": reason,
            "status": "failed",
            "fetched": fetched_count,
            "changed": changed_count,
            "started_at": started.isoformat(),
            "finished_at": datetime.now(LOCAL_TZ).isoformat(),
            "error": error,
        }
        logger.error("[同步] %s 失败: %s", reason, error)
        return _last_result


async def run_sync(reason: str = "manual") -> dict:
    """对外同步入口：并发请求单飞（排队逐个执行，每次真实拉取）"""
    async with _sync_lock:
        return await _do_sync(reason)


async def last_sync() -> Optional[dict]:
    return await db.fetchrow(
        "SELECT * FROM sync_runs ORDER BY id DESC LIMIT 1"
    )


async def scheduler_loop(stop: asyncio.Event) -> None:
    """启动同步（3 秒后）→ 每 60 秒检查：成功后按间隔，失败后 5 分钟内重试"""
    try:
        await asyncio.sleep(3)
        await run_sync("startup")
        while not stop.is_set():
            try:
                await asyncio.wait_for(stop.wait(), timeout=60)
                break
            except asyncio.TimeoutError:
                now = datetime.now(LOCAL_TZ)
                last_ref = _last_attempt_at or _last_success_at
                if last_ref is None:
                    continue
                delay = (
                    settings.sync_interval_seconds
                    if _last_success_at is not None
                    else min(settings.sync_interval_seconds, 300)
                )
                if now - last_ref >= timedelta(seconds=delay):
                    await run_sync("scheduled")
    except asyncio.CancelledError:
        logger.info("同步调度任务已取消")


def get_sync_state() -> dict:
    return {
        "last_success_at": _last_success_at.isoformat() if _last_success_at else None,
        "last_attempt_at": _last_attempt_at.isoformat() if _last_attempt_at else None,
        "last_result": _last_result,
    }
