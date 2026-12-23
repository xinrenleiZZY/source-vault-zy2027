"use client";

import Link from "next/link";
import { useEffect, useMemo, useRef, useState } from "react";
import { useCompanies } from "@/components/useCompanies";
import {
  MonthRangePicker,
  type MonthRangeValue,
} from "@/components/CalendarControls";
import Modal from "@/components/Modal";
import {
  api,
  type AttendanceGroup,
  type Employee,
  type ScheduleTask,
  type ScheduleTaskItem,
} from "@/lib/attendance-api";

const taskStatusLabels: Record<string, string> = {
  QUEUED: "排队中",
  RUNNING: "生成中",
  COMPLETED: "已完成",
  PARTIAL_FAILED: "部分成功",
  FAILED: "失败",
  CANCELLED: "已取消",
};

const itemStatusLabels: Record<string, string> = {
  QUEUED: "排队中",
  RUNNING: "生成中",
  COMPLETED: "已完成",
  SKIPPED: "已跳过",
  FAILED: "失败",
  CANCELLED: "已取消",
};

const scopeLabels: Record<string, string> = {
  ALL: "全部考勤人员",
  GROUP: "指定考勤组",
  EMPLOYEE: "指定人员",
};

type CompanyGroup = AttendanceGroup & { company_id: string };
type CompanyEmployee = Employee & { company_id: string };

