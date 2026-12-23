from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime
from io import BytesIO
from pathlib import Path
from typing import Iterable
from zoneinfo import ZoneInfo

from openpyxl import load_workbook
from openpyxl.styles import Alignment, Border, Color, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from .models import PersonSummary, WorktimeReport, decimal_text
from .rules import calculate_day_policy_overtime, overtime_policy_for, parse_clock_minutes

HEADER_FILL = PatternFill("solid", fgColor="1F4E78")
HEADER_FONT = Font(name="宋体", size=10, bold=True, color="FFFFFF")
BODY_FONT = Font(name="宋体", size=10)
WEEKDAYS = ("星期一", "星期二", "星期三", "星期四", "星期五", "星期六", "星期日")
TEMPLATE_PATH = Path(__file__).resolve().parent / "assets" / "worktime_legacy_template.xlsx"

DAILY_HEADERS = [
    "姓名", "部门", "日期", "星期", "班次", "上班 1 打卡时间", "上班 1 打卡结果",
    "下班 1 打卡时间", "转时间格式", "仓库加班时长", "办公室加班时长", "应出勤天数",
    "应出勤时长(小时)", "休息或未排班天数", "实际出勤天数", "实际出勤时长(小时)",
    "班内工作时长(小时)", "出差天数", "外出时长", "补卡次数", "迟到次数", "严重迟到次数",
    "严重迟到时长(小时)", "早退次数", "早退时长(小时)", "缺勤时长(小时)", "上班缺卡次数",
    "下班缺卡次数", "旷工天数", "病假(小时)", "丧假(天)", "哺乳假(分钟)", "陪产假(天)",
    "亲情陪护假(天)", "婚假(天)", "年假(天)", "调休假(天)", "事假(小时)", "产假(天)",
    "产检假(小时)", "加班总时长(小时)", "加班总时长 - 计加班费(小时)",
    "加班总时长 - 计调休(小时)", "休息日加班(小时)", "节假日加班(小时)", "加班天数",
    "迟到时长(小时)",
]
OVERTIME_HEADERS = [
    "申请编号", "标题", "申请状态", "发起时间", "完成时间", "发起人工号", "发起人 User ID",
    "发起人姓名", "发起人部门", "发起人部门ID", "部门负责人", "历史审批人", "历史办理人",
    "审批记录", "当前处理人", "审批节点", "审批人数", "审批耗时", "加班类型", "开始时间",
    "结束时间", "加班时长", "加班事由", "加班单位", "加班规则", "加班明细", "加班类型",
    "开始时间", "结束时间", "加班时长", "日期类型", "加班人", "附件", "备注",
]
MAKEUP_HEADERS = [
    "申请编号", "标题", "申请状态", "发起时间", "完成时间", "发起人工号", "发起人 User ID",
    "发起人姓名", "发起人部门", "发起人部门ID", "部门负责人", "历史审批人", "历史办理人",
    "审批记录", "当前处理人", "审批节点", "审批人数", "审批耗时", "补卡时间", "补卡事由",
    "异常日期", "异常记录", "备注",
]
LEAVE_HEADERS = [
    "申请编号", "标题", "申请状态", "发起时间", "完成时间", "发起人工号", "发起人 User ID",
    "发起人姓名", "发起人部门", "发起人部门ID", "部门负责人", "历史审批人", "历史办理人",
    "审批记录", "当前处理人", "审批节点", "审批人数", "审批耗时", "假期类型", "开始时间",
    "结束时间", "时长", "请假小时", "请假事由", "请假单位", "上班晚到（分钟）",
    "下班早走（分钟）", "每日休息（小时）", "请假证明", "是否参加孕前检查", "胎儿数量",
    "是否难产", "是否参加婚前检查", "怀孕月数", "亲属类型", "附件", "备注", "假期类型",
    "发起人姓名", "求和项:请假小时",
]
LATE_HEADERS = [
    "姓名", "部门", "日期", "星期", "班次", "上班 1 打卡时间", "上班时间", "迟到分钟",
    "上班 1 打卡结果", "下班 1 打卡时间", *DAILY_HEADERS[11:47], "姓名", "求和项:迟到分钟",
]


