# -*- coding: utf-8 -*-
"""Runtime task tracking and cooperative cancellation.

Tasks are persisted in Redis for display across application restarts. Cancellation
events are process-local and checked by proxy_engine at request/pagination
boundaries. A network call already in flight can only stop after that call
returns or reaches its configured timeout.
"""
import json
import logging
import threading
import time
import uuid
from datetime import datetime

from . import storage

logger = logging.getLogger(__name__)

_TASK_KEY = "lx:task:{task_id}"
_TASK_INDEX = "lx:task_index"
_TASK_TTL = 7 * 24 * 3600
_MAX_TASKS = 300
_events = {}
_lock = threading.Lock()


def _now():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _clip(value, limit=8000):
    if value is None:
        return None
    if not isinstance(value, str):
        try:
            value = json.dumps(value, ensure_ascii=False)
        except Exception:
            value = str(value)
    return value if len(value) <= limit else value[:limit] + "...[truncated]"


def _get(task_id):
    return storage.get_json(_TASK_KEY.format(task_id=task_id)) or {}


def _save(task):
    task["updated_at"] = _now()
    storage.set_json(
        _TASK_KEY.format(task_id=task["task_id"]),
        task,
        ttl=_TASK_TTL,
    )
    return task


def create_task(user_id, kind, request_info=None):
    task_id = uuid.uuid4().hex
    task = {
        "task_id": task_id,
        "user_id": user_id,
        "kind": kind,
        "status": "queued",
        "created_at": _now(),
        "started_at": "",
        "finished_at": "",
        "duration": None,
        "request": request_info or {},
        "result": {},
        "events": [],
        "cancel_requested_at": "",
    }
    event = threading.Event()
    with _lock:
        _events[task_id] = event
    _save(task)
    storage.append_to_list(_TASK_INDEX, task_id, max_items=_MAX_TASKS)
    logger.info(f"任务已接收: {task_id} kind={kind} user={user_id}")
    return task, event


def add_event(task_id, message, level="info", data=None):
    task = _get(task_id)
    if not task:
        return {}
    events = list(task.get("events") or [])
    event = {
        "time": _now(),
        "level": level,
        "message": str(message or "")[:1000],
    }
    if data is not None:
        event["data"] = _clip(data, 2000)
    events.append(event)
    task["events"] = events[-100:]
    logger.log(
        {"error": logging.ERROR, "warning": logging.WARNING}.get(level, logging.INFO),
        f"任务 {task_id}: {message}",
    )
    return _save(task)


def start_task(task_id):
    task = _get(task_id)
    if not task:
        return {}
    task["status"] = "running"
    task["started_at"] = _now()
    _save(task)
    return add_event(task_id, "任务开始执行")


def finish_task(task_id, status, result=None, message=""):
    task = _get(task_id)
    if not task:
        return {}
    task["status"] = status
    task["finished_at"] = _now()
    if task.get("started_at"):
        try:
            started = datetime.fromisoformat(task["started_at"])
            task["duration"] = round((datetime.now().astimezone() - started).total_seconds(), 3)
        except Exception:
            task["duration"] = None
    task["result"] = {
        "success": bool((result or {}).get("success")),
        "error": (result or {}).get("error", ""),
        "message": _clip((result or {}).get("message", message), 2000),
        "total": (result or {}).get("total"),
        "pages": (result or {}).get("pages"),
    }
    _save(task)
    add_event(task_id, message or f"任务结束: {status}", level="error" if status == "failed" else "info")
    with _lock:
        _events.pop(task_id, None)
    return task


def cancel_task(task_id):
    task = _get(task_id)
    if not task:
        return {"ok": False, "code": "not_found", "message": "任务不存在或已过期"}
    status = task.get("status")
    if status not in ("queued", "running", "cancelling"):
        return {
            "ok": False,
            "code": "already_finished",
            "message": f"任务已结束，当前状态: {status}",
            "task": task,
        }
    with _lock:
        event = _events.get(task_id)
    if event is None:
        return {"ok": False, "code": "not_active", "message": "任务当前不在本进程运行"}
    event.set()
    task["status"] = "cancelling"
    task["cancel_requested_at"] = _now()
    _save(task)
    add_event(task_id, "已收到主动终止请求，等待当前步骤退出", level="warning")
    logger.warning(f"任务终止请求已接受: {task_id}")
    return {"ok": True, "code": "accepted", "message": "终止请求已接受", "task": task}


def is_cancel_requested(task_id):
    with _lock:
        event = _events.get(task_id)
    return bool(event and event.is_set())


def list_tasks(limit=100):
    limit = max(1, min(int(limit or 100), 300))
    ids = storage.get_list(_TASK_INDEX, 0, limit - 1) or []
    tasks = []
    for task_id in ids:
        task = _get(task_id)
        if task:
            tasks.append(task)
    return tasks


def get_task(task_id):
    return _get(task_id)


def mark_interrupted_tasks():
    """At process startup, close tasks that were active in a previous process."""
    count = 0
    for task in list_tasks(_MAX_TASKS):
        if task.get("status") in ("queued", "running", "cancelling"):
            task["status"] = "interrupted"
            task["finished_at"] = _now()
            _save(task)
            add_event(task["task_id"], "服务重启，运行中的任务已中断", level="error")
            count += 1
    return count
