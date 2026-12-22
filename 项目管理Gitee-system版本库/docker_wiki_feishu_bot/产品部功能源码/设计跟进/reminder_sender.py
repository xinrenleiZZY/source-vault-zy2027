"""
私聊提醒发送模块

从 settings.json 读取机器人凭证和用户信息，向用户发送私聊提醒消息。
消息内容为飞书消息卡片，带蓝紫色标题背景 + 原生 table 组件 + 可点击来源链接。
发送成功后自动更新多维表格「最后提醒时间」为当前时间。

用法:
    python reminder_sender.py                               # 全部模式，全部用户
    python reminder_sender.py --mode 1                      # 只发模式1
    python reminder_sender.py --mode 1,2                    # 发模式1和2
    python reminder_sender.py --user "林日华,陈道林"         # 指定用户
    python reminder_sender.py --preview                     # 预览不发送

依赖:
    pip install requests python-dotenv
"""

import json
import os
import re
import sys
from datetime import date, datetime

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "API功能代码参考"))
from feishu_api_bot import send_card
from feishu_client import FeishuClient

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
SETTINGS_PATH = os.path.join(SCRIPT_DIR, "settings.json")

# ============================================================
# 加载配置
# ============================================================

def load_settings() -> dict:
    with open(SETTINGS_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def get_bot(name: str = "定时任务触发") -> dict:
    settings = load_settings()
    bots = settings.get("bot_accounts", [])
    for bot in bots:
        if bot.get("name") == name:
            return bot
    if bots:
        return bots[0]
    raise ValueError(f"未找到机器人账号: {name}")


def find_user_open_id(name_or_open_id: str) -> str | None:
    settings = load_settings()
    for user in settings.get("users", []):
        if user.get("name") == name_or_open_id:
            return user.get("open_id") or name_or_open_id
    if name_or_open_id.startswith("ou_"):
        return name_or_open_id
    for bot in settings.get("bot_accounts", []):
        if bot.get("name") == name_or_open_id:
            return bot.get("open_id")
    return None


# ============================================================
# 分析结果 / 原始数据加载
# ============================================================

def find_latest_file(pattern: str) -> str:
    """找最新匹配的文件"""
    candidates = []
    for f in os.listdir(SCRIPT_DIR):
        if re.match(pattern, f):
            candidates.append((os.path.getmtime(os.path.join(SCRIPT_DIR, f)), f))
    if not candidates:
        raise FileNotFoundError(f"未找到匹配 {pattern} 的文件")
    candidates.sort(reverse=True)
    return os.path.join(SCRIPT_DIR, candidates[0][1])


def load_analysis(path: str = None) -> dict:
    if not path:
        path = find_latest_file(r"^分析结果_\d{8}\.json$")
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def _extract_text(val) -> str:
    """从复杂字段值中提取纯文本"""
    if not val:
        return ""
    if isinstance(val, str):
        if val.startswith(("[", "{")):
            try:
                parsed = json.loads(val)
                return _extract_text(parsed)
            except (json.JSONDecodeError, TypeError):
                pass
        return val
    if isinstance(val, list):
        parts = []
        for item in val:
            if isinstance(item, dict):
                if "text" in item:
                    parts.append(str(item["text"]))
                elif "name" in item:
                    parts.append(str(item["name"]))
                else:
                    parts.append(str(item))
            else:
                parts.append(str(item))
        return ", ".join(p for p in parts if p).strip()
    if isinstance(val, dict):
        if "text" in val:
            return str(val["text"])
        if "name" in val:
            return str(val["name"])
        return str(val)
    if isinstance(val, (int, float)):
        # 时间戳转日期
        ts = int(val)
        if 1_000_000_000_000 <= ts <= 9_999_999_999_999:
            return datetime.fromtimestamp(ts / 1000).strftime("%Y-%m-%d")
        if 10_000_000_000 <= ts <= 99_999_999_999:
            return datetime.fromtimestamp(ts).strftime("%Y-%m-%d")
        return str(val)
    return str(val)


def load_bitable_data() -> tuple[dict, str]:
    """加载原始多维表格 JSON，返回 (record_key→record_id 映射, 文件路径)"""
    path = find_latest_file(r"^设计跟进表_\d{8}\.json$")
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)

    mapping = {}
    for rec in data.get("records", []):
        rid = rec.get("record_id", "")
        name = _extract_text(rec.get("产品名"))
        end_time = _extract_text(rec.get("要求结束时间"))
        key = (name.strip(), end_time.strip())
        mapping[key] = rid

    return mapping, path


