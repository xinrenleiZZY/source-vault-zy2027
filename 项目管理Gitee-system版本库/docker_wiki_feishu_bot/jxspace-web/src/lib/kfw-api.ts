const API_BASE = typeof window !== "undefined"
  ? ""
  : (process.env.API_BASE_URL || "http://localhost:7501");

export interface KfwEnvelope<T> {
  ok: boolean;
  code: string;
  message: string;
  data: T;
  run_id: string;
}

export interface KfwTask {
  task: string;
  title: string;
  description: string;
  date_semantics: string;
  default_cron: string;
  dangerous: boolean;
}

export interface KfwMeta {
  tasks: KfwTask[];
  dry_run: boolean;
  scheduler_enabled: boolean;
}

export interface KfwSchedule {
  task: string;
  enabled: boolean;
  cron: string;
  next_run: string;
}

export interface KfwSchedules {
  enabled: boolean;
  items: KfwSchedule[];
}

export interface KfwLog {
  path: string;
  mtime: string;
  lines: string[];
}

export interface KfwConfigVariable {
  key: string;
  is_secret: boolean;
  line: number;
}

export interface KfwConfig {
  path: string;
  file_name: string;
  content: string;
  revision: string;
  updated_at: string;
  variables: KfwConfigVariable[];
  variable_count: number;
  secret_count: number;
  restart_required: string[];
  backup?: string;
}

export interface KfwRestartResult {
  status: string;
  container: string;
  message: string;
}

export interface KfwRunRequest {
  date?: string;
  refresh_roster?: boolean;
  dry_run?: boolean;
}

async function request<T>(path: string, options?: RequestInit): Promise<KfwEnvelope<T>> {
  const response = await fetch(`${API_BASE}${path}`, {
    ...options,
    cache: "no-store",
    headers: {
      "Content-Type": "application/json",
      ...(options?.headers || {}),
    },
  });
  const payload = await response.json().catch(() => null);
  if (!response.ok) {
    throw new Error(payload?.message || payload?.detail || `HTTP ${response.status}`);
  }
  return payload as KfwEnvelope<T>;
}

async function requestRaw<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, {
    ...options,
    cache: "no-store",
    headers: {
      "Content-Type": "application/json",
      ...(options?.headers || {}),
    },
  });
  const payload = await response.json().catch(() => null);
  if (!response.ok) {
    throw new Error(payload?.message || payload?.detail || `HTTP ${response.status}`);
  }
  return payload as T;
}

export function getKfwMeta(): Promise<KfwEnvelope<KfwMeta>> {
  return request<KfwMeta>("/api/kfw/meta");
}

export function getKfwConfig(): Promise<KfwEnvelope<KfwConfig>> {
  return request<KfwConfig>("/api/kfw/config");
}

export function updateKfwConfig(
  content: string,
  revision: string,
): Promise<KfwEnvelope<KfwConfig>> {
  return request<KfwConfig>("/api/kfw/config", {
    method: "PUT",
    body: JSON.stringify({ content, revision }),
  });
}

export function restartKfwService(): Promise<KfwRestartResult> {
  return requestRaw<KfwRestartResult>("/api/kfw/restart", { method: "POST" });
}

export function runKfwTask(
  task: string,
  body: KfwRunRequest,
  asyncMode = false,
): Promise<KfwEnvelope<Record<string, unknown>>> {
  return request(`/api/kfw/tasks/${task}/run${asyncMode ? "?async=true" : ""}`, {
    method: "POST",
    body: JSON.stringify(body),
  });
}

export function getKfwLog(task: string, lines = 200): Promise<KfwEnvelope<KfwLog>> {
  return request<KfwLog>(`/api/kfw/tasks/${task}/log?lines=${lines}`);
}

export function getKfwSchedules(): Promise<KfwEnvelope<KfwSchedules>> {
  return request<KfwSchedules>("/api/kfw/schedules");
}

export function updateKfwSchedule(
  task: string,
  patch: { cron?: string; enabled?: boolean },
): Promise<KfwEnvelope<KfwSchedule>> {
  return request<KfwSchedule>(`/api/kfw/schedules/${task}`, {
    method: "PUT",
    body: JSON.stringify(patch),
  });
}
