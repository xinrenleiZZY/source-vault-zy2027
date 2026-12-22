"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import Modal from "@/components/Modal";
import { useCompanies } from "@/components/useCompanies";
import {
  api,
  type CalendarDate,
  type Employee,
  type Schedule,
  type Shift,
} from "@/lib/attendance-api";

const WEEKDAY_LABELS = ["日", "一", "二", "三", "四", "五", "六"];
const CHINESE_DIGITS = ["零", "一", "二", "三", "四", "五", "六", "七", "八", "九"];
const lunarFormatter = new Intl.DateTimeFormat("zh-CN-u-ca-chinese", {
  month: "long",
  day: "numeric",
});

const sourceLabels: Record<string, string> = {
  BASE_RULE: "周期规则",
  HOLIDAY_OVERRIDE: "节假日覆盖",
  MAKEUP_OVERRIDE: "调休补班",
  COMPANY_SPECIAL_OVERRIDE: "规则特殊日期",
  MANUAL_OVERRIDE: "人工调整",
};

const calendarTypeLabels: Record<CalendarDate["day_type"], string> = {
  STATUTORY_HOLIDAY: "法定节假日",
  COMPANY_HOLIDAY: "公司假日",
  MAKEUP_WORKDAY: "调休补班",
};

function localMonth(value = new Date()) {
  return `${value.getFullYear()}-${String(value.getMonth() + 1).padStart(
    2,
    "0",
  )}`;
}

function localDate(value = new Date()) {
  return `${localMonth(value)}-${String(value.getDate()).padStart(2, "0")}`;
}

function futureMonths(count: number) {
  const now = new Date();
  return Array.from({ length: count }, (_, index) => {
    const value = new Date(now.getFullYear(), now.getMonth() + index, 1);
    return localMonth(value);
  });
}

function monthLabel(value: string) {
  const [year, month] = value.split("-");
  return `${year} 年 ${Number(month)} 月`;
}

function calendarCells(month: string) {
  const [year, monthNumber] = month.split("-").map(Number);
  const first = new Date(year, monthNumber - 1, 1);
  const start = new Date(year, monthNumber - 1, 1 - first.getDay());
  return Array.from({ length: 42 }, (_, index) => {
    const value = new Date(
      start.getFullYear(),
      start.getMonth(),
      start.getDate() + index,
    );
    return {
      day: value.getDate(),
      iso: `${value.getFullYear()}-${String(value.getMonth() + 1).padStart(
        2,
        "0",
      )}-${String(value.getDate()).padStart(2, "0")}`,
      outside: value.getMonth() !== monthNumber - 1,
    };
  });
}

function monthDayCount(month: string) {
  const [year, monthNumber] = month.split("-").map(Number);
  return new Date(year, monthNumber, 0).getDate();
}

function weekdayLabel(value: string) {
  return `周${WEEKDAY_LABELS[new Date(`${value}T00:00:00`).getDay()]}`;
}

function lunarDayLabel(day: number) {
  if (day <= 10) return `初${day === 10 ? "十" : CHINESE_DIGITS[day]}`;
  if (day < 20) return `十${CHINESE_DIGITS[day - 10]}`;
  if (day === 20) return "二十";
  if (day < 30) return `廿${CHINESE_DIGITS[day - 20]}`;
  return "三十";
}

function lunarLabel(value: string) {
  const parts = lunarFormatter.formatToParts(
    new Date(`${value}T12:00:00`),
  );
  const month = parts.find((item) => item.type === "month")?.value || "";
  const day = Number(
    parts.find((item) => item.type === "day")?.value || "0",
  );
  return `${month}${day ? lunarDayLabel(day) : ""}`;
}

function forcedLabel(schedule?: Schedule) {
  if (
    schedule &&
    [
      "HOLIDAY_OVERRIDE",
      "MAKEUP_OVERRIDE",
      "COMPANY_SPECIAL_OVERRIDE",
      "MANUAL_OVERRIDE",
    ].includes(schedule.day_source)
  ) {
    return schedule.day_state === "REST" ? "休" : "班";
  }
  return "";
}

