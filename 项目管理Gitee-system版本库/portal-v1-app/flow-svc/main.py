"""Local V1 flow service: template, instance and single-step task workflow."""
from __future__ import annotations

import json
import os
import secrets
from contextlib import asynccontextmanager
from typing import Any

import asyncpg
from fastapi import Depends, FastAPI, Header, HTTPException, Query
from pydantic import BaseModel, Field

pool: asyncpg.Pool | None = None


async def _init_connection(conn: asyncpg.Connection) -> None:
    await conn.set_type_codec(
        "jsonb",
        encoder=json.dumps,
        decoder=json.loads,
        schema="pg_catalog",
    )


@asynccontextmanager
async def lifespan(_: FastAPI):
    global pool
    pool = await asyncpg.create_pool(
        os.environ["DATABASE_URL"],
        min_size=1,
        max_size=8,
        init=_init_connection,
    )
    yield
    if pool:
        await pool.close()


app = FastAPI(title="Portal Flow Service", version="1.0.0", lifespan=lifespan)


async def require_service_token(
    x_internal_token: str | None = Header(None, alias="X-Internal-Token"),
) -> None:
    expected = os.getenv("IAM_INTERNAL_TOKEN", "").strip()
    if not expected or not x_internal_token:
        raise HTTPException(401, "缺少服务认证令牌")
    if not secrets.compare_digest(x_internal_token, expected):
        raise HTTPException(401, "服务认证令牌无效")


class InstanceCreate(BaseModel):
    template_code: str
    title: str = Field(min_length=1, max_length=200)
    applicant_id: str = Field(min_length=1, max_length=128)
    applicant_name: str | None = None
    assignee_id: str = Field(min_length=1, max_length=128)
    assignee_name: str | None = None
    form_data: dict[str, Any] = Field(default_factory=dict)


class TaskAction(BaseModel):
    action: str
    actor_id: str
    actor_name: str | None = None
    comment: str | None = None
    transfer_to: str | None = None
    override: bool = False


def _record(row: asyncpg.Record | None) -> dict[str, Any] | None:
    return dict(row) if row else None


@app.get("/healthz")
async def healthz():
    if pool is None:
        raise HTTPException(503, "database pool unavailable")
    try:
        async with pool.acquire() as conn:
            await conn.fetchval("SELECT 1")
        return {"status": "ok", "service": "flow-svc", "database": "ok"}
    except Exception as exc:
        raise HTTPException(503, f"database unavailable: {type(exc).__name__}") from exc


@app.get("/api/v1/flow/templates")
async def templates(_: None = Depends(require_service_token)):
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            """
            SELECT id, code, name, description, form_schema, approver_rule, version
            FROM flow_template WHERE enabled = true ORDER BY name
            """
        )
    return [dict(row) for row in rows]


@app.post("/api/v1/flow/instances", status_code=201)
async def create_instance(
    req: InstanceCreate,
    _: None = Depends(require_service_token),
):
    async with pool.acquire() as conn:
        async with conn.transaction():
            template = await conn.fetchrow(
                "SELECT name, approver_rule FROM flow_template WHERE code=$1 AND enabled=true",
                req.template_code,
            )
            if template is None:
                raise HTTPException(400, "审批模板不存在或已停用")
            instance = await conn.fetchrow(
                """
                INSERT INTO flow_instance
                    (template_code, title, applicant_id, applicant_name, form_data)
                VALUES ($1,$2,$3,$4,$5)
                RETURNING *
                """,
                req.template_code,
                req.title,
                req.applicant_id,
                req.applicant_name,
                req.form_data,
            )
            task = await conn.fetchrow(
                """
                INSERT INTO flow_task
                    (instance_id, step_no, step_name, assignee_id, assignee_name)
                VALUES ($1,1,$2,$3,$4)
                RETURNING *
                """,
                instance["id"],
                "审批",
                req.assignee_id,
                req.assignee_name,
            )
            await conn.execute(
                """
                INSERT INTO flow_task_log
                    (instance_id, task_id, actor_id, actor_name, action, comment)
                VALUES ($1,$2,$3,$4,'submit',$5)
                """,
                instance["id"],
                task["id"],
                req.applicant_id,
                req.applicant_name,
                req.title,
            )
    return {"instance": _record(instance), "task": _record(task)}


@app.get("/api/v1/flow/instances")
async def list_instances(
    applicant_id: str | None = Query(None),
    status: str | None = Query(None),
    limit: int = Query(50, ge=1, le=200),
    _: None = Depends(require_service_token),
):
    conditions = ["1=1"]
    args: list[Any] = []
    if applicant_id:
        args.append(applicant_id)
        conditions.append(f"applicant_id=${len(args)}")
    if status:
        args.append(status)
        conditions.append(f"status=${len(args)}")
    args.append(limit)
    rows = await (await _pool()).fetch(
        f"""
        SELECT id, template_code, title, applicant_id, applicant_name,
               status, current_step, started_at, completed_at, updated_at
          FROM flow_instance
        WHERE {' AND '.join(conditions)}
        ORDER BY started_at DESC LIMIT ${len(args)}
        """,
        *args,
    )
    return [dict(row) for row in rows]


