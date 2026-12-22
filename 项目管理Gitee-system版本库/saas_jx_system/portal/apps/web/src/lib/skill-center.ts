import { api } from "@/lib/api";

export interface SkillCenterSummary {
  runs_24h?: number;
  success_24h?: number;
  failed_24h?: number;
  success_rate_24h?: number;
  running?: number;
  queued?: number;
  skill_count?: number;
  enabled_skill_count?: number;
}

export interface SkillDailyTrend {
  date: string;
  total: number;
  success: number;
  failed: number;
  other: number;
}

export interface SkillStatusCount {
  status: string;
  count: number;
}

export interface ActiveSkill {
  instance_id?: number;
  skill_id?: number;
  instance_name?: string;
  skill_name?: string;
  department_name?: string | null;
  endpoint_name?: string | null;
  runs_7d?: number;
  runs_24h?: number;
  success_7d?: number;
  failed_7d?: number;
  last_status?: string;
  last_run_at?: string | null;
  last_run_id?: number | null;
}

export interface SkillCenterDashboard {
  summary?: SkillCenterSummary;
  daily_trend?: SkillDailyTrend[];
  status_distribution?: SkillStatusCount[];
  top_skills?: ActiveSkill[];
}

export interface SkillCenterRunProfile {
  id: string | number;
  name: string;
  is_default?: boolean;
  input_defaults?: Record<string, unknown>;
  [key: string]: unknown;
}

export interface SkillCenterDepartment {
  id: number;
  department_name?: string;
  name?: string;
  department_code?: string;
  description?: string | null;
  enabled?: boolean;
  endpoint_count?: number;
  online_count?: number;
  skill_count?: number;
  enabled_skill_count?: number;
  [key: string]: unknown;
}

export interface SkillCenterSkill {
  id: number;
  instance_id?: number;
  skill_id?: number;
  instance_name: string;
  instance_code?: string;
  skill_code?: string;
  skill_name?: string;
  description?: string | null;
  developer_name?: string | null;
  developer_username?: string | null;
  department_id?: number | null;
  department_name?: string | null;
  endpoint_id?: string | null;
  endpoint_name?: string | null;
  version_code?: string | null;
  enabled?: boolean;
  platforms?: string[];
  capability_tags?: string[];
  last_status?: string | null;
  last_run_at?: string | null;
  last_run_id?: number | null;
  run_profiles?: SkillCenterRunProfile[];
  [key: string]: unknown;
}

export interface SkillCenterTrigger {
  source?: string;
  action?: string;
  operator?: string;
  hostname?: string;
  local_ip?: string;
  captured_at?: string;
  upstream?: {
    queue_trigger?: {
      operator?: string;
      source?: string;
      action?: string;
      local_ip?: string;
    };
  };
  [key: string]: unknown;
}

export interface SkillCenterRun {
  id: number;
  run_no: string;
  skill_name?: string;
  endpoint_name?: string | null;
  department_name?: string | null;
  status: string;
  code?: string | null;
  exit_code?: number | null;
  duration_ms?: number | null;
  created_at?: string | null;
  started_at?: string | null;
  finished_at?: string | null;
  input_params?: Record<string, unknown>;
  trigger_type?: number;
  trigger_local_ip?: string;
  trigger_snapshot?: SkillCenterTrigger;
  retry_attempt?: number;
  retry_of_run_id?: number | null;
  [key: string]: unknown;
}

export interface SkillCenterChange {
  id: number;
  entity_type: string;
  entity_id: string | number;
  entity_name: string;
  change_type: string;
  changed_fields: string[];
  changed_by_name?: string | null;
  change_by_userid?: string | null;
  change_source?: string | null;
  changed_at: string;
  before_data?: Record<string, unknown>;
  after_data?: Record<string, unknown>;
  [key: string]: unknown;
}

export interface RunPage {
  runs: SkillCenterRun[];
  total: number;
}

export interface ChangePage {
  changes: SkillCenterChange[];
  total: number;
}

export interface LaunchResponse {
  run?: SkillCenterRun;
  run_id?: number;
  run_no?: string;
  status?: string;
  [key: string]: unknown;
}

function asArray<T>(value: unknown): T[] {
  return Array.isArray(value) ? (value as T[]) : [];
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return value != null && typeof value === "object" && !Array.isArray(value);
}

