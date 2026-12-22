"""业务核心：UPC 查询 / 预分配 / 审核校验"""

from __future__ import annotations

import logging
import json
import re
import uuid
from datetime import datetime, timedelta, timezone
from typing import List, Optional

from app import db
from app.config import settings

logger = logging.getLogger("upc.services")

LOCAL_TZ = timezone(timedelta(hours=8))

PASS_ACTIVE = ("allocated", "confirmed")
_CODE_SPLIT_RE = re.compile(r"[\s,，;；、\u3000]+")


def _json(value) -> str:
    """asyncpg JSONB 需要 JSON 字符串"""
    return json.dumps(value, ensure_ascii=False, default=str)


def split_codes(raw: str) -> List[str]:
    """把批量搜索串按空格 / 逗号（中英文）/ 分号 / 顿号 / 换行拆成 UPC 列表"""
    if not raw:
        return []
    codes: List[str] = []
    for part in _CODE_SPLIT_RE.split(str(raw)):
        part = part.strip()
        if part:
            codes.append(part)
    return codes


# ────────────────────────────── 查询 ──────────────────────────────
def _where_clause(
    status: str = "",
    keyword: str = "",
    remark_blank: bool = False,
    codes: Optional[List[str]] = None,
) -> tuple[str, list]:
    conds: List[str] = []
    params: list = []

    if codes:
        conds.append("u.commodity_code = ANY($" + str(len(params) + 1) + ")")
        params.append(codes)

    if status == "used":
        conds.append("u.is_used_desc = '已使用'")
    elif status == "unused":
        conds.append("u.is_used_desc = '未使用'")
    elif status:
        conds.append("u.is_used_desc = $" + str(len(params) + 1))
        params.append(status)

    if remark_blank:
        conds.append("btrim(coalesce(u.remark, '')) = ''")

    if keyword:
        conds.append(
            "(u.commodity_code ILIKE $"
            + str(len(params) + 1)
            + " OR coalesce(u.remark, '') ILIKE $"
            + str(len(params) + 2)
            + " OR coalesce(u.use_user_name, '') ILIKE $"
            + str(len(params) + 3)
            + ")"
        )
        like = f"%{keyword}%"
        params.extend([like, like, like])

    where = f"WHERE {' AND '.join(conds)}" if conds else ""
    return where, params


async def query_upc(
    page: int = 1,
    page_size: int = 20,
    status: str = "",
    keyword: str = "",
    remark_blank: bool = False,
    codes: Optional[List[str]] = None,
) -> dict:
    page = max(page, 1)
    page_size = min(max(page_size, 1), 200)
    where, params = _where_clause(status, keyword, remark_blank, codes)

    total_row = await db.fetchrow(f"SELECT count(*) AS n FROM upc_items u {where}", *params)
    total = int(total_row["n"]) if total_row else 0

    offset = (page - 1) * page_size
    rows = await db.fetch(
        f"""
        SELECT commodity_code, lingxing_id, code_type, is_used, is_used_desc, remark,
               use_time, gmt_create, use_user_name, created_user_name,
               first_seen_at, last_synced_at, last_change_at
          FROM upc_items u
          {where}
         ORDER BY u.is_used_desc ASC, u.gmt_create DESC NULLS LAST, u.commodity_code ASC
         LIMIT ${len(params) + 1} OFFSET ${len(params) + 2}
        """,
        *params,
        page_size,
        offset,
    )
    return {"items": rows, "total": total, "page": page, "page_size": page_size}


