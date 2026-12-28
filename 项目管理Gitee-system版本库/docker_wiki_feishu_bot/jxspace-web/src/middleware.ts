import { NextRequest, NextResponse } from "next/server";

import { safeInternalPath } from "@/lib/paths";
import {
  clearIdentityCookie,
  clearSessionCookie,
  cookieSecure,
  IDENTITY_COOKIE,
  readSessionCookieValue,
  SESSION_COOKIE,
} from "@/lib/portal-sso";

const PUBLIC_PATHS = new Set(["/login", "/logout/portal", "/forbidden"]);
const PUBLIC_API_PREFIXES = ["/api/auth/"];
export async function middleware(request: NextRequest) {
  const { pathname, search } = request.nextUrl;

  if (PUBLIC_API_PREFIXES.some((prefix) => pathname.startsWith(prefix))) {
    return NextResponse.next();
  }

  if (pathname === "/api/health") {
    return NextResponse.next();
  }

  if (pathname === "/api/system/maintenance") {
    return NextResponse.next();
  }

  if (pathname === "/auth-error") {
    return NextResponse.next();
  }

  const session = await readSessionCookieValue(
    request.cookies.get(SESSION_COOKIE)?.value,
    {
      identityToken: request.cookies.get(IDENTITY_COOKIE)?.value,
      verifyIdentityToken: true,
      refreshPortalUser: pathname.startsWith("/api/"),
    },
  );

  if (pathname === "/") {
    if (!session) return redirectToLogin(request);
    return NextResponse.redirect(new URL("/dashboard", request.url));
  }

  if (pathname === "/login") {
    if (session) {
      return NextResponse.redirect(new URL("/dashboard", request.url));
    }
    return NextResponse.next();
  }

  if (pathname === "/logout/portal") {
    return NextResponse.next();
  }

  if (!session) {
    if (pathname.startsWith("/api/")) {
      const response = NextResponse.json(
        { detail: "未登录或会话已过期" },
        { status: 401 },
      );
      response.headers.set("X-JXSpace-Reauth-Required", "1");
      response.headers.set("Cache-Control", "no-store");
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
    return redirectToLogin(request);
  }

  if (PUBLIC_PATHS.has(pathname)) {
    return NextResponse.next();
  }

  if (pathname.startsWith("/api/")) {
    const headers = new Headers(request.headers);
    headers.delete("x-jxspace-portal-uid");
    headers.delete("x-jxspace-username");
    headers.delete("x-jxspace-display-name");
    headers.delete("x-jxspace-tenant-id");
    headers.delete("x-jxspace-tenant-code");
    headers.set(
      "x-jxspace-portal-uid",
      String(session.user.portalUid ?? ""),
    );
    headers.set(
      "x-jxspace-username",
      encodeURIComponent(session.user.username),
    );
    headers.set(
      "x-jxspace-display-name",
      encodeURIComponent(session.user.displayName),
    );
    headers.set(
      "x-jxspace-tenant-id",
      String(session.user.tenantId ?? ""),
    );
    headers.set(
      "x-jxspace-tenant-code",
      encodeURIComponent(session.user.tenantCode || ""),
    );
    return NextResponse.next({
      request: { headers },
    });
  }

  const response = NextResponse.next();
  response.headers.set("Cache-Control", "private, no-store");
  return response;
}

function redirectToLogin(request: NextRequest): NextResponse {
  const requestedPath =
    request.nextUrl.pathname === "/login"
      ? safeInternalPath(request.nextUrl.searchParams.get("next"))
      : `${request.nextUrl.pathname}${request.nextUrl.search}`;
  const sso = new URL("/api/auth/sso-redirect", request.url);
  sso.searchParams.set("path", requestedPath);
  return NextResponse.redirect(sso);
}

export const config = {
  matcher: [
    "/((?!_next/static|_next/image|favicon.ico|.*\\.(?:svg|png|jpg|jpeg|gif|webp|ico|mp4)$).*)",
  ],
};
