"""产品部 - 提醒执行流水线"""
import os, json, sys
from datetime import date, datetime
from sqlalchemy.orm import Session
import hzx_storage

# 项目根目录通过环境变量 HZX_PROJECT_DIR 传入
PROJECT_DIR = os.environ.get("HZX_PROJECT_DIR", "")
if PROJECT_DIR and PROJECT_DIR not in sys.path:
    sys.path.insert(0, PROJECT_DIR)

from app.reminder_db import SessionLocal, init_reminder_db
from app.models.reminder import PersonSetting, ReminderLog, ReminderRecord
from app.services.feishu import FeishuReminderService, save_analysis_local
from feishu_api_bot import send_card
from app.services.analysis import (check_mode, get_persons, extract_fields, build_card,
                                   collect_abnormal_tasks, classify_abnormal,
                                   is_overdue_no_reason)

MODE_NAMES = {"1": "模式1（首次提醒）", "2": "模式2（再次提醒）", "3": "模式3（最终提醒）", "4": "模式4（逾期提醒）"}
FOOTER_TEXT = "来源：[设计跟进表](https://qcn07e5a5sag.feishu.cn/wiki/OTc3w2RkziwncEkdzAccycpqnZg)"

# ============================================================
# 配置（环境变量）
# ============================================================
WIKI_NODE_TOKEN = os.getenv("WIKI_NODE_TOKEN", "OTc3w2RkziwncEkdzAccycpqnZg")
TABLE_ID = os.getenv("TABLE_ID", "tbldcWFnKfqte6xd")
VIEW_ID = os.getenv("VIEW_ID", "vew1hFbscr")


def _find_settings_file():
    """查找 settings.json 文件"""
    data_dir = (
        os.path.join(PROJECT_DIR, "HZX-应用框架")
        if PROJECT_DIR
        else "/app/data"
    )
    database_settings = hzx_storage.path(
        "framework",
        "settings.json",
        local_root=data_dir,
    )
    if database_settings.exists():
        return database_settings
    if hzx_storage.database_enabled():
        return None
    candidates = [
        os.path.join(PROJECT_DIR, "hzx-api", "data", "settings.json") if PROJECT_DIR else "",
        os.path.join(PROJECT_DIR, "settings.json") if PROJECT_DIR else "",
        "/app/project/hzx-api/data/settings.json",
        "/app/project/settings.json",
        os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "data", "settings.json"),
    ]
    for p in candidates:
        if p and os.path.exists(p):
            return p
    return None


def get_default_bot() -> dict | None:
    """从 settings.json 获取默认机器人"""
    path = _find_settings_file()
    if not path:
        return None
    try:
        with path.open("r", encoding="utf-8") as f:
            settings = json.load(f)
        bots = settings.get("bot_accounts", [])
        if bots:
            return bots[0]
    except Exception:
        pass
    return None


def get_enabled_persons(mode: str) -> list[dict]:
    db = SessionLocal()
    try:
        persons = db.query(PersonSetting).filter(PersonSetting.enabled == True).all()
        return [{"name": p.name, "role": p.role, "open_id": p.open_id,
                 f"mode{mode}": getattr(p, f"mode{mode}", True)} for p in persons]
    finally:
        db.close()


def log_reminder_execution(result: dict):
    """将执行结果写入数据库"""
    db = SessionLocal()
    try:
        log = ReminderLog(
            trigger_time=datetime.now(),
            mode=result.get("mode", ""),
            mode_name=result.get("mode_name", ""),
            status=result.get("status", "success"),
            total_records=result.get("total_records", 0),
            active_tasks=result.get("active_tasks", 0),
            sent_count=result.get("sent_count", 0),
            updated_count=result.get("updated_count", 0),
            detail=json.dumps(result.get("error", ""), ensure_ascii=False) if result.get("error") else "",
        )
        db.add(log)
        db.commit()
        db.refresh(log)
        result["log_id"] = log.id
    except Exception as e:
        print(f"[WARN] 写入日志失败: {e}")
    finally:
        db.close()


