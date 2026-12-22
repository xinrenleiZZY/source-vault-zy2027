"""采购部 - 产品采购进度提醒服务

调度入口：run_purchase_reminder(slot)
- slot = "morning"   （周一、三、五 09:00）提醒采购开始填写/更新表格
- slot = "afternoon"（周一、三、五 16:00）提醒未填写/未更新的采购，@负责人
- slot = "evening"   （周一、三、五 17:00）当天截止，未填写的人 @金萍
- slot = "nightly"   （每天 23:00）汇总表增量同步，每月第一个周一清理历史

功能代码：调用「产品采购进度提醒项目」目录下的 cgjd_main.py
    cgjd_main.py --time 9:00   （周一/三/五 上午 9:00）
    cgjd_main.py --time 17:00  （周一/三/五 下午 5:00）
    cgjd_main.py --due         （每天 9:30 寄样/下单合并到期提醒）
    cgjd_main.py --nightly     （每天 23:00 汇总表同步/历史清理）
"""
import json
import os
import re
import subprocess
import sys
from datetime import date, datetime

from app.reminder_db import SessionLocal, init_reminder_db
from app.models.reminder import PurchasePerson, PurchaseLog

SLOT_META = {
    "morning": "09:00 填表检查",
    "evening": "17:00 收尾检查",
    "due": "09:30 合并到期提醒",
    "nightly": "23:00 汇总表同步与历史清理",
    # 历史日志兼容：旧版本拆分为寄样/下单两个任务。
    "sample_due": "09:30 寄样到期提醒",
    "order_due": "09:30 下单到期提醒",
    "afternoon": "16:00 历史填表提醒",
    "daily": "09:30 历史合并到期提醒",
}

# slot → cgjd_main.py 的命令行参数（--time 需两位格式）
SLOT_ARGS_MAP = {
    "morning": ["--time", "09:00"],
    "evening": ["--time", "17:00"],
    "due": ["--due"],
    "nightly": ["--nightly"],
    "sample_due": ["--due"],
    "order_due": ["--due"],
    "daily": ["--due"],
}

SCHEDULE_BY_SLOT = {
    "morning": "周一、周三、周五 09:00",
    "due": "每天 09:30",
    "evening": "周一、周三、周五 17:00",
    "nightly": "每天 23:00",
    "daily": "每天 09:30（历史兼容）",
}
SCHEDULE_FALLBACK = "每天 09:30 / 23:00 + 周一、周三、周五 09:00 / 17:00"

# 功能代码项目目录（相对 HZX_PROJECT_DIR，容器内为 /app/project）
PURCHASE_PROJECT_DIR = os.path.join(
    os.environ.get("HZX_PROJECT_DIR", ""), "产品采购进度提醒项目"
)


def get_enabled_persons() -> list[dict]:
    """获取启用的采购人员列表"""
    db = SessionLocal()
    try:
        persons = db.query(PurchasePerson).filter(PurchasePerson.enabled == True).all()
        return [{"id": p.id, "name": p.name, "open_id": p.open_id,
                 "role": p.role, "enabled": p.enabled} for p in persons]
    finally:
        db.close()


def _summarize(combined: str) -> str:
    """从完整日志提取简短摘要（列表页展示，不含消息正文长行）"""
    lines = [ln for ln in combined.splitlines() if ln.strip()]
    keys = ("完成", "未完成", "填表提醒", "到期提醒", "已关闭", "无法确定")
    for ln in reversed(lines):
        if any(k in ln for k in keys) and len(ln) <= 80:
            return ln
    return lines[-1][:80] if lines else "执行成功（无输出）"


def _parse_sent_count(full_detail: str, slot: str) -> int:
    """从 cgjd_main.py 运行日志解析实际发送条数

    - daily（--due）：优先取「发送 N 条」汇总（如"到期提醒完成：发送 2 条"）
    - 填表提醒（--time）：统计成功发送日志行 [text -> / [card ->
    """
    m = re.search(r"发送 (\d+) 条", full_detail or "")
    if m:
        return int(m.group(1))
    return len(re.findall(r"\[(?:text|card) ->", full_detail or ""))


