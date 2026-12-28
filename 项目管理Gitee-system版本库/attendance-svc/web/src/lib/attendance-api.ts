import { redirectToPortalLogin } from "@/lib/session-navigation";

export interface Company {
  company_id: string;
  company_code: string;
  company_name: string;
  feishu_tenant_key?: string | null;
  timezone: string;
  status: string;
}

export interface Employee {
  attendance_employee_id: string;
  employee_name: string;
  department_id?: string | null;
  department_name?: string | null;
  employee_no?: string | null;
  job_title?: string | null;
  gender?: string | null;
  gender_label?: string | null;
  open_id?: string | null;
  union_id?: string | null;
  open_id_app_id?: string | null;
  identity_synced_at?: string | null;
  attendance_user_id?: string | null;
  attendance_group_id?: string | null;
  in_attendance: boolean;
  shift_id: string;
  personnel_group_code: string;
  status: string;
  effective_from?: string | null;
  effective_to?: string | null;
  source_updated_at?: string | null;
}

export interface EmployeeDetail {
  employee: Employee & {
    job_title?: string | null;
    gender?: string | null;
    gender_label?: string | null;
    open_id?: string | null;
    union_id?: string | null;
    open_id_app_id?: string | null;
    identity_synced_at?: string | null;
    effective_from?: string | null;
    effective_to?: string | null;
    source_updated_at?: string | null;
  };
  attendance: {
    in_attendance: boolean;
    attendance_group_id?: string | null;
    attendance_group_name: string;
    shift_id: string;
    shift_name: string;
    shift_rules: Record<string, unknown>;
    personnel_group_code: string;
    rule?: {
      binding_id: string;
      priority: number;
      effective_from: string;
      effective_to?: string | null;
      rule_id: string;
      rule_name: string;
      version: number;
      status: string;
    } | null;
  };
  worktime?: {
    run_id: string;
    period: { start_date: string; end_date: string };
    status: string;
    warnings: string[];
    metrics: Record<string, unknown>;
    daily_columns: string[];
    daily_rows: Array<Array<string | number | null>>;
  } | null;
}

export interface EmployeeAttendanceTableRow {
  company_id: string;
  company_name: string;
  employee_no: string;
  values: Array<string | number | null>;
}

export interface EmployeeAttendanceTable {
  company_id: string;
  company_name: string;
  start_date: string;
  end_date: string;
  columns: string[];
  rows: EmployeeAttendanceTableRow[];
  total: number;
  source_runs: string[];
}

export interface AttendanceGroup {
  attendance_group_id: string;
  group_name: string;
  source_updated_at?: string | null;
}

export interface Shift {
  shift_id: string;
  shift_name: string;
  rules: Record<string, unknown>;
  source_updated_at?: string | null;
}

export interface GroupShiftOption {
  attendance_group_id: string;
  group_name: string;
  shifts: Array<{
    shift_id: string;
    shift_name: string;
    personnel_group_codes: string[];
  }>;
}

export interface Rule {
  rule_id: string;
  company_id: string;
  rule_code: string;
  rule_name: string;
  definition: Record<string, unknown>;
  note: string;
  effective_from: string;
  effective_to?: string | null;
  status: string;
  version: number;
  created_by: string;
  updated_by: string;
  created_at: string;
  updated_at: string;
}

export interface Binding {
  binding_id: string;
  company_id: string;
  attendance_group_id: string;
  personnel_group_code: string;
  shift_id: string;
  rule_id: string;
  effective_from: string;
  effective_to?: string | null;
  priority: number;
  status: string;
  note: string;
  created_by: string;
  updated_by: string;
  created_at: string;
  updated_at: string;
}

export interface ChangeLogEntry {
  action: string;
  operator_uid: string;
  operator_name: string;
  created_at: string;
  detail: Record<string, unknown>;
}

export interface RuleDetail extends Rule {
  change_log: ChangeLogEntry[];
}

export interface BindingDetail extends Binding {
  change_log: ChangeLogEntry[];
}

