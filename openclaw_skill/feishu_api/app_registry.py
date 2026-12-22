from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class FeishuApp(StrictModel):
    app_key: str
    name: str
    app_id: str
    secret_env: str
    status: Literal["ACTIVE", "PENDING_PERMISSIONS", "DISABLED"]
    capabilities: list[str] = Field(default_factory=list)

    @property
    def app_secret(self) -> str:
        value = os.environ.get(self.secret_env)
        if not value:
            raise ValueError(f"environment variable {self.secret_env} is missing")
        return value


class AppRegistry(StrictModel):
    schema_version: str
    apps: list[FeishuApp]

    def get(self, app_key: str) -> FeishuApp:
        for app in self.apps:
            if app.app_key == app_key:
                return app
        raise ValueError(f"unknown Feishu app: {app_key}")


def load_app_registry(path: Path | str) -> AppRegistry:
    with Path(path).open("r", encoding="utf-8") as handle:
        return AppRegistry.model_validate(json.load(handle))
