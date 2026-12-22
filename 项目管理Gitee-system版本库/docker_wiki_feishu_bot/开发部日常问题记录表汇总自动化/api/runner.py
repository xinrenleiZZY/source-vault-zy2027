"""core 的唯一桥：用子进程调 `main.py`，把执行结果翻译成 `RunOutcome`。

为什么用子进程而不是 import：
- core 内部是顶层绝对导入（`from config import …`），进程内导入必须污染 `sys.path`；
- 子进程天然隔离——core 崩了不会拖垮 Web 服务；
- `main.py` 已经自带「结构化 JSON stdout + 语义化退出码（0/1/2）」，够用。

因此本模块只依赖 **CLI 契约 + 退出码**，与 core 的实现细节解耦。
"""

from __future__ import annotations

import json
import logging
import os
import subprocess
import time
from enum import IntEnum
from typing import Any

from . import paths
from .contracts import (
    ErrorCode,
    RunOutcome,
    RunParams,
    build_run_id,
    truncate,
)

logger = logging.getLogger("kfw.runner")

FAIL_PREFIXES: tuple[str, ...] = ("[业务失败]", "[鉴权/配置失败]", "[配置错误]")
"""core 往 stderr 写失败原因时使用的前缀。"""


class RunnerExit(IntEnum):
    """runner 自行定义的伪退出码（core 只会返回 0 / 1 / 2）。"""

    TIMEOUT = -1
    """子进程超时被终止。"""

    SPAWN_ERROR = -2
    """子进程没能起来（解释器/入口文件问题）。"""


_FAIL_HINTS: tuple[tuple[str, ErrorCode], ...] = (
    ("不在表头", ErrorCode.BAD_MODULE),
    ("表头缺列", ErrorCode.SUMMARY_STRUCTURE),
    ("汇总表里没有", ErrorCode.SUMMARY_LOCATE),
    ("人员类型", ErrorCode.BAD_ROLE),
)
"""业务失败的原因识别（best-effort：core 只回一句人话，这里按关键词归类）。

识别不出来就退化成 `CORE_FAILED`，**不影响正确性**——前端始终展示原始 message。
"""


def classify(*, exit_code: int, message: str, stderr: str) -> ErrorCode:
    """把 core 的执行结果归一成结果码。

    Args:
        exit_code: core 退出码（或 `RunnerExit` 伪码）。
        message: 结构化响应里的 message。
        stderr: core 的 stderr（用于区分配置错误与鉴权失败）。

    Returns:
        结果码。
    """
    if exit_code == RunnerExit.TIMEOUT:
        return ErrorCode.TIMEOUT
    if exit_code == RunnerExit.SPAWN_ERROR:
        return ErrorCode.INTERNAL
    if exit_code == 0:
        return ErrorCode.SUCCESS
    if exit_code == 2:
        return ErrorCode.FEISHU_AUTH if "鉴权" in stderr else ErrorCode.CONFIG_MISSING
    for hint, code in _FAIL_HINTS:
        if hint in message:
            return code
    return ErrorCode.CORE_FAILED


def build_command(task: str, params: RunParams) -> list[str]:
    """拼出要执行的命令行。

    Args:
        task: 子命令名。
        params: 运行入参。

    Returns:
        命令行参数列表。
    """
    command = [paths.python_executable(), str(paths.CORE_ENTRY), task]
    if params.date:
        command += ["--date", params.date]
    if params.refresh_roster:
        command += ["--refresh-roster"]
    return command


def parse_stdout(text: str) -> dict[str, Any] | None:
    """从 stdout 里取出结构化响应（`main.py` 用最后一行打 JSON）。

    Args:
        text: 子进程 stdout。

    Returns:
        解析出的字典；找不到返回 None。
    """
    for line in reversed((text or "").splitlines()):
        stripped = line.strip()
        if not stripped.startswith("{"):
            continue
        try:
            parsed = json.loads(stripped)
        except json.JSONDecodeError:
            continue
        if isinstance(parsed, dict) and "status" in parsed and "task" in parsed:
            return parsed
    return None


def _as_text(value: bytes | str | None) -> str:
    """把子进程输出片段转成文本。

    Args:
        value: bytes / str / None。

    Returns:
        文本（None 与无法解码的内容都退化成空串或替换字符）。
    """
    if value is None:
        return ""
    if isinstance(value, bytes):
        return value.decode("utf-8", "replace")
    return value


