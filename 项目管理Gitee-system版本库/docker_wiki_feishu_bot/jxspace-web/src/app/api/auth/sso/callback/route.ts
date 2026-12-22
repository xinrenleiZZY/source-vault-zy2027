import { NextRequest, NextResponse } from "next/server";

import {
  canAccessPath,
  firstAllowedPath,
  safeInternalPath,
} from "@/lib/permissions";
import {
  buildSessionCookie,
  clearStateCookie,
  clearSuppressedCookie,
  constantTimeEqual,
  cookieSecure,
  createSessionCookieValue,
  fetchPortalMe,
  portalConfig,
  publicOrigin,
  STATE_COOKIE,
  SUPPRESSED_COOKIE,
  verifyPortalJwt,
  type SessionUser,
} from "@/lib/portal-sso";

export const dynamic = "force-dynamic";

export async function GET(request: NextRequest) {
  const secure = cookieSecure(request);
  const url = request.nextUrl;
  const code = url.searchParams.get("code") || "";
  const state = url.searchParams.get("state") || "";
  const expectedState = request.cookies.get(STATE_COOKIE)?.value || "";
  const requestedPath = safeInternalPath(url.searchParams.get("path"));

  const failure = (error: string) => {
    const errorPage = new URL("/auth-error", publicOrigin(request));
    errorPage.searchParams.set("error", error);
    if (requestedPath !== "/") {
      errorPage.searchParams.set("path", requestedPath);
    }
    const response = NextResponse.redirect(errorPage, 302);
    response.headers.set("Cache-Control", "no-store");
    response.headers.append("Set-Cookie", clearStateCookie(secure));
    response.headers.append(
      "Set-Cookie",
      suppressedCookie(secure),
    );
    return response;
  };

  if (!code || !state || !constantTimeEqual(state, expectedState)) {
    return failure("invalid_state");
  }

  try {
    const exchange = await fetch(
      `${portalConfig().apiBaseUrl}/api/auth/sso-exchange`,
      {
        method: "POST",
        cache: "no-store",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ code }),
        signal: AbortSignal.timeout(8000),
      },
    );
    if (!exchange.ok) return failure("exchange_failed");
    const result = (await exchange.json()) as { access_token?: string };
    if (!result.access_token) return failure("missing_token");

    const claims = await verifyPortalJwt(result.access_token);
    const profile = await fetchPortalMe(result.access_token);
    const user: SessionUser = {
      username: profile.username || claims.sub || "",
      displayName:
        profile.displayName || claims.display_name || claims.sub || "门户用户",
      avatarUrl: profile.avatarUrl || claims.avatar_url || null,
      roles: profile.roles.length ? profile.roles : claims.roles || [],
      permissions: profile.permissions,
      tenantId: profile.tenantId ?? claims.tid ?? null,
      tenantCode: profile.tenantCode,
      exp: claims.exp,
    };
    const maxAge = Math.max(1, claims.exp - Math.floor(Date.now() / 1000));
    const session = await createSessionCookieValue(result.access_token, user);
    const destination = canAccessPath(requestedPath, user.permissions)
      ? requestedPath
      : firstAllowedPath(user.permissions) || "/forbidden";

    const response = NextResponse.redirect(
      new URL(destination, publicOrigin(request)),
      302,
    );
    response.headers.set("Cache-Control", "no-store");
    response.headers.append(
      "Set-Cookie",
      buildSessionCookie(session, maxAge, secure),
    );
    response.headers.append("Set-Cookie", clearStateCookie(secure));
    response.headers.append("Set-Cookie", clearSuppressedCookie(secure));
    return response;
  } catch {
    return failure("verification_failed");
  }
}

function suppressedCookie(secure: boolean, maxAge = 3600): string {
  const value = `${SUPPRESSED_COOKIE}=1; Path=/; HttpOnly; SameSite=Lax; Max-Age=${maxAge}`;
  return secure ? `${value}; Secure` : value;
}
