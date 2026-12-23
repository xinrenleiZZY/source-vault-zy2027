"use client";

import { FormEvent, useEffect, useMemo, useState } from "react";
import { useCompanies } from "@/components/useCompanies";
import {
  DateRangePicker,
  type DateRangeValue,
} from "@/components/CalendarControls";
import Modal from "@/components/Modal";
import {
  api,
  type AttendanceGroup,
  type CalendarDate,
  type CalendarScope,
  type CalendarSyncItem,
  type Employee,
  type HolidayUpdatePreview,
  type Shift,
} from "@/lib/attendance-api";
import {
  CHINA_GENERAL_HOLIDAYS,
  CHINA_GENERAL_HOLIDAY_YEARS,
  CHINA_HOLIDAY_SOURCE,
} from "@/lib/china-holidays";

const typeLabels: Record<CalendarDate["day_type"], string> = {
  STATUTORY_HOLIDAY: "法定节假日",
  COMPANY_HOLIDAY: "公司假日",
  MAKEUP_WORKDAY: "调休补班日",
};

const holidayActionLabels = {
  CREATE: "新增",
  UPDATE: "覆盖",
  SKIP: "无变化",
} as const;

type EditorMode = "create" | "edit";
type SyncStep = "select" | "preview";

const overviewZoomLabels = ["年", "半年", "季度", "月", "周", "日"] as const;

interface EditorState {
  mode: EditorMode;
  calendarId?: number;
  start: string;
  end: string;
  dayType: CalendarDate["day_type"];
  name: string;
  scopeType: CalendarDate["scope_type"];
  scopeKeys: string[];
}

interface GanttRow {
  key: string;
  name: string;
  dayType: CalendarDate["day_type"];
  scope: string;
  start: string;
  end: string;
}

interface GanttWindow {
  start: string;
  end: string;
  label: string;
}

interface GanttTick {
  key: string;
  label: string;
  start: string;
  end: string;
}

function localDate(value = new Date()) {
  return `${value.getFullYear()}-${String(value.getMonth() + 1).padStart(
    2,
    "0",
  )}-${String(value.getDate()).padStart(2, "0")}`;
}

function datesBetween(start: string, end: string) {
  const result: string[] = [];
  const cursor = new Date(`${start}T00:00:00`);
  const last = new Date(`${end}T00:00:00`);
  while (cursor <= last) {
    result.push(localDate(cursor));
    cursor.setDate(cursor.getDate() + 1);
  }
  return result;
}

function nextDate(value: string) {
  const date = new Date(`${value}T00:00:00`);
  date.setDate(date.getDate() + 1);
  return localDate(date);
}

function dayNumber(value: string) {
  return Math.floor(
    Date.parse(`${value}T00:00:00Z`) / (24 * 60 * 60 * 1000),
  );
}

function addDays(value: string, days: number) {
  const date = new Date(`${value}T00:00:00`);
  date.setDate(date.getDate() + days);
  return localDate(date);
}

function addMonths(value: Date, months: number) {
  return new Date(value.getFullYear(), value.getMonth() + months, 1);
}

function startOfWeek(value: Date) {
  const result = new Date(value.getFullYear(), value.getMonth(), value.getDate());
  const offset = (result.getDay() + 6) % 7;
  result.setDate(result.getDate() - offset);
  return result;
}

function overviewWindow(anchorValue: string, zoom: number): GanttWindow {
  const anchor = new Date(`${anchorValue}T00:00:00`);
  const year = anchor.getFullYear();
  const month = anchor.getMonth();
  let start: Date;
  let end: Date;
  let label: string;

  if (zoom === 0) {
    start = new Date(year, 0, 1);
    end = new Date(year + 1, 0, 1);
    label = `${year} 年`;
  } else if (zoom === 1) {
    const half = month < 6 ? 0 : 6;
    start = new Date(year, half, 1);
    end = new Date(year, half + 6, 1);
    label = `${year} 年${half === 0 ? "上" : "下"}半年`;
  } else if (zoom === 2) {
    const quarter = Math.floor(month / 3) * 3;
    start = new Date(year, quarter, 1);
    end = new Date(year, quarter + 3, 1);
    label = `${year} 年第 ${quarter / 3 + 1} 季度`;
  } else if (zoom === 3) {
    start = new Date(year, month, 1);
    end = new Date(year, month + 1, 1);
    label = `${year} 年 ${month + 1} 月`;
  } else if (zoom === 4) {
    start = startOfWeek(anchor);
    end = new Date(
      start.getFullYear(),
      start.getMonth(),
      start.getDate() + 7,
    );
    const last = new Date(end);
    last.setDate(last.getDate() - 1);
    label = `${start.getMonth() + 1} 月 ${start.getDate()} 日 - ${
      last.getMonth() + 1
    } 月 ${last.getDate()} 日`;
  } else {
    start = new Date(year, month, anchor.getDate());
    end = new Date(year, month, anchor.getDate() + 1);
    label = `${year} 年 ${month + 1} 月 ${anchor.getDate()} 日 · 周${
      "日一二三四五六"[anchor.getDay()]
    }`;
  }

  return {
    start: localDate(start),
    end: localDate(end),
    label,
  };
}

function moveOverviewAnchor(value: string, zoom: number, direction: -1 | 1) {
  const anchor = new Date(`${value}T00:00:00`);
  if (zoom === 0) {
    return localDate(new Date(anchor.getFullYear() + direction, anchor.getMonth(), 1));
  }
  if (zoom === 1) {
    return localDate(addMonths(anchor, direction * 6));
  }
  if (zoom === 2) {
    return localDate(addMonths(anchor, direction * 3));
  }
  if (zoom === 3) {
    return localDate(addMonths(anchor, direction));
  }
  if (zoom === 4) {
    return addDays(value, direction * 7);
  }
  return addDays(value, direction);
}

function ganttTicks(
  window: GanttWindow,
  zoom: number,
  anchorValue: string,
): GanttTick[] {
  const start = new Date(`${window.start}T00:00:00`);
  const end = new Date(`${window.end}T00:00:00`);
  const ticks: GanttTick[] = [];

  if (zoom <= 2) {
    const cursor = new Date(start);
    while (cursor < end) {
      const next = addMonths(cursor, 1);
      ticks.push({
        key: localDate(cursor),
        label: `${cursor.getMonth() + 1}月`,
        start: localDate(cursor),
        end: localDate(next),
      });
      cursor.setMonth(cursor.getMonth() + 1);
    }
    return ticks;
  }

  if (zoom === 3) {
    let cursor = window.start;
    while (cursor < window.end) {
      const proposed = addDays(cursor, 7);
      const next = proposed > window.end ? window.end : proposed;
      ticks.push({
        key: cursor,
        label: `${Number(cursor.slice(8, 10))}日`,
        start: cursor,
        end: next,
      });
      cursor = next;
    }
    return ticks;
  }

  if (zoom === 4) {
    for (let index = 0; index < 7; index += 1) {
      const current = addDays(window.start, index);
      const date = new Date(`${current}T00:00:00`);
      ticks.push({
        key: current,
        label: `周${"日一二三四五六"[date.getDay()]} ${date.getMonth() + 1}/${
          date.getDate()
        }`,
        start: current,
        end: addDays(current, 1),
      });
    }
    return ticks;
  }

  const anchor = new Date(`${anchorValue}T00:00:00`);
  return [
    {
      key: window.start,
      label: `${anchor.getMonth() + 1} 月 ${anchor.getDate()} 日 · 周${
        "日一二三四五六"[anchor.getDay()]
      }`,
      start: window.start,
      end: window.end,
    },
  ];
}

