from __future__ import annotations

import csv
import json
from collections import defaultdict
from pathlib import Path

import requests


ROOT = Path(__file__).resolve().parents[1]
API = "http://192.168.0.193:7800/api/hr-attendance"
COMPANY_ID = "C_HUANRONG"

SHIFT_NAMES = {
    "A_SHIFT": "A班",
    "B_SHIFT": "B班",
    "IT_A_SHIFT": "IT部A班",
    "WAREHOUSE_SHIFT": "仓库班",
    "TEMU_SHIFT": "temu班",
    "JIT_DUTY_SHIFT": "JIT值班",
    "FINANCE_DUTY_SHIFT": "财务值班",
}

SHIFT_IDS = {
    "A_SHIFT": "7706051813602069502",
    "B_SHIFT": "7706051876231384091",
    "IT_A_SHIFT": "7706052708351986680",
    "WAREHOUSE_SHIFT": "WAREHOUSE",
    "TEMU_SHIFT": "TEMU",
    "JIT_DUTY_SHIFT": "JIT",
    "FINANCE_DUTY_SHIFT": "FINANCE",
}


def post(path: str, payload: dict, *, allow_conflict: bool = False) -> dict:
    response = requests.post(
        f"{API}{path}",
        json=payload,
        timeout=30,
    )
    if allow_conflict and response.status_code in {409}:
        return response.json()
    response.raise_for_status()
    return response.json()


def ensure_company() -> None:
    post(
        "/companies",
        {
            "company_id": COMPANY_ID,
            "company_code": "huanrong",
            "company_name": "广州桓荣科技有限公司",
            "feishu_tenant_key": "1984348039069ce7",
            "timezone": "Asia/Shanghai",
        },
        allow_conflict=True,
    )


def load_people() -> list[dict]:
    data = json.loads(
        (ROOT / "data/private/prototype/人员.json").read_text(encoding="utf-8")
    )
    return [
        item
        for item in data["employees"]
        if item["company_id"] == COMPANY_ID
        and item["status"] == "ACTIVE"
        and item["schedule_status"] == "SCHEDULABLE"
    ]


def load_patterns() -> dict[str, list[str]]:
    patterns: dict[str, list[str]] = defaultdict(list)
    seen: set[tuple[str, str]] = set()
    with (ROOT / "outputs/2026-12/preview/排班预览.csv").open(
        encoding="utf-8-sig",
        newline="",
    ) as handle:
        for row in csv.DictReader(handle):
            if row["company"] != COMPANY_ID:
                continue
            key = (row["rule_profile"], row["date"])
            if key in seen:
                continue
            seen.add(key)
            if row["date"] < "2026-12-01" or row["date"] > "2026-12-14":
                continue
            patterns[row["rule_profile"]].append(
                "REST" if row["cell_state"] == "REST" else "WORK"
            )
    return {
        profile: days
        for profile, days in patterns.items()
        if len(days) == 14
    }


def shift_id(person: dict) -> str:
    code = person.get("fixed_shift_code") or ""
    return SHIFT_IDS.get(code, code or "0")


def main() -> None:
    ensure_company()
    post(
        f"/companies/{COMPANY_ID}/connectors",
        {
            "connector_id": "huanrong_attendance_bot",
            "connector_name": "桓荣考勤机器人",
            "app_id": "cli_aa7831f43a381cf5",
            "secret_env": "FEISHU_HR_REMINDER_APP_SECRET",
            "capabilities": ["attendance_read", "contact_read"],
        },
        allow_conflict=True,
    )
    people = load_people()
    patterns = load_patterns()

    group_types = sorted({person["attendance_group_type"] for person in people})
    post(
        f"/companies/{COMPANY_ID}/attendance-groups",
        {
            "items": [
                {
                    "attendance_group_id": group_type,
                    "group_name": {
                        "OFFICE": "办公室考勤",
                        "NORMAL_AB": "办公室考勤",
                        "WAREHOUSE_BASIC": "仓库基层考勤",
                        "WAREHOUSE_MANAGEMENT": "仓库管理考勤",
                        "SPECIAL": "特殊考勤",
                    }.get(group_type, group_type),
                }
                for group_type in group_types
            ]
        },
    )

    shift_codes = sorted(
        {
            person.get("fixed_shift_code")
            for person in people
            if person.get("fixed_shift_code")
        }
    )
    post(
        f"/companies/{COMPANY_ID}/shifts",
        {
            "items": [
                {
                    "shift_id": SHIFT_IDS.get(code, code),
                    "shift_name": SHIFT_NAMES.get(code, code),
                    "rules": {"source_shift_code": code},
                }
                for code in shift_codes
            ]
        },
    )

    post(
        f"/companies/{COMPANY_ID}/employees",
        {
            "items": [
                {
                    "attendance_employee_id": person["uid"],
                    "employee_name": person["name"],
                    "department_id": person["department_id"],
                    "department_name": person["company_department_text"].split(
                        "-", 1
                    )[-1],
                    "attendance_group_id": person["attendance_group_type"],
                    "shift_id": shift_id(person),
                    "personnel_group_code": person["rule_profile"],
                    "status": "ACTIVE",
                    "effective_from": person["effective_from"],
                    "effective_to": person["effective_to"],
                }
                for person in people
            ]
        },
    )

    for key, pattern in patterns.items():
        rule_id = f"prototype_{COMPANY_ID}_{key}"
        post(
            f"/companies/{COMPANY_ID}/rules",
            {
                "rule_id": rule_id,
                "rule_code": rule_id,
                "rule_name": f"{key} 14天模式",
                "definition": {
                    "mode": "CYCLE_PATTERN",
                    "cycle_anchor_date": "2026-12-01",
                    "cycle_days": pattern,
                },
                "effective_from": "2026-12-01",
                "status": "ACTIVE",
            },
            allow_conflict=True,
        )

    combinations = {}
    for person in people:
        key = (
            person["attendance_group_type"],
            person["rule_profile"],
            shift_id(person),
        )
        combinations[key] = person
    for index, ((group, profile, shift), _person) in enumerate(
        sorted(combinations.items())
    ):
        post(
            f"/companies/{COMPANY_ID}/rule-bindings",
            {
                "binding_id": f"prototype_binding_{index}",
                "attendance_group_id": group,
                "personnel_group_code": profile,
                "shift_id": shift,
                "rule_id": f"prototype_{COMPANY_ID}_{profile}",
                "effective_from": "2026-12-01",
                "priority": 100,
            },
            allow_conflict=True,
        )

    result = post(
        "/schedules/generate",
        {"company_id": COMPANY_ID, "month": "2026-12"},
    )
    print(
        json.dumps(
            {
                "company_id": COMPANY_ID,
                "people": len(people),
                "rules": len(patterns),
                "bindings": len(combinations),
                "run": result,
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
