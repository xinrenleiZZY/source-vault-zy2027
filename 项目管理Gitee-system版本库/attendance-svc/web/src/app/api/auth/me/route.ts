import { NextRequest, NextResponse } from "next/server";
import {
  PORTAL_COOKIE,
  PortalAuthError,
  devUser,
  loadPortalUser,
} from "@/lib/portal-auth";

const secureCookie =
  (process.env.APP_COOKIE_SECURE || "false").toLowerCase() === "true";

function userPayload(
  user: NonNullable<ReturnType<typeof devUser>> | Awaited<ReturnType<typeof loadPortalUser>>,
  portalHomeUrl: string,
) {
  return {
    uid: user.uid,
    username: user.username,
    roles: user.roles,
    tenant_id: user.tenantId,
    display_name: user.displayName,
    avatar_url: user.avatarUrl || null,
    permissions: user.permissions,
    company_ids: user.companyIds,
    data_scope: user.dataScope,
    dev_mode: Boolean(user.devMode),
    portal_home_url: portalHomeUrl,
    expires_at: user.tokenExpiresAt || null,
    session_id: user.sessionId || null,
    permission_version: user.permissionVersion ?? null,
    must_change_password: Boolean(user.mustChangePassword),
  };
}

export async function GET(request: NextRequest) {
  const local = devUser();
  const portalHomeUrl =
    process.env.PORTAL_WEB_URL || "http://192.168.40.194:6690";
  const token = request.cookies.get(PORTAL_COOKIE)?.value;
  if (!token && local) {
    return NextResponse.json(userPayload(local, portalHomeUrl), {
      headers: { "cache-control": "no-store" },
    });
  }
  if (!token) {
    const response = NextResponse.json(
      { detail: "未登录或登录已过期" },
      { status: 401 },
    );
    response.cookies.set(PORTAL_COOKIE, "", {
      httpOnly: true,
      sameSite: "lax",
      secure: secureCookie,
      path: "/",
      maxAge: 0,
    });
    return response;
  }
  try {
    const user = await loadPortalUser(token);
    const response = NextResponse.json(userPayload(user, portalHomeUrl), {
      headers: { "cache-control": "no-store" },
    });
    if (user.portalToken && user.portalToken !== token) {
      const expiresAt = user.tokenExpiresAt || Math.floor(Date.now() / 1000) + 60;
      response.cookies.set(PORTAL_COOKIE, user.portalToken, {
        httpOnly: true,
        sameSite: "lax",
        secure: secureCookie,
        path: "/",
        maxAge: Math.max(1, Math.floor(expiresAt - Date.now() / 1000)),
        expires: new Date(expiresAt * 1000),
      });
    }
    return response;
  } catch (exc) {
    const status = exc instanceof PortalAuthError ? exc.status : 401;
    const response = NextResponse.json(
      { detail: exc instanceof Error ? exc.message : "门户身份校验失败" },
      { status },
    );
    if (status !== 403) {
      response.cookies.set(PORTAL_COOKIE, "", {
        httpOnly: true,
        sameSite: "lax",
        secure: secureCookie,
        path: "/",
        maxAge: 0,
      });
    }
    return response;
  }
}
