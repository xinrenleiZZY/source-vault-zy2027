"use client";

import { Icon } from "@/components/Icons";

const ERROR_MESSAGES: Record<string, string> = {
  invalid_state: "登录请求已经失效，请重新发起统一身份认证。",
  exchange_failed: "未能换取门户登录凭据，请稍后重试。",
  missing_token: "门户未返回有效凭据，请联系管理员检查应用注册配置。",
  verification_failed: "登录凭据校验失败，请重新登录或联系管理员。",
};

export default function LoginClient({
  nextPath,
  error,
}: {
  nextPath: string;
  error: string | null;
}) {
  const loginHref = `/api/auth/sso-redirect?path=${encodeURIComponent(nextPath)}`;

  return (
    <main className="portal-login-page">
      <div className="portal-login-grid" aria-hidden="true" />
      <header className="portal-login-header">
        <div className="portal-login-brand">
          <span className="portal-brand-mark">H</span>
          <span>
            <b>HZX 管理中心</b>
            <small>HZX MANAGEMENT CENTER</small>
          </span>
        </div>
        <span className="portal-login-secure">
          <i />
          SECURE CHANNEL
        </span>
      </header>

      <section className="portal-login-card">
        <div className="portal-login-icon">
          <Icon name="shield" className="h-7 w-7" />
        </div>
        <p className="portal-login-kicker">ENTERPRISE SINGLE SIGN-ON</p>
        <h1>使用企业门户身份登录</h1>
        <p className="portal-login-description">
          HZX 管理中心已接入汇挚鑫企业应用门户。登录后，页面入口将按照门户角色权限自动显示。
        </p>

        {error ? (
          <div className="portal-login-error" role="alert">
            {ERROR_MESSAGES[error] || "统一身份认证未完成，请重新登录。"}
          </div>
        ) : null}

        <a className="portal-login-button" href={loginHref}>
          <Icon name="shield" />
          <span>前往企业门户登录</span>
          <Icon name="chevron" className="h-4 w-4" />
        </a>

        <p className="portal-login-hint">
          登录过程使用一次性授权码和 RS256 / JWKS 验签，凭据不会进入浏览器地址栏或本地存储。
        </p>
      </section>

      <footer className="portal-login-footer">
        <span><i /> INTERNAL ACCESS ONLY</span>
        <span>HZX · V5.2.0</span>
      </footer>
    </main>
  );
}