def scan_persons_from_analysis() -> dict:
    """从最新分析结果中扫描人员，自动补充到数据库"""
    init_reminder_db()

    # 找最新分析结果
    data_dir = (
        os.environ.get("PRODUCT_DATA_DIR")
        or PROJECT_DIR
        or os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    )
    products = hzx_storage.path("product", ".", local_root=data_dir)
    candidates = [
        (path.stat().st_mtime, path)
        for path in products.glob("分析结果_*.json")
        if path.is_file()
    ]
    if not candidates:
        return {"error": "未找到分析结果文件，请先运行分析", "added": 0}

    candidates.sort(reverse=True)
    with candidates[0][1].open("r", encoding="utf-8") as f:
        analysis = json.load(f)

    db = SessionLocal()
    try:
        added = 0
        existing = {(p.name, p.role) for p in db.query(PersonSetting).all()}
        # 从 settings.json 补充 open_id
        open_id_map = {}
        sf = _find_settings_file()
        if sf:
            with sf.open("r", encoding="utf-8") as f:
                settings = json.load(f)
            for u in settings.get("users", []):
                open_id_map[u.get("name", "")] = u.get("open_id", "")

        for role in ("跟进负责人", "负责人（开发）"):
            persons_data = analysis.get(role, {})
            for name in persons_data:
                if (name, role) not in existing:
                    db.add(PersonSetting(name=name, role=role,
                                         open_id=open_id_map.get(name, ""),
                                         enabled=True))
                    existing.add((name, role))
                    added += 1
        db.commit()
        return {"added": added, "total": len(existing)}
    finally:
        db.close()


def run_reminder(mode: str, dry_run: bool = False) -> dict:
    """执行单次提醒"""
    init_reminder_db()
    result = {"status": "success", "mode": mode, "mode_name": MODE_NAMES.get(mode, ""),
              "total_records": 0, "active_tasks": 0, "sent_count": 0, "updated_count": 0,
              "log_id": 0}

    bot = get_default_bot()
    if not bot:
        result["status"] = "failed"
        result["error"] = "无默认机器人配置"
        log_reminder_execution(result)
        return result

    try:
        feishu = FeishuReminderService(bot.get("app_id"), bot.get("app_secret"))
        records = feishu.fetch_bitable(WIKI_NODE_TOKEN, TABLE_ID, VIEW_ID)
        result["total_records"] = len(records)
    except Exception as e:
        result["status"] = "failed"
        result["error"] = f"拉取数据失败: {e}"
        log_reminder_execution(result)
        return result

    today = date.today()
    active_tasks = [t for t in records if t.get("进度", "").strip() in {"未开始", "进行中"}]
    result["active_tasks"] = len(active_tasks)

    # 分析结果保存到本地
    save_analysis_local(active_tasks, mode)

    enabled_persons = get_enabled_persons(mode)
    all_updated_keys = set()
    sent_records = []

    if not dry_run:
        for person in enabled_persons:
            if not person.get(f"mode{mode}", True):
                continue

            person_name = person["name"]
            tasks_by_progress = {"未开始": [], "进行中": []}

            role = person["role"]
            for task in active_tasks:
                for r, n in get_persons(task):
                    if r == role and n == person_name:
                        progress = task.get("进度", "").strip()
                        if check_mode(task, today, mode):
                            tasks_by_progress[progress].append(extract_fields(task))

            if not any(tasks_by_progress[p] for p in ("未开始", "进行中")):
                continue

            title, elements, update_keys = build_card(mode, tasks_by_progress, today)
            if not elements:
                continue

            open_id = person.get("open_id") or person_name
            success, msg = feishu.send_card(open_id, title, elements, FOOTER_TEXT,
                                            bot.get("app_id"), bot.get("app_secret"))
            if success:
                result["sent_count"] += 1
                all_updated_keys.update(update_keys)
                for p in ("未开始", "进行中"):
                    for t in tasks_by_progress[p]:
                        sent_records.append({
                            "person_name": person_name,
                            "role": role,
                            "open_id": open_id,
                            "mode": mode,
                            "task_name": t.get("产品名", ""),
                            "task_end_date": t.get("要求结束时间", ""),
                            "task_progress": p,
                            "sent": True,
                            "msg_id": msg,
                        })

    result["updated_count"] = len(all_updated_keys)
    log_reminder_execution(result)

    # 写提醒记录
    if sent_records and result.get("log_id"):
        db = SessionLocal()
        try:
            for rec in sent_records:
                db.add(ReminderRecord(log_id=result["log_id"], **rec))
            db.commit()
        except Exception as e:
            print(f"[WARN] 写入提醒记录失败: {e}")
        finally:
            db.close()

    # 发送群聊汇总（如果有活跃任务）
    if not dry_run and result.get("active_tasks", 0) > 0:
        try:
            send_group_summary(active_tasks, mode, bot, today)
        except Exception as e:
            print(f"[WARN] 群聊发送失败: {e}")

    return result


