"use client";

import Link from "next/link";
import { useEffect, useMemo, useRef, useState } from "react";
import { useCompanies } from "@/components/useCompanies";
import {
  MonthPicker,
  MonthRangePicker,
  type MonthRangeValue,
} from "@/components/CalendarControls";
import Modal from "@/components/Modal";
import BatchSubmissionModal from "@/components/pages/BatchSubmissionModal";
import AutoScheduleTasks from "@/components/pages/AutoScheduleTasks";
import FeishuUpdateModal from "@/components/pages/FeishuUpdateModal";
import {
  api,
  type Adjustment,
  type AttendanceGroup,
  type CalendarDate,
  type Employee,
  type Schedule,
  type ScheduleRun,
  type ScheduleSubmission,
  type Shift,
} from "@/lib/attendance-api";

const weekdays = ["日", "一", "二", "三", "四", "五", "六"];

function localMonth(value = new Date()) {
  return `${value.getFullYear()}-${String(value.getMonth() + 1).padStart(2, "0")}`;
}

function monthDays(month: string) {
  const [yearText, monthText] = month.split("-");
  const year = Number(yearText);
  const monthIndex = Number(monthText) - 1;
  const count = new Date(year, monthIndex + 1, 0).getDate();
  return Array.from({ length: count }, (_, index) => {
    const day = index + 1;
    const date = new Date(year, monthIndex, day);
    return {
      day,
      week: weekdays[date.getDay()],
      iso: `${month}-${String(day).padStart(2, "0")}`,
    };
  });
}

function monthsBetween(start: string, end: string) {
  if (!start || !end) return [];
  const [startYear, startMonth] = start.split("-").map(Number);
  const [endYear, endMonth] = end.split("-").map(Number);
  const first = startYear * 12 + startMonth - 1;
  const last = endYear * 12 + endMonth - 1;
  const from = Math.min(first, last);
  const to = Math.max(first, last);
  return Array.from({ length: to - from + 1 }, (_, index) => {
    const serial = from + index;
    return `${Math.floor(serial / 12)}-${String((serial % 12) + 1).padStart(
      2,
      "0",
    )}`;
  });
}

const submissionStatusLabels: Record<string, string> = {
  NOT_GENERATED: "未生成",
  LOCAL_GENERATED: "已生成本地排班",
  REVIEWED: "已复核",
  PREVIEW_PASSED: "提交预演通过",
  BLOCKED: "预演存在阻断",
  NEEDS_RESUBMIT: "待重新提交",
  SUBMITTING: "提交中",
  SUBMITTED: "已提交",
  PARTIAL_FAILED: "部分失败",
  FAILED: "失败",
};

const calendarTypeLabels: Record<CalendarDate["day_type"], string> = {
  STATUTORY_HOLIDAY: "法定节假日",
  COMPANY_HOLIDAY: "公司假日",
  MAKEUP_WORKDAY: "调休补班",
};

const calendarTone: Record<CalendarDate["day_type"], string> = {
  STATUTORY_HOLIDAY: "statutory",
  COMPANY_HOLIDAY: "company",
  MAKEUP_WORKDAY: "makeup",
};

function calendarDateRange(dates: string[]) {
  if (!dates.length) return "";
  const ordered = [...dates].sort();
  const first = ordered[0];
  const last = ordered[ordered.length - 1];
  const short = (value: string) =>
    `${Number(value.slice(5, 7))}/${Number(value.slice(8, 10))}`;
  return first === last ? short(first) : `${short(first)}–${short(last)}`;
}

function calendarLegendItems(items: CalendarDate[]) {
  const grouped = new Map<string, CalendarDate[]>();
  items.forEach((item) => {
    const key = `${item.day_type}:${item.name}`;
    grouped.set(key, [...(grouped.get(key) || []), item]);
  });
  return [...grouped.entries()]
    .map(([key, values]) => {
      const first = values[0];
      return {
        key,
        name: first.name,
        type: first.day_type,
        label: calendarTypeLabels[first.day_type],
        tone: calendarTone[first.day_type],
        range: calendarDateRange(values.map((item) => item.work_date)),
      };
    })
    .sort(
      (left, right) =>
        left.type.localeCompare(right.type) ||
        left.name.localeCompare(right.name, "zh-CN"),
    );
}

function statusTone(status: string) {
  if (["PREVIEW_PASSED", "SUBMITTED", "REVIEWED"].includes(status)) return "ok";
  if (["BLOCKED", "FAILED", "PARTIAL_FAILED"].includes(status)) return "error";
  if (["NEEDS_RESUBMIT", "SUBMITTING"].includes(status)) return "warn";
  return "";
}