def build_summary_workbook(reports: Iterable[WorktimeReport]) -> bytes:
    report_list = list(reports)
    if len(report_list) != 1:
        raise ValueError("legacy review workbook export expects exactly one company")
    report = report_list[0]
    workbook = load_workbook(TEMPLATE_PATH)
    summary = workbook["月汇总"]
    summary.title = _summary_title(report)
    write_daily(workbook["日度考勤"], report)
    write_summary(summary, report)
    write_overtime(workbook["加班"], report)
    write_makeup(workbook["补卡"], report)
    write_leave(workbook["请假"], report)
    write_late(workbook["迟到"], report)
    write_leave_summary(workbook["请假汇总"], report)
    write_late_summary(workbook["迟到汇总"], report)
    write_makeup_summary(workbook["补卡汇总"], report)
    write_gaps(workbook.create_sheet("权限与缺口"), report)
    output = BytesIO()
    workbook.save(output)
    return output.getvalue()


def write_summary(sheet, report: WorktimeReport) -> None:
    sheet["A1"] = "序号"
    sheet["C1"] = "加班时长"
    for column, text in {
        5: "周末加班", 6: "忘打卡", 7: "迟到", 8: "需要扣加班时长（小时）",
        9: "病假时长", 10: "年假时长", 11: "事假时长 ", 12: "产假/陪产假/产检假",
        13: "亲情关怀假期", 14: "丧假", 15: "婚假", 16: "培训加班", 17: "新年调休",
    }.items():
        sheet.cell(1, column, text)
    sheet["B2"], sheet["C2"], sheet["D2"] = "职务", "姓名", "加班时长 "
    for offset, person in enumerate(report.summaries, start=3):
        sheet.cell(offset, 1, f"=ROW()-2")
        values = [
            person.job_title, person.name, _positive(person.overtime_hours),
            _positive(_weekend_hours(person)), _positive_count(person.makeup_count),
            _positive_int(person.late_minutes), _positive(person.late_deduction_hours),
            _positive(person.leave_hours.get("sick")),
            _positive(person.leave_hours.get("annual")),
            _positive(person.leave_hours.get("personal")),
            _positive(person.leave_hours.get("maternity_paternity_prenatal")),
            _positive(person.leave_hours.get("family_care")),
            _positive(person.leave_hours.get("funeral")),
            _positive(person.leave_hours.get("marriage")),
            _positive(person.leave_hours.get("other:培训加班")),
            _positive(person.leave_hours.get("adjustment")),
        ]
        for index, value in enumerate(values, start=2):
            sheet.cell(offset, index, value)
    total_row = len(report.summaries) + 3
    sheet.cell(total_row, 3, "总的加班时长")
    for column in (4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 15, 17):
        letter = get_column_letter(column)
        sheet.cell(total_row, column, f"=SUM({letter}3:{letter}{total_row - 1})")
    _style_body(sheet, 3, total_row)
    _apply_thin_black_border(sheet, total_row, 17)


def write_daily(sheet, report: WorktimeReport) -> None:
    summary_map = {item.employee_id: item for item in report.summaries}
    makeup_by_day: dict[tuple[str, date], int] = defaultdict(int)
    for item in report.makeup_facts:
        if item.remedy_date:
            makeup_by_day[(item.employee_id, item.remedy_date)] += 1
    rows = []
    for day in sorted(report.daily_rows, key=lambda x: (x.name, -x.work_date.toordinal())):
        person = summary_map.get(day.employee_id)
        policy = overtime_policy_for(person.job_title if person else "", day.department, day.name)
        local_ot = calculate_day_policy_overtime(
            policy, start_time=day.start_time, start_result=day.start_result,
            end_time=day.end_time, end_result=day.end_result,
            source_overtime_missing=day.metrics.get("overtime_total") is None,
        )
        late = _late_minutes(day.start_time, day.start_result)
        row = [None] * 47
        row[0:9] = [
            day.name, day.department, day.work_date.isoformat(),
            WEEKDAYS[day.work_date.weekday()], day.shift, day.start_time,
            day.start_result, day.end_time, _formatted_clock(day.end_time),
        ]
        if local_ot is not None:
            row[9 if policy in {"warehouse", "yiwu"} else 10] = _number(local_ot)
        row[12] = _number(day.expected_hours)
        row[14] = 1 if (day.actual_hours or 0) > 0 else 0
        row[15] = _number(day.actual_hours)
        row[19] = makeup_by_day.get((day.employee_id, day.work_date), 0)
        row[20] = 1 if late > 0 else 0
        row[40] = _number(day.overtime_hours)
        row[41] = _number(day.metrics.get("paid_overtime"))
        row[42] = _number(day.metrics.get("comp_overtime"))
        row[43] = _number(day.metrics.get("rest_day_overtime"))
        row[44] = _number(day.metrics.get("holiday_overtime"))
        row[46] = round(late / 60, 2) if late else 0
        rows.append(row)
    _write_rows(sheet, DAILY_HEADERS, rows)


