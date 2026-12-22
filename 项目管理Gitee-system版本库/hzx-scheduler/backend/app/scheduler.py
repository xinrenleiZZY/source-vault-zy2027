"""调度引擎：基于 APScheduler 的轮询式调度器。

- interval 模式：距上次运行达到 interval_seconds 即触发
- cron 模式：标准 5 字段 cron（分 时 日 月 周），支持 * / 整数 / 范围(-) / 列表(,) / 步长(/)
  周字段遵循标准语义：0 或 7 = 周日，1 = 周一 … 6 = 周六
"""
import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

from apscheduler.schedulers.background import BackgroundScheduler
from croniter import croniter

from . import audit_log, backup_service, feishu, request_audit, settings_service
from .config import settings
from .database import SessionLocal
from .emailer import send_mail
from .models import BotAccount, Chat, FeishuUser, SystemLog, Task, TaskLog

logger = logging.getLogger("scheduler")


# ==================== Cron 解析（标准 cron 语义） ====================
def validate_cron(expr: str) -> bool:
    """校验标准 5 字段 cron 表达式：分 时 日 月 周。"""
    expr = (expr or "").strip()
    if len(expr.split()) != 5:
        return False
    return bool(croniter.is_valid(expr))


def matches_cron(expr: str, now: datetime) -> bool:
    """判断 now（分钟粒度）是否命中 cron 表达式。"""
    expr = (expr or "").strip()
    if not validate_cron(expr):
        return False
    base = now.replace(second=0, microsecond=0)
    try:
        itr = croniter(expr, base - timedelta(seconds=1))
        return itr.get_next(datetime) == base
    except (ValueError, KeyError):
        return False


# ==================== 任务执行 ====================
_executor = ThreadPoolExecutor(max_workers=8, thread_name_prefix="task-exec")
_running: set[str] = set()
_running_lock = threading.Lock()


def _write_system_log(db, level: str, message: str, source: str = "scheduler") -> None:
    db.add(SystemLog(level=level, source=source, message=message[:2000]))


def _resolve_target(db, task: Task) -> tuple[str, str]:
    """返回 (目标ID, 错误信息)。目标ID 为空表示解析失败。"""
    if task.chat_type == "chat":
        chat = db.get(Chat, task.chat_id) if task.chat_id else None
        if not chat or not chat.chat_id:
            return "", "未配置目标群聊"
        return chat.chat_id, ""
    user = db.get(FeishuUser, task.chat_id) if task.chat_id else None
    if not user or not user.open_id:
        return "", "未配置目标用户"
    return user.open_id, ""


