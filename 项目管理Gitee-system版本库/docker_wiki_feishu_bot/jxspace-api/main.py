"""
JXSpace管理系统 - FastAPI 后端
提供任务/统计/日志/设置/邮箱 等数据 API
"""
import json
import logging
import os
import subprocess
import sys
import threading
from datetime import datetime
from pathlib import Path
from typing import Optional

from app.core.docker import docker_available, restart_container
from app.core.modules import get_module, list_modules
from email_sender import APP_NAME, send_email
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel

import jxspace_storage

# ===== 路径配置 =====
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.getenv("JXSPACE_DATA_DIR", os.path.join(BASE_DIR, "..", "jxspace-framework"))
TASKS_FILE = jxspace_storage.path("framework", "tasks.json", local_root=DATA_DIR)
SETTINGS_FILE = jxspace_storage.path("framework", "settings.json", local_root=DATA_DIR)
LOG_DIR = os.path.join(DATA_DIR, "logs")
TASK_LOG_DIR = os.path.join(LOG_DIR, "tasks")

# 监控数据路径（record_product.py 所在目录）
PROJECT_DIR = os.getenv("JXSPACE_PROJECT_DIR", os.path.join(BASE_DIR, ".."))
MONITOR_DATA_DIR = os.getenv("MONITOR_DATA_DIR", PROJECT_DIR)
MONITOR_LOG = jxspace_storage.path(
    "monitor",
    "monitor_logs.jsonl",
    local_root=MONITOR_DATA_DIR,
)
PRODUCTS_FILE = jxspace_storage.path(
    "monitor",
    "cg_wiki_sheet.json",
    local_root=MONITOR_DATA_DIR,
)
MONITOR_LOG_DIR = jxspace_storage.path(
    "monitor",
    "log",
    local_root=MONITOR_DATA_DIR,
)

app = FastAPI(title=APP_NAME, version="5.2.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

logger = logging.getLogger("jxspace_api")

# 群监控模块：legacy = 原有实现，service = 独立 monitor-service
MONITOR_BACKEND = os.getenv("MONITOR_BACKEND", "legacy").strip().lower()
if MONITOR_BACKEND == "service":
    # 必须在内联 /api/monitor/* 路由定义之前注册，确保代理优先匹配。
    from app.integrations.monitor.router import router as monitor_proxy_router

    app.include_router(monitor_proxy_router)

# 产品部模块：legacy = 原有实现，service = 独立 product-service
PRODUCT_BACKEND = os.getenv("PRODUCT_BACKEND", "legacy").strip().lower()
if PRODUCT_BACKEND == "service":
    # 必须在产品部路由定义之前注册，确保代理优先匹配。
    from app.integrations.product.router import router as product_proxy_router

    app.include_router(product_proxy_router)

# 开发部日常问题记录：独立 kfw-service（没有 legacy 实现）
KFW_BACKEND = os.getenv("KFW_BACKEND", "service").strip().lower()
if KFW_BACKEND == "service":
    from app.integrations.kfw.router import router as kfw_router

    app.include_router(kfw_router)


# ===== 数据模型 =====

class EmailRequest(BaseModel):
    to_addr: str
    subject: Optional[str] = None
    body: str = ""
    attachment_paths: Optional[list[str]] = None


class SettingsUpdate(BaseModel):
    theme: Optional[str] = None
    err_report: Optional[bool] = None
    err_email: Optional[str] = None


# ===== 工具函数 =====

def read_json(path: str | Path) -> list | dict:
    target = Path(path) if isinstance(path, str) else path
    is_tasks = target.name == "tasks.json"
    if not target.exists():
        return [] if is_tasks else {}
    try:
        with target.open("r", encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, IOError):
        return [] if is_tasks else {}


def write_json(path: str | Path, data):
    target = Path(path) if isinstance(path, str) else path
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def read_log_file(filepath: str | Path, max_lines: int = 50) -> str:
    """读取日志文件末尾 N 行"""
    target = Path(filepath) if isinstance(filepath, str) else filepath
    if not target.exists():
        return ""
    try:
        with target.open("r", encoding="utf-8") as f:
            lines = f.readlines()
        return "".join(lines[-max_lines:])
    except Exception:
        return ""


# ===== API Routes =====

@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "app": APP_NAME,
        "version": "5.2.0",
        "purchase_backend": os.getenv("PURCHASE_BACKEND", "legacy").strip().lower(),
        "monitor_backend": os.getenv("MONITOR_BACKEND", "legacy").strip().lower(),
        "product_backend": os.getenv("PRODUCT_BACKEND", "legacy").strip().lower(),
        "kfw_backend": os.getenv("KFW_BACKEND", "service").strip().lower(),
        "legacy_scheduler_jobs": len(getattr(REMINDER_SCHEDULER, "_job_map", {})),
    }


