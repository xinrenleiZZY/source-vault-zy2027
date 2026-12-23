import { NextRequest, NextResponse } from "next/server";
import {
  PORTAL_COOKIE,
  PORTAL_STATE_COOKIE,
  forgetPortalSession,
} from "@/lib/portal-auth";
import { isCrossSiteRequest } from "@/lib/request-security";

const secureCookie =
  (process.env.APP_COOKIE_SECURE || "false").toLowerCase() === "true";

export async function POST(request: NextRequest) {
  if (isCrossSiteRequest(request)) {
    return NextResponse.json(
      { detail: "拒绝跨站退出请求" },
      { status: 403 },
    );
  }
  const token = request.cookies.get(PORTAL_COOKIE)?.value;
  if (token) await forgetPortalSession(token);
  const response = NextResponse.json({
    ok: true,
    portal_logout_url: `${process.env.PORTAL_WEB_URL || "http://192.168.40.194:6690"}/logout`,
  });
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
