import { randomBytes } from "node:crypto";
import { NextRequest, NextResponse } from "next/server";
import {
  PORTAL_STATE_COOKIE,
  portalLoginUrl,
  safeAttendancePath,
} from "@/lib/portal-auth";

export async function GET(request: NextRequest) {
  const path = safeAttendancePath(request.nextUrl.searchParams.get("path"));
  const callback =
    (process.env.PORTAL_PUBLIC_BASE_URL ||
      request.nextUrl.origin) + "/api/auth/sso/callback";
  const state = randomBytes(32).toString("base64url");
  const response = NextResponse.redirect(portalLoginUrl(callback, path, state));
  response.cookies.set(PORTAL_STATE_COOKIE, state, {
    httpOnly: true,
    sameSite: "lax",
    secure: (process.env.APP_COOKIE_SECURE || "false").toLowerCase() === "true",
    path: "/api/auth",
    maxAge: 5 * 60,
  });
  response.headers.set("Cache-Control", "no-store");
  return response;
}
