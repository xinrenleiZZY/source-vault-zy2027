"""runner 测试（脱网：子进程被完全替换，不碰 core、不碰网络）。"""

from __future__ import annotations

import json
import subprocess

import pytest
from api import runner
from api.contracts import ErrorCode, RunParams
from api.runner import RunnerExit, classify


class FakeSubprocess:
    """替换 `runner` 模块里的 `subprocess` 引用（不影响别的模块）。"""

    TimeoutExpired = subprocess.TimeoutExpired

    def __init__(
        self,
        *,
        returncode: int = 0,
        stdout: str = "",
        stderr: str = "",
        exc: BaseException | None = None,
    ) -> None:
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr
        self.exc = exc
        self.calls: list[dict] = []

    def run(self, command, **kwargs):  # noqa: ANN001, ANN003, ANN201
        """记录调用并按预设返回。"""
        self.calls.append({"command": list(command), "kwargs": kwargs})
        if self.exc is not None:
            raise self.exc
        return subprocess.CompletedProcess(command, self.returncode, self.stdout, self.stderr)


def payload(**overrides) -> str:  # noqa: ANN003, ANN201
    """构造 core 风格的结构化 stdout。"""
    body = {"status": "success", "task": "check", "target_date": "2026-10-16", "data": {}}
    body.update(overrides)
    return json.dumps(body, ensure_ascii=False)


def install(monkeypatch: pytest.MonkeyPatch, fake: FakeSubprocess) -> None:
    """把假 subprocess 装到 runner 上。"""
    monkeypatch.setattr(runner, "subprocess", fake)


# ────────────────────────── 纯函数 ──────────────────────────
def test_build_command_full() -> None:
    command = runner.build_command(
        "check", RunParams(date="2026-10-16", refresh_roster=True, dry_run=False)
    )
    assert command[:2] == [runner.paths.python_executable(), str(runner.paths.CORE_ENTRY)]
    assert command[-4:] == ["check", "--date", "2026-10-16", "--refresh-roster"]
    assert "--dry-run" not in command  # dry_run 只走环境变量


def test_build_command_minimal() -> None:
    command = runner.build_command("remind", RunParams())
    assert command[-1] == "remind"
    assert "--date" not in command
    assert "--refresh-roster" not in command


def test_parse_stdout_takes_last_json_line() -> None:
    text = f"INFO 开始\n{payload(task='remind')}\n"
    assert runner.parse_stdout(text)["task"] == "remind"


@pytest.mark.parametrize(
    "text",
    ["", "no json here", '{"a": 1}\n', '{"status": "success"}\n', "{bad json}\n"],
)
def test_parse_stdout_returns_none(text: str) -> None:
    assert runner.parse_stdout(text) is None


@pytest.mark.parametrize(
    ("exit_code", "message", "stderr", "expected"),
    [
        (0, "", "", ErrorCode.SUCCESS),
        (1, "源表第 210 行 许雪玲「检查ai」不在表头模块内", "", ErrorCode.BAD_MODULE),
        (1, "汇总表表头缺列：需要 …", "", ErrorCode.SUMMARY_STRUCTURE),
        (1, "汇总表里没有任何数据行", "", ErrorCode.SUMMARY_LOCATE),
        (1, "人员类型不在枚举内：实习生", "", ErrorCode.BAD_ROLE),
        (1, "写表失败", "", ErrorCode.CORE_FAILED),
        (2, "", "[鉴权/配置失败] token 失效", ErrorCode.FEISHU_AUTH),
        (2, "", "[配置错误] 缺少 FEISHU_APP_SECRET", ErrorCode.CONFIG_MISSING),
        (int(RunnerExit.TIMEOUT), "", "", ErrorCode.TIMEOUT),
        (int(RunnerExit.SPAWN_ERROR), "", "", ErrorCode.INTERNAL),
    ],
)
def test_classify(exit_code: int, message: str, stderr: str, expected: ErrorCode) -> None:
    assert classify(exit_code=exit_code, message=message, stderr=stderr) is expected