async def summary() -> dict:
    total = await db.fetchrow("SELECT count(*) AS n FROM upc_items")
    used = await db.fetchrow(
        "SELECT count(*) AS n FROM upc_items WHERE is_used_desc = '已使用'"
    )
    unused = await db.fetchrow(
        "SELECT count(*) AS n FROM upc_items WHERE is_used_desc = '未使用'"
    )
    allocatable = await db.fetchrow(
        """
        SELECT count(*) AS n FROM upc_items
         WHERE is_used_desc = '未使用' AND btrim(coalesce(remark, '')) = ''
        """
    )
    pending = await db.fetchrow(
        """
        SELECT count(*) AS n FROM allocation_passes
         WHERE status = 'allocated' AND expires_at > now()
        """
    )
    confirmed = await db.fetchrow(
        "SELECT count(*) AS n FROM allocation_passes WHERE status = 'confirmed'"
    )
    audit_passed = await db.fetchrow(
        "SELECT count(*) AS n FROM audit_records WHERE result = 'passed'"
    )
    audit_failed = await db.fetchrow(
        "SELECT count(*) AS n FROM audit_records WHERE result = 'failed'"
    )
    last_sync_row = await db.fetchrow(
        "SELECT * FROM sync_runs ORDER BY id DESC LIMIT 1"
    )
    return {
        "total": int(total["n"]) if total else 0,
        "used": int(used["n"]) if used else 0,
        "unused": int(unused["n"]) if unused else 0,
        "allocatable": int(allocatable["n"]) if allocatable else 0,
        "pending_passes": int(pending["n"]) if pending else 0,
        "confirmed_passes": int(confirmed["n"]) if confirmed else 0,
        "audit_passed": int(audit_passed["n"]) if audit_passed else 0,
        "audit_failed": int(audit_failed["n"]) if audit_failed else 0,
        "last_sync": last_sync_row,
    }


# ────────────────────────────── 预分配 ──────────────────────────────
async def expire_overdue_passes(conn) -> int:
    """把超过有效期的 allocated 通行证置为 expired（释放 UPC 占用）

    每次同步与每次分配时都会调用；返回本次过期数量并写使用记录。
    """
    rows = await conn.fetch(
        """
        UPDATE allocation_passes
           SET status = 'expired',
               fail_reason = 'pass_expired',
               audit_payload = COALESCE(audit_payload, '{}'::jsonb)
                   || jsonb_build_object(
                        'expired_at', now(),
                        'expire_reason', 'pass_expired')
         WHERE status = 'allocated' AND expires_at <= now()
         RETURNING id, asin, upc, pass_token
        """
    )
    for row in rows:
        await conn.execute(
            """
            INSERT INTO usage_records (
                event_type, asin, upc, source, detail
            ) VALUES ('pass_expired', $1, $2, 'system', $3)
            """,
            row["asin"],
            row["upc"],
            _json(
                {
                    "reason": "ttl_expired",
                    "pass_token": str(row["pass_token"]),
                    "allocation_pass_id": row["id"],
                }
            ),
        )
    return len(rows)


