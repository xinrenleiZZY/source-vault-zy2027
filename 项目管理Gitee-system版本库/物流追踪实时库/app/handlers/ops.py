"""运维端点：存活/就绪/指标。

stacks/python-fastapi.md §2.6：区分 liveness 与 readiness，响应不得暴露版本、内网路径、连接串。
"""

from __future__ import annotations

from fastapi import APIRouter, Request, Response

from app import __version__
from app.handlers.deps import envelope, get_container

router = APIRouter(tags=["ops"], include_in_schema=False)


@router.get("/healthz")
def healthz() -> dict[str, object]:
    """存活探针：进程活着就返回 ok，不查库、不暴露任何内部信息。"""
    return {"status": "ok"}


@router.get("/readyz")
def readyz(request: Request, response: Response) -> dict[str, object]:
    """就绪探针：依赖可用才 ok；只回报结构版本，不回传路径与记录数。"""
    container = get_container(request)
    try:
        version = container.repository.schema_version()
    except Exception:
        response.status_code = 503
        return {"status": "unavailable", "database": "error"}
    if version != container.schema_version:
        response.status_code = 503
        return {"status": "unavailable", "database": "schema-mismatch"}
    return {
        "status": "ok",
        "database": "ok",
        "schema_version": version,
        "auth_mode": container.settings.auth_mode,
    }


@router.get("/metrics")
def metrics(request: Request) -> dict[str, object]:
    """指标快照（进程内计数器）。"""
    container = get_container(request)
    return envelope(
        {
            "version": __version__,
            "logic_version": container.records.logic_version,
            "auth_mode": container.settings.auth_mode,
            "counters": dict(container.metrics),
        }
    )


__all__ = ["router"]
