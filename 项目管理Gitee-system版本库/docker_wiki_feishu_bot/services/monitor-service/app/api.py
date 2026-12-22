"""采购群监控 API。"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, Depends, Header, HTTPException
from fastapi.responses import FileResponse

from .config import (
    DEFAULT_ALLOWED_CHAT_IDS,
    DEFAULT_BOT_APP_ID,
    DEFAULT_BOT_OPTIONS,
    DEFAULT_BOT_USER_ID,
    DEFAULT_CHAT_NAMES,
    DEFAULT_HEADERS,
    DEFAULT_WIKI_NODE_TOKEN,
    DETAIL_LOG_DIR,
    DOWNLOAD_TIMEOUT,
    ENV_APP_ID,
    ENV_APP_SECRET,
    HEARTBEAT_FILE,
    MONITOR_LOG,
    PRODUCTS_FILE,
    PROJECT_DIR,
    SERVICE_TOKEN,
    SETTINGS_FILE,
    STOP_FILE,
)
from .utils import find_generated_xlsx, read_json, read_text


def require_token(authorization: str | None = Header(default=None)) -> None:
    if SERVICE_TOKEN and authorization != f"Bearer {SERVICE_TOKEN}":
        raise HTTPException(status_code=401, detail="模块认证失败")


router = APIRouter(
    prefix="/api/monitor",
    tags=["采购部-群监控"],
    dependencies=[Depends(require_token)],
)


def _resolve_bot(settings: dict) -> tuple[str, str, str]:
    app_id = str(settings.get("bot_app_id") or ENV_APP_ID or DEFAULT_BOT_APP_ID).strip()
    account = next(
        (
            item
            for item in settings.get("bot_accounts", [])
            if isinstance(item, dict)
            and str(item.get("app_id", "")).strip() == app_id
        ),
        {},
    )
    secret = (
        (ENV_APP_SECRET if app_id == ENV_APP_ID else "")
        or str(account.get("app_secret", ""))
        or (ENV_APP_SECRET if not account else "")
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
    return app_id, secret, open_id


def _allowed_chat_ids(settings: dict) -> set[str]:
    configured = settings.get("allowed_chat_ids")
    source = configured if isinstance(configured, list) else DEFAULT_ALLOWED_CHAT_IDS
    return {str(chat_id).strip() for chat_id in source if str(chat_id).strip()}


def _chat_name(settings: dict, chat_id: str) -> str:
    for chat in settings.get("chats", []):
        if str(chat.get("chat_id", "")) == chat_id and chat.get("name"):
            return str(chat["name"])
    return DEFAULT_CHAT_NAMES.get(chat_id, chat_id)


def _with_bot_environment(settings: dict) -> dict[str, str]:
    app_id, app_secret, _ = _resolve_bot(settings)
    env = os.environ.copy()
    if app_id:
        env["FEISHU_APP_ID"] = app_id
    if app_secret:
        env["FEISHU_APP_SECRET"] = app_secret
    return env


@router.get("/logs")
def get_monitor_logs(limit: int = 50):
    if not MONITOR_LOG.exists():
        return {"logs": [], "total": 0}
    try:
        allowed = _allowed_chat_ids(read_json(SETTINGS_FILE))
        lines = MONITOR_LOG.read_text(encoding="utf-8").splitlines()
        logs = []
        for line in reversed(lines):
            line = line.strip()
            if not line:
                continue
            try:
                entry = json.loads(line)
            except json.JSONDecodeError:
                continue
            chat_id = str(entry.get("chat_id", ""))
            if chat_id and chat_id != "system" and chat_id not in allowed:
                continue
            logs.append(entry)
            if len(logs) >= limit:
                break
        return {"logs": logs, "total": len(logs)}
    except OSError as exc:
        return {"logs": [], "total": 0, "error": str(exc)}


@router.get("/products")
def get_monitor_products():
    if not PRODUCTS_FILE.exists():
        return {"products": [], "total": 0}
    try:
        data = read_json(PRODUCTS_FILE)
        rows = data.get("data", {}).get("rows", [])
        headers = data.get("data", {}).get("headers", [])
        products = []
        for row in rows:
            if len(row) >= 4:
                products.append(
                    {
                        "sku": row[0],
                        "name": row[1],
                        "product_type": row[2],
                        "unit_price": row[3],
                    }
                )
        return {"products": products, "total": len(products), "headers": headers}
    except Exception as exc:  # noqa: BLE001
        return {"products": [], "total": 0, "error": str(exc)}


@router.get("/groups")
def get_monitor_groups():
    settings = read_json(SETTINGS_FILE)
    allowed = _allowed_chat_ids(settings)
    groups: dict[str, dict] = {}

    if MONITOR_LOG.exists():
        try:
            for line in MONITOR_LOG.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if not line:
                    continue
                try:
                    entry = json.loads(line)
                except json.JSONDecodeError:
                    continue
                chat_id = entry.get("chat_id", "")
                if not chat_id or chat_id == "system":
                    continue
                if chat_id not in allowed:
                    continue
                if chat_id not in groups:
                    groups[chat_id] = {
                        "chat_id": chat_id,
                        "name": _chat_name(settings, chat_id),
                        "message_count": 0,
                        "product_count": 0,
                        "last_activity": "",
                    }
                groups[chat_id]["message_count"] += 1
                groups[chat_id]["product_count"] += (
                    entry.get("product_count", 0) or entry.get("total", 0)
                )
                timestamp = entry.get("_ts", "")
                if timestamp > groups[chat_id]["last_activity"]:
                    groups[chat_id]["last_activity"] = timestamp
        except OSError:
            pass

    result = list(groups.values())
    result.sort(key=lambda item: item["last_activity"], reverse=True)
    seen = {item["chat_id"] for item in result}
    for chat_id in allowed:
        if chat_id not in seen:
            result.append(
                {
                    "chat_id": chat_id,
                    "name": _chat_name(settings, chat_id),
                    "message_count": 0,
                    "product_count": 0,
                    "last_activity": "",
                }
            )
    return {"groups": result, "total_groups": len(result)}


@router.get("/status")
def get_monitor_status():
    is_running = HEARTBEAT_FILE.exists()
    is_stopped = STOP_FILE.exists()
    last_heartbeat = read_text(HEARTBEAT_FILE).strip() if is_running else ""

    if is_running and last_heartbeat:
        try:
            heartbeat_time = datetime.strptime(last_heartbeat, "%Y-%m-%d %H:%M:%S")
            if (datetime.now() - heartbeat_time).total_seconds() > 60:
                is_running = False
        except ValueError:
            pass

    return {
        "running": is_running,
        "stopped": is_stopped,
        "last_heartbeat": last_heartbeat,
    }


@router.post("/start")
def start_monitor():
    try:
        if STOP_FILE.exists():
            STOP_FILE.unlink()
        return {"status": "ok", "message": "启动信号已发送，监控服务正在启动"}
    except OSError as exc:
        raise HTTPException(status_code=500, detail=f"启动失败: {exc}") from exc


@router.post("/stop")
def stop_monitor():
    try:
        STOP_FILE.write_text("stop", encoding="utf-8")
        return {"status": "ok", "message": "停止信号已发送，监控服务正在停止"}
    except OSError as exc:
        raise HTTPException(status_code=500, detail=f"停止失败: {exc}") from exc


@router.get("/detail-log")
def get_detailed_log():
    today = datetime.now().strftime("%Y%m%d")
    path = DETAIL_LOG_DIR / f"monitor_detail_{today}.log"
    if not path.exists():
        return {"content": "暂无今日详细运行日志\n", "date": today}
    return {"content": read_text(path), "date": today}


@router.get("/log-files")
def list_log_files():
    if not DETAIL_LOG_DIR.exists():
        return {"files": [], "total": 0}
    files = sorted(DETAIL_LOG_DIR.glob("monitor_detail_*.log"), reverse=True)
    result = []
    for path in files:
        size = path.stat().st_size
        result.append(
            {
                "filename": path.name,
                "date": path.name.replace("monitor_detail_", "").replace(".log", ""),
                "size": size,
                "size_kb": round(size / 1024, 1),
            }
        )
    return {"files": result, "total": len(result)}


@router.get("/log-files/{filename}")
def read_log_file(filename: str):
    if not filename.startswith("monitor_detail_") or not filename.endswith(".log"):
        raise HTTPException(status_code=400, detail="不允许的文件名")
    path = DETAIL_LOG_DIR / filename
    if not path.exists():
        raise HTTPException(status_code=404, detail="日志文件不存在")
    return {"content": read_text(path), "filename": filename}


def _download_wiki() -> tuple[Path, str]:
    settings = read_json(SETTINGS_FILE)
    wiki_token = settings.get("wiki_node_token", DEFAULT_WIKI_NODE_TOKEN)
    script = PROJECT_DIR / "download_wiki.py"
    if not script.exists():
        raise HTTPException(status_code=404, detail="download_wiki.py 未找到")
    try:
        result = subprocess.run(
            [sys.executable, str(script), wiki_token],
            cwd=str(PROJECT_DIR),
            env=_with_bot_environment(settings),
            capture_output=True,
            text=True,
            timeout=DOWNLOAD_TIMEOUT,
        )
    except subprocess.TimeoutExpired as exc:
        raise HTTPException(status_code=504, detail="下载超时") from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"执行脚本失败: {exc}") from exc

    xlsx_path = find_generated_xlsx(result.stdout)
    if not xlsx_path:
        raise HTTPException(
            status_code=500,
            detail=f"未找到生成的 xlsx 文件\n脚本输出:\n{result.stdout}",
        )
    return xlsx_path, result.stdout


@router.get("/download")
def download_wiki_document():
    xlsx_path, _ = _download_wiki()
    return FileResponse(
        path=str(xlsx_path),
        filename=xlsx_path.name,
        media_type=(
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        ),
    )


@router.post("/resend")
def resend_monitor_file():
    settings = read_json(SETTINGS_FILE)
    clpm_user_id = settings.get("clpm_user_id") or settings.get("gjp_user_id", "")
    if not clpm_user_id:
        raise HTTPException(
            status_code=400,
            detail="未配置 CLPM_USER_ID，请在设置页配置接收人 open_id",
        )

    xlsx_path, _ = _download_wiki()
    if str(PROJECT_DIR) not in sys.path:
        sys.path.insert(0, str(PROJECT_DIR))

    from feishu_api_bot import send_file, upload_file

    app_id, app_secret, _ = _resolve_bot(settings)
    if not app_id or not app_secret:
        raise HTTPException(status_code=400, detail="当前所选机器人缺少 App Secret")
    success, file_key = upload_file(
        str(xlsx_path), app_id=app_id, app_secret=app_secret
    )
    if not success:
        raise HTTPException(status_code=500, detail=f"上传失败: {file_key}")

    success, message = send_file(
        clpm_user_id, file_key, app_id=app_id, app_secret=app_secret
    )
    if not success:
        raise HTTPException(status_code=500, detail=f"发送失败: {message}")

    try:
        with MONITOR_LOG.open("a", encoding="utf-8") as handle:
            handle.write(
                json.dumps(
                    {
                        "type": "resend_result",
                        "chat_id": "system",
                        "msg": message,
                        "_ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    },
                    ensure_ascii=False,
                )
                + "\n"
            )
    except OSError:
        pass

    try:
        xlsx_path.unlink()
    except OSError:
        pass

    return {"status": "ok", "message": f"文件已重新发送给 {clpm_user_id}"}


def read_monitor_settings() -> dict:
    settings = read_json(SETTINGS_FILE)
    app_id, _, bot_user_id = _resolve_bot(settings)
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
