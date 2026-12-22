"""正例：批量任务可重入 + 断点续跑 + dry-run + 可取消 + 进度（CR-8 / CR-9 / CR-12）。
"""
from __future__ import annotations

import logging
import signal
from dataclasses import dataclass, field
from pathlib import Path

logger = logging.getLogger(__name__)


@dataclass
class RunState:
    """运行状态：支持优雅退出与断点续跑。"""

    run_id: str
    completed: set[str] = field(default_factory=set)
    stopped: bool = False

    def request_stop(self, *_args: object) -> None:
        """SIGINT/SIGTERM 处理：置位后主循环在安全点退出（不丢已完成结果）。"""
        logger.warning("收到停止信号，将在当前条目结束后退出 run_id=%s", self.run_id)
        self.stopped = True


def process(creator_ids: list[str], *, dry_run: bool, state: RunState) -> dict[str, object]:
    """按创建人批量处理：幂等（已完成的跳过）、可中断、可演练。"""
    total = len(creator_ids)
    written = 0
    for index, creator_id in enumerate(creator_ids, start=1):
        if state.stopped:
            logger.warning("已中断：完成 %s/%s", len(state.completed), total)
            break
        if creator_id in state.completed:            # 幂等：重跑跳过
            logger.info("[%s/%s] 跳过已完成 %s", index, total, creator_id)
            continue
        if dry_run:                                  # 演练：只读不写
            logger.info("[%s/%s] dry-run 校验通过 %s", index, total, creator_id)
            continue
        written += _do_work(creator_id, run_id=state.run_id)
        state.completed.add(creator_id)
        logger.info("[%s/%s] 完成 %s（累计写入 %s）", index, total, creator_id, written)
    return {
        "run_id": state.run_id,
        "total": total,
        "done": len(state.completed),
        "written": written,
        "dry_run": dry_run,
        "stopped": state.stopped,
    }


def _do_work(creator_id: str, *, run_id: str) -> int:
    """真实任务占位：产出必须带 run_id（可追溯）。"""
    logger.info("处理 %s run_id=%s", creator_id, run_id)
    return 1


def main(creator_ids: list[str], output: Path, *, dry_run: bool = False, run_id: str = "demo0001") -> dict:
    """入口：注册信号处理 + 恢复已完成集合（断点续跑）。"""
    state = RunState(run_id=run_id, completed=_load_completed(output))
    signal.signal(signal.SIGINT, state.request_stop)
    signal.signal(signal.SIGTERM, state.request_stop)
    return process(creator_ids, dry_run=dry_run, state=state)


def _load_completed(output: Path) -> set[str]:
    """从上次产出中恢复已完成条目（真实实现读 CSV/DB）。"""
    return set()