def send_group_summary(active_tasks: list[dict], mode: str, bot: dict, today: date):
    """向启用的群聊发送汇总卡片（带 @ 提及 + 模式过滤）"""
    from app.reminder_db import SessionLocal
    from app.models.reminder import GroupChat
    from app.services.analysis import check_mode, get_persons, extract_fields

    MODE_KEY_MAP = {"1": "模式1（首次提醒）", "2": "模式2（再次提醒）", "3": "模式3（最终提醒）", "4": "模式4（逾期提醒）"}
    MODE_TITLES = {
        "1": "明天截止 · 需提前确认进度",
        "2": "今天截止 · 需确认能否提交",
        "3": "今天截止 · 初稿时间未填写",
        "4": "今天截止 · 原因未填写",
    }
    MODE_SUMMARIES = {
        "1": "以下是**明天截止**、进度仍未开始/进行中的任务：",
        "2": "以下是在**今天截止**的任务：",
        "3": "以下是在**今天截止**但尚未填写「能够给到初稿的时间」的任务：",
        "4": "以下是在**今天截止**但尚未填写「原因」的任务：",
    }

    # 加载用户 open_id 映射（用于 @ 提及）
    user_map = {}
    sf = _find_settings_file()
    if sf:
        try:
            with open(sf, "r", encoding="utf-8") as f:
                settings = json.load(f)
            for u in settings.get("users", []):
                if u.get("open_id"):
                    user_map[u["name"]] = u["open_id"]
        except Exception:
            pass

    def _at(name: str) -> str:
        name = name.strip()
        if name in user_map:
            return f'<at id={user_map[name]}></at>'
        return name

    # 按模式条件过滤任务
    matched_tasks = [t for t in active_tasks if check_mode(t, today, mode)]
    if not matched_tasks:
        return

    # 构建表格（带 @ 提及）
    columns = [
        {"name": "c0", "display_name": "产品名", "data_type": "text"},
        {"name": "c1", "display_name": "跟进负责人", "data_type": "lark_md"},
        {"name": "c2", "display_name": "要求结束时间", "data_type": "text"},
        {"name": "c3", "display_name": "进度", "data_type": "text"},
        {"name": "c4", "display_name": "负责人（开发）", "data_type": "lark_md"},
        {"name": "c5", "display_name": "能够给到初稿的时间", "data_type": "text"},
    ]
    seen = set()
    rows = []
    for t in matched_tasks:
        key = (t.get("产品名", ""), t.get("要求结束时间", ""))
        if key not in seen:
            seen.add(key)
            rows.append({
                "c0": t.get("产品名", "-"),
                "c1": _at(t.get("跟进负责人", "")),
                "c2": str(t.get("要求结束时间", "-")),
                "c3": t.get("进度", "-"),
                "c4": _at(t.get("负责人（开发）", "")),
                "c5": t.get("能够给到初稿的时间", "") or "（空）",
            })
    if not rows:
        return

    table_elem = {"tag": "table", "page_size": 20,
                  "header_style": {"background_style": "grey", "bold": True},
                  "columns": columns, "rows": rows}

    elements = [
        {"tag": "div", "text": {"tag": "lark_md", "content": MODE_SUMMARIES.get(mode, "")}},
        {"tag": "hr"},
        table_elem,
    ]
    title = MODE_TITLES.get(mode, mode)

    db = SessionLocal()
    try:
        chats = db.query(GroupChat).filter(GroupChat.enabled == True).all()
        enabled_chats = [c for c in chats if getattr(c, f"mode{mode}", False)]
    finally:
        db.close()

    for chat in enabled_chats:
        success, msg = send_card(
            chat_id=chat.chat_id,
            header_title=title,
            elements=elements,
            footer_text=FOOTER_TEXT,
            header_color="indigo",
            app_id=bot.get("app_id"),
            app_secret=bot.get("app_secret"),
        )
        if success:
            print(f"  [OK] 群聊发送 → {chat.name} ({chat.chat_id}) msg_id: {msg}")
        else:
            print(f"  [ERR] 群聊发送失败 → {chat.name}: {msg}")