@app.get("/api/system/maintenance")
def system_maintenance():
    """jxspace-web 自动重建期间供前端轮询的公开状态。"""
    from app.core.system_maintenance import maintenance_state

    return maintenance_state()


@app.get("/api/modules")
def modules():
    """统一模块注册表和健康状态。"""
    return list_modules()


@app.get("/api/modules/{module_id}")
def module_detail(module_id: str):
    result = get_module(module_id)
    if not result:
        raise HTTPException(status_code=404, detail="模块不存在")
    return result


# ── 统计 ──

@app.get("/api/stats")
def get_stats():
    """全局运行统计"""
    tasks = read_json(TASKS_FILE)
    total_tasks = len(tasks)
    enabled = sum(1 for t in tasks if t.get("enabled", True))
    total_runs = sum(t.get("stats", {}).get("total_runs", 0) for t in tasks)
    success = sum(t.get("stats", {}).get("success_count", 0) for t in tasks)
    failed = sum(t.get("stats", {}).get("fail_count", 0) for t in tasks)
    rate = round(success / (success + failed) * 100, 1) if (success + failed) > 0 else None

    # 今日运行次数
    today = datetime.now().strftime("%Y-%m-%d")
    today_runs = sum(
        1 for t in tasks
        if t.get("stats", {}).get("last_run_time", "").startswith(today)
    )

    return {
        "total_tasks": total_tasks,
        "enabled_tasks": enabled,
        "total_runs": total_runs,
        "today_runs": today_runs,
        "success_count": success,
        "fail_count": failed,
        "success_rate": rate,
    }


@app.get("/api/stats/groups")
def get_group_stats():
    """按群聊分组统计发送次数"""
    tasks = read_json(TASKS_FILE)
    groups = {}
    for t in tasks:
        chat_id = t.get("chat_id", "")
        chat_type = t.get("chat_type", "chat")
        if not chat_id:
            continue
        key = f"{chat_type}:{chat_id}"
        if key not in groups:
            groups[key] = {
                "chat_id": chat_id,
                "chat_type": chat_type,
                "total_runs": 0,
                "success_count": 0,
                "fail_count": 0,
                "last_run_time": "",
                "task_count": 0,
            }
        s = t.get("stats", {})
        groups[key]["total_runs"] += s.get("total_runs", 0)
        groups[key]["success_count"] += s.get("success_count", 0)
        groups[key]["fail_count"] += s.get("fail_count", 0)
        groups[key]["task_count"] += 1
        last = s.get("last_run_time", "")
        if last > groups[key]["last_run_time"]:
            groups[key]["last_run_time"] = last

    # 加载 settings 获取群名称
    settings = read_json(SETTINGS_FILE)
    chat_map = {c["chat_id"]: c["name"] for c in settings.get("chats", [])}

    # 对不在 settings.json 中的群，用白名单名称兜底
    whitelist_names = {
        "oc_c2c75e1c5cdfe176de72fcfb5a9f52b8": "测试",
        "oc_575b6f7b2c88e363a7840e63e0a2d034": "亚马逊财务费用",
    }
    for cid, cname in whitelist_names.items():
        if cid not in chat_map:
            chat_map[cid] = cname
    user_map = {u["open_id"]: u.get("name", u["open_id"]) for u in settings.get("users", [])}

    result = []
    for _key, val in groups.items():
        cid = val["chat_id"]
        if val["chat_type"] == "chat":
            val["name"] = chat_map.get(cid, cid)
        else:
            val["name"] = user_map.get(cid, cid)
        result.append(val)

    result.sort(key=lambda x: x["total_runs"], reverse=True)
    return result


@app.get("/api/stats/senders")
def get_sender_stats():
    """按发送人（被 @ 用户）统计"""
    tasks = read_json(TASKS_FILE)
    senders = {}
    for t in tasks:
        for uid in t.get("at_user_ids", []):
            if uid not in senders:
                senders[uid] = {"open_id": uid, "total_runs": 0, "success_count": 0}
            s = t.get("stats", {})
            senders[uid]["total_runs"] += s.get("total_runs", 0)
            senders[uid]["success_count"] += s.get("success_count", 0)

    settings = read_json(SETTINGS_FILE)
    user_map = {u["open_id"]: u.get("name", u["open_id"]) for u in settings.get("users", [])}
    for uid in senders:
        senders[uid]["name"] = user_map.get(uid, uid)

    result = sorted(senders.values(), key=lambda x: x["total_runs"], reverse=True)
    return result


