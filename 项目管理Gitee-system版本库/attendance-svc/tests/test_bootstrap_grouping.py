from attendance_scheduler.bootstrap import _render_personnel_name, _schedule_group


def test_schedule_group_classification():
    assert (
        _schedule_group(
            {"raw_department": "开发部", "actual_shift": "A班"},
            "A班",
        )
        == "NORMAL_SHIFT"
    )
    assert (
        _schedule_group(
            {"raw_department": "开发部", "actual_shift": "B班"},
            "B班",
        )
        == "NORMAL_SHIFT"
    )
    assert (
        _schedule_group(
            {"raw_department": "仓库部", "actual_shift": "A班"},
            "A班",
        )
        == "NORMAL_SHIFT"
    )
    assert (
        _schedule_group(
            {"raw_department": "仓库部", "actual_shift": "仓库班次"},
            "仓库",
        )
        == "NORMAL_SHIFT"
    )
    assert (
        _schedule_group(
            {"raw_department": "IT信息技术部", "actual_shift": "A班"},
            "IT部A班",
        )
        == "SPECIAL_SHIFT"
    )


def test_personnel_name_format_is_configurable():
    name = _render_personnel_name(
        "{name}-{shift_display}-{company_short}",
        employee_name="张三",
        uid="0000000000000000001",
        employee_no=None,
        company={
            "name": "示例科技有限公司",
            "short_name": "示例",
        },
        raw_department="开发部",
        company_department_text="示例科技有限公司-开发部",
        source_shift="A班",
        actual_shift="A班",
        shift_code="A_SHIFT",
    )
    assert name == "张三-A班-示例"
    assert (
        _schedule_group(
            {"raw_department": "jit运营部", "actual_shift": "特殊班次"},
            "JIT值班",
        )
        == "SPECIAL_SHIFT"
    )