# ============================================================
# 设计异常任务清单（每周汇总）
# ============================================================

ABNORMAL_FIELD = "异常标记"
ABNORMAL_YELLOW_OPTION = "异常"


def _get_bot_and_service():
    bot = get_default_bot()
    if not bot:
        return None, None
    return bot, FeishuReminderService(bot.get("app_id"), bot.get("app_secret"))


def mark_abnormal_yellow(records: list[dict], today: date) -> dict:
    """功能1：维护「异常标记」字段。
    条件（is_overdue_no_reason）：进度≠已完成/已交初稿 且 已超过要求结束时间 且 未填写「原因」。
    符合 → 设为「异常」；已补充（不再符合）→ 清除「异常」标记。
    多选表格中该字段为单选（选项「异常」），用户已在表格配置条件格式展示颜色。
    """
    result = {"field_ready": False, "updated": 0, "cleared": 0, "error": ""}
    bot = get_default_bot()
    if not bot:
        result["error"] = "无默认机器人配置"
        return result
    try:
        feishu = FeishuReminderService(bot.get("app_id"), bot.get("app_secret"))
        app_token = feishu.client.resolve_wiki_bitable(WIKI_NODE_TOKEN)
        table_id = TABLE_ID

        # 确保「异常标记」字段存在（单选，选项「异常」）
        ok = feishu.client.ensure_select_field(
            app_token, table_id, ABNORMAL_FIELD,
            [{"name": ABNORMAL_YELLOW_OPTION, "color": 10}],  # color 10 = 黄色
        )
        result["field_ready"] = ok
        if not ok:
            result["error"] = "创建「异常标记」字段失败"
            return result

        # 遍历所有记录：符合条件→标记「异常」；已补充→清除标记
        to_mark = []      # (record_id, "异常")
        to_clear = []     # (record_id, 清空字段)
        for t in records:
            rid = t.get("record_id")
            if not rid:
                continue
            current = (t.get(ABNORMAL_FIELD) or "").strip()
            if is_overdue_no_reason(t, today):
                if current != ABNORMAL_YELLOW_OPTION:
                    to_mark.append((rid, ABNORMAL_YELLOW_OPTION))
            elif current == ABNORMAL_YELLOW_OPTION:
                to_clear.append((rid, ""))  # 单选字段清空传空字符串
        if to_mark:
            feishu.client.batch_update_records(
                app_token, table_id,
                [(rid, {ABNORMAL_FIELD: val}) for rid, val in to_mark],
            )
            result["updated"] = len(to_mark)
        if to_clear:
            feishu.client.batch_update_records(
                app_token, table_id,
                [(rid, {ABNORMAL_FIELD: val}) for rid, val in to_clear],
            )
            result["cleared"] = len(to_clear)
    except Exception as e:
        result["error"] = str(e)
    return result


