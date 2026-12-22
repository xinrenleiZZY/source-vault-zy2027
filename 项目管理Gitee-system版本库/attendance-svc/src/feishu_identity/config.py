from __future__ import annotations

import json
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CompanyAuthConfig(StrictModel):
    type: Literal["NONE", "BEARER", "HEADER"] = "NONE"
    token_env: str | None = None
    header_name: str = "Authorization"
    value_prefix: str = ""


class CompanyResponseMapping(StrictModel):
    items_path: str
    employee_id_field: str = "employee_id"
    employee_no_field: str = "employee_no"
    open_id_field: str = "open_id"
    name_field: str = "name"
    template_name_text_field: str = "template_name_text"
    name_lookup_source_field: str = "name_lookup_source"
    company_id_field: str = "company_id"
    status_field: str = "status"


class CompanyApiConfig(StrictModel):
    base_url: str
    employees_path: str
    method: Literal["GET", "POST"] = "GET"
    timeout_seconds: int = 20
    auth: CompanyAuthConfig = Field(default_factory=CompanyAuthConfig)
    extra_headers: dict[str, str] = Field(default_factory=dict)
    page_size: int = 100
    response: CompanyResponseMapping
    active_statuses: list[str] = Field(default_factory=list)
    allow_name_fallback: bool = False
    expected_open_id_prefixes: list[str] = Field(default_factory=lambda: ["ou_"])


class FeishuApiConfig(StrictModel):
    enabled: bool = False
    base_url: str = "https://open.feishu.cn"
    app_id_env: str | None = "FEISHU_IDENTITY_APP_ID"
    app_secret_env: str | None = "FEISHU_IDENTITY_APP_SECRET"
    token_path: str = "/open-apis/auth/v3/tenant_access_token/internal"
    user_basic_batch_path: str = "/open-apis/contact/v3/users/basic_batch"
    timeout_seconds: int = 20
    batch_size: int = 10
    requests_per_second: int = 5


class IdentitySyncConfig(StrictModel):
    schema_version: str
    company_api: CompanyApiConfig
    feishu_api: FeishuApiConfig
    attendance_people_path: str
    identity_cache_path: str
    report_path: str
    update_template_uid_from_open_id: bool = False


def load_config(path: Path | str) -> IdentitySyncConfig:
    config_path = Path(path)
    with config_path.open("r", encoding="utf-8") as handle:
        payload = json.load(handle)
    return IdentitySyncConfig.model_validate(payload)
