from __future__ import annotations

import os
from calendar import monthrange
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from feishu_api.app_registry import FeishuApp
from feishu_api.attendance import AttendanceApi
from feishu_api.client import FeishuClient

from .department_mapping import canonical_department_name
from .models import (
    AttendanceCompany,
    AttendanceGroupSnapshot,
    AttendanceGroupShiftSnapshot,
    EmployeeSnapshot,
    FeishuConnector,
    RuleBinding,
    ShiftSnapshot,
    utc_now,
)


@dataclass(slots=True)
class SyncResult:
    groups: int = 0
    employees: int = 0
    shifts: int = 0
    deactivated_employees: int = 0
    out_of_attendance_employees: int = 0
    tenant_key: str | None = None
    inferred_shift_employees: int = 0
    inferred_personnel_groups: int = 0
    warnings: list[str] = field(default_factory=list)


class FeishuSyncService:
    def __init__(
        self,
        session: Session,
        connector: FeishuConnector,
    ):
        self.session = session
        self.connector = connector
        secret = os.getenv(connector.secret_env)
        if not secret:
            raise ValueError(
                f"connector secret environment is missing: {connector.secret_env}"
            )
        app = FeishuApp(
            app_key=connector.connector_id,
            name=connector.connector_name,
            app_id=connector.app_id,
            secret_env=connector.secret_env,
            status="ACTIVE",
            capabilities=["attendance", "contact"],
        )
        self.client = FeishuClient(app)
        self.attendance = AttendanceApi(self.client)

    def sync(self) -> SyncResult:
        result = SyncResult()
        try:
            self._sync_tenant(result)
            groups = self.attendance.list_groups()
            shifts = self.attendance.list_shifts()
            result.groups = len(groups)
            result.shifts = len(shifts)
            self._sync_shifts(shifts)
            group_names = {
                str(item["group_id"]): str(
                    item.get("group_name") or item["group_id"]
                )
                for item in groups
            }
            shift_names = {
                str(item["shift_id"]): str(
                    item.get("shift_name") or item["shift_id"]
                )
                for item in shifts
            }
            active_ids: set[str] = set()
            group_users: dict[str, list[dict]] = {}
            for group in groups:
                group_id = str(group["group_id"])
                self._upsert_group(
                    group_id,
                    str(group.get("group_name") or group_id),
                )
                users = self.attendance.list_group_users(group_id)
                group_users[group_id] = users
            inferred_shift_ids = self._infer_shift_ids(
                group_users,
                result,
            )
            personnel_codes = self._personnel_group_codes(
                group_names,
                shift_names,
            )
            department_names = self._department_names_for_ids(
                {
                    str(department_id)
                    for users in group_users.values()
                    for user in users
                    for department_id in (user.get("department_ids") or [])
                    if department_id
                }
            )
            for group_id, users in group_users.items():
                self._sync_group_users(
                    group_id,
                    users,
                    active_ids,
                    inferred_shift_ids=inferred_shift_ids,
                    personnel_codes=personnel_codes,
                    department_names=department_names,
                    result=result,
                )
            result.employees = len(active_ids)
            result.out_of_attendance_employees = (
                self._mark_missing_out_of_attendance(active_ids)
            )
            self.connector.last_sync_at = utc_now()
            self.connector.last_error = None
            self.connector.status = "ACTIVE"
            self.session.commit()
            return result
        except Exception as exc:
            self.session.rollback()
            self.connector.last_error = str(exc)[:2000]
            self.connector.status = "ERROR"
            self.session.commit()
            raise

    def _sync_tenant(self, result: SyncResult) -> None:
        try:
            payload = self.client.request(
                "GET",
                "/open-apis/tenant/v2/tenant/query",
            )
            tenant = (payload.get("data") or {}).get("tenant") or {}
            tenant_key = str(tenant.get("tenant_key") or "").strip()
            if not tenant_key:
                return
            company = self.session.get(
                AttendanceCompany,
                self.connector.company_id,
            )
            if company:
                company.feishu_tenant_key = tenant_key
                company.updated_at = utc_now()
            result.tenant_key = tenant_key
        except Exception as exc:
            result.warnings.append(
                "tenant_key 未同步：需要开通 tenant:tenant:readonly"
                f"（{str(exc)[:300]}）"
            )

    def _infer_shift_ids(
        self,
        group_users: dict[str, list[dict]],
        result: SyncResult,
    ) -> dict[str, str]:
        inferred: dict[str, str] = {}
        company = self.session.get(
            AttendanceCompany,
            self.connector.company_id,
        )
        now = datetime.now(
            ZoneInfo(company.timezone if company else "Asia/Shanghai")
        )
        from_value = int(now.strftime("%Y%m01"))
        to_value = from_value + monthrange(now.year, now.month)[1] - 1
        for group_id, users in group_users.items():
            user_ids = [
                str(item.get("user_id"))
                for item in users
                if item.get("user_id")
            ]
            try:
                rows: list[dict] = []
                for offset in range(0, len(user_ids), 50):
                    rows.extend(
                        self.attendance.query_schedules(
                            group_id=group_id,
                            user_ids=user_ids[offset : offset + 50],
                            check_date_from=from_value,
                            check_date_to=to_value,
                        )
                    )
            except Exception as exc:
                result.warnings.append(
                    f"班次推断失败 group={group_id}：{str(exc)[:300]}"
                )
                continue
            counts: dict[str, Counter[str]] = {}
            for row in rows:
                user_id = str(row.get("user_id") or "")
                shift_id = str(row.get("shift_id") or "")
                if user_id and shift_id and shift_id != "0":
                    counts.setdefault(user_id, Counter())[shift_id] += 1
            self._sync_group_shift_mapping(
                group_id,
                {
                    str(row.get("shift_id"))
                    for row in rows
                    if row.get("shift_id") and str(row.get("shift_id")) != "0"
                },
            )
            for user_id, counter in counts.items():
                inferred[user_id] = counter.most_common(1)[0][0]
        result.inferred_shift_employees = len(inferred)
        return inferred

    def _sync_group_shift_mapping(
        self,
        group_id: str,
        shift_ids: set[str],
    ) -> None:
        self.session.execute(
            delete(AttendanceGroupShiftSnapshot).where(
                AttendanceGroupShiftSnapshot.company_id
                == self.connector.company_id,
                AttendanceGroupShiftSnapshot.attendance_group_id == group_id,
            )
        )
        for shift_id in sorted(shift_ids):
            self.session.add(
                AttendanceGroupShiftSnapshot(
                    company_id=self.connector.company_id,
                    attendance_group_id=group_id,
                    shift_id=shift_id,
                )
            )

    def _personnel_group_codes(
        self,
        group_names: dict[str, str],
        shift_names: dict[str, str],
    ) -> dict[tuple[str, str], str]:
        codes: dict[tuple[str, str], str] = {}
        bindings = self.session.scalars(
            select(RuleBinding).where(
                RuleBinding.company_id == self.connector.company_id,
                RuleBinding.status == "ACTIVE",
            )
        ).all()
        by_pair: dict[tuple[str, str], set[str]] = {}
        for binding in bindings:
            key = (binding.attendance_group_id, binding.shift_id)
            by_pair.setdefault(key, set()).add(binding.personnel_group_code)
        for key, values in by_pair.items():
            if len(values) == 1:
                codes[key] = next(iter(values))
        for group_id, group_name in group_names.items():
            for shift_id, shift_name in shift_names.items():
                codes.setdefault(
                    (group_id, shift_id),
                    self._auto_personnel_code(group_name, shift_name),
                )
        return codes

    @staticmethod
    def _auto_personnel_code(group_name: str, shift_name: str) -> str:
        group_aliases = (
            ("TEMU", "TEMU_WAREHOUSE"),
            ("JIT", "JIT_WAREHOUSE"),
            ("义乌", "YIWU_WAREHOUSE"),
            ("仓库", "WAREHOUSE"),
            ("办公室", "OFFICE"),
        )
        shift_aliases = (
            ("IT部A", "IT_A"),
            ("财务值班B", "FINANCE_B"),
            ("财务值班", "FINANCE_DUTY"),
            ("JIT值班", "JIT_DUTY"),
            ("仓库JIT", "JIT"),
            ("A班", "A"),
            ("B班", "B"),
            ("仓库", "GENERAL"),
            ("默认", "DEFAULT"),
        )
        group_code = next(
            (
                value
                for token, value in group_aliases
                if token.lower() in group_name.lower()
            ),
            "GROUP",
        )
        shift_code = next(
            (
                value
                for token, value in shift_aliases
                if token.lower() in shift_name.lower()
            ),
            "SHIFT",
        )
        return f"AUTO_{group_code}_{shift_code}"

    def _upsert_group(self, group_id: str, group_name: str) -> None:
        row = self.session.scalar(
            select(AttendanceGroupSnapshot).where(
                AttendanceGroupSnapshot.company_id == self.connector.company_id,
                AttendanceGroupSnapshot.attendance_group_id == group_id,
            )
        )
        if row:
            row.group_name = group_name
            row.source_updated_at = utc_now()
        else:
            self.session.add(
                AttendanceGroupSnapshot(
                    company_id=self.connector.company_id,
                    attendance_group_id=group_id,
                    group_name=group_name,
                )
            )

    def _sync_shifts(self, shifts: list[dict]) -> None:
        existing = {
            row.shift_id: row
            for row in self.session.scalars(
                select(ShiftSnapshot).where(
                    ShiftSnapshot.company_id == self.connector.company_id
                )
            ).all()
        }
        for item in shifts:
            shift_id = str(item["shift_id"])
            shift = self.attendance.get_shift(shift_id)
            row = existing.get(shift_id)
            if row:
                row.shift_name = str(shift.get("shift_name") or shift_id)
                row.rules = shift
                row.source_updated_at = utc_now()
            else:
                self.session.add(
                    ShiftSnapshot(
                        company_id=self.connector.company_id,
                        shift_id=shift_id,
                        shift_name=str(shift.get("shift_name") or shift_id),
                        rules=shift,
                    )
                )

    def _sync_group_users(
        self,
        group_id: str,
        users: list[dict],
        active_ids: set[str],
        *,
        inferred_shift_ids: dict[str, str],
        personnel_codes: dict[tuple[str, str], str],
        department_names: dict[str, str],
        result: SyncResult,
    ) -> None:
        user_ids = [str(item["user_id"]) for item in users if item.get("user_id")]
        (
            names,
            employee_numbers,
            open_ids,
            union_ids,
        ) = self._contact_attributes_for_ids(user_ids)
        existing = {
            row.attendance_employee_id: row
            for row in self.session.scalars(
                select(EmployeeSnapshot).where(
                    EmployeeSnapshot.company_id == self.connector.company_id
                )
            ).all()
        }
        by_attendance_user_id = {
            row.attendance_user_id: row
            for row in existing.values()
            if row.attendance_user_id
        }
        by_name: dict[str, list[EmployeeSnapshot]] = {}
        for row in existing.values():
            by_name.setdefault(row.employee_name.strip(), []).append(row)
        for item in users:
            employee_id = str(item.get("user_id") or "").strip()
            if not employee_id:
                continue
            active_ids.add(employee_id)
            display_name = names.get(employee_id, employee_id)
            canonical_name = display_name.split("-", 1)[0].strip() or employee_id
            inferred_shift_id = inferred_shift_ids.get(employee_id, "UNASSIGNED")
            inferred_personnel_code = personnel_codes.get(
                (group_id, inferred_shift_id),
                "UNASSIGNED",
            )
            row = existing.get(employee_id) or by_attendance_user_id.get(
                employee_id
            )
            if row is None:
                name_matches = by_name.get(canonical_name, [])
                if len(name_matches) == 1:
                    row = name_matches[0]
                elif any(
                    match.attendance_user_id == employee_id
                    for match in name_matches
                ):
                    row = next(
                        match
                        for match in name_matches
                        if match.attendance_user_id == employee_id
                    )
            if row:
                if not row.employee_name or row.employee_name == employee_id:
                    row.employee_name = canonical_name
                if employee_numbers.get(employee_id):
                    row.employee_no = employee_numbers[employee_id]
                if open_ids.get(employee_id) or union_ids.get(employee_id):
                    row.open_id = open_ids.get(employee_id) or row.open_id
                    row.union_id = union_ids.get(employee_id) or row.union_id
                    row.open_id_app_id = self.connector.app_id
                    row.identity_synced_at = utc_now()
                row.attendance_user_id = employee_id
                row.attendance_group_id = group_id
                row.in_attendance = True
                if inferred_shift_id != "UNASSIGNED":
                    row.shift_id = inferred_shift_id
                if (
                    inferred_personnel_code != "UNASSIGNED"
                    and (
                        not row.personnel_group_code
                        or row.personnel_group_code == "UNASSIGNED"
                        or row.personnel_group_code.startswith("AUTO_")
                    )
                ):
                    row.personnel_group_code = inferred_personnel_code
                row.department_id = next(
                    iter(item.get("department_ids") or []),
                    row.department_id,
                )
                row.department_name = canonical_department_name(
                    department_names.get(row.department_id or "")
                    or row.department_name
                )
                row.status = "ACTIVE"
                row.source_updated_at = utc_now()
            else:
                self.session.add(
                    EmployeeSnapshot(
                        company_id=self.connector.company_id,
                        attendance_employee_id=employee_id,
                        employee_name=canonical_name,
                        department_id=next(
                            iter(item.get("department_ids") or []),
                            None,
                        ),
                        department_name=canonical_department_name(
                            department_names.get(
                                next(
                                    iter(item.get("department_ids") or []),
                                    "",
                                )
                            )
                        ),
                        employee_no=employee_numbers.get(employee_id),
                        open_id=open_ids.get(employee_id),
                        union_id=union_ids.get(employee_id),
                        open_id_app_id=(
                            self.connector.app_id
                            if open_ids.get(employee_id)
                            or union_ids.get(employee_id)
                            else None
                        ),
                        identity_synced_at=(
                            utc_now()
                            if open_ids.get(employee_id)
                            or union_ids.get(employee_id)
                            else None
                        ),
                        attendance_user_id=employee_id,
                        attendance_group_id=group_id,
                        in_attendance=True,
                        shift_id=inferred_shift_id,
                        personnel_group_code=inferred_personnel_code,
                        status="ACTIVE",
                    )
                )
            if inferred_shift_id != "UNASSIGNED":
                result.inferred_shift_employees = max(
                    result.inferred_shift_employees,
                    len(inferred_shift_ids),
                )
            if inferred_personnel_code != "UNASSIGNED":
                result.inferred_personnel_groups += 1

    def _department_names_for_ids(
        self,
        department_ids: set[str],
    ) -> dict[str, str]:
        names: dict[str, str] = {}
        ordered = sorted(
            item
            for item in department_ids
            if item and item.startswith("od-")
        )
        for offset in range(0, len(ordered), 50):
            chunk = ordered[offset : offset + 50]
            try:
                payload = self.client.request(
                    "GET",
                    "/open-apis/contact/v3/departments/batch",
                    query={
                        "department_ids": chunk,
                        "department_id_type": "open_department_id",
                    },
                )
            except RuntimeError:
                payloads = []
                for department_id in chunk:
                    try:
                        payloads.append(
                            self.client.request(
                                "GET",
                                "/open-apis/contact/v3/departments/batch",
                                query={
                                    "department_ids": [department_id],
                                    "department_id_type": "open_department_id",
                                },
                            )
                        )
                    except RuntimeError:
                        continue
                payload = {
                    "code": 0,
                    "data": {
                        "items": [
                            item
                            for single in payloads
                            for item in (
                                (single.get("data") or {}).get("items") or []
                            )
                        ]
                    },
                }
            if payload.get("code") != 0:
                raise RuntimeError(
                    "department batch lookup failed: "
                    f"{payload.get('code')} {payload.get('msg')}"
                )
            for department in (payload.get("data") or {}).get("items") or []:
                department_id = str(
                    department.get("open_department_id")
                    or department.get("department_id")
                    or ""
                )
                name = str(
                    ((department.get("i18n_name") or {}).get("zh_cn"))
                    or department.get("name")
                    or ""
                ).strip()
                if department_id and name:
                    names[department_id] = name
        return names

    def _mark_missing_out_of_attendance(self, active_ids: set[str]) -> int:
        count = 0
        rows = self.session.scalars(
            select(EmployeeSnapshot).where(
                EmployeeSnapshot.company_id == self.connector.company_id,
                EmployeeSnapshot.status == "ACTIVE",
            )
        ).all()
        for row in rows:
            attendance_id = row.attendance_user_id or row.attendance_employee_id
            if attendance_id not in active_ids:
                row.in_attendance = False
                row.attendance_group_id = None
                row.source_updated_at = utc_now()
                count += 1
        return count

    def _contact_attributes_for_ids(
        self,
        user_ids: list[str],
    ) -> tuple[
        dict[str, str],
        dict[str, str],
        dict[str, str],
        dict[str, str],
    ]:
        names: dict[str, str] = {}
        employee_numbers: dict[str, str] = {}
        open_ids: dict[str, str] = {}
        union_ids: dict[str, str] = {}
        for offset in range(0, len(user_ids), 10):
            chunk = user_ids[offset : offset + 10]
            data = self.client.request(
                "POST",
                "/open-apis/contact/v3/users/basic_batch",
                query={"user_id_type": "user_id"},
                body={"user_ids": chunk},
            )
            for user in (data.get("data") or {}).get("users") or []:
                user_id = str(user.get("user_id") or "")
                if user_id:
                    names[user_id] = (
                        (user.get("i18n_name") or {}).get("zh_cn")
                        or user.get("name")
                        or user_id
                    )
                    employee_no = str(user.get("employee_no") or "").strip()
                    if employee_no:
                        employee_numbers[user_id] = employee_no
            users_payload = self.client.request(
                "GET",
                "/open-apis/contact/v3/users/batch",
                query={
                    "user_ids": chunk,
                    "user_id_type": "user_id",
                },
            )
            for user in (users_payload.get("data") or {}).get("items") or []:
                user_id = str(user.get("user_id") or "").strip()
                if not user_id:
                    continue
                open_id = str(user.get("open_id") or "").strip()
                union_id = str(user.get("union_id") or "").strip()
                if open_id:
                    open_ids[user_id] = open_id
                if union_id:
                    union_ids[user_id] = union_id
        return names, employee_numbers, open_ids, union_ids
