# -*- coding: utf-8 -*-
"""HCC 3.7.1 T9-C：Web 硬件差异报告表格/资料不完整 + 离职确认提示 + 配件区间滑块/使用人。

依据 docs/HCC-3.7.1-最终整改方案.md E/F/G：
- 报告行固定列头（14%/22%/10%/32%/14%/8%）、序列号省略+title、资料不完整徽标/说明/空态文案；
- 离职确认提示「已回收 N 台设备，并生成 M 份硬件差异报告」；
- 配件页日期区间单组件（双滑块/值/重置/键盘/释放刷新）+ 使用人筛选 + 导出联动；
- 版本 ?v=3.7.1（本轮不升级）。
"""
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[1]
STATIC_DIR = ROOT / "server" / "static"


def read_text(name):
    return (STATIC_DIR / name).read_text(encoding="utf-8")


# ---------------------------------------------------------------- E/F. 硬件差异报告表格
def test_hardware_reports_table_columns_and_incomplete_badge():
    index = read_text("index.html")
    app_js = read_text("app.js")
    css = read_text("styles.css")

    # 固定列头 + 六列比例
    assert "hw-report-colhead" in app_js
    for label in ("设备", "设备序列号", "状态", "摘要", "报告时间", "操作"):
        assert label in app_js, label
    assert "hw-col-actions" in app_js
    assert "grid-template-columns: 14% 22% 10% 32% 14% 8%;" in css
    assert ".hw-report-colhead" in css and ".hw-report-item" in css

    # 序列号：省略 + title 完整值
    assert "hw-report-serial" in app_js
    assert 'title="${escapeHtml(serial)}"' in app_js
    assert ".hw-report-serial" in css
    serial_css = css[css.index(".hw-report-serial"):]
    assert "text-overflow: ellipsis" in serial_css[:600]
    assert "white-space: nowrap" in serial_css[:600]

    # 资料不完整徽标/说明/状态
    assert "hardwareIncompleteBadge" in app_js
    assert "hw-incomplete-tag" in app_js and ".hw-incomplete-tag" in css
    assert "资料不完整" in app_js
    assert "hw-incomplete-note" in app_js and ".hw-incomplete-note" in css
    assert "缺少入职基线或离职快照" in app_js
    assert '<span class="tag hw-incomplete-tag">资料不完整</span>' in app_js
    assert 'value === "资料不完整"' in app_js or '=== "资料不完整"' in app_js
    # 详情/签收单对资料不完整提示
    assert "无法完成完整比对" in app_js
    assert "资料不完整，无差异清单" in app_js

    # 空态新文案（离职确认也会生成）
    assert "HARDWARE_REPORTS_EMPTY_TEXT" in app_js
    assert "员工提交「离职设备归还」或管理员执行「离职确认」后" in app_js
    assert "暂无硬件差异报告。员工提交「离职设备归还」或管理员执行「离职确认」后" in app_js

    # 报告页表格/列表 DOM 仍存在
    assert 'id="hwReportsList"' in index
    assert 'id="hardwareReportModal"' in index


def test_resign_reports_created_hint():
    app_js = read_text("app.js")
    assert "reports_created" in app_js
    assert "reportsCreated" in app_js
    assert "已回收 ${unbound} 台设备，并生成 ${reportsCreated} 份硬件差异报告" in app_js
    # 兼容旧字段/缺失时降级
    assert "已回收 ${unbound} 台设备" in app_js


