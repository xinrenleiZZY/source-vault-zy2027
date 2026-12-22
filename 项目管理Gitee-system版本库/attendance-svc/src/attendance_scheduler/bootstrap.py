from __future__ import annotations

import hashlib
import json
import re
from collections import Counter, defaultdict
from datetime import date, datetime, timezone
from pathlib import Path

from openpyxl import load_workbook

from .calendar_service import WEEKDAY_CODES
from .xlsx_utils import RawXlsxReader, sha256_file


SCHEMA_VERSION = "1.0"
SOURCE_VERSION = "2026-11-27"
EFFECTIVE_FROM = "2026-12-01"
ANCHOR_MONDAY = "2026-12-07"
DEFAULT_PERSONNEL_NAME_FORMAT = "{name}-{shift_display}-{company_short}"

COMPANY_CODES = {
    "广州桓荣科技有限公司": "C_HUANRONG",
    "广州久昇电子商务科技有限公司": "C_JIUSHENG",
    "广州旭聿贸易有限公司": "C_XUYU",
    "广州久辉国际贸易有限公司": "C_JIUHUI",
    "广州森旭达供应链有限公司": "C_SENXUDA",
}

SHIFT_CODES = {
    "A班": "A_SHIFT",
    "B班": "B_SHIFT",
    "仓库班次": "WAREHOUSE_SHIFT",
    "仓库": "WAREHOUSE_SHIFT",
    "temu班次": "TEMU_SHIFT",
    "IT部A班": "IT_A_SHIFT",
    "JIT值班": "JIT_DUTY_SHIFT",
    "财务值班": "FINANCE_DUTY_SHIFT",
    "休息": "NORMAL_REST",
}

SHIFT_DISPLAY_NAMES = {
    "A_SHIFT": "A班",
    "B_SHIFT": "B班",
    "WAREHOUSE_SHIFT": "仓库班",
    "TEMU_SHIFT": "temu班",
    "IT_A_SHIFT": "IT部A班",
    "JIT_DUTY_SHIFT": "JIT值班",
    "FINANCE_DUTY_SHIFT": "财务值班",
    "NORMAL_REST": "正常休息",
    "COMP_REST": "调休",
    "MAKEUP_WORKDAY": "补班",
}


def _stable_id(prefix: str, value: str, length: int = 10) -> str:
    digest = hashlib.sha256(value.encode("utf-8")).hexdigest()[:length].upper()
    return f"{prefix}_{digest}"


def _company_code(name: str) -> str:
    return COMPANY_CODES.get(name, _stable_id("C", name))


def _short_company(name: str) -> str:
    mapping = {
        "广州桓荣科技有限公司": "桓荣",
        "广州久昇电子商务科技有限公司": "久昇",
        "广州旭聿贸易有限公司": "旭聿",
        "广州久辉国际贸易有限公司": "久辉",
        "广州森旭达供应链有限公司": "森旭达",
    }
    return mapping.get(name, name)


def _write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2)
        handle.write("\n")


def _header_dates(header_row: dict[int, str]) -> dict[int, date]:
    result: dict[int, date] = {}
    for column, value in header_row.items():
        if column < 5:
            continue
        first_line = value.splitlines()[0] if value else ""
        try:
            result[column] = datetime.strptime(first_line, "%Y/%m/%d").date()
        except ValueError:
            continue
    return result


def _core_name(raw_name: str) -> str:
    return re.split(r"[-（(]", raw_name, maxsplit=1)[0].strip()