async def allocate_upcs(
    asins: List[str],
    request_id: Optional[str] = None,
) -> dict:
    """为每个 ASIN 预分配一个未使用且备注空白的 UPC，返回分配通行证"""
    request_id = request_id or str(uuid.uuid4())
    results: List[dict] = []
    now = datetime.now(LOCAL_TZ)

    async with db.transaction() as conn:
        await expire_overdue_passes(conn)

        need: List[str] = []
        for asin in asins:
            existing = await conn.fetchrow(
                """
                SELECT * FROM allocation_passes
                 WHERE asin = $1 AND status IN ('allocated', 'confirmed')
                 ORDER BY id DESC LIMIT 1
                """,
                asin,
            )
            if existing:
                row = dict(existing)
                results.append(
                    {
                        "asin": asin,
                        "upc": row["upc"],
                        "pass_token": str(row["pass_token"]),
                        "status": row["status"],
                        "expires_at": row["expires_at"].isoformat()
                        if row.get("expires_at")
                        else None,
                        "reused": True,
                        "message": (
                            "已存在有效通行证，直接复用"
                            if row["status"] == "allocated"
                            else "该 ASIN 已完成审核确认，不可再次分配"
                        ),
                    }
                )
            else:
                need.append(asin)

        if need:
            # 一次锁住足够数量的候选 UPC，避免并发重复分配
            candidates = await conn.fetch(
                """
                SELECT commodity_code FROM upc_items
                 WHERE is_used_desc = '未使用'
                   AND btrim(coalesce(remark, '')) = ''
                   AND NOT EXISTS (
                       SELECT 1 FROM allocation_passes p
                        WHERE p.upc = upc_items.commodity_code
                          AND p.status IN ('allocated', 'confirmed')
                   )
                 ORDER BY gmt_create ASC NULLS LAST, commodity_code ASC
                 LIMIT $1
                 FOR UPDATE SKIP LOCKED
                """,
                len(need),
            )
            candidate_codes = [r["commodity_code"] for r in candidates]

            for idx, asin in enumerate(need):
                if idx >= len(candidate_codes):
                    results.append(
                        {
                            "asin": asin,
                            "upc": None,
                            "pass_token": None,
                            "status": "no_available_upc",
                            "expires_at": None,
                            "reused": False,
                            "message": "当前没有可分配的未使用 UPC（未使用且备注空白）",
                        }
                    )
                    continue

                upc = candidate_codes[idx]
                pass_token = uuid.uuid4()
                expires_at = now + timedelta(seconds=settings.pass_ttl_seconds)
                await conn.execute(
                    """
                    INSERT INTO allocation_passes (
                        pass_token, asin, upc, status, expires_at, audit_payload
                    ) VALUES ($1, $2, $3, 'allocated', $4, $5)
                    """,
                    pass_token,
                    asin,
                    upc,
                    expires_at,
                    _json({"request_id": request_id}),
                )
                await conn.execute(
                    """
                    INSERT INTO usage_records (
                        event_type, asin, upc, source, detail
                    ) VALUES ('pre_allocated', $1, $2, 'api', $3)
                    """,
                    asin,
                    upc,
                    _json({
                        "request_id": request_id,
                        "pass_token": str(pass_token),
                        "expires_at": expires_at.isoformat(),
                    }),
                )
                results.append(
                    {
                        "asin": asin,
                        "upc": upc,
                        "pass_token": str(pass_token),
                        "status": "allocated",
                        "expires_at": expires_at.isoformat(),
                        "reused": False,
                        "message": "预分配成功，请把 UPC 备注写入 ASIN 后调用审核接口",
                    }
                )

    return {
        "request_id": request_id,
        "batch_token": request_id,
        "results": results,
    }


