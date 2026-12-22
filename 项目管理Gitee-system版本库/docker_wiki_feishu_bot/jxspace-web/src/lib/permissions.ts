export interface PagePermission {
  code: string;
  prefix: string;
  label: string;
}

export const PAGE_PERMISSIONS: PagePermission[] = [
  { code: "jxspace:dashboard:view", prefix: "/dashboard", label: "仪表盘" },
  { code: "jxspace:functions:view", prefix: "/functions", label: "应用中心" },
  { code: "jxspace:monitor:view", prefix: "/monitor", label: "采购群监控" },
  { code: "jxspace:monitor:view", prefix: "/procurement", label: "采购管理" },
  { code: "jxspace:product:view", prefix: "/product", label: "产品业务" },
  { code: "jxspace:purchase:view", prefix: "/purchase", label: "采购进度" },
  { code: "jxspace:development:view", prefix: "/development", label: "开发部" },
  { code: "jxspace:operations:view", prefix: "/operations", label: "运营业务" },
  { code: "jxspace:operations:view", prefix: "/tasks", label: "任务中心" },
  { code: "jxspace:operations:view", prefix: "/it-task-remind", label: "IT 任务提醒" },
  { code: "jxspace:hr:view", prefix: "/hr", label: "人事业务" },
  { code: "jxspace:hr:view", prefix: "/newbie-track", label: "新人带教" },
  { code: "jxspace:logs:view", prefix: "/logs", label: "系统与监控日志" },
  { code: "jxspace:settings:view", prefix: "/settings", label: "系统设置" },
  { code: "jxspace:about:view", prefix: "/developer", label: "系统信息" },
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
  ["/api/purchase", "jxspace:purchase:view"],
  ["/api/monitor", "jxspace:monitor:view"],
  ["/api/product", "jxspace:product:view"],
  ["/api/kfw", "jxspace:development:view"],
  ["/api/logs", "jxspace:logs:view"],
  ["/api/plugin-", "jxspace:settings:view"],
  ["/api/system/", "jxspace:settings:view"],
];

export function permissionMatches(granted: string, required: string): boolean {
  if (granted === "*") return true;
  for (const candidate of [granted, legacyPermissionAlias(granted)]) {
    for (const target of [required, legacyPermissionAlias(required)]) {
      if (candidate === target) return true;
      if (
        candidate.endsWith(":*") &&
        target.startsWith(candidate.slice(0, -1))
      ) {
        return true;
      }
    }
  }
  return false;
}

function legacyPermissionAlias(permission: string): string {
  if (permission.startsWith("jxspace:")) {
    return permission.replace(/^jxspace:/, "hzx:");
  }
  if (permission.startsWith("hzx:")) {
    return permission.replace(/^hzx:/, "jxspace:");
  }
  return permission;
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