def execute_task(
    task_id: str,
    trigger: str = "schedule",
    operator_name: str = "",
    source_ip: str = "",
) -> tuple[bool, str]:
    """执行单个任务：发送飞书消息并落库统计与日志。"""
    with _running_lock:
        if task_id in _running:
            return False, "任务正在执行中"
        _running.add(task_id)
    start_ts = time.time()
    db = SessionLocal()
    ok = False
    msg = ""
    audit_token = None
    machine_ip = audit_log.get_machine_ip()
    instance = audit_log.get_instance_name()
    if not operator_name:
        operator_name = "系统调度器" if trigger == "schedule" else "手工调用"
    if not source_ip and trigger == "schedule":
        source_ip = machine_ip
    try:
        task = db.get(Task, task_id)
        if not task:
            return False, "任务不存在"
        audit_token = request_audit.set_request_context(
            task_id=task.id,
            task_name=task.name,
            trigger=trigger,
            operator_name=operator_name,
            ip_address=source_ip,
            machine_ip=machine_ip,
            instance=instance,
            action="task.run",
        )

        text = task.message or "定时任务提醒"
        at_ids = list(task.at_user_ids or [])
        at_all = bool(task.at_all)

        if task.send_type == "api":
            bot = db.get(BotAccount, task.bot_id) if task.bot_id else None
            if not bot:
                ok, msg = False, "未找到应用机器人配置"
            else:
                target_id, err = _resolve_target(db, task)
                if not target_id:
                    ok, msg = False, err
                else:
                    ok, msg = feishu.api_send_text(
                        chat_id=target_id,
                        text=text,
                        at_user_ids=at_ids,
                        app_id=bot.app_id,
                        app_secret=bot.app_secret,
                    )
        else:
            webhook = task.webhook_url or _setting_value(db, "default_webhook_url") or settings.default_webhook_url
            secret = task.secret or _setting_value(db, "default_webhook_secret") or settings.default_webhook_secret
            if not webhook or not secret:
                ok, msg = False, "未配置 Webhook 或 Secret"
            else:
                ok, msg = feishu.webhook_send_text(webhook, secret, text, at_ids, at_all)

        duration = round(time.time() - start_ts, 2)
        status = "success" if ok else "fail"

        # 更新任务统计
        task.total_runs += 1
        if ok:
            task.success_count += 1
            task.last_error = ""
        else:
            task.fail_count += 1
            task.last_error = msg
        task.last_run_time = datetime.now()
        task.last_duration = duration
        task.last_status = status

        # 写任务日志
        log_message = (
            f"执行成功 | 耗时 {duration}s | 触发方式: {trigger}"
            if ok
            else f"执行失败 | 耗时 {duration}s | 触发方式: {trigger} | 错误: {msg}"
        )
        db.add(
            TaskLog(
                task_id=task_id,
                status=status,
                duration=duration,
                message=log_message,
                action="task.run",
                trigger=trigger,
                operator_name=operator_name,
                ip_address=source_ip,
                machine_ip=machine_ip,
                instance=instance,
                details=log_message,
            )
        )
        audit_log.add_task_audit(
            db,
            task=task,
            action="task.run",
            status=status,
            operator_name=operator_name,
            ip_address=source_ip,
            details=log_message,
            trigger=trigger,
        )

        _write_system_log(
            db,
            "info" if ok else "error",
            f"[{task.name}] {'执行成功' if ok else '执行失败: ' + msg}"
            f"（{duration}s）操作者: {operator_name} | 来源IP: {source_ip or '-'}"
            f" | 执行机器IP: {machine_ip}",
        )
        db.commit()

        # 错误报告邮件
        if not ok:
            _maybe_send_error_report(db, task, msg)

        return ok, msg
    except Exception as e:  # noqa: BLE001
        logger.exception("执行任务异常")
        db.rollback()
        error_message = f"执行异常: {e}"
        try:
            task = db.get(Task, task_id)
            if task:
                duration = round(time.time() - start_ts, 2)
                details = f"执行失败 | 耗时 {duration}s | 触发方式: {trigger} | 错误: {error_message}"
                task.total_runs = (task.total_runs or 0) + 1
                task.fail_count = (task.fail_count or 0) + 1
                task.last_run_time = datetime.now()
                task.last_duration = duration
                task.last_status = "fail"
                task.last_error = error_message
                db.add(
                    TaskLog(
                        task_id=task_id,
                        status="fail",
                        duration=duration,
                        message=details,
                        action="task.run",
                        trigger=trigger,
                        operator_name=operator_name,
                        ip_address=source_ip,
                        machine_ip=machine_ip,
                        instance=instance,
                        details=details,
                    )
                )
                audit_log.add_task_audit(
                    db,
                    task=task,
                    action="task.run",
                    status="fail",
                    operator_name=operator_name,
                    ip_address=source_ip,
                    details=details,
                    trigger=trigger,
                )
                _write_system_log(db, "error", f"[{task.name}] {error_message}")
                db.commit()
        except Exception:  # noqa: BLE001
            db.rollback()
            logger.exception("写入任务失败审计异常")
        return False, error_message
    finally:
        if audit_token is not None:
            request_audit.reset_request_context(audit_token)
        db.close()
        with _running_lock:
            _running.discard(task_id)


def _setting_value(db, key: str, default=""):
    return settings_service.get_one(db, key, default)


def _maybe_send_error_report(db, task: Task, error: str) -> None:
    if not settings_service.get_one(db, "err_report", False):
        return
    addr = settings_service.get_one(db, "err_email", settings.error_report_email)
    if not addr:
        return
    send_mail(
        to_addr=addr,
        subject=f"[{settings.app_name}] 定时任务执行失败 - {task.name}",
        body=f"任务: {task.name}（{task.id}）\n时间: {datetime.now():%Y-%m-%d %H:%M:%S}\n错误: {error}",
    )


# ==================== 调度判定 ====================
def _should_run(task: Task, now: datetime) -> bool:
    if task.schedule_type == "interval":
        if not task.last_run_time:
            return True
        return (now - task.last_run_time).total_seconds() >= max(1, task.interval_seconds)

    # cron 模式
    if not matches_cron(task.cron_expr, now):
        return False
    if not task.last_run_time:
        return True
    return task.last_run_time.strftime("%Y-%m-%d %H:%M") != now.strftime("%Y-%m-%d %H:%M")