# ---------------------------------------------------------------- F. 配件区间滑块 + 使用人
def test_parts_date_range_and_employee_picker_dom():
    index = read_text("index.html")
    app_js = read_text("app.js")
    css = read_text("styles.css")

    # 日期区间选择器：trigger/pop/快捷项/双月日历/清空/取消/搜索
    for dom_id in ("partDateRange", "partDateRangeTrigger", "partDateRangeText",
                   "partDateRangePop", "partDateRangeShortcuts",
                   "partDateRangeCalendars", "partDateRangeTitle",
                   "partDateRangeStatus", "partDateRangeClear",
                   "partDateRangeCancel", "partDateRangeApply"):
        assert 'id="%s"' % dom_id in index, dom_id
    for label in ("今日", "昨日", "最近 3 天", "最近 7 天", "最近 45 天",
                  "清空", "取消", "搜索"):
        assert label in index, label
    for shortcut in ("today", "yesterday", "last3", "last7", "last45"):
        assert 'data-range-shortcut="%s"' % shortcut in index, shortcut
    for nav in ("prev-year", "prev-month", "next-month", "next-year"):
        assert 'data-range-nav="%s"' % nav in index, nav
    assert 'role="dialog"' in index and 'aria-haspopup="dialog"' in index
    assert 'type="range"' not in index

    # 使用人可搜索选择器
    for dom_id in ("partEmployeePicker", "partEmployeeInput", "partEmployeeList",
                   "partEmployeePop", "partEmployeeClear", "partEmployeeHint"):
        assert 'id="%s"' % dom_id in index, dom_id
    assert 'role="combobox"' in index and 'aria-autocomplete="list"' in index
    assert "全部使用人" in index

    # JS 覆盖：快捷项/双月/起止/倒序/重新开始/翻月/清空/取消/应用/外部/Esc
    for fn in ("renderPartDateRange", "openPartDateRange", "closePartDateRange",
               "applyPartDateRange", "clearPartDateRangeDraft",
               "selectPartRangeShortcut", "selectPartCalendarDate",
               "shiftPartCalendar", "renderPartCalendar", "monthLabelOf"):
        assert "function %s" % fn in app_js, fn
    assert "renderPartCalendar(view) + renderPartCalendar(next)" in app_js
    assert "addMonthsToDate(view, 1)" in app_js
    assert "addDaysToDate(today, -2)" in app_js
    assert "addDaysToDate(today, -6)" in app_js
    assert "addDaysToDate(today, -44)" in app_js
    assert "addDaysToDate(today, -1)" in app_js
    assert "key < range.draftFrom" in app_js
    assert "range.draftTo = range.draftFrom" in app_js
    assert "!range.draftFrom || (range.draftFrom && range.draftTo)" in app_js
    assert "prev-year" in app_js and "next-year" in app_js
    assert "closePartDateRange(true)" in app_js

    # 使用人搜索/选择/清空/键盘/外部关闭
    for fn in ("partEmployeeFilteredItems", "renderPartEmployeeList",
               "openPartEmployeePicker", "closePartEmployeePicker",
               "selectPartEmployee", "handlePartEmployeeKeydown",
               "partEmployeeDisplayName"):
        assert "function %s" % fn in app_js, fn
    assert "text.includes(query)" in app_js
    assert "item.department || """ in app_js
    assert "ArrowDown" in app_js and "ArrowUp" in app_js
    assert 'event.key === "Enter"' in app_js
    assert "selectPartEmployee(\"\")" in app_js
    assert "!picker.contains(event.target)" in app_js
    assert "!root.contains(event.target)" in app_js
    assert "state.partsEmployeeQuery" in app_js

    # CSS 主题/弹层
    for selector in (".part-daterange-pop", ".part-daterange-shortcuts",
                     ".part-daterange-calendars", ".part-cal-day",
                     ".part-employee-pop", ".part-employee-option",
                     ".part-employee-input"):
        assert selector in css, selector


def test_parts_filters_drive_list_and_export_url():
    app_js = read_text("app.js")
    # 列表与导出共用 partFiltersQuery（part/employee_id/from/to）
    assert app_js.count("partFiltersQuery(true)") == 1
    assert app_js.count("partFiltersQuery(false)") == 1
    assert 'api(`/api/parts-changes?${params.toString()}`)' in app_js
    assert 'fetch(`/api/parts-changes/export.xlsx${query ? "?" + query : ""}`' in app_js
    # 导出按钮/权限/文件名由服务端继续负责
    assert "function exportPartChanges" in app_js


def test_web_versions_still_370():
    index = read_text("index.html")
    assert "/static/styles.css?v=3.7.1" in index
    assert "/static/app.js?v=3.7.1" in index
    assert "?v=3.7.1-boot" not in index