export interface Schedule {
  attendance_employee_id: string;
  employee_name: string;
  department_id?: string | null;
  attendance_group_id: string;
  personnel_group_code: string;
  rule_id: string;
  work_date: string;
  day_state: "WORK" | "REST";
  shift_id: string;
  day_source: string;
}

export interface ScheduleRun {
  run_id: string;
  company_id: string;
  month: string;
  status: string;
  employee_count: number;
  schedule_count: number;
  anomaly_count: number;
  anomalies: Array<Record<string, unknown>>;
  generated_by: string;
  created_at: string;
  finished_at?: string | null;
}

export interface ScheduleTaskItem {
  id: number;
  company_id: string;
  month: string;
  status: string;
  employee_count: number;
  schedule_count: number;
  anomaly_count: number;
  run_id?: string | null;
  error_message?: string | null;
  skipped_reason?: string | null;
  anomalies?: Array<Record<string, unknown>>;
  run_status?: string | null;
  created_at: string;
  started_at?: string | null;
  finished_at?: string | null;
}

export interface ScheduleTask {
  task_id: string;
  company_ids: string[];
  month_from: string;
  month_to: string;
  scope_type: "ALL" | "GROUP" | "EMPLOYEE";
  attendance_group_ids: string[];
  employee_ids: string[];
  generation_mode: "FILL_MISSING" | "RECALCULATE";
  status: string;
  total_companies: number;
  total_months: number;
  total_items: number;
  completed_items: number;
  skipped_items: number;
  failed_items: number;
  total_employees: number;
  total_schedules: number;
  total_anomalies: number;
  cancel_requested: boolean;
  created_by: string;
  created_by_name: string;
  created_at: string;
  updated_at: string;
  started_at?: string | null;
  finished_at?: string | null;
  items?: ScheduleTaskItem[];
}

export interface ScheduleTaskInput {
  company_ids: string[];
  month_from: string;
  month_to: string;
  scope_type: "ALL" | "GROUP" | "EMPLOYEE";
  attendance_group_ids?: string[];
  employee_ids?: string[];
  generation_mode: "FILL_MISSING" | "RECALCULATE";
}

export interface Adjustment {
  override_id: string;
  attendance_employee_id: string;
  date_from: string;
  date_to: string;
  target_shift_id: string;
  reason: string;
  status: string;
  created_by: string;
  approved_by?: string | null;
  approved_at?: string | null;
  allow_holiday_work: boolean;
  created_at: string;
}

export interface Connector {
  connector_id: string;
  connector_name: string;
  app_id: string;
  secret_env: string;
  secret_available: boolean;
  capabilities: string[];
  status: string;
  is_default: boolean;
  last_sync_at?: string | null;
  last_error?: string | null;
  created_at?: string;
}

export interface ConnectorSyncStatus {
  company_id: string;
  status: "IDLE" | "RUNNING" | "SUCCESS" | "FAILED";
  running: boolean;
  job_id?: string | null;
  connector_id?: string | null;
  started_at?: string | null;
  finished_at?: string | null;
  summary: Record<string, unknown>;
  error?: string | null;
}

export interface ScheduleApprover {
  user_id: string;
  user_name: string;
  group_ids: string[];
  group_names: string[];
  source_connector_id?: string | null;
  status: string;
  is_selected: boolean;
  synced_at: string;
  updated_at: string;
}

export interface CalendarScope {
  attendance_group_id: string;
  shift_id: string;
}

export interface CalendarDateInput {
  work_date: string;
  day_type: "STATUTORY_HOLIDAY" | "COMPANY_HOLIDAY" | "MAKEUP_WORKDAY";
  name: string;
  scope_type: "COMPANY" | "GROUP_SHIFT";
  scopes: CalendarScope[];
}

export interface CalendarDate extends CalendarDateInput {
  id: number;
  updated_at: string;
}

