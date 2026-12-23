import { NextRequest, NextResponse } from "next/server";

import { safeInternalPath } from "@/lib/paths";
import {
  buildIdentityCookie,
  buildSessionCookie,
  clearIdentityCookie,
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

  const failure = (_error: string) => {
    const retry = new URL("/api/auth/sso-redirect", publicOrigin(request));
    if (requestedPath !== "/") {
      retry.searchParams.set("path", requestedPath);
    }
    const response = NextResponse.redirect(retry, 302);
    response.headers.set("Cache-Control", "no-store");
    response.headers.append("Set-Cookie", clearStateCookie(secure));
    response.headers.append("Set-Cookie", clearIdentityCookie(secure));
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
    if (!exchange.ok) {
      console.warn("[auth.sso] exchange_failed", {
        status: exchange.status,
      });
      return failure("exchange_failed");
    }
    const result = (await exchange.json()) as { access_token?: string };
    if (!result.access_token) {
      console.warn("[auth.sso] missing_token");
      return failure("missing_token");
    }

    let claims: Awaited<ReturnType<typeof verifyPortalJwt>>;
    try {
      claims = await verifyPortalJwt(result.access_token);
    } catch (error) {
      console.warn("[auth.sso] jwt_verification_failed", {
        reason: error instanceof Error ? error.message : "unknown",
      });
      return failure("verification_failed");
    }
    let profile: Awaited<ReturnType<typeof fetchPortalMe>>;
    try {
      profile = await fetchPortalMe(result.access_token);
    } catch (error) {
      console.warn("[auth.sso] profile_fetch_failed", {
        reason: error instanceof Error ? error.message : "unknown",
      });
      return failure("verification_failed");
    }
    const user: SessionUser = {
      portalUid: profile.portalUid ?? claims.uid ?? null,
      username: profile.username || claims.sub || "",
      displayName:
        profile.displayName || claims.display_name || claims.sub || "门户用户",
      avatarUrl: profile.avatarUrl || claims.avatar_url || null,
      roles: profile.roles.length ? profile.roles : claims.roles || [],
      tenantId: profile.tenantId ?? claims.tid ?? null,
      tenantCode: profile.tenantCode,
      exp: claims.exp,
    };
    const maxAge = Math.max(1, claims.exp - Math.floor(Date.now() / 1000));
    const session = await createSessionCookieValue(result.access_token, user);
    const destination =
      requestedPath === "/" ? "/dashboard" : requestedPath;

    const response = NextResponse.redirect(
      new URL(destination, publicOrigin(request)),
      302,
    );
    response.headers.set("Cache-Control", "no-store");
    response.headers.append(
      "Set-Cookie",
      buildSessionCookie(session, maxAge, secure),
    );
    response.headers.append(
      "Set-Cookie",
      buildIdentityCookie(result.access_token, maxAge, secure),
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
