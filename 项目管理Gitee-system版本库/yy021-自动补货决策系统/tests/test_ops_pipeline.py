# -*- coding: utf-8 -*-
"""同步日志页两个「一键」流程的单元测试（基础数据刷新 / 全量分析并发送日报）

只测编排契约（不真的抓外部数据、不真的推飞书）：
  · 两个流程各自写一行 sync_logs（running → 终态），step 写进度；
  · 全量分析用 force=True（忽略等级频率）调用 run_due_calculation，并把日报结果写进 stats_json；
  · 计算失败/日报未推送都会如实反映到终态与 error_message，不会"绿灯假成功"。
"""

import asyncio
import json

import pytest

from app.services import ops_pipeline


class _FakeSession:
    """仅用于替换 async_session_factory：占位，真实读写由下面 fake_* 接管"""

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    def add(self, _row):
        return None

    async def commit(self):
        return None

    async def get(self, _model, _pk):
        return None


def test_full_analysis_calls_force_and_records_report(monkeypatch):
    """全量分析 = run_due_calculation(force=True) + 日报；终态/统计写进日志行"""
    calls: dict = {}
    log_rows: list[dict] = []

    async def fake_start(_sync_type, step):
        log_rows.append({"status": "running", "step": step})
        return 1

    async def fake_update(_row_id, **fields):
        log_rows[-1].update(fields)

    async def fake_run_due(*, force=False, progress=None):
        calls["force"] = force
        if progress is not None:
            progress.update({"total": 3, "done": 3, "percent": 100, "current_asin": "B0TEST"})
        return {"total": 3, "due": 3, "skipped": 0, "success": 3, "failed": 0,
                "immediate": 1, "observe": 1, "pause": 1, "errors": []}

    async def fake_report(*, with_image=True, levels=None):
        calls["report"] = {"with_image": with_image, "levels": levels}
        return {"sent": True, "image_sent": True, "total_asins": 3}

    import app.tasks.calculation_tasks as calc_tasks

    monkeypatch.setattr(calc_tasks, "run_due_calculation", fake_run_due)
    monkeypatch.setattr(ops_pipeline, "_start_log", fake_start)
    monkeypatch.setattr(ops_pipeline, "_update_log", fake_update)
    monkeypatch.setattr(ops_pipeline, "push_daily_report", fake_report)

    out = asyncio.run(ops_pipeline.run_full_analysis_and_report(with_report=True))

    assert calls["force"] is True                       # 全量 = 忽略等级频率
    assert calls["report"] == {"with_image": True, "levels": None}
    assert out["ok"] is True and out["report"]["sent"] is True

    row = log_rows[-1]
    assert row["status"] == "success"
    assert row["step"] == "完成"
    assert row["total"] == 3 and row["success"] == 3
    assert row["error"] is None
    payload = json.loads(json.dumps(row["stats"], default=str))
    assert payload["calc"]["immediate"] == 1 and payload["report"]["sent"] is True


def test_full_analysis_partial_when_some_products_fail(monkeypatch):
    """部分产品计算失败 → 终态 partial 且 error_message 带失败明细"""
    log_rows: list[dict] = []

    async def fake_start(_t, step):
        log_rows.append({"step": step})
        return 1

    async def fake_update(_row_id, **fields):
        log_rows[-1].update(fields)

    async def fake_run_due(*, force=False, progress=None):
        return {"total": 4, "due": 4, "success": 3, "failed": 1,
                "errors": [{"asin": "B0BAD", "error": "boom"}]}

    import app.tasks.calculation_tasks as calc_tasks

    monkeypatch.setattr(calc_tasks, "run_due_calculation", fake_run_due)
    monkeypatch.setattr(ops_pipeline, "_start_log", fake_start)
    monkeypatch.setattr(ops_pipeline, "_update_log", fake_update)
    monkeypatch.setattr(ops_pipeline, "push_daily_report",
                        lambda **kw: _async({"sent": False, "reason": "飞书通知未配置"}))

    out = asyncio.run(ops_pipeline.run_full_analysis_and_report(with_report=True))
    row = log_rows[-1]
    assert row["status"] == "partial"
    assert "计算失败 1 个" in row["error"]
    assert out["calc"]["failed"] == 1


def test_refresh_foundation_writes_success_row(monkeypatch):
    """基础数据刷新：成功后写 total/success 与 stats"""
    log_rows: list[dict] = []

    async def fake_start(_t, step):
        log_rows.append({"step": step})
        return 7

    async def fake_update(_row_id, **fields):
        log_rows[-1].update(fields)

    async def fake_refresh(_session):
        return {"total": 1637, "levels": {"S": 10}, "festivals": {}, "lifecycle_updated": 2}

    import app.services.foundation as foundation

    monkeypatch.setattr(foundation, "refresh_foundation", fake_refresh)
    monkeypatch.setattr(ops_pipeline, "_start_log", fake_start)
    monkeypatch.setattr(ops_pipeline, "_update_log", fake_update)
    monkeypatch.setattr(ops_pipeline, "async_session_factory", _FakeSession)

    out = asyncio.run(ops_pipeline.refresh_foundation_only())
    assert out["ok"] is True and out["stats"]["total"] == 1637
    assert log_rows[-1]["status"] == "success"
    assert log_rows[-1]["total"] == 1637
    assert log_rows[-1]["finished"] is True


def test_refresh_foundation_marks_failure(monkeypatch):
    """基础数据刷新异常 → failed 终态并写明原因"""
    log_rows: list[dict] = []

    async def fake_start(_t, step):
        log_rows.append({"step": step})
        return 1

    async def fake_update(_row_id, **fields):
        log_rows[-1].update(fields)

    async def fake_refresh(_session):
        raise RuntimeError("等级计算失败")

    import app.services.foundation as foundation

    monkeypatch.setattr(foundation, "refresh_foundation", fake_refresh)
    monkeypatch.setattr(ops_pipeline, "_start_log", fake_start)
    monkeypatch.setattr(ops_pipeline, "_update_log", fake_update)
    monkeypatch.setattr(ops_pipeline, "async_session_factory", _FakeSession)

    out = asyncio.run(ops_pipeline.refresh_foundation_only())
    assert out["ok"] is False and "等级计算失败" in out["error"]
    assert log_rows[-1]["status"] == "failed"


@pytest.mark.integration
def test_one_click_endpoints_registered():
    """两个一键流程接口已注册（依赖真实 app，标记 integration 仅为与既有约定一致）"""
    from fastapi.testclient import TestClient

    from app.main import app

    paths = {r.path for r in app.routes if hasattr(r, "path")}
    for p in ("/api/v1/calculation/refresh-foundation",
              "/api/v1/calculation/full-analysis-report"):
        assert p in paths, f"缺少接口 {p}"


async def _async(value):
    return value
