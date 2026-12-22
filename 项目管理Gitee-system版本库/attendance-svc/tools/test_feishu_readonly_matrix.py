from __future__ import annotations

import json
import os
import sys
import time
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from feishu_api.app_registry import load_app_registry
from feishu_api.attendance import AttendanceApi
from feishu_api.client import FeishuClient


TIMEZONE = ZoneInfo("Asia/Shanghai")


def load_env() -> dict[str, str]:
    values: dict[str, str] = dict(os.environ)
    path = ROOT / "deploy/.env"
    if not path.exists():
        return values
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        if "=" not in line or line.lstrip().startswith("#"):
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip()
    return values


def date_number(day: date) -> int:
    return int(day.strftime("%Y%m%d"))


def error_item(exc: Exception) -> dict:
    return {
        "type": type(exc).__name__,
        "message": str(exc)[:1500],
    }


def test_company(
    connector: dict,
    app,
    *,
    day_from: date,
    day_to: date,
) -> dict:
    result = {
        "company_id": connector["company_id"],
        "connector_id": connector["connector_id"],
        "connector_name": connector["connector_name"],
        "app_id": app.app_id,
        "t0_token": {"ok": False},
        "t1_groups": {"ok": False},
        "t2_members": {"ok": False},
        "t3_shifts": {"ok": False},
        "t4_schedules": {"ok": False},
    }
    client = FeishuClient(app, timeout_seconds=30)
    api = AttendanceApi(client)
    try:
        client.tenant_access_token()
        result["t0_token"] = {"ok": True}
    except Exception as exc:
        result["t0_token"] = {"ok": False, "error": error_item(exc)}
        return result

    groups: list[dict] = []
    try:
        groups = api.list_groups()
        group_details: list[dict] = []
        group_detail_errors: list[dict] = []
        for group in groups:
            group_id = str(group.get("group_id") or "")
            try:
                detail = api.get_group(group_id)
                group_details.append(
                    {
                        "group_id": group_id,
                        "group_name": group.get("group_name") or detail.get("group_name"),
                        "detail_loaded": True,
                    }
                )
            except Exception as exc:
                group_detail_errors.append(
                    {"group_id": group_id, **error_item(exc)}
                )
        result["t1_groups"] = {
            "ok": not group_detail_errors,
            "group_count": len(groups),
            "groups": group_details,
            "detail_error_count": len(group_detail_errors),
            "errors": group_detail_errors[:10],
        }
    except Exception as exc:
        result["t1_groups"] = {"ok": False, "error": error_item(exc)}

    group_users: dict[str, list[dict]] = {}
    member_errors: list[dict] = []
    for group in groups:
        group_id = str(group.get("group_id") or "")
        try:
            group_users[group_id] = api.list_group_users(group_id)
        except Exception as exc:
            member_errors.append(
                {
                    "group_id": group_id,
                    "group_name": group.get("group_name"),
                    **error_item(exc),
                }
            )
    t2_blocked = not groups
    result["t2_members"] = {
        "ok": not t2_blocked and not member_errors,
        "blocked_by": "T1_NO_GROUPS" if t2_blocked else None,
        "group_count": len(groups),
        "groups_with_members": sum(bool(items) for items in group_users.values()),
        "unique_user_count": len(
            {
                str(item.get("user_id"))
                for items in group_users.values()
                for item in items
                if item.get("user_id")
            }
        ),
        "per_group_counts": {
            group_id: len(items) for group_id, items in group_users.items()
        },
        "error_count": len(member_errors),
        "errors": member_errors[:10],
    }

    shifts: list[dict] = []
    try:
        shifts = api.list_shifts()
        shift_details = []
        shift_errors = []
        for shift in shifts:
            shift_id = str(shift.get("shift_id") or "")
            try:
                detail = api.get_shift(shift_id)
                shift_details.append(
                    {
                        "shift_id": shift_id,
                        "shift_name": shift.get("shift_name")
                        or detail.get("shift_name"),
                        "detail_loaded": True,
                    }
                )
            except Exception as exc:
                shift_errors.append(
                    {"shift_id": shift_id, **error_item(exc)}
                )
        result["t3_shifts"] = {
            "ok": not shift_errors,
            "shift_count": len(shifts),
            "shifts": shift_details,
            "detail_error_count": len(shift_errors),
            "errors": shift_errors[:10],
        }
    except Exception as exc:
        result["t3_shifts"] = {"ok": False, "error": error_item(exc)}

    schedule_errors: list[dict] = []
    schedule_counts: dict[str, int] = {}
    schedule_rows = 0
    for group in groups:
        group_id = str(group.get("group_id") or "")
        user_ids = [
            str(item.get("user_id"))
            for item in group_users.get(group_id, [])
            if item.get("user_id")
        ]
        if not user_ids:
            schedule_counts[group_id] = 0
            continue
        try:
            schedules: list[dict] = []
            for offset in range(0, len(user_ids), 50):
                schedules.extend(
                    api.query_schedules(
                        group_id=group_id,
                        user_ids=user_ids[offset : offset + 50],
                        check_date_from=date_number(day_from),
                        check_date_to=date_number(day_to),
                    )
                )
            schedule_counts[group_id] = len(schedules)
            schedule_rows += len(schedules)
        except Exception as exc:
            schedule_errors.append(
                {
                    "group_id": group_id,
                    "group_name": group.get("group_name"),
                    "user_count": len(user_ids),
                    **error_item(exc),
                }
            )
    result["t4_schedules"] = {
        "ok": bool(groups) and not schedule_errors,
        "blocked_by": "T1_NO_GROUPS" if not groups else None,
        "date_from": day_from.isoformat(),
        "date_to": day_to.isoformat(),
        "queried_group_count": len(groups),
        "schedule_row_count": schedule_rows,
        "per_group_counts": schedule_counts,
        "error_count": len(schedule_errors),
        "errors": schedule_errors[:10],
    }
    return result


