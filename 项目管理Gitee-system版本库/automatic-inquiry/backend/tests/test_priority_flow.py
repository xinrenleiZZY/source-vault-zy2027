"""队列优先级和全自动流程表的基础回归。"""

import asyncio

import pytest

from app import config, store
from app import handlers
from app.queue import JobQueue, handler


@pytest.mark.asyncio
async def test_priority_queue_runs_events_before_flow_steps(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "API_DB", tmp_path / "api.db")
    store.init_db()
    order: list[str] = []

    @handler("test.priority")
    async def _run(payload: dict) -> dict:
        order.append(str(payload.get("name")))
        await asyncio.sleep(0.05)
        return {"ok": True}

    q = JobQueue()
    await q.start()
    try:
        await q.submit("test.priority", {"name": "normal"}, priority=10)
        await q.submit("test.priority", {"name": "event"}, priority=0)
        await q.submit("test.priority", {"name": "flow"}, priority=20)
        await asyncio.sleep(0.7)
    finally:
        await q.stop()

    assert order == ["event", "normal", "flow"]


def test_flow_run_and_due_step(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "API_DB", tmp_path / "api.db")
    store.init_db()
    flow = store.create_flow_run(10, {"id": 10})
    step = store.create_flow_step(flow["id"], 10, 1, "advance", {"id": 10}, run_after=0)
    assert [s["id"] for s in store.due_flow_steps(limit=5)] == [step["id"]]
    assert store.claim_flow_step(step["id"]) is True
    assert store.get_flow_step(step["id"])["status"] == "queued"


def test_create_flow_run_once_reuses_active_flow_and_releases_on_terminal(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(config, "API_DB", tmp_path / "api.db")
    store.init_db()

    first, created = store.create_flow_run_once(10, {"id": 10})
    duplicate, created_again = store.create_flow_run_once(10, {"id": 10})

    assert created is True
    assert created_again is False
    assert duplicate["id"] == first["id"]

    store.update_flow_run(first["id"], status="done")
    replacement, created_after_done = store.create_flow_run_once(10, {"id": 10})

    assert created_after_done is True
    assert replacement["id"] != first["id"]


def test_terminate_flow_releases_active_lock(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "API_DB", tmp_path / "api.db")
    store.init_db()

    first, _ = store.create_flow_run_once(10, {"id": 10})
    store.terminate_flow_run(first["id"], "测试终止")
    replacement, created = store.create_flow_run_once(10, {"id": 10})

    assert created is True
    assert replacement["id"] != first["id"]


def test_list_active_flow_runs_excludes_terminal_flows(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "API_DB", tmp_path / "api.db")
    store.init_db()

    first, _ = store.create_flow_run_once(10, {"id": 10})
    other = store.create_flow_run(11, {"id": 11})

    active = store.list_active_flow_runs()
    assert {flow["id"] for flow in active} == {first["id"], other["id"]}

    store.update_flow_run(first["id"], status="done")
    assert [flow["id"] for flow in store.list_active_flow_runs()] == [other["id"]]


def test_flow_step_result_and_related_jobs(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "API_DB", tmp_path / "api.db")
    store.init_db()
    flow = store.create_flow_run(10, {"id": 10})
    step = store.create_flow_step(flow["id"], 10, 1, "collect", {"id": 10})
    job = store.create_job("flow.step", {"step_id": step["id"]}, priority=20)
    expected = {
        "kind": "collect",
        "result": {
            "customers": [{"name": "测试供应商", "state": "waiting"}],
            "steps": [{"customer": "测试供应商", "inbound": "1000件12元"}],
        },
    }
    store.update_flow_step(step["id"], status="done", result=expected)

    saved = store.get_flow_step(step["id"])
    related = store.jobs_for_step_ids([step["id"]])

    assert saved["result"] == expected
    assert [item["id"] for item in related[step["id"]]] == [job["id"]]


def test_terminate_flow_cancels_flow_and_open_steps(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "API_DB", tmp_path / "api.db")
    store.init_db()
    flow = store.create_flow_run(10, {"id": 10})
    pending = store.create_flow_step(flow["id"], 10, 1, "collect", {"id": 10})
    running = store.create_flow_step(flow["id"], 10, 2, "audit", {"id": 10})
    done = store.create_flow_step(flow["id"], 10, 3, "audit", {"id": 10})
    store.update_flow_step(running["id"], status="running")
    store.update_flow_step(done["id"], status="done")

    result = store.terminate_flow_run(flow["id"], "测试终止")

    assert result["canceled_steps"] == 2
    assert store.get_flow_run(flow["id"])["status"] == "canceled"
    assert store.get_flow_step(pending["id"])["status"] == "canceled"
    assert store.get_flow_step(running["id"])["status"] == "canceled"
    assert store.get_flow_step(done["id"])["status"] == "done"


@pytest.mark.asyncio
async def test_flow_step_observes_current_job_cancellation(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "API_DB", tmp_path / "api.db")
    store.init_db()
    flow = store.create_flow_run(10, {"id": 10})
    step = store.create_flow_step(flow["id"], 10, 1, "collect", {"id": 10})
    job = store.create_job("flow.step", {"step_id": step["id"]}, priority=20)
    store.update_job(job["id"], status="canceled", error="任务中心终止流程")
    monkeypatch.setattr(handlers.repo, "get_campaign",
                        lambda _cid: {"id": 10, "status": "running"})

    result = await handlers._flow_step({  # noqa: SLF001
        "step_id": step["id"], "_jobId": job["id"],
    })

    assert result["stopped"] == "用户终止任务"
    assert store.get_flow_step(step["id"])["status"] == "canceled"
    assert store.get_flow_run(flow["id"])["status"] == "canceled"


@pytest.mark.asyncio
async def test_fullauto_coordinator_does_not_create_duplicate_flow(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(config, "API_DB", tmp_path / "api.db")
    store.init_db()

    async def _no_events(*_args, **_kwargs):
        return {"recovered": 0, "inserted": 0}

    monkeypatch.setattr(handlers.bridge, "call", _no_events)

    first = await handlers._campaign_fullauto_flow(  # noqa: SLF001
        {"id": 10, "yes": True}
    )
    duplicate = await handlers._campaign_fullauto_flow(  # noqa: SLF001
        {"id": 10, "yes": True}
    )

    runs = store.list_flow_runs(10)
    steps = store.list_flow_steps(first["flow_id"])
    assert duplicate["reused_existing"] is True
    assert duplicate["flow_id"] == first["flow_id"]
    assert len(runs) == 1
    assert len(steps) == 1
