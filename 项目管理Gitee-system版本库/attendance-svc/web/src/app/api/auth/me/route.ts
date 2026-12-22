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
    return NextResponse.json(userPayload(user, portalHomeUrl), {
      headers: { "cache-control": "no-store" },
    });
  } catch (exc) {
    const status = exc instanceof PortalAuthError ? exc.status : 401;
    const response = NextResponse.json(
      { detail: exc instanceof Error ? exc.message : "门户身份校验失败" },
      { status },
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
}
