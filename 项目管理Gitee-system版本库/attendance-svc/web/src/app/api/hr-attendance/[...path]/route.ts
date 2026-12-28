import { NextRequest, NextResponse } from "next/server";
import {
  PORTAL_COOKIE,
  PortalAuthError,
  devUser,
  loadPortalUser,
} from "@/lib/portal-auth";
import { isCrossSiteRequest } from "@/lib/request-security";

const apiUrl = (
  process.env.ATTENDANCE_API_URL || "http://attendance-api:8000"
).replace(/\/$/, "");
const secureCookie =
  (process.env.APP_COOKIE_SECURE || "false").toLowerCase() === "true";

function authFailure(status: number, detail: string) {
  const response = NextResponse.json({ detail }, { status });
  response.headers.set("Cache-Control", "no-store");
  return response;
}

async function proxy(request: NextRequest, context: { params: Promise<{ path: string[] }> }) {
  if (isCrossSiteRequest(request)) {
    return NextResponse.json(
      { detail: "拒绝跨站写请求" },
      { status: 403 },
    );
  }
  const { path } = await context.params;
  const endpoint = path.join("/");
  const target = new URL(`/api/hr-attendance/${endpoint}`, apiUrl);
  const serviceToken = process.env.ATTENDANCE_SERVICE_TOKEN?.trim();
  if (!serviceToken) {
    return NextResponse.json(
      { detail: "考勤服务鉴权未配置，拒绝转发请求" },
      { status: 503 },
    );
  }
  request.nextUrl.searchParams.forEach((value, key) =>
    target.searchParams.append(key, value),
  );
  const employeeLookupByToken =
    request.method === "GET" &&
    /^companies\/[^/]+\/employees\/[^/]+$/.test(endpoint) &&
    Boolean(request.nextUrl.searchParams.get("token")?.trim());

  const headers: Record<string, string> = {
    "x-request-id":
      request.headers.get("x-request-id") || `web-${crypto.randomUUID()}`,
  };
  const forwardedFor = request.headers.get("x-forwarded-for");
  const realIp =
    request.headers.get("x-real-ip") ||
    request.headers.get("x-client-ip");
  if (forwardedFor) headers["x-forwarded-for"] = forwardedFor;
  if (realIp) headers["x-real-ip"] = realIp;
  const userAgent = request.headers.get("user-agent");
  if (userAgent) headers["user-agent"] = userAgent;
  let refreshedPortalToken: string | null = null;
  let refreshedPortalExpiresAt: number | null = null;
  if (endpoint !== "health" && !employeeLookupByToken) {
    const token = request.cookies.get(PORTAL_COOKIE)?.value;
    let user;
    try {
      user = token ? await loadPortalUser(token) : devUser();
    } catch (exc) {
      return authFailure(
        exc instanceof PortalAuthError ? exc.status : 401,
        exc instanceof Error ? exc.message : "未登录或登录已过期",
      );
    }
    if (!user) {
      return authFailure(401, "未登录或登录已过期");
    }
    if (user.portalToken && user.portalToken !== token) {
      refreshedPortalToken = user.portalToken;
      refreshedPortalExpiresAt = user.tokenExpiresAt || null;
    }
    headers["x-portal-uid"] = user.uid;
    headers["x-portal-tenant-id"] = user.tenantId;
    headers["x-portal-name"] = encodeURIComponent(user.displayName);
    headers["x-portal-permissions"] = user.permissions.join(",");
    headers["x-allowed-company-ids"] = user.companyIds.join(",");
    headers["x-allowed-department-ids"] = "";
    headers["x-portal-include-self"] = "false";
  }
  headers.authorization = `Bearer ${serviceToken}`;
  const contentType = request.headers.get("content-type");
  if (contentType) headers["content-type"] = contentType;

  const hasBody = !["GET", "HEAD"].includes(request.method);
  let upstream: Response;
  try {
    upstream = await fetch(target, {
      method: request.method,
      headers,
      body: hasBody ? await request.arrayBuffer() : undefined,
      cache: "no-store",
      redirect: "manual",
    });
  } catch {
    return NextResponse.json(
      { detail: "考勤服务暂时不可用，请稍后重试。" },
      { status: 503, headers: { "Cache-Control": "no-store" } },
    );
  }
  const responseHeaders = new Headers();
  for (const name of ["content-type", "content-disposition"]) {
    const value = upstream.headers.get(name);
    if (value) responseHeaders.set(name, value);
  }
  const response = new NextResponse(await upstream.arrayBuffer(), {
    status: upstream.status,
    headers: responseHeaders,
  });
  if (refreshedPortalToken) {
    const expiresAt =
      refreshedPortalExpiresAt || Math.floor(Date.now() / 1000) + 60;
    response.cookies.set(PORTAL_COOKIE, refreshedPortalToken, {
      httpOnly: true,
      sameSite: "lax",
      secure: secureCookie,
      path: "/",
      maxAge: Math.max(1, Math.floor(expiresAt - Date.now() / 1000)),
      expires: new Date(expiresAt * 1000),
    });
  }
  return response;
}

export {
  proxy as GET,
  proxy as POST,
  proxy as PUT,
  proxy as PATCH,
  proxy as DELETE,
};
