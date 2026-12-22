import Link from "next/link";

import { safeInternalPath } from "@/lib/permissions";

export const dynamic = "force-dynamic";

const ERROR_MESSAGES: Record<string, string> = {
  invalid_state: "统一登录请求已经失效，请重新发起认证。",
  exchange_failed: "未能从企业门户换取登录凭据，请稍后重试。",
  missing_token: "企业门户未返回有效凭据，请联系管理员检查应用注册配置。",
  verification_failed: "JWT 或用户信息校验失败，请重新认证或联系管理员。",
};

export default async function AuthErrorPage({
  searchParams,
}: {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const params = await searchParams;
  const error = Array.isArray(params.error) ? params.error[0] : params.error;
  const rawPath = Array.isArray(params.path) ? params.path[0] : params.path;
  const next = safeInternalPath(rawPath);
  const retry = `/api/auth/sso-redirect?path=${encodeURIComponent(next)}`;

  return (
    <main className="portal-login-page">
      <div className="portal-login-grid" aria-hidden="true" />
      <section className="portal-login-card">
        <p className="portal-login-kicker">SINGLE SIGN-ON ERROR</p>
        <h1>统一身份认证未完成</h1>
        <p className="portal-login-description">
          {ERROR_MESSAGES[error || ""] || "企业门户登录失败，请重新发起认证。"}
        </p>
        <Link className="portal-login-button" href={retry}>
          <span>重新前往企业门户认证</span>
        </Link>
      </section>
    </main>
  );
}
