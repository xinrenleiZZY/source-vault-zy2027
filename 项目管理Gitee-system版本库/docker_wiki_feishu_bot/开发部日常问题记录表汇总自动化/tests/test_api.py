"""HTTP 端点测试（脱网：runner 被替换，绝不真的调 core / 发消息 / 写表）。"""

from __future__ import annotations

import json

import pytest
from api import paths
from api.contracts import ErrorCode, RunOutcome, build_run_id
from api.taskmeta import TASK_META

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402

PREFIX = "/api/kfw"


@pytest.fixture()
def calls() -> list[dict]:
    """记录假 runner 的调用。"""
    return []


@pytest.fixture()
def client(monkeypatch: pytest.MonkeyPatch, calls: list[dict]):  # noqa: ANN201
    """建一个 TestClient，并把 runner 换成假实现。

    Args:
        monkeypatch: pytest 打桩工具。
        calls: 调用记录列表（会被填写）。

    Yields:
        已进入 lifespan 的 TestClient。
    """
    from api import api as api_module
    from api import runner as runner_module
    from api.app import create_app

    def fake_run(task, params, *, trigger="manual", run_id=None):  # noqa: ANN001, ANN202
        calls.append({"task": task, "params": params.model_dump(), "trigger": trigger})
        return RunOutcome(
            run_id=run_id or build_run_id(task),
            duration=0.05,
            exit_code=0,
            status="success",
            code=ErrorCode.SUCCESS,
            message=f"{task} 假执行完成",
            result={"status": "success", "task": task, "data": {"issues": []}},
        )

    api_module.get_service.cache_clear()
    api_module.get_scheduler.cache_clear()
    monkeypatch.setattr(runner_module, "run", fake_run)
    with TestClient(create_app()) as test_client:
        yield test_client


def test_module_facade_and_prefixed_health(client) -> None:  # noqa: ANN001
    module_health = client.get("/health")
    assert module_health.status_code == 200
    assert module_health.json()["module"] == "kfw"
    assert client.get("/meta").json()["id"] == "kfw"
    body = client.get(f"{PREFIX}/health").json()
    assert body["ok"] is True
    assert body["data"]["status"] == "ok"
    assert body["data"]["ready"] is True


def test_meta_lists_four_tasks(client) -> None:  # noqa: ANN001
    data = client.get(f"{PREFIX}/meta").json()["data"]
    assert [item["task"] for item in data["tasks"]] == [item.task for item in TASK_META]
    assert all(item["date_semantics"] for item in data["tasks"])  # 参数语义必须给前端
    assert all(item["default_cron"].count(" ") == 4 for item in data["tasks"])
    assert isinstance(data["dry_run"], bool)
    assert isinstance(data["scheduler_enabled"], bool)


def test_config_roundtrip_preserves_content_and_creates_backup(client) -> None:  # noqa: ANN001
    paths.CORE_ENV_FILE.write_text(
        "# 注释保留\nFEISHU_APP_ID=old\nRUN_DRY_RUN=true\n",
        encoding="utf-8",
    )
    loaded = client.get(f"{PREFIX}/config").json()["data"]
    assert loaded["variable_count"] == 2
    assert loaded["variables"][0]["key"] == "FEISHU_APP_ID"

    updated_content = (
        "# 注释保留\n"
        "FEISHU_APP_ID=cli_new\n"
        "FEISHU_APP_SECRET=secret-value\n"
        "RUN_DRY_RUN=false\n"
    )
    saved = client.put(
        f"{PREFIX}/config",
        json={"content": updated_content, "revision": loaded["revision"]},
    )
    assert saved.status_code == 200
    data = saved.json()["data"]
    assert data["content"] == updated_content
    assert data["secret_count"] == 1
    assert data["backup"]
    assert paths.CORE_ENV_FILE.read_text(encoding="utf-8") == updated_content


def test_config_rejects_invalid_and_stale_content(client) -> None:  # noqa: ANN001
    paths.CORE_ENV_FILE.write_text("RUN_DRY_RUN=true\n", encoding="utf-8")
    loaded = client.get(f"{PREFIX}/config").json()["data"]

    invalid = client.put(
        f"{PREFIX}/config",
        json={"content": "RUN_DRY_RUN=maybe\n", "revision": loaded["revision"]},
    )
    assert invalid.status_code == 400

    paths.CORE_ENV_FILE.write_text("RUN_DRY_RUN=false\n", encoding="utf-8")
    stale = client.put(
        f"{PREFIX}/config",
        json={"content": "RUN_DRY_RUN=true\n", "revision": loaded["revision"]},
    )
    assert stale.status_code == 409


def test_run_sync_echoes_params(client, calls) -> None:  # noqa: ANN001
    body = client.post(
        f"{PREFIX}/tasks/check/run",
        json={"date": "2026-10-16", "dry_run": True, "refresh_roster": True},
    ).json()
    assert body["ok"] is True
    assert body["run_id"]
    assert body["data"]["task"] == "check"
    assert body["data"]["result"]["task"] == "check"
    assert calls[0]["params"] == {
        "date": "2026-10-16",
        "refresh_roster": True,
        "dry_run": True,
    }
    assert calls[0]["trigger"] == "manual"