function EmployeeFilter({
  employees,
  selected,
  onChange,
}: {
  employees: Employee[];
  selected: string[];
  onChange: (ids: string[]) => void;
}) {
  const [search, setSearch] = useState("");
  const visible = employees.filter((employee) =>
    [employee.employee_name, employee.department_name, employee.personnel_group_code]
      .join(" ")
      .toLowerCase()
      .includes(search.trim().toLowerCase()),
  );
  const summary =
    selected.length === 0 ? "全部人员" : `已选 ${selected.length} 人`;
  return (
    <details className="employee-filter">
      <summary className="btn-secondary employee-filter-trigger">
        <span>人员筛选</span>
        <strong>{summary}</strong>
      </summary>
      <div className="employee-filter-panel">
        <div className="employee-filter-head">
          <strong>选择人员</strong>
          <div>
            <button
              type="button"
              className="text-button"
              onClick={() => onChange(employees.map((item) => item.attendance_employee_id))}
            >
              全选
            </button>
            <button type="button" className="text-button" onClick={() => onChange([])}>
              清空
            </button>
          </div>
        </div>
        <input
          className="input"
          value={search}
          onChange={(event) => setSearch(event.target.value)}
          placeholder="搜索姓名、部门或人员组"
        />
        <div className="employee-filter-list">
          {visible.map((employee) => (
            <label
              key={employee.attendance_employee_id}
              className={`employee-filter-option ${
                selected.includes(employee.attendance_employee_id) ? "selected" : ""
              }`}
            >
              <input
                type="checkbox"
                checked={selected.includes(employee.attendance_employee_id)}
                onChange={() =>
                  onChange(
                    selected.includes(employee.attendance_employee_id)
                      ? selected.filter((id) => id !== employee.attendance_employee_id)
                      : [...selected, employee.attendance_employee_id],
                  )
                }
              />
              <span>
                <strong>{employee.employee_name}</strong>
                <small>
                  {employee.department_name || "未分部门"} ·{" "}
                  {employee.personnel_group_code}
                </small>
              </span>
            </label>
          ))}
          {!visible.length && <div className="empty-state">没有匹配人员。</div>}
        </div>
        <p className="employee-filter-note">
          未选择时默认显示全部人员；选择后仅筛选当前排班矩阵。
        </p>
      </div>
    </details>
  );
}

