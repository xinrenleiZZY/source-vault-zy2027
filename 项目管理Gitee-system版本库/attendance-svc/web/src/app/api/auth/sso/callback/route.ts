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

function escapeHtml(value: string) {
  return value
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function authResultPage({
  status,
  code,
  title,
  detail,
  path,
  portalHome,
  retryLabel,
}: {
  status: 401 | 403;
  code: string;
  title: string;
  detail: string;
  path: string;
  portalHome: string;
  retryLabel: string;
}) {
  const retryUrl = `/api/auth/sso-redirect?path=${encodeURIComponent(path)}`;
  const response = new NextResponse(
    `<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <title>${escapeHtml(title)}</title>
  <style>
    :root{color-scheme:light dark}
    *{box-sizing:border-box}
    body{margin:0;min-height:100vh;display:grid;place-items:center;padding:24px;
      font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif;
      color:#0f172a;background:#f8fafc}
    main{width:min(100%,520px);padding:36px 30px;text-align:center;border:1px solid #e2e8f0;
      border-radius:18px;background:#fff;box-shadow:0 20px 60px -36px rgba(15,23,42,.45)}
    .code{margin:0;font-size:56px;font-weight:800;letter-spacing:.08em;color:#2563eb}
    h1{margin:14px 0 0;font-size:23px;line-height:1.35}
    p{margin:12px 0 0;color:#64748b;font-size:14px;line-height:1.7}
    .actions{margin-top:24px;display:flex;justify-content:center;gap:10px;flex-wrap:wrap}
    a{display:inline-flex;align-items:center;justify-content:center;min-height:40px;padding:0 18px;
      border-radius:10px;text-decoration:none;font-size:14px;font-weight:650}
    .primary{color:#fff;background:#2563eb}
    .secondary{color:#475569;border:1px solid #cbd5e1;background:#fff}
    @media(prefers-color-scheme:dark){
      body{color:#f1f5f9;background:#0f172a}
      main{border-color:#334155;background:#1e293b}
      .code{color:#60a5fa}
      p{color:#94a3b8}
      .secondary{color:#cbd5e1;border-color:#475569;background:#1e293b}
    }
  </style>
</head>
<body>
  <main>
    <p class="code">${escapeHtml(code)}</p>
    <h1>${escapeHtml(title)}</h1>
    <p>${escapeHtml(detail)}</p>
    <div class="actions">
      <a class="primary" href="${escapeHtml(retryUrl)}">${escapeHtml(retryLabel)}</a>
      <a class="secondary" href="${escapeHtml(portalHome)}">返回企业门户</a>
    </div>
  </main>
</body>
</html>`,
    {
      status,
      headers: {
        "content-type": "text/html; charset=utf-8",
        "cache-control": "no-store",
      },
    },
  );
  clearAuthCookies(response);
  return response;
}

export async function GET(request: NextRequest) {
  const code = request.nextUrl.searchParams.get("code") || "";
  const path = safeAttendancePath(request.nextUrl.searchParams.get("path"));
  const state = request.nextUrl.searchParams.get("state") || "";
  const expectedState = request.cookies.get(PORTAL_STATE_COOKIE)?.value || "";
  const appOrigin =
    process.env.PORTAL_PUBLIC_BASE_URL || request.nextUrl.origin;
  const portalHome =
    process.env.PORTAL_WEB_URL || "http://192.168.40.194:6690";
  const loginFailure = () =>
    authResultPage({
      status: 401,
      code: "SSO",
      title: "门户登录验证失败",
      detail: "登录状态已失效或授权未完成，请重新验证企业门户身份。",
      path,
      portalHome,
      retryLabel: "重新验证",
    });

  if (
    !state ||
    !expectedState ||
    !constantTimeEqual(state, expectedState)
  ) {
    return loginFailure();
  }
  if (!code) return loginFailure();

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
    if (exc instanceof PortalAuthError && exc.status === 403) {
      return authResultPage({
        status: 403,
        code: "404",
        title: "页面不存在或您无权访问",
        detail:
          exc.message || "当前账号没有人事考勤访问权限，请联系管理员授权。",
        path,
        portalHome,
        retryLabel: "重新验证权限",
      });
    }
    return loginFailure();
  }
}