# ── 任务 ──

@app.get("/api/tasks")
def get_tasks():
    return read_json(TASKS_FILE)


@app.get("/api/tasks/{task_id}")
def get_task(task_id: str):
    tasks = read_json(TASKS_FILE)
    for t in tasks:
        if t["id"] == task_id:
            return t
    raise HTTPException(status_code=404, detail="任务不存在")


# ── 日志 ──

@app.get("/api/logs/app")
def get_app_logs(lines: int = 50):
    """系统运行日志"""
    log_file = os.path.join(LOG_DIR, "app.log")
    content = read_log_file(log_file, lines)
    return {"file": "app.log", "content": content, "lines": lines}


@app.get("/api/logs/tasks/{task_id}")
def get_task_logs(task_id: str, lines: int = 50):
    """单个任务的日志"""
    log_file = os.path.join(TASK_LOG_DIR, f"{task_id}.log")
    content = read_log_file(log_file, lines)
    return {"task_id": task_id, "content": content, "lines": lines}


@app.get("/api/logs/recent")
def get_recent_logs(limit: int = 20):
    """获取最近运行日志（从 app.log 提取）"""
    tasks = read_json(TASKS_FILE)

    # 从各任务统计中提取最近运行记录
    records = []
    for t in tasks:
        s = t.get("stats", {})
        last_time = s.get("last_run_time", "")
        if not last_time:
            continue
        records.append({
            "task_id": t["id"],
            "task_name": t.get("name", "未命名"),
            "time": last_time,
            "status": s.get("last_status", ""),
            "duration": s.get("last_duration", 0),
            "error": s.get("last_error", ""),
        })

    records.sort(key=lambda x: x["time"], reverse=True)
    return records[:limit]


# ── 设置 ──

@app.get("/api/settings")
def get_settings():
    return read_json(SETTINGS_FILE)


@app.put("/api/settings")
def update_settings(update: SettingsUpdate):
    settings = read_json(SETTINGS_FILE)
    if update.theme is not None:
        settings["theme"] = update.theme
    if update.err_report is not None:
        settings["err_report"] = update.err_report
    if update.err_email is not None:
        settings["err_email"] = update.err_email
    write_json(SETTINGS_FILE, settings)
    return {"status": "ok", "settings": settings}


# ── 邮箱 ──

@app.post("/api/email/send")
def email_send(req: EmailRequest):
    success, msg = send_email(
        to_addr=req.to_addr,
        subject=req.subject,
        body=req.body,
        attachment_paths=req.attachment_paths,
    )
    if success:
        return {"status": "ok", "message": msg}
    raise HTTPException(status_code=400, detail=msg)


# ── 采购部配置（群监控发送人 + 采购业务参数） ──

# settings.json 未配置时的默认值（与 record_product.py 保持一致）
DEFAULT_BOT_APP_ID = "cli_aa63224f03381d0f"
DEFAULT_BOT_USER_ID = "ou_2b85c964e6689224c2c4973d758a8ab7"
DEFAULT_BOT_OPTIONS = [
    {
        "app_id": "cli_aa63224f03381d0f",
        "name": "定时任务触发(新)",
        "open_id": "ou_2b85c964e6689224c2c4973d758a8ab7",
    },
    {
        "app_id": "cli_aab7b0e63078dbe8",
        "name": "定时任务触发",
        "open_id": "ou_e74a526ec3d8eca74236a24b1b5ef396",
    },
]
DEFAULT_WIKI_NODE_TOKEN = "BV54workDiC1ivkoUCXcTj1Jnkd"
DEFAULT_HEADERS = ["*SKU", "品名", "产品类型", "单位加工费"]
DEFAULT_ALLOWED_CHAT_IDS = [
    "oc_c2c75e1c5cdfe176de72fcfb5a9f52b8",   # 测试
    "oc_575b6f7b2c88e363a7840e63e0a2d034",   # 亚马逊财务费用
]