def run_mark_yellow_scheduled() -> dict:
    """定时执行的异常标记任务：拉取最新多维表格数据并同步「异常标记」字段（每 4 小时）"""
    init_reminder_db()
    today = date.today()
    result = {"status": "failed", "mode": "mark-yellow",
              "marked_yellow": 0, "cleared": 0, "error": ""}
    bot = get_default_bot()
    if not bot:
        result["error"] = "无默认机器人配置"
        return result
    try:
        feishu = FeishuReminderService(bot.get("app_id"), bot.get("app_secret"))
        records = feishu.fetch_bitable(WIKI_NODE_TOKEN, TABLE_ID, VIEW_ID)
        mark = mark_abnormal_yellow(records, today)
        result["marked_yellow"] = mark.get("updated", 0)
        result["cleared"] = mark.get("cleared", 0)
        result["status"] = "success"
        if mark.get("error"):
            result["error"] = mark["error"]
    except Exception as e:
        result["error"] = str(e)
    print(f"[LOG] 异常标记同步执行: {result}")
    return result


def run_mark_yellow_halfhour() -> dict:
    """工作时段（8:00-18:00）每半小时检查一次：
    拉取最新数据，仅当「异常标记」有变化（新增标记/需要清除）时立即执行，
    无变化则静默返回，不打印日志。
    """
    init_reminder_db()
    today = date.today()
    bot = get_default_bot()
    if not bot:
        return {"status": "skipped", "reason": "no_bot"}
    try:
        feishu = FeishuReminderService(bot.get("app_id"), bot.get("app_secret"))
        records = feishu.fetch_bitable(WIKI_NODE_TOKEN, TABLE_ID, VIEW_ID)
        mark = mark_abnormal_yellow(records, today)
        updated = mark.get("updated", 0)
        cleared = mark.get("cleared", 0)
        if updated or cleared:
            print(f"[LOG] 半小时检查发现变化: 标记 {updated} 条, 清除 {cleared} 条")
            return {"status": "success", "mode": "mark-yellow",
                    "marked_yellow": updated, "cleared": cleared,
                    "error": mark.get("error", "")}
        return {"status": "no_change", "mode": "mark-yellow",
                "marked_yellow": 0, "cleared": 0, "error": ""}
    except Exception as e:
        print(f"[WARN] 半小时异常标记检查失败: {e}")
        return {"status": "failed", "mode": "mark-yellow",
                "marked_yellow": 0, "cleared": 0, "error": str(e)}


def run_abnormal_report(dry_run: bool = False) -> dict:
    """功能2：生成「设计异常任务清单」并发送到群聊（周四 08:00 自动执行）"""
    init_reminder_db()
    today = date.today()
    result = {"status": "success", "mode": "abnormal",
              "mode_name": "设计异常任务清单", "report_date": today.isoformat(),
              "total_count": 0, "overdue_count": 0, "no_reason_count": 0,
              "pending_count": 0, "sent_chats": 0, "log_id": 0, "week_label": ""}

    bot = get_default_bot()
    if not bot:
        result["status"] = "failed"
        result["error"] = "无默认机器人配置"
        _save_abnormal_report(result)
        return result

    try:
        feishu = FeishuReminderService(bot.get("app_id"), bot.get("app_secret"))
        records = feishu.fetch_bitable(WIKI_NODE_TOKEN, TABLE_ID, VIEW_ID)
    except Exception as e:
        result["status"] = "failed"
        result["error"] = f"拉取数据失败: {e}"
        _save_abnormal_report(result)
        return result

    collected = collect_abnormal_tasks(records, today)
    result["total_count"] = len(collected["all"])
    result["overdue_count"] = len(collected["overdue"])
    result["no_reason_count"] = len(collected["no_reason"])
    result["pending_count"] = len(collected["pending"])
    result["overdue"] = collected["overdue"]
    result["no_reason"] = collected["no_reason"]
    result["pending"] = collected["pending"]
    result["all"] = collected["all"]

    # ISO 周目，如 2026-W33
    iso = today.isocalendar()
    result["week_label"] = f"{iso[0]}-W{iso[1]:02d}"

    # 自动标黄（功能1）
    mark = mark_abnormal_yellow(records, today)
    result["marked_yellow"] = mark.get("updated", 0)

    if not dry_run and collected["all"]:
        # 发送到启用的群聊（不 @ 人）
        try:
            result["sent_chats"] = _send_abnormal_summary(bot, today, collected)
        except Exception as e:
            print(f"  [WARN] 异常清单群发失败: {e}")
            result["sent_chats"] = 0

    _save_abnormal_report(result)
    return result