def _read_template_rows(path: Path) -> tuple[dict, dict[int, date], dict[int, dict]]:
    reader = RawXlsxReader(path)
    sheet = reader.read_sheet("排班表")
    title = sheet.get(1, {}).get(1, "")
    dates = _header_dates(sheet.get(4, {}))
    rows: dict[int, dict] = {}
    for row_number, cells in sheet.items():
        if row_number < 5:
            continue
        uid = str(cells.get(1, "")).strip()
        raw_name = str(cells.get(4, "")).strip()
        if not uid or not raw_name:
            continue
        department = str(cells.get(2, "")).strip()
        company_name = department.split("-", 1)[0]
        schedule = {column: cells.get(column, "") for column in dates}
        active = any(value for value in schedule.values())
        rows[row_number] = {
            "row": row_number,
            "uid": uid,
            "department": department,
            "company_name": company_name,
            "raw_name": raw_name,
            "core_name": _core_name(raw_name),
            "schedule": schedule,
            "active": active,
            "invalid_name": "作废" in raw_name or "做废" in raw_name,
        }
    return {
        "title": title,
        "sheet": sheet,
        "dates": dates,
        "rows": rows,
    }, dates, rows


def _read_master(path: Path) -> list[dict]:
    workbook = load_workbook(path, data_only=True)
    sheet = workbook["公司-部门-姓名-班次"]
    records = []
    for row in range(2, sheet.max_row + 1):
        values = [sheet.cell(row, column).value for column in range(1, 7)]
        if values[0] in (None, ""):
            continue
        records.append(
            {
                "name": str(values[0]).strip(),
                "raw_department": str(values[1]).strip(),
                "source_shift": str(values[2]).strip(),
                "company_name": str(values[3]).strip(),
                "company_department_text": str(values[4]).strip(),
                "actual_shift": str(values[5]).strip(),
            }
        )
    return records


def _allowed_values(path: Path) -> list[str]:
    sheet = RawXlsxReader(path).read_sheet("sheet2")
    values = []
    for row in sorted(sheet):
        if row == 1:
            continue
        value = sheet[row].get(1, "").strip()
        if value:
            values.append(value)
    return values


def _detect_jit_profile(row: dict, dates: dict[int, date]) -> str:
    rest_weekdays = {
        WEEKDAY_CODES[work_date.weekday()]
        for column, work_date in dates.items()
        if row["schedule"].get(column) == "休息"
    }
    if {"SATURDAY", "FRIDAY"}.issubset(rest_weekdays):
        return "JIT_SAT_FRI"
    if {"SUNDAY", "MONDAY"}.issubset(rest_weekdays):
        return "JIT_SUN_MON"
    return "JIT_PENDING"


def _profile_for_employee(
    employee: dict,
    active_row: dict | None,
    dates: dict[int, date],
) -> tuple[str, str | None]:
    actual = employee["actual_shift"]
    department = employee["raw_department"]
    is_jit = "jit" in department.lower() and actual == "特殊班次"
    is_warehouse_department = "仓库" in department

    if is_jit:
        profile = (
            _detect_jit_profile(active_row, dates)
            if active_row
            else "JIT_PENDING"
        )
        return profile, "JIT_DUTY_SHIFT"
    if actual == "A班":
        profile = "WH_MGMT_A" if is_warehouse_department else "OFFICE_A"
        return profile, "A_SHIFT"
    if actual == "B班":
        profile = "WH_MGMT_B" if is_warehouse_department else "OFFICE_B"
        return profile, "B_SHIFT"
    if actual in {"仓库班次", "仓库"}:
        return "WAREHOUSE_FLOOR", "WAREHOUSE_SHIFT"
    if actual == "temu班次":
        return "WAREHOUSE_TEMU", "TEMU_SHIFT"
    if actual == "特殊班次":
        if "财务" in department:
            return "FINANCE_DUTY", "FINANCE_DUTY_SHIFT"
        if is_warehouse_department:
            if employee["source_shift"] == "temu班次":
                return "WAREHOUSE_TEMU", "TEMU_SHIFT"
            return "WAREHOUSE_FLOOR", "WAREHOUSE_SHIFT"
        return "SPECIAL_PENDING", None
    return "SPECIAL_PENDING", None


def _schedule_group(
    employee: dict,
    dominant_shift_name: str | None,
) -> str:
    department = employee["raw_department"]
    actual = employee["actual_shift"]
    source = employee.get("source_shift", actual)
    template_shift = dominant_shift_name or actual
    if "仓库" in department:
        if source == "temu班次":
            return "SPECIAL_SHIFT"
        return "NORMAL_SHIFT"
    if template_shift in {"A班", "B班"}:
        return "NORMAL_SHIFT"
    if template_shift == "仓库":
        return "NORMAL_SHIFT"
    return "SPECIAL_SHIFT"


