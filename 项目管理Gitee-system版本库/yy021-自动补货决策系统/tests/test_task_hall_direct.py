"""任务大厅直接计算链路测试。"""

import asyncio
import copy

import app.api.v1.calculation as calc_api
from app.services import job_store


def test_multi_asin_task_skips_purchase_sync(monkeypatch):
    called: dict = {}

    async def fake_level(levels, progress=None, lifecycles=None):
        called["levels"] = levels
        called["lifecycles"] = lifecycles
        return {"total": 3, "success": 2, "failed": 1,
                "immediate": 1, "observe": 1, "pause": 0}

    monkeypatch.setattr(calc_api, "run_level_calculation", fake_level)
    result = asyncio.run(
        calc_api._run_multi_asin_task("S,A", None, with_report=False, with_image=False)
    )

    assert called == {"levels": "S,A", "lifecycles": None}
    assert result["calc"]["total"] == 3


def test_single_task_calculates_directly_and_persists_progress(monkeypatch):
    called: dict = {}
    snapshots: list[dict] = []

    async def fake_fetch(_task_id):
        return None

    async def fake_save(task):
        snapshots.append(copy.deepcopy(task))

    async def fake_calculate(asin, progress=None, on_progress=None):
        called["asin"] = asin
        if progress is not None:
            progress.update({"done": 1, "percent": 50, "stage": "私发负责人"})
        if on_progress is not None:
            await on_progress()
        if progress is not None:
            progress.update({
                "total": 2, "done": 2, "percent": 100,
                "current_asin": None, "stage": None,
            })
        return {"asin": asin, "notify": {"sent": True, "operator": "李柳娟"}}

    monkeypatch.setattr(job_store, "fetch_job", fake_fetch)
    monkeypatch.setattr(job_store, "save_task_hall_single", fake_save)
    monkeypatch.setattr(calc_api, "_calculate_and_notify_single", fake_calculate)

    task = {
        "id": "task-direct",
        "asin": "B0HDPGH756",
        "operator": "李柳娟",
        "status": "pending",
        "run_at": None,
        "started_at": None,
        "finished_at": None,
        "stats": None,
        "error": None,
        "progress": {
            "total": 2, "done": 0, "percent": 0,
            "current_asin": "B0HDPGH756", "stage": "等待执行",
        },
    }
    asyncio.run(calc_api._run_single_notify_task(task))

    assert called["asin"] == "B0HDPGH756"
    assert task["status"] == "done"
    assert task["progress"]["percent"] == 100
    assert snapshots[-1]["progress"]["percent"] == 100
    assert snapshots[-1]["status"] == "done"
