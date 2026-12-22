import json
import logging
import time
from datetime import datetime, timezone

from . import storage

logger = logging.getLogger(__name__)

_LOG_KEY = "logs:{user_id}"
_LOG_PREFIX = "logs:"
_MAX_LOGS = 1000


def record_log(user_id: str, url: str, success: bool, duration: float, error: str = "", extra: dict = None):
    now = time.time()
    entry = {
        "user_id": user_id,
        "url": url,
        "success": success,
        "duration": round(duration, 3),
        "error": error or "",
        "timestamp": datetime.now().isoformat(),
        # 时间戳（UTC 秒）：便于前端按浏览器本地时区展示 / 按日期筛选
        "ts": round(now, 3),
    }
    if extra:
        entry.update(extra)
    storage.append_to_list(_LOG_KEY.format(user_id=user_id), json.dumps(entry, ensure_ascii=False), max_items=_MAX_LOGS)


def get_logs(user_id: str, limit: int = 50) -> list:
    raw = storage.get_list(_LOG_KEY.format(user_id=user_id), 0, limit - 1)
    logs = []
    for item in raw:
        try:
            logs.append(json.loads(item))
        except (json.JSONDecodeError, TypeError):
            continue
    return logs


def _load_user_logs(user_id: str, limit: int = _MAX_LOGS) -> list:
    """读取单个用户的全部日志（按写入顺序，最新在前）"""
    raw = storage.get_list(_LOG_KEY.format(user_id=user_id), 0, limit - 1)
    logs = []
    for item in raw:
        try:
            entry = json.loads(item)
        except (json.JSONDecodeError, TypeError):
            continue
        if not isinstance(entry, dict):
            continue
        if not entry.get("user_id"):
            entry["user_id"] = user_id
        logs.append(entry)
    return logs


def list_log_users() -> list:
    """返回有调用日志的用户ID列表（跨用户查询用）"""
    users = set()
    for key in storage.scan_keys(_LOG_PREFIX + "*"):
        uid = key[len(_LOG_PREFIX):]
        if uid:
            users.add(uid)
    return sorted(users)


def server_tz_offset_minutes() -> int:
    """服务器时区相对 UTC 的偏移（分钟，东为正）"""
    try:
        off = datetime.now().astimezone().utcoffset()
        return int(off.total_seconds() // 60) if off else 0
    except Exception:
        return 0


def _entry_epoch(entry: dict) -> float:
    """日志的真实 UTC 时间戳（秒）。

    新日志直接带 ts；旧日志没有 ts，其 timestamp 为「服务器本地时间」的
    ISO 字符串，按服务器时区换算回 UTC，保证新旧日志排序/筛选一致。
    """
    ts = entry.get("ts")
    if isinstance(ts, (int, float)):
        return float(ts)
    raw = str(entry.get("timestamp") or "")
    if not raw:
        return 0.0
    try:
        naive_as_utc = datetime.fromisoformat(raw).replace(tzinfo=timezone.utc).timestamp()
    except (TypeError, ValueError):
        return 0.0
    return naive_as_utc - server_tz_offset_minutes() * 60


def _log_day(entry: dict, tz_offset_minutes: int = 0) -> str:
    """日志在调用方时区下的日期（YYYY-MM-DD）"""
    epoch = _entry_epoch(entry)
    if not epoch:
        return str(entry.get("timestamp") or "")[:10]
    try:
        return datetime.fromtimestamp(epoch + tz_offset_minutes * 60,
                                      tz=timezone.utc).strftime("%Y-%m-%d")
    except (OverflowError, OSError, ValueError):
        return str(entry.get("timestamp") or "")[:10]


def _sort_key(entry: dict) -> float:
    return _entry_epoch(entry)


def query_logs(user_id: str = None, all_users: bool = False, status: str = None,
               start_date: str = None, end_date: str = None, keyword: str = None,
               tz_offset_minutes: int = 0) -> list:
    """查询调用日志：跨用户聚合 + 条件筛选，按时间倒序返回。

    Args:
        user_id:  指定用户（all_users=False 时生效）
        all_users: True 时聚合所有用户的日志
        status:   "success" 仅成功 / "fail" 仅失败 / 其他为全部
        start_date / end_date: "YYYY-MM-DD"（含边界）
        keyword:  URL / 错误信息模糊匹配（不区分大小写）
        tz_offset_minutes: 调用方时区相对 UTC 的偏移（分钟），用于按日期筛选
    """
    if all_users:
        users = list_log_users()
    elif user_id:
        users = [user_id]
    else:
        users = []

    items = []
    for uid in users:
        items.extend(_load_user_logs(uid))

    start_date = (start_date or "").strip()
    end_date = (end_date or "").strip()
    keyword = (keyword or "").strip().lower()
    status = (status or "").strip().lower()

    def _keep(entry: dict) -> bool:
        day = _log_day(entry, tz_offset_minutes)
        if start_date and day < start_date:
            return False
        if end_date and day > end_date:
            return False
        if status == "success" and not entry.get("success"):
            return False
        if status == "fail" and entry.get("success"):
            return False
        if keyword:
            haystack = f"{entry.get('url', '')} {entry.get('error', '')}".lower()
            if keyword not in haystack:
                return False
        return True

    items = [e for e in items if _keep(e)]
    items.sort(key=_sort_key, reverse=True)
    return items
