# -*- coding: utf-8 -*-
"""HCC 3.7.1 配件页：日期区间选择器 + 使用人可搜索选择器 测试同步。

task-55/56/57 范围（纯 Web 静态/JS 源码断言，不依赖浏览器）：
- 日期组件 DOM：trigger/pop/shortcuts(今日/昨日/最近3/7/45天)/双月日历/标题/状态/
  清空/取消/搜索/翻年翻月；旧 partRange 双滑块与 partDateFrom/To 已移除；
- 行为源码：起止选择、倒序交换、选满后重新开始、翻月/翻年、清空草稿、取消恢复、
  搜索应用刷新、外部点击关闭、Esc 优先关闭日期弹层；
- 使用人可搜索选择器：输入按姓名/部门过滤、上下键/Enter/Escape/Tab、选择/清空、
  外部关闭、最多 8 条提示、aria 状态、escapeHtml；
- 列表与导出 URL 组合 part/employee_id/from/to（导出与列表同一 partFiltersQuery）；
- 版本 ?v=3.7.1 无 -boot。
"""
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
STATIC_DIR = ROOT / "server" / "static"


def read_text(name):
    return (STATIC_DIR / name).read_text(encoding="utf-8")


# ---------------------------------------------------------------- 日期区间选择器 DOM
def test_date_range_picker_dom():
    index = read_text("index.html")

    for dom_id in ("partDateRange", "partDateRangeTrigger", "partDateRangeText",
                   "partDateRangePop", "partDateRangeShortcuts",
                   "partDateRangeCalendars", "partDateRangeTitle",
                   "partDateRangeStatus", "partDateRangeClear",
                   "partDateRangeCancel", "partDateRangeApply"):
        assert 'id="%s"' % dom_id in index, dom_id
    assert 'aria-haspopup="dialog"' in index
    assert 'role="dialog"' in index and 'aria-label="日期区间选择"' in index
    # 快捷项
    for shortcut, label in (("today", "今日"), ("yesterday", "昨日"),
                            ("last3", "最近 3 天"), ("last7", "最近 7 天"),
                            ("last45", "最近 45 天")):
        assert 'data-range-shortcut="%s"' % shortcut in index, shortcut
        assert label in index, label
    # 双月日历容器 + 翻年/翻月
    for nav in ("prev-year", "prev-month", "next-month", "next-year"):
        assert 'data-range-nav="%s"' % nav in index, nav
    # 旧双滑块/日期输入已移除
    for old_id in ("partRange", "partRangeFrom", "partRangeTo",
                   "partDateFrom", "partDateTo", "partRangeFill"):
        assert 'id="%s"' % old_id not in index, old_id
    assert 'type="range"' not in index
    # 底部按钮
    assert 'id="partDateRangeClear">清空' in index
    assert 'id="partDateRangeCancel">取消' in index
    assert 'id="partDateRangeApply">搜索' in index


def test_date_range_picker_js_behaviour_source():
    app_js = read_text("app.js")

    for fn in ("renderPartCalendar", "monthLabelOf", "renderPartDateRange",
               "openPartDateRange", "closePartDateRange", "applyPartDateRange",
               "clearPartDateRangeDraft", "selectPartRangeShortcut",
               "selectPartCalendarDate", "shiftPartCalendar"):
        assert "function %s" % fn in app_js, fn

    # 双月：同一个 view 渲染 view 与 view+1
    assert "renderPartCalendar(view) + renderPartCalendar(next)" in app_js
    assert "addMonthsToDate(view, 1)" in app_js
    assert "monthLabelOf(view)} - ${monthLabelOf(next)}" in app_js

    # 快捷项区间：今日/昨日/最近3/7/45
    assert "addDaysToDate(today, -1)" in app_js
    assert "addDaysToDate(today, -2)" in app_js
    assert "addDaysToDate(today, -6)" in app_js
    assert "addDaysToDate(today, -44)" in app_js
    for kind in ('"yesterday"', '"last3"', '"last7"', '"last45"'):
        assert kind in app_js, kind

    # 起止选择 / 倒序交换 / 选满后重新开始
    assert "if (!range.draftFrom || (range.draftFrom && range.draftTo))" in app_js
    assert "else if (key < range.draftFrom)" in app_js
    assert "range.draftTo = range.draftFrom" in app_js
    assert "range.draftFrom = key" in app_js
    assert "range.draftTo = key" in app_js

    # 翻月/翻年
    for nav in ("prev-year", "prev-month", "next-month", "next-year"):
        assert nav in app_js, nav
    assert "addMonthsToDate(view, -12)" in app_js
    assert "addMonthsToDate(view, -1)" in app_js
    assert "addMonthsToDate(view, 1)" in app_js
    assert "addMonthsToDate(view, 12)" in app_js

    # 打开恢复已应用值；取消恢复；应用写 applied + 关闭 + 刷新；清空草稿
    assert "range.draftFrom = range.appliedFrom" in app_js
    assert "range.draftTo = range.appliedTo" in app_js
    assert "range.appliedFrom = range.draftFrom" in app_js
    assert "range.appliedTo = range.draftTo" in app_js
    assert "range.open = false" in app_js
    assert "loadParts();" in app_js
    assert 'range.draftFrom = ""' in app_js and 'range.draftTo = ""' in app_js

    # 触发文案/aria/状态栏
    assert "range.appliedFrom && range.appliedTo" in app_js
    assert "${range.appliedFrom} ~ ${range.appliedTo}" in app_js
    assert '"选择日期"' in app_js
    assert 'setAttribute("aria-expanded"' in app_js
    assert "选择结束日期" in app_js
    assert '"全部日期"' in app_js

    # 快捷项/日历/翻月/清空/取消/应用事件绑定 + 外部点击 + Esc 优先
    assert 'partDateRangeShortcuts.addEventListener("click"' in app_js
    assert 'data-range-shortcut' in app_js
    assert 'partDateRangeCalendars.addEventListener("click"' in app_js
    assert 'data-part-date' in app_js
    assert 'partDateRangePop.addEventListener("click"' in app_js
    assert 'data-range-nav' in app_js
    assert 'partDateRangeClear.addEventListener("click"' in app_js
    assert 'partDateRangeCancel.addEventListener("click"' in app_js
    assert 'partDateRangeApply.addEventListener("click"' in app_js
    assert "!root.contains(event.target)" in app_js
    assert "closePartDateRange(true)" in app_js
    # Esc 时先关日期弹层
    assert "if (partDateRange && partDateRange.open)" in app_js


