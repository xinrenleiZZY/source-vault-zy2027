import { NextRequest, NextResponse } from "next/server";

import { safeInternalPath } from "@/lib/permissions";
import {
  buildPortalLoginUrl,
  buildStateCookie,
  callbackUrl,
  clearSuppressedCookie,
  cookieSecure,
  randomUrlSafe,
  redirectPathFromRequest,
} from "@/lib/portal-sso";

export const dynamic = "force-dynamic";

export async function GET(request: NextRequest) {
  const targetPath = safeInternalPath(redirectPathFromRequest(request));
  const state = randomUrlSafe(32);
  const callback = new URL(callbackUrl(request));
  callback.searchParams.set("path", targetPath);
  callback.searchParams.set("state", state);

  const response = NextResponse.redirect(buildPortalLoginUrl(callback), 302);
  const secure = cookieSecure(request);
  response.headers.set("Cache-Control", "no-store");
  response.headers.append("Set-Cookie", buildStateCookie(state, secure));
  response.headers.append("Set-Cookie", clearSuppressedCookie(secure));
  return response;
}