def test_build_env_overrides_dry_run(monkeypatch: pytest.MonkeyPatch) -> None:
    runner.paths.CORE_ENV_FILE.write_text(
        "RUN_DRY_RUN=true\nFEISHU_APP_ID=from-file\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("RUN_DRY_RUN", "false")
    monkeypatch.setenv("FEISHU_APP_ID", "from-process")
    assert runner._build_env(RunParams())["RUN_DRY_RUN"] == "true"  # noqa: SLF001
    assert runner._build_env(RunParams())["FEISHU_APP_ID"] == "from-file"  # noqa: SLF001
    assert runner._build_env(RunParams(dry_run=False))["RUN_DRY_RUN"] == "false"  # noqa: SLF001
    env = runner._build_env(RunParams())  # noqa: SLF001
    assert env["PYTHONIOENCODING"] == "utf-8"
    assert env["PYTHONUTF8"] == "1"


def test_failure_line_only_accepts_prefixed_lines() -> None:
    """回归：core 的普通日志也走 stderr，只有带前缀的行才算失败原因。"""
    mixed = "12:00:00 INFO 开始\n[业务失败] 写表失败\n12:00:01 INFO 结束\n"
    assert runner._failure_line(mixed) == "写表失败"  # noqa: SLF001
    assert runner._failure_line("16:04:48 INFO 已提醒 15 人：张三、李四\n") == ""  # noqa: SLF001
    assert runner._failure_line("") == ""  # noqa: SLF001
    assert runner._failure_line("[鉴权/配置失败] app_secret 无效\n") == "app_secret 无效"  # noqa: SLF001


# ────────────────────────── 端到端（假子进程） ──────────────────────────
def test_run_success(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = FakeSubprocess(stdout=payload() + "\n")
    install(monkeypatch, fake)
    outcome = runner.run("check", RunParams(date="2026-10-16"))
    assert outcome.status == "success"
    assert outcome.code is ErrorCode.SUCCESS
    assert outcome.exit_code == 0
    assert outcome.result["task"] == "check"
    assert fake.calls[0]["kwargs"]["encoding"] == "utf-8"
    assert fake.calls[0]["kwargs"]["cwd"] == str(runner.paths.PROJECT_ROOT)


def test_run_skipped(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = FakeSubprocess(stdout=payload(status="skipped", message="目标日为休息日（周日），静默跳过"))
    install(monkeypatch, fake)
    outcome = runner.run("check", RunParams())
    assert outcome.status == "skipped"
    assert outcome.code is ErrorCode.SUCCESS
    assert "休息日" in outcome.message


def test_run_business_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    stdout = payload(status="failed", message="问题模块值不在表头内：检查ai")
    fake = FakeSubprocess(returncode=1, stdout=stdout, stderr="[业务失败] 问题模块值不在表头内\n")
    install(monkeypatch, fake)
    outcome = runner.run("weekly", RunParams(date="2026-10-19"))
    assert outcome.status == "failed"
    assert outcome.code is ErrorCode.BAD_MODULE
    assert outcome.exit_code == 1


def test_run_config_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = FakeSubprocess(returncode=2, stdout="", stderr="[鉴权/配置失败] app_secret 无效\n")
    install(monkeypatch, fake)
    outcome = runner.run("remind", RunParams())
    assert outcome.status == "failed"
    assert outcome.code is ErrorCode.FEISHU_AUTH
    assert "app_secret 无效" in outcome.message


def test_run_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = FakeSubprocess(exc=subprocess.TimeoutExpired(cmd="x", timeout=1, output="部分输出"))
    install(monkeypatch, fake)
    outcome = runner.run("weekly", RunParams())
    assert outcome.exit_code == int(RunnerExit.TIMEOUT)
    assert outcome.code is ErrorCode.TIMEOUT
    assert outcome.status == "failed"
    assert "超时" in outcome.stderr


def test_run_spawn_error(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = FakeSubprocess(exc=FileNotFoundError("python 找不到"))
    install(monkeypatch, fake)
    outcome = runner.run("remind", RunParams())
    assert outcome.exit_code == int(RunnerExit.SPAWN_ERROR)
    assert outcome.code is ErrorCode.INTERNAL


def test_run_keeps_given_run_id(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = FakeSubprocess(stdout=payload())
    install(monkeypatch, fake)
    outcome = runner.run("check", RunParams(), trigger="schedule", run_id="20261016-173001-check-beef")
    assert outcome.run_id == "20261016-173001-check-beef"


def test_run_truncates_huge_output(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = FakeSubprocess(stdout=("x" * 20000) + "\n" + payload())
    install(monkeypatch, fake)
    outcome = runner.run("check", RunParams())
    assert "已截断" in outcome.stdout
    assert outcome.status == "success"


def test_plain_log_line_is_not_leaked_into_message(monkeypatch: pytest.MonkeyPatch) -> None:
    """回归实测问题：成功运行时 message 不能是 core 的日志行。"""
    fake = FakeSubprocess(stdout=payload(), stderr="16:04:48 INFO 已提醒 15 人：张三、李四\n")
    install(monkeypatch, fake)
    outcome = runner.run("check", RunParams())
    assert outcome.status == "success"
    assert outcome.message == ""
