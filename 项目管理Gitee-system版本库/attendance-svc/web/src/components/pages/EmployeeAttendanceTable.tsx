"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import {
  DatePicker,
  DateRangePicker,
  MonthPicker,
  type DateRangeValue,
} from "@/components/CalendarControls";
import { useCompanies } from "@/components/useCompanies";
import {
  api,
  AttendanceApiError,
  type EmployeeAttendanceTableRow,
} from "@/lib/attendance-api";

type TimeDimension = "day" | "week" | "month" | "saturday" | "custom";
type DayMode = "today" | "tomorrow" | "custom";
type StatusTone =
  | "normal"
  | "late"
  | "leave"
  | "rest"
  | "off"
  | "pending"
  | "makeup"
  | "other";

interface AttendanceStatus {
  tone: StatusTone;
  label: string;
}

const PAGE_SIZE = 100;
const EMPTY_RANGE: DateRangeValue = { start: "", end: "" };
const DIMENSIONS: Array<{
  key: TimeDimension;
  label: string;
  hint: string;
}> = [
  { key: "day", label: "日", hint: "今天 / 明天 / 日期" },
  { key: "week", label: "周", hint: "按周查看" },
  { key: "month", label: "月", hint: "整月考勤" },
  { key: "saturday", label: "周六", hint: "按周六查看" },
  { key: "custom", label: "自定义", hint: "任意时间区间" },
];
const STATUS_LEGEND: Array<{ tone: StatusTone; label: string }> = [
  { tone: "normal", label: "正常" },
  { tone: "late", label: "迟到" },
  { tone: "leave", label: "请假" },
  { tone: "rest", label: "休息 / 未排班" },
  { tone: "off", label: "无需打卡" },
  { tone: "pending", label: "尚未打卡" },
  { tone: "makeup", label: "补卡" },
  { tone: "other", label: "其他" },
];
const DEFAULT_STATUS_FILTERS: StatusTone[] = [
  "late",
  "leave",
  "rest",
  "makeup",
];

function pad(value: number) {
  return String(value).padStart(2, "0");
}

function isoDate(value: Date) {
  return `${value.getFullYear()}-${pad(value.getMonth() + 1)}-${pad(
    value.getDate(),
  )}`;
}

function parseIsoDate(value: string) {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value)) return null;
  const [year, month, day] = value.split("-").map(Number);
  const date = new Date(year, month - 1, day);
  if (
    date.getFullYear() !== year ||
    date.getMonth() !== month - 1 ||
    date.getDate() !== day
  ) {
    return null;
  }
  return date;
}

function addDays(value: string, amount: number) {
  const date = parseIsoDate(value);
  if (!date) return value;
  const next = new Date(date);
  next.setDate(next.getDate() + amount);
  return isoDate(next);
}

function weekRangeFor(value: string): DateRangeValue {
  const date = parseIsoDate(value);
  if (!date) return EMPTY_RANGE;
  const weekday = (date.getDay() + 6) % 7;
  const monday = new Date(date);
  monday.setDate(date.getDate() - weekday);
  const sunday = new Date(monday);
  sunday.setDate(monday.getDate() + 6);
  return { start: isoDate(monday), end: isoDate(sunday) };
}

function saturdayFor(value: string) {
  const date = parseIsoDate(value);
  if (!date) return "";
  const weekday = (date.getDay() + 6) % 7;
  const saturday = new Date(date);
  saturday.setDate(date.getDate() + (5 - weekday));
  return isoDate(saturday);
}

function monthRangeFor(value: string): DateRangeValue {
  if (!/^\d{4}-\d{2}$/.test(value)) return EMPTY_RANGE;
  const [year, month] = value.split("-").map(Number);
  if (month < 1 || month > 12) return EMPTY_RANGE;
  const end = new Date(year, month, 0);
  return {
    start: `${year}-${pad(month)}-01`,
    end: isoDate(end),
  };
}

function shiftRange(value: DateRangeValue, days: number): DateRangeValue {
  if (!value.start || !value.end) return value;
  return {
    start: addDays(value.start, days),
    end: addDays(value.end, days),
  };
}

function textValue(value: unknown) {
  if (value === null || value === undefined) return "";
  return String(value).trim();
}

function displayValue(value: unknown) {
  if (value === null || value === undefined || value === "") return "—";
  if (typeof value === "object") return JSON.stringify(value);
  return String(value);
}

