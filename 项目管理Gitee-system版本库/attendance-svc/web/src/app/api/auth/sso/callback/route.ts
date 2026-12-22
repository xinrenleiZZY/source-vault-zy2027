import { timingSafeEqual } from "node:crypto";
import { NextRequest, NextResponse } from "next/server";
import {
  PORTAL_COOKIE,
  PORTAL_STATE_COOKIE,
  PortalAuthError,
  exchangeCode,
  loadPortalUser,
  safeAttendancePath,
  verifyPortalToken,
} from "@/lib/portal-auth";

const secureCookie =
  (process.env.APP_COOKIE_SECURE || "false").toLowerCase() === "true";

function constantTimeEqual(left: string, right: string) {
  const a = Buffer.from(left);
  const b = Buffer.from(right);
  return a.length === b.length && timingSafeEqual(a, b);
}

function clearAuthCookies(response: NextResponse) {
  response.cookies.set(PORTAL_COOKIE, "", {
    httpOnly: true,
    sameSite: "lax",
    secure: secureCookie,
    path: "/",
    maxAge: 0,
  });
  response.cookies.set(PORTAL_STATE_COOKIE, "", {
    httpOnly: true,
    sameSite: "lax",
    secure: secureCookie,
    path: "/api/auth",
    maxAge: 0,
  });
  response.headers.set("Cache-Control", "no-store");
}

export async function GET(request: NextRequest) {
  const code = request.nextUrl.searchParams.get("code") || "";
  const path = safeAttendancePath(request.nextUrl.searchParams.get("path"));
  const state = request.nextUrl.searchParams.get("state") || "";
  const expectedState = request.cookies.get(PORTAL_STATE_COOKIE)?.value || "";
  const appOrigin =
    process.env.PORTAL_PUBLIC_BASE_URL || request.nextUrl.origin;
  const retry = () => {
    const response = NextResponse.redirect(
      new URL(
        `/api/auth/sso-redirect?path=${encodeURIComponent(path)}`,
        appOrigin,
      ),
      302,
    );
    clearAuthCookies(response);
    return response;
  };

  if (
    !state ||
    !expectedState ||
    !constantTimeEqual(state, expectedState)
  ) {
    return retry();
  }
  if (!code) return retry();

  try {
    const token = await exchangeCode(code);
    const claims = await verifyPortalToken(token);
    const user = await loadPortalUser(token, claims);
    const expiresAt = user.tokenExpiresAt || claims.exp;
    const remaining = Math.max(1, Math.floor(expiresAt - Date.now() / 1000));
    const response = NextResponse.redirect(new URL(path, appOrigin), 302);
    response.cookies.set(PORTAL_COOKIE, token, {
      httpOnly: true,
      sameSite: "lax",
      secure: secureCookie,
      path: "/",
      maxAge: remaining,
      expires: new Date(expiresAt * 1000),
    });
    response.cookies.set(PORTAL_STATE_COOKIE, "", {
      httpOnly: true,
      sameSite: "lax",
      secure: secureCookie,
      path: "/api/auth",
      maxAge: 0,
    });
    response.headers.set("Cache-Control", "no-store");
    return response;
  } catch (exc) {
    if (exc instanceof PortalAuthError && exc.status === 428) {
      const response = NextResponse.json(
        { detail: exc.message, must_change_password: true },
        { status: 428 },
      );
      clearAuthCookies(response);
      return response;
    }
    return retry();
  }
}
