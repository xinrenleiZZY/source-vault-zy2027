"""4 个任务的元信息表（也是前端"动态渲染按钮"的数据源）。

单独成文件的原因：`api` 与 `scheduler` 都要用它，
塞进任何一边都会把那个文件推向 300 行上限。
"""

from __future__ import annotations

from .contracts import TaskMeta

TASK_META: tuple[TaskMeta, ...] = (
    TaskMeta(
        task="remind",
        title="提醒填写",
        description="在群里发一条提醒并 @全体成员；同时刷新群成员名单（当天唯一一次）。",
        date_semantics="目标日 = 当天；非填写日（周日）自动跳过。",
        default_cron="0 17 * * 1-6",
        dangerous=True,
    ),
    TaskMeta(
        task="check",
        title="检查填写",
        description="查当天填写情况，一条消息逐行 @ 有问题的人（未填 / 字段不全 / 日期写错）。",
        date_semantics="目标日 = 当天；非填写日（周日）自动跳过。",
        default_cron="30 17 * * 1-6",
        dangerous=True,
    ),
    TaskMeta(
        task="missing",
        title="未填通报",
        description="把前一天没填 / 没填全的人通报给接收人（只 @ 接收人，不打扰当事人）。",
        date_semantics="传的是【触发日】，脚本内部会再减 1 天得到目标日；目标日是休息日则跳过。",
        default_cron="0 0 * * *",
        dangerous=True,
    ),
    TaskMeta(
        task="weekly",
        title="周汇总",
        description="把上一个完整周（周一~周日、仅 H 列=是）按人员类型汇总写入「问题汇总表」，同周重复执行是覆盖。",
        date_semantics="必须是【周一】(传目标周之后的那个周一)；非周一直接跳过。",
        default_cron="0 8 * * 1",
        dangerous=True,
    ),
)


def meta_of(task: str) -> TaskMeta | None:
    """按任务名取元信息。

    Args:
        task: 子命令名。

    Returns:
        元信息；未知任务返回 None。
    """
    return next((item for item in TASK_META if item.task == task), None)


__all__ = ["TASK_META", "meta_of"]