def update_last_remind_time(updated_records: set[tuple], app_id: str = None, app_secret: str = None) -> int:
    """
    更新多维表格中指定任务的「最后提醒时间」= 当前时间

    Args:
        updated_records: {(产品名, 要求结束时间), ...}
        app_id: 机器人 app_id，不传则从 .env 读取
        app_secret: 机器人 app_secret，不传则从 .env 读取

    Returns:
        成功更新的记录数
    """
    if not updated_records:
        return 0

    record_map, json_path = load_bitable_data()
    wiki_token = os.getenv("WIKI_NODE_TOKEN", "OTc3w2RkziwncEkdzAccycpqnZg")
    table_id = os.getenv("TABLE_ID", "tbldcWFnKfqte6xd")

    now_ts = int(datetime.now().timestamp() * 1000)
    count = 0

    client = FeishuClient(app_id=app_id, app_secret=app_secret)
    app_token = client.resolve_wiki_bitable(wiki_token)

    for key in updated_records:
        record_id = record_map.get(key)
        if not record_id:
            # 尝试模糊匹配（分析结果中日期可能已被格式化）
            name = key[0]
            for (n, _e), rid in record_map.items():
                if n == name:
                    record_id = rid
                    break

        if not record_id:
            print(f"  [WARN] 未找到记录: {key}，跳过更新")
            continue

        try:
            client.update_record(app_token, table_id, record_id, {"最后提醒时间": now_ts})
            count += 1
        except Exception as e:
            print(f"  [ERR] 更新 {key} 失败: {e}")

    if count:
        print(f"  [OK] 已更新 {count} 条记录的最后提醒时间")
    return count


# ============================================================
# 卡片构建
# ============================================================

MODE_CONFIG = {
    "模式1（首次提醒）": {
        "title": "你有任务需要在明天前确认进度",
        "summary": "以下是**明天截止**、需要你提前确认进度的任务：",
    },
    "模式2（再次提醒）": {
        "title": "你有任务需要在今天内确认进度",
        "summary": "以下是在**今天（{date}）截止**、需要你确认当天是否能提交初稿的任务：",
    },
    "模式3（最终提醒）": {
        "title": "你有任务初稿时间尚未填写",
        "summary": "以下是在**今天（{date}）截止**但尚未填写「能够给到初稿的时间」的任务，请开发判断是否继续等待或更换设计承接：",
    },
}

FOOTER_TEXT = "来源：[设计跟进表](https://qcn07e5a5sag.feishu.cn/wiki/OTc3w2RkziwncEkdzAccycpqnZg)"
HEADER_COLOR = "indigo"

TABLE_COLUMNS = ["产品名", "跟进负责人", "要求结束时间", "进度", "负责人（开发）", "能够给到初稿的时间"]
COL_WEIGHTS = [2, 1, 1, 1, 1, 1]