def purchase_remind_impl(slot: str, persons: list[dict], today: date) -> dict:
    """采购提醒功能实现：运行 cgjd_main.py（--time 或 --due）

    参数：
    - slot: "morning" / "due" / "evening" / "nightly"
    - persons: 启用的采购人员列表（cgjd_main.py 自行处理，此处仅透传）
    - today: 今天的日期

    返回：{"sent_count", "detail"(简短摘要), "full_detail"(完整运行日志)}
    """
    args = SLOT_ARGS_MAP.get(slot)
    if not args:
        return {"sent_count": 0, "detail": f"无效的提醒时段: {slot}", "full_detail": ""}

    script = os.path.join(PURCHASE_PROJECT_DIR, "cgjd_main.py")
    if not os.path.exists(script):
        return {"sent_count": 0,
                "detail": f"未找到功能代码: {script}，请将「产品采购进度提醒项目」放入对应目录",
                "full_detail": ""}

    cmd = [sys.executable, script] + args
    try:
        result = subprocess.run(
            cmd, capture_output=True, text=True, cwd=PURCHASE_PROJECT_DIR,
            timeout=300,
        )
    except subprocess.TimeoutExpired:
        return {"sent_count": 0, "detail": f"{' '.join(cmd)} 执行超时（300秒）", "full_detail": ""}
    except Exception as e:
        return {"sent_count": 0, "detail": f"执行失败: {type(e).__name__}: {e}", "full_detail": ""}

    output = (result.stdout or "").strip()
    err = (result.stderr or "").strip()
    if result.returncode != 0:
        return {"sent_count": 0,
                "detail": f"cgjd_main.py 退出码 {result.returncode}: {err or output}",
                "full_detail": f"{output}\n{err}".strip()}

    # cgjd_main.py 的日志经 logging 输出到 stderr，合并 stdout 一并保存为完整日志
    full_detail = err if not output else (output + "\n" + err if err else output)
    return {"sent_count": _parse_sent_count(full_detail, slot),
            "detail": _summarize(full_detail), "full_detail": full_detail}


def run_purchase_reminder(slot: str, dry_run: bool = False) -> dict:
    """采购提醒调度入口（每天 09:30 / 23:00 + 周一、三、五 09:00 / 17:00 调用）"""
    init_reminder_db()
    today = date.today()
    result = {
        "status": "success",
        "slot": slot,
        "slot_name": SLOT_META.get(slot, slot),
        "schedule": SCHEDULE_BY_SLOT.get(slot, SCHEDULE_FALLBACK),
        "trigger_time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "sent_count": 0,
        "detail": "",
        "full_detail": "",
        "log_id": 0,
    }

    try:
        persons = get_enabled_persons()
        if not dry_run:
            impl_result = purchase_remind_impl(slot, persons, today) or {}
            result["sent_count"] = int(impl_result.get("sent_count", 0) or 0)
            result["detail"] = impl_result.get("detail", "")
            result["full_detail"] = impl_result.get("full_detail", "")
        else:
            args = " ".join(SLOT_ARGS_MAP.get(slot, []))
            result["detail"] = f"模拟执行（dry_run）：slot={slot}，将运行 cgjd_main.py {args}"
            result["full_detail"] = ""
    except NotImplementedError as e:
        result["status"] = "skipped"
        result["detail"] = str(e)
        result["full_detail"] = ""
    except Exception as e:
        result["status"] = "failed"
        result["detail"] = f"{type(e).__name__}: {e}"
        result["full_detail"] = ""
        print(f"  [ERR] 采购提醒执行失败 ({slot}): {e}")

    _save_purchase_log(result)
    return result


def _save_purchase_log(result: dict):
    """将执行结果写入数据库"""
    db = SessionLocal()
    try:
        log = PurchaseLog(
            slot=result.get("slot", ""),
            status=result.get("status", "success"),
            sent_count=result.get("sent_count", 0),
            detail=result.get("detail", ""),
            full_detail=result.get("full_detail", ""),
        )
        db.add(log)
        db.commit()
        db.refresh(log)
        result["log_id"] = log.id
    except Exception as e:
        print(f"  [WARN] 写入采购日志失败: {e}")
    finally:
        db.close()


def get_purchase_logs(limit: int = 20) -> list[dict]:
    """最近采购提醒执行日志（列表，仅简短摘要）"""
    db = SessionLocal()
    try:
        logs = db.query(PurchaseLog).order_by(PurchaseLog.id.desc()).limit(limit).all()
        return [{
            "id": lg.id,
            "trigger_time": lg.trigger_time.strftime("%Y-%m-%d %H:%M:%S"),
            "slot": lg.slot,
            "slot_name": SLOT_META.get(lg.slot, lg.slot),
            "status": lg.status,
            "sent_count": lg.sent_count,
            "detail": lg.detail,
        } for lg in logs]
    finally:
        db.close()


def get_purchase_log(log_id: int) -> dict | None:
    """单条采购提醒执行日志详情（含完整运行日志）"""
    db = SessionLocal()
    try:
        lg = db.query(PurchaseLog).filter(PurchaseLog.id == log_id).first()
        if not lg:
            return None
        return {
            "id": lg.id,
            "trigger_time": lg.trigger_time.strftime("%Y-%m-%d %H:%M:%S"),
            "slot": lg.slot,
            "slot_name": SLOT_META.get(lg.slot, lg.slot),
            "status": lg.status,
            "sent_count": lg.sent_count,
            "detail": lg.detail,
            "full_detail": lg.full_detail or "",
        }
    finally:
        db.close()
