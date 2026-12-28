from __future__ import annotations

import json
from collections import defaultdict
from dataclasses import replace
from datetime import date, datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import EmployeeSnapshot
from .assembler import build_report, parse_attendance_day
from .form_parser import (
    build_approval_metadata,
    parse_leave_facts,
    parse_makeup_facts,
    parse_overtime_facts,
)
from .models import LeaveFact, MakeupFact, OvertimeFact, PeriodWindow, WorktimeReport
from .source import ApprovalCatalog, FeishuWorktimeSource
from .db_models import WorktimeApprovalBinding
from .repository import (
    ensure_rule_set,
    get_active_scope,
    record_monthly_scope,
    record_raw_snapshot,
    save_calculation_result,
    save_result_sheets,
    upsert_approval_binding,
)
from .sheet_data import build_worktime_sheets

APPROVAL_CATEGORIES = ("leave", "makeup", "overtime")

DEFAULT_WORKTIME_RULES = {
    "standard_start": "08:45",
    "standard_end": "18:00",
    "late_grace_minutes": 15,
    "late_deduction_rate": "4/60",
    "daily_overtime": {
        "normal": "full_hour_after_18",
        "warehouse": "half_hour_after_18",
        "yiwu": "early_plus_late_special",
    },
    "leave": {
        "day_hours": 8,
        "full_day_rounding_for": ["sick", "personal"],
    },
}