function instanceId(skill: SkillCenterSkill): number {
  return Number(skill.instance_id ?? skill.skill_id ?? skill.id);
}

function profileId(profile: SkillCenterRunProfile): string {
  return String(profile.id);
}

function makeIdempotencyKey(): string {
  if (typeof crypto !== "undefined" && "randomUUID" in crypto) {
    return crypto.randomUUID();
  }
  return `portal-${Date.now()}-${Math.random().toString(36).slice(2)}`;
}

export const SKILL_RUN_STATUS: Record<
  string,
  { label: string; color: string; className: string }
> = {
  queued: { label: "排队中", color: "#f59e0b", className: "warn" },
  running: { label: "运行中", color: "#3b82f6", className: "primary" },
  success: { label: "成功", color: "#10b981", className: "success" },
  failed: { label: "失败", color: "#f43f5e", className: "danger" },
  lost: { label: "失联", color: "#e11d48", className: "danger" },
  timeout: { label: "超时", color: "#f97316", className: "warn" },
  cancelled: { label: "已取消", color: "#94a3b8", className: "" },
  never: { label: "未运行", color: "#cbd5e1", className: "" },
};

export function runStatus(status?: string | null) {
  return SKILL_RUN_STATUS[status || "never"] || {
    label: status || "未知",
    color: "#94a3b8",
    className: "",
  };
}

export function formatDuration(durationMs?: number | null): string {
  if (durationMs == null) return "—";
  if (durationMs < 1000) return `${durationMs} ms`;
  if (durationMs < 60_000) return `${(durationMs / 1000).toFixed(1)} 秒`;
  return `${Math.floor(durationMs / 60_000)} 分 ${Math.round(
    (durationMs % 60_000) / 1000
  )} 秒`;
}

export function triggerSource(run: SkillCenterRun): string {
  const snapshot = run.trigger_snapshot || {};
  const upstream = snapshot.upstream?.queue_trigger || {};
  const localIp = String(
    snapshot.local_ip || upstream.local_ip || run.trigger_local_ip || ""
  ).trim();
  if (localIp) return localIp;
  const source = String(snapshot.source || upstream.source || "").trim();
  const action = String(snapshot.action || upstream.action || "").trim();
  const operator = String(upstream.operator || snapshot.operator || "").trim();

  if (
    action === "manual-run" ||
    action === "rerun" ||
    source === "page" ||
    source === "skills-v2-page"
  ) {
    return operator ? `管理页面-${operator}` : "管理页面";
  }
  const labels: Record<string, string> = {
    feishu: "飞书",
    chat: "飞书",
    group_chat: "飞书",
    scheduler: "定时任务",
    scheduled_task: "定时任务",
    task_scheduler: "定时任务",
    manual_terminal: "直接终端",
    api: "外部 API",
    python_hook: "Python 运行",
    skill_queue: "页面队列",
  };
  if (labels[source]) return labels[source];
  return ["飞书", "管理页面/API", "定时任务"][run.trigger_type ?? -1] || "未知来源";
}

export function triggerOperator(run: SkillCenterRun): string {
  const snapshot = run.trigger_snapshot || {};
  const upstream = snapshot.upstream?.queue_trigger || {};
  return String(upstream.operator || snapshot.operator || "").trim() || "—";
}

export function profileDisplay(run: SkillCenterRun): {
  id: string;
  name: string;
} {
  const input = run.input_params || {};
  const scheme =
    input._scheme && typeof input._scheme === "object"
      ? (input._scheme as Record<string, unknown>)
      : {};
  const snapshotProfile =
    run.trigger_snapshot && typeof run.trigger_snapshot.run_profile === "object"
      ? (run.trigger_snapshot.run_profile as Record<string, unknown>)
      : {};
  const id = String(scheme.id || snapshotProfile.id || "");
  const name = String(scheme.name || snapshotProfile.name || "");
  return {
    id,
    name: id === "profile_default" || name === "默认方案" ? "" : name,
  };
}

export function skillDeveloper(skill: SkillCenterSkill): {
  name: string;
  username: string;
  label: string;
} {
  const name = String(skill.developer_name || "").trim();
  const username = String(skill.developer_username || "").trim();
  return {
    name,
    username,
    label:
      name && username && name !== username
        ? `${name} · ${username}`
        : name || username || "—",
  };
}