_last_checked: dict[str, float] = {}
_tick_lock = threading.Lock()
_last_heartbeat: float | None = None
_last_tick_error = ""
_watchdog_stop = threading.Event()
_watchdog_thread: threading.Thread | None = None


def tick() -> None:
    """一次调度轮询。"""
    global _last_heartbeat, _last_tick_error
    if not _tick_lock.acquire(blocking=False):
        return
    due: list[str] = []
    now = datetime.now()
    now_ts = time.time()
    db = SessionLocal()
    try:
        tasks = db.query(Task).filter(Task.enabled.is_(True)).all()
        for task in tasks:
            if now_ts - _last_checked.get(task.id, 0) < settings.scheduler_interval_seconds - 1:
                continue
            if _should_run(task, now):
                due.append(task.id)
        # 先标记，避免同一轮重复
        for task_id in due:
            _last_checked[task_id] = now_ts
        _last_tick_error = ""
    except Exception as exc:  # noqa: BLE001
        _last_tick_error = f"{type(exc).__name__}: {exc}"
        logger.exception("调度轮询失败")
    finally:
        db.close()
        _last_heartbeat = time.time()
        _tick_lock.release()

    for task_id in due:
        _executor.submit(execute_task, task_id, "schedule")


def daily_backup() -> None:
    """每日自动备份（对应旧版 24h 备份逻辑）。"""
    db = SessionLocal()
    try:
        record = backup_service.create_backup(db, kind="auto", note="每日自动备份")
        _write_system_log(db, "info", f"每日自动备份完成: {record.filename}")
        db.commit()
    except Exception as e:  # noqa: BLE001
        logger.exception("每日备份失败")
    finally:
        db.close()


# ==================== 生命周期 ====================
_scheduler = BackgroundScheduler(timezone=settings.timezone)
_scheduler_lock = threading.Lock()


def start() -> None:
    global _watchdog_thread, _last_heartbeat
    with _scheduler_lock:
        if _scheduler.running:
            return
        _scheduler.add_job(
            tick,
            trigger="interval",
            seconds=settings.scheduler_interval_seconds,
            id="task_poll",
            max_instances=1,
            coalesce=True,
            replace_existing=True,
        )
        _scheduler.add_job(
            daily_backup,
            trigger="cron",
            hour=3,
            minute=0,
            id="daily_backup",
            replace_existing=True,
        )
        _scheduler.start()
        _last_heartbeat = time.time()
        _watchdog_stop.clear()
        if _watchdog_thread is None or not _watchdog_thread.is_alive():
            _watchdog_thread = threading.Thread(
                target=_watchdog_loop,
                name="scheduler-watchdog",
                daemon=True,
            )
            _watchdog_thread.start()
    logger.info("调度器已启动，轮询间隔 %ss", settings.scheduler_interval_seconds)


def ensure_started() -> None:
    """供健康检查兜底启动，避免生命周期异常导致长期无调度。"""
    if not _scheduler.running:
        logger.warning("检测到调度器未运行，正在自动恢复")
        start()


def shutdown() -> None:
    _watchdog_stop.set()
    if _scheduler.running:
        _scheduler.shutdown(wait=False)
    _executor.shutdown(wait=False)
    logger.info("调度器已停止")


def _watchdog_loop() -> None:
    """独立守护调度心跳，主调度线程异常时仍能补救轮询。"""
    while not _watchdog_stop.wait(max(5, min(30, settings.scheduler_interval_seconds))):
        heartbeat_age = (
            time.time() - _last_heartbeat if _last_heartbeat is not None else float("inf")
        )
        if heartbeat_age > max(30, settings.scheduler_interval_seconds * 3):
            logger.error("调度心跳超时 %.1fs，执行补救轮询", heartbeat_age)
            tick()


def status() -> dict:
    heartbeat_age = (
        round(time.time() - _last_heartbeat, 1) if _last_heartbeat is not None else None
    )
    max_age = max(30, settings.scheduler_interval_seconds * 3)
    healthy = bool(_scheduler.running) and heartbeat_age is not None and heartbeat_age <= max_age
    return {
        "running": bool(_scheduler.running),
        "healthy": healthy,
        "heartbeat_age_seconds": heartbeat_age,
        "last_error": _last_tick_error,
        "timezone": settings.timezone,
        "jobs": [job.id for job in _scheduler.get_jobs()] if _scheduler.running else [],
    }
