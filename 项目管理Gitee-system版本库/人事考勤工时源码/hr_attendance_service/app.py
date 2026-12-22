from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI

from .api import router
from .audit_http import audit_http_request
from .config import Settings
from .connector_scheduler import connector_sync_loop
from .db import Database
from .rolling_scheduler import rolling_scheduler_loop
from .worktime.router import router as worktime_router


def create_app(settings: Settings | None = None) -> FastAPI:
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
        try:
            yield
        finally:
            for task in (scheduler_task, connector_sync_task):
                if task is not None:
                    task.cancel()
                    with suppress(asyncio.CancelledError):
                        await task

    app = FastAPI(
        title="HR Attendance Service",
        version=resolved_settings.service_version,
        lifespan=lifespan,
    )
    app.state.settings = resolved_settings
    app.state.database = database
    app.middleware("http")(audit_http_request)
    app.include_router(router)
    app.include_router(worktime_router)
    return app
