"use client";

/**
 * 登录页：
 *   - 居中玻璃拟态卡片 + 科技风背景
 *   - 用户名 / 密码 表单
 *   - 成功：存 token → 跳 redirect 参数或 /dashboard/home
 *   - 失败：Toast / 行内错误提示
 */
import { useSearchParams } from "next/navigation";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import {
  ArrowLeft,
  ArrowRight,
  Fingerprint,
  KeyRound,
  Loader2,
  ShieldAlert,
  ShieldCheck,
  User as UserIcon,
  UserPlus,
} from "lucide-react";
import { api, HttpError } from "@/lib/api";
import { cacheMe, ensureAccessToken, setToken } from "@/lib/auth";
import type { LoginResponse } from "@/lib/types";
import { useBrand } from "@/components/BrandProvider";

/** 回跳地址校验：只接受站内路径（/xxx），避免把用户丢到非法/外部地址。 */
function safeInternalPath(raw: string | null | undefined): string | null {
  if (!raw) return null;
  const v = raw.trim();
  if (!v.startsWith("/") || v.startsWith("//") || v.includes("\\")) return null;
  return v;
}

const EXTERNAL_REDIRECT_RE = /^https?:\/\//i;

export default function LoginPage() {
  const brand = useBrand();
  const search = useSearchParams();
  const redirectParam = search.get("redirect");
  // 回跳分两类：
  //   · 外部地址（第三方应用 SSO callback）→ 登录后带一次性 code 跳回外部系统
  //   · 站内路径 → 直接整页跳转（服务端 middleware 会放行已登录用户）
  const externalTarget =
    redirectParam && EXTERNAL_REDIRECT_RE.test(redirectParam) ? redirectParam : null;
  const externalOrigin = (() => {
    if (!externalTarget) return null;
    try {
      return new URL(externalTarget).origin;
    } catch {
      return null;
    }
  })();
  const internalTarget = safeInternalPath(redirectParam) ?? "/dashboard/home";
  const reason = search.get("reason");
  const initialNotice =
    reason === "password_changed"
      ? "密码已修改，请使用新密码重新登录"
      : reason === "password_reset"
      ? "密码已重置，请使用新密码重新登录"
      : null;

  const [username, setUsername] = useState("admin");
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [jumping, setJumping] = useState(false);
  const [errMsg, setErrMsg] = useState<string | null>(null);
  const [accessDeniedMsg, setAccessDeniedMsg] = useState<string | null>(null);
  const [tenantChoices, setTenantChoices] = useState<Array<{
    tenant_id: number;
    tenant_code: string;
    tenant_name?: string;
    tenant_short_name?: string | null;
    is_default?: boolean;
  }>>([]);
  const [tenantTicket, setTenantTicket] = useState<string | null>(null);
  const autoTried = useRef(false);

  const showAccessDenied = (message: string) => {
    setAccessDeniedMsg(message || "当前账号无权访问目标应用");
    setErrMsg(null);
    setTenantChoices([]);
    setTenantTicket(null);
    setLoading(false);
    setJumping(false);
  };

  // 已登录会话无需再次输密码：带 redirect 时直接签发一次性 SSO code 回跳。
  // 注：站内回跳通常已被 middleware 在服务端 307 掉，这里主要兜外部 SSO 回跳。
  useEffect(() => {
    if (autoTried.current || !redirectParam) return;
    autoTried.current = true;
    (async () => {
      try {
        const token = await ensureAccessToken();
        if (!token) return; // 未登录/refresh 过期 → 正常显示表单
        if (externalTarget) {
          const res = await api.post<{ sso_code: string }>(
            "/api/auth/sso-authorize",
            { redirect: externalTarget },
            { skipRedirect: true }
          );
          const sep = externalTarget.includes("?") ? "&" : "?";
          window.location.replace(externalTarget + sep + "code=" + res.sso_code);
        } else {
          window.location.replace(internalTarget);
        }
      } catch (error) {
        if (error instanceof HttpError && error.status === 428) {
          window.location.replace("/system/settings?force_password=1");
          return;
        }
        if (error instanceof HttpError && error.status === 403) {
          showAccessDenied(error.message);
          return;
        }
        /* 会话已失效等情况：回退到登录表单 */
      }
    })();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const finishLogin = (res: LoginResponse) => {
    setToken(res.access_token, res.expires_in);
    cacheMe({
      id: res.user.id,
      username: res.user.username,
      display_name: res.user.display_name ?? null,
      email: null,
      avatar_url: res.user.avatar_url ?? null,
      roles: res.user.roles,
      permissions: [],
    });
    setJumping(true);
    if (res.password_needs_update) {
      window.location.replace("/system/settings?force_password=1");
      return;
    }
    if (externalTarget && res.sso_code) {
      const sep = externalTarget.includes("?") ? "&" : "?";
      window.location.replace(externalTarget + sep + "code=" + res.sso_code);
      return;
    }
    window.location.replace(internalTarget);
  };

  const chooseTenant = async (tenantId: number) => {
    if (!tenantTicket) return;
    setLoading(true);
    try {
      const res = await api.post<LoginResponse>(
        `/api/auth/select-tenant?ticket=${encodeURIComponent(tenantTicket)}&tenant_id=${tenantId}`,
        undefined,
        { skipAuth: true, skipRedirect: true }
      );
      setTenantChoices([]);
      setTenantTicket(null);
      if (res.password_needs_update) {
        setToken(res.access_token, res.expires_in);
        window.location.replace("/system/settings?force_password=1");
        return;
      }
      if (externalTarget) {
        setToken(res.access_token, res.expires_in);
        const sso = await api.post<{ sso_code: string }>(
          "/api/auth/sso-authorize",
          { redirect: externalTarget },
          { skipRedirect: true }
        );
        const sep = externalTarget.includes("?") ? "&" : "?";
        window.location.replace(externalTarget + sep + "code=" + sso.sso_code);
        return;
      }
      finishLogin(res);
    } catch (err) {
      if (err instanceof HttpError && err.status === 428) {
        window.location.replace("/system/settings?force_password=1");
        return;
      }
      if (err instanceof HttpError && err.status === 403 && externalTarget) {
        showAccessDenied(err.message);
        return;
      }
      setLoading(false);
      setErrMsg(err instanceof Error ? err.message : "选择租户失败");
    }
  };

  const onSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrMsg(null);
    if (!username.trim() || !password) {
      setErrMsg("请输入用户名与密码");
      return;
    }
    setLoading(true);
    try {
      // 回跳参数原样透传给后端：外部地址会额外签发一次性 SSO code
      const redirectForApi =
        redirectParam && redirectParam !== "/dashboard/home" ? redirectParam : null;
      const loginUrl = redirectForApi
        ? `/api/auth/login?redirect=${encodeURIComponent(redirectForApi)}`
        : "/api/auth/login";
      const res = await api.post<LoginResponse>(
        loginUrl,
        { username: username.trim(), password },
        { skipAuth: true, skipRedirect: true }
      );
      if (res.requires_tenant_selection) {
        setTenantTicket(res.tenant_ticket || null);
        setTenantChoices(res.tenants || []);
        setLoading(false);
        return;
      }
      finishLogin(res);
      return;
    } catch (err) {
      const msg =
        err instanceof HttpError
          ? err.message
          : err instanceof Error
          ? err.message
          : "登录失败";
      if (err instanceof HttpError && err.status === 403 && externalTarget) {
        showAccessDenied(msg);
        return;
      }
      setErrMsg(msg);
      setJumping(false);
      setLoading(false);
    }
  };

  return (
    <div className="portal-auth-content portal-login-content">
      <div className="portal-auth-heading">
        <div className="portal-auth-eyebrow">
          <span />
          IDENTITY ACCESS / 身份门禁
        </div>
        <h1>{brand.portal.displayName}</h1>
        <p>{brand.portal.englishName}</p>
      </div>

      <section className="portal-auth-panel">
        <span aria-hidden className="portal-auth-panel-corner is-a" />
        <span aria-hidden className="portal-auth-panel-corner is-b" />

        <div className="portal-auth-panel-meta">
          <span><i /> SECURE LOGIN</span>
          <span>NODE / {brand.portal.nodeLabel}</span>
        </div>

        {accessDeniedMsg ? (
          <div className="portal-auth-denied" role="alert">
            <div className="portal-auth-denied-icon">
              <ShieldAlert aria-hidden />
            </div>
            <span className="portal-auth-denied-eyebrow">
              403 · ACCESS DENIED / 应用授权校验未通过
            </span>
            <h2>当前账号无权访问该应用</h2>
            <p>
              {accessDeniedMsg === "当前账号无权访问目标应用"
                ? "访问请求已通过身份验证，但门户未找到当前账号对目标应用的访问授权。"
                : accessDeniedMsg}
            </p>
            {externalOrigin && (
              <div className="portal-auth-denied-target">
                <span>目标应用</span>
                <code>{externalOrigin}</code>
              </div>
            )}
            <p className="portal-auth-denied-help">
              你已通过门户身份校验，但当前账号尚未获得目标应用的访问授权。
              请联系管理员分配应用权限，或返回门户首页。
            </p>
            <div className="portal-auth-denied-actions">
              <Link href="/dashboard/home" className="portal-auth-submit">
                <span className="portal-auth-submit-icon">
                  <ArrowLeft aria-hidden />
                </span>
                <span className="portal-auth-submit-copy">
                  <strong>返回门户首页</strong>
                  <small>BACK TO PORTAL</small>
                </span>
                <ArrowRight aria-hidden />
              </Link>
            </div>
          </div>
        ) : (
          <>
            {initialNotice && !errMsg && (
              <div className="portal-auth-inline-notice" style={{ marginTop: 14 }}>
                <ShieldCheck aria-hidden />
                <span>{initialNotice}</span>
              </div>
            )}

            <form onSubmit={onSubmit} className="portal-auth-form">
              <div className="portal-auth-field">
                <label htmlFor="login-username">
                  <span>01</span>
                  用户名
                  <em>USERNAME</em>
                </label>
                <div className="portal-auth-input-wrap">
                  <UserIcon aria-hidden />
                  <input
                    id="login-username"
                    className="portal-auth-input"
                    placeholder="请输入用户名"
                    value={username}
                    onChange={(e) => setUsername(e.target.value)}
                    autoComplete="username"
                    autoFocus
                    required
                  />
                </div>
              </div>

              <div className="portal-auth-field">
                <label htmlFor="login-password">
                  <span>02</span>
                  密码
                  <em>PASSWORD</em>
                </label>
                <div className="portal-auth-input-wrap">
                  <KeyRound aria-hidden />
                  <input
                    id="login-password"
                    type="password"
                    className="portal-auth-input"
                    placeholder="请输入密码"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    autoComplete="current-password"
                    required
                  />
                </div>
              </div>

              {errMsg && (
                <div className="portal-auth-inline-notice is-error" role="alert">
                  <ShieldCheck aria-hidden />
                  <span>{errMsg}</span>
                </div>
              )}

              <button
                type="submit"
                className="portal-auth-submit"
                disabled={loading || jumping}
              >
                <span className="portal-auth-submit-icon">
                  {loading || jumping ? (
                    <Loader2 className="animate-spin" aria-hidden />
                  ) : (
                    <Fingerprint aria-hidden />
                  )}
                </span>
                <span className="portal-auth-submit-copy">
                  <strong>
                    {jumping ? "正在核验权证" : loading ? "正在验证身份" : "登录门户"}
                  </strong>
                  <small>
                    {jumping
                      ? "LOADING CERTIFICATE"
                      : loading
                      ? "VERIFYING IDENTITY"
                      : "ENTER PORTAL"}
                  </small>
                </span>
                <ArrowRight aria-hidden />
              </button>
            </form>

            {tenantChoices.length > 0 && (
              <div className="portal-auth-tenants">
                <div>
                  <span>03</span>
                  <strong>选择进入的公司</strong>
                  <small>SELECT COMPANY</small>
                </div>
                {tenantChoices.map((tenant) => (
                  <button
                    key={tenant.tenant_id}
                    type="button"
                    disabled={loading}
                    onClick={() => chooseTenant(tenant.tenant_id)}
                  >
                    <span>
                      {tenant.tenant_name || tenant.tenant_short_name || tenant.tenant_code}
                    </span>
                    <small>{tenant.is_default ? "默认公司" : "可选公司"}</small>
                    <ArrowRight aria-hidden />
                  </button>
                ))}
              </div>
            )}
          </>
        )}

        <div className="portal-auth-panel-footer">
          <span>ACCESS POLICY / INTERNAL ONLY</span>
          <span>PORTAL V1.0</span>
        </div>

        {!accessDeniedMsg && (
          <div className="portal-auth-links">
            <Link href="/register">
              <UserPlus aria-hidden />
              注册账号
            </Link>
            <Link href="/forgot-password">
              <ShieldCheck aria-hidden />
              忘记密码
            </Link>
          </div>
        )}
      </section>

      <div className="portal-auth-note">
        <ShieldCheck aria-hidden />
        <span>
          {accessDeniedMsg
            ? "访问请求已在门户侧拦截 · 未向第三方应用签发 SSO 权证"
            : "支持自助注册与安全找回 · 登录后自动加载权限权证"}
        </span>
      </div>
    </div>
  );
}
