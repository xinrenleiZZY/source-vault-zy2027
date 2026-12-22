"use client";

/**
 * 个人设置页（所有登录用户可用）：
 *   - 展示当前用户信息
 *   - 修改显示名 / 邮箱
 *   - 修改密码（原密码 + 新密码 + 确认新密码）
 */
import { useEffect, useRef, useState } from "react";
import {
  AlertTriangle,
  AtSign,
  Camera,
  ExternalLink,
  KeyRound,
  Link2,
  Loader2,
  MessageCircle,
  Save,
  ShieldCheck,
  Unlink,
  User as UserIcon,
  UserCog,
} from "lucide-react";
import { api, HttpError } from "@/lib/api";
import { removeToken } from "@/lib/auth";
import type { FeishuBindingStatus } from "@/lib/types";
import { PASSWORD_RULE, validatePassword } from "@/lib/validation";
import { usePortalAuth } from "@/components/PortalAuthProvider";

export default function SettingsPage() {
  const { me, securityNotices, refresh: refreshPortalContext } = usePortalAuth();
  const mustChangePassword = Boolean(me?.must_change_password);
  const weakPassword = securityNotices.some(
    (notice) => notice.code === "PASSWORD_TOO_SHORT"
  );
  const [loading, setLoading] = useState(true);

  // 个人资料
  const [displayName, setDisplayName] = useState("");
  const [email, setEmail] = useState("");
  const [savingInfo, setSavingInfo] = useState(false);

  // 密码
  const [oldPwd, setOldPwd] = useState("");
  const [newPwd, setNewPwd] = useState("");
  const [newPwd2, setNewPwd2] = useState("");
  const [changingPwd, setChangingPwd] = useState(false);

  const [toast, setToast] = useState<{ t: string; m: string } | null>(null);
  const [pwdError, setPwdError] = useState<string | null>(null);
  const [infoError, setInfoError] = useState<string | null>(null);
  const [uploadingAvatar, setUploadingAvatar] = useState(false);
  const [feishu, setFeishu] = useState<FeishuBindingStatus | null>(null);
  const [bindingLoading, setBindingLoading] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const showToast = (t: string, m: string) => {
    setToast({ t, m });
    setTimeout(() => setToast(null), 2600);
  };

  useEffect(() => {
    if (!me) return;
    setDisplayName(me.display_name || "");
    setEmail(me.email || "");
    setLoading(false);
  }, [me]);

  const reloadFeishu = async () => {
    try {
      const status = await api.get<FeishuBindingStatus>("/api/feishu/binding/me");
      setFeishu(status);
    } catch {
      setFeishu(null);
    }
  };

  useEffect(() => {
    void reloadFeishu();
    const result = new URLSearchParams(window.location.search).get("feishu");
    if (result === "bound") showToast("success", "飞书账号已绑定");
    if (result === "error") showToast("danger", "飞书绑定失败，请稍后重试");
    if (result) {
      window.history.replaceState({}, "", window.location.pathname);
    }
  }, []);

  const bindFeishu = async () => {
    if (!feishu?.setup_ready) return;
    setBindingLoading(true);
    try {
      const result = await api.post<{ url: string }>(
        "/api/feishu/binding/me/oauth-url"
      );
      window.location.href = result.url;
    } catch (error) {
      showToast("danger", error instanceof HttpError ? error.message : "无法发起飞书绑定");
      setBindingLoading(false);
    }
  };

  const unbindFeishu = async () => {
    setBindingLoading(true);
    try {
      await api.delete("/api/feishu/binding/me");
      await reloadFeishu();
      showToast("success", "飞书绑定已解除");
    } catch (error) {
      showToast("danger", error instanceof HttpError ? error.message : "解除绑定失败");
    } finally {
      setBindingLoading(false);
    }
  };

  const saveInfo = async () => {
    if (!me) return;
    setSavingInfo(true);
    setInfoError(null);
    try {
      await api.patch("/api/v1/iam/auth/me", {
        display_name: displayName || null,
        email: email || null,
      });
      showToast("success", "个人信息已更新");
      await refreshPortalContext();
    } catch (e) {
      const msg = e instanceof HttpError ? e.message : "更新失败";
      setInfoError(
        msg
      );
    } finally {
      setSavingInfo(false);
    }
  };

  const changePwd = async (e: React.FormEvent) => {
    e.preventDefault();
    setPwdError(null);
    if (!oldPwd || !newPwd) { setPwdError("请填写原密码与新密码"); return; }
    const passwordError = validatePassword(newPwd);
    if (passwordError) { setPwdError(`新密码需为 ${PASSWORD_RULE}`); return; }
    if (newPwd !== newPwd2) { setPwdError("两次输入的新密码不一致"); return; }
    if (newPwd === oldPwd) { setPwdError("新密码不能与原密码相同"); return; }
    setChangingPwd(true);
    try {
      await api.post("/api/auth/change-password", {
        old_password: oldPwd,
        new_password: newPwd,
      });
      removeToken();
      window.location.replace("/login?reason=password_changed");
    } catch (e) {
      setPwdError(e instanceof HttpError ? e.message : "修改失败");
    } finally {
      setChangingPwd(false);
    }
  };

  const handleAvatarUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploadingAvatar(true);
    try {
      const formData = new FormData();
      formData.append("file", file);
      const res = await api.upload<{ avatar_url: string }>("/api/auth/avatar", formData);
      showToast("success", "头像已更新");
      await refreshPortalContext();
    } catch (err) {
      showToast("danger", err instanceof HttpError ? err.message : "上传失败");
    } finally {
      setUploadingAvatar(false);
    }
  };

  if (loading && !me) {
    return (
      <div className="panel hud p-10 text-center animate-fade-in"
           style={{color:"var(--text-muted)"}}>
        <Loader2 className="w-5 h-5 inline-block mr-2 align-[-2px] animate-spin" />
        正在加载…
      </div>
    );
  }

  return (
    <div className="space-y-6 animate-fade-in">
      <div>
        <h1 className="page-title">个人设置</h1>
        <div className="page-subtitle">
          查看账户信息、修改登录密码。
        </div>
      </div>

      {/* 基础信息卡片 */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="panel hud p-6">
          <div className="flex items-center gap-4 mb-5">
            <div className="relative group cursor-pointer" onClick={() => fileInputRef.current?.click()}>
              {me?.avatar_url ? (
                <img
                  src={me.avatar_url}
                  alt="头像"
                  className="w-16 h-16 rounded-2xl object-cover"
                  style={{ boxShadow: "0 8px 24px -8px var(--glow-color)" }}
                />
              ) : (
                <div className="w-16 h-16 rounded-2xl flex items-center justify-center text-2xl font-bold"
                     style={{background:"var(--accent-gradient)", color:"#fff",
                             boxShadow:"0 8px 24px -8px var(--glow-color)"}}>
                  {((me?.display_name || me?.username || "?").slice(0,1)).toUpperCase()}
                </div>
              )}
              <div className="absolute inset-0 rounded-2xl bg-black/40 flex items-center justify-center opacity-0 group-hover:opacity-100 transition-opacity">
                {uploadingAvatar ? (
                  <Loader2 className="w-5 h-5 animate-spin text-white" />
                ) : (
                  <Camera className="w-5 h-5 text-white" />
                )}
              </div>
            </div>
            <input
              ref={fileInputRef}
              type="file"
              accept="image/png,image/jpeg,image/gif,image/webp"
              className="hidden"
              onChange={handleAvatarUpload}
            />
            <div>
              <div className="text-lg font-semibold">{me?.display_name || me?.username}</div>
              <div className="text-xs mt-0.5" style={{color:"var(--text-muted)"}}>
                @{me?.username}
              </div>
              <div className="mt-2 flex flex-wrap gap-1.5">
                {(me?.roles || []).map((r) => (
                  <span key={r} className={`badge ${r==="admin" ? "danger" : "primary"}`}>
                    <ShieldCheck className="w-3 h-3 inline mr-0.5" />
                    {r}
                  </span>
                ))}
              </div>
            </div>
          </div>
          <ul className="text-sm space-y-2 pt-4" style={{borderTop:"1px dashed var(--border-color)"}}>
            <li className="flex items-center gap-2">
              <UserIcon className="w-4 h-4" style={{color:"var(--text-muted)"}} />
              <span style={{color:"var(--text-muted)"}}>用户名：</span>
              <b>{me?.username}</b>
            </li>
            <li className="flex items-center gap-2">
              <AtSign className="w-4 h-4" style={{color:"var(--text-muted)"}} />
              <span style={{color:"var(--text-muted)"}}>邮箱：</span>
              <b>{me?.email || <span style={{color:"var(--text-muted)", fontWeight:400}}>未设置</span>}</b>
            </li>
            <li className="flex items-center gap-2">
              <UserCog className="w-4 h-4" style={{color:"var(--text-muted)"}} />
              <span style={{color:"var(--text-muted)"}}>显示名：</span>
              <b>{me?.display_name || <span style={{color:"var(--text-muted)", fontWeight:400}}>未设置</span>}</b>
            </li>
          </ul>
        </div>

        {/* 编辑资料 */}
        <div className="panel hud p-6 lg:col-span-2">
          <h2 className="text-base font-semibold mb-4 flex items-center gap-2">
            <UserCog className="w-4 h-4" style={{color:"var(--accent-primary)"}} />
            个人信息
          </h2>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <label className="label">显示名</label>
              <input className="input" value={displayName}
                     onChange={(e) => setDisplayName(e.target.value)}
                     placeholder="如：张三" />
            </div>
            <div>
              <label className="label">邮箱</label>
              <input type="email" className="input" value={email}
                     onChange={(e) => setEmail(e.target.value)}
                     placeholder="you@company.com" />
            </div>
          </div>
          {infoError && (
            <div className="mt-4 text-sm px-3 py-2 rounded-lg"
                 style={{
                   background:"color-mix(in srgb, var(--accent-warn) 14%, transparent)",
                   color:"var(--accent-warn)",
                   border:"1px solid color-mix(in srgb, var(--accent-warn) 35%, transparent)",
                 }}>
              {infoError}
            </div>
          )}
          <div className="mt-5 flex justify-end">
            <button type="button" className="btn-primary" onClick={saveInfo} disabled={savingInfo}>
              {savingInfo ? <Loader2 className="w-4 h-4 animate-spin" /> : <Save className="w-4 h-4" />}
              {savingInfo ? "保存中…" : "保存信息"}
            </button>
          </div>
        </div>
      </div>

      {/* 飞书绑定 */}
      <div className="panel hud p-6">
        <div className="flex flex-col md:flex-row md:items-start md:justify-between gap-4">
          <div className="flex items-start gap-3">
            <div
              className="w-11 h-11 rounded-xl flex items-center justify-center shrink-0"
              style={{
                color: feishu?.bound ? "var(--accent-success)" : "var(--accent-primary)",
                background: feishu?.bound
                  ? "color-mix(in srgb, var(--accent-success) 12%, transparent)"
                  : "color-mix(in srgb, var(--accent-primary) 12%, transparent)",
              }}
            >
              <MessageCircle className="w-5 h-5" />
            </div>
            <div>
              <div className="flex items-center gap-2 flex-wrap">
                <h2 className="text-base font-semibold">飞书消息通知</h2>
                <span className={`badge ${feishu?.bound ? "success" : feishu?.oauth_enabled ? "primary" : "warn"}`}>
                  {feishu?.bound ? "已绑定" : feishu?.oauth_enabled ? "可绑定" : "待启用"}
                </span>
              </div>
              <p className="text-sm mt-1" style={{ color: "var(--text-secondary)" }}>
                绑定后，小汇机器人可在虚拟机被请求使用时通过飞书提醒你。
              </p>
              <div className="text-xs mt-2 space-y-1" style={{ color: "var(--text-muted)" }}>
                <div>绑定方案：飞书网页应用 OAuth 2.0，仅保存 open_id / union_id，不保存用户 access token。</div>
                <div className="font-mono break-all">
                  回调地址：{feishu?.redirect_uri || "加载中…"}
                </div>
              </div>
            </div>
          </div>

          <div className="flex items-center gap-2 shrink-0">
            {feishu?.bound ? (
              <>
                <div className="text-right mr-2">
                  <div className="text-sm font-medium">{feishu.feishu_name || "飞书用户"}</div>
                  <div className="text-[11px] font-mono" style={{ color: "var(--text-muted)" }}>
                    {feishu.open_id_masked}
                  </div>
                </div>
                <button
                  type="button"
                  className="btn-ghost"
                  onClick={() => void unbindFeishu()}
                  disabled={bindingLoading}
                >
                  {bindingLoading ? <Loader2 className="w-4 h-4 animate-spin" /> : <Unlink className="w-4 h-4" />}
                  解除绑定
                </button>
              </>
            ) : (
              <button
                type="button"
                className="btn-primary"
                onClick={() => void bindFeishu()}
                disabled={!feishu?.setup_ready || bindingLoading}
                title={feishu?.setup_ready ? "前往飞书授权" : "待飞书开放平台配置 OAuth 回调后开放"}
              >
                {bindingLoading ? (
                  <Loader2 className="w-4 h-4 animate-spin" />
                ) : feishu?.setup_ready ? (
                  <ExternalLink className="w-4 h-4" />
                ) : (
                  <Link2 className="w-4 h-4" />
                )}
                {feishu?.setup_ready ? "绑定飞书" : "绑定飞书（待开放）"}
              </button>
            )}
          </div>
        </div>
        {!feishu?.setup_ready && (
          <div
            className="mt-4 px-3 py-2 rounded-lg text-xs"
            style={{
              color: "var(--text-muted)",
              background: "var(--bg-surface-2)",
              border: "1px solid var(--border-color)",
            }}
          >
            预留：需在飞书开放平台把上述地址加入网页应用重定向 URL，并配置发送机器人消息权限；启用后将自动打开飞书 OAuth 免登授权页。
          </div>
        )}
      </div>

      {/* 修改密码 */}
      <div className="panel hud p-6 settings-password-card">
        <div className="settings-password-head">
          <div>
            <span className="settings-password-kicker">PERSONAL SETTINGS / SECURITY</span>
            <h2>
              <KeyRound aria-hidden />
              修改登录密码
            </h2>
          </div>
          {mustChangePassword ? (
            <div
              className="settings-password-warning is-required"
              role="status"
              title="当前账号必须先修改初始密码"
            >
              <AlertTriangle aria-hidden />
              <span>
                <strong>需要修改初始密码</strong>
                <small>修改后才能访问其他关联系统</small>
              </span>
            </div>
          ) : weakPassword ? (
            <div
              className="settings-password-warning"
              role="status"
              title="当前密码不足 8 位"
            >
              <AlertTriangle aria-hidden />
              <span>
                <strong>密码安全提醒</strong>
                <small>当前密码不足 8 位</small>
              </span>
            </div>
          ) : (
            <span className="settings-security-badge">
              <ShieldCheck aria-hidden />
              ACCOUNT SECURITY
            </span>
          )}
        </div>
        <form onSubmit={changePwd} className="settings-password-form">
          <div className="settings-password-fields">
            <div>
              <label className="label" htmlFor="settings-old-password">原密码 *</label>
              <input
                id="settings-old-password"
                type="password"
                className="input"
                value={oldPwd}
                onChange={(e) => setOldPwd(e.target.value)}
                autoComplete="current-password"
              />
            </div>
            <div>
              <label className="label" htmlFor="settings-new-password">新密码 *</label>
              <input
                id="settings-new-password"
                type="password"
                className="input"
                value={newPwd}
                onChange={(e) => setNewPwd(e.target.value)}
                placeholder={`${PASSWORD_RULE}，请勿使用原密码`}
                autoComplete="new-password"
              />
            </div>
            <div>
              <label className="label" htmlFor="settings-confirm-password">确认新密码 *</label>
              <input
                id="settings-confirm-password"
                type="password"
                className="input"
                value={newPwd2}
                onChange={(e) => setNewPwd2(e.target.value)}
                autoComplete="new-password"
              />
            </div>
          </div>
          {pwdError && (
            <div className="settings-password-error">
              <ShieldCheck aria-hidden />
              <span>{pwdError}</span>
            </div>
          )}
          <div className="settings-password-actions">
            <p>修改成功后，当前账号的全部已登录设备将退出，需要重新登录。</p>
            <button type="submit" className="btn-primary" disabled={changingPwd}>
              {changingPwd ? <Loader2 className="w-4 h-4 animate-spin" /> : <KeyRound className="w-4 h-4" />}
              {changingPwd ? "提交中…" : "修改密码"}
            </button>
          </div>
        </form>
      </div>

      {toast && (
        <div className="toast-wrap">
          <div className={`toast ${toast.t}`}>{toast.m}</div>
        </div>
      )}
    </div>
  );
}
