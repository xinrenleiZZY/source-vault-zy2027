"""Read employee identity information from the internal HR attendance API."""
from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any

logger = logging.getLogger("portal-api.hr-attendance")

API_BASE = "http://192.168.0.193:7800"
DEFAULT_COMPANY_MAP: dict[str, str] = {
    "hzxjt": "C_HUANRONG",
    "huanrong": "C_HUANRONG",
    "jiusheng": "C_JIUSHENG",
    "xuyu": "C_XUYU",
    "jiuhui": "C_JIUHUI",
    "senxuda": "C_SENXUDA",
}
DEFAULT_COMPANY_NAME_MAP: dict[str, str] = {
    "广州桓荣科技有限公司": "C_HUANRONG",
    "广州久昇电子商务科技有限公司": "C_JIUSHENG",
    "广州旭聿贸易有限公司": "C_XUYU",
    "广州久辉国际贸易有限公司": "C_JIUHUI",
    "广州森旭达供应链有限公司": "C_SENXUDA",
}

# Only these employee fields are persisted and exposed in the detail panel.
# In particular, raw HR responses are never copied to the portal database.
_DETAIL_FIELDS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("employee_id", ("employee_id", "id", "attendance_employee_id")),
    ("attendance_employee_id", ("attendance_employee_id",)),
    ("employee_no", ("employee_no", "job_number", "staff_no")),
    ("employee_name", ("employee_name", "real_name", "name")),
    ("department_id", ("department_id", "department.id")),
    ("department_name", ("department_name", "department.name")),
    ("job_title", ("job_title", "position", "title")),
    ("gender", ("gender",)),
    ("status", ("status", "employee_status")),
    ("in_attendance", ("in_attendance",)),
    ("company_id", ("company_id", "company.code")),
    ("company_name", ("company_name", "company.name")),
    ("employment_type", ("employment_type", "employee_type")),
    ("hire_date", ("hire_date", "join_date", "entry_date")),
    ("onboard_date", ("onboard_date", "onboarding_date")),
    ("effective_from", ("effective_from",)),
    ("effective_to", ("effective_to",)),
    ("attendance_group_id", ("attendance_group_id",)),
    ("attendance_user_id", ("attendance_user_id",)),
    ("shift_id", ("shift_id",)),
    ("personnel_group_code", ("personnel_group_code",)),
    ("open_id", ("open_id",)),
    ("union_id", ("union_id",)),
    ("open_id_app_id", ("open_id_app_id",)),
)


