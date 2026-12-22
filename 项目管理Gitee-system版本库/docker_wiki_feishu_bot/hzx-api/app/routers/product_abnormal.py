"""产品部 - 设计异常任务清单 API"""
import json
import os
import csv
import io
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.reminder_db import get_db
from app.models.reminder import AbnormalReport
from app.services.reminder import run_abnormal_report, mark_abnormal_yellow

router = APIRouter(prefix="/api/product/abnormal", tags=["产品部-异常任务清单"])


@router.get("/reports")
def list_reports(date: str = None, db: Session = Depends(get_db)):
    """异常任务清单汇报列表（可按日期筛选）"""
    q = db.query(AbnormalReport).order_by(AbnormalReport.report_date.desc(),
                                          AbnormalReport.id.desc())
    if date:
        q = q.filter(AbnormalReport.report_date == date)
    reports = q.limit(200).all()
    return [{
        "id": r.id, "report_date": r.report_date, "week_label": r.week_label,
        "trigger_time": r.trigger_time.strftime("%Y-%m-%d %H:%M:%S") if r.trigger_time else "",
        "mode": r.mode, "total_count": r.total_count,
        "overdue_count": r.overdue_count, "no_reason_count": r.no_reason_count,
        "pending_count": r.pending_count, "sent_chats": r.sent_chats,
    } for r in reports]


@router.get("/reports/{report_id}")
def get_report(report_id: int, db: Session = Depends(get_db)):
    """异常任务清单汇报详情（含明细）"""
    r = db.query(AbnormalReport).filter(AbnormalReport.id == report_id).first()
    if not r:
        raise HTTPException(404, "汇报记录不存在")
    try:
        summary = json.loads(r.summary or "{}")
    except Exception:
        summary = {}
    return {
        "id": r.id, "report_date": r.report_date, "week_label": r.week_label,
        "trigger_time": r.trigger_time.strftime("%Y-%m-%d %H:%M:%S") if r.trigger_time else "",
        "mode": r.mode, "total_count": r.total_count,
        "overdue_count": r.overdue_count, "no_reason_count": r.no_reason_count,
        "pending_count": r.pending_count, "sent_chats": r.sent_chats,
        "summary": summary,
    }


@router.post("/trigger")
def trigger_report(dry_run: bool = False):
    """手动触发一次异常任务清单汇报"""
    result = run_abnormal_report(dry_run=dry_run)
    return result


@router.post("/mark-yellow")
def trigger_mark_yellow():
    """手动触发：对异常任务自动标黄（功能1）"""
    from datetime import date
    result = mark_abnormal_yellow_raw()
    return result


def mark_abnormal_yellow_raw():
    """调用 mark_abnormal_yellow，需要拉取最新数据"""
    from app.services.reminder import get_default_bot, FeishuReminderService, WIKI_NODE_TOKEN, TABLE_ID, VIEW_ID
    from app.services.analysis import classify_abnormal
    from datetime import date

    bot = get_default_bot()
    if not bot:
        return {"status": "failed", "error": "无默认机器人配置"}
    try:
        feishu = FeishuReminderService(bot.get("app_id"), bot.get("app_secret"))
        records = feishu.fetch_bitable(WIKI_NODE_TOKEN, TABLE_ID, VIEW_ID)
        from app.services.reminder import mark_abnormal_yellow as _mark
        return _mark(records, date.today())
    except Exception as e:
        return {"status": "failed", "error": str(e)}


@router.get("/export")
def export_reports(date: str = None, report_id: int = None, db: Session = Depends(get_db)):
    """导出异常任务清单（CSV）"""
    r = None
    if report_id:
        r = db.query(AbnormalReport).filter(AbnormalReport.id == report_id).first()
    elif date:
        r = db.query(AbnormalReport).filter(AbnormalReport.report_date == date)\
              .order_by(AbnormalReport.id.desc()).first()
    if not r:
        raise HTTPException(404, "未找到可导出的汇报记录")

    try:
        summary = json.loads(r.summary or "{}")
    except Exception:
        summary = {}
    tasks = (summary.get("overdue", []) + summary.get("no_reason", [])
             + summary.get("pending", []))
    # 去重
    seen, rows = set(), []
    for t in tasks:
        key = (t.get("产品名", "").strip(), str(t.get("要求结束时间", "")).strip())
        if key in seen:
            continue
        seen.add(key)
        rows.append({
            "产品名": t.get("产品名", ""),
            "跟进负责人": t.get("跟进负责人", ""),
            "负责人（开发）": t.get("负责人（开发）", ""),
            "要求结束时间": t.get("要求结束时间", ""),
            "进度": t.get("进度", ""),
            "原因": t.get("原因", ""),
            "异常类型": t.get("异常类型", ""),
        })

    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=["产品名", "跟进负责人", "负责人（开发）",
                                             "要求结束时间", "进度", "原因", "异常类型"])
    writer.writeheader()
    writer.writerows(rows)
    content = "\ufeff" + buf.getvalue()

    filename = f"设计异常任务清单_{r.report_date}.csv"
    return StreamingResponse(
        iter([content]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
