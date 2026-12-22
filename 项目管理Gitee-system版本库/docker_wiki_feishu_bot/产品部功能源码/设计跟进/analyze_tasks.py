"""
设计跟进表分析脚本 — 按人按模式分类提醒任务

读取 JSON:  设计跟进表_YYYYMMDD.json（自动找最新）
输出结果:  终端打印 + 可选保存到 JSON

两种主体维度:
  - 跟进负责人
  - 负责人（开发）

三种模式:
  模式1（首次提醒）: 进度 未开始/进行中，要求结束时间 == 明天
  模式2（再次提醒）: 进度 未开始/进行中，要求结束时间 == 今天
  模式3（最终提醒）: 进度 未开始/进行中，要求结束时间 == 今天，且初稿时间为空

用法:
    python analyze_tasks.py                    # 自动找最新 JSON
    python analyze_tasks.py 设计跟进表_20260707.json  # 指定文件
"""

import json
import os
import re
import sys
from collections import defaultdict
from datetime import date, datetime, timedelta

# ============================================================
# 配置
# ============================================================
TARGET_PROGRESS = {"未开始", "进行中"}  # 要筛选的进度状态


# ============================================================
# JSON 文件查找
# ============================================================

def find_latest_json() -> str:
    """在脚本同目录下找最新的「设计跟进表_YYYYMMDD.json」文件"""
    script_dir = os.path.dirname(os.path.abspath(__file__))
    pattern = re.compile(r"^设计跟进表_\d{8}\.json$")
    candidates = []
    for f in os.listdir(script_dir):
        if pattern.match(f):
            path = os.path.join(script_dir, f)
            candidates.append((os.path.getmtime(path), path))
    if not candidates:
        raise FileNotFoundError(
            "未找到「设计跟进表_YYYYMMDD.json」文件，请先运行 dump_bitable.py"
        )
    candidates.sort(reverse=True)
    return candidates[0][1]


# ============================================================
# 日期解析
# ============================================================