export interface CalendarSyncItem {
  calendar_id: number;
  work_date: string;
  day_type: CalendarDate["day_type"];
  name: string;
  scope_type: CalendarDate["scope_type"];
  target_company_id: string;
  target_company_name: string;
  action: "CREATE" | "UPDATE";
  status: "READY" | "BLOCKED" | "SYNCED" | "SKIPPED";
  reason: string;
}

export interface CalendarSyncResult {
  items: CalendarSyncItem[];
  summary: Record<string, number>;
}

export interface HolidayUpdateItem {
  work_date: string;
  day_type: CalendarDate["day_type"];
  name: string;
  action: "CREATE" | "UPDATE" | "SKIP";
  current?: {
    id: number;
    day_type: CalendarDate["day_type"];
    name: string;
    scope_type: CalendarDate["scope_type"];
    scopes: CalendarScope[];
  } | null;
}

export interface HolidayUpdatePreview {
  country: string;
  country_name: string;
  year: number;
  source: string;
  summary: {
    create: number;
    update: number;
    skip: number;
    total: number;
  };
  items: HolidayUpdateItem[];
  applied?: boolean;
  changed_count?: number;
  changed_dates?: string[];
}

export interface ScheduleSubmissionCheck {
  code: string;
  label: string;
  status: "PASS" | "BLOCK";
  count: number;
  message: string;
  examples?: Array<Record<string, string>>;
}

export interface ScheduleSubmissionPreview {
  add_count: number;
  update_count: number;
  skip_count: number;
  blocked_count: number;
  writer_enabled: boolean;
  operator_user_id?: string | null;
  operator_name?: string | null;
}

export interface ScheduleSubmissionError {
  code: string;
  message: string;
  reason: string;
  employee_id?: string | null;
  user_id?: string | null;
  employee_name?: string | null;
  group_id?: string | null;
  group_name?: string | null;
  dates?: string[];
  raw_message?: string | null;
}

export interface ScheduleSubmission {
  submission_id: string;
  company_id: string;
  month: string;
  run_id?: string | null;
  mode: string;
  status: string;
  employee_count: number;
  schedule_count: number;
  work_count: number;
  rest_count: number;
  operator_user_id?: string | null;
  operator_name?: string | null;
  checks: ScheduleSubmissionCheck[];
  preview: ScheduleSubmissionPreview;
  errors: ScheduleSubmissionError[];
  write_result: Record<string, unknown>;
  created_by: string;
  created_by_name: string;
  created_at: string;
  updated_at: string;
}

export interface AuditEvent {
  audit_id: string;
  company_id: string;
  portal_tenant_id: string;
  portal_uid: string;
  operator_name: string;
  action: string;
  event_kind: string;
  object_type: string;
  object_id: string;
  http_method?: string | null;
  request_path?: string | null;
  status_code?: number | null;
  ip_address?: string | null;
  duration_ms?: number | null;
  detail: Record<string, unknown>;
  request_id?: string | null;
  created_at: string;
}

export interface ServiceHealth {
  status: string;
  module?: string;
  version?: string;
  database?: string;
  scheduler_enabled?: boolean;
  connector_sync_enabled?: boolean;
  connector_sync_interval_hours?: number;
  feishu_write_enabled?: boolean;
  feishu_schedule_write_enabled?: boolean;
}

function readableErrorDetail(detail: unknown): string {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail
      .map((item) => {
        if (!item || typeof item !== "object") return String(item);
        const record = item as {
          loc?: unknown[];
          msg?: string;
          type?: string;
        };
        const field = (record.loc || [])
          .filter((value) => value !== "body")
          .map(String)
          .join(".");
        let message = record.msg || record.type || "参数校验失败";
        if (message.includes("Extra inputs are not permitted")) {
          message = "不是允许提交的字段";
        } else if (message.includes("Field required")) {
          message = "为必填字段";
        }
        return field ? `${field}：${message}` : message;
      })
      .join("；");
  }
  if (detail && typeof detail === "object") {
    const record = detail as { message?: unknown; detail?: unknown };
    if (typeof record.message === "string") return record.message;
    if (record.detail) return readableErrorDetail(record.detail);
    try {
      return JSON.stringify(detail);
    } catch {
      return "接口返回未知错误";
    }
  }
  return detail == null ? "" : String(detail);
}