# ---------------------------------------------------------------- 使用人可搜索选择器
def test_employee_search_picker_dom_and_js():
    index = read_text("index.html")
    app_js = read_text("app.js")
    css = read_text("styles.css")

    for dom_id in ("partEmployeePicker", "partEmployeeInput", "partEmployeeList",
                   "partEmployeePop", "partEmployeeClear", "partEmployeeHint"):
        assert 'id="%s"' % dom_id in index, dom_id
    assert 'role="combobox"' in index and 'aria-autocomplete="list"' in index
    assert 'aria-expanded="false"' in index
    assert 'aria-controls="partEmployeeList"' in index
    assert "全部使用人" in index
    # 旧普通 select 已移除
    assert 'id="partEmployee"' not in index.replace('id="partEmployeePicker"', "")

    for fn in ("partEmployeeDisplayName", "partEmployeeFilteredItems",
               "partEmployeeOptionCount", "renderPartEmployeeList",
               "openPartEmployeePicker", "closePartEmployeePicker",
               "selectPartEmployee", "handlePartEmployeeKeydown",
               "ensurePartsEmployees"):
        assert "function %s" % fn in app_js, fn

    # 输入过滤姓名/部门（小写 includes）
    assert "state.partsEmployeeQuery" in app_js
    assert "text.includes(query)" in app_js
    assert "item.employee_name || item.name" in app_js
    assert "item.department" in app_js
    # 选择/清空/提示/最多 8 条
    assert "selectPartEmployee(item.id)" in app_js
    assert "selectPartEmployee(\"\")" in app_js
    assert "const limit = 8;" in app_js
    assert "未找到匹配的使用人" in app_js
    assert "仅显示前" in app_js
    assert "is-selected" in app_js and "aria-selected" in app_js
    # 键盘
    assert "ArrowDown" in app_js and "ArrowUp" in app_js
    assert 'event.key === "Enter"' in app_js
    assert 'event.key === "Escape"' in app_js
    assert 'event.key === "Tab"' in app_js
    assert "closePartEmployeePicker(true)" in app_js
    # 外部关闭（选择器内部 stopPropagation，document 点击判断 contains）
    assert 'partEmployeePicker.addEventListener("click", event => event.stopPropagation())' in app_js
    assert "!picker.contains(event.target)" in app_js
    # 输入聚焦/点击/输入事件
    assert 'partEmployeeInput.addEventListener("focus"' in app_js
    assert 'partEmployeeInput.addEventListener("input"' in app_js
    assert 'partEmployeeInput.addEventListener("keydown"' in app_js
    assert 'partEmployeeList.addEventListener("click"' in app_js
    assert 'partEmployeeClear.addEventListener("click"' in app_js
    # escapeHtml + CSS
    assert "${escapeHtml(item.employee_name || item.name" in app_js
    assert "${escapeHtml(item.department || \"—\")}" in app_js
    for selector in (".part-employee-picker", ".part-employee-input",
                     ".part-employee-pop", ".part-employee-list",
                     ".part-employee-option", ".part-employee-hint",
                     ".part-employee-clear"):
        assert selector in css, selector


# ---------------------------------------------------------------- 列表/导出 URL 组合
def test_list_and_export_query_combination():
    app_js = read_text("app.js")
    # 同一个 partFiltersQuery 生成 part + employee_id + from + to（列表额外 limit=200）
    assert "function partFiltersQuery(includeLimit)" in app_js
    assert 'params.set("part", part)' in app_js
    assert 'params.set("employee_id", employeeId)' in app_js
    assert 'params.set("from", from)' in app_js
    assert 'params.set("to", to)' in app_js
    assert 'if (includeLimit) params.set("limit", "200")' in app_js
    assert "const from = range.appliedFrom || \"\";" in app_js
    assert "const to = range.appliedTo || \"\";" in app_js
    # 列表请求
    assert 'api(`/api/parts-changes?${params.toString()}`)' in app_js
    # 导出 fetch 用同参数（无 limit）
    assert 'const query = params.toString();' in app_js
    assert 'fetch(`/api/parts-changes/export.xlsx${query ? "?" + query : ""}`' in app_js
    # 选择/应用后都会 loadParts
    assert "selectPartEmployee(item.id)" in app_js and "loadParts();" in app_js
    assert "applyPartDateRange" in app_js and "loadParts();" in app_js


# ---------------------------------------------------------------- 版本
def test_parts_picker_versions_371():
    index = read_text("index.html")
    assert "/static/styles.css?v=3.7.1" in index
    assert "/static/app.js?v=3.7.1" in index
    assert "?v=3.7.1-boot" not in index