def parse_date(val) -> date | None:
    """解析日期值，支持 YYYY-MM-DD / 时间戳 / 空值"""
    if not val:
        return None
    if isinstance(val, (int, float)):
        # 毫秒时间戳
        ts = int(val)
        if 1_000_000_000_000 <= ts <= 9_999_999_999_999:
            return datetime.fromtimestamp(ts / 1000).date()
        if 10_000_000_000 <= ts <= 99_999_999_999:
            return datetime.fromtimestamp(ts).date()
    s = str(val).strip().split("--")[0].split(" ")[0]
    for fmt in ("%Y-%m-%d", "%Y.%m.%d", "%Y/%m/%d"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None


# ============================================================
# 任务筛选（三种模式）
# ============================================================

def mode1(task: dict, today: date) -> bool:
    """模式1 — 首次提醒：进度 未开始/进行中，要求结束时间 == 明天"""
    end_date = parse_date(task.get("要求结束时间"))
    return end_date == today + timedelta(days=1) if end_date else False


def mode2(task: dict, today: date) -> bool:
    """模式2 — 再次提醒：进度 未开始/进行中，要求结束时间 == 今天"""
    end_date = parse_date(task.get("要求结束时间"))
    return end_date == today if end_date else False


def mode3(task: dict, today: date) -> bool:
    """模式3 — 最终提醒：进度 未开始/进行中，要求结束时间 == 今天 且 初稿时间为空"""
    end_date = parse_date(task.get("要求结束时间"))
    if end_date is None or end_date != today:
        return False
    draft = (task.get("能够给到初稿的时间") or "").strip()
    return draft == ""


# ============================================================
# 核心统计
# ============================================================

def simplify_field(val) -> str:
    """将复杂字段值简化为可读字符串"""
    if val is None:
        return ""
    if isinstance(val, str):
        # 尝试解析 JSON 字符串（dump_bitable 会把数组存为 JSON 字符串）
        if val.startswith(("[", "{")):
            try:
                parsed = json.loads(val)
                return simplify_field(parsed)
            except (json.JSONDecodeError, TypeError):
                pass
        return val
    if isinstance(val, bool):
        return str(val)
    if isinstance(val, (int, float)):
        # 时间戳转日期
        ts = int(val)
        if 1_000_000_000_000 <= ts <= 9_999_999_999_999:
            return datetime.fromtimestamp(ts / 1000).strftime("%Y-%m-%d")
        if 10_000_000_000 <= ts <= 99_999_999_999:
            return datetime.fromtimestamp(ts).strftime("%Y-%m-%d")
        return str(val)
    if isinstance(val, list):
        parts = []
        for item in val:
            if isinstance(item, dict):
                # 用户对象
                if "name" in item:
                    parts.append(item["name"])
                # 富文本块
                elif "text" in item:
                    parts.append(item["text"])
                else:
                    parts.append(str(item))
            elif isinstance(item, list):
                # 嵌套列表，递归处理
                sub = simplify_field(item)
                if sub:
                    parts.append(sub)
            else:
                parts.append(str(item))
        return ", ".join(p for p in parts if p and p.strip())
    if isinstance(val, dict):
        if "text" in val:
            return val["text"]
        return json.dumps(val, ensure_ascii=False)
    return str(val)


def extract_fields(task: dict) -> dict:
    """提取任务关键字段用于输出（自动简化复杂类型）"""
    return {
        "产品名": simplify_field(task.get("产品名")),
        "跟进负责人": simplify_field(task.get("跟进负责人")),
        "负责人（开发）": simplify_field(task.get("负责人（开发）")),
        "进度": simplify_field(task.get("进度")),
        "要求结束时间": simplify_field(task.get("要求结束时间")),
        "能够给到初稿的时间": simplify_field(task.get("能够给到初稿的时间")),
    }


def get_persons(task: dict) -> list[tuple[str, str]]:
    """提取任务中的责任人，返回 [(角色, 姓名), ...]"""
    persons = []
    follower = simplify_field(task.get("跟进负责人"))
    if follower:
        persons.append(("跟进负责人", follower))
    developer = simplify_field(task.get("负责人（开发）"))
    if developer:
        persons.append(("负责人（开发）", developer))
    return persons


def analyze(records: list[dict], today: date | None = None) -> dict:
    """
    按两种主体、三种模式、两种进度分类统计任务

    返回结构:
    {
        "统计日期": "2026-07-01",
        "总记录数": 81,
        "活跃任务数": 11,
        "跟进负责人": {
            "张三": {
                "模式1（首次提醒）": {
                    "未开始": [task1, task2],
                    "进行中": [task3]
                },
                "模式2（再次提醒）": {...},
                "模式3（最终提醒）": {...}
            },
            ...
        },
        "负责人（开发）": {
            "李四": { ... }
        }
    }
    """
    if today is None:
        today = date.today()

    # 只保留活跃任务（未开始 / 进行中）
    active_tasks = []
    for t in records:
        p = simplify_field(t.get("进度"))
        if p in TARGET_PROGRESS:
            t["_进度"] = p
            active_tasks.append(t)

    # 预计算各模式标记
    m1_flag = {id(t): mode1(t, today) for t in active_tasks}
    m2_flag = {id(t): mode2(t, today) for t in active_tasks}
    m3_flag = {id(t): mode3(t, today) for t in active_tasks}

    # 按角色 → 姓名 → 模式 → 进度 聚合
    result = {
        "统计日期": today.isoformat(),
        "总记录数": len(records),
        "活跃任务数": len(active_tasks),
        "跟进负责人": defaultdict(lambda: {
            "模式1（首次提醒）": {"未开始": [], "进行中": []},
            "模式2（再次提醒）": {"未开始": [], "进行中": []},
            "模式3（最终提醒）": {"未开始": [], "进行中": []},
            "活跃任务总数": 0,
        }),
        "负责人（开发）": defaultdict(lambda: {
            "模式1（首次提醒）": {"未开始": [], "进行中": []},
            "模式2（再次提醒）": {"未开始": [], "进行中": []},
            "模式3（最终提醒）": {"未开始": [], "进行中": []},
            "活跃任务总数": 0,
        }),
    }

    for task in active_tasks:
        tid = id(task)
        progress = task["_进度"]  # 已缓存的简进步度值
        progress_key = progress  # "未开始" 或 "进行中"

        for role, name in get_persons(task):
            person = result[role][name]
            person["活跃任务总数"] += 1

            # 提取关键字段
            fields = extract_fields(task)

            if m1_flag[tid]:
                person["模式1（首次提醒）"][progress_key].append(fields)
            if m2_flag[tid]:
                person["模式2（再次提醒）"][progress_key].append(fields)
            if m3_flag[tid]:
                person["模式3（最终提醒）"][progress_key].append(fields)

    # 转回普通 dict（方便输出）
    for role in ("跟进负责人", "负责人（开发）"):
        result[role] = dict(sorted(result[role].items()))

    return result


# ============================================================
# 格式化输出
# ============================================================

MODE_NAMES = [
    ("模式1（首次提醒）", "要求结束时间 == 明天"),
    ("模式2（再次提醒）", "要求结束时间 == 今天"),
    ("模式3（最终提醒）", "要求结束时间 == 今天 且 初稿为空"),
]


def print_result(result: dict):
    """打印分析结果"""
    print(f"\n{'=' * 70}")
    print("设计跟进表 — 提醒任务分析")
    print(f"日期: {result['统计日期']}")
    print(f"总记录: {result['总记录数']} 条  |  活跃任务: {result['活跃任务数']} 条")
    print(f"{'=' * 70}")

    for role in ("跟进负责人", "负责人（开发）"):
        persons = result.get(role, {})
        if not persons:
            continue

        print(f"\n{'=' * 70}")
        print(f"► {role}（共 {len(persons)} 人）")
        print(f"{'=' * 70}")

        for name, data in persons.items():
            print(f"\n  【{name}】活跃任务: {data['活跃任务总数']}")

            for mode_key, mode_desc in MODE_NAMES:
                mode_data = data.get(mode_key, {})
                total = sum(len(v) for v in mode_data.values())
                if total == 0:
                    continue

                print(f"\n    {mode_key}（{mode_desc}）: {total} 条")

                for progress in ("未开始", "进行中"):
                    tasks = mode_data.get(progress, [])
                    if not tasks:
                        continue
                    print(f"      ─ {progress}（{len(tasks)} 条）:")
                    for t in tasks:
                        name_val = t.get("产品名", "-")
                        end_val = t.get("要求结束时间", "-")
                        draft_val = t.get("能够给到初稿的时间", "") or "（空）"
                        print(f"        [{name_val}] 截止:{end_val}  初稿:{draft_val}")


# ============================================================
# 主入口
# ============================================================

def main():
    # 确定 JSON 文件路径
    if len(sys.argv) > 1:
        json_path = sys.argv[1]
    else:
        json_path = find_latest_json()

    if not os.path.exists(json_path):
        print(f"[ERROR] 文件不存在: {json_path}")
        sys.exit(1)

    print(f"读取数据: {json_path}")

    with open(json_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    records = data.get("records", [])
    print(f"记录数: {len(records)}")

    # 分析
    today = date.today()
    result = analyze(records, today)

    # 打印
    print_result(result)

    # 保存分析结果
    output = os.path.join(
        os.path.dirname(os.path.abspath(__file__)),
        f"分析结果_{today.strftime('%Y%m%d')}.json",
    )
    with open(output, "w", encoding="utf-8") as f:
        # 先清理数据结构（转 dict 去掉 defaultdict）
        clean = {
            "统计日期": result["统计日期"],
            "总记录数": result["总记录数"],
            "活跃任务数": result["活跃任务数"],
            "跟进负责人": result["跟进负责人"],
            "负责人（开发）": result["负责人（开发）"],
        }
        json.dump(clean, f, ensure_ascii=False, indent=2)

    print(f"\n[OK] 分析结果已保存到: {output}")


if __name__ == "__main__":
    main()
