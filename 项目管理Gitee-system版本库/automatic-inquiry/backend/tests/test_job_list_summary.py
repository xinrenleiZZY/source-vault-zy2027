from app import config, store


def test_job_list_summary_excludes_large_payload_and_result(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "API_DB", tmp_path / "api.db")
    store.init_db()

    job = store.create_job(
        "flow.step",
        {"step_id": "fs_large", "request": {"body": "p" * 20_000}},
        created_by="tester",
    )
    store.update_job(
        job["id"],
        status="done",
        progress={"step": 1, "text": "处理完成", "at": 1},
        result={"rows": [{"text": "r" * 60_000}]},
    )

    summary = store.list_jobs(limit=10, summary=True)
    assert len(summary) == 1
    assert summary[0]["id"] == job["id"]
    assert summary[0]["progress"]["text"] == "处理完成"
    assert "payload" not in summary[0]
    assert "result" not in summary[0]

    detail = store.get_job(job["id"])
    assert detail is not None
    assert detail["payload"]["step_id"] == "fs_large"
    assert detail["result"]["rows"][0]["text"].startswith("rrrr")