function scopeKey(scope: CalendarScope) {
  return `${scope.attendance_group_id}::${scope.shift_id}`;
}

function emptyEditor(): EditorState {
  const value = localDate();
  return {
    mode: "create",
    start: value,
    end: value,
    dayType: "STATUTORY_HOLIDAY",
    name: "",
    scopeType: "COMPANY",
    scopeKeys: [],
  };
}

export default function CalendarPage() {
  const { companies, companyId, setCompanyId, loading: companyLoading } =
    useCompanies();
  const [items, setItems] = useState<CalendarDate[]>([]);
  const [groups, setGroups] = useState<AttendanceGroup[]>([]);
  const [shifts, setShifts] = useState<Shift[]>([]);
  const [employees, setEmployees] = useState<Employee[]>([]);
  const [yearFilter, setYearFilter] = useState("CURRENT");
  const [dateRangeFilter, setDateRangeFilter] = useState<DateRangeValue>({
    start: "",
    end: "",
  });
  const [weekdayFilter, setWeekdayFilter] = useState("");
  const [nameQuery, setNameQuery] = useState("");
  const [editor, setEditor] = useState<EditorState | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<CalendarDate | null>(null);
  const [affectedTarget, setAffectedTarget] = useState<CalendarDate | null>(null);
  const [syncOpen, setSyncOpen] = useState(false);
  const [syncStep, setSyncStep] = useState<SyncStep>("select");
  const [syncSearch, setSyncSearch] = useState("");
  const [syncSelectedIds, setSyncSelectedIds] = useState<number[]>([]);
  const [syncCompanyIds, setSyncCompanyIds] = useState<string[]>([]);
  const [syncPreview, setSyncPreview] = useState<CalendarSyncItem[]>([]);
  const [syncSummary, setSyncSummary] = useState<Record<string, number>>({});
  const [syncFinished, setSyncFinished] = useState(false);
  const [syncNotice, setSyncNotice] = useState<{
    type: "success" | "warning";
    text: string;
  } | null>(null);
  const [overviewOpen, setOverviewOpen] = useState(false);
  const [overviewYear, setOverviewYear] = useState(
    String(new Date().getFullYear()),
  );
  const [overviewAnchor, setOverviewAnchor] = useState(localDate());
  const [overviewZoom, setOverviewZoom] = useState(0);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [holidayOpen, setHolidayOpen] = useState(false);
  const [holidayCountry, setHolidayCountry] = useState("CN");
  const [holidayYear, setHolidayYear] = useState(() => {
    const current = String(new Date().getFullYear());
    return CHINA_GENERAL_HOLIDAY_YEARS.includes(Number(current))
      ? current
      : String(
          CHINA_GENERAL_HOLIDAY_YEARS.at(-1) || new Date().getFullYear(),
        );
  });
  const [holidayPreview, setHolidayPreview] =
    useState<HolidayUpdatePreview | null>(null);
  const [holidayBusy, setHolidayBusy] = useState(false);

  const currentYear = String(new Date().getFullYear());

  const load = async () => {
    if (!companyId) return;
    setBusy(true);
    setError("");
    try {
      const [calendarItems, groupItems, shiftItems, employeeItems] = await Promise.all([
        api.calendar(companyId),
        api.groups(companyId),
        api.shifts(companyId),
        api.employees(companyId, true),
      ]);
      setItems(calendarItems);
      setGroups(groupItems);
      setShifts(shiftItems);
      setEmployees(employeeItems);
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "节假日加载失败");
    } finally {
      setBusy(false);
    }
  };

  useEffect(() => {
    if (!companyId) return;
    setHolidayPreview(null);
    setHolidayOpen(false);
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [companyId]);

  const years = useMemo(
    () =>
      [
        ...new Set([
          currentYear,
          ...items.map((item) => item.work_date.slice(0, 4)),
        ]),
      ].sort(),
    [currentYear, items],
  );
  const overviewYears = useMemo(
    () => [...new Set([...years, overviewYear])].sort(),
    [overviewYear, years],
  );

  const filteredItems = useMemo(() => {
    const selectedYear =
      yearFilter === "CURRENT" ? currentYear : yearFilter;
    const keyword = nameQuery.trim().toLowerCase();
    const hasDateRange = Boolean(
      dateRangeFilter.start && dateRangeFilter.end,
    );
    return items.filter((item) => {
      if (
        !hasDateRange &&
        yearFilter !== "ALL" &&
        !item.work_date.startsWith(selectedYear)
      ) {
        return false;
      }
      if (
        hasDateRange &&
        (item.work_date < dateRangeFilter.start ||
          item.work_date > dateRangeFilter.end)
      ) {
        return false;
      }
      if (
        weekdayFilter !== "" &&
        new Date(`${item.work_date}T00:00:00`).getDay() !==
          Number(weekdayFilter)
      ) {
        return false;
      }
      if (
        keyword &&
        !item.name.toLowerCase().includes(keyword)
      ) {
        return false;
      }
      return true;
    });
  }, [
    currentYear,
    dateRangeFilter.end,
    dateRangeFilter.start,
    items,
    nameQuery,
    weekdayFilter,
    yearFilter,
  ]);

  const groupNames = useMemo(
    () =>
      Object.fromEntries(
        groups.map((item) => [item.attendance_group_id, item.group_name]),
      ),
    [groups],
  );
  const shiftNames = useMemo(
    () =>
      Object.fromEntries(
        shifts.map((item) => [item.shift_id, item.shift_name]),
      ),
    [shifts],
  );
  const scopeOptions = useMemo(
    () =>
      groups.flatMap((group) =>
        shifts.map((shift) => ({
          key: `${group.attendance_group_id}::${shift.shift_id}`,
          groupId: group.attendance_group_id,
          shiftId: shift.shift_id,
          label: `${group.group_name} -- ${shift.shift_name}`,
        })),
      ),
    [groups, shifts],
  );

  const scopeLabel = (item: Pick<CalendarDate, "scope_type" | "scopes">) => {
    if (item.scope_type === "COMPANY" || !item.scopes.length) {
      return "公司全局生效";
    }
    return item.scopes
      .map(
        (scope) =>
          `${groupNames[scope.attendance_group_id] || scope.attendance_group_id} -- ${
            shiftNames[scope.shift_id] || scope.shift_id
          }`,
      )
      .join("；");
  };

  const affectedEmployees = (item: CalendarDate) => {
    if (item.scope_type === "COMPANY") return employees;
    return employees.filter((employee) =>
      item.scopes.some(
        (scope) =>
          scope.attendance_group_id === employee.attendance_group_id &&
          scope.shift_id === employee.shift_id,
      ),
    );
  };

  const counts = useMemo(
    () => ({
      holidays: items.filter((item) => item.day_type !== "MAKEUP_WORKDAY")
        .length,
      makeups: items.filter((item) => item.day_type === "MAKEUP_WORKDAY")
        .length,
      scoped: items.filter((item) => item.scope_type === "GROUP_SHIFT").length,
    }),
    [items],
  );

  const openCreate = () => {
    setError("");
    setMessage("");
    setEditor(emptyEditor());
  };

  const openHolidayUpdate = () => {
    setError("");
    setMessage("");
    setHolidayPreview(null);
    setHolidayBusy(false);
    setHolidayCountry("CN");
    setHolidayYear(
      CHINA_GENERAL_HOLIDAY_YEARS.includes(Number(holidayYear))
        ? holidayYear
        : String(new Date().getFullYear()),
    );
    setHolidayOpen(true);
  };

  const previewHolidayUpdate = async () => {
    if (!companyId) return;
    setHolidayBusy(true);
    setError("");
    setMessage("");
    try {
      setHolidayPreview(
        await api.previewHolidayUpdate(
          companyId,
          holidayCountry,
          Number(holidayYear),
        ),
      );
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "节假日更新预览失败");
    } finally {
      setHolidayBusy(false);
    }
  };

  const applyHolidayUpdate = async () => {
    if (!companyId || !holidayPreview) return;
    setHolidayBusy(true);
    setError("");
    try {
      const result = await api.applyHolidayUpdate(
        companyId,
        holidayCountry,
        Number(holidayYear),
      );
      setHolidayPreview(result);
      setMessage(
        `${holidayYear} 年中国节假日更新完成：新增 ${
          result.summary.create
        } 天，覆盖 ${result.summary.update} 天，无变化 ${
          result.summary.skip
        } 天。`,
      );
      await load();
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "节假日更新失败");
    } finally {
      setHolidayBusy(false);
    }
  };

  const openEdit = (item: CalendarDate) => {
    setError("");
    setMessage("");
    setEditor({
      mode: "edit",
      calendarId: item.id,
      start: item.work_date,
      end: item.work_date,
      dayType: item.day_type,
      name: item.name,
      scopeType: item.scope_type,
      scopeKeys: item.scopes.map(scopeKey),
    });
  };

  const submitEditor = async (event: FormEvent) => {
    event.preventDefault();
    if (!companyId || !editor || !editor.start || !editor.end) return;
    if (
      editor.scopeType === "GROUP_SHIFT" &&
      editor.scopeKeys.length === 0
    ) {
      setError("指定考勤组和班次时，至少选择一个生效范围。");
      return;
    }
    setBusy(true);
    setError("");
    setMessage("");
    try {
      const scopes = editor.scopeKeys.map((key) => {
        const [attendance_group_id, shift_id] = key.split("::");
        return { attendance_group_id, shift_id };
      });
      const payload = {
        day_type: editor.dayType,
        name: editor.name.trim(),
        scope_type: editor.scopeType,
        scopes: editor.scopeType === "COMPANY" ? [] : scopes,
      };
      if (editor.mode === "edit" && editor.calendarId) {
        await api.updateCalendar(companyId, editor.calendarId, {
          work_date: editor.start,
          ...payload,
        });
        setMessage("公司日历覆盖项已更新，重新生成排班后生效。");
      } else {
        const dates = datesBetween(editor.start, editor.end);
        const result = await api.createCalendar(
          companyId,
          dates.map((work_date) => ({ work_date, ...payload })),
        );
        const warnings = Array.isArray(result?.warnings)
          ? result.warnings as Array<{ message?: string }>
          : [];
        setMessage(
          warnings.length
            ? `${editor.start} 至 ${editor.end} 的 ${dates.length} 天已保存。提醒：${warnings.map((item) => item.message).filter(Boolean).join("；")}`
            : `${editor.start} 至 ${editor.end} 的 ${dates.length} 天已保存，重新生成排班后生效。`,
        );
      }
      setEditor(null);
      await load();
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "日期保存失败");
    } finally {
      setBusy(false);
    }
  };

  const deleteCalendar = async () => {
    if (!companyId || !deleteTarget) return;
    setBusy(true);
    setError("");
    setMessage("");
    try {
      await api.deleteCalendar(companyId, deleteTarget.id);
      setMessage(`${deleteTarget.work_date} 的覆盖项已删除。`);
      setDeleteTarget(null);
      await load();
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "日期删除失败");
    } finally {
      setBusy(false);
    }
  };

  const openSync = () => {
    setError("");
    setMessage("");
    setSyncStep("select");
    setSyncSearch("");
    setSyncSelectedIds([]);
    setSyncCompanyIds([]);
    setSyncPreview([]);
    setSyncSummary({});
    setSyncFinished(false);
    setSyncNotice(null);
    setSyncOpen(true);
  };

  const confirmSync = async () => {
    if (!companyId) return;
    if (!syncSelectedIds.length || !syncCompanyIds.length) {
      setError("请至少选择一个公司日历覆盖项和一个目标公司。");
      return;
    }
    setBusy(true);
    setError("");
    setSyncNotice(null);
    setSyncFinished(false);
    try {
      const result = await api.previewCalendarSync(
        companyId,
        syncSelectedIds,
        syncCompanyIds,
      );
      setSyncPreview(result.items);
      setSyncSummary(result.summary);
      setSyncStep("preview");
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "生成同步预览失败");
    } finally {
      setBusy(false);
    }
  };

  const startSync = async () => {
    if (!companyId) return;
    setBusy(true);
    setError("");
    setMessage("");
    setSyncNotice(null);
    try {
      const result = await api.syncCalendar(
        companyId,
        syncSelectedIds,
        syncCompanyIds,
      );
      setSyncPreview(result.items);
      setSyncSummary(result.summary);
      const synced = Number(result.summary.synced || 0);
      const skipped = Number(result.summary.skipped || 0);
      const notice = `同步完成：成功 ${synced} 项，跳过 ${skipped} 项。`;
      setSyncFinished(true);
      setSyncNotice({
        type: skipped > 0 ? "warning" : "success",
        text: notice,
      });
      setMessage(notice);
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "公司日历同步失败");
    } finally {
      setBusy(false);
    }
  };

  const filteredSyncItems = useMemo(() => {
    const keyword = syncSearch.trim().toLowerCase();
    return filteredItems.filter((item) =>
      [item.work_date, item.name, typeLabels[item.day_type], scopeLabel(item)]
        .join(" ")
        .toLowerCase()
        .includes(keyword),
    );
  }, [filteredItems, groupNames, shiftNames, syncSearch]);

  const ganttRows = useMemo(() => {
    const grouped = new Map<string, CalendarDate[]>();
    for (const item of items) {
      const key = `${item.name}|${item.day_type}|${scopeLabel(item)}`;
      const current = grouped.get(key) || [];
      current.push(item);
      grouped.set(key, current);
    }
    const rows: GanttRow[] = [];
    for (const [key, values] of grouped) {
      const sorted = [...values].sort((a, b) =>
        a.work_date.localeCompare(b.work_date),
      );
      let start = sorted[0]?.work_date;
      let end = sorted[0]?.work_date;
      for (const item of sorted.slice(1)) {
        if (item.work_date === nextDate(end)) {
          end = item.work_date;
        } else {
          rows.push({
            key: `${key}-${start}`,
            name: sorted[0].name,
            dayType: sorted[0].day_type,
            scope: scopeLabel(sorted[0]),
            start,
            end,
          });
          start = item.work_date;
          end = item.work_date;
        }
      }
      if (start && end) {
        rows.push({
          key: `${key}-${start}`,
          name: sorted[0].name,
          dayType: sorted[0].day_type,
          scope: scopeLabel(sorted[0]),
          start,
          end,
        });
      }
    }
    return rows.sort((a, b) => a.start.localeCompare(b.start));
  }, [groupNames, items, shiftNames]);

  const currentOverviewWindow = useMemo(
    () => overviewWindow(overviewAnchor, overviewZoom),
    [overviewAnchor, overviewZoom],
  );
  const currentGanttTicks = useMemo(
    () => ganttTicks(currentOverviewWindow, overviewZoom, overviewAnchor),
    [currentOverviewWindow, overviewAnchor, overviewZoom],
  );
  const visibleGanttRows = useMemo(
    () =>
      ganttRows.filter(
        (row) =>
          row.end >= currentOverviewWindow.start &&
          row.start < currentOverviewWindow.end,
      ),
    [currentOverviewWindow, ganttRows],
  );

  const openOverview = () => {
    const selectedYear =
      yearFilter === "ALL" || yearFilter === "CURRENT"
        ? currentYear
        : yearFilter;
    const today = localDate();
    setOverviewYear(selectedYear);
    setOverviewAnchor(
      selectedYear === today.slice(0, 4)
        ? today
        : `${selectedYear}-01-01`,
    );
    setOverviewZoom(0);
    setOverviewOpen(true);
  };

  const setOverviewYearAndAnchor = (year: string) => {
    const monthDay = year === currentYear ? localDate().slice(4) : "-01-01";
    setOverviewYear(year);
    setOverviewAnchor(`${year}${monthDay}`);
  };

  const navigateOverview = (direction: -1 | 1) => {
    const next = moveOverviewAnchor(overviewAnchor, overviewZoom, direction);
    setOverviewAnchor(next);
    setOverviewYear(next.slice(0, 4));
  };

  const toggleSyncItem = (id: number) => {
    setSyncSelectedIds((current) =>
      current.includes(id)
        ? current.filter((item) => item !== id)
        : [...current, id],
    );
  };

  const toggleSyncCompany = (id: string) => {
    setSyncCompanyIds((current) =>
      current.includes(id)
        ? current.filter((item) => item !== id)
        : [...current, id],
    );
  };

  return (
    <div className="page calendar-page">
      <section className="page-hero">
        <p className="eyebrow">CALENDAR OVERRIDE</p>
        <h1>节假日与特殊日期</h1>
        <p>
          节假日、补班日和公司特殊日期优先于周期规则；每个覆盖项可作用于公司全局，也可仅作用于指定“考勤组--班次”。
        </p>
      </section>

      <div className="toolbar">
        <select
          className="select"
          value={companyId}
          onChange={(event) => {
            setMessage("");
            setCompanyId(event.target.value);
          }}
          disabled={companyLoading || !companies.length}
        >
          {!companies.length && <option value="">暂无公司</option>}
          {companies.map((company) => (
            <option key={company.company_id} value={company.company_id}>
              {company.company_name}
            </option>
          ))}
        </select>
        <DateRangePicker
          value={dateRangeFilter}
          onChange={setDateRangeFilter}
          ariaLabel="按日期区间筛选日历覆盖项"
          className="calendar-filter-date"
        />
        <select
          className="select calendar-filter-weekday"
          value={weekdayFilter}
          onChange={(event) => setWeekdayFilter(event.target.value)}
          aria-label="按星期筛选日历覆盖项"
        >
          <option value="">全部星期</option>
          <option value="1">周一</option>
          <option value="2">周二</option>
          <option value="3">周三</option>
          <option value="4">周四</option>
          <option value="5">周五</option>
          <option value="6">周六</option>
          <option value="0">周日</option>
        </select>
        <input
          className="input calendar-filter-name"
          value={nameQuery}
          onChange={(event) => setNameQuery(event.target.value)}
          placeholder="搜索名称"
          aria-label="按名称模糊搜索日历覆盖项"
        />
        {(dateRangeFilter.start ||
          dateRangeFilter.end ||
          weekdayFilter ||
          nameQuery) && (
          <button
            type="button"
            className="text-button"
            onClick={() => {
              setDateRangeFilter({ start: "", end: "" });
              setWeekdayFilter("");
              setNameQuery("");
            }}
          >
            清空筛选
          </button>
        )}
        <button className="btn" onClick={openCreate} disabled={!companyId}>
          ＋ 新增假日规则
        </button>
        <button
          className="btn-secondary"
          onClick={openHolidayUpdate}
          disabled={busy || !companyId}
        >
          更新节假日
        </button>
        <button
          className="btn-secondary"
          onClick={openSync}
          disabled={busy || companies.length < 2}
        >
          同步
        </button>
        <button
          className="btn-secondary"
          onClick={openOverview}
          disabled={busy || !items.length}
        >
          总览
        </button>
        <button className="btn-secondary" onClick={() => load()} disabled={busy}>
          刷新
        </button>
      </div>

      {(error || message) && (
        <div className={error ? "card error" : "card success-note"}>
          {error || message}
        </div>
      )}

      <div className="metrics calendar-metrics">
        <article className="metric">
          <span>休息覆盖</span>
          <strong>{counts.holidays}</strong>
          <small>法定及公司假日</small>
        </article>
        <article className="metric">
          <span>补班覆盖</span>
          <strong>{counts.makeups}</strong>
          <small>自动识别为工作日</small>
        </article>
        <article className="metric">
          <span>指定范围</span>
          <strong>{counts.scoped}</strong>
          <small>考勤组 -- 班次</small>
        </article>
        <article className="metric">
          <span>规则优先级</span>
          <strong className="metric-text">具体范围 / 全局</strong>
          <small>高于大小周与单休</small>
        </article>
        <article
          className="metric calendar-source-metric"
          title={CHINA_HOLIDAY_SOURCE}
        >
          <div className="calendar-source-metric-head">
            <span className="calendar-source-badge">CN</span>
            <div>
              <span>中国通用节假日</span>
              <small>已启用</small>
            </div>
          </div>
          <strong className="metric-text">
            {CHINA_GENERAL_HOLIDAY_YEARS[0]}—{
              CHINA_GENERAL_HOLIDAY_YEARS.at(-1)
            }
          </strong>
          <small>
            {CHINA_GENERAL_HOLIDAYS.length} 个日期 · 更新前预览确认
          </small>
        </article>
      </div>

      <section className="card">
        <div className="card-head">
          <h2>公司日历覆盖项</h2>
          <div className="card-head-actions">
            <select
              className="select compact-select"
              value={yearFilter}
              onChange={(event) => setYearFilter(event.target.value)}
              aria-label="筛选年份"
            >
              <option value="CURRENT">今年</option>
              <option value="ALL">全部年份</option>
              {years.map((year) => (
                <option key={year} value={year}>
                  {year} 年
                </option>
              ))}
            </select>
            <span className="badge">{filteredItems.length} 天</span>
          </div>
        </div>
        {!filteredItems.length ? (
          <div className="empty-state">当前筛选条件下暂无覆盖项。</div>
        ) : (
          <div className="table-wrap">
            <table className="table calendar-overrides-table">
              <thead>
                <tr>
                  <th>日期</th>
                  <th>星期</th>
                  <th>类型</th>
                  <th>名称</th>
                  <th>生效范围</th>
                  <th>影响人数</th>
                  <th>对排班影响</th>
                  <th>操作</th>
                </tr>
              </thead>
              <tbody>
                {filteredItems.map((item) => {
                  const date = new Date(`${item.work_date}T00:00:00`);
                  return (
                    <tr key={item.id}>
                      <td className="mono">{item.work_date}</td>
                      <td>周{"日一二三四五六"[date.getDay()]}</td>
                      <td>{typeLabels[item.day_type]}</td>
                      <td>{item.name}</td>
                      <td className="calendar-scope-cell">{scopeLabel(item)}</td>
                      <td>
                        <strong>{affectedEmployees(item).length}</strong>
                        <small className="table-subline">人</small>
                      </td>
                      <td>
                        <span
                          className={`badge ${
                            item.day_type === "MAKEUP_WORKDAY" ? "ok" : "warn"
                          }`}
                        >
                          {item.day_type === "MAKEUP_WORKDAY"
                            ? "强制上班"
                            : "强制休息"}
                        </span>
                      </td>
                      <td>
                        <div className="row-actions">
                          <button
                            className="text-button"
                            onClick={() => setAffectedTarget(item)}
                          >
                            查看影响人员
                          </button>
                          <button
                            className="text-button"
                            onClick={() => openEdit(item)}
                          >
                            编辑
                          </button>
                          <button
                            className="text-button danger"
                            onClick={() => setDeleteTarget(item)}
                          >
                            删除
                          </button>
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <Modal
        open={Boolean(editor)}
        title={editor?.mode === "edit" ? "编辑假日规则" : "新增假日规则"}
        eyebrow="CALENDAR OVERRIDE"
        description="同一天可以保存多个班次或考勤组方案；同一员工当天命中多个方案时，以最后修改的方案为准。"
        size="lg"
        onClose={() => setEditor(null)}
      >
        {editor && (
          <form className="modal-form" onSubmit={submitEditor}>
            <div className="form-grid">
              <div className="field span-2">
                <label>{editor.mode === "edit" ? "日期" : "日期区间"}</label>
                {editor.mode === "edit" ? (
                  <input
                    className="input"
                    type="date"
                    value={editor.start}
                    onChange={(event) =>
                      setEditor({
                        ...editor,
                        start: event.target.value,
                        end: event.target.value,
                      })
                    }
                    required
                  />
                ) : (
                  <DateRangePicker
                    value={{ start: editor.start, end: editor.end }}
                    onChange={(value: DateRangeValue) =>
                      setEditor({
                        ...editor,
                        start: value.start,
                        end: value.end,
                      })
                    }
                    ariaLabel="日历覆盖日期"
                  />
                )}
              </div>
              <div className="field">
                <label>日期类型</label>
                <select
                  className="select"
                  value={editor.dayType}
                  onChange={(event) =>
                    setEditor({
                      ...editor,
                      dayType: event.target.value as CalendarDate["day_type"],
                    })
                  }
                >
                  {Object.entries(typeLabels).map(([value, label]) => (
                    <option key={value} value={value}>
                      {label}
                    </option>
                  ))}
                </select>
              </div>
              <div className="field">
                <label>名称</label>
                <input
                  className="input"
                  value={editor.name}
                  onChange={(event) =>
                    setEditor({ ...editor, name: event.target.value })
                  }
                  placeholder="例如 公司年会 / 春节"
                  required
                />
              </div>
              <div className="field span-2">
                <label>生效范围</label>
                <div className="calendar-scope-mode">
                  <label className="calendar-radio">
                    <input
                      type="radio"
                      name="scopeType"
                      checked={editor.scopeType === "COMPANY"}
                      onChange={() =>
                        setEditor({
                          ...editor,
                          scopeType: "COMPANY",
                          scopeKeys: [],
                        })
                      }
                    />
                    公司全局生效
                  </label>
                  <label className="calendar-radio">
                    <input
                      type="radio"
                      name="scopeType"
                      checked={editor.scopeType === "GROUP_SHIFT"}
                      onChange={() =>
                        setEditor({
                          ...editor,
                          scopeType: "GROUP_SHIFT",
                        })
                      }
                    />
                    指定考勤组 -- 班次
                  </label>
                </div>
              </div>
              {editor.scopeType === "GROUP_SHIFT" && (
                <div className="field span-2">
                  <label>可多选考勤组与班次</label>
                  <div className="calendar-scope-options">
                    {!scopeOptions.length && (
                      <span className="muted">当前公司暂无考勤组或班次。</span>
                    )}
                    {scopeOptions.map((option) => (
                      <label
                        key={option.key}
                        className={`calendar-scope-option ${
                          editor.scopeKeys.includes(option.key)
                            ? "selected"
                            : ""
                        }`}
                      >
                        <input
                          type="checkbox"
                          checked={editor.scopeKeys.includes(option.key)}
                          onChange={() =>
                            setEditor({
                              ...editor,
                              scopeKeys: editor.scopeKeys.includes(option.key)
                                ? editor.scopeKeys.filter(
                                    (item) => item !== option.key,
                                  )
                                : [...editor.scopeKeys, option.key],
                            })
                          }
                        />
                        {option.label}
                      </label>
                    ))}
                  </div>
                </div>
              )}
            </div>
            <div className="modal-note">
              覆盖日期会按现有优先级参与排班计算；保存后需重新生成相关月份排班。
            </div>
            {error && <div className="modal-message error">{error}</div>}
            <div className="modal-footer">
              <button
                type="button"
                className="btn-secondary"
                onClick={() => setEditor(null)}
                disabled={busy}
              >
                取消
              </button>
              <button
                className="btn"
                disabled={
                  busy ||
                  !companyId ||
                  !editor.start ||
                  !editor.end ||
                  !editor.name.trim()
                }
              >
                {busy
                  ? "保存中…"
                  : editor.mode === "edit"
                    ? "保存修改"
                    : "保存日期"}
              </button>
            </div>
          </form>
        )}
      </Modal>

      <Modal
        open={Boolean(affectedTarget)}
        title="查看影响人员"
        eyebrow="AFFECTED EMPLOYEES"
        description={
          affectedTarget
            ? `${affectedTarget.work_date} · ${affectedTarget.name} · ${scopeLabel(
                affectedTarget,
              )}`
            : undefined
        }
        size="lg"
        onClose={() => setAffectedTarget(null)}
      >
        {affectedTarget && (
          <div className="affected-employee-modal">
            <div className="affected-employee-summary">
              <strong>{affectedEmployees(affectedTarget).length}</strong>
              <span>
                {affectedTarget.day_type === "MAKEUP_WORKDAY"
                  ? "人将按补班工作日处理"
                  : "人将按休息日处理"}
              </span>
            </div>
            {!affectedEmployees(affectedTarget).length ? (
              <div className="empty-state">
                当前没有参与考勤人员匹配此覆盖范围。
              </div>
            ) : (
              <div className="table-wrap">
                <table className="table">
                  <thead>
                    <tr>
                      <th>人员</th>
                      <th>部门</th>
                      <th>规则分组</th>
                      <th>考勤组</th>
                      <th>班次</th>
                    </tr>
                  </thead>
                  <tbody>
                    {affectedEmployees(affectedTarget).map((employee) => (
                      <tr key={employee.attendance_employee_id}>
                        <td>
                          <strong>{employee.employee_name}</strong>
                          <small className="mono table-subline">
                            {employee.attendance_employee_id}
                          </small>
                        </td>
                        <td>{employee.department_name || "未分部门"}</td>
                        <td>{employee.personnel_group_code}</td>
                        <td>
                          {groupNames[employee.attendance_group_id || ""] ||
                            employee.attendance_group_id ||
                            "—"}
                        </td>
                        <td>
                          {shiftNames[employee.shift_id] ||
                            employee.shift_id ||
                            "—"}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            <div className="modal-footer">
              <button
                type="button"
                className="btn-secondary"
                onClick={() => setAffectedTarget(null)}
              >
                关闭
              </button>
            </div>
          </div>
        )}
      </Modal>

      <Modal
        open={Boolean(deleteTarget)}
        title="删除日历覆盖项"
        eyebrow="DELETE CALENDAR OVERRIDE"
        description="删除后，该日期将重新按原有周期规则计算。"
        size="sm"
        onClose={() => setDeleteTarget(null)}
      >
        {deleteTarget && (
          <div className="modal-form">
            <div className="calendar-delete-summary">
              <strong>{deleteTarget.work_date}</strong>
              <span>{deleteTarget.name}</span>
              <small>{scopeLabel(deleteTarget)}</small>
            </div>
            <div className="modal-footer">
              <button
                className="btn-secondary"
                onClick={() => setDeleteTarget(null)}
                disabled={busy}
              >
                取消
              </button>
              <button
                className="btn-danger"
                onClick={deleteCalendar}
                disabled={busy}
              >
                {busy ? "删除中…" : "确认删除"}
              </button>
            </div>
          </div>
        )}
      </Modal>

      <Modal
        open={holidayOpen}
        title="更新中国节假日"
        eyebrow="HOLIDAY UPDATE"
        description="选择国区和年份，先生成更新预览。确认后新增缺失节日，并用最新节假日安排覆盖同日期的旧数据。"
        size="xl"
        onClose={() => {
          setHolidayOpen(false);
          setHolidayPreview(null);
        }}
      >
        <div className="holiday-update-modal">
          <section className="holiday-update-toolbar">
            <div className="field">
              <label>国区</label>
              <select
                className="select"
                value={holidayCountry}
                onChange={(event) => {
                  setHolidayCountry(event.target.value);
                  setHolidayPreview(null);
                }}
              >
                <option value="CN">中国</option>
              </select>
            </div>
            <div className="field">
              <label>年份</label>
              <select
                className="select"
                value={holidayYear}
                onChange={(event) => {
                  setHolidayYear(event.target.value);
                  setHolidayPreview(null);
                }}
              >
                {CHINA_GENERAL_HOLIDAY_YEARS.map((year) => (
                  <option key={year} value={year}>
                    {year} 年
                  </option>
                ))}
              </select>
            </div>
            <button
              type="button"
              className="btn"
              onClick={previewHolidayUpdate}
              disabled={holidayBusy || !companyId}
            >
              {holidayBusy && !holidayPreview ? "预览中…" : "预览"}
            </button>
          </section>

          {!holidayPreview ? (
            <div className="empty-state">
              选择年份后点击“预览”，查看将要新增和覆盖的节假日数据。
            </div>
          ) : (
            <div className="holiday-update-preview">
              <div className="holiday-update-summary">
                <article>
                  <span>新增节日</span>
                  <strong>{holidayPreview.summary.create}</strong>
                  <small>当前日历中不存在</small>
                </article>
                <article>
                  <span>覆盖旧数据</span>
                  <strong>{holidayPreview.summary.update}</strong>
                  <small>同日期内容不一致</small>
                </article>
                <article>
                  <span>无变化</span>
                  <strong>{holidayPreview.summary.skip}</strong>
                  <small>已经与标准一致</small>
                </article>
                <article>
                  <span>更新项合计</span>
                  <strong>
                    {holidayPreview.summary.create +
                      holidayPreview.summary.update}
                  </strong>
                  <small>{holidayPreview.country_name} · {holidayPreview.year}</small>
                </article>
              </div>
              <div className="holiday-update-source">
                <strong>数据来源</strong>
                <span>{holidayPreview.source}</span>
              </div>
              <div className="holiday-update-table">
                <div className="table-wrap">
                  <table className="table">
                    <thead>
                      <tr>
                        <th>日期</th>
                        <th>星期</th>
                        <th>更新动作</th>
                        <th>最新名称</th>
                        <th>最新类型</th>
                        <th>当前数据</th>
                      </tr>
                    </thead>
                    <tbody>
                      {holidayPreview.items.map((item) => {
                        const currentDate = new Date(
                          `${item.work_date}T00:00:00`,
                        );
                        return (
                          <tr key={item.work_date}>
                            <td className="mono">{item.work_date}</td>
                            <td>周{"日一二三四五六"[currentDate.getDay()]}</td>
                            <td>
                              <span
                                className={`badge ${
                                  item.action === "CREATE"
                                    ? "ok"
                                    : item.action === "UPDATE"
                                      ? "error"
                                      : ""
                                }`}
                              >
                                {holidayActionLabels[item.action]}
                              </span>
                            </td>
                            <td>{item.name}</td>
                            <td>{typeLabels[item.day_type]}</td>
                            <td className="holiday-update-current">
                              {item.current
                                ? `${item.current.name} · ${
                                    typeLabels[item.current.day_type]
                                  }`
                                : "无"}
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              </div>
              {holidayPreview.applied && (
                <div className="holiday-update-success" role="status">
                  更新完成，共处理 {holidayPreview.changed_count || 0} 个日期。
                </div>
              )}
            </div>
          )}

          {error && <div className="modal-message error">{error}</div>}
          <div className="modal-footer">
            <button
              type="button"
              className="btn-secondary"
              onClick={() => {
                setHolidayOpen(false);
                setHolidayPreview(null);
              }}
              disabled={holidayBusy}
            >
              取消
            </button>
            <button
              type="button"
              className="btn"
              onClick={applyHolidayUpdate}
              disabled={
                holidayBusy ||
                !holidayPreview ||
                Boolean(holidayPreview.applied) ||
                holidayPreview.summary.create + holidayPreview.summary.update ===
                  0
              }
            >
              {holidayBusy && holidayPreview
                ? "更新中…"
                : holidayPreview?.applied
                  ? "更新完成"
                  : "确认更新"}
            </button>
          </div>
        </div>
      </Modal>

      <Modal
        open={syncOpen}
        title="跨公司同步日历覆盖项"
        eyebrow="CALENDAR SYNC"
        description="选择源日历项和目标公司，先生成同步预览，再确认写入。考勤组--班次范围会按名称自动映射到目标公司。"
        size="xl"
        onClose={() => setSyncOpen(false)}
      >
        <div className="calendar-sync-modal">
          <div className="calendar-sync-top">
            <button
              className="btn"
              onClick={() => {
                if (syncStep === "preview") {
                  setSyncStep("select");
                  setSyncFinished(false);
                  setSyncNotice(null);
                } else {
                  void confirmSync();
                }
              }}
              disabled={busy}
            >
              {syncStep === "preview" ? "重新选择" : "确认同步"}
            </button>
            <span>
              已选择 {syncSelectedIds.length} 个公司日历覆盖项
              {syncCompanyIds.length
                ? ` · ${syncCompanyIds.length} 个目标公司`
                : ""}
            </span>
          </div>

          {syncStep === "select" ? (
            <div className="calendar-sync-columns">
              <section className="calendar-sync-column">
                <div className="calendar-sync-column-head">
                  <strong>公司日历覆盖项</strong>
                  <span>{syncSelectedIds.length} 已选</span>
                </div>
                <input
                  className="input"
                  value={syncSearch}
                  onChange={(event) => setSyncSearch(event.target.value)}
                  placeholder="搜索日期、名称、类型或范围"
                />
                <div className="calendar-sync-list">
                  {filteredSyncItems.map((item) => (
                    <label
                      key={item.id}
                      className={`calendar-sync-option ${
                        syncSelectedIds.includes(item.id) ? "selected" : ""
                      }`}
                    >
                      <input
                        type="checkbox"
                        checked={syncSelectedIds.includes(item.id)}
                        onChange={() => toggleSyncItem(item.id)}
                      />
                      <span>
                        <strong>
                          {item.work_date} · {item.name}
                        </strong>
                        <small>
                          {typeLabels[item.day_type]} · {scopeLabel(item)}
                        </small>
                      </span>
                    </label>
                  ))}
                </div>
              </section>
              <section className="calendar-sync-column">
                <div className="calendar-sync-column-head">
                  <strong>目标公司</strong>
                  <span>{syncCompanyIds.length} 已选</span>
                </div>
                <div className="calendar-sync-list">
                  {companies
                    .filter((company) => company.company_id !== companyId)
                    .map((company) => (
                      <label
                        key={company.company_id}
                        className={`calendar-sync-option ${
                          syncCompanyIds.includes(company.company_id)
                            ? "selected"
                            : ""
                        }`}
                      >
                        <input
                          type="checkbox"
                          checked={syncCompanyIds.includes(company.company_id)}
                          onChange={() =>
                            toggleSyncCompany(company.company_id)
                          }
                        />
                        <span>
                          <strong>{company.company_name}</strong>
                          <small>{company.company_id}</small>
                        </span>
                      </label>
                    ))}
                </div>
              </section>
            </div>
          ) : (
            <div className="calendar-sync-preview">
              {syncNotice && (
                <div
                  className={`calendar-sync-notice ${
                    syncNotice.type === "success" ? "is-success" : "is-warning"
                  }`}
                  role="status"
                >
                  <strong>{syncNotice.text}</strong>
                </div>
              )}
              <div className="calendar-sync-preview-head">
                <span>
                  {syncFinished
                    ? `已同步 ${syncSummary.synced || 0} 项 · 跳过 ${
                        syncSummary.skipped || 0
                      } 项`
                    : `可同步 ${syncSummary.ready || 0} 项 · 阻断 ${
                        syncSummary.blocked || 0
                      } 项`}
                </span>
                <button
                  className="btn"
                  onClick={startSync}
                  disabled={busy || syncFinished}
                >
                  {busy ? "同步中…" : syncFinished ? "同步完成" : "开始同步"}
                </button>
              </div>
              <div className="table-wrap">
                <table className="table">
                  <thead>
                    <tr>
                      <th>日期</th>
                      <th>覆盖项</th>
                      <th>目标公司</th>
                      <th>动作</th>
                      <th>状态</th>
                      <th>说明</th>
                    </tr>
                  </thead>
                  <tbody>
                    {syncPreview.map((item, index) => (
                      <tr key={`${item.calendar_id}-${item.target_company_id}-${index}`}>
                        <td className="mono">{item.work_date}</td>
                        <td>{item.name}</td>
                        <td>{item.target_company_name}</td>
                        <td>{item.action === "CREATE" ? "新增" : "覆盖"}</td>
                        <td>
                          <span
                            className={`badge ${
                              item.status === "READY" ||
                              item.status === "SYNCED"
                                ? "ok"
                                : item.status === "BLOCKED"
                                  ? "error"
                                  : "warn"
                            }`}
                          >
                            {item.status === "READY"
                              ? "待同步"
                              : item.status === "SYNCED"
                                ? "已同步"
                                : item.status === "BLOCKED"
                                  ? "阻断"
                                  : "跳过"}
                          </span>
                        </td>
                        <td className="reason-cell">{item.reason || "—"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
          {error && <div className="modal-message error">{error}</div>}
        </div>
      </Modal>

      <Modal
        open={overviewOpen}
        title="日历覆盖总览"
        eyebrow="CALENDAR TIMELINE"
        description="按年、半年、季度、月、周或日查看节假日、补班日和特殊日期的持续时间及生效范围。"
        size="xl"
        onClose={() => setOverviewOpen(false)}
      >
        <div className="calendar-gantt-toolbar">
          <div className="calendar-gantt-toolbar-title">
            <strong>日程时间轴甘特图</strong>
            <span>{currentOverviewWindow.label}</span>
          </div>
          <div className="calendar-gantt-toolbar-actions">
            <button
              type="button"
              className="calendar-gantt-nav"
              aria-label="上一个时间范围"
              title="上一个时间范围"
              onClick={() => navigateOverview(-1)}
            >
              ‹
            </button>
            <button
              type="button"
              className="calendar-gantt-nav"
              aria-label="回到今天"
              title="回到今天"
              onClick={() => {
                const today = localDate();
                setOverviewAnchor(today);
                setOverviewYear(today.slice(0, 4));
              }}
            >
              今天
            </button>
            <button
              type="button"
              className="calendar-gantt-nav"
              aria-label="下一个时间范围"
              title="下一个时间范围"
              onClick={() => navigateOverview(1)}
            >
              ›
            </button>
            <select
              className="select"
              value={overviewYear}
              aria-label="选择总览年份"
              onChange={(event) => setOverviewYearAndAnchor(event.target.value)}
            >
              {overviewYears.map((year) => (
                <option key={year} value={year}>
                  {year} 年
                </option>
              ))}
            </select>
          </div>
        </div>
        {!visibleGanttRows.length ? (
          <div className="empty-state">当前时间范围内暂无日历覆盖项。</div>
        ) : (
          <div className="calendar-gantt-shell">
            <div className="calendar-gantt-main">
              <div className="calendar-gantt-header">
                <span className="calendar-gantt-corner">事件 / 生效范围</span>
                <div className="calendar-gantt-axis">
                  {currentGanttTicks.map((tick) => (
                    <span
                      key={tick.key}
                      style={{
                        left: `${
                          ((dayNumber(tick.start) -
                            dayNumber(currentOverviewWindow.start)) /
                            (dayNumber(currentOverviewWindow.end) -
                              dayNumber(currentOverviewWindow.start))) *
                          100
                        }%`,
                        width: `${
                          ((dayNumber(tick.end) - dayNumber(tick.start)) /
                            (dayNumber(currentOverviewWindow.end) -
                              dayNumber(currentOverviewWindow.start))) *
                          100
                        }%`,
                      }}
                    >
                      {tick.label}
                    </span>
                  ))}
                </div>
              </div>
              <div className="calendar-gantt-scroll">
                {visibleGanttRows.map((row) => {
                  const totalDays =
                    dayNumber(currentOverviewWindow.end) -
                    dayNumber(currentOverviewWindow.start);
                  const clippedStart =
                    row.start < currentOverviewWindow.start
                      ? currentOverviewWindow.start
                      : row.start;
                  const rowEnd = nextDate(row.end);
                  const clippedEnd =
                    rowEnd > currentOverviewWindow.end
                      ? currentOverviewWindow.end
                      : rowEnd;
                  const startOffset =
                    dayNumber(clippedStart) -
                    dayNumber(currentOverviewWindow.start);
                  const duration =
                    dayNumber(clippedEnd) - dayNumber(clippedStart);
                  return (
                    <div className="calendar-gantt-row" key={row.key}>
                      <div className="calendar-gantt-label">
                        <strong>{row.name}</strong>
                        <small>{row.scope}</small>
                      </div>
                      <div className="calendar-gantt-track">
                        {currentGanttTicks.map((tick) => (
                          <i
                            key={tick.key}
                            style={{
                              left: `${
                                ((dayNumber(tick.start) -
                                  dayNumber(currentOverviewWindow.start)) /
                                  totalDays) *
                                100
                              }%`,
                              width: `${
                                ((dayNumber(tick.end) -
                                  dayNumber(tick.start)) /
                                  totalDays) *
                                100
                              }%`,
                            }}
                          />
                        ))}
                        <span
                          className={`calendar-gantt-bar ${
                            row.dayType === "MAKEUP_WORKDAY" ? "work" : "rest"
                          }`}
                          style={{
                            left: `${(startOffset / totalDays) * 100}%`,
                            width: `${Math.max(
                              (duration / totalDays) * 100,
                              0.65,
                            )}%`,
                          }}
                          title={`${row.start} 至 ${row.end}`}
                        />
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
            <div className="calendar-gantt-zoom" aria-label="甘特图时间缩放">
              <button
                type="button"
                className="calendar-gantt-zoom-button"
                aria-label="放大时间线"
                title="放大：年 → 半年 → 季度 → 月 → 周 → 日"
                onClick={() =>
                  setOverviewZoom((current) =>
                    Math.min(overviewZoomLabels.length - 1, current + 1),
                  )
                }
                disabled={overviewZoom === overviewZoomLabels.length - 1}
              >
                +
              </button>
              <input
                type="range"
                min={0}
                max={overviewZoomLabels.length - 1}
                step={1}
                value={overviewZoom}
                aria-label="时间维度"
                aria-valuetext={overviewZoomLabels[overviewZoom]}
                onChange={(event) =>
                  setOverviewZoom(Number(event.target.value))
                }
              />
              <button
                type="button"
                className="calendar-gantt-zoom-button"
                aria-label="缩小时间线"
                title="缩小：日 → 周 → 月 → 季度 → 半年 → 年"
                onClick={() =>
                  setOverviewZoom((current) => Math.max(0, current - 1))
                }
                disabled={overviewZoom === 0}
              >
                −
              </button>
              <strong className="calendar-gantt-zoom-label">
                {overviewZoomLabels[overviewZoom]}
              </strong>
            </div>
          </div>
        )}
      </Modal>
    </div>
  );
}
