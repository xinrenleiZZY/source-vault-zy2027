"""
设计任务定时调度器

每天在指定时间自动执行：
  09:00 — 拉取最新数据 → 模式2（再次提醒）：今天截止，确认能否提交
  16:00 — 拉取最新数据 → 模式3（最终提醒）：今天截止，未填初稿时间
  17:00 — 拉取最新数据 → 模式1（首次提醒）：明天截止，提前确认

用法:
    python scheduler.py                     # 启动调度器（保持运行）
    python scheduler.py --test 09           # 立即测试 09:00 的任务
    python scheduler.py --test 16           # 立即测试 16:00 的任务
    python scheduler.py --test 17           # 立即测试 17:00 的任务

依赖:
    pip install schedule
"""

import os
import subprocess
import sys
import time
from datetime import datetime

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))

# ============================================================
# 任务定义
# ============================================================

SCHEDULE = [
    {"time": "09:00", "mode": "2", "name": "模式2（再次提醒）— 今天截止确认"},
    {"time": "16:00", "mode": "3", "name": "模式3（最终提醒）— 初稿为空"},
    {"time": "17:00", "mode": "1", "name": "模式1（首次提醒）— 明天截止"},
]


def log(msg: str):
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    print(f"[{ts}] {msg}")
    log_path = os.path.join(SCRIPT_DIR, "scheduler.log")
    try:
        with open(log_path, "a", encoding="utf-8") as f:
            f.write(f"[{ts}] {msg}\n")
    except Exception:
        pass


def _run(script: str, *args) -> subprocess.CompletedProcess:
    """执行脚本，自动处理编码"""
    cmd = [sys.executable, os.path.join(SCRIPT_DIR, script)] + list(args)
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    return subprocess.run(cmd, capture_output=True, text=True, cwd=SCRIPT_DIR, env=env, encoding="utf-8")


def run_pipeline(mode: str, task_name: str):
    """执行完整流水线：拉取数据 → 分析 → 发送"""
    log(f"▶ 开始执行: {task_name}")

    # Step 1: 拉取最新数据
    log("  [1/3] 拉取最新数据...")
    r = _run("dump_bitable.py")
    if r.returncode != 0:
        log(f"  [ERR] 拉取数据失败: {r.stderr or r.stdout}")
        return
    for line in r.stdout.strip().split("\n"):
        if "[OK]" in line or "已保存" in line:
            log(f"    {line.strip()}")

    # Step 2: 分析数据
    log("  [2/3] 分析数据...")
    r = _run("analyze_tasks.py")
    if r.returncode != 0:
        log(f"  [ERR] 分析数据失败: {r.stderr or r.stdout}")
        return
    for line in r.stdout.strip().split("\n"):
        if "[OK]" in line or "已保存" in line:
            log(f"    {line.strip()}")

    # Step 3: 发送提醒
    log(f"  [3/3] 发送 {task_name}...")
    r = _run("reminder_sender.py", "--mode", mode)
    if r.returncode != 0:
        log(f"  [ERR] 发送失败: {r.stderr or r.stdout}")
        return
    for line in r.stdout.strip().split("\n"):
        if any(kw in line for kw in ("[OK]", "[ERR]", "发送完成", "更新最后", "已更新")):
            log(f"    {line.strip()}")

    log(f"  ✅ 完成: {task_name}")


def run_task_for_hour(hour: int):
    for task in SCHEDULE:
        if int(task["time"].split(":")[0]) == hour:
            run_pipeline(task["mode"], task["name"])
            return
    log(f"  [SKIP] 没有 {hour:02d}:00 的任务")


# ============================================================
# 调度器
# ============================================================

def start_scheduler():
    log("=" * 60)
    log("设计任务定时调度器启动")
    log("定时计划:")
    for t in SCHEDULE:
        log(f"  {t['time']} → {t['name']}")
    log("=" * 60)

    try:
        import schedule
    except ImportError:
        log("[ERR] 请先安装: pip install schedule")
        sys.exit(1)

    for t in SCHEDULE:
        schedule.every().day.at(t["time"]).do(
            lambda m=t["mode"], n=t["name"]: run_pipeline(m, n)
        )
        log(f"  [OK] 已注册: 每天 {t['time']} → {t['name']}")

    log("\n调度器运行中... (按 Ctrl+C 停止)\n")
    log(f"当前时间: {datetime.now().strftime('%H:%M')}，等待定时触发...")

    try:
        while True:
            schedule.run_pending()
            time.sleep(30)
    except KeyboardInterrupt:
        log("\n调度器已手动停止")


# ============================================================
# CLI
# ============================================================

def main():
    if len(sys.argv) > 2 and sys.argv[1] == "--test":
        hour = int(sys.argv[2])
        log(f"🧪 测试模式: 执行 {hour:02d}:00 的任务")
        run_task_for_hour(hour)
        log("🧪 测试完成")
    else:
        start_scheduler()


if __name__ == "__main__":
    main()