def test_run_without_body(client) -> None:  # noqa: ANN001
    """请求体可省略（字段全可选）。"""
    body = client.post(f"{PREFIX}/tasks/remind/run").json()
    assert body["ok"] is True


def test_run_unknown_task(client) -> None:  # noqa: ANN001
    body = client.post(f"{PREFIX}/tasks/bogus/run", json={}).json()
    assert body["ok"] is False
    assert body["code"] == "bad_request"


def test_run_async_returns_run_id(client) -> None:  # noqa: ANN001
    body = client.post(f"{PREFIX}/tasks/weekly/run?async=true", json={"date": "2026-10-19"}).json()
    assert body["ok"] is True
    assert "-weekly-" in body["run_id"]
    assert "已提交" in body["message"]


def test_run_busy_when_locked(client) -> None:  # noqa: ANN001
    from api import api as api_module

    lock = api_module.get_service()._lock_for("check")  # noqa: SLF001
    assert lock.acquire(blocking=False)
    try:
        body = client.post(f"{PREFIX}/tasks/check/run", json={}).json()
        assert body["code"] == "busy"
    finally:
        lock.release()


def test_task_log_reads_newest_file(client) -> None:  # noqa: ANN001
    directory = paths.log_dir()
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "check_20261016_160447.log").write_text("第一行\n第二行\n", encoding="utf-8")

    data = client.get(f"{PREFIX}/tasks/check/log?lines=1").json()["data"]
    assert data["lines"] == ["第二行"]
    assert data["path"].endswith("check_20261016_160447.log")
    assert data["mtime"]


def test_task_log_unknown_task(client) -> None:  # noqa: ANN001
    assert client.get(f"{PREFIX}/tasks/bogus/log").json()["code"] == "bad_request"


def test_task_log_empty_work_dir(client) -> None:  # noqa: ANN001
    data = client.get(f"{PREFIX}/tasks/weekly/log").json()["data"]
    assert data["lines"] == []
    assert data["path"] == ""


def test_schedules_list(client) -> None:  # noqa: ANN001
    data = client.get(f"{PREFIX}/schedules").json()["data"]
    assert data["enabled"] is True
    items = {item["task"]: item for item in data["items"]}
    assert set(items) == {"remind", "check", "missing", "weekly"}
    assert items["weekly"]["cron"] == "0 8 * * 1"
    assert items["weekly"]["next_run"]  # 已启动 → 有下次触发时间


def test_schedules_update(client) -> None:  # noqa: ANN001
    assert client.put(f"{PREFIX}/schedules/check", json={"cron": "bad"}).json()["code"] == (
        "bad_request"
    )

    updated = client.put(f"{PREFIX}/schedules/check", json={"cron": "0 9 * * 1-5"}).json()
    assert updated["data"]["cron"] == "0 9 * * 1-5"
    assert updated["data"]["enabled"] is True

    paused = client.put(f"{PREFIX}/schedules/check", json={"enabled": False}).json()
    assert paused["data"]["enabled"] is False
    assert paused["data"]["next_run"] == ""

    resumed = client.put(f"{PREFIX}/schedules/check", json={"enabled": True}).json()
    assert resumed["data"]["enabled"] is True
    assert resumed["data"]["next_run"]


def test_schedules_update_unknown_task(client) -> None:  # noqa: ANN001
    assert client.put(f"{PREFIX}/schedules/bogus", json={}).json()["code"] == "bad_request"


def test_bad_query_params_are_400(client) -> None:  # noqa: ANN001
    assert client.get(f"{PREFIX}/tasks/check/log?lines=0").status_code == 400


def test_token_disabled_by_default(client) -> None:  # noqa: ANN001
    assert client.get(f"{PREFIX}/schedules").status_code == 200


def test_token_enforced_when_configured(client, monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: ANN001
    monkeypatch.setenv("KFW_API_TOKEN", "s3cret")
    denied = client.get(f"{PREFIX}/schedules")
    assert denied.status_code == 401
    assert denied.json()["code"] == "unauthorized"
    assert client.get(f"{PREFIX}/health").status_code == 200  # 探针免令牌
    allowed = client.get(f"{PREFIX}/schedules", headers={"X-KFW-Token": "s3cret"})
    assert allowed.status_code == 200


def test_openapi_documents_eight_endpoints(client) -> None:  # noqa: ANN001
    spec = json.loads(client.get(f"{PREFIX}/openapi.json").content)
    paths_doc = {path for path in spec["paths"] if path.startswith(PREFIX)}
    assert paths_doc == {
        f"{PREFIX}/health",
        f"{PREFIX}/meta",
        f"{PREFIX}/config",
        f"{PREFIX}/tasks/{{task}}/run",
        f"{PREFIX}/tasks/{{task}}/log",
        f"{PREFIX}/schedules",
        f"{PREFIX}/schedules/{{task}}",
    }