# ────────────────────────────── 审核 ──────────────────────────────
async def audit_usage(
    pass_token_raw: str,
    asin: str,
    upc: str,
    usage_result: Optional[dict],
    request_payload: dict,
    expected_request_id: Optional[str] = None,
) -> dict:
    """审核外部系统对预分配 UPC 的使用结果

    校验链：
    1. 通行证存在、未过期、状态为 allocated
    2. 通行证所属 ASIN / UPC 与请求一致
    3. 回传的“使用结果”与当前库内 UPC 情况一致
    4. 以最新同步后的 remark 校验 UPC 是否已成功写为 ASIN
    """
    reasons: List[str] = []
    try:
        pass_token_uuid = uuid.UUID(str(pass_token_raw).strip())
    except (ValueError, AttributeError) as exc:
        raise ValueError("通行证格式不正确") from exc

    async with db.transaction() as conn:
        pass_row = await conn.fetchrow(
            "SELECT * FROM allocation_passes WHERE pass_token = $1",
            pass_token_uuid,
        )
        if pass_row is None:
            reasons.append("pass_not_found")
        else:
            p = dict(pass_row)
            if p["status"] != "allocated":
                reasons.append(f"pass_status_not_allocated:{p['status']}")
            if p["expires_at"] and p["expires_at"] <= datetime.now(LOCAL_TZ):
                reasons.append("pass_expired")
            if p["asin"] != asin:
                reasons.append("asin_mismatch")
            if p["upc"] != upc:
                reasons.append("upc_mismatch")
            # 若指定了批次号，通行证必须属于该批次（audit_payload.request_id）
            if expected_request_id:
                req_id = None
                payload_raw = p.get("audit_payload")
                if isinstance(payload_raw, str):
                    try:
                        payload_raw = json.loads(payload_raw)
                    except (TypeError, ValueError):
                        payload_raw = None
                if isinstance(payload_raw, dict):
                    req_id = payload_raw.get("request_id")
                if req_id != expected_request_id:
                    reasons.append("batch_mismatch")

            # 回传“使用结果”一致性
            report = usage_result or {}
            if report.get("asin") and str(report.get("asin")).strip().upper() != asin:
                reasons.append("report_asin_mismatch")
            if report.get("upc") and str(report.get("upc")).strip() != upc:
                reasons.append("report_upc_mismatch")
            if report.get("remark") is not None:
                reported_remark = str(report.get("remark")).strip()
                if reported_remark and reported_remark.upper() != asin:
                    reasons.append("report_remark_mismatch")
            if report.get("is_used_desc"):
                current_item = await conn.fetchrow(
                    "SELECT * FROM upc_items WHERE commodity_code = $1", upc
                )
                if current_item and str(report.get("is_used_desc")).strip() != current_item["is_used_desc"]:
                    reasons.append("report_status_mismatch")

            # 最新 UPC 情况：remark 是否已填写成功
            current = await conn.fetchrow(
                "SELECT * FROM upc_items WHERE commodity_code = $1", upc
            )
            verified: dict = {}
            remark_confirmed = False
            if current is None:
                reasons.append("upc_not_found")
            else:
                cur = dict(current)
                remark_confirmed = bool(cur.get("remark")) and str(cur["remark"]).strip() == asin
                verified = {
                    "commodity_code": cur["commodity_code"],
                    "is_used": cur["is_used"],
                    "is_used_desc": cur["is_used_desc"],
                    "remark": cur["remark"],
                    "remark_confirmed": remark_confirmed,
                    "use_user_name": cur["use_user_name"],
                    "use_time": cur["use_time"].isoformat() if cur.get("use_time") else None,
                    "last_synced_at": cur["last_synced_at"].isoformat()
                    if cur.get("last_synced_at")
                    else None,
                }
                if not remark_confirmed:
                    reasons.append("remark_not_written")
                if settings.audit_require_used and str(cur["is_used_desc"]) != "已使用":
                    reasons.append("upc_not_marked_used")

        audit_token = uuid.uuid4()
        passed = not reasons

        certificate = {
            "audit_token": str(audit_token),
            "pass_token": str(pass_token_uuid),
            "asin": asin,
            "upc": upc,
            "result": "passed" if passed else "failed",
            "reasons": reasons,
            "remark_confirmed": (
                verified.get("remark_confirmed", False) if pass_row else False
            ),
            "issued_at": datetime.now(LOCAL_TZ).isoformat(),
        }

        if pass_row:
            p = dict(pass_row)
            if passed:
                await conn.execute(
                    """
                    UPDATE allocation_passes
                       SET status = 'confirmed', confirmed_at = now(), fail_reason = NULL,
                           audit_payload = $2
                     WHERE id = $1
                    """,
                    p["id"],
                    _json(request_payload),
                )
            elif p["status"] == "allocated":
                # 仅“已分配”状态可被本次审核作废；过期置 expired，其余置 failed
                new_status = "expired" if "pass_expired" in reasons else "failed"
                await conn.execute(
                    """
                    UPDATE allocation_passes
                       SET status = $2, fail_reason = $3, audit_payload = $4
                     WHERE id = $1
                    """,
                    p["id"],
                    new_status,
                    ",".join(reasons) or "audit_failed",
                    _json(request_payload),
                )

        await conn.execute(
            """
            INSERT INTO audit_records (
                audit_token, pass_token, asin, upc, result, reasons,
                request_payload, verified, certificate
            ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9)
            """,
            audit_token,
            pass_token_uuid,
            asin,
            upc,
            "passed" if passed else "failed",
            _json(reasons),
            _json(request_payload),
            _json(verified) if verified else None,
            _json(certificate),
        )

        await conn.execute(
            """
            INSERT INTO usage_records (
                event_type, asin, upc, source,
                remark_new, is_used_new, detail
            ) VALUES ($1, $2, $3, 'api', $4, $5, $6)
            """,
            "usage_confirmed" if passed else "usage_rejected",
            asin,
            upc,
            verified.get("remark") if verified else None,
            verified.get("is_used_desc") if verified else None,
            _json({
                "pass_token": str(pass_token_uuid),
                "audit_token": str(audit_token),
                "result": "passed" if passed else "failed",
                "reasons": reasons,
            }),
        )

    return certificate