def resolve_monitor_bot(settings: dict) -> tuple[str, str, str]:
    """返回采购品名模块当前所选机器人的 app_id、secret、open_id。"""
    env_app_id = os.getenv("FEISHU_APP_ID", "").strip()
    env_app_secret = os.getenv("FEISHU_APP_SECRET", "")
    app_id = str(
        settings.get("bot_app_id") or env_app_id or DEFAULT_BOT_APP_ID
    ).strip()
    account = next(
        (
            item
            for item in settings.get("bot_accounts", [])
            if isinstance(item, dict)
            and str(item.get("app_id", "")).strip() == app_id
        ),
        {},
    )
    app_secret = (
        (env_app_secret if app_id == env_app_id else "")
        or str(account.get("app_secret", ""))
        or (env_app_secret if not account else "")
    )
    option = next(
        (item for item in DEFAULT_BOT_OPTIONS if item["app_id"] == app_id),
        {},
    )
    open_id = str(
        settings.get("bot_user_id")
        or option.get("open_id")
        or account.get("open_id")
        or (DEFAULT_BOT_USER_ID if app_id == DEFAULT_BOT_APP_ID else "")
    ).strip()
    return app_id, app_secret, open_id


class MonitorSettingsUpdate(BaseModel):
    bot_app_id: Optional[str] = None
    bot_user_id: Optional[str] = None
    clpm_user_id: Optional[str] = None
    receiver_is_sender: Optional[bool] = None
    wiki_node_token: Optional[str] = None
    headers: Optional[list[str]] = None
    allowed_chat_ids: Optional[list[str]] = None

@app.get("/api/settings/monitor")
def get_monitor_settings():
    """读取采购部配置（发送人 + 采购业务参数）"""
    settings = read_json(SETTINGS_FILE)
    app_id, _, bot_user_id = resolve_monitor_bot(settings)
    return {
        "bot_app_id": app_id,
        "bot_user_id": bot_user_id,
        "clpm_user_id": settings.get("clpm_user_id")
        or settings.get("gjp_user_id", ""),
        "receiver_is_sender": settings.get("receiver_is_sender", False),
        "wiki_node_token": settings.get("wiki_node_token", DEFAULT_WIKI_NODE_TOKEN),
        "headers": settings.get("headers", DEFAULT_HEADERS),
        "allowed_chat_ids": settings.get("allowed_chat_ids", DEFAULT_ALLOWED_CHAT_IDS),
        "bot_options": DEFAULT_BOT_OPTIONS,
    }

@app.put("/api/settings/monitor")
def update_monitor_settings(update: MonitorSettingsUpdate):
    """保存采购部配置"""
    settings = read_json(SETTINGS_FILE)
    if update.bot_app_id is not None:
        app_id = update.bot_app_id.strip()
        option = next(
            (item for item in DEFAULT_BOT_OPTIONS if item["app_id"] == app_id),
            None,
        )
        if not option:
            raise HTTPException(status_code=400, detail="不支持的机器人应用")
        settings["bot_app_id"] = app_id
        if update.bot_user_id is None:
            settings["bot_user_id"] = option["open_id"]
    if update.bot_user_id is not None:
        settings["bot_user_id"] = update.bot_user_id
    if update.clpm_user_id is not None:
        settings["clpm_user_id"] = update.clpm_user_id
        settings.pop("gjp_user_id", None)
    if update.receiver_is_sender is not None:
        settings["receiver_is_sender"] = update.receiver_is_sender
    if update.wiki_node_token is not None:
        settings["wiki_node_token"] = update.wiki_node_token
    if update.headers is not None:
        settings["headers"] = update.headers
    if update.allowed_chat_ids is not None:
        settings["allowed_chat_ids"] = update.allowed_chat_ids
    write_json(SETTINGS_FILE, settings)
    return {"status": "ok", "message": "采购部配置已保存，重启监控服务后生效"}


# ── 应用信息 ──

@app.get("/api/info")
def get_app_info():
    return {
        "name": APP_NAME,
        "version": "5.2.0",
        "developer": "IT-钟",
        "phone": "18072740843",
    }


# ── 启动 ──


# ===== 群监控 API =====

@app.get("/api/monitor/logs")
def get_monitor_logs(limit: int = 50):
    """获取群监控日志（从 monitor_logs.jsonl）"""
    if not MONITOR_LOG.exists():
        return {"logs": [], "total": 0}
    try:
        with MONITOR_LOG.open("r", encoding="utf-8") as f:
            lines = f.readlines()
        logs = []
        for line in reversed(lines[-limit:]):
            line = line.strip()
            if line:
                try:
                    logs.append(json.loads(line))
                except json.JSONDecodeError:
                    pass
        return {"logs": logs, "total": len(logs)}
    except Exception as e:
        return {"logs": [], "total": 0, "error": str(e)}