def write_overtime(sheet, report: WorktimeReport) -> None:
    people = {item.employee_id: item for item in report.summaries}
    rows = []
    for item in report.overtime_facts:
        person = people.get(item.employee_id)
        meta = item.approval
        row = [None] * 34
        row[0:3] = [item.serial_number, meta.approval_name or "加班", _status_text(item.status)]
        row[3], row[4] = _display_datetime(meta.created_at), _display_datetime(meta.completed_at)
        row[6:9] = [item.employee_id, person.name if person else "", person.department if person else ""]
        row[9] = meta.department_id or None
        row[11:18] = [
            meta.history_approvers or None, meta.history_handlers or None,
            meta.approval_records or None, meta.current_handlers or None,
            meta.approval_nodes or None, meta.approval_people_count, meta.approval_duration or None,
        ]
        row[18:27] = [
            item.overtime_type, item.start_at.isoformat() if item.start_at else "",
            item.end_at.isoformat() if item.end_at else "", _number(item.hours),
            item.reason, item.unit, None, item.instance_code,
        ]
        row[27:32] = [
            item.overtime_type, item.start_at.date().isoformat() if item.start_at else "",
            item.end_at.date().isoformat() if item.end_at else "", _number(item.hours),
            item.day_type, person.name if person else "",
        ]
        rows.append(row)
    _write_rows(sheet, OVERTIME_HEADERS, rows)


def write_makeup(sheet, report: WorktimeReport) -> None:
    people = {item.employee_id: item for item in report.summaries}
    rows = []
    for item in report.makeup_facts:
        person = people.get(item.employee_id)
        meta = item.approval
        row = [None] * len(MAKEUP_HEADERS)
        row[0:3] = [item.serial_number, meta.approval_name or "补卡", _status_text(item.status)]
        row[3], row[4] = _display_datetime(meta.created_at), _display_datetime(meta.completed_at)
        row[6:9] = [item.employee_id, person.name if person else "", person.department if person else ""]
        row[9] = meta.department_id or None
        row[11:18] = [
            meta.history_approvers or None, meta.history_handlers or None,
            meta.approval_records or None, meta.current_handlers or None,
            meta.approval_nodes or None, meta.approval_people_count, meta.approval_duration or None,
        ]
        remedy = item.remedy_date.isoformat() if item.remedy_date else ""
        row[18] = item.remedy_time or remedy
        row[19] = item.reason or None
        row[20] = remedy
        extra = []
        if item.clock_time:
            extra.append(f"实际打卡时间：{item.clock_time}")
        if item.punch_no:
            extra.append(f"卡序号：{item.punch_no}")
        if item.work_type:
            extra.append(f"工作类型：{item.work_type}")
        row[22] = "；".join(extra) or None
        rows.append(row)
    _write_rows(sheet, MAKEUP_HEADERS, rows)


def write_leave(sheet, report: WorktimeReport) -> None:
    people = {item.employee_id: item for item in report.summaries}
    rows = []
    for item in report.leave_facts:
        person = people.get(item.employee_id)
        meta = item.approval
        row = [None] * len(LEAVE_HEADERS)
        row[0:3] = [item.serial_number, meta.approval_name or "请假", _status_text(item.status)]
        row[3], row[4] = _display_datetime(meta.created_at), _display_datetime(meta.completed_at)
        row[6:9] = [item.employee_id, person.name if person else "", person.department if person else ""]
        row[9] = meta.department_id or None
        row[11:18] = [
            meta.history_approvers or None, meta.history_handlers or None,
            meta.approval_records or None, meta.current_handlers or None,
            meta.approval_nodes or None, meta.approval_people_count, meta.approval_duration or None,
        ]
        row[18:25] = [
            item.leave_type, item.start_at.isoformat() if item.start_at else "",
            item.end_at.isoformat() if item.end_at else "", _number(item.raw_hours),
            _number(item.counted_hours), item.reason, item.unit,
        ]
        row[37:40] = [item.leave_type, person.name if person else "", _number(item.counted_hours)]
        rows.append(row)
    _write_rows(sheet, LEAVE_HEADERS, rows)


def write_late(sheet, report: WorktimeReport) -> None:
    people = {item.employee_id: item for item in report.summaries}
    rows = []
    for day in report.daily_rows:
        minutes = _late_minutes(day.start_time, day.start_result)
        if minutes <= 0:
            continue
        person = people.get(day.employee_id)
        row = [None] * len(LATE_HEADERS)
        row[0:10] = [
            day.name, day.department, day.work_date.isoformat(),
            WEEKDAYS[day.work_date.weekday()], day.shift, day.start_time,
            "08:45:00", minutes, day.start_result, day.end_time,
        ]
        row[10], row[11], row[13], row[14] = 1, _number(day.expected_hours), 1, _number(day.actual_hours)
        row[18], row[44] = 1, round(minutes / 60, 2)
        row[46], row[47] = person.name if person else day.name, minutes
        rows.append(row)
    _write_rows(sheet, LATE_HEADERS, rows)