async def audit_batch(
    items: List[dict],
    batch_token: Optional[str] = None,
) -> dict:
    """批量审核：一次核验多组 UPC-ASIN

    items 每项：
      {asin, upc, pass_token?, usage_result?}
    - 提供了 pass_token：直接核验（如给了 batch_token 还会校验归属批次）
    - 未提供 pass_token 但给了 batch_token：按“批次号 + asin + upc”自动查找
      该批次下的预分配通行证
    """
    results: List[dict] = []
    for idx, item in enumerate(items):
        asin = item["asin"]
        upc = item["upc"]
        usage_result = item.get("usage_result")
        pass_token = item.get("pass_token")
        payload = {
            "batch_token": batch_token,
            "item_index": idx,
            "item": {
                "asin": asin,
                "upc": upc,
                "usage_result": usage_result,
            },
        }

        if not pass_token:
            if not batch_token:
                # 没有通行证也没有批次号：构造不存在凭证，走 pass_not_found 流程留痕
                pass_token = str(uuid.uuid4())
            else:
                row = await db.fetchrow(
                    """
                    SELECT * FROM allocation_passes
                     WHERE audit_payload->>'request_id' = $1
                       AND asin = $2 AND upc = $3 AND status = 'allocated'
                     ORDER BY id DESC LIMIT 1
                    """,
                    str(batch_token).strip(),
                    asin,
                    upc,
                )
                pass_token = str(row["pass_token"]) if row else str(uuid.uuid4())

        cert = await audit_usage(
            pass_token_raw=pass_token,
            asin=asin,
            upc=upc,
            usage_result=usage_result,
            request_payload=payload,
            expected_request_id=(str(batch_token).strip() if batch_token else None),
        )
        results.append(cert)

    passed = sum(1 for c in results if c["result"] == "passed")
    return {
        "batch_token": str(batch_token).strip() if batch_token else None,
        "summary": {
            "total": len(results),
            "passed": passed,
            "failed": len(results) - passed,
        },
        "results": results,
    }


# ────────────────────────────── 列表辅助 ──────────────────────────────
async def list_passes(page: int = 1, page_size: int = 20) -> dict:
    page = max(page, 1)
    page_size = min(max(page_size, 1), 200)
    total = await db.fetchrow("SELECT count(*) AS n FROM allocation_passes")
    rows = await db.fetch(
        """
        SELECT * FROM allocation_passes
         ORDER BY id DESC
         LIMIT $1 OFFSET $2
        """,
        page_size,
        (page - 1) * page_size,
    )
    return {
        "items": rows,
        "total": int(total["n"]) if total else 0,
        "page": page,
        "page_size": page_size,
    }


async def list_usage(page: int = 1, page_size: int = 20) -> dict:
    page = max(page, 1)
    page_size = min(max(page_size, 1), 200)
    total = await db.fetchrow("SELECT count(*) AS n FROM usage_records")
    rows = await db.fetch(
        """
        SELECT * FROM usage_records
         ORDER BY id DESC
         LIMIT $1 OFFSET $2
        """,
        page_size,
        (page - 1) * page_size,
    )
    return {
        "items": rows,
        "total": int(total["n"]) if total else 0,
        "page": page,
        "page_size": page_size,
    }


async def list_audits(page: int = 1, page_size: int = 20) -> dict:
    page = max(page, 1)
    page_size = min(max(page_size, 1), 200)
    total = await db.fetchrow("SELECT count(*) AS n FROM audit_records")
    rows = await db.fetch(
        """
        SELECT * FROM audit_records
         ORDER BY id DESC
         LIMIT $1 OFFSET $2
        """,
        page_size,
        (page - 1) * page_size,
    )
    return {
        "items": rows,
        "total": int(total["n"]) if total else 0,
        "page": page,
        "page_size": page_size,
    }


