import os
from pathlib import Path

import pytest

from attendance_scheduler.bootstrap import bootstrap
from attendance_scheduler.exporter import FeishuTemplateExporter
from attendance_scheduler.json_repository import JsonRepository
from attendance_scheduler.reporter import compare_against_reference
from attendance_scheduler.rule_engine import ScheduleEngine
from attendance_scheduler.validator import (
    has_errors,
    validate_assignments,
    validate_bundle,
)
from attendance_scheduler.xlsx_utils import RawXlsxReader


PROJECT_ROOT = Path(".").resolve()
PRIVATE_ROOT = Path(
    os.getenv(
        "ATTENDANCE_DATA_ROOT",
        PROJECT_ROOT / "data/raw",
    )
).resolve()
MASTER = PRIVATE_ROOT / "全部同事对应部门以及班次和规则2026.11.27.xlsx"
TEMPLATES = PRIVATE_ROOT / "飞书12月多公司主体排班"


@pytest.mark.private
def test_full_december_pipeline_matches_reference(tmp_path):
    if not MASTER.exists() or not TEMPLATES.exists():
        pytest.fail(
            "私有回归数据未提供："
            f"请检查 ATTENDANCE_DATA_ROOT={PRIVATE_ROOT}",
        )

    data_root = tmp_path / "data"
    output_root = tmp_path / "outputs"
    manifest = bootstrap(
        MASTER,
        TEMPLATES,
        data_root,
        PROJECT_ROOT,
        force=True,
    )
    assert manifest["counts"]["employees"] == 90
    assert manifest["counts"]["schedulable"] == 66

    bundle = JsonRepository(data_root).load()
    issues = validate_bundle(bundle, PROJECT_ROOT)
    assert not has_errors(issues)

    assignments, engine_issues = ScheduleEngine(bundle).generate("2026-12")
    assignments_issues = validate_assignments(bundle, assignments)
    assert not has_errors(engine_issues + assignments_issues)
    assert len(assignments) == 2046

    comparison = compare_against_reference(
        bundle,
        assignments,
        PROJECT_ROOT,
        tmp_path / "compare.csv",
    )
    assert comparison["total_mismatched_cells"] == 0

    exported = FeishuTemplateExporter(bundle, PROJECT_ROOT).export_month(
        "2026-12",
        assignments,
        output_root,
    )
    assert len(exported) == 5

    member = next(
        employee
        for employee in bundle.employees.employees
        if employee.schedule_status == "SCHEDULABLE" and employee.uid
    )
    found_name = None
    for output in exported:
        rows = RawXlsxReader(output).read_sheet("排班表")
        row = next(
            (
                row
                for row, cells in rows.items()
                if row >= 5 and cells.get(1) == member.uid
            ),
            None,
        )
        if row:
            found_name = rows[row].get(4)
            break
    assert found_name == member.template_name_text