def _build_table(items: list) -> dict:
    """构建飞书原生 table 组件"""
    columns = []
    for i, col in enumerate(TABLE_COLUMNS):
        columns.append({
            "name": f"c{i}",
            "display_name": col,
            "data_type": "text",
        })

    rows = []
    for t in items:
        rows.append({
            "c0": t.get("产品名", "-"),
            "c1": t.get("跟进负责人", "-"),
            "c2": str(t.get("要求结束时间", "-")),
            "c3": t.get("进度", "-"),
            "c4": t.get("负责人（开发）", "-"),
            "c5": t.get("能够给到初稿的时间", "-") or "（空）",
        })

    return {
        "tag": "table",
        "page_size": 10,
        "header_style": {
            "background_style": "grey",
            "bold": True,
        },
        "columns": columns,
        "rows": rows,
    }


def build_card(mode_key: str, tasks_by_progress: dict, today: date) -> tuple:
    config = MODE_CONFIG.get(mode_key, {})
    all_tasks = []
    for p in ("未开始", "进行中"):
        all_tasks.extend(tasks_by_progress.get(p, []))
    if not all_tasks:
        return None, None, set()

    # 收集需要更新最后提醒时间的任务 key
    update_keys = set()
    for t in all_tasks:
        key = (t.get("产品名", "").strip(), str(t.get("要求结束时间", "")).strip())
        update_keys.add(key)

    elements = []
    elements.append({
        "tag": "div",
        "text": {"tag": "lark_md", "content": config["summary"].format(date=today.isoformat())},
    })
    elements.append({"tag": "hr"})
    elements.append(_build_table(all_tasks))

    return config["title"], elements, update_keys


# ============================================================
# 任务筛选
# ============================================================

def _flatten_tasks(result: dict, mode_key: str, person_name: str) -> dict:
    by_progress = {"未开始": [], "进行中": []}
    for role in ("跟进负责人", "负责人（开发）"):
        persons = result.get(role, {})
        person_data = persons.get(person_name)
        if not person_data:
            continue
        mode_data = person_data.get(mode_key, {})
        for p in ("未开始", "进行中"):
            by_progress[p].extend(mode_data.get(p, []))
    seen = set()
    for p in ("未开始", "进行中"):
        deduped = []
        for t in by_progress[p]:
            key = (t.get("产品名", ""), t.get("要求结束时间", ""))
            if key not in seen:
                seen.add(key)
                deduped.append(t)
        by_progress[p] = deduped
    return by_progress


# ============================================================
# 发送核心
# ============================================================

VALID_MODES = ["模式1（首次提醒）", "模式2（再次提醒）", "模式3（最终提醒）"]
MODE_SHORTCUT = {"1": "模式1（首次提醒）", "2": "模式2（再次提醒）", "3": "模式3（最终提醒）"}


def resolve_modes(mode_arg: str = None) -> list[str]:
    if not mode_arg:
        return VALID_MODES
    selected = []
    for part in mode_arg.split(","):
        part = part.strip()
        if part in MODE_SHORTCUT:
            selected.append(MODE_SHORTCUT[part])
        elif part in VALID_MODES:
            selected.append(part)
    return selected if selected else VALID_MODES