class HRAttendanceAPIError(RuntimeError):
    def __init__(self, message: str, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


class EmployeeMatchError(ValueError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class EmployeeRecord:
    employee_id: str
    employee_no: str | None
    real_name: str
    real_name_normalized: str
    department_name: str | None
    job_title: str | None
    details: dict[str, Any]


def normalize_real_name(value: str) -> str:
    normalized = unicodedata.normalize("NFKC", str(value or ""))
    return re.sub(r"\s+", "", normalized).casefold()


def _company_map() -> dict[str, str]:
    result = dict(DEFAULT_COMPANY_MAP)
    raw = os.getenv("HR_ATTENDANCE_COMPANY_MAP", "").strip()
    if not raw:
        return result
    try:
        configured = json.loads(raw)
    except json.JSONDecodeError:
        configured = {}
        for part in raw.split(","):
            if "=" not in part:
                continue
            tenant_code, company_id = part.split("=", 1)
            configured[tenant_code.strip()] = company_id.strip()
    if isinstance(configured, dict):
        for tenant_code, company_id in configured.items():
            code = str(tenant_code).strip().lower()
            value = str(company_id).strip()
            if code and value:
                result[code] = value
    return result


def resolve_company_id(
    tenant_code: str | None,
    tenant_name: str | None = None,
) -> str | None:
    code = str(tenant_code or "").strip().lower()
    if code and (company_id := _company_map().get(code)):
        return company_id
    normalized_name = normalize_real_name(str(tenant_name or ""))
    if normalized_name:
        for company_name, company_id in DEFAULT_COMPANY_NAME_MAP.items():
            if normalize_real_name(company_name) == normalized_name:
                return company_id
    return None


def api_base_url() -> str:
    return (
        os.getenv("HR_ATTENDANCE_API_BASE_URL", "").strip() or API_BASE
    ).rstrip("/")


def api_configured() -> bool:
    return bool(api_base_url())


def _authorization_header(caller_authorization: str | None) -> str:
    configured = os.getenv("HR_ATTENDANCE_API_TOKEN", "").strip()
    if configured:
        return configured if configured.lower().startswith("bearer ") else f"Bearer {configured}"
    if caller_authorization:
        return caller_authorization
    raise HRAttendanceAPIError("未配置人事系统服务令牌，且请求中缺少门户认证凭据")


def _auth_headers(caller_authorization: str | None) -> dict[str, str]:
    """Forward the same portal JWT to HR's bearer and cookie auth adapters."""
    authorization = _authorization_header(caller_authorization)
    headers = {"Authorization": authorization}
    token = authorization[7:].strip() if authorization.lower().startswith("bearer ") else ""
    if token and re.fullmatch(r"[A-Za-z0-9._~+/=-]+", token):
        cookie_name = (
            os.getenv("HR_ATTENDANCE_AUTH_COOKIE", "").strip()
            or "attendance_portal_token"
        )
        headers["Cookie"] = f"{cookie_name}={token}"
    return headers


def _request_json_sync(
    path: str,
    *,
    query: dict[str, Any] | None,
    authorization: str | None,
    timeout: int = 12,
) -> Any:
    url = f"{api_base_url()}{path}"
    clean_query: dict[str, Any] = {}
    if query:
        clean_query = {
            key: value
            for key, value in query.items()
            if value is not None and value != ""
        }
        if clean_query:
            url = f"{url}?{urllib.parse.urlencode(clean_query)}"
    request_headers = {"Accept": "application/json"}
    if authorization is not None or os.getenv("HR_ATTENDANCE_API_TOKEN", "").strip():
        request_headers.update(_auth_headers(authorization))
    elif not clean_query.get("token"):
        raise HRAttendanceAPIError(
            "未配置人事系统服务令牌，且请求中缺少门户认证凭据"
        )
    request = urllib.request.Request(
        url,
        headers=request_headers,
        method="GET",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        try:
            body = json.loads(raw)
        except json.JSONDecodeError:
            body = {}
        detail = (
            body.get("detail")
            or body.get("message")
            or body.get("msg")
            or f"HTTP {exc.code}"
        )
        raise HRAttendanceAPIError(
            f"人事系统返回错误：{str(detail)[:300]}",
            status_code=exc.code,
        ) from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise HRAttendanceAPIError("人事系统暂时不可用，请稍后重试") from exc
    try:
        return json.loads(raw)
    except json.JSONDecodeError as exc:
        raise HRAttendanceAPIError("人事系统返回了无法识别的数据") from exc


async def _request_json(
    path: str,
    *,
    query: dict[str, Any] | None = None,
    authorization: str | None = None,
) -> Any:
    return await asyncio.to_thread(
        _request_json_sync,
        path,
        query=query,
        authorization=authorization,
    )


def employee_query_token() -> str:
    return os.getenv("EMPLOYEE_QUERY_TOKEN", "").strip()


async def _employee_detail_request(
    *,
    company_id: str,
    employee_id: str,
    attendance_employee_id: str | None,
    authorization: str | None,
) -> Any:
    token = employee_query_token()
    path_employee_id = (
        attendance_employee_id
        if token and attendance_employee_id
        else employee_id
    )
    path = (
        "/api/hr-attendance/companies/"
        f"{urllib.parse.quote(company_id, safe='')}/employees/"
        f"{urllib.parse.quote(path_employee_id, safe='')}"
    )
    if token:
        return await _request_json(
            path,
            query={"token": token},
            authorization=None,
        )
    return await _request_json(path, authorization=authorization)


def _flatten_scalars(value: Any, prefix: str = "", depth: int = 0) -> dict[str, Any]:
    if depth > 5:
        return {}
    if not isinstance(value, dict):
        return {}
    result: dict[str, Any] = {}
    for raw_key, item in value.items():
        key = str(raw_key)
        path = f"{prefix}.{key}" if prefix else key
        if isinstance(item, dict):
            result.update(_flatten_scalars(item, path, depth + 1))
        elif isinstance(item, (str, int, float, bool)) or item is None:
            result.setdefault(key, item)
            result[path] = item
    return result


def _pick(row: dict[str, Any], aliases: tuple[str, ...]) -> Any:
    for alias in aliases:
        value = row.get(alias)
        if value not in (None, ""):
            return value
    return None


def _text(value: Any) -> str | None:
    if value is None:
        return None
    return str(value).strip() or None


def _list_items(payload: Any) -> list[dict[str, Any]]:
    if isinstance(payload, list):
        return [item for item in payload if isinstance(item, dict)]
    if isinstance(payload, dict):
        for key in ("items", "employees", "data", "results"):
            items = payload.get(key)
            if isinstance(items, list):
                return [item for item in items if isinstance(item, dict)]
    return []


def _employee_id(row: dict[str, Any]) -> str | None:
    return _text(_pick(row, _DETAIL_FIELDS[0][1]))


def _is_inactive(row: dict[str, Any]) -> bool:
    status = _text(_pick(row, ("status", "employee_status")))
    return status is not None and status.upper() in {
        "INACTIVE",
        "DISABLED",
        "TERMINATED",
        "LEFT",
        "离职",
        "停用",
    }


def _assert_company(row: dict[str, Any], expected_company_id: str) -> None:
    actual = _text(_pick(row, ("company_id", "company_code", "company.code")))
    if actual is not None and actual != expected_company_id:
        raise EmployeeMatchError(
            "company_mismatch",
            "该员工不属于当前门户公司，无法确认",
        )


def _select_exact_employee(
    items: list[dict[str, Any]],
    real_name: str,
    company_id: str,
) -> dict[str, Any]:
    expected = normalize_real_name(real_name)
    matches: list[dict[str, Any]] = []
    for item in items:
        _assert_company(item, company_id)
        if _is_inactive(item):
            continue
        item_name = _text(_pick(item, ("employee_name", "real_name", "name")))
        if item_name and normalize_real_name(item_name) == expected:
            matches.append(item)

    unique_by_id: dict[str, dict[str, Any]] = {}
    without_id: list[dict[str, Any]] = []
    for item in matches:
        employee_id = _employee_id(item)
        if employee_id:
            unique_by_id.setdefault(employee_id, item)
        else:
            without_id.append(item)

    distinct = list(unique_by_id.values()) + without_id
    if not distinct:
        raise EmployeeMatchError("not_found", "未在当前公司找到该姓名的在职员工")
    if len(distinct) > 1:
        raise EmployeeMatchError(
            "ambiguous",
            "当前公司存在多名同名员工，无法自动确认，请联系管理员处理",
        )
    if not _employee_id(distinct[0]):
        raise EmployeeMatchError("invalid_response", "人事系统员工记录缺少员工编号")
    return distinct[0]


def _normalize_employee(
    summary: dict[str, Any],
    detail_payload: Any,
    *,
    company_id: str,
    requested_name: str,
) -> EmployeeRecord:
    if isinstance(detail_payload, dict) and isinstance(detail_payload.get("data"), dict):
        detail_payload = detail_payload["data"]
    detail_row = _flatten_scalars(detail_payload)
    summary_row = _flatten_scalars(summary)
    merged = {**summary_row, **detail_row}

    _assert_company(detail_row, company_id)
    _assert_company(summary_row, company_id)
    if _is_inactive(merged):
        raise EmployeeMatchError("inactive", "该员工当前不是在职状态，无法确认")

    employee_id = _employee_id(merged)
    if not employee_id:
        raise EmployeeMatchError("invalid_response", "人事系统员工记录缺少员工编号")

    detail_employee_id = _text(_pick(detail_row, _DETAIL_FIELDS[0][1]))
    if detail_employee_id and detail_employee_id != employee_id:
        raise EmployeeMatchError("invalid_response", "人事系统返回的员工记录不一致")

    real_name = _text(_pick(merged, ("employee_name", "real_name", "name")))
    if not real_name:
        real_name = requested_name.strip()
    if normalize_real_name(real_name) != normalize_real_name(requested_name):
        raise EmployeeMatchError("name_mismatch", "人事系统员工姓名与输入内容不一致")

    details: dict[str, Any] = {}
    for canonical, aliases in _DETAIL_FIELDS:
        value = _pick(merged, aliases)
        if value not in (None, ""):
            details[canonical] = value
    details["employee_id"] = employee_id
    details["employee_name"] = real_name
    details["company_id"] = company_id

    return EmployeeRecord(
        employee_id=employee_id,
        employee_no=_text(_pick(merged, ("employee_no", "job_number", "staff_no"))),
        real_name=real_name,
        real_name_normalized=normalize_real_name(real_name),
        department_name=_text(
            _pick(merged, ("department_name", "department.name"))
        ),
        job_title=_text(_pick(merged, ("job_title", "position", "title"))),
        details=details,
    )


async def confirm_employee_by_name(
    *,
    company_id: str,
    real_name: str,
    authorization: str | None,
) -> EmployeeRecord:
    name = re.sub(r"\s+", " ", str(real_name or "").strip())
    if not name or len(name) > 100:
        raise EmployeeMatchError("invalid_name", "请输入真实姓名")

    list_payload = await _request_json(
        f"/api/hr-attendance/companies/{urllib.parse.quote(company_id, safe='')}/employees",
        query={"query": name, "status": "ACTIVE"},
        authorization=authorization,
    )
    summary = _select_exact_employee(
        _list_items(list_payload),
        name,
        company_id,
    )
    employee_id = str(_employee_id(summary))
    attendance_employee_id = _text(
        _pick(summary, ("attendance_employee_id",))
    )

    detail_payload = await _employee_detail_request(
        company_id=company_id,
        employee_id=employee_id,
        attendance_employee_id=attendance_employee_id,
        authorization=authorization,
    )
    return _normalize_employee(
        summary,
        detail_payload,
        company_id=company_id,
        requested_name=name,
    )


async def fetch_employee_by_id(
    *,
    company_id: str,
    employee_id: str,
    attendance_employee_id: str | None = None,
    authorization: str | None,
) -> EmployeeRecord:
    """Refresh one previously confirmed employee without a name lookup."""
    detail_payload = await _employee_detail_request(
        company_id=company_id,
        employee_id=employee_id,
        attendance_employee_id=attendance_employee_id,
        authorization=authorization,
    )
    detail_row = _flatten_scalars(detail_payload)
    if isinstance(detail_payload, dict) and isinstance(
        detail_payload.get("data"), dict
    ):
        detail_row = _flatten_scalars(detail_payload["data"])
    real_name = _text(_pick(detail_row, ("employee_name", "real_name", "name")))
    if not real_name:
        raise EmployeeMatchError("invalid_response", "人事系统员工详情缺少姓名")
    return _normalize_employee(
        {},
        detail_payload,
        company_id=company_id,
        requested_name=real_name,
    )