# ─────────────────── 阶段二导入失败异常 ASIN（临时） ───────────────────
async def report_import_errors(payload: dict) -> dict:
    """接收阶段二上传失败 JSON 并逐行入库（request_id+asin+row 幂等）"""
    request_id = str(payload.get("request_id") or "").strip()
    error_list = payload.get("error_list") or []
    meta = {
        "code": payload.get("code"),
        "msg": payload.get("msg", ""),
        "file_url": payload.get("file_url") or payload.get("fileUrl"),
        "succ_num": payload.get("succ_num"),
        "fail_num": payload.get("fail_num"),
        "request_id": request_id,
    }
    inserted = 0
    updated = 0

    async with db.transaction() as conn:
        for item in error_list:
            if not isinstance(item, dict):
                continue
            asin = str(item.get("asin") or "").strip()
            row_no = int(item.get("row") or 0)
            result_row = await conn.fetchrow(
                """
                INSERT INTO import_error_records (
                    request_id, code, msg, file_url, succ_num, fail_num,
                    asin, fnsku, gtin, msku, err_msg, row_no, raw
                ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13)
                ON CONFLICT (request_id, asin, row_no) DO UPDATE SET
                    code = EXCLUDED.code,
                    msg = EXCLUDED.msg,
                    file_url = EXCLUDED.file_url,
                    succ_num = EXCLUDED.succ_num,
                    fail_num = EXCLUDED.fail_num,
                    fnsku = EXCLUDED.fnsku,
                    gtin = EXCLUDED.gtin,
                    msku = EXCLUDED.msku,
                    err_msg = EXCLUDED.err_msg,
                    raw = EXCLUDED.raw
                RETURNING (xmax = 0) AS is_new
                """,
                request_id,
                meta["code"],
                meta["msg"],
                meta["file_url"],
                meta["succ_num"],
                meta["fail_num"],
                asin,
                item.get("fnsku") or "",
                item.get("gtin") or "",
                item.get("msku") or "",
                item.get("msg") or "",
                row_no,
                _json({"report": meta, "item": item}),
            )
            if result_row and result_row["is_new"]:
                inserted += 1
            else:
                updated += 1

    return {
        "request_id": request_id,
        "saved": inserted + updated,
        "inserted": inserted,
        "updated": updated,
        "rows_in_payload": len(error_list),
    }


def _parse_iso_dt(value: str) -> Optional[datetime]:
    """解析 ISO 8601 时间参数（支持带时区偏移 / 仅日期）；无时区按东八区处理

    asyncpg 的 timestamptz 参数只接受 datetime，不能直接传字符串，故先在此转换。
    """
    text = (value or "").strip()
    if not text:
        return None
    try:
        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        logger.warning("无法解析时间参数: %r", value)
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=LOCAL_TZ)
    return dt


async def query_import_errors(
    page: int = 1,
    page_size: int = 20,
    asin: str = "",
    request_id: str = "",
    date_from: str = "",
    date_to: str = "",
) -> dict:
    """按 ASIN / 批次 / 时间范围拉取导入失败异常记录"""
    page = max(page, 1)
    page_size = min(max(page_size, 1), 500)
    conds: List[str] = []
    params: list = []

    if asin:
        conds.append("r.asin = $" + str(len(params) + 1))
        params.append(asin)
    if request_id:
        conds.append("r.request_id = $" + str(len(params) + 1))
        params.append(request_id)
    if date_from:
        dt_from = _parse_iso_dt(date_from)
        if dt_from is not None:
            conds.append("r.created_at >= $" + str(len(params) + 1))
            params.append(dt_from)
    if date_to:
        dt_to = _parse_iso_dt(date_to)
        if dt_to is not None:
            conds.append("r.created_at <= $" + str(len(params) + 1))
            params.append(dt_to)

    where = f"WHERE {' AND '.join(conds)}" if conds else ""
    total_row = await db.fetchrow(
        f"SELECT count(*) AS n FROM import_error_records r {where}", *params
    )
    total = int(total_row["n"]) if total_row else 0
    rows = await db.fetch(
        f"""
        SELECT id, request_id, code, msg, file_url, succ_num, fail_num,
               asin, fnsku, gtin, msku, err_msg, row_no, created_at
          FROM import_error_records r
          {where}
         ORDER BY r.id DESC
         LIMIT ${len(params) + 1} OFFSET ${len(params) + 2}
        """,
        *params,
        page_size,
        (page - 1) * page_size,
    )
    return {
        "items": rows,
        "total": total,
        "page": page,
        "page_size": page_size,
    }