export class AttendanceApiError extends Error {
  constructor(
    message: string,
    public readonly status: number | null,
  ) {
    super(message);
    this.name = "AttendanceApiError";
  }
}

let portalRenewal: Promise<boolean> | null = null;

function renewPortalSessionSilently() {
  if (!portalRenewal) {
    portalRenewal = fetch("/api/auth/renew", {
      method: "POST",
      credentials: "same-origin",
      cache: "no-store",
      signal: AbortSignal.timeout(10000),
    })
      .then((response) => response.ok)
      .catch(() => false)
      .finally(() => {
        portalRenewal = null;
      });
  }
  return portalRenewal;
}

async function jsonRequest<T>(
  path: string,
  init?: RequestInit,
  allowRenewal = true,
): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`/api/hr-attendance${path}`, {
      ...init,
      headers: {
        "content-type": "application/json",
        ...(init?.headers || {}),
      },
      cache: "no-store",
    });
  } catch (exc) {
    throw new AttendanceApiError(
      exc instanceof Error ? exc.message : "网络请求失败",
      null,
    );
  }
  if (response.status === 401 && allowRenewal) {
    if (await renewPortalSessionSilently()) {
      return jsonRequest<T>(path, init, false);
    }
  }
  if (!response.ok) {
    const payload = await response.json().catch(() => null);
    if (response.status === 401) {
      redirectToPortalLogin({ reauth: true });
    }
    throw new AttendanceApiError(
      readableErrorDetail(payload?.detail) ||
        `接口失败：HTTP ${response.status}`,
      response.status,
    );
  }
  return response.json() as Promise<T>;
}

