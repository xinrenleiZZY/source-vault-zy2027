"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useMemo, useState } from "react";
import {
  DateRangePicker,
  type DateRangeValue,
} from "@/components/CalendarControls";
import Modal from "@/components/Modal";
import { useCompanies } from "@/components/useCompanies";
import {
  api,
  type Adjustment,
  type AttendanceGroup,
  type Employee,
  type EmployeeDetail,
  type GroupShiftOption,
  type Schedule,
  type Shift,
} from "@/lib/attendance-api";

const tabs = [
  { key: "basic", label: "基本信息" },
  { key: "attendance", label: "考勤信息" },
  { key: "schedule", label: "排班信息" },
] as const;
const weekdays = ["星期日", "星期一", "星期二", "星期三", "星期四", "星期五", "星期六"];

function currentMonth() {
  const now = new Date();
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}`;
}

function monthRange(value = currentMonth()): DateRangeValue {
  const [year, month] = value.split("-").map(Number);
  const end = new Date(year, month, 0).getDate();
  return {
    start: `${value}-01`,
    end: `${value}-${String(end).padStart(2, "0")}`,
  };
}

function monthsInRange(start: string, end: string) {
  if (!start || !end) return [] as string[];
  const first = new Date(`${start.slice(0, 7)}-01T00:00:00`);
  const last = new Date(`${end.slice(0, 7)}-01T00:00:00`);
  const result: string[] = [];
  const cursor = new Date(first);
  while (cursor <= last && result.length < 24) {
    result.push(
      `${cursor.getFullYear()}-${String(cursor.getMonth() + 1).padStart(2, "0")}`,
    );
    cursor.setMonth(cursor.getMonth() + 1);
  }
  return result;
}

function valueText(value: unknown) {
  if (value === null || value === undefined || value === "") return "—";
  if (typeof value === "object") return JSON.stringify(value);
  return String(value);
}

export default function HrEmployeeWorkspace() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const { companies, companyId, setCompanyId, loading: companyLoading } =
    useCompanies();
  const requestedTab = searchParams.get("tab") || "basic";
  const activeTab = tabs.some((item) => item.key === requestedTab)
    ? requestedTab
    : "basic";
  const [employees, setEmployees] = useState<Employee[]>([]);
  const [query, setQuery] = useState("");
  const [detail, setDetail] = useState<EmployeeDetail | null>(null);
  const [attendanceRange, setAttendanceRange] = useState<DateRangeValue>(
    monthRange,
  );
  const [scheduleRange, setScheduleRange] = useState<DateRangeValue>(monthRange);
  const [groups, setGroups] = useState<AttendanceGroup[]>([]);
  const [shifts, setShifts] = useState<Shift[]>([]);
  const [groupShifts, setGroupShifts] = useState<GroupShiftOption[]>([]);
  const [schedules, setSchedules] = useState<Schedule[]>([]);
  const [adjustments, setAdjustments] = useState<Adjustment[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [editOpen, setEditOpen] = useState(false);
  const [editGroupId, setEditGroupId] = useState("");
  const [editShiftId, setEditShiftId] = useState("");
  const [editPersonnelGroup, setEditPersonnelGroup] = useState("");

  const selectedById = searchParams.get("employee_id") || "";
  const selectedEmployee = useMemo(() => {
    if (selectedById) {
      return employees.find(
        (item) => item.attendance_employee_id === selectedById,
      );
    }
    return employees[0];
  }, [employees, selectedById]);

  const filtered = useMemo(() => {
    const keyword = query.trim().toLowerCase();
    if (!keyword) return employees;
    return employees.filter((item) =>
      [
        item.employee_name,
        item.employee_no,
        item.department_name,
        item.attendance_employee_id,
      ]
        .filter(Boolean)
        .some((value) => String(value).toLowerCase().includes(keyword)),
    );
  }, [employees, query]);

  const selectEmployee = (employeeId: string) => {
    const params = new URLSearchParams(searchParams.toString());
    params.set("tab", activeTab);
    params.set("employee_id", employeeId);
    router.replace(`/hr/employees?${params.toString()}`, { scroll: false });
  };

  const switchTab = (tab: string) => {
    const params = new URLSearchParams(searchParams.toString());
    params.set("tab", tab);
    if (selectedEmployee) {
      params.set("employee_id", selectedEmployee.attendance_employee_id);
    }
    router.replace(`/hr/employees?${params.toString()}`, { scroll: false });
  };

  async function loadEmployees() {
    if (!companyId) return;
    try {
      const items = await api.employees(companyId);
      setEmployees(items);
      if (
        !selectedById ||
        !items.some((item) => item.attendance_employee_id === selectedById)
      ) {
        const first = items[0];
        if (first) {
          const params = new URLSearchParams(searchParams.toString());
          params.set("tab", activeTab);
          params.set("employee_id", first.attendance_employee_id);
          router.replace(`/hr/employees?${params.toString()}`, { scroll: false });
        }
      }
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "员工列表加载失败");
    }
  }

  useEffect(() => {
    void loadEmployees();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [companyId]);

  useEffect(() => {
    if (
      !companyId ||
      !selectedEmployee ||
      !attendanceRange.start ||
      !attendanceRange.end
    ) {
      setDetail(null);
      return;
    }
    let cancelled = false;
    api
      .employeeDetail(
        companyId,
        selectedEmployee.attendance_employee_id,
        { start: attendanceRange.start, end: attendanceRange.end },
      )
      .then((item) => {
        if (!cancelled) setDetail(item);
      })
      .catch((exc) => {
        if (!cancelled) {
          setDetail(null);
          setError(exc instanceof Error ? exc.message : "员工详情加载失败");
        }
      });
    return () => {
      cancelled = true;
    };
  }, [
    companyId,
    selectedEmployee,
    attendanceRange.start,
    attendanceRange.end,
    message,
  ]);

  useEffect(() => {
    if (activeTab !== "attendance" || !companyId) return;
    Promise.all([
      api.groups(companyId),
      api.shifts(companyId),
      api.groupShifts(companyId),
    ])
      .then(([groupItems, shiftItems, mappingItems]) => {
        setGroups(groupItems);
        setShifts(shiftItems);
        setGroupShifts(mappingItems);
      })
      .catch((exc) => {
        setError(exc instanceof Error ? exc.message : "考勤配置加载失败");
      });
  }, [activeTab, companyId, message]);

  useEffect(() => {
    if (
      activeTab !== "schedule" ||
      !companyId ||
      !selectedEmployee ||
      !scheduleRange.start ||
      !scheduleRange.end
    ) {
      return;
    }
    const months = monthsInRange(scheduleRange.start, scheduleRange.end);
    Promise.all([
      Promise.all(months.map((value) => api.schedules(companyId, value))),
      api.shifts(companyId),
      api.adjustments(companyId),
    ])
      .then(([scheduleGroups, shiftItems, adjustmentItems]) => {
        setSchedules(scheduleGroups.flat());
        setShifts(shiftItems);
        setAdjustments(adjustmentItems);
      })
      .catch((exc) => {
        setError(exc instanceof Error ? exc.message : "员工排班加载失败");
      });
  }, [
    activeTab,
    companyId,
    selectedEmployee,
    scheduleRange.start,
    scheduleRange.end,
    message,
  ]);

  function openEdit() {
    if (!detail) return;
    setEditGroupId(detail.attendance.attendance_group_id || "");
    setEditShiftId(detail.attendance.shift_id || "");
    setEditPersonnelGroup(detail.attendance.personnel_group_code || "");
    setEditOpen(true);
  }

  async function saveAssignment() {
    if (!companyId || !selectedEmployee || !editGroupId) return;
    setBusy(true);
    setError("");
    try {
      await api.updateEmployeeAssignment(
        companyId,
        selectedEmployee.attendance_employee_id,
        {
          attendance_group_id: editGroupId,
          shift_id: editShiftId,
          personnel_group_code: editPersonnelGroup,
        },
      );
      setEditOpen(false);
      setMessage(`考勤归属已更新 · ${Date.now()}`);
      await loadEmployees();
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "考勤归属更新失败");
    } finally {
      setBusy(false);
    }
  }

  const employeeSchedules = schedules.filter(
    (item) =>
      item.attendance_employee_id === selectedEmployee?.attendance_employee_id &&
      (!scheduleRange.start || item.work_date >= scheduleRange.start) &&
      (!scheduleRange.end || item.work_date <= scheduleRange.end),
  );
  const employeeAdjustments = adjustments.filter(
    (item) =>
      item.attendance_employee_id === selectedEmployee?.attendance_employee_id,
  );
  const shiftNames = Object.fromEntries(
    shifts.map((item) => [item.shift_id, item.shift_name]),
  );
  const allowedGroups = groupShifts
    .find((item) => item.attendance_group_id === editGroupId)
    ?.shifts.find((item) => item.shift_id === editShiftId)
    ?.personnel_group_codes || [];

  return (
    <div className="page employee-center">
      <section className="page-hero">
        <div>
          <p className="eyebrow">EMPLOYEE CENTER</p>
          <h1>员工中心</h1>
          <p>以员工为对象查看基本信息、实际考勤信息和计划排班信息。</p>
        </div>
        <select
          className="select"
          value={companyId}
          onChange={(event) => setCompanyId(event.target.value)}
          disabled={companyLoading}
          aria-label="公司"
        >
          {companies.map((company) => (
            <option key={company.company_id} value={company.company_id}>
              {company.company_name}
            </option>
          ))}
        </select>
      </section>
      {(error || message) && (
        <div className={error ? "card error" : "card success-note"}>
          {error || message.split(" · ")[0]}
        </div>
      )}
      <div className="employee-center-layout">
        <aside className="card employee-center-list">
          <div className="card-head">
            <h2>员工列表</h2>
            <span className="badge">{filtered.length}</span>
          </div>
          <div className="employee-center-search">
            <input
              className="input"
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="搜索姓名、工号、部门"
            />
          </div>
          <div className="employee-center-people">
            {filtered.map((employee) => {
              const selected =
                employee.attendance_employee_id ===
                selectedEmployee?.attendance_employee_id;
              return (
                <button
                  type="button"
                  key={employee.attendance_employee_id}
                  className={selected ? "is-selected" : ""}
                  onClick={() =>
                    selectEmployee(employee.attendance_employee_id)
                  }
                >
                  <span className="employee-avatar">
                    {employee.employee_name.slice(0, 1)}
                  </span>
                  <span>
                    <strong>{employee.employee_name}</strong>
                    <small>
                      {employee.department_name || "—"} ·{" "}
                      {employee.employee_no || "—"}
                    </small>
                  </span>
                  <i className={employee.in_attendance ? "ok" : "muted"} />
                </button>
              );
            })}
            {!filtered.length ? (
              <div className="empty-state">没有符合条件的员工。</div>
            ) : null}
          </div>
        </aside>

        <section className="employee-center-main">
          <div className="card employee-center-profile">
            <span className="employee-avatar large">
              {selectedEmployee?.employee_name.slice(0, 1) || "—"}
            </span>
            <div>
              <h2>{selectedEmployee?.employee_name || "请选择员工"}</h2>
              <p>
                {selectedEmployee?.department_name || "—"} ·{" "}
                {selectedEmployee?.employee_no || "—"} ·{" "}
                <span>{selectedEmployee?.status || "—"}</span>
              </p>
            </div>
          </div>
          <div className="tabs employee-tabs" role="tablist">
            {tabs.map((tab) => (
              <button
                type="button"
                key={tab.key}
                role="tab"
                aria-selected={activeTab === tab.key}
                className={`tab ${activeTab === tab.key ? "active" : ""}`}
                onClick={() => switchTab(tab.key)}
              >
                {tab.label}
              </button>
            ))}
          </div>

          {activeTab === "basic" ? (
            <div className="card employee-tab-card">
              <div className="card-head"><h2>基本信息</h2></div>
              <dl className="employee-info-grid">
                <div><dt>姓名</dt><dd>{valueText(detail?.employee.employee_name)}</dd></div>
                <div>
                  <dt>性别</dt>
                  <dd>
                    {valueText(
                      detail?.employee.gender_label ||
                        detail?.employee.gender,
                    )}
                  </dd>
                </div>
                <div><dt>工号</dt><dd>{valueText(detail?.employee.employee_no)}</dd></div>
                <div><dt>所属公司</dt><dd>{companies.find((item) => item.company_id === companyId)?.company_name || "—"}</dd></div>
                <div><dt>部门</dt><dd>{valueText(detail?.employee.department_name)}</dd></div>
                <div><dt>职务</dt><dd>{valueText(detail?.employee.job_title)}</dd></div>
                <div><dt>人员状态</dt><dd>{valueText(detail?.employee.status)}</dd></div>
                <div><dt>生效开始</dt><dd>{valueText(detail?.employee.effective_from)}</dd></div>
                <div><dt>生效结束</dt><dd>{valueText(detail?.employee.effective_to)}</dd></div>
                <div><dt>本地员工标识</dt><dd className="mono">{valueText(detail?.employee.attendance_employee_id)}</dd></div>
                <div><dt>飞书 User ID</dt><dd className="mono">{valueText(detail?.employee.attendance_user_id)}</dd></div>
                <div><dt>飞书 Open ID</dt><dd className="mono">{valueText(detail?.employee.open_id)}</dd></div>
                <div><dt>数据来源</dt><dd>飞书同步快照</dd></div>
                <div><dt>最近同步</dt><dd>{detail?.employee.source_updated_at ? new Date(detail.employee.source_updated_at).toLocaleString("zh-CN") : "—"}</dd></div>
              </dl>
            </div>
          ) : null}

          {activeTab === "attendance" ? (
            <div className="employee-attendance-stack">
              <section className="card employee-tab-card">
                <div className="card-head">
                  <h2>当前考勤归属</h2>
                  <button type="button" className="btn-secondary" onClick={openEdit}>编辑归属</button>
                </div>
                <dl className="employee-info-grid">
                  <div><dt>参与考勤</dt><dd>{detail?.attendance.in_attendance ? "是" : "否"}</dd></div>
                  <div><dt>考勤组</dt><dd>{detail?.attendance.attendance_group_name || detail?.attendance.attendance_group_id || "—"}</dd></div>
                  <div><dt>班次</dt><dd>{detail?.attendance.shift_name || detail?.attendance.shift_id || "—"}</dd></div>
                  <div><dt>规则分组</dt><dd>{detail?.attendance.personnel_group_code || "—"}</dd></div>
                  <div><dt>当前规则</dt><dd>{detail?.attendance.rule ? `${detail.attendance.rule.rule_name} · v${detail.attendance.rule.version}` : "—"}</dd></div>
                  <div><dt>规则优先级</dt><dd>{detail?.attendance.rule?.priority ?? "—"}</dd></div>
                </dl>
              </section>
              <section className="card employee-tab-card">
                <div className="card-head">
                  <h2>实际考勤结果</h2>
                  <DateRangePicker
                    value={attendanceRange}
                    onChange={setAttendanceRange}
                    ariaLabel="员工考勤统计日期区间"
                    combined
                  />
                </div>
                {detail?.worktime ? (
                  <>
                    <div className="employee-attendance-metrics">
                      <article><span>统计期间</span><strong>{detail.worktime.period.start_date} 至 {detail.worktime.period.end_date}</strong></article>
                      <article><span>出勤天数</span><strong>{valueText(detail.worktime.metrics.attendance_days)}</strong></article>
                      <article><span>迟到分钟</span><strong>{valueText(detail.worktime.metrics.late_minutes)}</strong></article>
                      <article><span>补卡</span><strong>{valueText(detail.worktime.metrics.makeup_count)}</strong></article>
                      <article><span>加班总时长</span><strong>{valueText(detail.worktime.metrics.overtime_hours)}</strong></article>
                      <article><span>结果批次</span><strong className="mono">{detail.worktime.run_id.slice(0, 8)}</strong></article>
                    </div>
                    {detail.worktime.daily_rows.length ? (
                      <div className="table-wrap employee-daily-table">
                        <table className="table">
                          <thead><tr>{detail.worktime.daily_columns.map((column, index) => <th key={`${column}-${index}`}>{column}</th>)}</tr></thead>
                          <tbody>{detail.worktime.daily_rows.map((row, rowIndex) => <tr key={rowIndex}>{detail.worktime?.daily_columns.map((_, columnIndex) => <td key={columnIndex}>{valueText(row[columnIndex])}</td>)}</tr>)}</tbody>
                        </table>
                      </div>
                    ) : <div className="empty-state">当前结果批次中没有该员工的日度记录。</div>}
                  </>
                ) : <div className="empty-state">当前月份尚未生成该员工的工时结果。</div>}
              </section>
            </div>
          ) : null}

          {activeTab === "schedule" ? (
            <div className="employee-attendance-stack">
              <section className="card employee-tab-card">
                <div className="card-head">
                  <h2>月度排班</h2>
                  <DateRangePicker
                    value={scheduleRange}
                    onChange={setScheduleRange}
                    ariaLabel="员工排班日期区间"
                    combined
                  />
                </div>
                {employeeSchedules.length ? (
                  <div className="table-wrap"><table className="table"><thead><tr><th>日期</th><th>星期</th><th>状态</th><th>班次</th><th>来源</th></tr></thead><tbody>
                    {employeeSchedules.map((item) => (
                      <tr key={`${item.work_date}-${item.attendance_employee_id}`}>
                        <td className="mono">{item.work_date}</td>
                        <td>{weekdays[new Date(`${item.work_date}T00:00:00`).getDay()]}</td>
                        <td><span className={`badge ${item.day_state === "WORK" ? "ok" : ""}`}>{item.day_state === "WORK" ? "上班" : "休息"}</span></td>
                        <td>{item.day_state === "WORK" ? shiftNames[item.shift_id] || item.shift_id : "—"}</td>
                        <td>{item.day_source}</td>
                      </tr>
                    ))}
                  </tbody></table></div>
                ) : <div className="empty-state">当前月份尚未生成该员工的排班。</div>}
              </section>
              <section className="card employee-tab-card">
                <div className="card-head"><h2>相关人工调整</h2><span className="badge">{employeeAdjustments.length}</span></div>
                {employeeAdjustments.length ? employeeAdjustments.map((item) => (
                  <div className="list-row" key={item.override_id}>
                    <div><strong>{item.date_from}{item.date_from !== item.date_to ? ` 至 ${item.date_to}` : ""}</strong><small>{item.reason}</small></div>
                    <span className="badge">{item.status}</span>
                  </div>
                )) : <div className="empty-state">没有相关人工调整。</div>}
              </section>
            </div>
          ) : null}
        </section>
      </div>

      <Modal open={editOpen} title="编辑考勤归属" eyebrow="ATTENDANCE ASSIGNMENT" description="只修改本系统的考勤组、班次和规则分组，不修改飞书员工主数据。" onClose={() => setEditOpen(false)}>
        <div className="modal-form">
          <div className="form-grid">
            <div className="field"><label>考勤组</label><select className="select" value={editGroupId} onChange={(event) => { setEditGroupId(event.target.value); setEditShiftId(""); setEditPersonnelGroup(""); }}><option value="">请选择</option>{groups.map((item) => <option key={item.attendance_group_id} value={item.attendance_group_id}>{item.group_name}</option>)}</select></div>
            <div className="field"><label>班次</label><select className="select" value={editShiftId} onChange={(event) => { setEditShiftId(event.target.value); setEditPersonnelGroup(""); }}><option value="">请选择</option>{shifts.map((item) => <option key={item.shift_id} value={item.shift_id}>{item.shift_name}</option>)}</select></div>
            <div className="field span-2"><label>规则分组</label><select className="select" value={editPersonnelGroup} onChange={(event) => setEditPersonnelGroup(event.target.value)}><option value="">请选择</option>{allowedGroups.map((code) => <option key={code} value={code}>{code}</option>)}</select></div>
          </div>
          <div className="modal-footer">
            <button type="button" className="btn-secondary" onClick={() => setEditOpen(false)}>取消</button>
            <button type="button" className="btn" onClick={() => void saveAssignment()} disabled={busy || !editGroupId || !editShiftId || !editPersonnelGroup}>{busy ? "保存中…" : "保存归属"}</button>
          </div>
        </div>
      </Modal>
    </div>
  );
}