@app.get("/api/monitor/products")
def get_monitor_products():
    """获取产品记录（从 cg_wiki_sheet.json）"""
    if not PRODUCTS_FILE.exists():
        return {"products": [], "total": 0}
    try:
        with PRODUCTS_FILE.open("r", encoding="utf-8") as f:
            data = json.load(f)
        rows = data.get("data", {}).get("rows", [])
        headers = data.get("data", {}).get("headers", [])
        products = []
        for row in rows:
            if len(row) >= 4:
                products.append({
                    "sku": row[0],
                    "name": row[1],
                    "product_type": row[2],
                    "unit_price": row[3],
                })
        return {"products": products, "total": len(products), "headers": headers}
    except Exception as e:
        return {"products": [], "total": 0, "error": str(e)}


@app.get("/api/monitor/groups")
def get_monitor_groups():
    """获取群监控状态"""
    # 加载 settings 获取群名称
    settings = read_json(SETTINGS_FILE)
    chat_map = {c["chat_id"]: c["name"] for c in settings.get("chats", [])}

    # 统计 monitor_logs 中各群数据
    groups = {}
    if MONITOR_LOG.exists():
        try:
            with MONITOR_LOG.open("r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        entry = json.loads(line)
                        cid = entry.get("chat_id", "")
                        if not cid or cid == "system":
                            continue
                        if cid not in groups:
                            groups[cid] = {
                                "chat_id": cid,
                                "name": chat_map.get(cid, cid),
                                "message_count": 0,
                                "product_count": 0,
                                "last_activity": "",
                            }
                        groups[cid]["message_count"] += 1
                        groups[cid]["product_count"] += entry.get("product_count", 0) or entry.get("total", 0)
                        ts = entry.get("_ts", "")
                        if ts > groups[cid]["last_activity"]:
                            groups[cid]["last_activity"] = ts
                    except json.JSONDecodeError:
                        pass
        except Exception:
            pass

    result = list(groups.values())
    result.sort(key=lambda x: x["last_activity"], reverse=True)

    # 添加白名单中未产生消息的群
    all_chat_ids = settings.get("allowed_chat_ids", DEFAULT_ALLOWED_CHAT_IDS)
    seen = {g["chat_id"] for g in result}
    for cid in all_chat_ids:
        if cid not in seen:
            result.append({
                "chat_id": cid,
                "name": chat_map.get(cid, cid),
                "message_count": 0,
                "product_count": 0,
                "last_activity": "",
            })

    return {"groups": result, "total_groups": len(result)}


# ===== 监控进程控制 API =====

@app.get("/api/monitor/status")
def get_monitor_status():
    """获取群监控守护进程状态"""
    heartbeat_file = jxspace_storage.path(
        "monitor",
        ".monitor_heartbeat",
        local_root=MONITOR_DATA_DIR,
    )
    stop_file = jxspace_storage.path(
        "monitor",
        ".monitor_stop",
        local_root=MONITOR_DATA_DIR,
    )

    is_running = heartbeat_file.exists()
    is_stopped = stop_file.exists()

    last_heartbeat = ""
    if is_running:
        try:
            with heartbeat_file.open("r") as f:
                last_heartbeat = f.read().strip()
        except Exception:
            pass

    # 如果心跳文件超过 60 秒没更新，视为已停止
    if is_running and last_heartbeat:
        try:
            from datetime import datetime as _dt
            hb_time = _dt.strptime(last_heartbeat, "%Y-%m-%d %H:%M:%S")
            if (_dt.now() - hb_time).total_seconds() > 60:
                is_running = False
        except Exception:
            pass

    return {
        "running": is_running,
        "stopped": is_stopped,
        "last_heartbeat": last_heartbeat,
    }


@app.post("/api/monitor/start")
def start_monitor():
    """启动群监控守护进程（删除停止信号）"""
    stop_file = jxspace_storage.path(
        "monitor",
        ".monitor_stop",
        local_root=MONITOR_DATA_DIR,
    )
    try:
        if stop_file.exists():
            stop_file.unlink()
        return {"status": "ok", "message": "启动信号已发送，监控服务正在启动"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"启动失败: {e}")


@app.post("/api/monitor/stop")
def stop_monitor():
    """停止群监控守护进程（创建停止信号）"""
    stop_file = jxspace_storage.path(
        "monitor",
        ".monitor_stop",
        local_root=MONITOR_DATA_DIR,
    )
    try:
        with stop_file.open("w") as f:
            f.write("stop")
        return {"status": "ok", "message": "停止信号已发送，监控服务正在停止"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"停止失败: {e}")


# ===== 系统维护 API =====

# 重启范围：应用服务（监控 + 前端 + 后端），不含数据库
RESTART_CONTAINERS = ["monitor-service", "jxspace-web", "jxspace-api"]
if os.getenv("PURCHASE_BACKEND", "legacy").strip().lower() == "service":
    RESTART_CONTAINERS.append("purchase-service")
if os.getenv("MONITOR_BACKEND", "legacy").strip().lower() == "service":
    RESTART_CONTAINERS.append("monitor-service")
if os.getenv("PRODUCT_BACKEND", "legacy").strip().lower() == "service":
    RESTART_CONTAINERS.append("product-service")
if os.getenv("KFW_BACKEND", "service").strip().lower() == "service":
    RESTART_CONTAINERS.append("kfw-service")


def _docker_restart_container(name: str) -> dict:
    """通过 Docker Engine API（unix socket）重启单个容器"""
    return restart_container(name)


def _restart_containers_worker() -> None:
    for name in RESTART_CONTAINERS:
        _docker_restart_container(name)


@app.post("/api/system/restart")
def restart_system():
    """重启应用服务容器（监控 + 前端 + 后端，不含数据库）

    后台线程延迟执行：先返回响应，再重启容器。
    jxspace-api 自身最后重启，由 Docker 守护进程完成。
    """
    if not docker_available():
        raise HTTPException(status_code=500, detail="未挂载 Docker socket，无法重启服务")

    threading.Thread(target=_restart_containers_worker, daemon=True).start()
    return {
        "status": "ok",
        "message": "重启指令已发送，服务将在数秒内重启，请稍候刷新页面",
        "containers": RESTART_CONTAINERS,
    }


# ===== 下载云文档 API =====

@app.get("/api/monitor/download")
def download_wiki_document():
    """调用 download_wiki.py 下载云文档并返回 xlsx 文件"""
    settings = read_json(SETTINGS_FILE)
    WIKI_NODE_TOKEN = settings.get("wiki_node_token", DEFAULT_WIKI_NODE_TOKEN)
    script_path = os.path.join(PROJECT_DIR, "download_wiki.py")

    if not os.path.exists(script_path):
        raise HTTPException(status_code=404, detail="download_wiki.py 未找到")

    app_id, app_secret, _ = resolve_monitor_bot(settings)
    if not app_id or not app_secret:
        raise HTTPException(status_code=400, detail="当前所选机器人缺少 App Secret")
    bot_env = os.environ.copy()
    bot_env["FEISHU_APP_ID"] = app_id
    bot_env["FEISHU_APP_SECRET"] = app_secret

    try:
        result = subprocess.run(
            [sys.executable, script_path, WIKI_NODE_TOKEN],
            capture_output=True,
            text=True,
            cwd=PROJECT_DIR,
            env=bot_env,
            timeout=120,
        )
    except subprocess.TimeoutExpired:
        raise HTTPException(status_code=504, detail="下载超时（120秒）")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"执行脚本失败: {e}")

    # 解析输出，找到生成的 xlsx 文件路径（优先找"重命名"后的路径）
    output = result.stdout
    xlsx_path = None
    for line in output.split("\n"):
        if "重命名" in line and ".xlsx" in line:
            import re as _re
            m = _re.search(r"→ (.+\.xlsx)", line)
            if m:
                xlsx_path = m.group(1).strip()
                if not os.path.isabs(xlsx_path):
                    xlsx_path = os.path.join(PROJECT_DIR, xlsx_path)
                break
    # 回退：尝试从"已下载"行提取
    if not xlsx_path:
        for line in output.split("\n"):
            if "已下载" in line and ".xlsx" in line:
                import re as _re
                m = _re.search(r"→ (.+\.xlsx)", line)
                if m:
                    xlsx_path = m.group(1).strip()
                    if not os.path.isabs(xlsx_path):
                        xlsx_path = os.path.join(PROJECT_DIR, xlsx_path)
                    break

    if not xlsx_path or not os.path.exists(xlsx_path):
        # 尝试在 PROJECT_DIR 下找生成的目录
        try:
            for root, _dirs, files in os.walk(PROJECT_DIR):
                for f in files:
                    if f.endswith(".xlsx"):
                        xlsx_path = os.path.join(root, f)
                        break
                if xlsx_path:
                    break
        except Exception:
            pass

    if not xlsx_path or not os.path.exists(xlsx_path):
        raise HTTPException(status_code=500, detail=f"未找到生成的 xlsx 文件\n脚本输出:\n{output}")

    return FileResponse(
        path=xlsx_path,
        filename=os.path.basename(xlsx_path),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


# ===== 详细运行日志 API =====

@app.get("/api/monitor/detail-log")
def get_detailed_log():
    """获取今天详细运行日志（monitor_detail_YYYYMMDD.log）"""
    today = datetime.now().strftime("%Y%m%d")
    detail_log_path = MONITOR_LOG_DIR / f"monitor_detail_{today}.log"
    if not detail_log_path.exists():
        return {"content": "暂无今日详细运行日志\n", "date": today}
    try:
        with detail_log_path.open("r", encoding="utf-8") as f:
            content = f.read()
        return {"content": content, "date": today}
    except Exception as e:
        return {"content": f"读取日志失败: {e}\n", "date": today}


@app.get("/api/monitor/log-files")
def list_log_files():
    """列出所有历史日志文件"""
    files = sorted(MONITOR_LOG_DIR.glob("monitor_detail_*.log"), reverse=True)
    result = []
    for fp in files:
        basename = fp.name
        date_str = basename.replace("monitor_detail_", "").replace(".log", "")
        size = fp.stat().st_size
        result.append({
            "filename": basename,
            "date": date_str,
            "size": size,
            "size_kb": round(size / 1024, 1),
        })
    return {"files": result, "total": len(result)}


@app.get("/api/monitor/log-files/{filename}")
def read_monitor_log_file(filename: str):
    """读取指定日志文件内容"""
    # 安全校验：只允许 monitor_detail_ 开头的 .log 文件
    if not filename.startswith("monitor_detail_") or not filename.endswith(".log"):
        raise HTTPException(status_code=400, detail="不允许的文件名")
    filepath = MONITOR_LOG_DIR / filename
    if not filepath.exists():
        raise HTTPException(status_code=404, detail="日志文件不存在")
    try:
        with filepath.open("r", encoding="utf-8") as f:
            content = f.read()
        return {"content": content, "filename": filename}
    except Exception as e:
        return {"content": f"读取失败: {e}\n", "filename": filename}


# ===== 重发API =====

@app.post("/api/monitor/resend")
def resend_monitor_file():
    """重新下载云文档并通过当前所选机器人发送给 CLPM_USER_ID"""
    settings = read_json(SETTINGS_FILE)
    clpm_user_id = settings.get("clpm_user_id") or settings.get("gjp_user_id", "")
    if not clpm_user_id:
        raise HTTPException(status_code=400, detail="未配置 CLPM_USER_ID，请在设置页配置接收人 open_id")
    app_id, app_secret, _ = resolve_monitor_bot(settings)
    if not app_id or not app_secret:
        raise HTTPException(status_code=400, detail="当前所选机器人缺少 App Secret")

    # 1. 执行 download_wiki.py 下载云文档
    WIKI_NODE_TOKEN = settings.get("wiki_node_token", DEFAULT_WIKI_NODE_TOKEN)
    script_path = os.path.join(PROJECT_DIR, "download_wiki.py")

    if not os.path.exists(script_path):
        raise HTTPException(status_code=404, detail="download_wiki.py 未找到")

    bot_env = os.environ.copy()
    bot_env["FEISHU_APP_ID"] = app_id
    bot_env["FEISHU_APP_SECRET"] = app_secret

    try:
        result = subprocess.run(
            [sys.executable, script_path, WIKI_NODE_TOKEN],
            capture_output=True,
            text=True,
            cwd=PROJECT_DIR,
            env=bot_env,
            timeout=120,
        )
    except subprocess.TimeoutExpired:
        raise HTTPException(status_code=504, detail="下载超时（120秒）")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"执行脚本失败: {e}")

    # 2. 找到生成的 xlsx 文件
    output = result.stdout
    xlsx_path = None
    for line in output.split("\n"):
        if "重命名" in line and ".xlsx" in line:
            import re as _re
            m = _re.search(r"→ (.+\.xlsx)", line)
            if m:
                xlsx_path = m.group(1).strip()
                if not os.path.isabs(xlsx_path):
                    xlsx_path = os.path.join(PROJECT_DIR, xlsx_path)
                break
    if not xlsx_path:
        for line in output.split("\n"):
            if "已下载" in line and ".xlsx" in line:
                import re as _re
                m = _re.search(r"→ (.+\.xlsx)", line)
                if m:
                    xlsx_path = m.group(1).strip()
                    if not os.path.isabs(xlsx_path):
                        xlsx_path = os.path.join(PROJECT_DIR, xlsx_path)
                    break

    if not xlsx_path or not os.path.exists(xlsx_path):
        raise HTTPException(status_code=500, detail=f"未找到 xlsx 文件\n{output}")

    # 3. 调用 feishu_api_bot.py 上传 + 发送
    try:
        # 使用 subprocess 执行上传+发送
        send_result = subprocess.run(
            [sys.executable, "-c", f"""
import sys, os
sys.path.insert(0, '{PROJECT_DIR}')
from feishu_api_bot import upload_file, send_file

app_id = os.environ['FEISHU_APP_ID']
app_secret = os.environ['FEISHU_APP_SECRET']

success, file_key = upload_file('{xlsx_path}', app_id=app_id, app_secret=app_secret)
if not success:
    print(f'UPLOAD_FAIL: {{file_key}}')
    sys.exit(1)
print(f'UPLOAD_OK: {{file_key}}')

success, msg = send_file('{clpm_user_id}', file_key, app_id=app_id, app_secret=app_secret)
if not success:
    print(f'SEND_FAIL: {{msg}}')
    sys.exit(1)
print('SEND_OK')
"""],
            capture_output=True,
            text=True,
            cwd=PROJECT_DIR,
            env=bot_env,
            timeout=60,
        )
    except subprocess.TimeoutExpired:
        raise HTTPException(status_code=504, detail="上传/发送超时")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"执行失败: {e}")

    # 4. 记录重发日志
    log_entry = {
        "type": "resend_result",
        "chat_id": "system",
        "msg": send_result.stdout.strip(),
    }
    try:
        monitor_log_path = MONITOR_LOG
        log_entry["_ts"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with monitor_log_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(log_entry, ensure_ascii=False) + "\n")
    except Exception:
        pass

    # 5. 清理临时文件
    try:
        os.remove(xlsx_path)
    except Exception:
        pass

    if "UPLOAD_FAIL" in send_result.stdout:
        raise HTTPException(status_code=500, detail=f"上传失败: {send_result.stdout}")
    if "SEND_FAIL" in send_result.stdout:
        raise HTTPException(status_code=500, detail=f"发送失败: {send_result.stdout}")

    return {"status": "ok", "message": f"文件已重新发送给 {clpm_user_id}"}


