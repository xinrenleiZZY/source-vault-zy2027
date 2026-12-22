// 客户端：同源 /api/*（由 Next.js rewrites 转发到后端，IP 变更不影响）
// 服务端（server component）：直连后端 API_BASE_URL
const API_BASE = typeof window !== "undefined"
  ? (process.env.NEXT_PUBLIC_API_BASE || "")
  : (process.env.API_BASE_URL || "http://localhost:7501");

async function fetchAPI<T>(path: string, options?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...options,
    next: { revalidate: 5 },
  });
  if (!res.ok) {
    throw new Error(`API error: ${res.status} ${res.statusText}`);
  }
  return res.json();
}

export interface ReminderOverview {
  total_logs: number;
  total_sent: number;
  total_updated: number;
  today_logs: number;
}

export interface ScheduleRule {
  id: number;
  hour: number;
  minute: number;
  mode: string;
  name: string;
  enabled: boolean;
  day_of_week: string;
  day_of_week_label: string;
  cron_expr: string;
}

export interface PersonSetting {
  id: number;
  name: string;
  role: string;
  open_id: string;
  open_ids?: Record<string, string>;
  enabled: boolean;
  mode1: boolean;
  mode2: boolean;
  mode3: boolean;
  mode4: boolean;
}

export interface BotAccount {
  app_id: string;
  name: string;
  is_default: boolean;
  configured: boolean;
}

export interface ProductModuleConfig {
  design_followup_bot_app_id: string;
  design_check_bot_app_id: string;
  wiki_node_token: string;
}

export interface ProductConfigResponse {
  config: ProductModuleConfig;
  defaults: ProductModuleConfig;
  bots: BotAccount[];
  updated_at: string | null;
}

export interface AbnormalReportItem {
  id: number;
  report_date: string;
  week_label: string;
  trigger_time: string;
  mode: string;
  total_count: number;
  overdue_count: number;
  no_reason_count: number;
  pending_count: number;
  sent_chats: number;
}

export interface AbnormalReportDetail extends AbnormalReportItem {
  summary: any;
}

export interface ReminderLog {
  id: number;
  trigger_time: string;
  mode: string;
  mode_name: string;
  status: string;
  total_records: number;
  active_tasks: number;
  sent_count: number;
  updated_count: number;
}

export interface PersonStats {
  name: string;
  role: string;
  total: number;
}

export interface DailyStats {
  date: string;
  count: number;
  sent: number;
}

export interface DesignCheckRecipient {
  id: number;
  name: string;
  open_id: string;
  answer: string | null;
  answer_label: string;
  status: "responded" | "late" | "pending" | "missing";
  status_label: string;
  response_source: string;
  response_message_id: string;
  responded_at: string | null;
  is_late: boolean;
}

export interface DesignCheckBatch {
  id: number;
  check_date: string;
  chat_id: string;
  chat_name: string;
  message_id: string;
  deadline_at: string;
  status: string;
  is_test: boolean;
  summary_sent_at: string | null;
  error: string;
  counts: {
    total: number;
    responded: number;
    on_time: number;
    late: number;
    missing: number;
    pending: number;
  };
  recipients: DesignCheckRecipient[];
}

export interface DesignCheckStats {
  date: string;
  batches: DesignCheckBatch[];
}

export interface DesignPerson {
  id: number;
  name: string;
  open_id: string;
  enabled: boolean;
  sort_order: number;
}