function currentMonth() {
  const now = new Date();
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}`;
}

function statusTone(status: string) {
  if (status === "COMPLETED") return "ok";
  if (status === "FAILED") return "error";
  if (status === "PARTIAL_FAILED" || status === "RUNNING") return "warn";
  return "";
}

function formatTime(value?: string | null) {
  if (!value) return "—";
  return new Intl.DateTimeFormat("zh-CN", {
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    hour12: false,
  }).format(new Date(value));
}

function isActiveStatus(status: string) {
  return status === "QUEUED" || status === "RUNNING";
}

export default function AutoScheduleTasks({
  modal = false,
  recordsOnly = false,
  initialCompanyId,
  initialMonth,
  onCreated,
  onCancel,
}: {
  modal?: boolean;
  recordsOnly?: boolean;
  initialCompanyId?: string;
  initialMonth?: string;
  onCreated?: (task: ScheduleTask) => void;
  onCancel?: () => void;
} = {}) {
  const {
    companies,
    companyId,
    loading: companyLoading,
    error: companyError,
  } = useCompanies();
  const [selectedCompanyIds, setSelectedCompanyIds] = useState<string[]>(
    initialCompanyId ? [initialCompanyId] : [],
  );
  const companySelectorRef = useRef<HTMLDivElement>(null);
  const [companySelectorOpen, setCompanySelectorOpen] = useState(false);
  const [monthRange, setMonthRange] = useState<MonthRangeValue>(() => {
    const value = initialMonth || currentMonth();
    return { start: value, end: value };
  });
  const [generationMode, setGenerationMode] = useState<
    "FILL_MISSING" | "RECALCULATE"
  >("RECALCULATE");
  const [scopeType, setScopeType] = useState<"ALL" | "GROUP" | "EMPLOYEE">(
    "ALL",
  );
  const [selectedGroupIds, setSelectedGroupIds] = useState<string[]>([]);
  const [selectedEmployeeIds, setSelectedEmployeeIds] = useState<string[]>([]);
  const [groups, setGroups] = useState<CompanyGroup[]>([]);
  const [employees, setEmployees] = useState<CompanyEmployee[]>([]);
  const [scopeOpen, setScopeOpen] = useState(false);
  const [scopeSearch, setScopeSearch] = useState("");
  const [scopeBusy, setScopeBusy] = useState(false);
  const [tasks, setTasks] = useState<ScheduleTask[]>([]);
  const [detail, setDetail] = useState<ScheduleTask | null>(null);
  const [detailBusy, setDetailBusy] = useState(false);
  const [taskBusy, setTaskBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  const companyNames = useMemo(
    () =>
      Object.fromEntries(
        companies.map((item) => [item.company_id, item.company_name]),
      ),
    [companies],
  );
  const selectedCompanyLabel = useMemo(() => {
    if (!selectedCompanyIds.length) return "请选择公司";
    if (
      companies.length > 0 &&
      selectedCompanyIds.length === companies.length
    ) {
      return `全部 ${companies.length} 家公司`;
    }
    if (selectedCompanyIds.length === 1) {
      return companyNames[selectedCompanyIds[0]] || selectedCompanyIds[0];
    }
    return `已选 ${selectedCompanyIds.length} 家公司`;
  }, [companies.length, companyNames, selectedCompanyIds]);
  const selectedGroupSet = useMemo(
    () => new Set(selectedGroupIds),
    [selectedGroupIds],
  );
  const selectedEmployeeSet = useMemo(
    () => new Set(selectedEmployeeIds),
    [selectedEmployeeIds],
  );
  const visibleGroups = useMemo(() => {
    const keyword = scopeSearch.trim().toLowerCase();
    return groups.filter((item) =>
      [
        companyNames[item.company_id] || item.company_id,
        item.group_name,
      ]
        .join(" ")
        .toLowerCase()
        .includes(keyword),
    );
  }, [companyNames, groups, scopeSearch]);
  const visibleEmployees = useMemo(() => {
    const keyword = scopeSearch.trim().toLowerCase();
    return employees.filter((item) =>
      [
        companyNames[item.company_id] || item.company_id,
        item.employee_name,
        item.department_name,
        item.personnel_group_code,
      ]
        .join(" ")
        .toLowerCase()
        .includes(keyword),
    );
  }, [companyNames, employees, scopeSearch]);
  const scopeSummary =
    scopeType === "ALL"
      ? "全部考勤人员"
      : scopeType === "GROUP"
        ? `${selectedGroupIds.length} 个考勤组`
        : `${selectedEmployeeIds.length} 名人员`;
  const activeTasks = tasks.filter((item) => isActiveStatus(item.status));

  const loadTasks = async () => {
    try {
      setTasks(await api.scheduleTasks());
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "排班任务加载失败");
    }
  };

  useEffect(() => {
    void loadTasks();
  }, []);

  useEffect(() => {
    if (!companyId) return;
    setSelectedCompanyIds((current) =>
      current.length
        ? current.filter((id) =>
            companies.some((company) => company.company_id === id),
          )
        : [companyId],
    );
  }, [companies, companyId]);

  useEffect(() => {
    if (!activeTasks.length) return;
    const timer = window.setInterval(() => void loadTasks(), 3500);
    return () => window.clearInterval(timer);
  }, [activeTasks.length]);

  useEffect(() => {
    if (!companySelectorOpen) return;
    const closeOutside = (event: PointerEvent) => {
      const target = event.target as Node;
      if (!companySelectorRef.current?.contains(target)) {
        setCompanySelectorOpen(false);
      }
    };
    const closeEscape = (event: KeyboardEvent) => {
      if (event.key === "Escape") setCompanySelectorOpen(false);
    };
    document.addEventListener("pointerdown", closeOutside);
    document.addEventListener("keydown", closeEscape);
    return () => {
      document.removeEventListener("pointerdown", closeOutside);
      document.removeEventListener("keydown", closeEscape);
    };
  }, [companySelectorOpen]);

  useEffect(() => {
    if (!detail || !isActiveStatus(detail.status)) return;
    const timer = window.setInterval(async () => {
      try {
        setDetail(await api.scheduleTask(detail.task_id));
      } catch {
        // The next manual refresh reports the actionable error.
      }
    }, 3500);
    return () => window.clearInterval(timer);
  }, [detail]);

  const toggleCompany = (id: string) => {
    setSelectedCompanyIds((current) =>
      current.includes(id)
        ? current.filter((item) => item !== id)
        : [...current, id],
    );
    setSelectedGroupIds([]);
    setSelectedEmployeeIds([]);
    setGroups([]);
    setEmployees([]);
  };

  const loadScopeOptions = async () => {
    if (!selectedCompanyIds.length) return;
    setScopeBusy(true);
    try {
      const results = await Promise.all(
        selectedCompanyIds.map(async (id) => {
          const [groupItems, employeeItems] = await Promise.all([
            api.groups(id),
            api.employees(id, true),
          ]);
          return { company_id: id, groupItems, employeeItems };
        }),
      );
      setGroups(
        results.flatMap((item) =>
          item.groupItems.map((group) => ({
            ...group,
            company_id: item.company_id,
          })),
        ),
      );
      setEmployees(
        results.flatMap((item) =>
          item.employeeItems
            .filter((employee) => employee.status === "ACTIVE")
            .map((employee) => ({
              ...employee,
              company_id: item.company_id,
            })),
        ),
      );
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "范围选项加载失败");
    } finally {
      setScopeBusy(false);
    }
  };

  const openScope = async () => {
    setScopeSearch("");
    setScopeOpen(true);
    if (!groups.length && !employees.length) {
      await loadScopeOptions();
    }
  };

  const toggleGroup = (id: string) => {
    setSelectedGroupIds((current) =>
      current.includes(id)
        ? current.filter((item) => item !== id)
        : [...current, id],
    );
  };

  const toggleEmployee = (id: string) => {
    setSelectedEmployeeIds((current) =>
      current.includes(id)
        ? current.filter((item) => item !== id)
        : [...current, id],
    );
  };

  const createTask = async () => {
    setError("");
    setMessage("");
    if (!selectedCompanyIds.length) {
      setError("请至少选择一家公司。");
      return;
    }
    if (!monthRange.start || !monthRange.end) {
      setError("请选择完整的月份区间。");
      return;
    }
    if (scopeType === "GROUP" && !selectedGroupIds.length) {
      setError("请至少选择一个考勤组。");
      return;
    }
    if (scopeType === "EMPLOYEE" && !selectedEmployeeIds.length) {
      setError("请至少选择一名人员。");
      return;
    }
    setTaskBusy(true);
    try {
      const task = await api.createScheduleTask({
        company_ids: selectedCompanyIds,
        month_from: monthRange.start,
        month_to: monthRange.end,
        scope_type: scopeType,
        attendance_group_ids:
          scopeType === "GROUP" ? selectedGroupIds : [],
        employee_ids:
          scopeType === "EMPLOYEE" ? selectedEmployeeIds : [],
        generation_mode: generationMode,
      });
      setTasks((current) => [
        task,
        ...current.filter((item) => item.task_id !== task.task_id),
      ]);
      setMessage(
        `排班任务已创建，共 ${task.total_items} 个公司与月份子任务。`,
      );
      onCreated?.(task);
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "排班任务创建失败");
    } finally {
      setTaskBusy(false);
    }
  };

  const openDetail = async (task: ScheduleTask) => {
    setDetailBusy(true);
    setError("");
    try {
      setDetail(await api.scheduleTask(task.task_id));
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "任务详情加载失败");
    } finally {
      setDetailBusy(false);
    }
  };

  const cancelTask = async () => {
    if (!detail) return;
    setTaskBusy(true);
    setError("");
    try {
      const result = await api.cancelScheduleTask(detail.task_id);
      setDetail(result);
      await loadTasks();
      setMessage("任务已取消。");
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "任务取消失败");
    } finally {
      setTaskBusy(false);
    }
  };

  const retryFailed = async () => {
    if (!detail) return;
    setTaskBusy(true);
    setError("");
    try {
      const result = await api.retryFailedScheduleTask(detail.task_id);
      setDetail(result);
      await loadTasks();
      setMessage("正在重新执行失败项。");
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "失败项重试失败");
    } finally {
      setTaskBusy(false);
    }
  };

  const itemAnomalies = (item: ScheduleTaskItem) => {
    const merged = new Map<
      string,
      {
        code: string;
        message: string;
        date: string;
        endDate: string;
        dateCount: number;
      }
    >();
    (item.anomalies || []).forEach((anomaly) => {
      const code = String(anomaly.code || "ANOMALY");
      const message = String(anomaly.message || "未提供异常说明");
      const key = [
        code,
        String(anomaly.employee_id || ""),
        String(anomaly.attendance_group_id || ""),
        String(anomaly.shift_id || ""),
        String(anomaly.personnel_group_code || ""),
        String(anomaly.technical_detail || ""),
        code === "RULE_CALCULATION_ERROR" ? message : "",
      ].join("|");
      const date = String(anomaly.date || "");
      const endDate = String(anomaly.end_date || date);
      const count = Number(anomaly.date_count || 1);
      const current = merged.get(key);
      if (!current) {
        merged.set(key, { code, message, date, endDate, dateCount: count });
      } else {
        const dates = [current.date, current.endDate, date, endDate]
          .filter(Boolean)
          .sort();
        current.date = dates[0];
        current.endDate = dates[dates.length - 1];
        current.dateCount += count;
      }
    });
    return [...merged.values()];
  };

  return (
    <div
      className={
        modal
          ? "schedule-task-modal"
          : recordsOnly
            ? "schedule-task-records"
            : "page auto-schedule-page"
      }
    >
      {!modal && !recordsOnly ? (
        <section className="page-hero">
          <p className="eyebrow">AUTOMATIC SCHEDULE</p>
          <h1>自动排班</h1>
          <p>
            选择公司、月份区间和人员范围后一键生成。多公司任务按“公司 + 月份”拆分执行，单项失败不会中断其他任务。
          </p>
        </section>
      ) : null}

      {!recordsOnly ? (
        <section className="card schedule-task-creator">
        <div className="schedule-task-form">
          <div className="multi-select-control" ref={companySelectorRef}>
            <button
              type="button"
              className="select multi-select-trigger"
              aria-expanded={companySelectorOpen}
              onClick={() => setCompanySelectorOpen((current) => !current)}
            >
              <span>{selectedCompanyLabel}</span>
              <i>⌄</i>
            </button>
            {companySelectorOpen && (
              <div className="multi-select-panel">
                <div className="multi-select-head">
                  <strong>选择公司</strong>
                  <div>
                    <button
                      type="button"
                      className="text-button"
                      onClick={() =>
                        setSelectedCompanyIds(
                          companies.map((item) => item.company_id),
                        )
                      }
                    >
                      全选
                    </button>
                    <button
                      type="button"
                      className="text-button"
                      onClick={() => setSelectedCompanyIds([])}
                    >
                      清空
                    </button>
                  </div>
                </div>
                <div className="multi-select-list">
                  {companies.map((company) => (
                    <label
                      key={company.company_id}
                      className={
                        selectedCompanyIds.includes(company.company_id)
                          ? "selected"
                          : ""
                      }
                    >
                      <input
                        type="checkbox"
                        checked={selectedCompanyIds.includes(company.company_id)}
                        onChange={() => toggleCompany(company.company_id)}
                      />
                      <span>
                        <strong>{company.company_name}</strong>
                        <small className="mono">{company.company_id}</small>
                      </span>
                    </label>
                  ))}
                </div>
              </div>
            )}
          </div>

          <MonthRangePicker
            value={monthRange}
            onChange={setMonthRange}
            ariaLabel="自动排班月份区间"
            maxMonths={13}
            className="schedule-task-months"
          />

          <button
            type="button"
            className="btn-secondary schedule-scope-trigger"
            onClick={openScope}
            disabled={!selectedCompanyIds.length}
          >
            指定范围
            <small>{scopeSummary}</small>
          </button>

          <select
            className="select schedule-mode-select"
            value={generationMode}
            onChange={(event) =>
              setGenerationMode(
                event.target.value as "FILL_MISSING" | "RECALCULATE",
              )
            }
          >
            <option value="FILL_MISSING">补齐缺失排班</option>
            <option value="RECALCULATE">重新计算已有排班</option>
          </select>

          <button
            type="button"
            className="btn schedule-task-create"
            onClick={createTask}
            disabled={
              taskBusy ||
              companyLoading ||
              !selectedCompanyIds.length
            }
          >
            {taskBusy ? "创建中…" : "一键生成排班"}
          </button>
        </div>
        <div className="schedule-task-form-note">
          <span>任务会自动检查人员、规则绑定、节假日和考勤组状态。</span>
          <span>生成结果仅保存在本地，不自动发布到飞书。</span>
        </div>
          {modal ? (
            <div className="schedule-task-modal-actions">
              <button
                type="button"
                className="btn-secondary"
                onClick={onCancel}
              >
                取消
              </button>
            </div>
          ) : null}
        </section>
      ) : null}

      {(companyError || message) && (
        <div className={companyError ? "card error" : "card success-note"}>
          {companyError || message}
        </div>
      )}
      {error && <div className="card error">{error}</div>}

      {!modal ? (
        <>
      <div className="metrics">
        <article className="metric">
          <span>任务总数</span>
          <strong>{tasks.length}</strong>
          <small>最近 300 个任务</small>
        </article>
        <article className="metric">
          <span>运行中</span>
          <strong>{activeTasks.length}</strong>
          <small>排队或生成中</small>
        </article>
        <article className="metric">
          <span>已完成</span>
          <strong>
            {tasks.filter((item) => item.status === "COMPLETED").length}
          </strong>
          <small>全部子任务成功</small>
        </article>
        <article className="metric">
          <span>异常项</span>
          <strong>
            {tasks.reduce((sum, item) => sum + item.total_anomalies, 0)}
          </strong>
          <small>阻断的排班日期</small>
        </article>
      </div>

      <section className="card">
        <div className="card-head">
          <div>
            <p className="eyebrow">TASK RESULTS</p>
            <h2>排班任务结果</h2>
          </div>
          <button
            type="button"
            className="btn-secondary"
            onClick={loadTasks}
          >
            刷新
          </button>
        </div>
        {!tasks.length ? (
          <div className="empty-state">暂无排班任务。</div>
        ) : (
          <div className="table-wrap">
            <table className="table schedule-task-table">
              <thead>
                <tr>
                  <th>任务时间</th>
                  <th>公司</th>
                  <th>月份区间</th>
                  <th>范围</th>
                  <th>生成方式</th>
                  <th>人员 / 排班</th>
                  <th>异常</th>
                  <th>状态</th>
                  <th>操作人</th>
                  <th>操作</th>
                </tr>
              </thead>
              <tbody>
                {tasks.map((task) => (
                  <tr key={task.task_id}>
                    <td className="mono">{formatTime(task.created_at)}</td>
                    <td>
                      {task.company_ids.length <= 2
                        ? task.company_ids
                            .map((id) => companyNames[id] || id)
                            .join("、")
                        : `${task.company_ids.length} 家公司`}
                    </td>
                    <td className="mono">
                      {task.month_from} → {task.month_to}
                    </td>
                    <td>{scopeLabels[task.scope_type] || task.scope_type}</td>
                    <td>
                      {task.generation_mode === "FILL_MISSING"
                        ? "补齐缺失"
                        : "重新计算"}
                    </td>
                    <td>
                      {task.total_employees} 人 / {task.total_schedules} 条
                    </td>
                    <td>{task.total_anomalies}</td>
                    <td>
                      <span className={`badge ${statusTone(task.status)}`}>
                        {taskStatusLabels[task.status] || task.status}
                      </span>
                      <small className="table-subline">
                        {task.completed_items} 完成 · {task.skipped_items} 跳过
                        {task.failed_items ? ` · ${task.failed_items} 失败` : ""}
                      </small>
                    </td>
                    <td>
                      <strong>{task.created_by_name || task.created_by}</strong>
                    </td>
                    <td>
                      <button
                        type="button"
                        className="text-button"
                        onClick={() => void openDetail(task)}
                        disabled={detailBusy}
                      >
                        查看详情
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
        </>
      ) : null}

      {!recordsOnly ? (
      <Modal
        open={scopeOpen}
        title="指定排班范围"
        eyebrow="SCHEDULE SCOPE"
        description="默认对所有参与考勤人员生成；也可以只处理指定考勤组或人员。"
        size="xl"
        onClose={() => setScopeOpen(false)}
      >
        <div className="schedule-scope-modal">
          <div className="schedule-scope-types">
            {(["ALL", "GROUP", "EMPLOYEE"] as const).map((value) => (
              <label
                key={value}
                className={scopeType === value ? "selected" : ""}
              >
                <input
                  type="radio"
                  name="schedule-scope"
                  checked={scopeType === value}
                  onChange={() => {
                    setScopeType(value);
                    setScopeSearch("");
                  }}
                />
                <strong>{scopeLabels[value]}</strong>
                <small>
                  {value === "ALL"
                    ? "所选公司内全部考勤人员"
                    : value === "GROUP"
                      ? "按一个或多个考勤组筛选"
                      : "精确选择个别人员"}
                </small>
              </label>
            ))}
          </div>
          {scopeType !== "ALL" && (
            <>
              <input
                className="input"
                value={scopeSearch}
                onChange={(event) => setScopeSearch(event.target.value)}
                placeholder={
                  scopeType === "GROUP"
                    ? "搜索公司或考勤组"
                    : "搜索姓名、部门、规则分组"
                }
              />
              <div className="schedule-scope-options">
                {scopeBusy ? (
                  <div className="empty-state">正在加载范围选项…</div>
                ) : scopeType === "GROUP" ? (
                  visibleGroups.map((item) => (
                    <label
                      key={item.attendance_group_id}
                      className={
                        selectedGroupSet.has(item.attendance_group_id)
                          ? "selected"
                          : ""
                      }
                    >
                      <input
                        type="checkbox"
                        checked={selectedGroupSet.has(
                          item.attendance_group_id,
                        )}
                        onChange={() =>
                          toggleGroup(item.attendance_group_id)
                        }
                      />
                      <span>
                        <strong>{item.group_name}</strong>
                        <small>
                          {companyNames[item.company_id] || item.company_id}
                        </small>
                      </span>
                    </label>
                  ))
                ) : (
                  visibleEmployees.map((item) => (
                    <label
                      key={`${item.company_id}-${item.attendance_employee_id}`}
                      className={
                        selectedEmployeeSet.has(item.attendance_employee_id)
                          ? "selected"
                          : ""
                      }
                    >
                      <input
                        type="checkbox"
                        checked={selectedEmployeeSet.has(
                          item.attendance_employee_id,
                        )}
                        onChange={() =>
                          toggleEmployee(item.attendance_employee_id)
                        }
                      />
                      <span>
                        <strong>{item.employee_name}</strong>
                        <small>
                          {companyNames[item.company_id] || item.company_id} ·{" "}
                          {item.department_name || "未分部门"} ·{" "}
                          {item.personnel_group_code}
                        </small>
                      </span>
                    </label>
                  ))
                )}
              </div>
            </>
          )}
          <div className="modal-footer">
            <button
              type="button"
              className="btn-secondary"
              onClick={() => setScopeOpen(false)}
            >
              取消
            </button>
            <button
              type="button"
              className="btn"
              onClick={() => setScopeOpen(false)}
              disabled={
                (scopeType === "GROUP" && !selectedGroupIds.length) ||
                (scopeType === "EMPLOYEE" && !selectedEmployeeIds.length)
              }
            >
              确认范围
            </button>
          </div>
        </div>
      </Modal>
      ) : null}

      {!modal ? (
      <Modal
        open={Boolean(detail)}
        title={`排班任务详情 · ${detail?.task_id.slice(0, 8) || ""}`}
        eyebrow="SCHEDULE TASK DETAIL"
        description="查看各公司、各月份执行结果、异常和重试状态。"
        size="xl"
        onClose={() => setDetail(null)}
      >
        {detail && (
          <div className="schedule-task-detail">
            <div className="schedule-task-detail-summary">
              <article>
                <span>状态</span>
                <strong>{taskStatusLabels[detail.status] || detail.status}</strong>
              </article>
              <article>
                <span>公司 / 月份</span>
                <strong>
                  {detail.total_companies} / {detail.total_months}
                </strong>
              </article>
              <article>
                <span>生成排班</span>
                <strong>{detail.total_schedules}</strong>
              </article>
              <article>
                <span>异常</span>
                <strong>{detail.total_anomalies}</strong>
              </article>
              <article>
                <span>开始时间</span>
                <strong>{formatTime(detail.started_at)}</strong>
              </article>
              <article>
                <span>完成时间</span>
                <strong>{formatTime(detail.finished_at)}</strong>
              </article>
            </div>
            <div className="schedule-task-detail-meta">
              <span>
                范围：{scopeLabels[detail.scope_type] || detail.scope_type}
              </span>
              <span>
                月份：{detail.month_from} → {detail.month_to}
              </span>
              <span>
                方式：
                {detail.generation_mode === "FILL_MISSING"
                  ? "补齐缺失"
                  : "重新计算"}
              </span>
            </div>
            <div className="table-wrap schedule-task-items">
              <table className="table">
                <thead>
                  <tr>
                    <th>公司</th>
                    <th>月份</th>
                    <th>状态</th>
                    <th>人员</th>
                    <th>排班</th>
                    <th>异常</th>
                    <th>说明</th>
                  </tr>
                </thead>
                <tbody>
                  {(detail.items || []).map((item) => (
                    <tr key={item.id}>
                      <td>{companyNames[item.company_id] || item.company_id}</td>
                      <td className="mono">{item.month}</td>
                      <td>
                        <span className={`badge ${statusTone(item.status)}`}>
                          {itemStatusLabels[item.status] || item.status}
                        </span>
                      </td>
                      <td>{item.employee_count}</td>
                      <td>{item.schedule_count}</td>
                      <td>{item.anomaly_count}</td>
                      <td className="reason-cell">
                        {item.error_message ||
                          item.skipped_reason ||
                          (item.anomaly_count
                            ? "存在规则或人员异常，请查看下方明细"
                            : "—")}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="schedule-task-anomalies">
              {(detail.items || []).flatMap((item) =>
                itemAnomalies(item).slice(0, 12).map((anomaly, index) => (
                  <article
                    key={`${item.id}-${anomaly.code}-${index}`}
                  >
                    <div>
                      <strong>{anomaly.code}</strong>
                      <span>
                        {companyNames[item.company_id] || item.company_id} ·{" "}
                        {item.month}
                      </span>
                    </div>
                    <p>{anomaly.message}</p>
                    {anomaly.dateCount > 1 ? (
                      <small>
                        覆盖日期：{anomaly.date} 至 {anomaly.endDate}，共{" "}
                        {anomaly.dateCount} 天
                      </small>
                    ) : null}
                  </article>
                )),
              )}
            </div>
            {(detail.failed_items > 0 || detail.total_anomalies > 0) && (
              <div className="schedule-task-detail-actions">
                {detail.failed_items > 0 && (
                  <button
                    type="button"
                    className="btn-secondary"
                    onClick={retryFailed}
                    disabled={taskBusy || isActiveStatus(detail.status)}
                  >
                    {taskBusy ? "处理中…" : "只重试失败项"}
                  </button>
                )}
                <Link className="text-link" href="/hr/attendance/scheduling/anomalies">
                  查看排班异常
                </Link>
              </div>
            )}
            <div className="modal-footer">
              {isActiveStatus(detail.status) && (
                <button
                  type="button"
                  className="btn-danger"
                  onClick={cancelTask}
                  disabled={taskBusy}
                >
                  {taskBusy ? "取消中…" : "取消任务"}
                </button>
              )}
              <button
                type="button"
                className="btn-secondary"
                onClick={() => setDetail(null)}
              >
                关闭
              </button>
            </div>
          </div>
        )}
      </Modal>
      ) : null}
    </div>
  );
}
