import { NextRequest, NextResponse } from "next/server";

import {
  clearSessionCookie,
  cookieSecure,
  readSessionCookieValue,
  SESSION_COOKIE,
} from "@/lib/portal-sso";

export const dynamic = "force-dynamic";

export async function GET(request: NextRequest) {
  const session = await readSessionCookieValue(
    request.cookies.get(SESSION_COOKIE)?.value,
  );
  if (!session) {
    const response = NextResponse.json(
      { detail: "未登录或会话已过期" },
      { status: 401 },
    );
    response.headers.append(
      "Set-Cookie",
      clearSessionCookie(cookieSecure(request)),
    );
    return response;
  }

  return NextResponse.json(
    { user: session.user },
    { headers: { "Cache-Control": "no-store" } },
  );
}
