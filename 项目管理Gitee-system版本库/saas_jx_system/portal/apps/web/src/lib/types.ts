/**
 * 全局 TypeScript 类型定义（前端）。
 * 与后端 Pydantic schema 保持字段一一对应。
 */

// ---------- 用户 / 角色 / 应用 ----------

export interface Role {
  id: number;
  name: string;
  role_code: string;
  description?: string | null;
  is_system: boolean;
  created_at?: string;
}

export interface User {
  id: number;
  uid?: number;
  username: string;
  display_name?: string | null;
  email?: string | null;
  enabled: boolean;
  created_at: string;
  updated_at: string;
  roles?: Role[];
  user_type?: "person" | "system" | "api" | string;
  membership_type?: "guest" | "employee" | "supplier" | "service" | string | null;
}

export interface AppInfo {
  id: number;
  tenant_id: number;
  owner_tenant_id?: number;
  owner_tenant_name?: string | null;
  access_scope?: "owned" | "shared";
  app_code?: string | null;
  name: string;
  url: string;
  icon: string;
  description?: string | null;
  category?: string | null;
  health_check_url?: string | null;
  health_check_enabled?: boolean;
  health_status?: "healthy" | "degraded" | "down" | "unknown" | "disabled" | string;
  health_latency_ms?: number | null;
  health_http_status?: number | null;
  health_checked_at?: string | null;
  health_error?: string | null;
  last_accessed_at?: string | null;
  open_mode: "new_tab" | "self" | string;
  sort_order: number;
  enabled: boolean;
  created_at: string;
  updated_at: string;
  roles?: Role[];
  iam_role_ids?: number[];
  legacy_role_ids?: number[];
}

export interface VMInfo {
  id: number;
  tenant_id: number;
  tenant_name?: string | null;
  owner_tenant_id?: number;
  owner_tenant_name?: string | null;
  access_scope?: "owned" | "shared";
  name: string;
  ip: string;
  port: number;
  username?: string | null;
  password_configured?: boolean;
  description?: string | null;
  sort_order?: number;
  enabled?: boolean;
  created_at?: string;
  updated_at?: string;
  roles?: Role[];
  iam_role_ids?: number[];
  legacy_role_ids?: number[];
  is_favorite?: boolean;
  total_connections?: number;
  today_connections?: number;
  is_in_use?: boolean;
  current_user_id?: number | null;
  current_user_name?: string | null;
  current_user_ip?: string | null;
  current_session_id?: number | null;
  connected_at?: string | null;
  active_owned_by_me?: boolean;
  is_pending?: boolean;
  pending_session_id?: number | null;
  pending_user_name?: string | null;
  pending_since?: string | null;
  pending_owned_by_me?: boolean;
}

export interface ResourceShareInfo {
  id: number;
  resource_type: "app" | "vm";
  resource_id: number;
  resource_name: string;
  owner_tenant_id: number;
  owner_tenant_name: string;
  target_tenant_id: number;
  target_tenant_name: string;
  status:
    | "pending"
    | "active"
    | "rejected"
    | "revoked_by_owner"
    | "revoked_by_target"
    | "expired";
  requested_by?: number | null;
  responded_by?: number | null;
  responded_at?: string | null;
  expires_at?: string | null;
  created_at: string;
  updated_at: string;
  local_role_ids: number[];
}

export interface FavoriteIds {
  app_ids: number[];
  vm_ids: number[];
}

export interface DashboardStats {
  today_visitors: number;
  online_users: number;
  active_vms: number;
  today_page_views: number;
  today_app_accesses: number;
  app_ranking: Array<{
    app_id: number;
    name: string;
    icon: string;
    count: number;
  }>;
  hourly: Array<{ hour: string; count: number }>;
  trend: Array<{ date: string; visitors: number; accesses: number }>;
  timezone: string;
  generated_at: string;
}

export interface PortalDashboardResponse {
  favorites: FavoriteIds;
  vms: VMInfo[];
  stats: DashboardStats;
}

export interface VisitorRecord {
  id: number;
  user_id?: number | null;
  username?: string | null;
  display_name?: string | null;
  ip: string;
  path: string;
  user_agent?: string | null;
  event_type: "page" | "app";
  app_id?: number | null;
  app_name?: string | null;
  created_at: string;
  visit_count: number;
}