// 产品部 API
export function getReminderOverview(): Promise<ReminderOverview> {
  return fetchAPI("/api/product/logs/stats/overview");
}
export function getScheduleRules(): Promise<ScheduleRule[]> {
  return fetchAPI("/api/product/schedules");
}
export function createSchedule(data: Partial<ScheduleRule>): Promise<{id: number; msg: string}> {
  return fetchAPI("/api/product/schedules", {method: "POST", body: JSON.stringify(data), headers: {"Content-Type": "application/json"}});
}
export function updateSchedule(id: number, data: Partial<ScheduleRule>): Promise<{msg: string}> {
  return fetchAPI(`/api/product/schedules/${id}`, {method: "PUT", body: JSON.stringify(data), headers: {"Content-Type": "application/json"}});
}
export function deleteSchedule(id: number): Promise<{msg: string}> {
  return fetchAPI(`/api/product/schedules/${id}`, {method: "DELETE"});
}
export function getPersons(): Promise<PersonSetting[]> {
  return fetchAPI("/api/product/reminders/persons");
}
export function getBotAccounts(): Promise<BotAccount[]> {
  return fetchAPI("/api/product/reminders/bots");
}
export function getProductConfig(): Promise<ProductConfigResponse> {
  return fetchAPI("/api/product/settings");
}
export function updateProductConfig(data: ProductModuleConfig): Promise<{message: string} & ProductConfigResponse> {
  return fetchAPI("/api/product/settings", {
    method: "PUT",
    body: JSON.stringify(data),
    headers: {"Content-Type": "application/json"},
  });
}
export function createPerson(data: Partial<PersonSetting>): Promise<{id: number; msg: string}> {
  return fetchAPI("/api/product/reminders/persons", {method: "POST", body: JSON.stringify(data), headers: {"Content-Type": "application/json"}});
}
export function updatePerson(id: number, data: Partial<PersonSetting>): Promise<{msg: string}> {
  return fetchAPI(`/api/product/reminders/persons/${id}`, {method: "PUT", body: JSON.stringify(data), headers: {"Content-Type": "application/json"}});
}
export function deletePerson(id: number): Promise<{msg: string}> {
  return fetchAPI(`/api/product/reminders/persons/${id}`, {method: "DELETE"});
}
export function getReminderLogs(page = 1, pageSize = 20): Promise<{total: number; items: ReminderLog[]}> {
  return fetchAPI(`/api/product/logs?page=${page}&page_size=${pageSize}`);
}
export function getPersonStats(): Promise<PersonStats[]> {
  return fetchAPI("/api/product/logs/stats/by-person");
}
export function getDailyStats(days = 14): Promise<DailyStats[]> {
  return fetchAPI(`/api/product/logs/stats/daily?days=${days}`);
}
export function triggerReminder(mode: string, dryRun = false): Promise<any> {
  return fetchAPI(`/api/product/reminders/trigger?mode=${mode}&dry_run=${dryRun}`, {method: "POST"});
}

// 异常任务清单 API
export function getAbnormalReports(date?: string): Promise<AbnormalReportItem[]> {
  const q = date ? `?date=${date}` : "";
  return fetchAPI(`/api/product/abnormal/reports${q}`);
}
export function getAbnormalReportDetail(id: number): Promise<AbnormalReportDetail> {
  return fetchAPI(`/api/product/abnormal/reports/${id}`);
}
export function triggerAbnormalReport(dryRun = false): Promise<any> {
  return fetchAPI(`/api/product/abnormal/trigger?dry_run=${dryRun}`, {method: "POST"});
}
export function triggerMarkYellow(): Promise<any> {
  return fetchAPI("/api/product/abnormal/mark-yellow", {method: "POST"});
}
export function getDesignCheckStats(date: string): Promise<DesignCheckStats> {
  return fetchAPI(`/api/product/design-checks/stats?check_date=${date}`);
}
export function getDesignPersons(): Promise<DesignPerson[]> {
  return fetchAPI("/api/product/design-checks/persons");
}
export function updateDesignPerson(id: number, data: Partial<DesignPerson>): Promise<{msg: string}> {
  return fetchAPI(`/api/product/design-checks/persons/${id}`, {
    method: "PUT",
    body: JSON.stringify(data),
    headers: {"Content-Type": "application/json"},
  });
}
export function importDesignPersons(): Promise<{added: number; updated: number; msg: string}> {
  return fetchAPI("/api/product/design-checks/persons/import-group", {method: "POST"});
}
export function triggerDesignCheck(isTest = true): Promise<any> {
  return fetchAPI(`/api/product/design-checks/trigger?is_test=${isTest}&deadline_minutes=30`, {method: "POST"});
}
export function getAbnormalExportUrl(date?: string, reportId?: number): string {
  const params = new URLSearchParams();
  if (date) params.set("date", date);
  if (reportId) params.set("report_id", String(reportId));
  const q = params.toString();
  return `${API_BASE}/api/product/abnormal/export${q ? `?${q}` : ""}`;
}