def _render_personnel_name(
    format_string: str,
    *,
    employee_name: str,
    uid: str | None,
    employee_no: str | None,
    company: dict,
    raw_department: str,
    company_department_text: str,
    source_shift: str,
    actual_shift: str,
    shift_code: str | None,
) -> str:
    context = {
        "name": employee_name,
        "uid": uid or "",
        "employee_no": employee_no or "",
        "company": company["name"],
        "company_short": company["short_name"],
        "department": company_department_text,
        "department_short": raw_department,
        "source_shift": source_shift,
        "actual_shift": actual_shift,
        "shift_code": shift_code or "",
        "shift_display": SHIFT_DISPLAY_NAMES.get(shift_code or "", actual_shift),
    }
    try:
        rendered = format_string.format_map(context).strip()
    except KeyError as exc:
        raise ValueError(f"unknown personnel name placeholder: {exc}") from exc
    if not rendered:
        raise ValueError("personnel name format produced an empty value")
    return rendered


def _rule_profiles() -> list[dict]:
    common = {
        "shift_rotation": "FIXED",
        "status": "ACTIVE",
    }
    return [
        {
            "profile_code": "OFFICE_A",
            "mode": "OFFICE_CYCLE",
            "attendance_group_type": "NORMAL_AB",
            "schedule_group": "NORMAL_SHIFT",
            "fixed_shift_code": "A_SHIFT",
            "phase_offset": 1,
            "sunday": "NORMAL_REST",
            "saturday_rule": "REST_ON_DOUBLE_REST_WEEK",
            **common,
        },
        {
            "profile_code": "OFFICE_B",
            "mode": "OFFICE_CYCLE",
            "attendance_group_type": "NORMAL_AB",
            "schedule_group": "NORMAL_SHIFT",
            "fixed_shift_code": "B_SHIFT",
            "phase_offset": 0,
            "sunday": "NORMAL_REST",
            "saturday_rule": "REST_ON_DOUBLE_REST_WEEK",
            **common,
        },
        {
            "profile_code": "WH_MGMT_A",
            "mode": "OFFICE_CYCLE",
            "attendance_group_type": "WAREHOUSE_MANAGEMENT",
            "schedule_group": "NORMAL_SHIFT",
            "fixed_shift_code": "A_SHIFT",
            "phase_offset": 1,
            "sunday": "NORMAL_REST",
            "saturday_rule": "REST_ON_DOUBLE_REST_WEEK",
            **common,
        },
        {
            "profile_code": "WH_MGMT_B",
            "mode": "OFFICE_CYCLE",
            "attendance_group_type": "WAREHOUSE_MANAGEMENT",
            "schedule_group": "NORMAL_SHIFT",
            "fixed_shift_code": "B_SHIFT",
            "phase_offset": 0,
            "sunday": "NORMAL_REST",
            "saturday_rule": "REST_ON_DOUBLE_REST_WEEK",
            **common,
        },
        {
            "profile_code": "WAREHOUSE_FLOOR",
            "mode": "WEEKLY_REST",
            "attendance_group_type": "WAREHOUSE_BASIC",
            "schedule_group": "NORMAL_SHIFT",
            "fixed_shift_code": "WAREHOUSE_SHIFT",
            "rest_weekday": "SUNDAY",
            **common,
        },
        {
            "profile_code": "WAREHOUSE_TEMU",
            "mode": "WEEKLY_REST",
            "attendance_group_type": "WAREHOUSE_BASIC",
            "schedule_group": "SPECIAL_SHIFT",
            "fixed_shift_code": "TEMU_SHIFT",
            "rest_weekday": "SUNDAY",
            **common,
        },
        {
            "profile_code": "JIT_SUN_MON",
            "mode": "WEEKLY_PARITY_REST",
            "attendance_group_type": "SPECIAL",
            "schedule_group": "SPECIAL_SHIFT",
            "fixed_shift_code": "JIT_DUTY_SHIFT",
            "rest_weekday": "SUNDAY",
            "extra_rest_weekday": "MONDAY",
            "extra_rest_week_parity": 1,
            **common,
        },
        {
            "profile_code": "JIT_SAT_FRI",
            "mode": "WEEKLY_PARITY_REST",
            "attendance_group_type": "SPECIAL",
            "schedule_group": "SPECIAL_SHIFT",
            "fixed_shift_code": "JIT_DUTY_SHIFT",
            "rest_weekday": "SATURDAY",
            "extra_rest_weekday": "FRIDAY",
            "extra_rest_week_parity": 0,
            **common,
        },
        {
            "profile_code": "FINANCE_DUTY",
            "mode": "PENDING",
            "attendance_group_type": "SPECIAL",
            "schedule_group": "SPECIAL_SHIFT",
            "fixed_shift_code": "FINANCE_DUTY_SHIFT",
            "shift_rotation": "FIXED",
            "status": "PENDING",
            "note": "requires business confirmation",
        },
        {
            "profile_code": "WAREHOUSE_SPECIAL_PENDING",
            "mode": "PENDING",
            "attendance_group_type": "WAREHOUSE_BASIC",
            "schedule_group": "SPECIAL_SHIFT",
            "fixed_shift_code": None,
            "shift_rotation": "FIXED",
            "status": "PENDING",
            "note": "requires business confirmation",
        },
        {
            "profile_code": "JIT_PENDING",
            "mode": "PENDING",
            "attendance_group_type": "SPECIAL",
            "schedule_group": "SPECIAL_SHIFT",
            "fixed_shift_code": "JIT_DUTY_SHIFT",
            "shift_rotation": "FIXED",
            "status": "PENDING",
            "note": "requires rest sequence confirmation",
        },
        {
            "profile_code": "SPECIAL_PENDING",
            "mode": "PENDING",
            "attendance_group_type": "SPECIAL",
            "schedule_group": "SPECIAL_SHIFT",
            "fixed_shift_code": None,
            "shift_rotation": "FIXED",
            "status": "PENDING",
            "note": "requires business confirmation",
        },
    ]


