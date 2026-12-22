"""产品部 - 日志与数据中心 API"""
import os
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import desc, func
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import ReminderLog, ReminderRecord
from ..services.feishu import FeishuReminderService
from ..services.product_settings import get_wiki_node_token
from ..services.reminder import get_followup_bot

router = APIRouter(prefix="/api/product/logs", tags=["产品部-数据中心"])

# ===== 多维表格配置 =====
WIKI_NODE_TOKEN = (
    os.getenv("WIKI_NODE_TOKEN", "").strip()
    or "HTY8bgZXiaruIrsDmurcKEM4nee"
)
BITABLE_APP_TOKEN = os.getenv("BITABLE_APP_TOKEN", "HTY8bgZXiaruIrsDmurcKEM4nee")
TABLE_ID = os.getenv("TABLE_ID", "tbltJwWrAxTHmIua")
VIEW_ID = os.getenv("VIEW_ID", "vew1hFbscr")


@router.get("/preview")
def preview_bitable():
    """实时拉取多维表格数据并返回预览（不触发提醒）"""
    bot = get_followup_bot()
    if not bot:
        raise HTTPException(400, "未配置机器人凭证")
    try:
        feishu = FeishuReminderService(bot.get("app_id"), bot.get("app_secret"))
        records = feishu.fetch_bitable(get_wiki_node_token(), TABLE_ID, VIEW_ID)
        # 统计进度分布
        progress_count = {"未开始": 0, "进行中": 0, "已完成": 0, "其他": 0}
        for r in records:
            p = r.get("进度", "").strip()
            if p in progress_count:
                progress_count[p] += 1
            else:
                progress_count["其他"] += 1
        return {
            "total": len(records),
            "progress_count": progress_count,
            "records": records[:10],  # 只返回前 10 条
        }
    except Exception as e:
        raise HTTPException(500, detail=f"拉取数据失败: {e}")


@router.get("")
def list_logs(page: int = 1, page_size: int = 20, db: Session = Depends(get_db)):
    offset = (page - 1) * page_size
    total = db.query(func.count(ReminderLog.id)).scalar()
    logs = db.query(ReminderLog).order_by(desc(ReminderLog.created_at)).offset(offset).limit(page_size).all()
    return {"total": total, "page": page, "page_size": page_size,
            "items": [{"id": l.id, "trigger_time": l.trigger_time.isoformat() if l.trigger_time else "",
                       "mode": l.mode, "mode_name": l.mode_name, "status": l.status,
                       "total_records": l.total_records, "active_tasks": l.active_tasks,
                       "sent_count": l.sent_count, "updated_count": l.updated_count} for l in logs]}


@router.get("/stats/overview")
def get_overview(db: Session = Depends(get_db)):
    total_logs = db.query(func.count(ReminderLog.id)).scalar()
    total_sent = db.query(func.coalesce(func.sum(ReminderLog.sent_count), 0)).scalar()
    total_updated = db.query(func.coalesce(func.sum(ReminderLog.updated_count), 0)).scalar()
    today_count = db.query(ReminderLog).filter(func.date(ReminderLog.created_at) == datetime.now().date()).count()
    return {"total_logs": total_logs, "total_sent": total_sent,
            "total_updated": total_updated, "today_logs": today_count}


@router.get("/stats/by-person")
def get_stats_by_person(db: Session = Depends(get_db)):
    records = db.query(ReminderRecord.person_name, ReminderRecord.role,
                       func.count(ReminderRecord.id).label("total")).group_by(
        ReminderRecord.person_name, ReminderRecord.role).all()
    return [{"name": r.person_name, "role": r.role, "total": r.total} for r in records]


@router.get("/stats/daily")
def get_daily_stats(days: int = 14, db: Session = Depends(get_db)):
    start = datetime.now().date() - timedelta(days=days - 1)
    records = db.query(func.date(ReminderLog.created_at).label("day"),
                       func.count(ReminderLog.id).label("count"),
                       func.coalesce(func.sum(ReminderLog.sent_count), 0).label("sent")).filter(
        func.date(ReminderLog.created_at) >= start).group_by(
        func.date(ReminderLog.created_at)).order_by("day").all()
    return [{"date": str(r.day), "count": r.count, "sent": r.sent} for r in records]
