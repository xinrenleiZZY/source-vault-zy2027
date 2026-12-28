import { NextRequest, NextResponse } from "next/server";
import {
  PORTAL_COOKIE,
  PortalAuthError,
  loadPortalUser,
  renewPortalToken,
  resolvePortalToken,
  verifyPortalToken,
} from "@/lib/portal-auth";
import { isCrossSiteRequest } from "@/lib/request-security";

const secureCookie =
  (process.env.APP_COOKIE_SECURE || "false").toLowerCase() === "true";

export async function POST(request: NextRequest) {
  if (isCrossSiteRequest(request)) {
    return NextResponse.json(
      { detail: "拒绝跨站登录续期请求" },
      { status: 403 },
    );
  }
  const token = request.cookies.get(PORTAL_COOKIE)?.value;
  if (!token) {
    return NextResponse.json(
      { detail: "未登录或登录已过期" },
      { status: 401 },
    );
  }
  try {
    const resolved = await resolvePortalToken(token);
    const renewedToken = await renewPortalToken(resolved.token);
    const claims = await verifyPortalToken(renewedToken);
    const user = await loadPortalUser(renewedToken, claims);
    const expiresAt = user.tokenExpiresAt || claims.exp;
    const remaining = Math.max(1, Math.floor(expiresAt - Date.now() / 1000));
    const response = NextResponse.json({
      ok: true,
      user: {
        uid: user.uid,
        username: user.username,
        roles: user.roles,
        tenant_id: user.tenantId,
        display_name: user.displayName,
        avatar_url: user.avatarUrl || null,
        permissions: user.permissions,
        company_ids: user.companyIds,
        data_scope: user.dataScope,
        dev_mode: false,
        portal_home_url:
          process.env.PORTAL_WEB_URL || "http://192.168.40.194:6690",
        expires_at: expiresAt,
        session_id: user.sessionId || null,
        permission_version: user.permissionVersion ?? null,
        must_change_password: false,
      },
    });
    response.cookies.set(PORTAL_COOKIE, renewedToken, {
      httpOnly: true,
      sameSite: "lax",
      secure: secureCookie,
      path: "/",
      maxAge: remaining,
      expires: new Date(expiresAt * 1000),
    });
    response.headers.set("Cache-Control", "no-store");
    return response;
  } catch (exc) {
    const status = exc instanceof PortalAuthError ? exc.status : 401;
    const response = NextResponse.json(
      { detail: exc instanceof Error ? exc.message : "登录续期失败" },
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
    response.headers.set("Cache-Control", "no-store");
    return response;
  }
}