def _build_env(params: RunParams) -> dict[str, str]:
    """构造子进程环境：`.env` 优先、强制 UTF-8，并按需覆盖 DRY_RUN。

    Args:
        params: 运行入参。

    Returns:
        环境变量字典。
    """
    env = dict(os.environ)
    # 容器 Compose 也会注入 RUN_DRY_RUN 等变量。配置中心保存的是 `.env`，
    # 因此这里让文件值覆盖继承环境，确保修改在下一次任务运行立即生效。
    env.update(paths.read_core_env())
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    if params.dry_run is not None:
        # pydantic-settings 里「环境变量」优先级高于 `.env`，所以这一行就能覆盖 core 的开关，
        # 不需要改 core 一行代码。
        env["RUN_DRY_RUN"] = "true" if params.dry_run else "false"
    return env


def _failure_line(stderr: str) -> str:
    """从 stderr 里取 core **明确标注**的失败原因。

    只认带前缀的行（`FAIL_PREFIXES`）。不能直接取最后一行 ——
    core 的普通日志也走 stderr（`StreamHandler(sys.stderr)`），
    否则会把 `16:04:48 INFO 已提醒 15 人…` 这种日志当成结果塞进 message。

    Args:
        stderr: 子进程 stderr。

    Returns:
        失败原因（去掉前缀）；没有带前缀的行时返回空串。
    """
    for line in reversed([item.strip() for item in (stderr or "").splitlines() if item.strip()]):
        if any(line.startswith(prefix) for prefix in FAIL_PREFIXES):
            return line.split("]", 1)[-1].strip()
    return ""


def _status_of(result: dict[str, Any] | None, exit_code: int) -> str:
    """归一运行状态。

    Args:
        result: 解析出的结构化响应。
        exit_code: 退出码。

    Returns:
        `success` / `skipped` / `failed`。
    """
    status = (result or {}).get("status")
    if status in ("success", "skipped", "failed"):
        return str(status)
    return "success" if exit_code == 0 else "failed"


def run(
    task: str,
    params: RunParams,
    *,
    trigger: str = "manual",
    run_id: str | None = None,
) -> RunOutcome:
    """执行一次 core 任务。

    Args:
        task: 子命令名。
        params: 运行入参。
        trigger: 触发来源（`manual` / `schedule`，只影响日志）。
        run_id: 指定运行号（异步提交时先占号），默认自动生成。

    Returns:
        执行结果（含退出码、结构化结果、stdout/stderr 截断）。
    """
    record_id = run_id or build_run_id(task)
    command = build_command(task, params)
    logger.info("[%s] 以 %s 触发：%s", record_id, trigger, " ".join(command))
    begin = time.perf_counter()

    try:
        completed = subprocess.run(
            command,
            cwd=str(paths.PROJECT_ROOT),
            env=_build_env(params),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=paths.run_timeout(),
            check=False,
        )
        exit_code = completed.returncode
        stdout = completed.stdout or ""
        stderr = completed.stderr or ""
    except subprocess.TimeoutExpired as exc:
        exit_code = int(RunnerExit.TIMEOUT)
        stdout = _as_text(exc.stdout)
        stderr = f"{_as_text(exc.stderr)}\n超时 {paths.run_timeout():.0f}s，已终止子进程"
        logger.error("[%s] core 执行超时", record_id)
    except OSError as exc:
        exit_code = int(RunnerExit.SPAWN_ERROR)
        stdout = ""
        stderr = f"无法启动子进程：{exc}"
        logger.error("[%s] 无法启动 core 子进程：%s", record_id, exc, exc_info=True)

    duration = round(time.perf_counter() - begin, 2)
    result = parse_stdout(stdout)
    message = str((result or {}).get("message") or "") or _failure_line(stderr)
    code = classify(exit_code=exit_code, message=message, stderr=stderr)
    status = _status_of(result, exit_code)
    if status == "failed" and code is ErrorCode.SUCCESS:
        code = classify(exit_code=1, message=message, stderr=stderr)
    logger.info(
        "[%s] 结束：exit=%s status=%s code=%s 耗时=%ss",
        record_id,
        exit_code,
        status,
        code.value,
        duration,
    )

    return RunOutcome(
        run_id=record_id,
        duration=duration,
        exit_code=exit_code,
        status=status,  # type: ignore[arg-type]
        code=code,
        message=message,
        result=result,
        stdout=truncate(stdout),
        stderr=truncate(stderr),
    )
