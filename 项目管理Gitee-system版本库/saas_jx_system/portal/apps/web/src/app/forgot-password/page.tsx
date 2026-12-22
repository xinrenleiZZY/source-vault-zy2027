"use client";

/**
 * 忘记密码：
 *   1. 输入账号，查询已绑定的邮箱 / 飞书渠道
 *   2. 选择渠道收取 6 位验证码
 *   3. 验证码校验通过后设置新密码
 */
import Link from "next/link";
import { useEffect, useState } from "react";
import {
  ArrowLeft,
  CheckCircle2,
  KeyRound,
  Loader2,
  Mail,
  MessageCircle,
  ShieldCheck,
  User as UserIcon,
} from "lucide-react";
import { api, HttpError } from "@/lib/api";
import { removeToken } from "@/lib/auth";
import { PASSWORD_RULE, validatePassword } from "@/lib/validation";

type ChannelType = "email" | "feishu";

interface ResetChannel {
  type: ChannelType;
  label: string;
  target: string;
}

interface ChannelResponse {
  username: string;
  can_reset: boolean;
  channels: ResetChannel[];
  message: string;
}

interface SendCodeResponse {
  ok: boolean;
  channel: ChannelType;
  target: string;
  expires_in: number;
  resend_after: number;
}

export default function ForgotPasswordPage() {
  const [step, setStep] = useState<"lookup" | "verify" | "done">("lookup");
  const [username, setUsername] = useState("");
  const [channels, setChannels] = useState<ResetChannel[]>([]);
  const [selectedChannel, setSelectedChannel] = useState<ResetChannel | null>(null);
  const [sendingChannel, setSendingChannel] = useState<ChannelType | null>(null);
  const [cooldown, setCooldown] = useState(0);
  const [code, setCode] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [lookingUp, setLookingUp] = useState(false);
  const [resetting, setResetting] = useState(false);
  const [errMsg, setErrMsg] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  useEffect(() => {
    if (cooldown <= 0) return;
    const timer = window.setTimeout(() => {
      setCooldown((value) => Math.max(0, value - 1));
    }, 1000);
    return () => window.clearTimeout(timer);
  }, [cooldown]);

  const lookupChannels = async (event: React.FormEvent) => {
    event.preventDefault();
    setErrMsg(null);
    setNotice(null);
    if (!username.trim()) {
      setErrMsg("请输入用户名");
      return;
    }
    setLookingUp(true);
    try {
      const result = await api.post<ChannelResponse>(
        "/api/auth/forgot-password/channels",
        { username: username.trim() },
        { skipAuth: true, skipRedirect: true }
      );
      setUsername(result.username);
      setChannels(result.channels);
      if (!result.can_reset || result.channels.length === 0) {
        setErrMsg(
          result.message ||
            "该账号未绑定邮箱或飞书，无法自助找回密码，请联系管理员重置"
        );
        return;
      }
      setStep("verify");
    } catch (error) {
      setErrMsg(
        error instanceof HttpError
          ? error.message
          : error instanceof Error
          ? error.message
          : "账号查询失败"
      );
    } finally {
      setLookingUp(false);
    }
  };

  const sendCode = async (channel: ResetChannel) => {
    if (sendingChannel) return;
    setErrMsg(null);
    setNotice(null);
    setSendingChannel(channel.type);
    try {
      const result = await api.post<SendCodeResponse>(
        "/api/auth/forgot-password/send-code",
        { username, channel: channel.type },
        { skipAuth: true, skipRedirect: true }
      );
      const selected = { ...channel, target: result.target };
      setSelectedChannel(selected);
      setCooldown(result.resend_after);
      setCode("");
      setNotice(
        `验证码已发送至${selected.target}，${Math.ceil(result.expires_in / 60)} 分钟内有效`
      );
    } catch (error) {
      setErrMsg(
        error instanceof HttpError
          ? error.message
          : error instanceof Error
          ? error.message
          : "验证码发送失败"
      );
    } finally {
      setSendingChannel(null);
    }
  };

  const resetPassword = async (event: React.FormEvent) => {
    event.preventDefault();
    setErrMsg(null);
    if (!selectedChannel) {
      setErrMsg("请先选择渠道并获取验证码");
      return;
    }
    if (!/^\d{6}$/.test(code)) {
      setErrMsg("请输入 6 位数字验证码");
      return;
    }
    const passwordError = validatePassword(newPassword);
    if (passwordError) {
      setErrMsg(`新密码需为 ${PASSWORD_RULE}`);
      return;
    }
    if (newPassword !== confirmPassword) {
      setErrMsg("两次输入的新密码不一致");
      return;
    }

    setResetting(true);
    try {
      await api.post(
        "/api/auth/forgot-password/reset",
        {
          username,
          channel: selectedChannel.type,
          code,
          new_password: newPassword,
        },
        { skipAuth: true, skipRedirect: true }
      );
      removeToken();
      setStep("done");
    } catch (error) {
      setErrMsg(
        error instanceof HttpError
          ? error.message
          : error instanceof Error
          ? error.message
          : "密码重置失败"
      );
    } finally {
      setResetting(false);
    }
  };

  const restart = () => {
    setStep("lookup");
    setChannels([]);
    setSelectedChannel(null);
    setCode("");
    setNewPassword("");
    setConfirmPassword("");
    setCooldown(0);
    setErrMsg(null);
    setNotice(null);
  };

  return (
    <div className="portal-auth-content portal-forgot-content">
      <div className="portal-auth-heading">
        <div className="portal-auth-eyebrow">
          <span />
          ACCOUNT RECOVERY / 安全找回
        </div>
        <h1>忘记密码</h1>
        <p>RECOVER PORTAL ACCESS</p>
      </div>

      <section className="portal-auth-panel">
        <span aria-hidden className="portal-auth-panel-corner is-a" />
        <span aria-hidden className="portal-auth-panel-corner is-b" />

        <div className="portal-auth-panel-meta">
          <span><i /> PASSWORD RECOVERY</span>
          <span>VERIFY / RESET</span>
        </div>

        <div className="portal-auth-progress">
          <span className={step === "lookup" ? "is-active" : "is-done"}>01 验证账号</span>
          <span className={step === "verify" ? "is-active" : step === "done" ? "is-done" : ""}>02 验证身份</span>
          <span className={step === "done" ? "is-done" : ""}>03 重置密码</span>
        </div>

        {step === "done" ? (
          <div className="portal-auth-success">
            <div className="portal-auth-success-orb">
              <CheckCircle2 aria-hidden />
            </div>
            <h2>密码已重置</h2>
            <p>所有已登录设备已退出，请使用新密码重新登录。</p>
            <Link href="/login?reason=password_reset" className="portal-auth-submit">
              <span className="portal-auth-submit-icon">
                <ArrowLeft aria-hidden />
              </span>
              <span className="portal-auth-submit-copy">
                <strong>返回登录</strong>
                <small>BACK TO SIGN IN</small>
              </span>
              <ShieldCheck aria-hidden />
            </Link>
          </div>
        ) : step === "lookup" ? (
          <form onSubmit={lookupChannels} className="portal-auth-form portal-auth-form-compact">
            <div className="portal-auth-field">
              <label htmlFor="forgot-username">
                <span>01</span>
                用户名
                <em>USERNAME</em>
              </label>
              <div className="portal-auth-input-wrap">
                <UserIcon aria-hidden />
                <input
                  id="forgot-username"
                  className="portal-auth-input"
                  placeholder="请输入需要找回密码的账号"
                  value={username}
                  onChange={(event) => setUsername(event.target.value)}
                  autoComplete="username"
                  autoFocus
                  required
                />
              </div>
              <div className="portal-auth-field-help">
                <i />
                <span>通过已绑定的邮箱或飞书验证身份</span>
              </div>
            </div>

            {errMsg && <ErrorNotice message={errMsg} />}

            <button type="submit" className="portal-auth-submit" disabled={lookingUp}>
              <span className="portal-auth-submit-icon">
                {lookingUp ? (
                  <Loader2 className="animate-spin" aria-hidden />
                ) : (
                  <ShieldCheck aria-hidden />
                )}
              </span>
              <span className="portal-auth-submit-copy">
                <strong>{lookingUp ? "正在查询账号" : "下一步"}</strong>
                <small>{lookingUp ? "LOOKING UP ACCOUNT" : "VERIFY ACCOUNT"}</small>
              </span>
              <ArrowLeft aria-hidden style={{ transform: "rotate(180deg)" }} />
            </button>
          </form>
        ) : (
          <form onSubmit={resetPassword} className="portal-auth-form portal-auth-form-compact">
            <div className="portal-auth-account-line">
              <span>找回账号：<strong>{username}</strong></span>
              <button type="button" onClick={restart}>更换账号</button>
            </div>

            <div className="portal-auth-field">
              <label>
                <span>02</span>
                选择验证码接收渠道
                <em>CHANNEL</em>
              </label>
              <div className="portal-auth-channels">
                {channels.map((channel) => {
                  const selected = selectedChannel?.type === channel.type;
                  const sending = sendingChannel === channel.type;
                  const waiting = selected && cooldown > 0;
                  return (
                    <button
                      key={channel.type}
                      type="button"
                      className={`portal-auth-channel ${selected ? "is-selected" : ""}`}
                      onClick={() => void sendCode(channel)}
                      disabled={sendingChannel !== null || waiting}
                    >
                      <span className={`portal-auth-channel-icon ${channel.type === "feishu" ? "is-feishu" : ""}`}>
                        {channel.type === "email" ? <Mail aria-hidden /> : <MessageCircle aria-hidden />}
                      </span>
                      <span className="portal-auth-channel-copy">
                        <strong>{channel.label}</strong>
                        <small>{channel.target}</small>
                      </span>
                      <span className="portal-auth-channel-action">
                        {sending ? (
                          <Loader2 className="animate-spin" aria-hidden />
                        ) : waiting ? (
                          `${cooldown}s 后重发`
                        ) : selected ? (
                          "重新发送"
                        ) : (
                          "发送验证码"
                        )}
                      </span>
                    </button>
                  );
                })}
              </div>
            </div>

            {notice && (
              <div className="portal-auth-inline-notice is-success">
                <CheckCircle2 aria-hidden />
                <span>{notice}</span>
              </div>
            )}

            <div className="portal-auth-field">
              <label htmlFor="forgot-code">
                <span>03</span>
                6 位验证码
                <em>VERIFY CODE</em>
              </label>
              <div className="portal-auth-input-wrap">
                <input
                  id="forgot-code"
                  className="portal-auth-input portal-auth-code-input"
                  value={code}
                  onChange={(event) => setCode(event.target.value.replace(/\D/g, "").slice(0, 6))}
                  placeholder="000000"
                  inputMode="numeric"
                  autoComplete="one-time-code"
                  maxLength={6}
                  required
                />
              </div>
            </div>

            <div className="portal-auth-field">
              <label htmlFor="forgot-new-password">
                <span>04</span>
                新密码
                <em>NEW PASSWORD</em>
              </label>
              <div className="portal-auth-input-wrap">
                <KeyRound aria-hidden />
                <input
                  id="forgot-new-password"
                  type="password"
                  className="portal-auth-input"
                  placeholder={`请输入 ${PASSWORD_RULE}`}
                  value={newPassword}
                  onChange={(event) => setNewPassword(event.target.value)}
                  autoComplete="new-password"
                  required
                />
              </div>
            </div>

            <div className="portal-auth-field">
              <label htmlFor="forgot-confirm-password">
                <span>05</span>
                确认新密码
                <em>CONFIRM</em>
              </label>
              <div className="portal-auth-input-wrap">
                <KeyRound aria-hidden />
                <input
                  id="forgot-confirm-password"
                  type="password"
                  className="portal-auth-input"
                  placeholder={`再次输入 ${PASSWORD_RULE}密码`}
                  value={confirmPassword}
                  onChange={(event) => setConfirmPassword(event.target.value)}
                  autoComplete="new-password"
                  required
                />
              </div>
              <div className="portal-auth-field-help">
                <i />
                <span>新密码长度需为 {PASSWORD_RULE}，且不能与当前密码相同</span>
              </div>
            </div>

            {errMsg && <ErrorNotice message={errMsg} />}

            <button
              type="submit"
              className="portal-auth-submit"
              disabled={resetting || !selectedChannel}
            >
              <span className="portal-auth-submit-icon">
                {resetting ? (
                  <Loader2 className="animate-spin" aria-hidden />
                ) : (
                  <ShieldCheck aria-hidden />
                )}
              </span>
              <span className="portal-auth-submit-copy">
                <strong>{resetting ? "正在重置密码" : "验证并重置密码"}</strong>
                <small>{resetting ? "RESETTING PASSWORD" : "RESET PASSWORD"}</small>
              </span>
              <CheckCircle2 aria-hidden />
            </button>
          </form>
        )}

        {step !== "done" && (
          <div className="portal-auth-back">
            <Link href="/login">
              <ArrowLeft aria-hidden />
              返回登录
            </Link>
          </div>
        )}
      </section>
    </div>
  );
}

function ErrorNotice({ message }: { message: string }) {
  return (
    <div className="portal-auth-inline-notice is-error" role="alert">
      <ShieldCheck aria-hidden />
      <span>{message}</span>
    </div>
  );
}