async function loadCompanyAttendanceWithRetry(
  companyId: string,
  range: { start: string; end: string },
) {
  let lastError: unknown;
  for (let attempt = 0; attempt < 2; attempt += 1) {
    try {
      return await api.employeeAttendanceTable(companyId, range);
    } catch (error) {
      lastError = error;
      const retryable =
        !(error instanceof AttendanceApiError) ||
        error.status === null ||
        error.status === 429 ||
        error.status >= 500;
      if (!retryable || attempt === 1) throw error;
      await new Promise((resolve) => window.setTimeout(resolve, 350));
    }
  }
  throw lastError;
}

function attendanceStatus(
  row: EmployeeAttendanceTableRow,
): AttendanceStatus {
  const values = row.values;
  const shift = textValue(values[4]);
  const result = textValue(values[6]);
  const normalized = result.replace(/\s+/g, "");
  const makeupCount = Number(values[19] || 0);
  const lateCount = Number(values[20] || 0);

  if (normalized.includes("请假")) {
    return { tone: "leave", label: result || "请假" };
  }
  if (normalized.includes("迟到") || lateCount > 0) {
    return {
      tone: "late",
      label: normalized.includes("迟到") ? result : "迟到",
    };
  }
  if (normalized.includes("补卡") || makeupCount > 0) {
    return {
      tone: "makeup",
      label: result && result !== "-" ? result : "补卡",
    };
  }
  if (normalized.includes("正常")) {
    return { tone: "normal", label: result || "正常" };
  }
  if (normalized.includes("未排班")) {
    return { tone: "rest", label: result || "未排班" };
  }
  if (normalized.includes("休息")) {
    return { tone: "rest", label: result || "休息" };
  }
  if (normalized.includes("无需打卡")) {
    return { tone: "off", label: result || "无需打卡" };
  }
  if (normalized.includes("尚未打卡")) {
    return { tone: "pending", label: result || "尚未打卡" };
  }
  if (!normalized || normalized === "-") {
    return shift && shift !== "-"
      ? { tone: "pending", label: "尚未打卡" }
      : { tone: "rest", label: "休息 / 未排班" };
  }
  return { tone: "other", label: result };
}

