/**
 * 浏览器侧认证跳转工具。所有回跳路径都限制为当前站点内路径。
 */

let redirecting = false;

export function currentInternalPath(): string {
  if (typeof window === "undefined") return "/dashboard";
  return `${window.location.pathname}${window.location.search}`;
}

export function portalLoginUrl(path = currentInternalPath()): string {
  return `/api/auth/sso-redirect?path=${encodeURIComponent(path)}`;
}

export function redirectToPortalLogin(path = currentInternalPath()): void {
  if (typeof window === "undefined" || redirecting) return;
  redirecting = true;
  window.location.assign(portalLoginUrl(path));
}

const PAGE_PERMISSION_BY_ROUTE: Record<string, string> = {
  "/dashboard": "page.dashboard",
  "/board": "page.board",
  "/products": "page.products",
  "/product-costs": "page.product_costs",
  "/advance-add": "page.advance_add",
  "/advance-add/manage": "page.advance_add_manage",
  "/asin-list": "page.asin_list",
  "/operators": "page.operators",
  "/lifecycle": "page.lifecycle",
  "/category-leadtimes": "page.category_leadtimes",
  "/semantic-classifications": "page.semantic_classifications",
  "/category-semantics": "page.category_semantics",
  "/calculation": "page.calculation",
  "/inventory": "page.inventory",
  "/analysis": "page.analysis",
  "/daily-report": "page.daily_report",
  "/festival-calendar": "page.festival_calendar",
  "/time-axis": "page.time_axis",
  "/task-hall": "page.task_hall",
  "/plans": "page.plan_hall",
  "/export-center": "page.export_center",
  "/sync-data": "page.sync_data",
  "/sync-logs": "page.sync_logs",
  "/data-source": "page.data_source",
  "/parameters": "page.parameters",
  "/permissions": "page.permissions",
  "/audit": "page.audit",
  "/settings": "page.settings",
  "/docs": "page.docs",
  "/developer": "page.developer",
};

export function pagePermissionFor(pathname: string): string | null {
  const direct = PAGE_PERMISSION_BY_ROUTE[pathname];
  if (direct) return direct;
  if (pathname.startsWith("/products/")) return "page.products";
  if (pathname.startsWith("/calculation/")) return "page.calculation";
  if (pathname.startsWith("/advance-add/")) return "page.advance_add_manage";
  if (pathname.startsWith("/plans/")) return "page.plan_hall";
  return null;
}