async def _pool() -> asyncpg.Pool:
    if pool is None:
        raise HTTPException(503, "database pool unavailable")
    return pool


@app.get("/api/v1/flow/instances/{instance_id}")
async def get_instance(
    instance_id: str,
    _: None = Depends(require_service_token),
):
    p = await _pool()
    instance = await p.fetchrow("SELECT * FROM flow_instance WHERE id=$1", instance_id)
    if instance is None:
        raise HTTPException(404, "流程实例不存在")
    tasks = await p.fetch(
        "SELECT * FROM flow_task WHERE instance_id=$1 ORDER BY step_no, created_at",
        instance_id,
    )
    logs = await p.fetch(
        "SELECT * FROM flow_task_log WHERE instance_id=$1 ORDER BY created_at",
        instance_id,
    )
    return {
        "instance": dict(instance),
        "tasks": [dict(row) for row in tasks],
        "logs": [dict(row) for row in logs],
    }


@app.get("/api/v1/flow/tasks")
async def list_tasks(
    assignee_id: str | None = Query(None),
    actor_id: str | None = Query(None),
    status: str | None = Query("pending"),
    limit: int = Query(100, ge=1, le=300),
    _: None = Depends(require_service_token),
):
    conditions = ["1=1"]
    args: list[Any] = []
    if assignee_id:
        args.append(assignee_id)
        conditions.append(f"t.assignee_id=${len(args)}")
    if actor_id:
        args.append(actor_id)
        conditions.append(
            "EXISTS (SELECT 1 FROM flow_task_log actor_log "
            f"WHERE actor_log.task_id=t.id AND actor_log.actor_id=${len(args)})"
        )
    if status:
        args.append(status)
        conditions.append(f"t.status=${len(args)}")
    args.append(limit)
    rows = await (await _pool()).fetch(
        f"""
        SELECT t.*, i.title, i.template_code, i.applicant_id, i.applicant_name,
               i.status AS instance_status
        FROM flow_task t
        JOIN flow_instance i ON i.id=t.instance_id
        WHERE {' AND '.join(conditions)}
        ORDER BY t.created_at DESC LIMIT ${len(args)}
        """,
        *args,
    )
    return [dict(row) for row in rows]


@app.post("/api/v1/flow/tasks/{task_id}/actions")
async def task_action(
    task_id: str,
    req: TaskAction,
    _: None = Depends(require_service_token),
):
    if req.action not in {"approve", "reject", "transfer"}:
        raise HTTPException(400, "不支持的审批动作")
    p = await _pool()
    async with p.acquire() as conn:
        async with conn.transaction():
            task = await conn.fetchrow(
                "SELECT * FROM flow_task WHERE id=$1 FOR UPDATE", task_id
            )
            if task is None:
                raise HTTPException(404, "任务不存在")
            if task["status"] != "pending":
                raise HTTPException(409, "任务已处理")
            if task["assignee_id"] != req.actor_id and not req.override:
                raise HTTPException(403, "当前用户不是任务处理人")

            if req.action == "transfer":
                if not req.transfer_to:
                    raise HTTPException(400, "转办必须指定 transfer_to")
                await conn.execute(
                    """
                    UPDATE flow_task
                    SET status='transferred', action_comment=$2, transferred_to=$3, acted_at=now()
                    WHERE id=$1
                    """,
                    task_id,
                    req.comment,
                    req.transfer_to,
                )
                new_task = await conn.fetchrow(
                    """
                    INSERT INTO flow_task
                        (instance_id, step_no, step_name, assignee_id)
                    VALUES ($1,$2,$3,$4) RETURNING *
                    """,
                    task["instance_id"],
                    task["step_no"],
                    task["step_name"],
                    req.transfer_to,
                )
                result = {"task": dict(new_task), "instance_status": "running"}
            else:
                status = "approved" if req.action == "approve" else "rejected"
                instance_status = "approved" if status == "approved" else "rejected"
                await conn.execute(
                    """
                    UPDATE flow_task SET status=$2, action_comment=$3, acted_at=now()
                    WHERE id=$1
                    """,
                    task_id,
                    status,
                    req.comment,
                )
                await conn.execute(
                    """
                    UPDATE flow_instance
                    SET status=$2, updated_at=now(), completed_at=now()
                    WHERE id=$1
                    """,
                    task["instance_id"],
                    instance_status,
                )
                result = {"task_id": task_id, "instance_status": instance_status}

            await conn.execute(
                """
                INSERT INTO flow_task_log
                    (instance_id, task_id, actor_id, actor_name, action, comment)
                VALUES ($1,$2,$3,$4,$5,$6)
                """,
                task["instance_id"],
                task_id,
                req.actor_id,
                req.actor_name,
                req.action,
                req.comment,
            )
    return result


@app.post("/api/v1/flow/admin/timeout-scan")
async def timeout_scan(
    timeout_hours: int = Query(24, ge=1),
    x_internal_token: str | None = Header(None, alias="X-Internal-Token"),
    _: None = Depends(require_service_token),
):
    count = await (await _pool()).fetchval(
        "SELECT count(*) FROM flow_task WHERE status='pending' AND created_at < now() - ($1::int * interval '1 hour')",
        timeout_hours,
    )
    return {"overdue_tasks": int(count), "timeout_hours": timeout_hours}