# ===== 导入产品部提醒路由 =====
from app.reminder_db import init_reminder_db
from app.routers.product_abnormal import router as product_abnormal_router
from app.routers.product_group_chats import router as product_group_chat_router
from app.routers.product_reminders import router as product_reminder_router
from app.routers.product_schedules import REMINDER_SCHEDULER
from app.routers.product_schedules import router as product_schedule_router
from app.routers.product_stats import router as product_stats_router

# 采购进度模块：legacy = 原有实现，service = 独立 purchase-service
PURCHASE_BACKEND = os.getenv("PURCHASE_BACKEND", "legacy").strip().lower()
if PURCHASE_BACKEND == "service":
    from app.integrations.purchase.router import router as purchase_router
else:
    from app.routers.purchase import router as purchase_router


app.include_router(product_reminder_router)
app.include_router(product_schedule_router)
app.include_router(product_stats_router)
app.include_router(product_group_chat_router)
app.include_router(product_abnormal_router)
app.include_router(purchase_router)

# 第三方模块目录、搜索和通用代理必须最后注册，避免覆盖已有业务路由。
from app.integrations.registry.router import router as registry_router

app.include_router(registry_router)


@app.on_event("startup")
def startup():
    """应用启动时初始化数据库并启动调度器"""
    init_reminder_db()
    REMINDER_SCHEDULER.start()
    try:
        from app.core.plugin_releases import plugin_releases

        plugin_releases.cleanup_all_releases()
    except Exception:
        logger.exception("启动时补清理过期插件实例失败")
    logger.info("采购进度模块后端: %s", PURCHASE_BACKEND)
    logger.info("群监控模块后端: %s", MONITOR_BACKEND)
    logger.info("产品部模块后端: %s", PRODUCT_BACKEND)
    logger.info("开发部模块后端: %s", KFW_BACKEND)


@app.on_event("shutdown")
def shutdown():
    """停止调度器"""
    REMINDER_SCHEDULER.shutdown()


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
