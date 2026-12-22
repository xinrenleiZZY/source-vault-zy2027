/**
 * JXSpace采购管理系统 - API 客户端
 * 在 Server Components 中直接 fetch 后端 API
 */

const API_BASE = process.env.API_BASE_URL || "http://localhost:7501";

async function fetchAPI<T>(path: string, options?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...options,
    next: { revalidate: 5 }, // 每 5 秒刷新
  });
  if (!res.ok) {
    throw new Error(`API error: ${res.status} ${res.statusText}`);
  }
  return res.json();
}

// ── 类型定义 ──

export interface Stats {
  total_tasks: number;
  enabled_tasks: number;
  total_runs: number;
  today_runs: number;
  success_count: number;
  fail_count: number;
  success_rate: number | null;
}

export interface GroupStat {
  chat_id: string;
  chat_type: string;
  name: string;
  total_runs: number;
  success_count: number;
  fail_count: number;
  last_run_time: string;
  task_count: number;
}

export interface SenderStat {
  open_id: string;
  name: string;
  total_runs: number;
  success_count: number;
}

export interface Task {
  id: string;
  name: string;
  enabled: boolean;
  schedule_type: string;
  interval_seconds: number;
  cron_expr: string;
  send_type: string;
  bot_id: string;
  chat_id: string;
  chat_type: string;
  message: string;
  at_user_ids: string[];
  stats: {
    total_runs: number;
    success_count: number;
    fail_count: number;
    last_run_time: string;
    last_duration: number;
    last_status: string;
    last_error: string;
  };
  created_at: string;
}

export interface LogRecord {
  task_id: string;
  task_name: string;
  time: string;
  status: string;
  duration: number;
  error: string;
}

export interface Settings {
  theme?: string;
  err_report?: boolean;
  err_email?: string;
  [key: string]: unknown;
}

export interface AppInfo {
  name: string;
  version: string;
  developer: string;
  phone: string;
}

export interface EmailResult {
  status: string;
  message: string;
}

// ── 群监控类型 ──

export interface MonitorLog {
  type: "message_received" | "process_complete";
  chat_id: string;
  sender_id?: string;
  msg_id?: string;
  product_count?: number;
  total?: number;
  matched?: number;
  unmatched?: number;
  products?: { name: string; price: string }[];
  items?: { product_name: string; sku: string; unit_price: string }[];
  _ts: string;
}

export interface MonitorLogsResponse {
  logs: MonitorLog[];
  total: number;
}

export interface MonitorProduct {
  sku: string;
  name: string;
  product_type: string;
  unit_price: string;
}

export interface MonitorProductsResponse {
  products: MonitorProduct[];
  total: number;
  headers: string[];
}

export interface MonitorGroup {
  chat_id: string;
  name: string;
  message_count: number;
  product_count: number;
  last_activity: string;
}

export interface MonitorGroupsResponse {
  groups: MonitorGroup[];
  total_groups: number;
}

export interface MonitorStatus {
  running: boolean;
  stopped: boolean;
  last_heartbeat: string;
}

// ── API Methods ──

export function getStats(): Promise<Stats> {
  return fetchAPI("/api/stats");
}

export function getGroupStats(): Promise<GroupStat[]> {
  return fetchAPI("/api/stats/groups");
}

export function getSenderStats(): Promise<SenderStat[]> {
  return fetchAPI("/api/stats/senders");
}

export function getTasks(): Promise<Task[]> {
  return fetchAPI("/api/tasks");
}

export function getTask(id: string): Promise<Task> {
  return fetchAPI(`/api/tasks/${id}`);
}

export function getRecentLogs(limit = 20): Promise<LogRecord[]> {
  return fetchAPI(`/api/logs/recent?limit=${limit}`);
}

export function getAppLogs(lines = 100): Promise<{ content: string }> {
  return fetchAPI(`/api/logs/app?lines=${lines}`);
}

export function getSettings(): Promise<Settings> {
  return fetchAPI("/api/settings");
}

export function getAppInfo(): Promise<AppInfo> {
  return fetchAPI("/api/info");
}

// ── 群监控 API ──

export function getMonitorLogs(limit = 50): Promise<MonitorLogsResponse> {
  return fetchAPI(`/api/monitor/logs?limit=${limit}`);
}

export function getMonitorProducts(): Promise<MonitorProductsResponse> {
  return fetchAPI("/api/monitor/products");
}

export function getMonitorGroups(): Promise<MonitorGroupsResponse> {
  return fetchAPI("/api/monitor/groups");
}

export function getMonitorStatus(): Promise<MonitorStatus> {
  return fetchAPI("/api/monitor/status");
}