def send_all_reminders(result_path=None, mode_arg=None, target_users=None,
                       bot_name="定时任务触发", dry_run=False):
    result = load_analysis(result_path)
    today = date.today()
    modes = resolve_modes(mode_arg)
    label = "[DRY RUN]" if dry_run else ""
    print(f"{label} 设计任务提醒发送")
    print(f"日期: {today.isoformat()} 模式: {[m for m in modes]} 机器人: {bot_name}")
    print(f"目标: {'全部' if not target_users else target_users}\n")

    all_persons = set()
    for role in ("跟进负责人", "负责人（开发）"):
        all_persons.update(result.get(role, {}).keys())
    if target_users:
        all_persons = [p for p in all_persons if p in target_users]

    stats = {"成功": 0, "跳过": 0, "失败": 0}
    all_updated_keys: set[tuple] = set()

    for person_name in sorted(all_persons):
        open_id = find_user_open_id(person_name)
        if not open_id:
            print(f"  [WARN] 未找到 {person_name} 的 open_id，跳过")
            stats["跳过"] += 1
            continue

        has_task = False
        for mode_key in modes:
            tasks = _flatten_tasks(result, mode_key, person_name)
            if not any(tasks[p] for p in ("未开始", "进行中")):
                continue

            has_task = True
            title, elements, update_keys = build_card(mode_key, tasks, today)

            if dry_run:
                print(f"\n  [DRY RUN] 发送给: {person_name} ({mode_key})")
                print(f"  涉及 {len(update_keys)} 条记录")
                stats["成功"] += 1
                continue

            bot = get_bot(bot_name)
            success, msg = send_card(
                chat_id=open_id,
                header_title=title,
                elements=elements,
                footer_text=FOOTER_TEXT,
                header_color=HEADER_COLOR,
                app_id=bot["app_id"],
                app_secret=bot["app_secret"],
            )

            if success:
                print(f"  [OK] 已发送给 {person_name} ({mode_key}) → msg_id: {msg}")
                all_updated_keys.update(update_keys)
                stats["成功"] += 1
            else:
                print(f"  [ERR] 发送给 {person_name} 失败: {msg}")
                stats["失败"] += 1

        if not has_task:
            print(f"  [SKIP] {person_name} — 无相关任务")
            stats["跳过"] += 1

    # 发送完成后统一更新多维表格
    if not dry_run and all_updated_keys:
        bot = get_bot(bot_name)
        print(f"\n{'=' * 60}")
        print(f"更新最后提醒时间（共 {len(all_updated_keys)} 条记录）...")
        update_last_remind_time(all_updated_keys, app_id=bot["app_id"], app_secret=bot["app_secret"])

    print(f"\n{'=' * 60}")
    print(f"发送完成: 成功={stats['成功']}, 跳过={stats['跳过']}, 失败={stats['失败']}")


# ============================================================
# 预览
# ============================================================

def preview(user_name=None, mode_arg=None):
    result = load_analysis()
    today = date.today()
    modes = resolve_modes(mode_arg)

    if user_name:
        all_persons = [u.strip() for u in user_name.split(",")]
    else:
        all_persons = set()
        for role in ("跟进负责人", "负责人（开发）"):
            all_persons.update(result.get(role, {}).keys())
        all_persons = sorted(all_persons)

    for person_name in all_persons:
        has_task = False
        for mode_key in modes:
            tasks = _flatten_tasks(result, mode_key, person_name)
            if any(tasks[p] for p in ("未开始", "进行中")):
                has_task = True
                title, elements, update_keys = build_card(mode_key, tasks, today)
                print(f"\n{'=' * 60}")
                print(f"[DRY RUN] 发送给: {person_name} ({mode_key})")
                print(f"  涉及 {len(update_keys)} 条记录，将更新最后提醒时间")
                print(f"  卡片标题: {title}")
                print(f"  元素数: {len(elements)}")
                print(f"  脚注: {FOOTER_TEXT}")
                print(f"{'=' * 60}")
        if not has_task:
            print(f"\n[SKIP] {person_name} — 无相关任务")


# ============================================================
# CLI
# ============================================================

def main():
    import argparse
    parser = argparse.ArgumentParser(description="设计任务私聊提醒")
    parser.add_argument("--mode", "-m", help="模式: 1/2/3，逗号分隔")
    parser.add_argument("--user", "-u", help="指定用户姓名，逗号分隔")
    parser.add_argument("--bot", "-b", default="定时任务触发", help="机器人名称")
    parser.add_argument("--preview", "-p", action="store_true")
    parser.add_argument("--file", "-f", help="分析结果 JSON 路径")
    args = parser.parse_args()

    if args.preview:
        preview(user_name=args.user, mode_arg=args.mode)
        return

    target_users = [u.strip() for u in args.user.split(",")] if args.user else None
    send_all_reminders(result_path=args.file, mode_arg=args.mode,
                       target_users=target_users, bot_name=args.bot)


if __name__ == "__main__":
    main()
