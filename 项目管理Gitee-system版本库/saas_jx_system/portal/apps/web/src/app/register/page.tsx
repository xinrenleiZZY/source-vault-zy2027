"use client";

/**
 * 注册页：
 *   - 居中玻璃拟态卡片 + 科技风背景（与登录页风格一致）
 *   - 用户名 / 密码 / 确认密码 / 显示名 表单
 *   - 注册成功 → 自动登录 → 跳转 /dashboard
 *   - 底部"已有账户？立即登录"链接
 */
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import {
  ArrowRight,
  Building2,
  CheckCircle2,
  KeyRound,
  Loader2,
  User as UserIcon,
  UserPlus,
  XCircle,
} from "lucide-react";
import { api, HttpError } from "@/lib/api";
import { cacheMe, setToken } from "@/lib/auth";
import type { LoginResponse } from "@/lib/types";
import {
  PASSWORD_RULE,
  USERNAME_RULE,
  validatePassword,
  validateUsername,
} from "@/lib/validation";

interface UsernameCheck {
  state: "idle" | "checking" | "available" | "unavailable" | "invalid";
  message: string;
}

interface RegistrationTenant {
  tenant_id: number;
  tenant_code: string;
  tenant_name: string;
}

export default function RegisterPage() {
  const router = useRouter();

  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [tenantCode, setTenantCode] = useState("");
  const [tenants, setTenants] = useState<RegistrationTenant[]>([]);
  const [loading, setLoading] = useState(false);
  const [jumping, setJumping] = useState(false);
  const [errMsg, setErrMsg] = useState<string | null>(null);
  const [usernameCheck, setUsernameCheck] = useState<UsernameCheck>({
    state: "idle",
    message: "",
  });

  useEffect(() => {
    const value = username.trim();
    if (!value) {
      setUsernameCheck({ state: "idle", message: "" });
      return;
    }
    const formatError = validateUsername(value);
    if (formatError) {
      setUsernameCheck({ state: "invalid", message: formatError });
      return;
    }

    let alive = true;
    setUsernameCheck({ state: "checking", message: "正在检查用户名…" });
    const timer = window.setTimeout(async () => {
      try {
        const result = await api.get<{
          available: boolean;
          valid: boolean;
          message: string;
        }>(`/api/auth/check-username?username=${encodeURIComponent(value)}`, {
          skipAuth: true,
          skipRedirect: true,
        });
        if (!alive) return;
        setUsernameCheck({
          state: result.valid && result.available ? "available" : result.valid ? "unavailable" : "invalid",
          message: result.message,
        });
      } catch {
        if (alive) {
          setUsernameCheck({
            state: "idle",
            message: "暂时无法检查用户名，提交时仍会进行校验",
          });
        }
      }
    }, 400);

    return () => {
      alive = false;
      window.clearTimeout(timer);
    };
  }, [username]);

  useEffect(() => {
    let alive = true;
    void api
      .get<{ items: RegistrationTenant[]; self_registration_enabled: boolean }>(
        "/api/auth/registration-tenants",
        { skipAuth: true, skipRedirect: true }
      )
      .then((result) => {
        if (!alive) return;
        setTenants(result.items || []);
        if (result.items?.length === 1) {
          setTenantCode(result.items[0].tenant_code);
        }
      })
      .catch(() => {
        if (alive) setTenants([]);
      });
    return () => {
      alive = false;
    };
  }, []);

  const onSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrMsg(null);

    if (!username.trim()) {
      setErrMsg("请输入用户名");
      return;
    }
    const usernameError = validateUsername(username);
    if (usernameError) {
      setErrMsg(usernameError);
      return;
    }
    if (usernameCheck.state === "checking") {
      setErrMsg("正在检查用户名，请稍后再试");
      return;
    }
    if (usernameCheck.state === "unavailable") {
      setErrMsg("该用户名已被注册，请更换用户名");
      return;
    }
    if (tenants.length > 1 && !tenantCode) {
      setErrMsg("请选择注册租户");
      return;
    }
    if (!password) {
      setErrMsg("请输入密码");
      return;
    }
    const passwordError = validatePassword(password);
    if (passwordError) {
      setErrMsg(`密码需为 ${PASSWORD_RULE}`);
      return;
    }
    if (password !== confirmPassword) {
      setErrMsg("两次输入的密码不一致");
      return;
    }

    setLoading(true);
    try {
      const res = await api.post<LoginResponse>(
        "/api/auth/register",
        {
          username: username.trim(),
          password,
          display_name: displayName.trim() || undefined,
          tenant_code: tenantCode || undefined,
        },
        { skipAuth: true, skipRedirect: true }
      );
      setToken(res.access_token, res.expires_in);
      cacheMe({
        id: res.user.id,
        username: res.user.username,
        display_name: res.user.display_name ?? null,
        email: null,
        avatar_url: res.user.avatar_url ?? null,
        roles: res.user.roles,
      });
      // 整页跳转（而非 router.replace 软跳转）：目标页由服务端直接渲染，
      // 不依赖 RSC 数据包，避免「已注册成功却卡在注册页」。
      setJumping(true);
      window.location.replace("/approval/initiated");
      return; // 正在整页跳转，不再复位 loading
    } catch (err) {
      const msg =
        err instanceof HttpError
          ? err.message
          : err instanceof Error
          ? err.message
          : "注册失败";
      setErrMsg(msg);
      setJumping(false);
      setLoading(false);
    }
  };

  return (
    <div className="portal-auth-content portal-register-content">
      <div className="portal-auth-heading">
        <div className="portal-auth-eyebrow">
          <span />
          ACCOUNT CREATION / 自助注册
        </div>
        <h1>创建账户</h1>
        <p>REGISTER PORTAL ACCOUNT</p>
      </div>

      <section className="portal-auth-panel">
        <span aria-hidden className="portal-auth-panel-corner is-a" />
        <span aria-hidden className="portal-auth-panel-corner is-b" />

        <div className="portal-auth-panel-meta">
          <span><i /> CREATE ACCOUNT</span>
          <span>IDENTITY / NEW</span>
        </div>

        <form onSubmit={onSubmit} className="portal-auth-form portal-auth-form-compact">
          <div className="portal-auth-field">
            <label htmlFor="register-username">
              <span>01</span>
              用户名
              <em>USERNAME</em>
            </label>
            <div className="portal-auth-input-wrap">
              <UserIcon aria-hidden />
              <input
                id="register-username"
                className="portal-auth-input"
                placeholder="请输入用户名"
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                autoComplete="username"
                autoFocus
                required
                aria-invalid={usernameCheck.state === "invalid" || usernameCheck.state === "unavailable"}
              />
            </div>
            <div
              className={`portal-auth-field-help ${
                usernameCheck.state === "available"
                  ? "is-success"
                  : usernameCheck.state === "invalid" || usernameCheck.state === "unavailable"
                  ? "is-error"
                  : usernameCheck.state === "checking"
                  ? "is-checking"
                  : ""
              }`}
            >
              {usernameCheck.state === "checking" ? (
                <Loader2 className="animate-spin" aria-hidden />
              ) : usernameCheck.state === "available" ? (
                <CheckCircle2 aria-hidden />
              ) : usernameCheck.state === "invalid" || usernameCheck.state === "unavailable" ? (
                <XCircle aria-hidden />
              ) : (
                <i />
              )}
              <span>{usernameCheck.message || `用户名规则：${USERNAME_RULE}`}</span>
            </div>
          </div>

          <div className="portal-auth-field">
            <label htmlFor="register-tenant">
              <span>02</span>
              注册租户
              <em>TENANT</em>
            </label>
            <div className="portal-auth-input-wrap">
              <Building2 aria-hidden />
              <select
                id="register-tenant"
                className="portal-auth-input"
                value={tenantCode}
                onChange={(event) => setTenantCode(event.target.value)}
                required={tenants.length > 1}
                disabled={tenants.length === 1}
              >
                {tenants.length !== 1 ? (
                  <option value="">请选择租户</option>
                ) : null}
                {tenants.map((tenant) => (
                  <option key={tenant.tenant_id} value={tenant.tenant_code}>
                    {tenant.tenant_name} ({tenant.tenant_code})
                  </option>
                ))}
              </select>
            </div>
            {tenants.length === 0 ? (
              <div className="portal-auth-field-help is-error">
                <XCircle aria-hidden />
                <span>暂无可注册租户</span>
              </div>
            ) : null}
          </div>

          <div className="portal-auth-field">
            <label htmlFor="register-display-name">
              <span>03</span>
              显示名
              <em>DISPLAY NAME</em>
            </label>
            <div className="portal-auth-input-wrap">
              <UserPlus aria-hidden />
              <input
                id="register-display-name"
                className="portal-auth-input"
                placeholder="选填，默认为用户名"
                value={displayName}
                onChange={(e) => setDisplayName(e.target.value)}
                autoComplete="name"
              />
            </div>
          </div>

          <div className="portal-auth-field">
            <label htmlFor="register-password">
              <span>04</span>
              密码
              <em>PASSWORD</em>
            </label>
            <div className="portal-auth-input-wrap">
              <KeyRound aria-hidden />
              <input
                id="register-password"
                type="password"
                className="portal-auth-input"
                placeholder="请输入 8～24 位密码"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                autoComplete="new-password"
                required
                aria-describedby="register-password-rule"
              />
            </div>
            <div id="register-password-rule" className="portal-auth-field-help">
              <i />
              <span>密码长度需为 {PASSWORD_RULE}</span>
            </div>
          </div>

          <div className="portal-auth-field">
            <label htmlFor="register-confirm-password">
              <span>05</span>
              确认密码
              <em>CONFIRM</em>
            </label>
            <div className="portal-auth-input-wrap">
              <KeyRound aria-hidden />
              <input
                id="register-confirm-password"
                type="password"
                className="portal-auth-input"
                placeholder="再次输入密码"
                value={confirmPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
                autoComplete="new-password"
                required
              />
            </div>
          </div>

          {errMsg && (
            <div className="portal-auth-inline-notice is-error" role="alert">
              <XCircle aria-hidden />
              <span>{errMsg}</span>
            </div>
          )}

          <button
            type="submit"
            className="portal-auth-submit"
            disabled={
              loading ||
              jumping ||
              usernameCheck.state === "checking" ||
              usernameCheck.state === "invalid" ||
              usernameCheck.state === "unavailable" ||
              tenants.length === 0 ||
              (tenants.length > 1 && !tenantCode)
            }
          >
            <span className="portal-auth-submit-icon">
              {loading || jumping ? (
                <Loader2 className="animate-spin" aria-hidden />
              ) : (
                <UserPlus aria-hidden />
              )}
            </span>
            <span className="portal-auth-submit-copy">
              <strong>
                {jumping ? "正在进入门户" : loading ? "正在创建账户" : "注册并进入门户"}
              </strong>
              <small>
                {jumping ? "OPENING PORTAL" : loading ? "CREATING ACCOUNT" : "CREATE ACCOUNT"}
              </small>
            </span>
            <ArrowRight aria-hidden />
          </button>
        </form>

        <div className="portal-auth-back">
          <button type="button" onClick={() => router.push("/login")}>
            已有账户，返回登录
          </button>
        </div>
      </section>
    </div>
  );
}
