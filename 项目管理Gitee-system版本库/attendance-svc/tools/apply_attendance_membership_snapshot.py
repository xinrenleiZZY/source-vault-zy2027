from __future__ import annotations

import json
import os
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote_plus

from sqlalchemy import select, update

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from hr_attendance_service.db import Database
from hr_attendance_service.models import (
    AttendanceGroupSnapshot,
    EmployeeSnapshot,
    RuleBinding,
)

SHIFT_IDS = {
    "A_SHIFT": "7706051813602069502",
    "B_SHIFT": "7706051876231384091",
    "IT_A_SHIFT": "7706052708351986680",
    "WAREHOUSE_SHIFT": "WAREHOUSE",
    "TEMU_SHIFT": "TEMU",
    "JIT_DUTY_SHIFT": "JIT",
    "FINANCE_DUTY_SHIFT": "FINANCE",
}


def load_env() -> dict[str, str]:
    values: dict[str, str] = dict(os.environ)
    path = ROOT / ".env"
    if not path.exists():
        return values
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        if "=" not in line or line.lstrip().startswith("#"):
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip()
    return values


def database_url(env: dict[str, str]) -> str:
    configured = os.getenv("DATABASE_URL", "").strip()
    if configured:
        return configured
    host = os.getenv("ATTENDANCE_DB_HOST", "192.168.0.193")
    port = os.getenv("ATTENDANCE_DB_PORT", "7802")
    password = quote_plus(env.get("ATTENDANCE_DB_PASSWORD", ""))
    return (
        f"postgresql+psycopg://attendance:{password}@{host}:{port}/hr_attendance"
    )


def main() -> None:
    snapshot_path = Path(
        os.getenv(
            "ATTENDANCE_MEMBERSHIP_SNAPSHOT",
            str(
                ROOT
                / "outputs/feishu_api/huanrong_attendance_membership_20261205.json"
            ),
        )
    )
    snapshot = json.loads(snapshot_path.read_text(encoding="utf-8"))
    company_id = str(snapshot["company_id"])
    group_id = str(snapshot["group_id"])
    group_name = str(snapshot["group_name"])
    members = snapshot["members"]
    if int(snapshot["member_count"]) != len(members):
        raise RuntimeError("attendance membership snapshot is inconsistent")

    database = Database(database_url(load_env()))
    source_path = Path(
        os.getenv(
            "ATTENDANCE_SOURCE_PEOPLE",
            str(ROOT / "data/private/prototype/人员.json"),
        )
    )
    source_people = json.loads(
        source_path.read_text(encoding="utf-8")
    )["employees"]
    source_by_uid = {
        str(item.get("uid")): item
        for item in source_people
        if item.get("company_id") == company_id and item.get("uid")
    }
    source_by_name = {
        str(item.get("name")): item
        for item in source_people
        if item.get("company_id") == company_id and item.get("name")
    }
    with database.session_factory() as session:
        employees = session.scalars(
            select(EmployeeSnapshot).where(
                EmployeeSnapshot.company_id == company_id
            )
        ).all()
        by_employee_id = {
            employee.attendance_employee_id: employee for employee in employees
        }
        matched = []
        missing = []
        for member in members:
            employee_id = str(member.get("employee_id") or "")
            attendance_uid = str(member.get("uid") or "")
            employee = by_employee_id.get(employee_id) or by_employee_id.get(
                attendance_uid
            )
            if employee is None:
                missing.append(member.get("canonical_name") or member.get("user_id"))
            else:
                matched.append((employee, member))
        if missing:
            raise RuntimeError(
                f"attendance members cannot be matched locally: {missing}"
            )

        now = datetime.now(timezone.utc)
        for employee in employees:
            employee.in_attendance = False
            employee.attendance_group_id = None
            employee.shift_id = "UNASSIGNED"
            employee.personnel_group_code = "UNASSIGNED"
            employee.source_updated_at = now
        for employee, member in matched:
            employee.attendance_user_id = str(member["user_id"])
            employee.attendance_group_id = group_id
            employee.in_attendance = True
            employee.status = "ACTIVE"
            source = source_by_uid.get(
                employee.attendance_employee_id
            ) or source_by_name.get(str(member.get("canonical_name") or ""))
            if source:
                shift_code = str(source.get("fixed_shift_code") or "")
                employee.shift_id = SHIFT_IDS.get(
                    shift_code,
                    shift_code or "UNASSIGNED",
                )
                employee.personnel_group_code = str(
                    source.get("rule_profile") or "UNASSIGNED"
                )
            employee.source_updated_at = now

        group = session.scalar(
            select(AttendanceGroupSnapshot).where(
                AttendanceGroupSnapshot.company_id == company_id,
                AttendanceGroupSnapshot.attendance_group_id == group_id,
            )
        )
        if group is None:
            legacy = session.scalar(
                select(AttendanceGroupSnapshot).where(
                    AttendanceGroupSnapshot.company_id == company_id,
                    AttendanceGroupSnapshot.attendance_group_id == "OFFICE",
                )
            )
            if legacy is not None:
                legacy.attendance_group_id = group_id
                legacy.group_name = group_name
                legacy.source_updated_at = now
                group = legacy
                session.execute(
                    update(RuleBinding)
                    .where(
                        RuleBinding.company_id == company_id,
                        RuleBinding.attendance_group_id == "OFFICE",
                    )
                    .values(attendance_group_id=group_id)
                )
            else:
                group = AttendanceGroupSnapshot(
                    company_id=company_id,
                    attendance_group_id=group_id,
                    group_name=group_name,
                    source_updated_at=now,
                )
                session.add(group)
        else:
            group.group_name = group_name
            group.source_updated_at = now
        session.commit()

        statuses = Counter(
            "IN_ATTENDANCE" if employee.in_attendance else "OUTSIDE"
            for employee in employees
        )
        print(
            json.dumps(
                {
                    "company_id": company_id,
                    "attendance_group_id": group_id,
                    "attendance_group_name": group_name,
                    "employee_count": len(employees),
                    "attendance_member_count": len(matched),
                    "outside_attendance_count": len(employees) - len(matched),
                    "status_counts": dict(statuses),
                    "feishu_api_called": False,
                },
                ensure_ascii=False,
                indent=2,
            )
        )


if __name__ == "__main__":
    main()