function forcedTone(schedule: Schedule, calendarItem?: CalendarDate) {
  if (!forcedLabel(schedule)) return "";
  if (schedule.day_source === "MAKEUP_OVERRIDE") return "makeup";
  if (schedule.day_source === "HOLIDAY_OVERRIDE" && calendarItem) {
    return calendarItem.day_type === "COMPANY_HOLIDAY"
      ? "company"
      : "statutory";
  }
  if (schedule.day_source === "MANUAL_OVERRIDE") return "manual";
  return "special";
}

function departmentValue(employee: Employee) {
  return employee.department_name || employee.department_id || "未分部门";
}

export default function Overview() {
  const { companies, companyId, setCompanyId, loading, error, setError } =
    useCompanies();
  const coverage = useMemo(() => futureMonths(13), []);
  const [summary, setSummary] = useState<Record<string, unknown> | null>(null);
  const [employees, setEmployees] = useState<Employee[]>([]);
  const [shifts, setShifts] = useState<Shift[]>([]);
  const [schedules, setSchedules] = useState<Schedule[]>([]);
  const [calendarItems, setCalendarItems] = useState<CalendarDate[]>([]);
  const [employeeId, setEmployeeId] = useState("");
  const [departmentFilter, setDepartmentFilter] = useState("");
  const [employeeQuery, setEmployeeQuery] = useState("");
  const [selectedMonth, setSelectedMonth] = useState(coverage[0]);
  const [selectedDate, setSelectedDate] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [message, setMessage] = useState("");

  useEffect(() => {
    if (!companyId) return;
    let cancelled = false;
    setBusy(true);
    setError("");
    setSchedules([]);
    const load = async () => {
      const [overview, employeeItems, shiftItems, calendarDateItems, groups] =
        await Promise.all([
          api.overview(companyId),
          api.employees(companyId, true),
          api.shifts(companyId),
          api.calendar(companyId).catch(() => []),
          Promise.all(coverage.map((month) => api.schedules(companyId, month))),
        ]);
      if (cancelled) return;
      setSummary(overview);
      setEmployees(employeeItems);
      setShifts(shiftItems);
      setCalendarItems(calendarDateItems);
      setSchedules(groups.flat());
      setEmployeeId((current) =>
        employeeItems.some((item) => item.attendance_employee_id === current)
          ? current
          : employeeItems[0]?.attendance_employee_id || "",
      );
    };
    load()
      .catch((exc) => {
        if (!cancelled) {
          setError(
            exc instanceof Error ? exc.message : "未来排班总览加载失败",
          );
        }
      })
      .finally(() => {
        if (!cancelled) setBusy(false);
      });
    return () => {
      cancelled = true;
    };
  }, [companyId, coverage, setError]);

  const departments = useMemo(
    () => [...new Set(employees.map(departmentValue))].sort(),
    [employees],
  );
  const filteredEmployees = useMemo(() => {
    const keyword = employeeQuery.trim().toLowerCase();
    return employees.filter((employee) => {
      if (
        departmentFilter &&
        departmentValue(employee) !== departmentFilter
      ) {
        return false;
      }
      if (!keyword) return true;
      return [
        employee.employee_name,
        employee.employee_no,
        employee.attendance_employee_id,
        employee.personnel_group_code,
        departmentValue(employee),
      ]
        .filter(Boolean)
        .some((value) => String(value).toLowerCase().includes(keyword));
    });
  }, [departmentFilter, employeeQuery, employees]);

  useEffect(() => {
    if (
      !filteredEmployees.some(
        (employee) =>
          employee.attendance_employee_id === employeeId,
      )
    ) {
      setEmployeeId(
        filteredEmployees[0]?.attendance_employee_id || "",
      );
    }
  }, [employeeId, filteredEmployees]);

  const selectedEmployee = employees.find(
    (item) => item.attendance_employee_id === employeeId,
  );
  const employeeSchedules = useMemo(
    () =>
      schedules
        .filter((item) => item.attendance_employee_id === employeeId)
        .sort((left, right) => left.work_date.localeCompare(right.work_date)),
    [employeeId, schedules],
  );
  const scheduleByDate = useMemo(
    () => new Map(employeeSchedules.map((item) => [item.work_date, item])),
    [employeeSchedules],
  );
  const calendarByDate = useMemo(
    () => new Map(calendarItems.map((item) => [item.work_date, item])),
    [calendarItems],
  );
  const shiftNames = useMemo(
    () =>
      Object.fromEntries(
        shifts.map((item) => [item.shift_id, item.shift_name]),
      ),
    [shifts],
  );
  const monthCounts = useMemo(() => {
    const counts = new Map<string, number>();
    employeeSchedules.forEach((item) => {
      const key = item.work_date.slice(0, 7);
      counts.set(key, (counts.get(key) || 0) + 1);
    });
    return counts;
  }, [employeeSchedules]);
  const stats = useMemo(
    () => ({
      work: employeeSchedules.filter((item) => item.day_state === "WORK")
        .length,
      rest: employeeSchedules.filter((item) => item.day_state === "REST")
        .length,
      forced: employeeSchedules.filter((item) => Boolean(forcedLabel(item)))
        .length,
      forcedRest: employeeSchedules.filter(
        (item) => forcedLabel(item) === "休",
      ).length,
      forcedWork: employeeSchedules.filter(
        (item) => forcedLabel(item) === "班",
      ).length,
      coveredMonths: monthCounts.size,
    }),
    [employeeSchedules, monthCounts],
  );
  const monthStats = useMemo(() => {
    const entries = employeeSchedules.filter((item) =>
      item.work_date.startsWith(selectedMonth),
    );
    const conflicts = entries.filter((item) => {
      const calendarItem = calendarByDate.get(item.work_date);
      if (!calendarItem) return false;
      if (
        ["STATUTORY_HOLIDAY", "COMPANY_HOLIDAY"].includes(
          calendarItem.day_type,
        )
      ) {
        return item.day_state === "WORK";
      }
      if (calendarItem.day_type === "MAKEUP_WORKDAY") {
        return item.day_state === "REST";
      }
      return false;
    }).length;
    return {
      work: entries.filter((item) => item.day_state === "WORK").length,
      rest: entries.filter((item) => item.day_state === "REST").length,
      forcedRest: entries.filter((item) => forcedLabel(item) === "休").length,
      forcedWork: entries.filter((item) => forcedLabel(item) === "班").length,
      missing: Math.max(0, monthDayCount(selectedMonth) - entries.length),
      conflicts,
    };
  }, [
    calendarByDate,
    employeeSchedules,
    selectedMonth,
  ]);
  const cells = calendarCells(selectedMonth);
  const selectedSchedule = selectedDate
    ? scheduleByDate.get(selectedDate)
    : undefined;
  const selectedCalendar = selectedDate
    ? calendarByDate.get(selectedDate)
    : undefined;
  const selectedForced = forcedLabel(selectedSchedule);

  const exportCurrentMonth = async () => {
    if (!companyId || !employeeId) return;
    setExporting(true);
    setError("");
    setMessage("");
    try {
      await api.exportSchedule(companyId, {
        months: [selectedMonth],
        employeeIds: [employeeId],
        format: "xlsx",
        exportType: "SYSTEM_INTERNAL",
        includeRest: true,
      });
      setMessage(`${selectedMonth} 个人排班已导出。`);
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "排班导出失败");
    } finally {
      setExporting(false);
    }
  };

  return (
    <div className="page schedule-person-overview">
      <section className="page-hero">
        <p className="eyebrow">OVERVIEW / PERSONAL SCHEDULE</p>
        <h1>排班总览</h1>
        <p>
          以当前公司和人员为维度查看未来 13 个月排班。日期中的“休 / 班”表示节假日、补班或特殊日期产生的强制休息与强制上班。
        </p>
      </section>

      <div className="toolbar">
        <select
          className="select"
          value={companyId}
          onChange={(event) => setCompanyId(event.target.value)}
          disabled={loading || !companies.length}
        >
          {!companies.length && <option value="">暂无公司</option>}
          {companies.map((company) => (
            <option key={company.company_id} value={company.company_id}>
              {company.company_name}
            </option>
          ))}
        </select>
        <select
          className="select overview-department-filter"
          value={departmentFilter}
          onChange={(event) => setDepartmentFilter(event.target.value)}
          disabled={busy || !employees.length}
          aria-label="部门筛选"
        >
          <option value="">全部部门</option>
          {departments.map((department) => (
            <option key={department} value={department}>
              {department}
            </option>
          ))}
        </select>
        <input
          className="input overview-person-search"
          value={employeeQuery}
          onChange={(event) => setEmployeeQuery(event.target.value)}
          placeholder="搜索姓名、工号、UID、组别"
          aria-label="搜索人员"
        />
        <select
          className="select schedule-person-select"
          value={employeeId}
          onChange={(event) => {
            setEmployeeId(event.target.value);
            setSelectedDate(null);
          }}
          disabled={busy || !employees.length}
        >
          {!filteredEmployees.length && <option value="">没有匹配人员</option>}
          {filteredEmployees.map((employee) => (
            <option
              key={employee.attendance_employee_id}
              value={employee.attendance_employee_id}
            >
              {employee.employee_name} ·{" "}
              {employee.department_name || "未分部门"} ·{" "}
              {employee.personnel_group_code}
            </option>
          ))}
        </select>
        <Link className="btn" href="/schedules/generate">
          生成未来排班
        </Link>
        <Link className="btn-secondary" href="/schedules">
          查看月度矩阵
        </Link>
        <button
          type="button"
          className="btn-secondary"
          onClick={() => void exportCurrentMonth()}
          disabled={!employeeId || busy || exporting}
        >
          {exporting ? "导出中…" : "导出当前月"}
        </button>
      </div>

      {error && <div className="card error">{error}</div>}
      {message && <div className="card success-note">{message}</div>}

      <div className="overview-workspace">
        <aside className="overview-context-panel">
          {selectedEmployee ? (
            <section className="overview-profile-card">
              <div className="overview-profile-avatar">
                {selectedEmployee.employee_name.slice(0, 1)}
              </div>
              <div className="overview-profile-copy">
                <span>当前人员</span>
                <strong>{selectedEmployee.employee_name}</strong>
                <small>
                  {selectedEmployee.department_name || "未分部门"} ·{" "}
                  {selectedEmployee.employee_no ||
                    selectedEmployee.attendance_employee_id}
                </small>
              </div>
              <div className="overview-profile-tags">
                <span>{selectedEmployee.personnel_group_code}</span>
                <span>
                  {shiftNames[selectedEmployee.shift_id] ||
                    selectedEmployee.shift_id}
                </span>
              </div>
            </section>
          ) : (
            <section className="overview-profile-card is-empty">
              暂无参与排班人员
            </section>
          )}

          <section className="overview-side-section overview-month-summary-section">
            <div className="overview-side-head">
              <div>
                <span>本月概况</span>
                <strong>{monthLabel(selectedMonth)}</strong>
              </div>
              <span className={`badge ${monthStats.conflicts ? "error" : "ok"}`}>
                {monthStats.conflicts ? "待处理" : "状态正常"}
              </span>
            </div>
            <div className="overview-stat-list">
              <div>
                <span>上班</span>
                <strong>{monthStats.work}</strong>
              </div>
              <div>
                <span>休息</span>
                <strong>{monthStats.rest}</strong>
              </div>
              <div className="is-forced-rest">
                <span>强制休息</span>
                <strong>{monthStats.forcedRest}</strong>
              </div>
              <div className="is-forced-work">
                <span>强制上班</span>
                <strong>{monthStats.forcedWork}</strong>
              </div>
              <div className={monthStats.missing ? "is-warning" : ""}>
                <span>未排班</span>
                <strong>{monthStats.missing}</strong>
              </div>
              <div className={monthStats.conflicts ? "is-danger" : ""}>
                <span>冲突</span>
                <strong>{monthStats.conflicts}</strong>
              </div>
            </div>
          </section>

          <section className="overview-future-summary">
            <div>
              <span>未来 13 个月</span>
              <strong>{stats.coveredMonths} / 13 个月已覆盖</strong>
            </div>
            <div>
              <span>强制休息</span>
              <strong>{stats.forcedRest} 天</strong>
            </div>
            <div>
              <span>强制上班</span>
              <strong>{stats.forcedWork} 天</strong>
            </div>
            <small>
              {String(summary?.employee_count ?? employees.length)} 人参与排班 ·{" "}
              {coverage[0]} 至 {coverage[coverage.length - 1]}
            </small>
          </section>

          <section className="overview-side-section overview-month-section">
            <div className="overview-side-head">
              <div>
                <span>未来月份</span>
                <strong>13 个月导航</strong>
              </div>
            </div>
            <div
              className="overview-month-list"
              role="tablist"
              aria-label="未来 13 个月"
            >
              {coverage.map((month, index) => (
                <button
                  type="button"
                  role="tab"
                  aria-selected={selectedMonth === month}
                  className={selectedMonth === month ? "is-active" : ""}
                  key={month}
                  onClick={() => setSelectedMonth(month)}
                >
                  <i />
                  <span>
                    <strong>{monthLabel(month)}</strong>
                    <small>
                      {index === 0 ? "当前月" : `未来第 ${index} 个月`}
                    </small>
                  </span>
                  <em>
                    {monthCounts.has(month)
                      ? `${monthCounts.get(month)} 天`
                      : "未生成"}
                  </em>
                </button>
              ))}
            </div>
          </section>

          <section className="overview-side-section overview-legend-section">
            <div className="overview-side-head">
              <div>
                <span>状态图例</span>
                <strong>颜色与角标</strong>
              </div>
            </div>
            <div className="overview-legend-list">
              <span><i className="legend-work" />正常班次</span>
              <span><i className="legend-rest" />普通休息</span>
              <span><i className="legend-forced-rest" />强制休息 / 休</span>
              <span><i className="legend-forced-work" />强制上班 / 班</span>
              <span><i className="legend-empty" />未排班</span>
            </div>
          </section>
        </aside>

        <div className="overview-calendar-main">
          {(monthStats.missing > 0 || monthStats.conflicts > 0) && (
            <div className="overview-warning-banner">
              <strong>本月排班需要关注</strong>
              <span>
                {monthStats.missing > 0 && `${monthStats.missing} 天未排班`}
                {monthStats.missing > 0 && monthStats.conflicts > 0 && " · "}
                {monthStats.conflicts > 0 &&
                  `${monthStats.conflicts} 个强制属性冲突`}
              </span>
            </div>
          )}

      <section className="card personal-calendar-card">
        <div className="card-head personal-calendar-head">
          <div>
            <p className="eyebrow">FUTURE CALENDAR</p>
            <h2>
              {selectedEmployee?.employee_name || "未选择人员"} ·{" "}
              {monthLabel(selectedMonth)}
            </h2>
          </div>
          <div className="personal-calendar-controls">
            <button
              type="button"
              className={selectedMonth === coverage[0] ? "is-active" : ""}
              onClick={() => setSelectedMonth(coverage[0])}
            >
              本月
            </button>
            <button
              type="button"
              className={selectedMonth === coverage[1] ? "is-active" : ""}
              onClick={() => setSelectedMonth(coverage[1])}
            >
              下月
            </button>
            <button
              type="button"
              className={selectedMonth === coverage[2] ? "is-active" : ""}
              onClick={() => setSelectedMonth(coverage[2])}
            >
              未来 3 个月
            </button>
            <button
              type="button"
              className="btn-secondary personal-calendar-arrow"
              aria-label="上一个月"
              onClick={() => {
                const index = coverage.indexOf(selectedMonth);
                if (index > 0) setSelectedMonth(coverage[index - 1]);
              }}
              disabled={selectedMonth === coverage[0]}
            >
              ‹
            </button>
            <button
              type="button"
              className="btn-secondary personal-calendar-arrow"
              aria-label="下一个月"
              onClick={() => {
                const index = coverage.indexOf(selectedMonth);
                if (index < coverage.length - 1) {
                  setSelectedMonth(coverage[index + 1]);
                }
              }}
              disabled={selectedMonth === coverage[coverage.length - 1]}
            >
              ›
            </button>
          </div>
        </div>

        <div className="personal-calendar-legend">
          <span>
            <i className="legend-work" />
            班次
          </span>
          <span>
            <i className="legend-rest" />
            休息
          </span>
          <span>
            <i className="legend-force" />
            休 / 班：强制休息 / 强制上班
          </span>
          <span>点击日期查看个人详情</span>
        </div>

        {busy ? (
          <div className="personal-calendar-loading">
            正在加载未来 13 个月排班…
          </div>
        ) : (
          <div className="personal-month-calendar">
            <div className="personal-weekdays">
              {WEEKDAY_LABELS.map((label) => (
                <span key={label}>周{label}</span>
              ))}
            </div>
            <div className="personal-calendar-grid">
              {cells.map((cell, index) => {
                if (cell.outside) {
                  return (
                    <span
                      className="personal-calendar-day is-outside"
                      key={`outside-${cell.iso}-${index}`}
                    >
                      <span className="personal-day-top">
                        <span className="personal-day-date">
                          <strong className="personal-day-number">
                            {cell.day}
                          </strong>
                          <small>{lunarLabel(cell.iso)}</small>
                        </span>
                      </span>
                    </span>
                  );
                }
                const schedule = scheduleByDate.get(cell.iso);
                const calendarItem = calendarByDate.get(cell.iso);
                const forced = forcedLabel(schedule);
                const tone = schedule
                  ? forcedTone(schedule, calendarItem)
                  : "";
                return (
                  <button
                    type="button"
                    className={[
                      "personal-calendar-day",
                      schedule?.day_state === "WORK"
                        ? "is-work"
                        : schedule
                          ? "is-rest"
                          : "is-empty",
                      tone ? `calendar-${tone}` : "",
                      cell.iso === localDate() ? "is-today" : "",
                    ]
                      .filter(Boolean)
                      .join(" ")}
                    key={cell.iso}
                    onClick={() => setSelectedDate(cell.iso)}
                  >
                    <span className="personal-day-top">
                      <span className="personal-day-date">
                        <strong className="personal-day-number">
                          {cell.day}
                        </strong>
                        <small>{lunarLabel(cell.iso)}</small>
                      </span>
                      {forced && <i>{forced}</i>}
                    </span>
                    <span className="personal-day-status">
                      {!schedule
                        ? "未生成"
                        : schedule.day_state === "REST"
                          ? "休息"
                          : shiftNames[schedule.shift_id] || schedule.shift_id}
                    </span>
                    <small>
                      {calendarItem?.name ||
                        sourceLabels[schedule?.day_source || ""] ||
                        ""}
                    </small>
                    <span className="personal-day-tooltip" role="tooltip">
                      <strong>
                        {cell.iso} · {weekdayLabel(cell.iso)}
                      </strong>
                      <span>农历：{lunarLabel(cell.iso)}</span>
                      <span>
                        {schedule?.day_state === "WORK"
                          ? `班次：${shiftNames[schedule.shift_id] || schedule.shift_id}`
                          : schedule
                            ? "状态：休息"
                            : "状态：未排班"}
                      </span>
                      {forced && (
                        <span>
                          强制属性：{forced === "休" ? "强制休息" : "强制上班"}
                        </span>
                      )}
                      <span>
                        来源：
                        {sourceLabels[schedule?.day_source || ""] || "未生成"}
                      </span>
                      {calendarItem && <span>事件：{calendarItem.name}</span>}
                    </span>
                  </button>
                );
              })}
            </div>
          </div>
        )}
      </section>
        </div>
      </div>

      <Modal
        open={Boolean(selectedDate)}
        title={
          selectedDate
            ? `${selectedDate} · ${weekdayLabel(selectedDate)}`
            : "日期详情"
        }
        eyebrow="PERSONAL DAY DETAIL"
        description="查看该人员当天的排班结果、规则来源和日历覆盖信息。"
        size="md"
        presentation="drawer"
        onClose={() => setSelectedDate(null)}
      >
        {selectedDate && (
          <div className="personal-day-detail">
            <div
              className={`personal-day-detail-status ${
                selectedSchedule?.day_state === "WORK"
                  ? "is-work"
                  : selectedSchedule
                    ? "is-rest"
                    : "is-empty"
              }`}
            >
              <span>
                {selectedSchedule?.day_state === "WORK"
                  ? "上班"
                  : selectedSchedule
                    ? "休息"
                    : "未生成"}
              </span>
              <strong>
                {selectedSchedule?.day_state === "WORK"
                  ? shiftNames[selectedSchedule.shift_id] ||
                    selectedSchedule.shift_id
                  : selectedSchedule
                    ? "当天休息"
                    : "暂无排班"}
              </strong>
              {selectedForced && selectedSchedule && (
                <i>
                  {selectedForced === "休" ? "强制休息" : "强制上班"}
                </i>
              )}
            </div>
            <dl className="personal-day-detail-grid">
              <div>
                <dt>人员</dt>
                <dd>{selectedEmployee?.employee_name || "—"}</dd>
              </div>
              <div>
                <dt>部门</dt>
                <dd>
                  {selectedEmployee?.department_name ||
                    selectedEmployee?.department_id ||
                    "—"}
                </dd>
              </div>
              <div>
                <dt>人员 UID</dt>
                <dd className="mono">
                  {selectedEmployee?.attendance_employee_id || "—"}
                </dd>
              </div>
              <div>
                <dt>规则分组</dt>
                <dd>{selectedEmployee?.personnel_group_code || "—"}</dd>
              </div>
              <div>
                <dt>规则来源</dt>
                <dd>
                  {sourceLabels[selectedSchedule?.day_source || ""] || "—"}
                </dd>
              </div>
              <div>
                <dt>班次 ID</dt>
                <dd className="mono">{selectedSchedule?.shift_id || "—"}</dd>
              </div>
              <div>
                <dt>日历事件</dt>
                <dd>{selectedCalendar?.name || "—"}</dd>
              </div>
              <div>
                <dt>事件类型</dt>
                <dd>
                  {selectedCalendar
                    ? calendarTypeLabels[selectedCalendar.day_type]
                    : "—"}
                </dd>
              </div>
            </dl>
            <div className="personal-day-detail-actions">
              <Link
                className="btn"
                href="/schedules/adjustments"
              >
                申请人工调整
              </Link>
              <Link className="btn-secondary" href="/schedules">
                查看月度排班
              </Link>
            </div>
          </div>
        )}
      </Modal>
    </div>
  );
}
