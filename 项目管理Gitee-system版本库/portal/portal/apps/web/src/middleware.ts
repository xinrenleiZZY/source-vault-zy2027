/**
 * Next.js Middleware（Edge Runtime）。
 *
 * 对所有非静态资源请求：
 *   1. 读取不含权限信息的 portal_session Cookie
 *   2. 无 token / 过期 → 307 重定向 /login（带 redirect 回跳参数）
 *   3. 已登录访问 /login → 307 到 redirect 指定的站内页 / /dashboard/home
 *      （外部回跳地址例外：留在登录页，由前端签发一次性 SSO code 后跳回外部系统）
 * 说明：middleware 运行在 Edge，不引用任何 Node API，仅用 NextRequest/NextResponse。
 */
import { NextResponse, type NextRequest } from "next/server";

const TOKEN_COOKIE_KEY = "portal_session";

// 公开路径（匿名可访问），其它全部需要登录
//   /logout 必须公开：登出后 token 已被清除，若仍要求登录就会
//   「点登出 → 被踢回 /login?redirect=/logout」来回打转，永远走不完登出流程。
const PUBLIC_PATHS = [
  "/login",
  "/register",
  "/forgot-password",
  "/logout",
  "/hzx-rdp",
];

function isPublic(pathname: string): boolean {
  return PUBLIC_PATHS.some((p) => pathname === p || pathname.startsWith(p + "/"));
}

/**
 * 站内回跳地址校验：只接受以单个 "/" 开头的站内路径。
 * 外部地址（http(s)://…）返回 null —— 那种必须留在登录页由前端走 SSO code 回跳。
 */
function safeInternalRedirect(raw: string | null): string | null {
  if (!raw) return null;
  const v = raw.trim();
  if (!v.startsWith("/") || v.startsWith("//") || v.includes("\\")) return null;
  // 目标是登录页本身时不做服务端跳转，避免自我重定向死循环
  if (v.split("?")[0] === "/login") return null;
  return v;
}

/** 生成回跳地址的 query 串，顺带剔除 RSC 内部参数（?_rsc=xxx）。 */
function redirectSearch(params: URLSearchParams): string {
  const q = new URLSearchParams(params);
  q.delete("_rsc");
  const s = q.toString();
  return s ? `?${s}` : "";
}

export function middleware(request: NextRequest) {
  const { pathname } = request.nextUrl;

  // /api/* 全部放行 — 交给 Next.js rewrites 代理到后端，
  // 后端自己有 JWT 中间件做认证（不依赖 Next.js cookie）。
  // 特别注意：/api/auth/login 必须匿名可访问，不能被重定向到 /login！
  if (pathname.startsWith("/api/")) {
    return NextResponse.next();
  }

  const sessionMarker = request.cookies.get(TOKEN_COOKIE_KEY)?.value ?? null;
  // The marker proves only that the browser may have a refresh cookie.  It
  // never carries roles or permissions; the API remains the authority.
  const loggedIn = sessionMarker === "1";

  // -------------------------------------------------------------------
  // 登录页：先判登录态，再决定放行。
  //
  // 历史 bug（2026-10-15 修复）：/login 之前走 isPublic 提前 return，导致
  // 下面「已登录 → /dashboard」那段永远执行不到（死代码）。于是登录后若
  // 客户端的软跳转慢/失败，用户就一直停在登录表单，只能手动刷新 —— 因为
  // 刷新时 middleware 也不会把已登录的人送进门户，只能靠前端那段
  // 「带 ?redirect= 时自动跳转」的逻辑兜底，没有 redirect 参数就彻底出不去。
  // -------------------------------------------------------------------
  if (pathname === "/login") {
    if (!loggedIn) {
      return NextResponse.next();
    }

    const rawRedirect = request.nextUrl.searchParams.get("redirect");
    const internalTarget = safeInternalRedirect(rawRedirect);

    if (internalTarget) {
      // 站内回跳地址：服务端直接 307 到目标页（直链、刷新、回跳都走通路）
      return NextResponse.redirect(new URL(internalTarget, request.nextUrl.origin));
    }

    if (rawRedirect) {
      // 外部应用回跳地址（第三方 SSO callback）：不能吞掉，
      // 必须留在登录页，由前端签发一次性 code 后跳回外部系统。
      return NextResponse.next();
    }

    // 没带回跳参数：直接送回门户首页
    return NextResponse.redirect(new URL("/dashboard/home", request.nextUrl.origin));
  }

  // 其他公开路径（/register、/forgot-password、/logout）：直接放行
  if (isPublic(pathname)) {
    return NextResponse.next();
  }

  if (!loggedIn) {
    // 307 到 /login，附带 redirect 参数便于登录后跳回
    const login = new URL("/login", request.nextUrl.origin);
    if (pathname !== "/") {
      login.searchParams.set(
        "redirect",
        pathname + redirectSearch(request.nextUrl.searchParams)
      );
    }
    return NextResponse.redirect(login);
  }

  return NextResponse.next();
}

export const config = {
  // 排除静态资源 / Next.js 内部 / public
  matcher: ["/((?!_next/static|_next/image|favicon.ico|public|.*\\.(?:svg|png|jpg|jpeg|gif|webp|ico|css|js|woff2?|ttf)$).*)"],
};
