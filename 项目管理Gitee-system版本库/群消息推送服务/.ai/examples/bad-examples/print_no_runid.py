"""反例：print 日志 + 无 run_id + 无分级 + 无轮转（违反 CR-7 / N-1 / 能力 5）。

真实后果：
- print 无法被采集、分级、脱敏，生产上等于没有日志；
- 一次运行没有 run_id，出问题无法把日志与产出数据对上；
- 日志只往 stdout 打，在计划任务/服务里运行时会全部丢失；
- 日志文件无限增长（某项目 logs/ 按运行次数生成文件，无保留策略）。
"""
from __future__ import annotations

import time
from pathlib import Path


def run_batch(asins: list[str]) -> None:
    """❌ 脚本式日志：无时间戳、无级别、无 run_id、无脱敏。"""
    print("开始处理", len(asins), "个 ASIN")
    for asin in asins:
        try:
            print(asin, "->", process(asin))
        except Exception as exc:
            print("失败:", exc)
    print("全部完成")


def write_log_file(message: str) -> None:
    """❌ 手工拼文件：无轮转、无保留、无权限控制、崩溃即丢。"""
    path = Path("logs/run.log")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(f"{message}\n")


def process(asin: str) -> str:
    time.sleep(0.01)
    return "ok"


# 正确做法（见 good-examples/observability.py）：
# 1) 用 logging 并分级（DEBUG/INFO/WARNING/ERROR），失败必须 exc_info=True；
# 2) 每次运行生成 run_id，用 logging.Filter 注入每条日志；
# 3) 用 RotatingFileHandler / logrotate 做轮转与保留；
# 4) stdout 只保留机器可读结果（JSON），人类日志走 stderr；
# 5) 日志中的账号、token、密码一律脱敏。
