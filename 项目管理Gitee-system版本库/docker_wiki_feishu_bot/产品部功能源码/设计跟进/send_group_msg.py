"""
飞书群消息发送工具

作用：
  分析结果 → 按模式生成表格 → 发到指定群聊

用法：
  python send_group_msg.py                                    # 发全部3种模式到默认群
  python send_group_msg.py --mode 1                           # 只发模式1
  python send_group_msg.py --chat "测试"                      # 指定群名称
  python send_group_msg.py --chat "oc_f5..." --preview        # 预览不发送

依赖：
  pip install requests python-dotenv
"""
import json
import os
import re
import sys
from datetime import date

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "API功能代码参考"))
from feishu_api_bot import send_card

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
SETTINGS_PATH = os.path.join(SCRIPT_DIR, "settings.json")
FOOTER_TEXT = "来源：[设计跟进表](https://qcn07e5a5sag.feishu.cn/wiki/OTc3w2RkziwncEkdzAccycpqnZg)"
HEADER_COLOR = "indigo"


# ============================================================
# 加载配置
# ============================================================

def load_settings() -> dict:
    with open(SETTINGS_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def get_bot(name: str = "定时任务触发") -> dict:
    settings = load_settings()
    for bot in settings.get("bot_accounts", []):
        if bot.get("name") == name:
            return bot
    if bots := settings.get("bot_accounts", []):
        return bots[0]
    raise ValueError(f"未找到机器人: {name}")


def get_chat(name_or_id: str = "测试") -> str | None:
    settings = load_settings()
    for chat in settings.get("chats", []):
        if chat.get("name") == name_or_id or chat.get("chat_id") == name_or_id:
            return chat["chat_id"]
    if name_or_id.startswith("oc_"):
        return name_or_id
    return None


# ============================================================
# 分析结果加载
# ============================================================

def find_latest_analysis() -> str:
    pattern = re.compile(r"^分析结果_\d{8}\.json$")
    candidates = []
    for f in os.listdir(SCRIPT_DIR):
        if pattern.match(f):
            candidates.append((os.path.getmtime(os.path.join(SCRIPT_DIR, f)), f))
    if not candidates:
        raise FileNotFoundError("未找到分析结果文件")
    candidates.sort(reverse=True)
    return os.path.join(SCRIPT_DIR, candidates[0][1])


def load_analysis(path: str = None) -> dict:
    if not path:
        path = find_latest_analysis()
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


# ============================================================
# 卡片构建
# ============================================================

MODE_CONFIG = {
    "模式1（首次提醒）": {
        "title": "明天截止 · 需提前确认进度",
        "summary": "以下是**明天截止**、进度仍未开始/进行中的任务：",
    },
    "模式2（再次提醒）": {
        "title": "今天截止 · 需确认能否提交",
        "summary": "以下是在**今天截止**的任务：",
    },
    "模式3（最终提醒）": {
        "title": "今天截止 · 初稿时间未填写",
        "summary": "以下是在**今天截止**但尚未填写「能够给到初稿的时间」的任务：",
    },
}

TABLE_COLUMNS = ["产品名", "跟进负责人", "要求结束时间", "进度", "负责人（开发）", "能够给到初稿的时间"]


def build_card_table(tasks: list[dict]) -> dict:
    # 跟进负责人和负责人（开发）列使用 lark_md 以支持 @ 提及
    columns = [
        {"name": "c0", "display_name": "产品名", "data_type": "text"},
        {"name": "c1", "display_name": "跟进负责人", "data_type": "lark_md"},
        {"name": "c2", "display_name": "要求结束时间", "data_type": "text"},
        {"name": "c3", "display_name": "进度", "data_type": "text"},
        {"name": "c4", "display_name": "负责人（开发）", "data_type": "lark_md"},
        {"name": "c5", "display_name": "能够给到初稿的时间", "data_type": "text"},
    ]
    # 加载人员 open_id 映射
    settings = load_settings()
    user_map = {u["name"]: u["open_id"] for u in settings.get("users", []) if u.get("open_id")}

    def _at(name: str) -> str:
        """如果 name 有 open_id，返回 @ 语法，否则返回原名字"""
        name = name.strip()
        if name in user_map:
            return f'<at id={user_map[name]}></at>'
        return name

    rows = []
    for t in tasks:
        rows.append({
            "c0": t.get("产品名", "-"),
            "c1": _at(t.get("跟进负责人", "-")),
            "c2": str(t.get("要求结束时间", "-")),
            "c3": t.get("进度", "-"),
            "c4": _at(t.get("负责人（开发）", "-")),
            "c5": t.get("能够给到初稿的时间", "-") or "（空）",
        })
    return {"tag": "table", "page_size": 20, "header_style": {"background_style": "grey", "bold": True},
            "columns": columns, "rows": rows}


def build_card_elements(mode_key: str, result: dict, today: date) -> tuple:
    """从分析结果中提取该模式所有任务，生成卡片（表格内已含 @ 提及）"""
    config = MODE_CONFIG.get(mode_key)
    if not config:
        return None, None

    all_tasks = []
    seen = set()
    for role in ("跟进负责人", "负责人（开发）"):
        for person_data in result.get(role, {}).values():
            for progress in ("未开始", "进行中"):
                for task in person_data.get(mode_key, {}).get(progress, []):
                    key = (task.get("产品名", ""), task.get("要求结束时间", ""))
                    if key not in seen:
                        seen.add(key)
                        all_tasks.append(task)

    if not all_tasks:
        return None, None

    elements = [
        {"tag": "div", "text": {"tag": "lark_md", "content": config["summary"]}},
        {"tag": "hr"},
        build_card_table(all_tasks),
    ]
    return config["title"], elements


# ============================================================
# 发送
# ============================================================

def send_group_summary(chat_name: str = "测试", modes: list[str] = None,
                       bot_name: str = "定时任务触发", dry_run: bool = False, analysis_path: str = None):
    """发送群汇总消息（卡片 + @ 相关人员）"""
    result = load_analysis(analysis_path)
    today = date.today()

    if not modes:
        modes = ["模式1（首次提醒）", "模式2（再次提醒）", "模式3（最终提醒）"]

    chat_id = get_chat(chat_name)
    if not chat_id:
        print(f"[ERR] 未找到群: {chat_name}")
        return

    bot = get_bot(bot_name)
    label = "[DRY RUN]" if dry_run else ""

    for mode_key in modes:
        title, elements = build_card_elements(mode_key, result, today)
        if not elements:
            print(f"  [SKIP] {mode_key} — 无任务")
            continue

        if dry_run:
            print(f"\n{label} 发往群: {chat_name} ({chat_id})")
            print(f"  模式: {mode_key}")
            print(f"  卡片标题: {title}")
            print(f"  元素数: {len(elements)}")
            continue

        success, msg = send_card(
            chat_id=chat_id,
            header_title=title,
            elements=elements,
            footer_text=FOOTER_TEXT,
            header_color=HEADER_COLOR,
            app_id=bot["app_id"],
            app_secret=bot["app_secret"],
        )

        if success:
            print(f"  [OK] {mode_key} → msg_id: {msg}")
        else:
            print(f"  [ERR] {mode_key} 失败: {msg}")


# ============================================================
# CLI
# ============================================================

def main():
    import argparse
    parser = argparse.ArgumentParser(description="群发设计跟进提醒")
    parser.add_argument("--mode", "-m", help="模式: 1/2/3，逗号分隔，默认全部")
    parser.add_argument("--chat", "-c", default="测试", help="群名称或chat_id")
    parser.add_argument("--bot", "-b", default="定时任务触发", help="机器人名称")
    parser.add_argument("--preview", "-p", action="store_true", help="预览不发送")
    parser.add_argument("--file", "-f", help="分析结果 JSON 路径")
    args = parser.parse_args()

    modes = {
        "1": "模式1（首次提醒）",
        "2": "模式2（再次提醒）",
        "3": "模式3（最终提醒）",
    }
    selected_modes = None
    if args.mode:
        selected_modes = [modes[m] for m in args.mode.split(",") if m in modes]

    send_group_summary(
        chat_name=args.chat,
        modes=selected_modes,
        bot_name=args.bot,
        dry_run=args.preview,
        analysis_path=args.file,
    )


if __name__ == "__main__":
    main()