def _send_abnormal_summary(bot: dict, today: date, collected: dict) -> int:
    """向启用的群聊发送异常任务清单卡片（不 @ 人）"""
    from app.reminder_db import SessionLocal
    from app.models.reminder import GroupChat

    sections = []
    if collected["overdue"]:
        sections.append(("🚨 超过要求结束时间（逾期）", collected["overdue"]))
    if collected["no_reason"]:
        sections.append(("⚠️ 到期未填写原因", collected["no_reason"]))
    if collected["pending"]:
        sections.append(("⏳ 待确认的设计任务", collected["pending"]))
    if not sections:
        return 0

    elements = []
    for title, tasks in sections:
        elements.append({"tag": "div", "text": {"tag": "lark_md", "content": f"**{title}（{len(tasks)} 项）**"}})
        elements.append(_build_abnormal_table(tasks))
        elements.append({"tag": "hr"})

    header_title = f"📋 设计异常任务清单（{today.isoformat()}）"
    footer_text = "来源：[设计跟进表](https://qcn07e5a5sag.feishu.cn/wiki/OTc3w2RkziwncEkdzAccycpqnZg)"

    db = SessionLocal()
    try:
        chats = db.query(GroupChat).filter(GroupChat.enabled == True).all()
    finally:
        db.close()

    sent = 0
    for chat in chats:
        success, msg = send_card(
            chat_id=chat.chat_id,
            header_title=header_title,
            elements=elements,
            footer_text=footer_text,
            header_color="red",
            app_id=bot.get("app_id"),
            app_secret=bot.get("app_secret"),
        )
        if success:
            sent += 1
            print(f"  [OK] 异常清单发送 → {chat.name} ({chat.chat_id}) msg_id: {msg}")
        else:
            print(f"  [ERR] 异常清单发送失败 → {chat.name}: {msg}")
    return sent


def _build_abnormal_table(tasks: list[dict]) -> dict:
    columns = [
        {"name": "c0", "display_name": "产品名", "data_type": "text"},
        {"name": "c1", "display_name": "跟进负责人", "data_type": "text"},
        {"name": "c2", "display_name": "要求结束时间", "data_type": "text"},
        {"name": "c3", "display_name": "进度", "data_type": "text"},
        {"name": "c4", "display_name": "负责人（开发）", "data_type": "text"},
        {"name": "c5", "display_name": "原因", "data_type": "text"},
        {"name": "c6", "display_name": "异常类型", "data_type": "text"},
    ]
    rows = []
    for t in tasks:
        rows.append({
            "c0": t.get("产品名", "-"),
            "c1": t.get("跟进负责人", "-"),
            "c2": str(t.get("要求结束时间", "-")),
            "c3": t.get("进度", "-"),
            "c4": t.get("负责人（开发）", "-"),
            "c5": t.get("原因", "") or "（空）",
            "c6": t.get("异常类型", "-"),
        })
    return {"tag": "table", "page_size": 20,
            "header_style": {"background_style": "red", "bold": True},
            "columns": columns, "rows": rows}


def _save_abnormal_report(result: dict):
    """将异常清单汇报写入数据库（AbnormalReport 表）"""
    from app.models.reminder import AbnormalReport
    db = SessionLocal()
    try:
        report = AbnormalReport(
            report_date=result.get("report_date", ""),
            week_label=result.get("week_label", ""),
            mode=result.get("mode", "abnormal"),
            total_count=result.get("total_count", 0),
            overdue_count=result.get("overdue_count", 0),
            no_reason_count=result.get("no_reason_count", 0),
            pending_count=result.get("pending_count", 0),
            sent_chats=result.get("sent_chats", 0),
            summary=json.dumps(result, ensure_ascii=False),
        )
        db.add(report)
        db.commit()
        db.refresh(report)
        result["log_id"] = report.id
    except Exception as e:
        print(f"  [WARN] 写入异常清单汇报失败: {e}")
    finally:
        db.close()
