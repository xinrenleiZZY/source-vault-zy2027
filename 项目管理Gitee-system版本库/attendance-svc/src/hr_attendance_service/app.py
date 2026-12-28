from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI

from .api import router
from .audit_http import audit_http_request
from .config import Settings
from .connector_secrets import load_connector_secrets
from .connector_scheduler import connector_sync_loop
from .db import Database
from .rolling_scheduler import rolling_scheduler_loop
from .system_router import router as system_router
from .worktime.router import (
    employee_attendance_router,
    router as worktime_router,
)
from .worktime_scheduler import worktime_scheduler_loop


def create_app(settings: Settings | None = None) -> FastAPI:
    load_connector_secrets()
    resolved_settings = settings or Settings.from_env()
    database = Database(resolved_settings.database_url)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        scheduler_task = (
            asyncio.create_task(rolling_scheduler_loop(database))
            if resolved_settings.scheduler_enabled
            else None
        )
        connector_sync_task = (
            asyncio.create_task(
                connector_sync_loop(
                    database,
                    resolved_settings.connector_sync_interval_hours,
                )
            )
            if resolved_settings.connector_sync_enabled
            else None
        )
        worktime_scheduler_task = (
            asyncio.create_task(worktime_scheduler_loop(database))
            if resolved_settings.scheduler_enabled
            else None
        )
        try:
            yield
        finally:
            for task in (scheduler_task, connector_sync_task, worktime_scheduler_task):
                if task is not None:
                    task.cancel()
                    with suppress(asyncio.CancelledError):
                        await task

    app = FastAPI(
        title="人事系统 API",
        description="人事系统组织、考勤、排班、工时与平台公共接口。",
        version=resolved_settings.service_version,
        lifespan=lifespan,
    )
    app.state.settings = resolved_settings
    app.state.database = database
    app.middleware("http")(audit_http_request)
    app.include_router(router)
    app.include_router(system_router)
    app.include_router(worktime_router, prefix="/api/hr-attendance")
    app.include_router(worktime_router, prefix="/api/hr/v1/attendance")
    app.include_router(employee_attendance_router, prefix="/api/hr-attendance")
    app.include_router(
        employee_attendance_router,
        prefix="/api/hr/v1/attendance",
    )
    return app
