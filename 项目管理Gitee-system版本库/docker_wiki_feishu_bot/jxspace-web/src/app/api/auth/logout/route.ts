import { NextRequest, NextResponse } from "next/server";

import {
  clearIdentityCookie,
  clearSessionCookie,
  cookieSecure,
  SUPPRESSED_COOKIE,
} from "@/lib/portal-sso";

export const dynamic = "force-dynamic";

export async function POST(request: NextRequest) {
  const secure = cookieSecure(request);
  const suppressed = `${SUPPRESSED_COOKIE}=1; Path=/; HttpOnly; SameSite=Lax; Max-Age=43200`;
  const response = NextResponse.json(
    { ok: true },
    { headers: { "Cache-Control": "no-store" } },
  );
  response.headers.append("Set-Cookie", clearSessionCookie(secure));
  response.headers.append("Set-Cookie", clearIdentityCookie(secure));
  response.headers.append(
    "Set-Cookie",
    secure ? `${suppressed}; Secure` : suppressed,
  );
  return response;
}