def write_leave_summary(sheet, report: WorktimeReport) -> None:
    categories = [
        ("病假", "sick", None), ("年假", "annual", None), ("事假", "personal", None),
        ("亲情陪护假", "family_care", None), ("产检假", "maternity_paternity_prenatal", "产检假"),
    ]
    for index, (title, _, _) in enumerate(categories):
        first = index * 2 + 1
        sheet.cell(1, first, title)
    for index, (_, category, raw_type) in enumerate(categories):
        values = _leave_values(report, category, raw_type)
        for offset, (name, hours) in enumerate(values, start=2):
            sheet.cell(offset, index * 2 + 1, name)
            sheet.cell(offset, index * 2 + 2, _number(hours))
    if sheet.max_row >= 2:
        _style_body(sheet, 2, sheet.max_row)


def write_late_summary(sheet, report: WorktimeReport) -> None:
    rows = [[item.name, item.late_minutes] for item in report.summaries if item.late_minutes > 0]
    _write_rows(sheet, ["姓名", "迟到分钟"], rows)


def write_makeup_summary(sheet, report: WorktimeReport) -> None:
    rows = [[item.name, item.makeup_count] for item in report.summaries if item.makeup_count > 0]
    _write_rows(sheet, ["发起人姓名", "计数"], rows)


def write_gaps(sheet, report: WorktimeReport) -> None:
    rows = []
    if "scope_from_current_group_members_only" in report.warnings:
        rows.append(["范围限制", "已离职人员", "未完整枚举", "当前范围来自当前考勤组成员；飞书员工目录不支持按已离职状态2筛选，离职且当前不在组内的人可能遗漏", "保留每月范围快照，并由HR提供历史离职员ID或人事系统作为补充"])
    if "approval_code_missing:overtime" in report.warnings:
        rows.append(["审批配置", "加班审批", "未绑定", "未发现加班审批定义Code；当前只计算每日18点后打卡加班", "管理员提供加班 approval_code 后配置绑定"])
    weekend_missing = all(
        item.approved_weekend_overtime_hours is None
        and item.rest_day_overtime_hours is None
        and item.holiday_overtime_hours is None
        for item in report.summaries
    )
    if weekend_missing:
        rows.append(["数据字段", "周末/节假日加班", "不可用", "当前统计视图未返回休息日、节假日加班字段，且期间内无加班审批事实", "配置完整统计报表操作者或补齐加班审批绑定"])
    rows.extend([
        ["数据字段", "应出勤天数、班内工作、早退、严重迟到、缺卡、旷工、出差、外出等", "当前未返回", "当前统计视图只返回16个字段；这些字段不属于请假/迟到主链路", "如需完整复刻47列日表，需要调整飞书报表视图字段或补充对应审批/统计接口"],
        ["数据字段", "审批发起时间、完成时间、审批记录、部门负责人等", "部分未展开", "当前解析了申请人、类型、起止时间、时长、原因等统计必需字段，未把全部审批动态映射到旧表", "如需完整审批留痕，补充 task_list/timeline 映射"],
        ["能力说明", "外部三方审批", "未启用", "当前请假、补卡均为飞书原生审批；未申请 external approval 权限", "如后续启用三方审批再单独配置"],
    ])
    _write_rows(sheet, ["分类", "项目", "状态", "说明", "处理建议"], rows)


def _leave_values(report: WorktimeReport, category: str, raw_type: str | None):
    totals: dict[str, object] = defaultdict(lambda: 0)
    if raw_type:
        for fact in report.leave_facts:
            if fact.leave_type == raw_type:
                totals[fact.employee_id] += fact.counted_hours
        return sorted(((p.name, totals[p.employee_id]) for p in report.summaries if totals[p.employee_id] > 0), key=lambda x: x[0])
    return sorted(((p.name, p.leave_hours[category]) for p in report.summaries if p.leave_hours.get(category, 0) > 0), key=lambda x: x[0])


