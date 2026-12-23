import { NextRequest, NextResponse } from "next/server";
import {
  PORTAL_COOKIE,
  PORTAL_STATE_COOKIE,
  forgetPortalSession,
} from "@/lib/portal-auth";

const secureCookie =
  (process.env.APP_COOKIE_SECURE || "false").toLowerCase() === "true";

export async function GET(request: NextRequest) {
  const token = request.cookies.get(PORTAL_COOKIE)?.value;
  if (token) await forgetPortalSession(token);
  const portalWeb = (
    process.env.PORTAL_WEB_URL || "http://192.168.40.194:6690"
  ).replace(/\/$/, "");
  const response = NextResponse.redirect(`${portalWeb}/logout`, 302);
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
  return response;
}