def _shifts() -> list[dict]:
    break_ranges = [{"start_time": "12:00", "end_time": "13:30"}]
    definitions = [
        (
            "A_SHIFT",
            "A班",
            "A班",
            "NORMAL",
            False,
            ["OFFICE", "WAREHOUSE_MANAGEMENT"],
        ),
        (
            "B_SHIFT",
            "B班",
            "B班",
            "NORMAL",
            False,
            ["OFFICE", "WAREHOUSE_MANAGEMENT"],
        ),
        (
            "WAREHOUSE_SHIFT",
            "仓库",
            "仓库班",
            "NORMAL",
            False,
            ["WAREHOUSE_BASIC"],
        ),
        (
            "TEMU_SHIFT",
            "temu班次",
            "temu班",
            "SPECIAL",
            False,
            ["WAREHOUSE_BASIC", "OFFICE"],
        ),
        ("IT_A_SHIFT", "IT部A班", "IT部A班", "SPECIAL", True, ["OFFICE"]),
        ("JIT_DUTY_SHIFT", "JIT值班", "JIT值班", "SPECIAL", False, ["OFFICE"]),
        (
            "FINANCE_DUTY_SHIFT",
            "财务值班",
            "财务值班",
            "SPECIAL",
            False,
            ["OFFICE"],
        ),
    ]
    shifts = [
        {
            "shift_code": code,
            "template_name": template_name,
            "display_name": display_name,
            "category": category,
            "start_time": "08:45",
            "end_time": "18:00",
            "break_ranges": break_ranges,
            "cross_day": False,
            "is_rest": False,
            "flexible": flexible,
            "scopes": scopes,
        }
        for code, template_name, display_name, category, flexible, scopes in definitions
    ]
    shifts.append(
        {
            "shift_code": "NORMAL_REST",
            "template_name": "休息",
            "display_name": "正常休息",
            "category": "REST",
            "start_time": None,
            "end_time": None,
            "break_ranges": [],
            "cross_day": False,
            "is_rest": True,
            "flexible": False,
            "scopes": ["ALL"],
        }
    )
    shifts.append(
        {
            "shift_code": "COMP_REST",
            "template_name": "休息",
            "display_name": "调休",
            "category": "REST",
            "start_time": None,
            "end_time": None,
            "break_ranges": [],
            "cross_day": False,
            "is_rest": True,
            "flexible": False,
            "scopes": ["ALL"],
        }
    )
    shifts.append(
        {
            "shift_code": "MAKEUP_WORKDAY",
            "template_name": None,
            "display_name": "补班",
            "category": "REST",
            "start_time": None,
            "end_time": None,
            "break_ranges": [],
            "cross_day": False,
            "is_rest": False,
            "flexible": False,
            "scopes": ["ALL"],
        }
    )
    return shifts


