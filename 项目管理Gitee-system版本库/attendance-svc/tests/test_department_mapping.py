from __future__ import annotations

from hr_attendance_service.department_mapping import canonical_department_name
from hr_attendance_service.worktime.assembler import parse_attendance_day


def test_department_aliases_are_normalized():
    assert canonical_department_name("开发设计") == "亚马逊开发部"
    assert canonical_department_name("开发设计组") == "亚马逊开发部"
    assert canonical_department_name(" AIGC视觉组 ") == "IT部"
    assert canonical_department_name("美工") == "亚马逊运营部"
    assert canonical_department_name("采购部") == "采购部"
    assert canonical_department_name(None) == ""


def test_attendance_day_uses_canonical_department():
    day = parse_attendance_day(
        "C1",
        {
            "user_id": "u1",
            "datas": [
                {"code": "51201", "value": "20261224"},
                {"code": "50101", "value": "张三"},
                {"code": "50102", "value": "开发设计组"},
            ],
        },
    )
    assert day is not None
    assert day.department == "亚马逊开发部"