export const api = {
  companies: () => jsonRequest<Company[]>("/companies"),
  createCompany: (body: Record<string, unknown>) =>
    jsonRequest<Company>("/companies", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  overview: (companyId: string) =>
    jsonRequest<Record<string, unknown>>(`/overview?company_id=${encodeURIComponent(companyId)}`),
  employees: (companyId: string, inAttendanceOnly = false) =>
    jsonRequest<Employee[]>(
      `/companies/${encodeURIComponent(companyId)}/employees${
        inAttendanceOnly ? "?in_attendance_only=true" : ""
      }`,
    ),
  employeeDetail: (
    companyId: string,
    employeeId: string,
    range?: { start: string; end: string },
  ) =>
    jsonRequest<EmployeeDetail>(
      `/companies/${encodeURIComponent(companyId)}/employees/${encodeURIComponent(employeeId)}${
        range?.start && range?.end
          ? `?start_date=${encodeURIComponent(range.start)}&end_date=${encodeURIComponent(range.end)}`
          : ""
      }`,
    ),
  employeeAttendanceTable: (
    companyId: string,
    range: { start: string; end: string },
  ) =>
    jsonRequest<EmployeeAttendanceTable>(
      `/employee-attendance?company_id=${encodeURIComponent(
        companyId,
      )}&start_date=${encodeURIComponent(
        range.start,
      )}&end_date=${encodeURIComponent(range.end)}`,
    ),
  upsertEmployees: (companyId: string, items: Employee[]) =>
    jsonRequest<{ upserted: number }>(
      `/companies/${encodeURIComponent(companyId)}/employees`,
      {
        method: "POST",
        body: JSON.stringify({
          items: items.map((item) => ({
            attendance_employee_id: item.attendance_employee_id,
            employee_name: item.employee_name,
            department_id: item.department_id || null,
            department_name: item.department_name || null,
            employee_no: item.employee_no || null,
            job_title: item.job_title || null,
            gender: item.gender || null,
            open_id: item.open_id || null,
            union_id: item.union_id || null,
            open_id_app_id: item.open_id_app_id || null,
            attendance_user_id: item.attendance_user_id || null,
            attendance_group_id: item.attendance_group_id || null,
            in_attendance: item.in_attendance,
            shift_id: item.shift_id,
            personnel_group_code: item.personnel_group_code,
            status: item.status,
          })),
        }),
      },
    ),
  updateEmployeeAssignment: (
    companyId: string,
    employeeId: string,
    body: {
      attendance_group_id?: string;
      shift_id?: string;
      personnel_group_code?: string;
    },
  ) =>
    jsonRequest<Employee>(
      `/companies/${encodeURIComponent(companyId)}/employees/${encodeURIComponent(employeeId)}`,
      {
        method: "PATCH",
        body: JSON.stringify(body),
      },
    ),
  updateEmployeeProfile: (
    companyId: string,
    employeeId: string,
    body: {
      job_title?: string | null;
      gender?: "male" | "female" | "unknown" | "男" | "女" | "未知" | null;
      department_name?: string | null;
      employee_no?: string | null;
    },
  ) =>
    jsonRequest<Employee>(
      `/companies/${encodeURIComponent(
        companyId,
      )}/employees/${encodeURIComponent(employeeId)}/profile`,
      {
        method: "PATCH",
        body: JSON.stringify(body),
      },
    ),
  removeEmployeeAssignment: (companyId: string, employeeId: string) =>
    jsonRequest<Employee>(
      `/companies/${encodeURIComponent(companyId)}/employees/${encodeURIComponent(employeeId)}/assignment`,
      { method: "DELETE" },
    ),
  shifts: (companyId: string) =>
    jsonRequest<Shift[]>(`/companies/${encodeURIComponent(companyId)}/shifts`),
  connectors: (companyId: string) =>
    jsonRequest<Connector[]>(`/companies/${encodeURIComponent(companyId)}/connectors`),
  createConnector: (companyId: string, body: Record<string, unknown>) =>
    jsonRequest<Connector>(`/companies/${encodeURIComponent(companyId)}/connectors`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
  updateConnector: (
    companyId: string,
    connectorId: string,
    body: Record<string, unknown>,
  ) =>
    jsonRequest<Connector>(
      `/companies/${encodeURIComponent(companyId)}/connectors/${encodeURIComponent(connectorId)}`,
      {
        method: "PATCH",
        body: JSON.stringify(body),
      },
    ),
  deleteConnector: (companyId: string, connectorId: string) =>
    jsonRequest<Record<string, unknown>>(
      `/companies/${encodeURIComponent(companyId)}/connectors/${encodeURIComponent(connectorId)}`,
      { method: "DELETE" },
    ),
  syncConnector: (companyId: string, connectorId: string) =>
    jsonRequest<Record<string, unknown>>(
      `/companies/${encodeURIComponent(companyId)}/connectors/${encodeURIComponent(connectorId)}/sync`,
      { method: "POST", body: "{}" },
    ),
  connectorSyncStatus: (companyId: string) =>
    jsonRequest<ConnectorSyncStatus>(
      `/companies/${encodeURIComponent(companyId)}/connector-sync/status`,
    ),
  scheduleApprovers: (companyId: string) =>
    jsonRequest<ScheduleApprover[]>(
      `/companies/${encodeURIComponent(companyId)}/schedule-approvers`,
    ),
  syncScheduleApprovers: (companyId: string) =>
    jsonRequest<Record<string, unknown>>(
      `/companies/${encodeURIComponent(companyId)}/schedule-approvers/sync`,
      { method: "POST", body: "{}" },
    ),
  selectScheduleApprover: (companyId: string, userId: string) =>
    jsonRequest<ScheduleApprover>(
      `/companies/${encodeURIComponent(companyId)}/schedule-approvers/${encodeURIComponent(userId)}/select`,
      { method: "POST", body: "{}" },
    ),
  groups: (companyId: string) =>
    jsonRequest<AttendanceGroup[]>(
      `/companies/${encodeURIComponent(companyId)}/attendance-groups`,
    ),
  rules: (companyId: string) =>
    jsonRequest<Rule[]>(`/companies/${encodeURIComponent(companyId)}/rules`),
  createRule: (companyId: string, body: Record<string, unknown>) =>
    jsonRequest<Rule>(`/companies/${encodeURIComponent(companyId)}/rules`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
  updateRule: (companyId: string, ruleId: string, body: Record<string, unknown>) =>
    jsonRequest<Rule>(
      `/companies/${encodeURIComponent(companyId)}/rules/${encodeURIComponent(ruleId)}`,
      { method: "PATCH", body: JSON.stringify(body) },
    ),
  ruleDetail: (companyId: string, ruleId: string) =>
    jsonRequest<RuleDetail>(
      `/companies/${encodeURIComponent(companyId)}/rules/${encodeURIComponent(ruleId)}`,
    ),
  deleteRule: (companyId: string, ruleId: string) =>
    jsonRequest<Record<string, unknown>>(
      `/companies/${encodeURIComponent(companyId)}/rules/${encodeURIComponent(ruleId)}`,
      { method: "DELETE" },
    ),
  bindings: (companyId: string) =>
    jsonRequest<Binding[]>(`/companies/${encodeURIComponent(companyId)}/rule-bindings`),
  createBinding: (companyId: string, body: Record<string, unknown>) =>
    jsonRequest<Binding>(`/companies/${encodeURIComponent(companyId)}/rule-bindings`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
  updateBinding: (
    companyId: string,
    bindingId: string,
    body: Record<string, unknown>,
  ) =>
    jsonRequest<Binding>(
      `/companies/${encodeURIComponent(companyId)}/rule-bindings/${encodeURIComponent(bindingId)}`,
      { method: "PATCH", body: JSON.stringify(body) },
    ),
  bindingDetail: (companyId: string, bindingId: string) =>
    jsonRequest<BindingDetail>(
      `/companies/${encodeURIComponent(companyId)}/rule-bindings/${encodeURIComponent(bindingId)}`,
    ),
  deleteBinding: (companyId: string, bindingId: string) =>
    jsonRequest<Record<string, unknown>>(
      `/companies/${encodeURIComponent(companyId)}/rule-bindings/${encodeURIComponent(bindingId)}`,
      { method: "DELETE" },
    ),
  groupShifts: (companyId: string) =>
    jsonRequest<GroupShiftOption[]>(
      `/companies/${encodeURIComponent(companyId)}/attendance-group-shifts`,
    ),
  calendar: (companyId: string) =>
    jsonRequest<CalendarDate[]>(
      `/companies/${encodeURIComponent(companyId)}/calendar`,
    ),
  createCalendar: (companyId: string, items: CalendarDateInput[]) =>
    jsonRequest<Record<string, unknown>>(`/companies/${encodeURIComponent(companyId)}/calendar`, {
      method: "POST",
      body: JSON.stringify({ items }),
    }),
  updateCalendar: (
    companyId: string,
    calendarId: number,
    body: CalendarDateInput,
  ) =>
    jsonRequest<CalendarDate>(
      `/companies/${encodeURIComponent(companyId)}/calendar/${calendarId}`,
      { method: "PUT", body: JSON.stringify(body) },
    ),
  deleteCalendar: (companyId: string, calendarId: number) =>
    jsonRequest<{ deleted: boolean; id: number }>(
      `/companies/${encodeURIComponent(companyId)}/calendar/${calendarId}`,
      { method: "DELETE" },
    ),
  previewCalendarSync: (
    companyId: string,
    calendarIds: number[],
    targetCompanyIds: string[],
  ) =>
    jsonRequest<CalendarSyncResult>(
      `/companies/${encodeURIComponent(companyId)}/calendar/sync-preview`,
      {
        method: "POST",
        body: JSON.stringify({
          calendar_ids: calendarIds,
          target_company_ids: targetCompanyIds,
        }),
      },
    ),
  syncCalendar: (
    companyId: string,
    calendarIds: number[],
    targetCompanyIds: string[],
  ) =>
    jsonRequest<CalendarSyncResult>(
      `/companies/${encodeURIComponent(companyId)}/calendar/sync`,
      {
        method: "POST",
        body: JSON.stringify({
          calendar_ids: calendarIds,
          target_company_ids: targetCompanyIds,
        }),
      },
    ),
  previewHolidayUpdate: (
    companyId: string,
    country: string,
    year: number,
  ) =>
    jsonRequest<HolidayUpdatePreview>(
      `/companies/${encodeURIComponent(companyId)}/calendar/holiday-update-preview`,
      {
        method: "POST",
        body: JSON.stringify({ country, year }),
      },
    ),
  applyHolidayUpdate: (
    companyId: string,
    country: string,
    year: number,
  ) =>
    jsonRequest<HolidayUpdatePreview>(
      `/companies/${encodeURIComponent(companyId)}/calendar/holiday-update`,
      {
        method: "POST",
        body: JSON.stringify({ country, year }),
      },
    ),
  adjustments: (companyId: string) =>
    jsonRequest<Adjustment[]>(`/companies/${encodeURIComponent(companyId)}/adjustments`),
  createAdjustment: (companyId: string, body: Record<string, unknown>) =>
    jsonRequest<Record<string, unknown>>(`/companies/${encodeURIComponent(companyId)}/adjustments`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
  approveAdjustment: (companyId: string, overrideId: string) =>
    jsonRequest<Record<string, unknown>>(
      `/companies/${encodeURIComponent(companyId)}/adjustments/${encodeURIComponent(overrideId)}/approve`,
      { method: "POST", body: "{}" },
    ),
  rejectAdjustment: (companyId: string, overrideId: string) =>
    jsonRequest<Record<string, unknown>>(
      `/companies/${encodeURIComponent(companyId)}/adjustments/${encodeURIComponent(overrideId)}/reject`,
      { method: "POST", body: "{}" },
    ),
  cancelAdjustment: (companyId: string, overrideId: string) =>
    jsonRequest<Record<string, unknown>>(
      `/companies/${encodeURIComponent(companyId)}/adjustments/${encodeURIComponent(overrideId)}/cancel`,
      { method: "POST", body: "{}" },
    ),
  createScheduleTask: (body: ScheduleTaskInput) =>
    jsonRequest<ScheduleTask>("/schedule-tasks", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  scheduleTasks: (status?: string) => {
    const params = new URLSearchParams();
    if (status) params.set("status", status);
    const suffix = params.size ? `?${params.toString()}` : "";
    return jsonRequest<ScheduleTask[]>(`/schedule-tasks${suffix}`);
  },
  scheduleTask: (taskId: string) =>
    jsonRequest<ScheduleTask>(
      `/schedule-tasks/${encodeURIComponent(taskId)}`,
    ),
  cancelScheduleTask: (taskId: string) =>
    jsonRequest<ScheduleTask>(
      `/schedule-tasks/${encodeURIComponent(taskId)}/cancel`,
      { method: "POST", body: "{}" },
    ),
  retryFailedScheduleTask: (taskId: string) =>
    jsonRequest<ScheduleTask>(
      `/schedule-tasks/${encodeURIComponent(taskId)}/retry-failed`,
      { method: "POST", body: "{}" },
    ),
  generate: (companyId: string, month: string) =>
    jsonRequest<ScheduleRun>(
      `/schedules/generate?company_id=${encodeURIComponent(companyId)}`,
      {
      method: "POST",
      body: JSON.stringify({ company_id: companyId, month }),
      },
    ),
  schedules: (companyId: string, month: string) =>
    jsonRequest<Schedule[]>(
      `/schedules?company_id=${encodeURIComponent(companyId)}&month=${encodeURIComponent(month)}`,
    ),
  runs: (companyId: string, month?: string) =>
    jsonRequest<ScheduleRun[]>(
      `/schedules/runs?company_id=${encodeURIComponent(companyId)}${month ? `&month=${encodeURIComponent(month)}` : ""}`,
    ),
  exportSchedule: async (
    companyId: string,
    options: {
      months?: string[];
      start?: string;
      end?: string;
      employeeIds?: string[];
      format?: "xlsx" | "csv";
      exportType?: "SYSTEM_INTERNAL" | "FEISHU_GENERAL";
      includeRest?: boolean;
    } = {},
  ) => {
    const response = await fetch(
      `/api/hr-attendance/schedules/export?company_id=${encodeURIComponent(
        companyId,
      )}`,
      {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({
        company_id: companyId,
        months: options.months || [],
        start_month: options.start || null,
        end_month: options.end || null,
        employee_ids: options.employeeIds || [],
        format: options.format || "xlsx",
        export_type: options.exportType || "SYSTEM_INTERNAL",
        include_rest: options.includeRest ?? true,
      }),
      },
    );
    if (!response.ok) {
      const payload = await response.json().catch(() => null);
      if (response.status === 401) {
        redirectToPortalLogin({ reauth: true });
      }
      throw new Error(payload?.detail || `导出失败：HTTP ${response.status}`);
    }
    const blob = await response.blob();
    const disposition = response.headers.get("content-disposition") || "";
    const matched = /filename\*=UTF-8''([^;]+)/i.exec(disposition);
    const filename = matched
      ? decodeURIComponent(matched[1])
      : `${companyId}-schedule.${options.format || "xlsx"}`;
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = filename;
    anchor.click();
    URL.revokeObjectURL(url);
  },
  previewScheduleSubmission: (
    companyId: string,
    month: string,
    employeeIds: string[] = [],
  ) =>
    jsonRequest<ScheduleSubmission>(
      `/schedules/submission-preview?company_id=${encodeURIComponent(
        companyId,
      )}`,
      {
        method: "POST",
        body: JSON.stringify({
          company_id: companyId,
          month,
          employee_ids: employeeIds,
        }),
      },
    ),
  submitScheduleSubmission: (
    companyId: string,
    month: string,
    submissionId: string,
    employeeIds: string[] = [],
  ) =>
    jsonRequest<ScheduleSubmission>(
      `/schedules/submission/${encodeURIComponent(submissionId)}/submit`,
      {
        method: "POST",
        body: JSON.stringify({
          company_id: companyId,
          month,
          employee_ids: employeeIds,
        }),
      },
    ),
  scheduleSubmissions: (
    companyId: string,
    filters: {
      month?: string;
      dateFrom?: string;
      dateTo?: string;
      status?: string;
      limit?: number;
    } = {},
  ) => {
    const params = new URLSearchParams({ company_id: companyId });
    if (filters.month) params.set("month", filters.month);
    if (filters.dateFrom) params.set("date_from", filters.dateFrom);
    if (filters.dateTo) params.set("date_to", filters.dateTo);
    if (filters.status) params.set("status", filters.status);
    params.set("limit", String(filters.limit || 100));
    return jsonRequest<ScheduleSubmission[]>(
      `/schedules/submissions?${params.toString()}`,
    );
  },
  auditEvents: (
    filters: {
      companyId?: string;
      action?: string;
      operator?: string;
      q?: string;
      since?: string;
      until?: string;
      offset?: number;
      limit?: number;
    } = {},
  ) => {
    const params = new URLSearchParams();
    if (filters.companyId) params.set("company_id", filters.companyId);
    if (filters.action) params.set("action", filters.action);
    if (filters.operator) params.set("operator", filters.operator);
    if (filters.q) params.set("q", filters.q);
    if (filters.since) params.set("since", filters.since);
    if (filters.until) params.set("until", filters.until);
    params.set("offset", String(filters.offset || 0));
    params.set("limit", String(filters.limit || 100));
    return jsonRequest<AuditEvent[]>(`/audit-events?${params.toString()}`);
  },
  health: () => jsonRequest<ServiceHealth>("/health"),
};