# ─────────────────── 异常 UPC（重复绑定 / 备注残留） ───────────────────
# upc_items.remark 存放的是该 UPC 绑定的 ASIN（审核时校验 remark == asin）。
_ABNORMAL_CTE = """
WITH grouped AS (
    SELECT commodity_code,
           btrim(remark) AS asin,
           is_used_desc,
           use_time,
           gmt_create,
           use_user_name,
           created_user_name,
           last_change_at,
           last_synced_at,
           count(*) OVER (PARTITION BY btrim(remark)) AS asin_upc_count,
           row_number() OVER (
               PARTITION BY btrim(remark)
               ORDER BY (is_used_desc = '已使用') DESC,
                        use_time DESC NULLS LAST,
                        gmt_create DESC NULLS LAST,
                        commodity_code DESC
           ) AS rn
      FROM upc_items
     WHERE btrim(coalesce(remark, '')) <> ''
),
abnormal AS (
    SELECT g.commodity_code,
           g.asin,
           g.is_used_desc,
           g.use_time,
           g.gmt_create,
           g.use_user_name,
           g.created_user_name,
           g.last_change_at,
           g.last_synced_at,
           g.asin_upc_count,
           CASE WHEN g.asin_upc_count > 1 THEN 'duplicate_binding'
                ELSE 'remark_residual' END AS abnormal_type,
           (SELECT array_agg(g2.commodity_code ORDER BY g2.commodity_code)
              FROM grouped g2
             WHERE g2.asin = g.asin) AS related_upcs
      FROM grouped g
     WHERE (g.asin_upc_count > 1 AND g.rn > 1)
        OR (g.asin_upc_count = 1 AND g.is_used_desc = '未使用')
)
"""


async def query_abnormal_upcs(
    page: int = 1,
    page_size: int = 20,
    abnormal_type: str = "",
    keyword: str = "",
) -> dict:
    """异常 UPC 明细（只读，供人工核对/清理）

    判定规则：
    - duplicate_binding（重复绑定）：同一 ASIN 备注同时挂在多个 UPC 上，
      本条不是其中「最新有效」的那一条（即已被新 UPC 取代、仍保留备注的旧 UPC）。
    - remark_residual（备注残留）：备注非空但领星状态为「未使用」的 UPC，
      通常是旧 UPC 进入系统弃用列表后遗留的备注。
    """
    page = max(page, 1)
    page_size = min(max(page_size, 1), 500)

    conds: List[str] = []
    params: list = []
    if abnormal_type in ("duplicate_binding", "remark_residual"):
        conds.append("a.abnormal_type = $" + str(len(params) + 1))
        params.append(abnormal_type)
    if keyword:
        conds.append(
            "(a.commodity_code ILIKE $"
            + str(len(params) + 1)
            + " OR a.asin ILIKE $"
            + str(len(params) + 2)
            + " OR coalesce(a.use_user_name, '') ILIKE $"
            + str(len(params) + 3)
            + ")"
        )
        like = f"%{keyword}%"
        params.extend([like, like, like])

    where = f"WHERE {' AND '.join(conds)}" if conds else ""

    total_row = await db.fetchrow(
        f"{_ABNORMAL_CTE} SELECT count(*) AS n FROM abnormal a {where}", *params
    )
    total = int(total_row["n"]) if total_row else 0

    offset = (page - 1) * page_size
    rows = await db.fetch(
        f"""
        {_ABNORMAL_CTE}
        SELECT a.*
          FROM abnormal a
          {where}
         ORDER BY a.abnormal_type ASC, a.asin ASC, a.commodity_code ASC
         LIMIT ${len(params) + 1} OFFSET ${len(params) + 2}
        """,
        *params,
        page_size,
        offset,
    )
    return {"items": rows, "total": total, "page": page, "page_size": page_size}