export function changeTypeLabel(value?: string | null): string {
  const labels: Record<string, string> = {
    create: "新增",
    update: "修改",
    delete: "删除",
    config_update: "配置修改",
    version_publish: "发布版本",
  };
  return labels[value || ""] || value || "—";
}

export function entityTypeLabel(value?: string | null): string {
  const labels: Record<string, string> = {
    skill: "Skill",
    skill_config: "Skill 配置",
    endpoint: "终端",
    department: "部门",
    run_profile: "参数方案",
    retry_config: "重试与通知",
    retry_send_config: "旧版重试配置",
    offline_package: "Skill 离线包",
    offline_package_install: "Skill 离线包安装记录",
  };
  return labels[value || ""] || value || "—";
}

export function stringifyValue(value: unknown): string {
  if (value == null) return "—";
  if (typeof value === "string") return value;
  if (typeof value === "object") return JSON.stringify(value, null, 2);
  return String(value);
}

export const skillCenterApi = {
  async dashboard(): Promise<SkillCenterDashboard> {
    return api.get<SkillCenterDashboard>("/api/v2/skill-center/dashboard");
  },

  async skills(): Promise<SkillCenterSkill[]> {
    const result = await api.get<
      SkillCenterSkill[] | { skills?: SkillCenterSkill[]; items?: SkillCenterSkill[] }
    >("/api/v2/skill-center/skills");
    if (Array.isArray(result)) return result;
    return result.skills || result.items || [];
  },

  async departments(): Promise<SkillCenterDepartment[]> {
    const result = await api.get<
      | SkillCenterDepartment[]
      | {
          departments?: SkillCenterDepartment[];
          items?: SkillCenterDepartment[];
        }
    >("/api/v2/skill-center/departments");
    if (Array.isArray(result)) return result;
    return result.departments || result.items || [];
  },

  async profiles(skill: SkillCenterSkill): Promise<SkillCenterRunProfile[]> {
    const result = await api.get<
      SkillCenterRunProfile[] | { profiles?: SkillCenterRunProfile[] }
    >(`/api/v2/skill-center/skills/${instanceId(skill)}/run-profiles`);
    if (Array.isArray(result)) return result;
    return result.profiles || [];
  },

  async launch(
    skill: SkillCenterSkill,
    profile: SkillCenterRunProfile
  ): Promise<LaunchResponse> {
    return api.post<LaunchResponse>(
      `/api/v2/skill-center/skills/${instanceId(skill)}/runs`,
      {
        profile_id: profileId(profile),
      },
      {
        headers: {
          "Idempotency-Key": makeIdempotencyKey(),
        },
      }
    );
  },

  async runs(params: URLSearchParams): Promise<RunPage> {
    const result = await api.get<unknown>(
      `/api/v2/skill-center/runs?${params.toString()}`
    );
    if (isRecord(result) && Array.isArray(result.runs)) {
      return {
        runs: result.runs as SkillCenterRun[],
        total: Number(result.total) || 0,
      };
    }
    const wrapped = isRecord(result) && isRecord(result.data) ? result.data : {};
    return {
      runs: asArray<SkillCenterRun>(wrapped.runs),
      total: Number(wrapped.total) || 0,
    };
  },

  async run(runId: number): Promise<SkillCenterRun> {
    const result = await api.get<unknown>(
      `/api/v2/skill-center/runs/${runId}`
    );
    if (isRecord(result) && isRecord(result.run)) {
      return result.run as unknown as SkillCenterRun;
    }
    if (
      isRecord(result) &&
      isRecord(result.data) &&
      isRecord(result.data.run)
    ) {
      return result.data.run as unknown as SkillCenterRun;
    }
    return result as SkillCenterRun;
  },

  async changes(params: URLSearchParams): Promise<ChangePage> {
    const result = await api.get<unknown>(
      `/api/v2/skill-center/change-history?${params.toString()}`
    );
    if (isRecord(result) && Array.isArray(result.changes)) {
      return {
        changes: result.changes as SkillCenterChange[],
        total: Number(result.total) || 0,
      };
    }
    const wrapped = isRecord(result) && isRecord(result.data) ? result.data : {};
    return {
      changes: asArray<SkillCenterChange>(wrapped.changes),
      total: Number(wrapped.total) || 0,
    };
  },
};