def _write_rows(sheet, headers: list[str], rows: list[list[object]]) -> None:
    has_header = sheet.max_row >= 1 and any(
        sheet.cell(1, column).value is not None
        for column in range(1, len(headers) + 1)
    )
    if not has_header:
        sheet.append(headers)
        for cell in sheet[1]:
            cell.fill = HEADER_FILL
            cell.font = HEADER_FONT
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    else:
        for column, header in enumerate(headers, start=1):
            sheet.cell(1, column, header)
    for row in rows:
        sheet.append(row)
    if sheet.max_row >= 2:
        _style_body(sheet, 2, sheet.max_row)
    if not has_header:
        for index, header in enumerate(headers, start=1):
            sheet.column_dimensions[get_column_letter(index)].width = min(max(12, len(header) + 4), 30)
        sheet.freeze_panes = "A2"
        sheet.auto_filter.ref = sheet.dimensions
    elif sheet.title == "日度考勤":
        sheet.auto_filter.ref = f"A1:{get_column_letter(len(headers))}{max(sheet.max_row, 1)}"


def _style_body(sheet, start_row: int, end_row: int) -> None:
    title = sheet.title
    fill = None
    horizontal = "center"
    vertical = "center"
    font_color = None
    if title in {"加班", "补卡", "请假"}:
        font_name, font_size, horizontal = "Microsoft YaHei", 12, "left"
    elif title == "日度考勤":
        font_name, font_size = "Calibri", 12
    elif title == "迟到":
        font_name, font_size = "宋体", 12
    elif title == "请假汇总":
        font_name, font_size = "Calibri", 11
        fill = PatternFill("solid", fgColor=Color(theme=0, tint=-0.15))
        horizontal, vertical, font_color = None, None, Color(theme=1)
    elif title == "迟到汇总":
        font_name, font_size = "Calibri", 11
        fill = PatternFill("solid", fgColor=Color(theme=7, tint=0.8))
        horizontal, vertical, font_color = None, None, Color(theme=1)
    elif title == "补卡汇总":
        font_name, font_size = "Calibri", 11
        fill = PatternFill("solid", fgColor=Color(theme=5, tint=0.8))
        horizontal, vertical, font_color = None, None, Color(theme=1)
    elif title == "权限与缺口":
        font_name, font_size, horizontal = "宋体", 10, "left"
    else:
        font_name, font_size = "等线", 11
        font_color = Color(theme=1)
    for row in sheet.iter_rows(min_row=start_row, max_row=end_row):
        for cell in row:
            cell.font = Font(name=font_name, size=font_size, color=font_color)
            cell.alignment = Alignment(
                horizontal=horizontal,
                vertical=vertical,
                wrap_text=title == "权限与缺口",
            )
            if fill is not None:
                cell.fill = fill


def _apply_thin_black_border(sheet, max_row: int, max_column: int) -> None:
    side = Side(style="thin", color="FF000000")
    border = Border(left=side, right=side, top=side, bottom=side)
    merged = [str(item) for item in sheet.merged_cells.ranges]
    for item in merged:
        sheet.unmerge_cells(item)
    for row in sheet.iter_rows(min_row=1, max_row=max_row, max_col=max_column):
        for cell in row:
            cell.border = border
    for item in merged:
        sheet.merge_cells(item)


def _summary_title(report: WorktimeReport) -> str:
    return f"{report.period.start_date.year}年{report.period.start_date.month}月汇总"


def _weekend_hours(person: PersonSummary):
    api_total = [value for value in (person.rest_day_overtime_hours, person.holiday_overtime_hours) if value is not None]
    return sum(api_total) if api_total else person.approved_weekend_overtime_hours


def _positive(value):
    return _number(value) if value is not None and value > 0 else None


def _positive_int(value: int):
    return value if value > 0 else None


def _positive_count(value: int):
    return value if value > 0 else None


def _number(value) -> int | float | None:
    if value is None:
        return None
    text = decimal_text(value)
    if text is None:
        return None
    return int(text) if "." not in text else float(text)


def _late_minutes(start_time: str, result: str) -> int:
    if result != "迟到":
        return 0
    minutes = parse_clock_minutes(start_time)
    return max(minutes - 525, 0) if minutes is not None else 0


def _formatted_clock(value: str) -> str:
    minutes = parse_clock_minutes(value)
    if minutes is None:
        return ""
    return f"{minutes // 60:02d}:{minutes % 60:02d}:00"


def _display_datetime(value: datetime | None) -> str:
    if value is None:
        return ""
    return value.astimezone(ZoneInfo("Asia/Shanghai")).strftime("%Y-%m-%d %H:%M:%S.%f")


def _status_text(value: str) -> str:
    return {
        "APPROVED": "已同意",
        "PENDING": "审批中",
        "REJECTED": "已拒绝",
        "CANCELED": "已撤回",
        "DELETED": "已删除",
    }.get(str(value or "").upper(), str(value or ""))