// ── 采购部 - 产品采购进度提醒 API ──

export interface PurchasePerson {
  id: number;
  name: string;
  open_id: string;
  role: string;
  enabled: boolean;
}

export interface PurchaseSchedulerStatus {
  enabled: boolean;
  global_enabled?: boolean;
  enabled_count?: number;
  total_tasks?: number;
  all_enabled?: boolean;
  timezone?: string;
  days: string;
  tasks?: PurchaseTask[];
  slots: { slot: string; time: string; name: string; enabled?: boolean }[];
}

export interface PurchaseTask {
  id: string;
  slot: string;
  job_id: string;
  title: string;
  name: string;
  description: string;
  time: string;
  frequency: string;
  schedule: string;
  enabled: boolean;
  running: boolean;
  next_run: string | null;
  last_run: string | null;
  last_status: string | null;
  last_sent_count: number;
  last_detail: string;
}

export interface PurchaseLogItem {
  id: number;
  trigger_time: string;
  slot: string;
  slot_name: string;
  status: string;
  sent_count: number;
  detail: string;
}

export interface PurchaseLogDetail extends PurchaseLogItem {
  full_detail: string;
}

export function getPurchaseSchedulerStatus(): Promise<PurchaseSchedulerStatus> {
  return fetchAPI("/api/purchase/scheduler/status");
}
export function startPurchaseScheduler(): Promise<any> {
  return fetchAPI("/api/purchase/scheduler/start", {method: "POST"});
}
export function stopPurchaseScheduler(): Promise<any> {
  return fetchAPI("/api/purchase/scheduler/stop", {method: "POST"});
}
export function startPurchaseTask(slot: string): Promise<{status: string; msg: string; scheduler: PurchaseSchedulerStatus}> {
  return fetchAPI(`/api/purchase/scheduler/tasks/${slot}/start`, {method: "POST"});
}
export function stopPurchaseTask(slot: string): Promise<{status: string; msg: string; scheduler: PurchaseSchedulerStatus}> {
  return fetchAPI(`/api/purchase/scheduler/tasks/${slot}/stop`, {method: "POST"});
}
export function triggerPurchaseReminder(slot: string, dryRun = false): Promise<any> {
  return fetchAPI(`/api/purchase/trigger?slot=${slot}&dry_run=${dryRun}`, {method: "POST"});
}
export function getPurchaseLogs(limit = 10): Promise<{logs: PurchaseLogItem[]}> {
  return fetchAPI(`/api/purchase/logs?limit=${limit}`);
}
export function getPurchaseLogDetail(id: number): Promise<PurchaseLogDetail> {
  return fetchAPI(`/api/purchase/logs/${id}`);
}
export function getPurchasePersons(): Promise<PurchasePerson[]> {
  return fetchAPI("/api/purchase/persons");
}
export function createPurchasePerson(data: Partial<PurchasePerson>): Promise<{id: number; msg: string}> {
  return fetchAPI("/api/purchase/persons", {method: "POST", body: JSON.stringify(data), headers: {"Content-Type": "application/json"}});
}
export function updatePurchasePerson(id: number, data: Partial<PurchasePerson>): Promise<{msg: string}> {
  return fetchAPI(`/api/purchase/persons/${id}`, {method: "PUT", body: JSON.stringify(data), headers: {"Content-Type": "application/json"}});
}
export function deletePurchasePerson(id: number): Promise<{msg: string}> {
  return fetchAPI(`/api/purchase/persons/${id}`, {method: "DELETE"});
}

export { fetchAPI, API_BASE };
