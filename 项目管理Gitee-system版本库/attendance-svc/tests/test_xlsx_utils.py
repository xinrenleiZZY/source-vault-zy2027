import os
from pathlib import Path

import pytest
from openpyxl import load_workbook

from attendance_scheduler.xlsx_utils import RawXlsxReader, patch_xlsx_cells


PROJECT_ROOT = Path(".").resolve()
PRIVATE_ROOT = Path(
    os.getenv(
        "ATTENDANCE_DATA_ROOT",
        PROJECT_ROOT / "data/raw",
    )
).resolve()
SOURCE = (
    PRIVATE_ROOT
    / "飞书12月多公司主体排班/桓荣——IT、开发、设计排班.xlsx"
)


@pytest.mark.private
def test_raw_xlsx_patch_preserves_workbook(tmp_path):
    if not SOURCE.exists():
        pytest.fail(
            "私有回归数据未提供："
            f"请检查 ATTENDANCE_DATA_ROOT={PRIVATE_ROOT}",
        )

    output = tmp_path / "output.xlsx"
    patch_xlsx_cells(
        SOURCE,
        output,
        "排班表",
        {"E5": "测试值", "F5": None},
    )
    rows = RawXlsxReader(output).read_sheet("排班表")
    assert rows[5][5] == "测试值"
    assert 6 not in rows[5]
    workbook = load_workbook(output, read_only=True, data_only=True)
    assert workbook.sheetnames == ["排班表", "sheet2"]
    assert workbook["排班表"]["E5"].value == "测试值"
