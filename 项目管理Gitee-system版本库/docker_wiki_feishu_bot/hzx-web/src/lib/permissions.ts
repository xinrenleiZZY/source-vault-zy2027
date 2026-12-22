export interface PagePermission {
  code: string;
  prefix: string;
  label: string;
}

export const PAGE_PERMISSIONS: PagePermission[] = [
  { code: "hzx:dashboard:view", prefix: "/dashboard", label: "仪表盘" },
  { code: "hzx:functions:view", prefix: "/functions", label: "应用中心" },
  { code: "hzx:monitor:view", prefix: "/monitor", label: "采购群监控" },
  { code: "hzx:monitor:view", prefix: "/procurement", label: "采购管理" },
  { code: "hzx:product:view", prefix: "/product", label: "产品业务" },
  { code: "hzx:purchase:view", prefix: "/purchase", label: "采购进度" },
  { code: "hzx:development:view", prefix: "/development", label: "开发部" },
  { code: "hzx:operations:view", prefix: "/operations", label: "运营业务" },
  { code: "hzx:operations:view", prefix: "/tasks", label: "任务中心" },
  { code: "hzx:operations:view", prefix: "/it-task-remind", label: "IT 任务提醒" },
  { code: "hzx:hr:view", prefix: "/hr", label: "人事业务" },
  { code: "hzx:hr:view", prefix: "/newbie-track", label: "新人带教" },
  { code: "hzx:logs:view", prefix: "/logs", label: "运行日志" },
  { code: "hzx:settings:view", prefix: "/settings", label: "系统设置" },
  { code: "hzx:about:view", prefix: "/developer", label: "系统信息" },
];

export const ALL_PAGE_ROUTES = [
  "/dashboard",
  "/dashboard/search",
  "/functions",
  "/monitor",
  "/procurement",
  "/product",
  "/purchase",
  "/development",
  "/operations",
  "/tasks",
  "/it-task-remind",
  "/hr",
  "/newbie-track",
  "/logs/files",
  "/settings",
  "/settings/modules",
  "/developer",
];

const API_PERMISSION_PREFIXES: Array<[string, string]> = [
  ["/api/plugin-", "hzx:settings:view"],
  ["/api/system/", "hzx:settings:view"],
];

export function permissionMatches(granted: string, required: string): boolean {
  if (granted === "*" || granted === required) return true;
  if (!granted.endsWith(":*")) return false;
  return required.startsWith(granted.slice(0, -1));
}

export function hasPermission(
  permissions: string[] | undefined,
  required: string | undefined,
): boolean {
  if (!required) return true;
  return (permissions || []).some((granted) => permissionMatches(granted, required));
}

export function permissionForPath(pathname: string): string | undefined {
  const path = normalizePath(pathname);
  const match = PAGE_PERMISSIONS.find(
    (item) => path === item.prefix || path.startsWith(`${item.prefix}/`),
  );
  return match?.code;
}

export function permissionForApiPath(pathname: string): string | undefined {
  if (!pathname.startsWith("/api/")) return undefined;
  return API_PERMISSION_PREFIXES.find(([prefix]) =>
    pathname.startsWith(prefix),
  )?.[1];
}

export function canAccessPath(
  pathname: string,
  permissions: string[] | undefined,
): boolean {
  return hasPermission(permissions, permissionForPath(pathname));
}

export function firstAllowedPath(permissions: string[] | undefined): string | null {
  return (
    ALL_PAGE_ROUTES.find((route) => canAccessPath(route, permissions)) || null
  );
}

export function safeInternalPath(raw: string | null | undefined): string {
  const value = (raw || "/").trim();
  if (!value.startsWith("/") || value.startsWith("//") || value.includes("\\")) {
    return "/";
  }
  return value;
}

function normalizePath(pathname: string): string {
  if (!pathname || pathname === "/") return "/dashboard";
  const withoutQuery = pathname.split(/[?#]/, 1)[0];
  return withoutQuery.length > 1
    ? withoutQuery.replace(/\/+$/, "")
    : withoutQuery;
}
