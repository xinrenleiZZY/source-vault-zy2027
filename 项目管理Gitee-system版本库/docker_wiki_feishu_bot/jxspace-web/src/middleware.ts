import { NextRequest, NextResponse } from "next/server";

import {
  firstAllowedPath,
  hasPermission,
  permissionForApiPath,
  permissionForPath,
  safeInternalPath,
} from "@/lib/permissions";
import {
  clearSessionCookie,
  cookieSecure,
  readSessionCookieValue,
  SESSION_COOKIE,
} from "@/lib/portal-sso";

const PUBLIC_PATHS = new Set(["/login", "/logout/portal", "/forbidden"]);
const PUBLIC_API_PREFIXES = ["/api/auth/"];
const SESSION_ONLY_API_PREFIXES = [
  "/api/modules",
  "/api/catalog",
  "/api/search",
  "/api/stats",
  "/api/health",
  "/api/settings",
  "/api/email",
];
const API_BASE_URL =
  process.env.API_BASE_URL ||
  (process.env.NODE_ENV === "production"
    ? "http://jxspace-api:8000"
    : "http://localhost:7501");

interface PluginAccessRule {
  prefix: string;
  permission: string;
  kind: "api" | "page";
  plugin_id: string;
}

let pluginRulesCache: PluginAccessRule[] = [];
let pluginRulesExpiresAt = 0;
let pluginRulesRequest: Promise<PluginAccessRule[]> | null = null;

export async function middleware(request: NextRequest) {
  const { pathname, search } = request.nextUrl;

  if (PUBLIC_API_PREFIXES.some((prefix) => pathname.startsWith(prefix))) {
    return NextResponse.next();
  }

  if (pathname === "/api/health") {
    return NextResponse.next();
  }

  if (pathname === "/auth-error") {
    return NextResponse.next();
  }

  const session = await readSessionCookieValue(
    request.cookies.get(SESSION_COOKIE)?.value,
  );

  if (pathname === "/") {
    if (!session) return redirectToLogin(request);
    return NextResponse.redirect(
      new URL(firstAllowedPath(session.user.permissions) || "/forbidden", request.url),
    );
  }

  if (pathname === "/login") {
    if (session) {
      return NextResponse.redirect(
        new URL(firstAllowedPath(session.user.permissions) || "/forbidden", request.url),
      );
    }
    return NextResponse.next();
  }

  if (pathname === "/logout/portal") {
    return NextResponse.next();
  }

  if (!session) {
    if (pathname.startsWith("/api/")) {
      const response = NextResponse.json(
        { detail: "未登录或会话已过期" },
        { status: 401 },
      );
      response.headers.append(
        "Set-Cookie",
        clearSessionCookie(cookieSecure(request)),
      );
      return response;
    }
    return redirectToLogin(request);
  }

  if (PUBLIC_PATHS.has(pathname)) {
    return NextResponse.next();
  }

  const isApi = pathname.startsWith("/api/");
  const staticRequired =
    permissionForPath(pathname) || permissionForApiPath(pathname);
  const needsPluginRules =
    pathname.startsWith("/functions/") ||
    (!isApi && !staticRequired) ||
    (isApi &&
      !staticRequired &&
      !SESSION_ONLY_API_PREFIXES.some((prefix) =>
        pathname.startsWith(prefix),
      ));
  const requiredPermissions = needsPluginRules
    ? await permissionsForPath(pathname)
    : [];
  const hasStaticPermission = hasPermission(
    session.user.permissions,
    staticRequired,
  );
  const hasPluginPermissions = requiredPermissions.every((permission) =>
    hasPermission(session.user.permissions, permission),
  );
  const unknownPage = !isApi && !staticRequired && requiredPermissions.length === 0;

  if (!hasStaticPermission || !hasPluginPermissions || unknownPage) {
    if (isApi) {
      return NextResponse.json(
        { detail: "当前用户没有访问该应用接口的权限" },
        { status: 403 },
      );
    }
    const forbidden = new URL("/forbidden", request.url);
    forbidden.searchParams.set("path", pathname);
    return NextResponse.redirect(forbidden);
  }

  const response = NextResponse.next();
  response.headers.set("Cache-Control", "private, no-store");
  return response;
}

async function permissionsForPath(pathname: string): Promise<string[]> {
  const rules = await getPluginAccessRules();
  return [
    ...new Set(
      rules
        .filter(
          (rule) =>
            pathname === rule.prefix ||
            pathname.startsWith(`${rule.prefix}/`),
        )
        .map((rule) => rule.permission),
    ),
  ];
}

async function getPluginAccessRules(): Promise<PluginAccessRule[]> {
  if (Date.now() < pluginRulesExpiresAt) return pluginRulesCache;
  if (pluginRulesRequest) return pluginRulesRequest;

  pluginRulesRequest = fetch(`${API_BASE_URL}/api/plugin-access-map`, {
    cache: "no-store",
    signal: AbortSignal.timeout(2000),
  })
    .then(async (response) => {
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      const payload = (await response.json()) as { rules?: PluginAccessRule[] };
      pluginRulesCache = Array.isArray(payload.rules) ? payload.rules : [];
      pluginRulesExpiresAt = Date.now() + 120_000;
      return pluginRulesCache;
    })
    .catch(() => pluginRulesCache)
    .finally(() => {
      pluginRulesRequest = null;
    });
  return pluginRulesRequest;
}

function redirectToLogin(request: NextRequest): NextResponse {
  const requestedPath =
    request.nextUrl.pathname === "/login"
      ? safeInternalPath(request.nextUrl.searchParams.get("next"))
      : `${request.nextUrl.pathname}${request.nextUrl.search}`;
  const sso = new URL("/api/auth/sso-redirect", request.url);
  sso.searchParams.set("path", requestedPath);
  return NextResponse.redirect(sso);
}

export const config = {
  matcher: [
    "/((?!_next/static|_next/image|favicon.ico|.*\\.(?:svg|png|jpg|jpeg|gif|webp|ico|mp4)$).*)",
  ],
};
