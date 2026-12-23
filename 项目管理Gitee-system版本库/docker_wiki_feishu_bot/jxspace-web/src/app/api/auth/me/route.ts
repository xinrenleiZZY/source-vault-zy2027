import { NextRequest, NextResponse } from "next/server";

import {
  buildSessionCookie,
  clearIdentityCookie,
  clearSessionCookie,
  cookieSecure,
  createSessionCookieValue,
  IDENTITY_COOKIE,
  readSessionCookieValue,
  SESSION_COOKIE,
} from "@/lib/portal-sso";

export const dynamic = "force-dynamic";

export async function GET(request: NextRequest) {
  const session = await readSessionCookieValue(
    request.cookies.get(SESSION_COOKIE)?.value,
    {
      identityToken: request.cookies.get(IDENTITY_COOKIE)?.value,
      verifyIdentityToken: true,
      refreshPortalUser: true,
    },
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
      response.headers.append(
        "Set-Cookie",
        clearIdentityCookie(cookieSecure(request)),
      );
    return response;
  }

  const response = NextResponse.json(
    { user: session.user },
    { headers: { "Cache-Control": "no-store" } },
  );
  const maxAge = Math.max(
    1,
    session.user.exp - Math.floor(Date.now() / 1000),
  );
  const refreshed = await createSessionCookieValue(
    session.token,
    session.user,
  );
  response.headers.append(
    "Set-Cookie",
    buildSessionCookie(refreshed, maxAge, cookieSecure(request)),
  );
  return response;
}
