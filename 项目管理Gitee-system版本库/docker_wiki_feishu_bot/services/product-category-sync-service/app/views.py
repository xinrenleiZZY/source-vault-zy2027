"""页面用的数据组装：调度行 / 任务日志 / 配置中心视图（从 `app.main` 拆出，防超行数）。"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from backend.plugin_env import (
    ROOT,
    config_sources,
    read_env,
    settings_path,
    work_root,
)

from .config_fields import FIELDS
from .tasks import TASKS
from .timetable import CRON_JOBS

__all__ = [
    "dry_run_state",
    "latest_detail",
    "log_text",
    "read_work_json",
    "scheduler_rows",
    "settings_view",
    "storage_status",
]


def _read_json(path: Path) -> dict[str, Any]:
    """读一个 JSON 对象；不存在或坏了返回空字典。"""
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def read_work_json(name: str) -> dict[str, Any]:
    """读 `<work>/<name>`（如 `schedule_last_run.json`）；缺失/坏了返回空字典。"""
    return _read_json(work_root() / name)


def latest_detail() -> dict[str, Any]:
    """最近一轮明细（`<work>/runs/*.json` 里文件名最大的那份）。"""
    files = sorted((work_root() / "runs").glob("*.json"))
    return _read_json(files[-1]) if files else {}


def dry_run_state() -> bool:
    """当前 `DRY_RUN`：True=只试算，False=真实写回。"""
    raw = str(read_env(ROOT / ".env").get("DRY_RUN", "true")).strip().lower()
    return raw not in ("0", "false", "no", "off")


def storage_status() -> dict[str, Any]:
    """配置落盘位置与状态（看命名卷有没有挂上）。"""
    path = settings_path()
    try:
        stat = path.stat()
    except OSError:
        return {
            "work_dir": str(work_root()),
            "settings_path": str(path),
            "settings_exists": False,
            "settings_mtime": "",
        }
    return {
        "work_dir": str(work_root()),
        "settings_path": str(path),
        "settings_exists": True,
        "settings_mtime": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(stat.st_mtime)),
    }


def scheduler_rows(scheduler: Any) -> list[dict[str, Any]]:
    """每条调度：任务名 / cron / 下次触发时间。

    Args:
        scheduler: APScheduler 实例或 None。

    Returns:
        调度行列表。
    """
    titles = {str(item["id"]): str(item["title"]) for item in TASKS}
    rows: list[dict[str, Any]] = []
    for spec in CRON_JOBS:
        job = scheduler.get_job(spec["id"]) if scheduler is not None else None
        nxt = getattr(job, "next_run_time", None) if job is not None else None
        rows.append(
            {
                "id": spec["id"],
                "job": spec["job"],
                "title": titles.get(str(spec["job"]), str(spec["job"])),
                "cron": spec.get("cron", ""),
                "next_run": nxt.isoformat() if nxt else "",
            }
        )
    return rows


def log_text(task_id: str, lines: int) -> dict[str, Any]:
    """任务最近一次输出：分类读最新日志文件尾巴，提醒读 review_last_run。

    Args:
        task_id: 任务 id（`run_once` / `remind`）。
        lines: 日志尾巴行数。

    Returns:
        `{"task", "text", ...}`。
    """
    if task_id == "remind":
        data = _read_json(work_root() / "review_last_run.json")
        return {
            "task": task_id,
            "ts": data.get("ts", ""),
            "text": str(data.get("message", "")) or "（无未审核行，静默退出）",
        }
    if task_id == "check_names":
        data = _read_json(work_root() / "name_check" / "last_run.json")
        return {
            "task": task_id,
            "ts": data.get("ts", ""),
            "text": str(data.get("message", "")) or "（品名检查通过，静默退出）",
        }
    if task_id == "name_summary":
        data = _read_json(work_root() / "name_check" / "summary_last_run.json")
        return {
            "task": task_id,
            "ts": data.get("ts", ""),
            "text": str(data.get("message", "")) or "（当天没有不合格品名，静默退出）",
        }
    files = sorted((work_root() / "logs").glob("*.log"))
    if not files:
        return {"task": task_id, "file": "", "text": "（暂无日志）"}
    path = files[-1]
    tail = path.read_text(encoding="utf-8", errors="replace").splitlines()[-max(lines, 1) :]
    return {"task": task_id, "file": path.name, "text": "\n".join(tail)}


def settings_view() -> dict[str, Any]:
    """配置中心字段：必填/密钥标记 + 是否已配 + 来源；密钥类不回值。

    Returns:
        `{"fields": [...]}`。
    """
    env_path = ROOT / ".env"
    values = read_env(env_path)
    sources = config_sources(env_path)
    fields: list[dict[str, Any]] = []
    for item in FIELDS:
        key = str(item["key"])
        value = str(values.get(key, "")).strip()
        field: dict[str, Any] = {
            "key": key,
            "label": item["label"],
            "secret": bool(item["secret"]),
            "required": bool(item["required"]),
            "configured": bool(value),
            "source": sources.get(key, "未配置"),
        }
        if not item["secret"]:
            field["value"] = value
        fields.append(field)
    return {"fields": fields}