class WorktimeService:
    def __init__(
        self,
        *,
        source: FeishuWorktimeSource,
        company_id: str,
        company_name: str,
        timezone_name: str = "Asia/Shanghai",
        session: Session | None = None,
        persist: bool = False,
        created_by: str | None = None,
    ) -> None:
        self.source = source
        self.company_id = company_id
        self.company_name = company_name
        self.timezone_name = timezone_name
        self.session = session
        self.persist = persist
        self.created_by = created_by
        self.snapshot_ids: list[str] = []
        self._period: PeriodWindow | None = None
        if persist and session is None:
            raise ValueError("persist=True requires a database session")
        if persist:
            self.source.snapshot_recorder = self._record_snapshot

    def _record_snapshot(
        self,
        source_type: str,
        source_key: str,
        request_payload: dict[str, Any],
        response_payload: dict[str, Any],
    ) -> None:
        if self._period is None:
            raise RuntimeError("worktime period is not initialized for snapshot recording")
        snapshot, _ = record_raw_snapshot(
            self.session,
            company_id=self.company_id,
            period_start=self._period.start_date,
            period_end=self._period.end_date,
            source_type=source_type,
            source_key=source_key,
            request_payload=request_payload,
            response_payload=response_payload,
        )
        if snapshot.snapshot_id not in self.snapshot_ids:
            self.snapshot_ids.append(snapshot.snapshot_id)

    def preview(
        self,
        *,
        period: PeriodWindow,
        group_ids: list[str] | None = None,
        operator_employee_id: str | None = None,
        approval_codes: dict[str, list[str]] | None = None,
        collect_approvals: bool = True,
    ) -> WorktimeReport:
        if (period.end_date - period.start_date).days + 1 > 31:
            raise ValueError("worktime period must not exceed 31 days")
        self._period = period
        self.snapshot_ids = []
        warnings: list[str] = []
        existing_scope = (
            get_active_scope(
                self.session,
                company_id=self.company_id,
                effective_month=period.start_date,
            )
            if self.persist
            else None
        )
        if existing_scope:
            selected_group_ids = [str(item) for item in existing_scope.group_ids]
            selected_group_names = [str(item) for item in existing_scope.group_names]
            members = {
                str(item["group_id"]): [str(value) for value in item.get("employee_ids", [])]
                for item in existing_scope.members
            }
            groups = [{"group_id": item} for item in selected_group_ids]
        else:
            groups = self.source.list_groups()
            group_name_by_id = {
                str(item.get("group_id")): str(item.get("group_name") or "")
                for item in groups
            }
            selected_group_ids = (
                list(group_ids)
                if group_ids
                else [str(item.get("group_id")) for item in groups if item.get("group_id")]
            )
            missing_groups = [
                group_id for group_id in selected_group_ids if group_id not in group_name_by_id
            ]
            if missing_groups:
                raise ValueError("attendance group not found: " + ", ".join(missing_groups))
            selected_group_names = [group_name_by_id[item] for item in selected_group_ids]
            members = self.source.list_group_members(selected_group_ids)
            warnings.append("scope_from_current_group_members_only")
        member_ids = sorted({item for values in members.values() for item in values})
        if not member_ids:
            raise ValueError("selected attendance groups have no current members")

        operator = operator_employee_id or member_ids[0]
        fields = self.source.stats_fields(period.start_date, period.end_date)
        raw_rows, invalid_users = self.source.query_daily_stats(
            user_ids=member_ids,
            start_date=period.start_date,
            end_date=period.end_date,
            operator_employee_id=operator,
        )
        if invalid_users:
            warnings.append("stats_invalid_users:" + ",".join(invalid_users))
        profiles = self.source.batch_profiles(member_ids)
        try:
            profiles = self.source.enrich_profiles_from_directory(profiles)
        except Exception:
            warnings.append("directory_profile_enrichment_failed")
        local_titles = {
            str(user_id): str(job_title).strip()
            for user_id, job_title in self.session.execute(
                select(
                    EmployeeSnapshot.attendance_user_id,
                    EmployeeSnapshot.job_title,
                ).where(
                    EmployeeSnapshot.company_id == self.company_id,
                    EmployeeSnapshot.attendance_user_id.in_(member_ids),
                    EmployeeSnapshot.job_title.is_not(None),
                )
            ).all()
            if user_id and job_title and str(job_title).strip()
        }
        if local_titles:
            profiles = {
                user_id: replace(
                    profile,
                    job_title=local_titles.get(user_id) or profile.job_title,
                )
                for user_id, profile in profiles.items()
            }
        parsed_days = [
            day
            for row in raw_rows
            if (day := parse_attendance_day(self.company_id, row)) is not None
        ]

        leaves: list[LeaveFact] = []
        makeups: list[MakeupFact] = []
        overtime: list[OvertimeFact] = []
        bindings = _normalize_bindings(approval_codes or {})
        definition_names: dict[str, str] = {}
        if collect_approvals:
            if not bindings:
                persisted_rows = (
                    self.session.scalars(
                        select(WorktimeApprovalBinding).where(
                            WorktimeApprovalBinding.company_id == self.company_id,
                            WorktimeApprovalBinding.status == "ACTIVE",
                        )
                    ).all()
                    if self.persist and self.session is not None
                    else []
                )
                if persisted_rows:
                    loaded_bindings: dict[str, list[str]] = defaultdict(list)
                    for binding in persisted_rows:
                        loaded_bindings[binding.category].append(binding.approval_code)
                        definition_names[binding.approval_code] = binding.definition_name
                    bindings = dict(loaded_bindings)
                else:
                    catalog = self.source.discover_approval_catalog(member_ids)
                    bindings = {
                        key: list(catalog.codes_by_category.get(key, []))
                        for key in APPROVAL_CATEGORIES
                    }
                    definition_names.update(catalog.names_by_code)
            leaves, makeups, overtime, approval_warnings = self._collect_approvals(
                period=period,
                bindings=bindings,
                definition_names=definition_names,
                profiles=profiles,
            )
            warnings.extend(approval_warnings)

        scope = None
        if self.persist:
            scope = existing_scope or record_monthly_scope(
                self.session,
                company_id=self.company_id,
                effective_month=period.start_date,
                group_ids=selected_group_ids,
                group_names=selected_group_names,
                members_by_group=members,
                source_snapshot_ids=list(self.snapshot_ids),
                created_by=self.created_by,
            )
            for category, codes in bindings.items():
                for code in codes:
                    upsert_approval_binding(
                        self.session,
                        company_id=self.company_id,
                        category=category,
                        approval_code=code,
                        definition_name=definition_names.get(code, ""),
                    )
            rule_set = ensure_rule_set(
                self.session,
                company_id=self.company_id,
                rule_code="worktime_default",
                version="v1.0.0",
                effective_from=date(2026, 12, 1),
                rules=DEFAULT_WORKTIME_RULES,
                description="迟到、分类打卡加班、请假换算与审批归集",
                created_by=self.created_by,
            )

        report = build_report(
            company_id=self.company_id,
            company_name=self.company_name,
            period=period,
            group_names=selected_group_names,
            group_members=members,
            profiles=profiles,
            parsed_days=parsed_days,
            leave_facts=leaves,
            makeup_facts=makeups,
            overtime_facts=overtime,
            approval_bindings=bindings,
            generated_at=datetime.now(timezone.utc),
            source_counts={
                "groups": len(groups),
                "selected_groups": len(selected_group_ids),
                "current_group_members": len(member_ids),
                "stats_fields": len(fields),
                "stats_person_days": len(raw_rows),
                "parsed_daily_rows": len(parsed_days),
                "leave_facts": len(leaves),
                "makeup_facts": len(makeups),
                "overtime_facts": len(overtime),
            },
            warnings=warnings,
        )
        if self.persist and scope is not None:
            run = save_calculation_result(
                self.session,
                report=report,
                created_by=self.created_by,
                scope_id=scope.scope_id,
                rule_set_id=rule_set.rule_set_id,
                source_snapshot_ids=list(self.snapshot_ids),
            )
            save_result_sheets(
                self.session,
                run_id=run.run_id,
                sheets=build_worktime_sheets(report),
            )
            report.persisted = True
            report.run_id = run.run_id
            report.scope_id = scope.scope_id
            report.scope_version = scope.scope_version
            report.snapshot_ids = tuple(self.snapshot_ids)
            self.session.commit()
        return report

    def _collect_approvals(
        self,
        *,
        period: PeriodWindow,
        bindings: dict[str, list[str]],
        definition_names: dict[str, str],
        profiles: dict[str, Any],
    ) -> tuple[list[LeaveFact], list[MakeupFact], list[OvertimeFact], list[str]]:
        warnings: list[str] = []
        pending: list[tuple[str, dict[str, Any], list[Any]]] = []
        for category in APPROVAL_CATEGORIES:
            codes = bindings.get(category, [])
            if not codes:
                warnings.append(f"approval_code_missing:{category}")
                continue
            for code in codes:
                if code not in definition_names:
                    definition = self.source.get_approval_definition(code)
                    definition_names[code] = str(definition.get("approval_name") or code)
                instances = self.source.query_approval_instances(
                    approval_code=code,
                    period_start=period.start_date,
                    period_end=period.end_date,
                    timezone_name=self.timezone_name,
                )
                seen: set[str] = set()
                for item in instances:
                    instance = item.get("instance") or {}
                    instance_code = str(instance.get("code") or "").strip()
                    if not instance_code or instance_code in seen:
                        continue
                    seen.add(instance_code)
                    detail = self.source.get_approval_instance(instance_code)
                    if str(detail.get("status") or "") != "APPROVED" or detail.get("reverted"):
                        continue
                    employee_id = str(
                        detail.get("user_id") or instance.get("user_id") or ""
                    ).strip()
                    if not employee_id:
                        warnings.append(f"approval_applicant_missing:{instance_code}")
                        continue
                    form = _parse_form(detail.get("form"))
                    pending.append((category, detail, form))

        actor_ids: set[str] = set()
        for _, detail, _ in pending:
            for task in detail.get("task_list") or []:
                if task.get("user_id"):
                    actor_ids.add(str(task["user_id"]))
            for event in detail.get("timeline") or []:
                if event.get("user_id"):
                    actor_ids.add(str(event["user_id"]))
        actor_profiles = {}
        if actor_ids:
            try:
                actor_profiles = self.source.batch_profiles(sorted(actor_ids))
            except Exception:
                warnings.append("approval_actor_profile_lookup_failed")
        names_by_id = {
            employee_id: profile.name
            for employee_id, profile in {**actor_profiles, **profiles}.items()
        }

        leaves: list[LeaveFact] = []
        makeups: list[MakeupFact] = []
        overtime: list[OvertimeFact] = []
        for category, detail, form in pending:
            employee_id = str(detail.get("user_id") or "").strip()
            instance_code = str(detail.get("instance_code") or "")
            approval = build_approval_metadata(detail, names_by_id)
            kwargs = {
                "company_id": self.company_id,
                "employee_id": employee_id,
                "instance_code": instance_code,
                "serial_number": str(detail.get("serial_number") or ""),
                "status": str(detail.get("status") or ""),
                "approval": approval,
            }
            if category == "leave":
                leaves.extend(parse_leave_facts(form, **kwargs))
            elif category == "makeup":
                facts = parse_makeup_facts(form, **kwargs)
                if not facts:
                    warnings.append(f"makeup_form_unmapped:{instance_code}")
                makeups.extend(facts)
            elif category == "overtime":
                overtime.extend(parse_overtime_facts(form, **kwargs))
        return leaves, makeups, overtime, sorted(set(warnings))


def _parse_form(value: Any) -> list[Any]:
    if isinstance(value, list):
        return value
    if not isinstance(value, str) or not value.strip():
        return []
    try:
        parsed = json.loads(value)
    except json.JSONDecodeError:
        return []
    return parsed if isinstance(parsed, list) else []


def _normalize_bindings(values: dict[str, list[str]]) -> dict[str, list[str]]:
    normalized: dict[str, list[str]] = defaultdict(list)
    for category, codes in values.items():
        key = category.strip().lower()
        if key not in APPROVAL_CATEGORIES:
            raise ValueError(f"unsupported approval category: {category}")
        normalized[key] = list(dict.fromkeys(str(code) for code in codes if code))
    return dict(normalized)