export interface VisitorResponse {
  day: string;
  timezone: string;
  deduplicate: boolean;
  summary: {
    distinct_ips: number;
    visits: number;
    app_accesses: number;
    online_users: number;
  };
  items: VisitorRecord[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface VMConnectionStart {
  session_id: number;
  session_token: string;
  connected_at: string;
  heartbeat_timeout_seconds: number;
  pending_timeout_seconds: number;
  pending: boolean;
}

export interface FeishuBindingStatus {
  configured: boolean;
  oauth_enabled: boolean;
  setup_ready: boolean;
  tenant_allowed: boolean;
  app_name: string;
  app_id_masked?: string | null;
  bound: boolean;
  feishu_name?: string | null;
  open_id_masked?: string | null;
  redirect_uri: string;
  scheme: string;
}

export interface EmployeeBindingSummary {
  real_name: string;
  department_name?: string | null;
  job_title?: string | null;
}

export interface EmployeeBindingStatus {
  configured: boolean;
  supported: boolean;
  bound: boolean;
  company_id?: string | null;
  employee?: EmployeeBindingSummary | null;
  bound_at?: string | null;
}

export interface EmployeeInformationDetails {
  employee: EmployeeBindingSummary;
  details: Record<string, string | number | boolean | null>;
  bound_at?: string | null;
}

// ---------- 认证 ----------

export interface LoginRequest {
  username: string;
  password: string;
}

export interface LoginUserInfo {
  id: number;
  uid?: number;
  legacy_user_id?: number | null;
  username: string;
  display_name?: string | null;
  email?: string | null;
  avatar_url?: string | null;
  roles: string[]; // 字符串角色名：["admin"] / ["viewer"]
}

export interface LoginResponse {
  access_token: string;
  token_type: "bearer" | string;
  expires_in: number;
  user: LoginUserInfo;
  sso_code?: string | null;
  password_needs_update?: boolean;
  requires_tenant_selection?: boolean;
  tenant_ticket?: string | null;
  tenants?: Array<{
    tenant_id: number;
    tenant_code: string;
    tenant_name?: string;
    tenant_short_name?: string | null;
    is_default?: boolean;
  }>;
}

export interface MeResponse {
  id: number;
  username: string;
  display_name?: string | null;
  email?: string | null;
  avatar_url?: string | null;
  roles: string[];
  permissions?: string[];
  tenant_id?: number | null;
  tenant_code?: string | null;
  membership_type?: string | null;
  must_change_password?: boolean;
}

export interface TenantMembership {
  tenant_id: number;
  tenant_code: string;
  tenant_name: string;
  membership_type: string;
  is_default: boolean;
  is_current: boolean;
  status: string;
}

export interface ChangePasswordRequest {
  old_password: string;
  new_password: string;
}

// ---------- 通知 ----------

export type NotificationType = "info" | "success" | "warning" | "error";

export interface PortalNotification {
  id: string;
  type: NotificationType;
  title: string;
  description?: string | null;
  href?: string | null;
  createdAt: number;
  read: boolean;
  acknowledged: boolean;
}

export interface WorkbenchTodo {
  key: string;
  kind: string;
  tag: string;
  title: string;
  summary: string;
  status: string;
  requested_at?: string | null;
  href: string;
  action_required: boolean;
}

export interface WorkbenchRecentAccess {
  key: string;
  kind: "app" | "page";
  name: string;
  icon: string;
  href: string;
  open_mode: "new_tab" | "self" | "embedded" | string;
  app_id?: number | null;
  last_accessed_at: string;
}

export interface PortalWorkbenchResponse {
  stats: {
    todos: number;
    unread_announcements: number;
    common_apps: number;
    recent_accesses: number;
  };
  announcements: PortalNotification[];
  common_apps: AppInfo[];
  todos: WorkbenchTodo[];
  recent_accesses: WorkbenchRecentAccess[];
}

export interface PortalSecurityNotice {
  code: string;
  severity: "info" | "warning" | "error";
  title: string;
  message: string;
  actionText?: string | null;
  actionHref?: string | null;
  dismissible: boolean;
  repeatRule: "always" | "once_per_login";
  repeatKey?: string | null;
}

// ---------- 分页 ----------

export interface Paginated<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

// ---------- 通用 ----------

export interface ApiError {
  detail: string;
  status?: number;
}

export interface IdName {
  id: number;
  name: string;
}

export type AdminRoute =
  | "/permissions/users"
  | "/permissions/roles"
  | "/app-center/manage-apps";

// ---------- 日期格式化（固定门户时区，SSR-safe） ----------
export const PORTAL_TIME_ZONE = "Asia/Shanghai";

export function formatDateTime(
  input: string | Date | null | undefined,
  options: { seconds?: boolean } = {}
): string {
  if (!input) return "—";
  const d = typeof input === "string" ? new Date(input) : input;
  if (isNaN(d.getTime())) return "—";
  const parts = new Intl.DateTimeFormat("en-GB", {
    timeZone: PORTAL_TIME_ZONE,
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    second: options.seconds ? "2-digit" : undefined,
    hourCycle: "h23",
  }).formatToParts(d);
  const get = (type: Intl.DateTimeFormatPartTypes) =>
    parts.find((part) => part.type === type)?.value || "00";
  const time = `${get("hour")}:${get("minute")}${options.seconds ? `:${get("second")}` : ""}`;
  return `${get("year")}-${get("month")}-${get("day")} ${time}`;
}

export function getPortalHour(date: Date = new Date()): number {
  const hour = new Intl.DateTimeFormat("en-GB", {
    timeZone: PORTAL_TIME_ZONE,
    hour: "2-digit",
    hourCycle: "h23",
  }).format(date);
  return Number(hour);
}
