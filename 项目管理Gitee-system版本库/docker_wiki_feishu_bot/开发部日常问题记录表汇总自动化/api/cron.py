"""cron 表达式的归一与校验（标准 cron 语义）。

⚠️ 这里解决一个**会致命的坑**：
APScheduler 的 `CronTrigger(day_of_week=1)` 按 **0 = 周一** 解释，
而标准 cron 是 **0 = 周日、1 = 周一**。直接 `from_crontab("0 8 * * 1")` 会算成**周二**，
导致周汇总因"非周一"被 core 静默跳过 —— 永远不执行。

所以本模块统一把周字段里的数字换成星期名（`mon`…`sun`）后再交给 APScheduler，
对外仍严格遵循**标准 cron** 语义。
"""

from __future__ import annotations

from apscheduler.triggers.cron import CronTrigger

TASK_TIMEZONE = "Asia/Shanghai"

_DOW_NAMES: tuple[str, ...] = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
_STD_DOW_TO_NAME: dict[int, str] = {index: _DOW_NAMES[(index + 6) % 7] for index in range(8)}
"""标准 cron 数字周字段 → 星期名。0/7 = sun，1 = mon … 6 = sat。"""


def _dow_token(token: str) -> str:
    """把周字段里的单个 token（数字或名字）归一成名字。

    Args:
        token: 形如 `1` / `6` / `mon` / `*`。

    Returns:
        星期名或原样。

    Raises:
        ValueError: 空 token，或数字超出标准 cron 的 0~7。
    """
    text = token.strip().lower()
    if not text:
        raise ValueError("cron 的周字段里出现了空的项（如 `1-` 或 `mon-`）")
    if text.isdigit():
        number = int(text)
        if number > 7:
            raise ValueError(f"cron 周字段超出范围（只能 0~7 或 mon..sun）：{token!r}")
        return _STD_DOW_TO_NAME[number]
    return text


def _normalize_dow(field: str) -> str:
    """归一整个周字段（支持 `,` 列表、`-` 区间、`/` 步长）。

    Args:
        field: 周字段文本，如 `1-6` / `1,3,5` / `*/2`。

    Returns:
        归一后的周字段。

    Raises:
        ValueError: 空 token、空步长。
    """
    groups: list[str] = []
    for raw in field.split(","):
        base, slash, step = raw.partition("/")
        if slash and not step.strip():
            raise ValueError(f"cron 的周字段步长为空：{raw!r}")
        if "-" in base:
            start, _, end = base.partition("-")
            base = f"{_dow_token(start)}-{_dow_token(end)}"
        else:
            base = _dow_token(base)
        groups.append(f"{base}/{step}" if slash else base)
    return ",".join(groups)


def normalize_cron(expr: str) -> str:
    """把标准 5 字段 cron 归一成 APScheduler 无歧义的形式。

    Args:
        expr: 形如 `0 8 * * 1`。

    Returns:
        形如 `0 8 * * mon`。

    Raises:
        ValueError: 字段数不对或周字段非法。
    """
    fields = (expr or "").split()
    if len(fields) != 5:
        raise ValueError(f"cron 必须是 5 字段（分 时 日 月 周），收到：{expr!r}")
    fields[4] = _normalize_dow(fields[4])
    return " ".join(fields)


def validate_cron(expr: str) -> str:
    """校验 5 字段 cron 表达式（按**标准 cron** 语义）。

    校验时用归一后的表达式，所以 `1` 就是周一，`0`/`7` 是周日。
    返回值保留调用方原文（便于页面回显），实际建 job 时再归一。

    Args:
        expr: 形如 `0 17 * * 1-6`。

    Returns:
        去空白后的原表达式。

    Raises:
        ValueError: 表达式非法。
    """
    text = (expr or "").strip()
    try:
        CronTrigger.from_crontab(normalize_cron(text), timezone=TASK_TIMEZONE)
    except (ValueError, KeyError) as exc:
        raise ValueError(f"cron 表达式非法：{text}（{exc}）") from exc
    return text


def cron_trigger(expr: str) -> CronTrigger:
    """按标准 cron 语义构造触发器。

    Args:
        expr: 形如 `0 8 * * 1`。

    Returns:
        APScheduler 触发器。
    """
    return CronTrigger.from_crontab(normalize_cron(expr), timezone=TASK_TIMEZONE)
