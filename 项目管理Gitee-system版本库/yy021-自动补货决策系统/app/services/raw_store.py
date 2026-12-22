# -*- coding: utf-8 -*-
"""API 原始响应归档：只向 api_raw_responses 写入分级后的诊断数据。

策略：
  - 失败、字段异常：尽量保存完整响应；
  - 高频成功大响应：按来源确定性采样；
  - 未采样的成功响应：只保存来源、请求、状态、大小和结构摘要；
  - 大正文以未压缩 JSON 文件归档，数据库只保存 NAS 路径。

本模块不会修改任何业务表。归档失败时本批不入库并留待重试，避免大正文回写主库。
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import threading
from datetime import date, datetime

from app.database import async_session_factory
from app.models.api_raw import ApiRawResponse

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEFAULT_ARCHIVE_ROOT = os.environ.get(
    "API_RAW_ARCHIVE_DIR",
    os.path.join(ROOT, "_archive", "api_raw"),
)
DEFAULT_NAS_ARCHIVE_BASE = os.environ.get(
    "API_RAW_NAS_BASE",
    r"\\192.168.40.3\home\yy021-Zenyth-Auto-DB\yy021-api-raw-archive\api_raw",
)
# 完整原始响应一律外置；成功但未采样的高频响应仍只保存结构摘要。
SUCCESS_INLINE_LIMIT = 0
FAILURE_INLINE_LIMIT = 0

# 只对已确认的高频、大体积成功响应采样；小接口成功响应仍完整保存。
HIGH_VOLUME_SAMPLE_DIVISORS = {
    "showOnline": 100,
    "showOnline_scraper": 100,
    "sales_statistics": 50,
    "product_lists": 50,
    "profit_report": 20,
    "orderListsV2": 20,
    "storage_lists": 20,
    "purchase_plan_new": 20,
    "purchase_order_board": 20,
    "ad_campaign_report": 50,
}

_lock = threading.Lock()
_queue: list[dict] = []


def _to_jsonable(response):
    if response is None:
        return None
    if isinstance(response, (dict, list)):
        return response
    if isinstance(response, str):
        try:
            return json.loads(response)
        except (ValueError, TypeError):
            return {"raw_text": response[:100000]}
    return {"raw_text": str(response)[:100000]}


def _json_bytes(value) -> bytes:
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    ).encode("utf-8")


def _content_hash(
    source,
    url,
    method,
    params,
    body_bytes: bytes,
) -> str:
    request_bytes = _json_bytes(
        {
            "source": source,
            "url": url,
            "method": method,
            "params": params,
        }
    )
    hasher = hashlib.sha256()
    hasher.update(request_bytes)
    hasher.update(b"\n")
    hasher.update(body_bytes)
    return hasher.hexdigest()


def _response_summary(response) -> dict:
    summary = {"capture": "metadata_only"}
    if isinstance(response, dict):
        summary["success"] = response.get("success")
        summary["keys"] = sorted(str(key) for key in response.keys())
        data = response.get("data")
        if isinstance(data, list):
            summary["data_count"] = len(data)
    elif isinstance(response, list):
        summary["data_count"] = len(response)
    elif response is None:
        summary["empty"] = True
    return summary


def _is_failure(response, status_code: int | None, error: str | None) -> bool:
    if error or (status_code is not None and status_code >= 400):
        return True
    return isinstance(response, dict) and response.get("success") is False


def _safe_source(source: str) -> str:
    value = re.sub(r"[^0-9A-Za-z._-]+", "_", source).strip("._")
    return value[:80] or "unknown"


def _archive_path(source: str, fetch_date: date, content_hash: str) -> str:
    return "/".join(
        [
            f"{fetch_date:%Y}",
            f"{fetch_date:%m}",
            f"{fetch_date:%d}",
            _safe_source(source),
            f"{content_hash}.json",
        ]
    )


def _nas_archive_path(relative_path: str) -> str:
    return (
        DEFAULT_NAS_ARCHIVE_BASE.rstrip("\\/")
        + "\\"
        + relative_path.replace("/", "\\")
    )


def prepare_raw_item(
    source,
    response,
    asin=None,
    url=None,
    method=None,
    params=None,
    status_code=200,
    error=None,
    fetch_date=None,
    capture_reason: str | None = None,
) -> dict:
    """按策略构造一条待入库记录；大正文暂存于内存，由 archive 阶段落盘。"""
    source = str(source)[:80]
    fetch_day = fetch_date or date.today()
    if isinstance(fetch_day, datetime):
        fetch_day = fetch_day.date()
    body = _to_jsonable(response)
    body_bytes = _json_bytes(body)
    content_hash = _content_hash(source, url, method, params, body_bytes)

    failure = _is_failure(body, status_code, error)
    reason = capture_reason
    if reason is None:
        if failure:
            reason = "failure"
        else:
            divisor = HIGH_VOLUME_SAMPLE_DIVISORS.get(source)
            if divisor:
                sample = int(content_hash[:16], 16) % divisor
                reason = "success_sample" if sample == 0 else "success_metadata"
            else:
                reason = "success_full"

    item = {
        "source": source,
        "asin": asin,
        "request_url": url,
        "request_method": method,
        "request_params": params,
        "response_raw": body,
        "status_code": status_code,
        "error": str(error)[:2000] if error else None,
        "capture_reason": reason,
        "body_bytes": len(body_bytes),
        "content_hash": content_hash,
        "archive_path": None,
        "is_truncated": False,
        "fetch_date": fetch_day,
    }

    if reason == "success_metadata":
        item["response_raw"] = _response_summary(body)
        item["is_truncated"] = True
        return item

    inline_limit = FAILURE_INLINE_LIMIT if failure else SUCCESS_INLINE_LIMIT
    if len(body_bytes) > inline_limit:
        relative_path = _archive_path(source, fetch_day, content_hash)
        item["archive_path"] = _nas_archive_path(relative_path)
        item["response_raw"] = None
        item["is_truncated"] = True
        item["_archive_relative_path"] = relative_path
        item["_archive_body"] = body
        item["_archive_body_bytes"] = body_bytes
    return item


def _write_archive(item: dict, archive_root: str | None = None) -> str:
    body_bytes = item["_archive_body_bytes"]
    relative_path = item["_archive_relative_path"]
    root = archive_root or DEFAULT_ARCHIVE_ROOT
    target = os.path.join(root, *relative_path.split("/"))
    os.makedirs(os.path.dirname(target), exist_ok=True)
    if not os.path.exists(target):
        temporary = f"{target}.{threading.get_ident()}.tmp"
        with open(temporary, "wb") as handle:
            handle.write(body_bytes)
        os.replace(temporary, target)
    item.pop("_archive_body", None)
    item.pop("_archive_body_bytes", None)
    item.pop("_archive_relative_path", None)
    return target


def _archive_items(
    items: list[dict],
    archive_root: str | None = None,
) -> list[dict]:
    """写入待外置正文，返回暂时写入失败、需要重试的记录。"""
    failed: list[dict] = []
    for item in items:
        if "_archive_body" not in item:
            continue
        try:
            _write_archive(item, archive_root)
        except Exception:
            # 大正文只允许落在未压缩 JSON；写入失败时整条记录留待下次重试。
            failed.append(item)
    return failed


def collect_raw(
    source,
    response,
    asin=None,
    url=None,
    method=None,
    params=None,
    status_code=200,
    error=None,
    fetch_date=None,
    capture_reason: str | None = None,
):
    """同步收集一条分级原始响应，不阻塞调用方。"""
    try:
        item = prepare_raw_item(
            source,
            response,
            asin=asin,
            url=url,
            method=method,
            params=params,
            status_code=status_code,
            error=error,
            fetch_date=fetch_date,
            capture_reason=capture_reason,
        )
        with _lock:
            _queue.append(item)
    except Exception:  # noqa: BLE001
        pass


async def flush_raw(batch_size: int = 200) -> int:
    """归档队列中的大正文并批量写入 api_raw_responses。"""
    with _lock:
        items = _queue[:batch_size]
        del _queue[:batch_size]
    if not items:
        return 0
    failed = _archive_items(items)
    failed_ids = {id(item) for item in failed}
    items = [item for item in items if id(item) not in failed_ids]
    if failed:
        with _lock:
            _queue[0:0] = failed
    if not items:
        return 0
    try:
        async with async_session_factory() as session:
            for item in items:
                session.add(ApiRawResponse(**item))
            await session.commit()
        return len(items)
    except Exception:  # noqa: BLE001
        with _lock:
            _queue[0:0] = items
        return 0


async def save_raw(
    source,
    response,
    asin=None,
    url=None,
    method=None,
    params=None,
    status_code=200,
    error=None,
    fetch_date=None,
    capture_reason: str | None = None,
) -> bool:
    """异步直接写入一条分级原始响应。"""
    try:
        item = prepare_raw_item(
            source,
            response,
            asin=asin,
            url=url,
            method=method,
            params=params,
            status_code=status_code,
            error=error,
            fetch_date=fetch_date,
            capture_reason=capture_reason,
        )
        if _archive_items([item]):
            return False
        async with async_session_factory() as session:
            session.add(ApiRawResponse(**item))
            await session.commit()
        return True
    except Exception:  # noqa: BLE001
        return False