export default function EmployeeAttendanceTable() {
  const {
    companies,
    loading: companiesLoading,
    error: companiesError,
  } = useCompanies();
  const [dimension, setDimension] = useState<TimeDimension>("day");
  const [dayMode, setDayMode] = useState<DayMode>("today");
  const [today, setToday] = useState("");
  const [customDay, setCustomDay] = useState("");
  const [weekRange, setWeekRange] = useState<DateRangeValue>(EMPTY_RANGE);
  const [monthValue, setMonthValue] = useState("");
  const [saturdayDate, setSaturdayDate] = useState("");
  const [customRange, setCustomRange] =
    useState<DateRangeValue>(EMPTY_RANGE);
  const [companyFilters, setCompanyFilters] = useState<string[]>([]);
  const [departmentFilters, setDepartmentFilters] = useState<string[]>([]);
  const [statusFilters, setStatusFilters] = useState<StatusTone[]>(
    DEFAULT_STATUS_FILTERS,
  );
  const [query, setQuery] = useState("");
  const [rows, setRows] = useState<EmployeeAttendanceTableRow[]>([]);
  const [columns, setColumns] = useState<string[]>([]);
  const [loadedRange, setLoadedRange] =
    useState<DateRangeValue>(EMPTY_RANGE);
  const [sourceRunCount, setSourceRunCount] = useState(0);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [page, setPage] = useState(1);
  const [filtersOpen, setFiltersOpen] = useState(false);
  const requestSequence = useRef(0);

  useEffect(() => {
    const current = isoDate(new Date());
    setToday(current);
    setCustomDay(current);
    setWeekRange(weekRangeFor(current));
    setMonthValue(current.slice(0, 7));
    setSaturdayDate(saturdayFor(current));
    setCustomRange(monthRangeFor(current.slice(0, 7)));
  }, []);

  const tomorrow = today ? addDays(today, 1) : "";
  const activeRange = useMemo<DateRangeValue>(() => {
    if (!today) return EMPTY_RANGE;
    if (dimension === "day") {
      if (dayMode === "today") return { start: today, end: today };
      if (dayMode === "tomorrow") {
        return { start: tomorrow, end: tomorrow };
      }
      return { start: customDay, end: customDay };
    }
    if (dimension === "week") return weekRange;
    if (dimension === "month") return monthRangeFor(monthValue);
    if (dimension === "saturday") {
      return { start: saturdayDate, end: saturdayDate };
    }
    return customRange;
  }, [
    customDay,
    customRange,
    dayMode,
    dimension,
    monthValue,
    saturdayDate,
    today,
    tomorrow,
    weekRange,
  ]);

  const activeStart = activeRange.start;
  const activeEnd = activeRange.end;

  useEffect(() => {
    if (!activeStart || !activeEnd || companiesLoading) {
      if (!companiesLoading) setLoading(false);
      return;
    }
    const sequence = ++requestSequence.current;
    if (!companies.length) {
      setRows([]);
      setColumns([]);
      setLoadedRange({ start: activeStart, end: activeEnd });
      setSourceRunCount(0);
      setLoading(false);
      setError(companiesError || "当前账号没有可查看的公司");
      return;
    }
    const startDate = parseIsoDate(activeStart);
    const endDate = parseIsoDate(activeEnd);
    if (!startDate || !endDate || endDate < startDate) {
      setRows([]);
      setColumns([]);
      setError("请选择有效的开始日期和结束日期。");
      setLoading(false);
      return;
    }
    if ((endDate.getTime() - startDate.getTime()) / 86400000 + 1 > 366) {
      setRows([]);
      setColumns([]);
      setError("考勤查询时间范围最多支持 366 天，请缩小时间区间。");
      setLoading(false);
      return;
    }
    const selectedCompanyIds = companies
      .filter((item) => companyFilters.includes(item.company_id))
      .map((item) => item.company_id);
    const companyIds =
      companyFilters.length && selectedCompanyIds.length
        ? selectedCompanyIds
        : companies.map((item) => item.company_id);
    let cancelled = false;
    setLoading(true);
    setError("");
    const timer = window.setTimeout(() => {
      if (cancelled || sequence !== requestSequence.current) return;
      void Promise.all(
        companyIds.map((companyId) =>
          loadCompanyAttendanceWithRetry(companyId, {
            start: activeStart,
            end: activeEnd,
          }),
        ),
      )
        .then((responses) => {
          if (sequence !== requestSequence.current) return;
          setRows(responses.flatMap((item) => item.rows));
          setColumns(
            responses.find((item) => item.columns.length)?.columns || [],
          );
          setLoadedRange({ start: activeStart, end: activeEnd });
          setSourceRunCount(
            new Set(responses.flatMap((item) => item.source_runs)).size,
          );
        })
        .catch((exc) => {
          if (sequence !== requestSequence.current) return;
          setRows([]);
          setColumns([]);
          setLoadedRange({ start: activeStart, end: activeEnd });
          setSourceRunCount(0);
          setError(
            exc instanceof Error ? exc.message : "员工考勤表加载失败",
          );
        })
        .finally(() => {
          if (sequence === requestSequence.current) setLoading(false);
        });
    }, 160);
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
      if (sequence === requestSequence.current) {
        requestSequence.current += 1;
      }
    };
  }, [
    activeEnd,
    activeStart,
    companies,
    companiesError,
    companiesLoading,
    companyFilters,
  ]);

  const departmentOptions = useMemo(
    () =>
      Array.from(
        new Set(
          rows
            .map((row) => textValue(row.values[1]))
            .filter(Boolean),
        ),
      ).sort((left, right) => left.localeCompare(right, "zh-CN")),
    [rows],
  );

  useEffect(() => {
    setDepartmentFilters((current) => {
      const next = current.filter((item) =>
        departmentOptions.includes(item),
      );
      return next.length === current.length ? current : next;
    });
  }, [departmentOptions]);

  useEffect(() => {
    setPage(1);
  }, [
    activeEnd,
    activeStart,
    companyFilters,
    departmentFilters,
    query,
    statusFilters,
  ]);

  const scopedRows = useMemo(() => {
    const keyword = query.trim().toLowerCase();
    return rows.filter((row) => {
      const name = textValue(row.values[0]);
      const department = textValue(row.values[1]);
      if (
        departmentFilters.length &&
        !departmentFilters.includes(department)
      ) {
        return false;
      }
      if (!keyword) return true;
      return [name, row.employee_no || "", department].some((value) =>
        value.toLowerCase().includes(keyword),
      );
    });
  }, [departmentFilters, query, rows]);

  const filteredRows = useMemo(() => {
    if (!statusFilters.length) return scopedRows;
    return scopedRows.filter((row) =>
      statusFilters.includes(attendanceStatus(row).tone),
    );
  }, [scopedRows, statusFilters]);

  const statusCounts = useMemo(() => {
    const counts: Record<StatusTone, number> = {
      normal: 0,
      late: 0,
      leave: 0,
      rest: 0,
      off: 0,
      pending: 0,
      makeup: 0,
      other: 0,
    };
    for (const row of scopedRows) {
      counts[attendanceStatus(row).tone] += 1;
    }
    return counts;
  }, [scopedRows]);

  const summaryCards = [
    { tone: "all", label: "记录总数", value: scopedRows.length },
    {
      tone: "normal",
      label: "正常 / 补卡",
      value: statusCounts.normal + statusCounts.makeup,
    },
    { tone: "late", label: "迟到", value: statusCounts.late },
    { tone: "leave", label: "请假", value: statusCounts.leave },
    {
      tone: "rest",
      label: "休息 / 无需打卡",
      value: statusCounts.rest + statusCounts.off,
    },
    { tone: "pending", label: "尚未打卡", value: statusCounts.pending },
  ];

  const pageCount = Math.max(1, Math.ceil(filteredRows.length / PAGE_SIZE));
  const currentPage = Math.min(page, pageCount);
  const pagedRows = filteredRows.slice(
    (currentPage - 1) * PAGE_SIZE,
    currentPage * PAGE_SIZE,
  );
  const displayRange = loading ? activeRange : loadedRange;
  const dateReady = Boolean(today);
  const isLoading = companiesLoading || loading || !dateReady;
  const activeFilterCount =
    companyFilters.length +
    departmentFilters.length +
    statusFilters.length;

  function changeDimension(next: TimeDimension) {
    setDimension(next);
    if (next === "day" && !customDay && today) setCustomDay(today);
  }

  function clearCompanyFilters() {
    setCompanyFilters([]);
    setDepartmentFilters([]);
    setPage(1);
  }

  function toggleCompany(companyId: string) {
    setCompanyFilters((current) =>
      current.includes(companyId)
        ? current.filter((item) => item !== companyId)
        : [...current, companyId],
    );
    setDepartmentFilters([]);
    setPage(1);
  }

  function toggleDepartment(department: string) {
    setDepartmentFilters((current) =>
      current.includes(department)
        ? current.filter((item) => item !== department)
        : [...current, department],
    );
    setPage(1);
  }

  function toggleStatus(tone: StatusTone) {
    setStatusFilters((current) =>
      current.includes(tone)
        ? current.filter((item) => item !== tone)
        : [...current, tone],
    );
    setPage(1);
  }

  return (
    <div className="page employee-center employee-attendance-page">
      <section className="page-hero">
        <div>
          <p className="eyebrow">EMPLOYEE ATTENDANCE</p>
          <h1>员工考勤表</h1>
          <p>
            按日、周、月或自定义区间查看员工实际考勤结果，与员工信息中的考勤信息保持一致。
          </p>
        </div>
        <div className="employee-attendance-range-pill">
          <span>当前区间</span>
          <strong>
            {displayRange.start && displayRange.end
              ? displayRange.start === displayRange.end
                ? displayRange.start
                : `${displayRange.start} ~ ${displayRange.end}`
              : "—"}
          </strong>
        </div>
      </section>

      {error || companiesError ? (
        <div className="card error">{error || companiesError}</div>
      ) : null}

      <section className="card employee-attendance-filter-card">
        <div className="employee-attendance-filter-body">
          <div className="employee-attendance-toolbar">
            <div
              className="attendance-dimension-tabs"
              role="tablist"
              aria-label="时间维度"
            >
              {DIMENSIONS.map((item) => (
                <button
                  type="button"
                  key={item.key}
                  role="tab"
                  aria-selected={dimension === item.key}
                  aria-label={`${item.label}：${item.hint}`}
                  title={`${item.label}：${item.hint}`}
                  className={
                    dimension === item.key ? "is-active" : ""
                  }
                  onClick={() => changeDimension(item.key)}
                >
                  <strong>{item.label}</strong>
                </button>
              ))}
            </div>

            <div className="employee-attendance-period-controls">
              {dimension === "day" ? (
                <>
                  <button
                    type="button"
                    className={`attendance-quick-button ${
                      dayMode === "today" ? "is-active" : ""
                    }`}
                    onClick={() => setDayMode("today")}
                  >
                    今天
                  </button>
                  <button
                    type="button"
                    className={`attendance-quick-button ${
                      dayMode === "tomorrow" ? "is-active" : ""
                    }`}
                    onClick={() => setDayMode("tomorrow")}
                  >
                    明天
                  </button>
                  <button
                    type="button"
                    className={`attendance-quick-button ${
                      dayMode === "custom" ? "is-active" : ""
                    }`}
                    onClick={() => {
                      if (!customDay && today) setCustomDay(today);
                      setDayMode("custom");
                    }}
                  >
                    自定义日期
                  </button>
                  {dayMode === "custom" ? (
                    <DatePicker
                      value={customDay}
                      onChange={setCustomDay}
                      ariaLabel="自定义考勤日期"
                    />
                  ) : null}
                </>
              ) : null}

              {dimension === "week" ? (
                <>
                  <button
                    type="button"
                    className="attendance-range-step"
                    disabled={!weekRange.start}
                    onClick={() =>
                      setWeekRange((value) => shiftRange(value, -7))
                    }
                  >
                    ‹ 上一周
                  </button>
                  <DateRangePicker
                    value={weekRange}
                    onChange={setWeekRange}
                    ariaLabel="选择周日期区间"
                    combined
                  />
                  <button
                    type="button"
                    className="attendance-range-step"
                    disabled={!weekRange.end}
                    onClick={() =>
                      setWeekRange((value) => shiftRange(value, 7))
                    }
                  >
                    下一周 ›
                  </button>
                  <button
                    type="button"
                    className="attendance-quick-button"
                    disabled={!today}
                    onClick={() =>
                      setWeekRange(weekRangeFor(today))
                    }
                  >
                    本周
                  </button>
                </>
              ) : null}

              {dimension === "month" ? (
                <MonthPicker
                  value={monthValue}
                  onChange={setMonthValue}
                  ariaLabel="选择考勤月份"
                />
              ) : null}

              {dimension === "saturday" ? (
                <>
                  <button
                    type="button"
                    className="attendance-range-step"
                    disabled={!saturdayDate}
                    onClick={() =>
                      setSaturdayDate((value) => addDays(value, -7))
                    }
                  >
                    ‹ 上一周六
                  </button>
                  <DatePicker
                    value={saturdayDate}
                    onChange={(value) =>
                      setSaturdayDate(saturdayFor(value))
                    }
                    ariaLabel="选择所在周的周六"
                  />
                  <button
                    type="button"
                    className="attendance-range-step"
                    disabled={!saturdayDate}
                    onClick={() =>
                      setSaturdayDate((value) => addDays(value, 7))
                    }
                  >
                    下一周六 ›
                  </button>
                  <button
                    type="button"
                    className="attendance-quick-button"
                    disabled={!today}
                    onClick={() =>
                      setSaturdayDate(saturdayFor(today))
                    }
                  >
                    当前周六
                  </button>
                </>
              ) : null}

              {dimension === "custom" ? (
                <DateRangePicker
                  value={customRange}
                  onChange={setCustomRange}
                  ariaLabel="自定义考勤时间区间"
                  combined
                />
              ) : null}
            </div>

            <div className="employee-attendance-toolbar-search">
              <div className="employee-attendance-search-input">
                <i aria-hidden="true">⌕</i>
                <input
                  className="input"
                  value={query}
                  onChange={(event) => setQuery(event.target.value)}
                  aria-label="搜索姓名、工号、部门"
                  placeholder="搜索姓名、工号、部门"
                />
              </div>
            </div>

            <button
              type="button"
              className={`employee-attendance-filter-toggle ${
                filtersOpen ? "is-open" : ""
              } ${activeFilterCount ? "has-active" : ""}`}
              aria-expanded={filtersOpen}
              aria-controls="employee-attendance-filter-drawer"
              onClick={() => setFiltersOpen((value) => !value)}
            >
              <svg viewBox="0 0 24 24" aria-hidden="true">
                <path d="M4 6h16M7 12h10M10 18h4" />
              </svg>
              <span>筛选</span>
              {activeFilterCount ? <b>{activeFilterCount}</b> : null}
            </button>
          </div>

          {filtersOpen ? (
            <div
              className="employee-attendance-drawer"
              id="employee-attendance-filter-drawer"
            >
              <div className="employee-attendance-drawer-inner">
                <div className="employee-attendance-drawer-row">
                  <span className="employee-attendance-drawer-label">
                    公司
                  </span>
                  <div
                    className="employee-attendance-chips"
                    role="group"
                    aria-label="公司筛选"
                  >
                    <button
                      type="button"
                      className={`employee-attendance-chip ${
                        companyFilters.length ? "" : "is-active"
                      }`}
                      aria-pressed={!companyFilters.length}
                      onClick={clearCompanyFilters}
                    >
                      全部公司
                    </button>
                    {companies.map((company) => (
                      <button
                        type="button"
                        key={company.company_id}
                        className={`employee-attendance-chip ${
                          companyFilters.includes(company.company_id)
                            ? "is-active"
                            : ""
                        }`}
                        aria-pressed={
                          companyFilters.includes(company.company_id)
                        }
                        onClick={() =>
                          toggleCompany(company.company_id)
                        }
                      >
                        {company.company_name}
                      </button>
                    ))}
                  </div>
                </div>

                <div className="employee-attendance-drawer-row">
                  <span className="employee-attendance-drawer-label">
                    部门
                  </span>
                  <div
                    className="employee-attendance-chips"
                    role="group"
                    aria-label="部门筛选"
                  >
                    <button
                      type="button"
                      className={`employee-attendance-chip ${
                        departmentFilters.length ? "" : "is-active"
                      }`}
                      aria-pressed={!departmentFilters.length}
                      onClick={() => setDepartmentFilters([])}
                    >
                      全部部门
                    </button>
                    {departmentOptions.map((department) => (
                      <button
                        type="button"
                        key={department}
                        className={`employee-attendance-chip ${
                          departmentFilters.includes(department)
                            ? "is-active"
                            : ""
                        }`}
                        aria-pressed={
                          departmentFilters.includes(department)
                        }
                        onClick={() =>
                          toggleDepartment(department)
                        }
                      >
                        {department}
                      </button>
                    ))}
                    {!departmentOptions.length ? (
                      <span className="employee-attendance-chip-empty">
                        当前范围暂无可选部门
                      </span>
                    ) : null}
                  </div>
                </div>

                <div className="employee-attendance-drawer-row">
                  <span className="employee-attendance-drawer-label">
                    状态
                  </span>
                  <div
                    className="employee-attendance-chips"
                    role="group"
                    aria-label="考勤状态筛选"
                  >
                    <button
                      type="button"
                      className={`employee-attendance-chip ${
                        statusFilters.length ? "" : "is-active"
                      }`}
                      aria-pressed={!statusFilters.length}
                      onClick={() => setStatusFilters([])}
                    >
                      全部状态
                    </button>
                    {STATUS_LEGEND.map((item) => (
                      <button
                        type="button"
                        key={item.tone}
                        className={`employee-attendance-chip ${
                          statusFilters.includes(item.tone)
                            ? "is-active"
                            : ""
                        }`}
                        aria-pressed={statusFilters.includes(item.tone)}
                        onClick={() => toggleStatus(item.tone)}
                      >
                        <i className={`attendance-tone-${item.tone}`} />
                        {item.label}
                      </button>
                    ))}
                  </div>
                </div>

                <div className="employee-attendance-drawer-footer">
                  <span>
                    已筛选 {activeFilterCount} 项 ·{" "}
                    {filteredRows.length} 条记录
                  </span>
                  <span className="employee-attendance-drawer-spacer" />
                  <button
                    type="button"
                    className="btn-secondary"
                    disabled={!activeFilterCount}
                    onClick={() => {
                      setCompanyFilters([]);
                      setDepartmentFilters([]);
                      setStatusFilters([...DEFAULT_STATUS_FILTERS]);
                      setPage(1);
                    }}
                  >
                    重置筛选
                  </button>
                  <button
                    type="button"
                    className="btn"
                    onClick={() => setFiltersOpen(false)}
                  >
                    收起
                  </button>
                </div>
              </div>
            </div>
          ) : null}
        </div>
      </section>

      <div className="employee-attendance-summary">
        {summaryCards.map((item) => (
          <article
            key={item.tone}
            className={`attendance-summary-card attendance-summary-${item.tone}`}
          >
            <span>{item.label}</span>
            <strong>{item.value}</strong>
          </article>
        ))}
      </div>

      <section className="card employee-attendance-table-card">
        <div className="card-head">
          <div>
            <h2>考勤明细</h2>
            <p>
              日度考勤结果与员工信息一致；已审批请假会提前合并到对应日期，最新计算批次优先，
              同一员工同一天仅显示一条。
              {sourceRunCount
                ? ` 当前数据来自 ${sourceRunCount} 个计算结果批次。`
                : ""}
            </p>
          </div>
          <div className="employee-attendance-detail-tools">
            <div
              className="employee-attendance-legend"
              aria-label="考勤状态批注"
            >
              <strong>状态批注</strong>
              {STATUS_LEGEND.map((item) => (
                <span key={item.tone}>
                  <i className={`attendance-tone-${item.tone}`} />
                  {item.label}
                </span>
              ))}
            </div>
            <span className="badge">{filteredRows.length} 条</span>
          </div>
        </div>

        {isLoading ? (
          <div className="employee-attendance-loading">
            <span className="worktime-spinner" />
            <strong>正在读取员工考勤表…</strong>
            <small>按当前时间范围加载日度考勤与已审批请假结果</small>
          </div>
        ) : pagedRows.length ? (
          <>
            <div className="table-wrap employee-attendance-table-wrap">
              <table className="table employee-attendance-data-table">
                <thead>
                  <tr>
                    <th className="sticky-col">公司</th>
                    <th>工号</th>
                    {columns.map((column, index) => (
                      <th key={`${column}-${index}`}>{column}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {pagedRows.map((row, rowIndex) => {
                    const status = attendanceStatus(row);
                    return (
                      <tr
                        key={`${row.company_id}-${
                          row.employee_no || textValue(row.values[0])
                        }-${textValue(row.values[2])}-${rowIndex}`}
                        data-attendance-tone={status.tone}
                      >
                        <td className="sticky-col">
                          {row.company_name || "—"}
                        </td>
                        <td className="mono">
                          {row.employee_no || "—"}
                        </td>
                        {columns.map((column, columnIndex) => {
                          const isResult =
                            column === "上班 1 打卡结果";
                          return (
                            <td
                              key={`${column}-${columnIndex}`}
                              className={
                                isResult
                                  ? "employee-attendance-result-cell"
                                  : ""
                              }
                            >
                              {isResult ? (
                                <span
                                  className={`employee-attendance-status attendance-tone-${status.tone}`}
                                >
                                  <i />
                                  {status.label}
                                </span>
                              ) : (
                                displayValue(
                                  row.values[columnIndex],
                                )
                              )}
                            </td>
                          );
                        })}
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
            <div className="employee-attendance-pagination">
              <span>
                共 {filteredRows.length} 条，每页 {PAGE_SIZE} 条
              </span>
              <div>
                <button
                  type="button"
                  className="btn-secondary"
                  disabled={currentPage <= 1}
                  onClick={() => setPage(1)}
                >
                  首页
                </button>
                <button
                  type="button"
                  className="btn-secondary"
                  disabled={currentPage <= 1}
                  onClick={() =>
                    setPage((value) => Math.max(1, value - 1))
                  }
                >
                  上一页
                </button>
                <strong>
                  {currentPage} / {pageCount}
                </strong>
                <button
                  type="button"
                  className="btn-secondary"
                  disabled={currentPage >= pageCount}
                  onClick={() =>
                    setPage((value) =>
                      Math.min(pageCount, value + 1),
                    )
                  }
                >
                  下一页
                </button>
                <button
                  type="button"
                  className="btn-secondary"
                  disabled={currentPage >= pageCount}
                  onClick={() => setPage(pageCount)}
                >
                  末页
                </button>
              </div>
            </div>
          </>
        ) : (
          <div className="empty-state">
            {rows.length
              ? "没有符合当前搜索或筛选条件的考勤记录。"
              : "当前时间范围尚未生成员工考勤结果，请先完成对应月份的工时计算。"}
          </div>
        )}
      </section>
    </div>
  );
}
