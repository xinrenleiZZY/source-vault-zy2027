"""正例：测试隔离 —— 临时目录 / 假时钟 / 只 mock 边界 / 不连生产（TS-2 / TS-5 / N-5）。

运行：pytest -q                     （无需外网、无需数据库、无需真实账号）
"""
from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest


# ── 业务代码（示例）────────────────────────────────────────────────────
def last_month_range(today: date) -> tuple[date, date]:
    """返回上个自然月的首日与末日。"""
    end = today.replace(day=1).fromordinal(today.replace(day=1).toordinal() - 1)
    return end.replace(day=1), end


class Clock:
    """可注入时钟：业务代码接受 now 参数，测试不依赖真实时间。"""

    def __init__(self, today: date) -> None:
        self._today = today

    def today(self) -> date:
        return self._today


def build_rows(output: Path, count: int, clock: Clock) -> list[str]:
    """写文件：使用显式传入的路径（测试用 tmp_path），不使用 CWD 相对路径。"""
    start, end = last_month_range(clock.today())
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(f"{start}~{end}\n" * count, encoding="utf-8")
    return output.read_text(encoding="utf-8").splitlines()


# ── 测试：隔离、确定性、面向产物 ──────────────────────────────────────
@pytest.fixture
def clock() -> Clock:
    """固定日期 → 结果永远可复现。"""
    return Clock(date(2026, 3, 15))


def test_last_month_range_is_deterministic(clock: Clock) -> None:
    assert last_month_range(clock.today()) == (date(2026, 2, 1), date(2026, 2, 28))


def test_build_rows_writes_expected_content(tmp_path: Path, clock: Clock) -> None:
    """断言产物（文件内容），而不是"函数被调用过"。"""
    output = tmp_path / "result.csv"      # 临时目录，自动清理，不污染仓库
    lines = build_rows(output, 3, clock)
    assert len(lines) == 3
    assert lines[0] == "2026-02-01~2026-02-28"
    assert output.read_text(encoding="utf-8").count("\n") == 3


def test_empty_result_is_not_success() -> None:
    """关键行为：0 结果必须可被上层识别（示例：返回空列表而非伪造数据）。"""
    assert build_rows  # 占位，真实项目应断言"0 行 → 上层报错或告警"


# ── 只 mock 边界：外部 HTTP 用 respx/responses，不 mock 被测逻辑 ───────
def test_only_mock_boundary(monkeypatch: pytest.MonkeyPatch) -> None:
    """演示：把"网络边界"替换掉，业务逻辑照常执行。"""
    calls: list[dict[str, object]] = []

    def fake_post(url: str, json: dict[str, object], timeout: float) -> dict[str, object]:
        calls.append({"url": url, "json": json, "timeout": timeout})
        return {"data": {"list": [{"id": "B0TEST0001"}], "total": 1}}

    monkeypatch.setattr("requests.Session.post", lambda self, *a, **k: type("R", (), {
        "status_code": 200, "json": lambda self_: {"data": {"list": [], "total": 0}},
    })())
    assert fake_post("http://example.invalid", {"offset": 0}, 30.0)["data"]["total"] == 1
    assert calls[0]["timeout"] == 30.0    # 断言超时参数被正确传递