def main() -> int:
    env = load_env()
    registry = load_app_registry(ROOT / "config/feishu_apps.json")
    connectors = json.loads(
        (ROOT / "config/feishu_connectors.json").read_text(encoding="utf-8")
    )["connectors"]
    today = datetime.now(TIMEZONE).date()
    day_from = today.replace(day=1)
    if today.month == 12:
        day_to = today.replace(year=today.year + 1, month=1, day=1)
    else:
        day_to = today.replace(month=today.month + 1, day=1)
    day_to = date.fromordinal(day_to.toordinal() - 1)

    results = []
    for connector in connectors:
        app = registry.get(connector["app_key"])
        if not env.get(app.secret_env):
            results.append(
                {
                    "company_id": connector["company_id"],
                    "connector_id": connector["connector_id"],
                    "connector_name": connector["connector_name"],
                    "app_id": app.app_id,
                    "t0_token": {
                        "ok": False,
                        "error": {
                            "type": "MissingSecret",
                            "message": f"missing env {app.secret_env}",
                        },
                    },
                }
            )
            continue
        old_value = os.environ.get(app.secret_env)
        os.environ[app.secret_env] = env[app.secret_env]
        try:
            results.append(
                test_company(
                    connector,
                    app,
                    day_from=day_from,
                    day_to=day_to,
                )
            )
        finally:
            if old_value is None:
                os.environ.pop(app.secret_env, None)
            else:
                os.environ[app.secret_env] = old_value
        time.sleep(0.3)

    summary = {
        "tested_at": datetime.now(TIMEZONE).isoformat(),
        "scope": ["T0", "T1", "T2", "T3", "T4"],
        "write_operations_called": False,
        "date_range": {"from": day_from.isoformat(), "to": day_to.isoformat()},
        "companies": results,
    }
    output = ROOT / "outputs/feishu_api" / f"readonly_matrix_{today:%Y%m%d}.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    compact = [
        {
            "company_id": item["company_id"],
            "connector_name": item["connector_name"],
            "T0": item.get("t0_token", {}).get("ok"),
            "T1": {
                "ok": item.get("t1_groups", {}).get("ok"),
                "groups": item.get("t1_groups", {}).get("group_count"),
            },
            "T2": {
                "ok": item.get("t2_members", {}).get("ok"),
                "users": item.get("t2_members", {}).get("unique_user_count"),
            },
            "T3": {
                "ok": item.get("t3_shifts", {}).get("ok"),
                "shifts": item.get("t3_shifts", {}).get("shift_count"),
            },
            "T4": {
                "ok": item.get("t4_schedules", {}).get("ok"),
                "schedules": item.get("t4_schedules", {}).get("schedule_row_count"),
                "errors": item.get("t4_schedules", {}).get("error_count"),
            },
        }
        for item in results
    ]
    print(json.dumps({"output": str(output), "summary": compact}, ensure_ascii=False, indent=2))
    return 0 if all(
        item.get(stage, {}).get("ok")
        for item in results
        for stage in (
            "t0_token",
            "t1_groups",
            "t2_members",
            "t3_shifts",
            "t4_schedules",
        )
    ) else 2


if __name__ == "__main__":
    raise SystemExit(main())
