from __future__ import annotations

from datetime import date, datetime, timezone

import pytest
from sqlalchemy import select

from hr_attendance_service.db import Base, Database
from hr_attendance_service.models import AttendanceCompany, FeishuConnector
from hr_attendance_service.worktime.db_models import (
    WorktimeCalculationRun,
    WorktimePersonResult,
    WorktimeMonthlyScope,
    WorktimeRawSnapshot,
    WorktimeResultSheet,
    WorktimeRuleSet,
)
from hr_attendance_service.worktime.models import EmployeeProfile
from hr_attendance_service.worktime.service import WorktimeService
from hr_attendance_service.worktime.source import ApprovalCatalog
from hr_attendance_service.worktime.models import (
    PeriodWindow,
    PersonSummary,
    WorktimeReport,
)
from hr_attendance_service.worktime.repository import (
    create_rule_set,
    record_monthly_scope,
    record_raw_snapshot,
    save_calculation_result,
    upsert_approval_binding,
)
from hr_attendance_service.worktime.router import _connector
from hr_attendance_service.worktime_scheduler import (
    WorktimeRunAlreadyRunningError,
    begin_manual_worktime_run,
    finish_manual_worktime_run,
)


def test_worktime_persistence_keeps_snapshots_scope_versions_and_results():
    database = Database("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(database.engine)
    with database.session_factory() as session:
        snapshot, created = record_raw_snapshot(
            session,
            company_id="C",
            period_start=date(2026, 12, 1),
            period_end=date(2026, 12, 15),
            source_type="attendance_stats",
            request_payload={"stats_type": "daily"},
            response_payload={"data": {"user_datas": []}},
        )
        duplicate, duplicate_created = record_raw_snapshot(
            session,
            company_id="C",
            period_start=date(2026, 12, 1),
            period_end=date(2026, 12, 15),
            source_type="attendance_stats",
            request_payload={"stats_type": "daily"},
            response_payload={"data": {"user_datas": []}},
        )
        assert created is True
        assert duplicate_created is False
        assert duplicate.snapshot_id == snapshot.snapshot_id

        scope = record_monthly_scope(
            session,
            company_id="C",
            effective_month=date(2026, 12, 15),
            group_ids=["G1"],
            group_names=["办公室考勤"],
            members_by_group={"G1": ["E1", "E2"]},
            locked=True,
            created_by="tester",
        )
        same_scope = record_monthly_scope(
            session,
            company_id="C",
            effective_month=date(2026, 12, 1),
            group_ids=["G1"],
            group_names=["办公室考勤"],
            members_by_group={"G1": ["E2", "E1"]},
        )
        assert same_scope.scope_id == scope.scope_id
        assert scope.effective_month == date(2026, 12, 1)
        assert scope.member_count == 2

        january_scope = record_monthly_scope(
            session,
            company_id="C",
            effective_month=date(2027, 1, 1),
            group_ids=["G1"],
            group_names=["办公室考勤"],
            members_by_group={"G1": ["E2"]},
        )
        assert january_scope.effective_month == date(2027, 1, 1)
        assert january_scope.scope_version == 1
        assert scope.members == [
            {
                "group_id": "G1",
                "group_name": "办公室考勤",
                "employee_ids": ["E1", "E2"],
            }
        ]

        rule_set = create_rule_set(
            session,
            company_id="C",
            rule_code="worktime",
            version="2026.12-v1",
            effective_from=date(2026, 12, 1),
            rules={"late_grace_minutes": 15},
            created_by="tester",
            status="PUBLISHED",
        )
        binding = upsert_approval_binding(
            session,
            company_id="C",
            category="leave",
            approval_code="DEF-1",
            definition_name="请假",
        )
        assert binding.approval_code == "DEF-1"

        report = WorktimeReport(
            company_id="C",
            company_name="测试公司",
            period=PeriodWindow(date(2026, 12, 1), date(2026, 12, 15)),
            group_names=("办公室考勤",),
            generated_at=datetime(2026, 12, 17, tzinfo=timezone.utc),
            summaries=(
                PersonSummary(
                    company_id="C",
                    employee_id="E1",
                    name="测试员工",
                    overtime_hours=None,
                ),
            ),
            daily_rows=(),
            leave_facts=(),
            makeup_facts=(),
            overtime_facts=(),
            source_counts={"stats_person_days": 1},
            warnings=("scope_from_current_group_members_only",),
        )
        run = save_calculation_result(
            session,
            report=report,
            created_by="tester",
            scope_id=scope.scope_id,
            rule_set_id=rule_set.rule_set_id,
            source_snapshot_ids=[snapshot.snapshot_id],
        )
        session.commit()

        persisted_run = session.get(WorktimeCalculationRun, run.run_id)
        results = session.scalars(
            select(WorktimePersonResult).where(WorktimePersonResult.run_id == run.run_id)
        ).all()
        snapshots = session.scalars(select(WorktimeRawSnapshot)).all()
        assert persisted_run.status == "PARTIAL"
        assert len(results) == 1
        assert results[0].metrics["overtime_hours"] is None
        assert len(snapshots) == 1


def test_worktime_connector_lookup_accepts_configured_connector_with_sync_error():
    database = Database("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(database.engine)
    with database.session_factory() as session:
        session.add(
            AttendanceCompany(
                company_id="C",
                company_code="C",
                company_name="测试公司",
                status="ACTIVE",
            )
        )
        session.add(
            FeishuConnector(
                connector_id="connector-1",
                company_id="C",
                connector_name="测试机器人",
                app_id="cli-test",
                secret_env="TEST_FEISHU_SECRET",
                capabilities=["attendance"],
                status="ERROR",
                is_default=True,
                last_error="temporary network error",
            )
        )
        session.commit()

        connector = _connector(session, "C", None)

        assert connector.connector_id == "connector-1"


def test_manual_worktime_run_persists_lock_status_and_operator():
    database = Database("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(database.engine)
    period = PeriodWindow(date(2026, 12, 1), date(2026, 12, 31))
    with database.session_factory() as session:
        job = begin_manual_worktime_run(
            session,
            company_id="C1",
            company_name="测试公司",
            period_start=period.start_date,
            period_end=period.end_date,
            operator_uid="u-hr",
            operator_name="人事专员",
        )
        assert job.status == "RUNNING"
        assert job.trigger_type == "MANUAL"
        assert job.operator_name == "人事专员"
        with pytest.raises(WorktimeRunAlreadyRunningError):
            begin_manual_worktime_run(
                session,
                company_id="C1",
                company_name="测试公司",
                period_start=period.start_date,
                period_end=period.end_date,
                operator_uid="u-other",
                operator_name="其他用户",
            )
        report = WorktimeReport(
            company_id="C1",
            company_name="测试公司",
            period=period,
            group_names=("办公室考勤",),
            generated_at=datetime(2026, 12, 31, tzinfo=timezone.utc),
            summaries=(PersonSummary(company_id="C1", employee_id="E1", name="张三"),),
            daily_rows=(),
            leave_facts=(),
            makeup_facts=(),
            overtime_facts=(),
            run_id="manual-result-1",
        )
        finished = finish_manual_worktime_run(
            session,
            run_id=job.id,
            company_name="测试公司",
            report=report,
            previous={},
        )
        assert finished is not None
        assert finished.status == "SUCCESS"
        assert finished.current_people == 1
        assert finished.added_people == 1
        assert finished.operator_uid == "u-hr"


class FakeWorktimeSource:
    def __init__(self):
        self.snapshot_recorder = None
        self.group_calls = 0
        self.member_calls = 0

    def _record(self, source_type, payload):
        if self.snapshot_recorder:
            self.snapshot_recorder(source_type, "all", {}, payload)

    def list_groups(self):
        self.group_calls += 1
        result = [{"group_id": "G1", "group_name": "办公室考勤"}]
        self._record("attendance_groups", {"group_list": result})
        return result

    def list_group_members(self, _group_ids):
        self.member_calls += 1
        result = {"G1": ["E1", "E2"]}
        self._record("members", {"members": result})
        return result

    def stats_fields(self, _start, _end):
        self._record("stats_fields", {"fields": []})
        return []

    def query_daily_stats(self, **_kwargs):
        rows = [
            {
                "user_id": "E1",
                "name": "张三",
                "datas": [
                    {"code": "51201", "value": "20261201"},
                    {"code": "51203", "value": "办公室考勤"},
                    {"code": "51502-1-1", "value": "08:45"},
                    {"code": "51503-1-1", "value": "正常"},
                    {"code": "51502-1-2", "value": "20:00"},
                    {"code": "51503-1-2", "value": "正常"},
                ],
            }
        ]
        self._record("stats", {"user_datas": rows})
        return rows, []

    def batch_profiles(self, _ids):
        return {"E1": EmployeeProfile("E1", "E1", "张三")}

    def enrich_profiles_from_directory(self, profiles):
        return profiles

    def discover_approval_catalog(self, _ids):
        return ApprovalCatalog()


def test_service_persists_scope_snapshots_run_results_and_reuses_frozen_scope():
    database = Database("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(database.engine)
    period = PeriodWindow(date(2026, 12, 1), date(2026, 12, 15))
    with database.session_factory() as session:
        source = FakeWorktimeSource()
        service = WorktimeService(
            source=source,
            company_id="C",
            company_name="测试公司",
            session=session,
            persist=True,
            created_by="tester",
        )
        first = service.preview(period=period, collect_approvals=False)
        assert first.persisted is True
        assert first.run_id and first.scope_id
        assert first.scope_version == 1
        assert len(first.snapshot_ids) >= 4
        assert source.group_calls == 1
        assert source.member_calls == 1
        assert session.query(WorktimeResultSheet).count() == 10

        second_source = FakeWorktimeSource()
        second_service = WorktimeService(
            source=second_source,
            company_id="C",
            company_name="测试公司",
            session=session,
            persist=True,
            created_by="tester",
        )
        second = second_service.preview(period=period, collect_approvals=False)
        assert second.scope_id == first.scope_id
        assert second.scope_version == 1
        assert source.group_calls == 1
        assert second_source.group_calls == 0
        assert {item.employee_id for item in second.summaries} == {"E1"}
        assert session.query(WorktimeMonthlyScope).count() == 1
        assert session.query(WorktimeRuleSet).count() == 1
        assert session.query(WorktimeRawSnapshot).count() >= 4
        assert session.query(WorktimeCalculationRun).count() == 2
        assert session.query(WorktimePersonResult).count() >= 2
        assert session.query(WorktimeResultSheet).count() == 20