def bootstrap(
    master_path: Path,
    template_dir: Path,
    output_root: Path,
    project_root: Path,
    force: bool = False,
) -> dict:
    output_root = output_root.resolve()
    if output_root.exists() and any(output_root.iterdir()) and not force:
        raise FileExistsError(f"{output_root} is not empty; use --force to replace")
    output_root.mkdir(parents=True, exist_ok=True)
    existing_config = {}
    existing_config_path = output_root / "配置.json"
    if existing_config_path.exists():
        try:
            existing_config = json.loads(existing_config_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            existing_config = {}
    personnel_name_format = existing_config.get(
        "personnel_name_format",
        DEFAULT_PERSONNEL_NAME_FORMAT,
    )
    personnel_name_formats_by_company = existing_config.get(
        "personnel_name_formats_by_company",
        {},
    )
    test_employee_ids = existing_config.get("test_employee_ids", [])

    master_records = _read_master(master_path)
    master_hashes = {"master": sha256_file(master_path)}

    company_names = sorted({record["company_name"] for record in master_records})
    company_by_name = {
        name: {
            "company_id": _company_code(name),
            "name": name,
            "short_name": _short_company(name),
            "status": "ACTIVE",
        }
        for name in company_names
    }

    departments: dict[tuple[str, str], dict] = {}
    for record in master_records:
        company = company_by_name[record["company_name"]]
        key = (company["company_id"], record["company_department_text"])
        departments[key] = {
            "department_id": _stable_id(
                "D", f"{company['company_id']}|{record['company_department_text']}"
            ),
            "company_id": company["company_id"],
            "name": record["raw_department"],
            "parent_department_id": None,
            "department_path": record["company_department_text"],
            "status": "ACTIVE",
        }

    template_infos = []
    all_rows_by_identity: dict[tuple[str, str], list[dict]] = defaultdict(list)
    active_rows_by_identity: dict[tuple[str, str], list[dict]] = defaultdict(list)
    unmatched_template_rows = []

    for path in sorted(template_dir.glob("*.xlsx")):
        if path.name.startswith("~$"):
            continue
        parsed, dates, rows = _read_template_rows(path)
        company_name = next(
            (
                row["company_name"]
                for row in rows.values()
                if row["company_name"] and not row["invalid_name"]
            ),
            "",
        )
        if company_name not in company_by_name:
            unmatched_template_rows.append(
                {"file": path.name, "reason": "company not found"}
            )
            continue
        company = company_by_name[company_name]
        group_type = "WAREHOUSE" if "仓库" in parsed["title"] else "OFFICE"
        template_id = f"TPL_{company['company_id']}_{group_type}"
        allowed = _allowed_values(path)
        template_infos.append(
            {
                "template_id": template_id,
                "company_id": company["company_id"],
                "attendance_group_type": group_type,
                "title": parsed["title"],
                "template_path": path.resolve().relative_to(project_root).as_posix(),
                "template_sha256": sha256_file(path),
                "allowed_values": allowed,
                "layout": {
                    "main_sheet": "排班表",
                    "dictionary_sheet": "sheet2",
                    "title_cell": "A1",
                    "shift_info_cell": "A3",
                    "header_row": 4,
                    "data_start_row": 5,
                    "uid_column": "A",
                    "department_column": "B",
                    "employee_no_column": "C",
                    "name_column": "D",
                    "date_start_column": "E",
                    "not_in_group_strategy": "BLANK_PRESERVE_ROW",
                    "allowed_values_range": f"sheet2!A2:A{max(2, len(allowed) + 1)}",
                },
            }
        )
        master_hashes[path.name] = sha256_file(path)
        for row in rows.values():
            if row["invalid_name"]:
                continue
            key = (company_name, row["core_name"])
            row["template_id"] = template_id
            row["template_title"] = parsed["title"]
            row["dates"] = dates
            all_rows_by_identity[key].append(row)
            if row["active"]:
                active_rows_by_identity[key].append(row)

    template_group_by_id = {
        template["template_id"]: template["attendance_group_type"]
        for template in template_infos
    }

    employees = []
    warnings: list[dict] = []
    for record in sorted(master_records, key=lambda item: (item["company_name"], item["name"])):
        company = company_by_name[record["company_name"]]
        department = departments[(company["company_id"], record["company_department_text"])]
        identity = (record["company_name"], record["name"])
        candidate_rows = all_rows_by_identity.get(identity, [])
        active_rows = active_rows_by_identity.get(identity, [])
        uids = sorted({row["uid"] for row in candidate_rows})
        uid = uids[0] if len(uids) == 1 else None
        if len(uids) > 1:
            warnings.append(
                {
                    "type": "MULTIPLE_UIDS",
                    "company": record["company_name"],
                    "name": record["name"],
                    "uids": uids,
                }
            )

        active_row = active_rows[0] if len(active_rows) == 1 else None
        if len(active_rows) > 1:
            warnings.append(
                {
                    "type": "MULTIPLE_ACTIVE_GROUPS",
                    "company": record["company_name"],
                    "name": record["name"],
                    "templates": [row["template_id"] for row in active_rows],
                }
            )

        dominant_shift_name = None
        template_name_text = record["name"]
        attendance_template_id = None
        if active_row:
            values = [
                value
                for value in active_row["schedule"].values()
                if value and value != "休息"
            ]
            if values:
                dominant_shift_name = Counter(values).most_common(1)[0][0]
            attendance_template_id = active_row["template_id"]

        profile_code, fallback_shift_code = _profile_for_employee(
            record,
            active_row,
            active_row["dates"] if active_row else {},
        )
        fixed_shift_code = SHIFT_CODES.get(dominant_shift_name or "") or fallback_shift_code
        if dominant_shift_name and dominant_shift_name not in SHIFT_CODES:
            warnings.append(
                {
                    "type": "UNKNOWN_TEMPLATE_SHIFT",
                    "company": record["company_name"],
                    "name": record["name"],
                    "shift": dominant_shift_name,
                }
            )

        name_format = personnel_name_formats_by_company.get(
            company["company_id"],
            personnel_name_format,
        )
        template_name_text = _render_personnel_name(
            name_format,
            employee_name=record["name"],
            uid=uid,
            employee_no=None,
            company=company,
            raw_department=record["raw_department"],
            company_department_text=record["company_department_text"],
            source_shift=record["source_shift"],
            actual_shift=record["actual_shift"],
            shift_code=fixed_shift_code,
        )

        profile_status = next(
            (
                profile["status"]
                for profile in _rule_profiles()
                if profile["profile_code"] == profile_code
            ),
            "PENDING",
        )
        employee_schedule_group = _schedule_group(record, dominant_shift_name)
        if attendance_template_id is None:
            schedule_status = "UNASSIGNED"
        elif uid is None or profile_status != "ACTIVE" or fixed_shift_code is None:
            schedule_status = "PENDING_RULE"
        else:
            schedule_status = "SCHEDULABLE"

        employee = {
            "employee_id": _stable_id(
                "EMP",
                f"{uid}|{record['name']}"
                if uid
                else f"{company['company_id']}|{record['name']}",
            ),
            "uid": uid,
            "open_id": None,
            "union_id": None,
            "feishu_user_id": None,
            "feishu_user_id_type": None,
            "basic_batch_user_id": None,
            "employee_no": None,
            "name": record["name"],
            "company_id": company["company_id"],
            "department_id": department["department_id"],
            "company_department_text": record["company_department_text"],
            "template_name_text": template_name_text,
            "source_shift": record["source_shift"],
            "actual_shift_category": record["actual_shift"],
            "rule_profile": profile_code,
            "fixed_shift_code": fixed_shift_code,
            "attendance_template_id": attendance_template_id,
            "attendance_group_type": template_group_by_id.get(attendance_template_id),
            "schedule_group": employee_schedule_group,
            "schedule_status": schedule_status,
            "status": "ACTIVE",
            "effective_from": EFFECTIVE_FROM,
            "effective_to": None,
        }
        employees.append(employee)

    shift_document = {
        "schema_version": SCHEMA_VERSION,
        "shifts": _shifts(),
    }
    rule_document = {
        "schema_version": SCHEMA_VERSION,
        "week_pattern": {
            "week_start": "MONDAY",
            "anchor_monday": ANCHOR_MONDAY,
            "week_types": ["DOUBLE_REST_WEEK", "SINGLE_REST_WEEK"],
        },
        "rule_profiles": _rule_profiles(),
    }
    holiday_document = {
        "schema_version": SCHEMA_VERSION,
        "calendar_version": "TEST-EMPTY-2026-12",
        "days": [],
    }
    override_document = {
        "schema_version": SCHEMA_VERSION,
        "overrides": [],
    }
    configuration = {
        "schema_version": SCHEMA_VERSION,
        "timezone": "Asia/Shanghai",
        "week_start": "MONDAY",
        "cycle_anchor_monday": ANCHOR_MONDAY,
        "default_mode": "DRY_RUN",
        "output_root": "outputs",
        "template_root": "templates/feishu",
        "strict_validation": True,
        "personnel_name_format": personnel_name_format,
        "personnel_name_formats_by_company": personnel_name_formats_by_company,
        "test_employee_ids": test_employee_ids,
    }
    company_document = {
        "schema_version": SCHEMA_VERSION,
        "companies": sorted(
            company_by_name.values(),
            key=lambda item: item["company_id"],
        ),
    }
    department_document = {
        "schema_version": SCHEMA_VERSION,
        "departments": sorted(
            departments.values(),
            key=lambda item: item["department_id"],
        ),
    }
    employee_document = {
        "schema_version": SCHEMA_VERSION,
        "source_version": SOURCE_VERSION,
        "employees": employees,
    }
    template_document = {
        "schema_version": SCHEMA_VERSION,
        "templates": sorted(
            template_infos,
            key=lambda item: item["template_id"],
        ),
    }

    counts = {
        "companies": len(company_names),
        "departments": len(departments),
        "employees": len(employees),
        "schedulable": sum(
            employee["schedule_status"] == "SCHEDULABLE"
            for employee in employees
        ),
        "unassigned": sum(
            employee["schedule_status"] == "UNASSIGNED"
            for employee in employees
        ),
        "pending_rule": sum(
            employee["schedule_status"] == "PENDING_RULE"
            for employee in employees
        ),
        "templates": len(template_infos),
    }
    manifest = {
        "source_version": SOURCE_VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "master_path": master_path.resolve().relative_to(project_root).as_posix(),
        "template_dir": template_dir.resolve().relative_to(project_root).as_posix(),
        "files_sha256": master_hashes,
        "counts": counts,
        "warnings": warnings,
        "unmatched_template_rows": unmatched_template_rows,
    }

    for filename, payload in (
        ("配置.json", configuration),
        ("公司.json", company_document),
        ("部门.json", department_document),
        ("人员.json", employee_document),
        ("班次.json", shift_document),
        ("排班规则.json", rule_document),
        ("节假日.json", holiday_document),
        ("人工调整.json", override_document),
        ("导出模板.json", template_document),
        ("数据源清单.json", manifest),
    ):
        _write_json(output_root / filename, payload)

    return manifest