export default function Schedules({
  mode = "view",
  embedded = false,
}: {
  mode?: "view" | "generate" | "preview";
  embedded?: boolean;
}) {
  const {
    companies,
    companyId,
    setCompanyId,
    loading: companyLoading,
    error: companyError,
    setError,
  } = useCompanies();
  const [month, setMonth] = useState(localMonth);
  const [employees, setEmployees] = useState<Employee[]>([]);
  const [groups, setGroups] = useState<AttendanceGroup[]>([]);
  const [shifts, setShifts] = useState<Shift[]>([]);
  const [schedules, setSchedules] = useState<Schedule[]>([]);
  const [runs, setRuns] = useState<ScheduleRun[]>([]);
  const [calendarItems, setCalendarItems] = useState<CalendarDate[]>([]);
  const [submissions, setSubmissions] = useState<ScheduleSubmission[]>([]);
  const [adjustments, setAdjustments] = useState<Adjustment[]>([]);
  const [selectedEmployees, setSelectedEmployees] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");
  const noticeTimer = useRef<number | null>(null);
  const [customExportOpen, setCustomExportOpen] = useState(false);
  const [exportMonthRange, setExportMonthRange] = useState<MonthRangeValue>({
    start: month,
    end: month,
  });
  const [exportEmployees, setExportEmployees] = useState<string[]>([]);
  const [exportFormat, setExportFormat] = useState<"xlsx" | "csv">("xlsx");
  const [exportType, setExportType] = useState<
    "SYSTEM_INTERNAL" | "FEISHU_GENERAL"
  >("SYSTEM_INTERNAL");
  const [includeRest, setIncludeRest] = useState(true);
  const [exportSearch, setExportSearch] = useState("");
  const [submissionOpen, setSubmissionOpen] = useState(false);
  const [batchSubmissionOpen, setBatchSubmissionOpen] = useState(false);
  const [generateOpen, setGenerateOpen] = useState(false);
  const [statsOpen, setStatsOpen] = useState(false);
  const [feishuUpdateOpen, setFeishuUpdateOpen] = useState(false);
  const [submission, setSubmission] = useState<ScheduleSubmission | null>(null);
  const [submissionBusy, setSubmissionBusy] = useState(false);
  const [feishuWriteEnabled, setFeishuWriteEnabled] = useState(false);
  const loadSequence = useRef(0);

  const days = useMemo(() => monthDays(month), [month]);
  const exportMonths = useMemo(
    () => monthsBetween(exportMonthRange.start, exportMonthRange.end),
    [exportMonthRange.end, exportMonthRange.start],
  );
  const latestRun = runs[0];

  const load = async (retry = false) => {
    if (!companyId) return;
    const sequence = ++loadSequence.current;
    setBusy(true);
    setError("");
    try {
      const requests = [
        api.employees(companyId, true),
        api.groups(companyId),
        api.shifts(companyId),
        api.schedules(companyId, month),
        api.runs(companyId, month),
        api.calendar(companyId).catch(() => []),
      ] as const;
      const [
        employeeItems,
        groupItems,
        shiftItems,
        scheduleItems,
        runItems,
        calendarDateItems,
      ] =
        await Promise.all(requests);
      if (sequence !== loadSequence.current) return;
      setEmployees(employeeItems);
      setGroups(groupItems);
      setShifts(shiftItems);
      setSchedules(scheduleItems);
      setRuns(runItems);
      setCalendarItems(calendarDateItems);
      if (mode === "view") {
        const [submissionItems, adjustmentItems] = await Promise.all([
          api.scheduleSubmissions(companyId, { month }),
          api.adjustments(companyId),
        ]);
        if (sequence !== loadSequence.current) return;
        setSubmissions(submissionItems);
        setAdjustments(adjustmentItems);
      }
      setSelectedEmployees((current) =>
        current.filter((id) =>
          employeeItems.some((item) => item.attendance_employee_id === id),
        ),
      );
    } catch (exc) {
      if (sequence !== loadSequence.current) return;
      const fetchFailed =
        exc instanceof TypeError ||
        (exc instanceof Error && /fetch failed|failed to fetch/i.test(exc.message));
      if (fetchFailed && !retry) {
        window.setTimeout(() => {
          if (sequence === loadSequence.current) void load(true);
        }, 350);
        return;
      }
      setError(
        fetchFailed
          ? "考勤服务连接中断，已自动重试，请稍后再点一次刷新。"
          : exc instanceof Error
            ? exc.message
            : "排班加载失败",
      );
    } finally {
      if (sequence === loadSequence.current) setBusy(false);
    }
  };

  useEffect(() => {
    if (!companyId) return;
    const timer = window.setTimeout(() => void load(), 180);
    return () => window.clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [companyId, month, mode]);

  useEffect(() => {
    if (mode !== "view") return;
    const params = new URLSearchParams(window.location.search);
    if (params.get("generate") === "1") setGenerateOpen(true);
  }, [mode]);

  useEffect(() => {
    void api
      .health()
      .then((health) =>
        setFeishuWriteEnabled(
          Boolean(health.feishu_schedule_write_enabled),
        ),
      )
      .catch(() => setFeishuWriteEnabled(false));
  }, []);

  useEffect(
    () => () => {
      if (noticeTimer.current) window.clearTimeout(noticeTimer.current);
    },
    [],
  );

  function showNotice(text: string) {
    if (!text.trim()) return;
    if (noticeTimer.current) window.clearTimeout(noticeTimer.current);
    const duration = Math.min(10000, Math.max(5000, text.length * 100));
    setNotice(text);
    noticeTimer.current = window.setTimeout(() => {
      setNotice("");
      noticeTimer.current = null;
    }, duration);
  }

  const visibleEmployees = useMemo(
    () =>
      selectedEmployees.length
        ? employees.filter((item) =>
            selectedEmployees.includes(item.attendance_employee_id),
          )
        : employees,
    [employees, selectedEmployees],
  );

  const grouped = useMemo(() => {
    const map = new Map<string, Map<string, Schedule>>();
    schedules.forEach((item) => {
      if (!map.has(item.attendance_employee_id)) {
        map.set(item.attendance_employee_id, new Map());
      }
      map.get(item.attendance_employee_id)?.set(item.work_date, item);
    });
    return visibleEmployees.map((employee) => ({
      employee,
      days: map.get(employee.attendance_employee_id) || new Map(),
    }));
  }, [schedules, visibleEmployees]);

  const monthCalendarItems = useMemo(
    () => calendarItems.filter((item) => item.work_date.startsWith(month)),
    [calendarItems, month],
  );
  const calendarByDate = useMemo(
    () =>
      new Map(
        monthCalendarItems.map((item) => [item.work_date, item]),
      ),
    [monthCalendarItems],
  );
  const calendarLegend = useMemo(
    () => calendarLegendItems(monthCalendarItems),
    [monthCalendarItems],
  );
  const hasRuleSpecialRest = useMemo(
    () =>
      schedules.some(
        (item) =>
          item.day_state === "REST" &&
          item.day_source === "COMPANY_SPECIAL_OVERRIDE",
      ),
    [schedules],
  );

  const filteredSchedules = useMemo(() => {
    if (!selectedEmployees.length) return schedules;
    return schedules.filter((item) =>
      selectedEmployees.includes(item.attendance_employee_id),
    );
  }, [schedules, selectedEmployees]);

  const shiftName = (id: string) =>
    id === "0"
      ? "休"
      : shifts.find((shift) => shift.shift_id === id)?.shift_name || id;
  const anomalyGroupNames = useMemo(
    () =>
      Object.fromEntries(
        groups.map((item) => [
          item.attendance_group_id,
          item.group_name,
        ]),
      ),
    [groups],
  );
  const anomalyEmployeeNames = useMemo(
    () =>
      Object.fromEntries(
        employees.map((item) => [
          item.attendance_employee_id,
          item.employee_name,
        ]),
      ),
    [employees],
  );
  const readableAnomalyMessage = (item: Record<string, unknown>) => {
    const message = String(item.message || "");
    if (String(item.code || "") === "BINDING_NOT_FOUND") {
      const legacy = message.split("/");
      if (legacy.length === 3) {
        const [groupId, personnelGroup, shiftId] = legacy;
        const employeeId = String(item.employee_id || "");
        const employeeName =
          String(item.employee_name || "") ||
          anomalyEmployeeNames[employeeId] ||
          employeeId;
        return (
          `员工「${employeeName}」未找到匹配的规则绑定：` +
          `考勤组「${anomalyGroupNames[groupId] || groupId}」 + ` +
          `班次「${shiftName(shiftId)}」 + 规则分组「${personnelGroup}」。` +
          "请到“规则绑定”创建或启用对应绑定后重新生成排班。"
        );
      }
    }
    return message;
  };

  const monthlyStatus = useMemo(() => {
    if (!latestRun) return "NOT_GENERATED";
    const latestSubmission = submissions[0];
    if (!latestSubmission) return "LOCAL_GENERATED";
    const latestApprovedAdjustment = Math.max(
      0,
      ...adjustments
        .filter(
          (item) =>
            item.status === "APPROVED" &&
            item.approved_at &&
            item.date_from.slice(0, 7) <= month &&
            item.date_to.slice(0, 7) >= month,
        )
        .map((item) => new Date(item.approved_at || 0).getTime()),
    );
    if (
      new Date(latestRun.created_at).getTime() >
        new Date(latestSubmission.created_at).getTime() ||
      latestApprovedAdjustment >
        new Date(latestSubmission.created_at).getTime()
    ) {
      return "NEEDS_RESUBMIT";
    }
    return latestSubmission.status;
  }, [adjustments, latestRun, month, submissions]);

  const generate = async () => {
    if (!companyId) return;
    setBusy(true);
    setError("");
    try {
      const run = await api.generate(companyId, month);
      showNotice(
        `已生成 ${run.schedule_count} 条排班，${run.anomaly_count} 条异常。`,
      );
      await load();
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "排班生成失败");
    } finally {
      setBusy(false);
    }
  };

  const exportCurrent = async () => {
    if (!companyId) return;
    setBusy(true);
    setError("");
    try {
      await api.exportSchedule(companyId, {
        months: [month],
        employeeIds: selectedEmployees,
        format: "xlsx",
        exportType:
          mode === "preview" ? "FEISHU_GENERAL" : "SYSTEM_INTERNAL",
        includeRest: true,
      });
      showNotice(
        mode === "preview"
          ? `${month} 飞书通用排班文件已导出。`
          : `${month} 系统内部排班已导出。`,
      );
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "导出失败");
    } finally {
      setBusy(false);
    }
  };

  const openCustomExport = () => {
    setExportMonthRange({ start: month, end: month });
    setExportEmployees(
      selectedEmployees.length
        ? selectedEmployees
        : employees.map((item) => item.attendance_employee_id),
    );
    setExportFormat("xlsx");
    setExportType("SYSTEM_INTERNAL");
    setIncludeRest(true);
    setExportSearch("");
    setCustomExportOpen(true);
  };

  const runCustomExport = async () => {
    if (!companyId || !exportMonths.length || !exportEmployees.length) return;
    setBusy(true);
    setError("");
    try {
      await api.exportSchedule(companyId, {
        months: exportMonths,
        employeeIds: exportEmployees,
        format: exportFormat,
        exportType,
        includeRest,
      });
      setCustomExportOpen(false);
      showNotice(
        `已导出${
          exportType === "FEISHU_GENERAL" ? "飞书通用" : "系统内部"
        }排班：${exportMonths.length} 个月，${exportEmployees.length} 人。`,
      );
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "自定义导出失败");
    } finally {
      setBusy(false);
    }
  };

  const openSubmission = () => {
    setSubmission(null);
    setSubmissionOpen(true);
  };

  const previewSubmission = async () => {
    if (!companyId) return;
    setSubmissionBusy(true);
    setError("");
    try {
      const result = await api.previewScheduleSubmission(
        companyId,
        month,
        selectedEmployees,
      );
      setSubmission(result);
      setSubmissions((current) => [
        result,
        ...current.filter((item) => item.submission_id !== result.submission_id),
      ]);
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "提交预演失败");
    } finally {
      setSubmissionBusy(false);
    }
  };

  const submitToFeishu = async () => {
    if (!companyId || !submission) return;
    setSubmissionBusy(true);
    setError("");
    try {
      const result = await api.submitScheduleSubmission(
        companyId,
        month,
        submission.submission_id,
        selectedEmployees,
      );
      setSubmission(result);
      setSubmissions((current) => [
        result,
        ...current.filter((item) => item.submission_id !== result.submission_id),
      ]);
      if (["FAILED", "PARTIAL_FAILED", "BLOCKED"].includes(result.status)) {
        setError(
          result.errors?.[0]?.reason ||
            result.errors?.[0]?.message ||
            "飞书排班创建失败",
        );
      } else {
        showNotice("飞书排班创建成功。");
      }
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "飞书排班创建失败");
    } finally {
      setSubmissionBusy(false);
    }
  };

  const title =
    mode === "generate"
      ? "自动排班"
      : mode === "preview"
        ? "导入包预览"
        : "月度排班";
  const subtitle =
    mode === "generate"
      ? "按公司、月份和“考勤组 + 班次 + 规则分组编码”规则生成本地排班结果。"
      : mode === "preview"
        ? "核对当前月份人员和日期班次，并导出待导入文件。"
        : "复核已生成的月度排班、筛选人员，并创建飞书排班提交预演。";
  const exportVisibleEmployees = employees.filter((employee) =>
    [employee.employee_name, employee.department_name, employee.personnel_group_code]
      .join(" ")
      .toLowerCase()
      .includes(exportSearch.trim().toLowerCase()),
  );

  return (
    <div className={embedded ? "employee-embedded schedules-page" : "page schedules-page"}>
      {!embedded ? (
        <section className="page-hero">
          <p className="eyebrow">SCHEDULE CENTER</p>
          <h1>{title}</h1>
          <p>{subtitle}</p>
        </section>
      ) : null}

      <div className="toolbar schedule-toolbar">
        <select
          className="select"
          value={companyId}
          onChange={(event) => {
            setSelectedEmployees([]);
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
        <MonthPicker value={month} onChange={setMonth} ariaLabel="查看排班月份" />
        {mode === "view" && (
          <EmployeeFilter
            employees={employees}
            selected={selectedEmployees}
            onChange={setSelectedEmployees}
          />
        )}
        <button className="btn-secondary" onClick={() => load()} disabled={busy}>
          刷新
        </button>
        {mode === "view" && (
          <>
            <button
              className="btn-secondary"
              onClick={exportCurrent}
              disabled={!companyId || busy || !schedules.length}
            >
              系统内部导出
            </button>
            <button
              className="btn-secondary"
              onClick={openCustomExport}
              disabled={!companyId || !employees.length}
            >
              自定义导出
            </button>
            <button
              className="btn"
              onClick={() => setBatchSubmissionOpen(true)}
              disabled={!companies.length}
            >
              创建飞书排班
            </button>
            <button
              className="btn-secondary"
              onClick={() => setGenerateOpen(true)}
              disabled={!companyId}
            >
              一键生成排班
            </button>
            <button
              type="button"
              className="btn-secondary"
              onClick={() => setFeishuUpdateOpen(true)}
              disabled={!companies.length}
            >
              飞书更新
            </button>
          </>
        )}
        {mode === "generate" && (
          <button
            className="btn"
            onClick={generate}
            disabled={!companyId || busy}
          >
            {busy ? "处理中…" : "生成 / 重新计算"}
          </button>
        )}
        {mode === "preview" && (
          <button
            className="btn-secondary"
            onClick={exportCurrent}
            disabled={!companyId || busy || !schedules.length}
          >
            导出飞书通用 XLSX
          </button>
        )}
      </div>

      {companyError && (
        <div className="card error">
          {companyError}
        </div>
      )}
      {notice ? (
        <div className="top-toast" role="status" aria-live="polite">
          <span className="top-toast-icon">✓</span>
          <span>{notice}</span>
          <button
            type="button"
            aria-label="关闭提示"
            onClick={() => {
              if (noticeTimer.current) window.clearTimeout(noticeTimer.current);
              noticeTimer.current = null;
              setNotice("");
            }}
          >
            ×
          </button>
        </div>
      ) : null}

      <div className={`metrics ${mode === "view" ? "schedule-metrics-collapsed" : ""}`}>
        <article className="metric">
          <span>{mode === "generate" ? "参与考勤人数" : "当前显示人员"}</span>
          <strong>{visibleEmployees.length}</strong>
          <small>
            {mode === "generate"
              ? "飞书考勤组成员"
              : `共 ${employees.length} 名考勤成员`}
          </small>
        </article>
        <article className="metric">
          <span>排班记录</span>
          <strong>{filteredSchedules.length}</strong>
          <small>{month}</small>
        </article>
        <article className="metric">
          <span>{mode === "generate" ? "最近任务" : "提交状态"}</span>
          <strong className="metric-text">
            {mode === "generate"
              ? latestRun?.status || "未生成"
              : submissionStatusLabels[monthlyStatus] || monthlyStatus}
          </strong>
          <small>{mode === "generate" ? "生成运行记录" : "飞书排班生命周期"}</small>
        </article>
        <article className="metric">
          <span>异常 / 阻断</span>
          <strong>
            {mode === "generate"
              ? latestRun?.anomaly_count || 0
              : submission?.preview.blocked_count || 0}
          </strong>
          <small>{mode === "generate" ? "最近一次生成" : "最近一次预演"}</small>
        </article>
      </div>

      {mode === "generate" ? (
        <section className="card generate-result-card">
          <div className="card-head">
            <div>
              <p className="eyebrow">GENERATION RESULT</p>
              <h2>{month} 生成结果</h2>
            </div>
            <span className={`badge ${statusTone(latestRun?.status || "")}`}>
              {latestRun?.status || "未生成"}
            </span>
          </div>
          {!latestRun ? (
            <div className="empty-state">
              选择公司、月份后点击“生成 / 重新计算”，这里只展示生成结果。
            </div>
          ) : (
            <div className="generation-summary">
              <div>
                <span>运行 ID</span>
                <strong className="mono">{latestRun.run_id}</strong>
              </div>
              <div>
                <span>参与人数</span>
                <strong>{latestRun.employee_count}</strong>
              </div>
              <div>
                <span>排班记录</span>
                <strong>{latestRun.schedule_count}</strong>
              </div>
              <div>
                <span>异常</span>
                <strong>{latestRun.anomaly_count}</strong>
              </div>
            </div>
          )}
          {latestRun?.anomalies.length ? (
            <div className="generate-anomalies">
              {latestRun.anomalies.slice(0, 8).map((item, index) => (
                <div key={`${String(item.code)}-${index}`}>
                  <strong>{String(item.code || "ANOMALY")}</strong>
                  <span>{readableAnomalyMessage(item)}</span>
                </div>
              ))}
            </div>
          ) : null}
          {latestRun && (
            <div className="generate-next">
              <span>自动排班只负责生成和重新计算，不写入飞书。</span>
              <Link className="btn-secondary" href="/schedules">
                前往月度排班复核
              </Link>
            </div>
          )}
        </section>
      ) : (
        <section className="card">
          <div className="card-head schedule-matrix-head">
            <div>
              <p className="eyebrow">MONTHLY MATRIX</p>
              <h2>{month} 排班矩阵</h2>
            </div>
            <div
              className="schedule-calendar-legend"
              aria-label={`${month} 节假日与特殊日期图例`}
            >
              {calendarLegend.map((item) => (
                <span
                  className={`schedule-legend-item calendar-${item.tone}`}
                  key={item.key}
                  title={`${item.label}：${item.name} ${item.range}`}
                >
                  <i />
                  <strong>{item.name}</strong>
                  <small>{item.range}</small>
                </span>
              ))}
              {hasRuleSpecialRest && (
                <span className="schedule-legend-item calendar-special">
                  <i />
                  <strong>规则特殊日期</strong>
                  <small>强制休息</small>
                </span>
              )}
              {!calendarLegend.length && !hasRuleSpecialRest && (
                <span className="schedule-calendar-empty">
                  本月无节假日或特殊日期
                </span>
              )}
            </div>
            <div className="card-head-actions">
              <div className="schedule-inline-summary">
                <span>人员 <b>{visibleEmployees.length}</b></span>
                <span>排班 <b>{filteredSchedules.length}</b></span>
                <span>异常 <b>{submission?.preview.blocked_count || 0}</b></span>
                <button type="button" className="text-button" onClick={() => setStatsOpen(true)}>查看统计</button>
              </div>
              <span className="badge">
                {selectedEmployees.length
                  ? `筛选 ${visibleEmployees.length} 人`
                  : `全部 ${employees.length} 人`}
              </span>
              <span className={`badge ${statusTone(monthlyStatus)}`}>
                {submissionStatusLabels[monthlyStatus] || monthlyStatus}
              </span>
            </div>
          </div>
          {!grouped.length ? (
            <div className="card-body">飞书考勤组暂无成员或没有匹配人员。</div>
          ) : (
            <div className="table-wrap">
              <table className="table schedule-matrix">
                <thead>
                  <tr>
                    <th className="sticky-col">人员</th>
                    <th>规则分组</th>
                    {days.map((day) => (
                      <th className="day-head" key={day.iso}>
                        {day.day}
                        <small>周{day.week}</small>
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {grouped.map(({ employee, days: marks }) => (
                    <tr key={employee.attendance_employee_id}>
                      <td className="sticky-col">
                        <strong>{employee.employee_name}</strong>
                        <div className="schedule-employee-meta">
                          {employee.department_name || employee.department_id || "—"}
                        </div>
                      </td>
                      <td>{employee.personnel_group_code}</td>
                      {days.map((day) => {
                        const item = marks.get(day.iso);
                        const calendarItem = calendarByDate.get(day.iso);
                        const holidayRest =
                          item?.day_state === "REST" &&
                          item.day_source === "HOLIDAY_OVERRIDE";
                        const specialRest =
                          item?.day_state === "REST" &&
                          item.day_source === "COMPANY_SPECIAL_OVERRIDE";
                        const specialOverride =
                          item?.day_source === "COMPANY_SPECIAL_OVERRIDE";
                        const makeupOverride =
                          item?.day_source === "MAKEUP_OVERRIDE";
                        const tone = holidayRest
                          ? calendarItem
                            ? calendarTone[calendarItem.day_type]
                            : "holiday"
                          : specialOverride
                            ? "special"
                            : makeupOverride
                              ? "makeup"
                              : "";
                        return (
                          <td
                            className={`day-cell ${
                              tone
                                ? `calendar-marked calendar-${tone} ${
                                    specialRest ||
                                    (holidayRest && item?.day_state === "REST")
                                      ? "calendar-rest"
                                      : ""
                                  }`
                                : ""
                            }`}
                            key={day.iso}
                            title={
                              tone
                                ? calendarItem
                                  ? `${calendarTypeLabels[calendarItem.day_type]}：${calendarItem.name}，${
                                      item?.day_state === "REST"
                                        ? "当天休息"
                                        : "当天上班"
                                    }`
                                  : `特殊日期，${
                                      item?.day_state === "REST"
                                        ? "当天休息"
                                        : "当天上班"
                                    }`
                                : undefined
                            }
                          >
                            {item ? (
                              <span
                                className={`shift ${
                                  item.day_state === "WORK" ? "work" : "rest"
                                }`}
                              >
                                {item.day_state === "REST"
                                  ? "休"
                                  : shiftName(item.shift_id)}
                              </span>
                            ) : (
                              <span className="muted">—</span>
                            )}
                          </td>
                        );
                      })}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}

      <Modal
        open={customExportOpen}
        title="自定义导出"
        eyebrow="CUSTOM EXPORT"
        description="系统内部格式支持 XLSX、CSV；飞书通用格式仅支持 XLSX，并按模板为每个月生成独立工作表。"
        size="xl"
        onClose={() => setCustomExportOpen(false)}
      >
        <div className="custom-export-modal">
          <section>
            <div className="custom-export-section-head">
              <div>
                <strong>导出月份</strong>
                <small>
                  连续月份区间，共 {exportMonths.length} 个月，最多 24 个月
                </small>
              </div>
              <span className="badge">{exportMonths.length} 个月</span>
            </div>
            <MonthRangePicker
              value={exportMonthRange}
              onChange={setExportMonthRange}
              ariaLabel="导出月份区间"
              maxMonths={24}
              className="export-month-range"
            />
            <p className="custom-export-hint">
              可直接输入年月，或通过左侧快捷项选择本月、上月、今年、去年及滚动区间。
            </p>
          </section>

          <section>
            <div className="custom-export-section-head">
              <div>
                <strong>导出人员</strong>
                <small>已选 {exportEmployees.length} 人</small>
              </div>
              <div>
                <button
                  type="button"
                  className="text-button"
                  onClick={() =>
                    setExportEmployees(
                      employees.map((item) => item.attendance_employee_id),
                    )
                  }
                >
                  全选
                </button>
                <button
                  type="button"
                  className="text-button"
                  onClick={() => setExportEmployees([])}
                >
                  清空
                </button>
              </div>
            </div>
            <input
              className="input"
              value={exportSearch}
              onChange={(event) => setExportSearch(event.target.value)}
              placeholder="搜索姓名、部门或人员组"
            />
            <div className="custom-export-people">
              {exportVisibleEmployees.map((employee) => (
                <label
                  key={employee.attendance_employee_id}
                  className={`employee-filter-option ${
                    exportEmployees.includes(employee.attendance_employee_id)
                      ? "selected"
                      : ""
                  }`}
                >
                  <input
                    type="checkbox"
                    checked={exportEmployees.includes(
                      employee.attendance_employee_id,
                    )}
                    onChange={() =>
                      setExportEmployees((current) =>
                        current.includes(employee.attendance_employee_id)
                          ? current.filter(
                              (id) => id !== employee.attendance_employee_id,
                            )
                          : [...current, employee.attendance_employee_id],
                      )
                    }
                  />
                  <span>
                    <strong>{employee.employee_name}</strong>
                    <small>
                      {employee.department_name || "未分部门"} ·{" "}
                      {employee.personnel_group_code}
                    </small>
                  </span>
                </label>
              ))}
            </div>
          </section>

          <section className="custom-export-options">
            <div>
              <strong>导出格式</strong>
              <div className="export-format-options">
                <label
                  className={
                    exportType === "SYSTEM_INTERNAL" &&
                    exportFormat === "xlsx"
                      ? "selected"
                      : ""
                  }
                >
                  <input
                    type="radio"
                    name="export-format"
                    checked={
                      exportType === "SYSTEM_INTERNAL" &&
                      exportFormat === "xlsx"
                    }
                    onChange={() => {
                      setExportType("SYSTEM_INTERNAL");
                      setExportFormat("xlsx");
                    }}
                  />
                  系统内部 · XLSX · 按月工作表
                </label>
                <label
                  className={
                    exportType === "SYSTEM_INTERNAL" &&
                    exportFormat === "csv"
                      ? "selected"
                      : ""
                  }
                >
                  <input
                    type="radio"
                    name="export-format"
                    checked={
                      exportType === "SYSTEM_INTERNAL" &&
                      exportFormat === "csv"
                    }
                    onChange={() => {
                      setExportType("SYSTEM_INTERNAL");
                      setExportFormat("csv");
                    }}
                  />
                  系统内部 · CSV · 合并明细
                </label>
                <label
                  className={
                    exportType === "FEISHU_GENERAL" ? "selected" : ""
                  }
                >
                  <input
                    type="radio"
                    name="export-format"
                    checked={exportType === "FEISHU_GENERAL"}
                    onChange={() => {
                      setExportType("FEISHU_GENERAL");
                      setExportFormat("xlsx");
                      setIncludeRest(true);
                    }}
                  />
                  飞书通用 · XLSX · 按月工作表
                </label>
              </div>
            </div>
            <label className="check-line">
              <input
                type="checkbox"
                checked={includeRest}
                onChange={(event) => setIncludeRest(event.target.checked)}
                disabled={exportType === "FEISHU_GENERAL"}
              />
              {exportType === "FEISHU_GENERAL"
                ? "飞书通用固定包含休息日"
                : "包含休息日记录"}
            </label>
          </section>

          <div className="modal-footer">
            <button
              type="button"
              className="btn-secondary"
              onClick={() => setCustomExportOpen(false)}
            >
              取消
            </button>
            <button
              type="button"
              className="btn"
              onClick={runCustomExport}
              disabled={
                busy || !exportMonths.length || !exportEmployees.length
              }
            >
              {busy
                ? "导出中…"
                : exportType === "FEISHU_GENERAL"
                  ? "导出 飞书通用"
                  : `导出 系统内部 ${exportFormat.toUpperCase()}`}
            </button>
          </div>
        </div>
      </Modal>

      <BatchSubmissionModal
        open={batchSubmissionOpen}
        companies={companies}
        initialCompanyId={companyId}
        initialMonth={month}
        writeEnabled={feishuWriteEnabled}
        onClose={() => setBatchSubmissionOpen(false)}
        onCompleted={() => void load()}
      />

      <Modal
        open={generateOpen}
        title="一键生成排班"
        eyebrow="ONE-CLICK SCHEDULE"
        description="选择公司、月份和人员范围后创建排班生成任务；结果只保存到本系统，不自动提交飞书。"
        size="xl"
        onClose={() => setGenerateOpen(false)}
      >
        {generateOpen ? (
          <AutoScheduleTasks
            modal
            initialCompanyId={companyId}
            initialMonth={month}
            onCancel={() => setGenerateOpen(false)}
            onCreated={(task) => {
              setGenerateOpen(false);
              showNotice(
                `排班任务已创建：${task.task_id.slice(0, 8)}，可在“考勤日志”查看结果。`,
              );
              void load();
            }}
          />
        ) : null}
      </Modal>

      <FeishuUpdateModal
        open={feishuUpdateOpen}
        companies={companies}
        initialCompanyId={companyId}
        onClose={() => setFeishuUpdateOpen(false)}
        onCompleted={() => {
          showNotice("飞书更新已完成，当前公司数据已重新读取。");
          void load();
        }}
      />

      <Modal
        open={statsOpen}
        title="排班统计"
        eyebrow="SCHEDULE STATISTICS"
        description={`${month} 当前显示范围与飞书提交状态统计`}
        size="md"
        onClose={() => setStatsOpen(false)}
      >
        <div className="metrics schedule-stats-modal">
          <article className="metric"><span>当前显示人员</span><strong>{visibleEmployees.length}</strong><small>共 {employees.length} 名考勤成员</small></article>
          <article className="metric"><span>排班记录</span><strong>{filteredSchedules.length}</strong><small>{month}</small></article>
          <article className="metric"><span>提交状态</span><strong className="metric-text">{submissionStatusLabels[monthlyStatus] || monthlyStatus}</strong><small>飞书排班生命周期</small></article>
          <article className="metric"><span>异常 / 阻断</span><strong>{submission?.preview.blocked_count || 0}</strong><small>最近一次预演</small></article>
        </div>
        <div className="modal-footer">
          <button type="button" className="btn-secondary" onClick={() => setStatsOpen(false)}>关闭</button>
        </div>
      </Modal>

      <Modal
        open={submissionOpen}
        title={`创建飞书排班 · ${month}`}
        eyebrow="FEISHU SCHEDULE PREVIEW"
        description="提交前实时核验考勤组成员；通过后可创建飞书排班，失败原因会完整保留在提交记录中。"
        size="xl"
        onClose={() => setSubmissionOpen(false)}
      >
        <div className="submission-modal">
          <section className="submission-base">
            <div>
              <span>公司</span>
              <strong>
                {companies.find((item) => item.company_id === companyId)
                  ?.company_name || companyId}
              </strong>
            </div>
            <div>
              <span>月份</span>
              <strong>{month}</strong>
            </div>
            <div>
              <span>参与考勤人数</span>
              <strong>{employees.length}</strong>
            </div>
            <div>
              <span>排班记录数</span>
              <strong>{schedules.length}</strong>
            </div>
            <div>
              <span>固定审核人 / 飞书操作人</span>
              <strong>
                {submission?.operator_name ||
                  submission?.preview.operator_name ||
                  "预演后显示"}
              </strong>
            </div>
          </section>

          <div className="submission-stage">
            <div className="submission-stage-head">
              <div>
                <strong>1. 提交前检查</strong>
                <small>
                  校验排班完整性、班次、规则变更、异常和冲突
                </small>
              </div>
              <button
                type="button"
                className="btn"
                onClick={previewSubmission}
                disabled={submissionBusy}
              >
                {submissionBusy
                  ? "检查中…"
                  : submission
                    ? "重新预演"
                    : "开始预演检查"}
              </button>
            </div>
            {submission ? (
              <div className="submission-checks">
                {submission.checks.map((check) => (
                  <div
                    key={check.code}
                    className={`submission-check is-${check.status.toLowerCase()}`}
                  >
                    <span>{check.status === "PASS" ? "✓" : "!"}</span>
                    <div>
                      <strong>{check.label}</strong>
                      <small>{check.message}</small>
                    </div>
                    <b>{check.count}</b>
                  </div>
                ))}
              </div>
            ) : (
              <div className="empty-state">
                点击“开始预演检查”后显示每项校验结果。
              </div>
            )}
          </div>

          <div className="submission-stage">
            <div className="submission-stage-head">
              <div>
                <strong>2. 提交预览</strong>
                <small>预演结果会进入“排班提交记录”，便于审计</small>
              </div>
              <span className={`badge ${statusTone(submission?.status || "")}`}>
                {submission
                  ? submissionStatusLabels[submission.status] || submission.status
                  : "待检查"}
              </span>
            </div>
            <div className="submission-preview-metrics">
              <article>
                <span>预计新增</span>
                <strong>{submission?.preview.add_count || 0}</strong>
              </article>
              <article>
                <span>预计修改</span>
                <strong>{submission?.preview.update_count || 0}</strong>
              </article>
              <article>
                <span>跳过</span>
                <strong>{submission?.preview.skip_count || 0}</strong>
              </article>
              <article>
                <span>阻断</span>
                <strong>{submission?.preview.blocked_count || 0}</strong>
              </article>
            </div>
            <div className="submission-writer-note">
              <strong>
                {feishuWriteEnabled
                  ? "飞书排班创建已启用"
                  : "飞书排班创建接口尚未开放"}
              </strong>
              <span>
                {submission?.operator_user_id
                  ? `正式提交时将使用 ${submission.operator_name}（${submission.operator_user_id}）作为 operator_id。`
                  : "系统配置中尚未选择固定审核人，正式提交前会被阻断。"}
                {feishuWriteEnabled
                  ? "仅开放排班创建；考勤组、班次和成员写操作仍保持关闭。"
                  : "“确认提交到飞书”将在排班写入权限和公司机器人启用后开放。"}
              </span>
            </div>
            {submission?.errors?.length ? (
              <div className="submission-error-list">
                <div className="submission-error-head">
                  <strong>错误记录</strong>
                  <span>{submission.errors.length} 项</span>
                </div>
                {submission.errors.map((item, index) => (
                  <article key={`${item.code}-${item.user_id || index}`}>
                    <div>
                      <strong>
                        {item.employee_name || item.user_id || "飞书接口错误"}
                      </strong>
                      <span>{item.code}</span>
                    </div>
                    <p>{item.reason}</p>
                    {item.dates?.length ? (
                      <small>影响日期：{item.dates.join("、")}</small>
                    ) : null}
                    {item.raw_message ? <code>{item.raw_message}</code> : null}
                  </article>
                ))}
              </div>
            ) : null}
          </div>

          <div className="modal-footer">
            <button
              type="button"
              className="btn-secondary"
              onClick={() => setSubmissionOpen(false)}
            >
              关闭
            </button>
            <button
              type="button"
              className="btn"
              onClick={submitToFeishu}
              disabled={
                submissionBusy ||
                !feishuWriteEnabled ||
                !submission ||
                submission.status !== "PREVIEW_PASSED"
              }
            >
              {submissionBusy
                ? "提交中…"
                : feishuWriteEnabled
                  ? "确认提交到飞书"
                  : "确认提交到飞书（未开放）"}
            </button>
          </div>
        </div>
      </Modal>
    </div>
  );

}
