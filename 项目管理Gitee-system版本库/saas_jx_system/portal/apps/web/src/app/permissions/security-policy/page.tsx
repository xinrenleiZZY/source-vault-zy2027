"use client";

import { useEffect, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Clock3,
  KeyRound,
  Loader2,
  Save,
  ShieldCheck,
} from "lucide-react";

import {
  securityCenterApi,
  type SecurityPolicy,
} from "@/lib/security-center";

type EditablePolicy = Pick<
  SecurityPolicy,
  | "enforce_initial_password"
  | "password_min_length"
  | "password_max_length"
  | "password_expire_days"
  | "user_lock_failures"
  | "ip_lock_failures"
  | "user_lock_minutes"
  | "ip_lock_minutes"
  | "reminder_channels"
>;

const FALLBACK: EditablePolicy = {
  enforce_initial_password: true,
  password_min_length: 8,
  password_max_length: 24,
  password_expire_days: null,
  user_lock_failures: 5,
  ip_lock_failures: 20,
  user_lock_minutes: 15,
  ip_lock_minutes: 10,
  reminder_channels: ["banner", "inbox"],
};

export default function SecurityPolicyPage() {
  const [policy, setPolicy] = useState<EditablePolicy>(FALLBACK);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState<{
    tone: "success" | "error";
    text: string;
  } | null>(null);

  useEffect(() => {
    void (async () => {
      try {
        const result = await securityCenterApi.policy();
        setPolicy({
          enforce_initial_password: result.enforce_initial_password,
          password_min_length: result.password_min_length,
          password_max_length: result.password_max_length,
          password_expire_days: result.password_expire_days,
          user_lock_failures: result.user_lock_failures,
          ip_lock_failures: result.ip_lock_failures,
          user_lock_minutes: result.user_lock_minutes,
          ip_lock_minutes: result.ip_lock_minutes,
          reminder_channels: result.reminder_channels || ["banner", "inbox"],
        });
      } catch (reason) {
        setMessage({
          tone: "error",
          text: reason instanceof Error ? reason.message : "安全策略加载失败",
        });
      } finally {
        setLoading(false);
      }
    })();
  }, []);

  const setNumber = (
    key: keyof EditablePolicy,
    value: string,
    optional = false
  ) => {
    setPolicy((current) => ({
      ...current,
      [key]: value === "" && optional ? null : Number(value),
    }));
  };

  const toggleChannel = (channel: string) => {
    if (channel === "banner") return;
    setPolicy((current) => ({
      ...current,
      reminder_channels: current.reminder_channels.includes(channel)
        ? current.reminder_channels.filter((item) => item !== channel)
        : [...current.reminder_channels, channel],
    }));
  };

  const save = async () => {
    setSaving(true);
    setMessage(null);
    try {
      await securityCenterApi.updatePolicy({
        ...policy,
        tenant_id: null,
        status: "enabled",
        is_default: false,
      });
      setMessage({ tone: "success", text: "安全策略已保存" });
    } catch (reason) {
      setMessage({
        tone: "error",
        text: reason instanceof Error ? reason.message : "保存失败",
      });
    } finally {
      setSaving(false);
    }
  };

  if (loading) {
    return (
      <div className="skill-center-card">
        <div className="skill-center-empty">
          <span className="inline-flex items-center gap-2">
            <Loader2 className="h-4 w-4 animate-spin" />
            正在读取安全策略…
          </span>
        </div>
      </div>
    );
  }

  return (
    <div className="skill-center-page">
      <div className="skill-center-heading">
        <div>
          <div className="skill-center-eyebrow">Security Policy</div>
          <h1>安全策略</h1>
          <p>统一配置密码和登录失败策略，安全底线不可关闭。</p>
        </div>
        <button
          type="button"
          className="btn-primary"
          disabled={saving}
          onClick={() => void save()}
        >
          {saving ? (
            <Loader2 className="h-4 w-4 animate-spin" />
          ) : (
            <Save className="h-4 w-4" />
          )}
          保存策略
        </button>
      </div>

      {message ? (
        <div
          className={message.tone === "error" ? "skill-center-alert" : "skill-center-card p-3"}
          style={
            message.tone === "success"
              ? {
                  color: "var(--accent-success)",
                  borderColor:
                    "color-mix(in srgb, var(--accent-success) 35%, var(--border-color))",
                }
              : undefined
          }
        >
          {message.tone === "success" ? (
            <CheckCircle2 className="mr-2 inline h-4 w-4" />
          ) : null}
          {message.text}
        </div>
      ) : null}

      <div className="skill-center-two-column">
        <section className="skill-center-card">
          <div className="skill-center-card-head">
            <div>
              <h2>密码策略</h2>
              <p>初始密码强制修改是安全底线，不允许关闭。</p>
            </div>
            <KeyRound className="h-5 w-5 text-[color:var(--accent-primary)]" />
          </div>
          <div className="grid gap-4 p-5 sm:grid-cols-2">
            <div className="rounded-xl border border-[color:var(--border-color)] px-4 py-3 sm:col-span-2">
              <label className="flex items-center gap-3 text-sm font-semibold text-[color:var(--text-primary)]">
                <input type="checkbox" checked disabled />
                必须修改初始密码
              </label>
              <p className="mt-2 text-xs text-[color:var(--text-muted)]">
                初始密码账户禁止访问业务系统，并禁止签发第三方 SSO code。
              </p>
            </div>
            <Field label="密码最小长度">
              <input
                type="number"
                min={8}
                max={24}
                className="input"
                value={policy.password_min_length}
                onChange={(event) =>
                  setNumber("password_min_length", event.target.value)
                }
              />
            </Field>
            <Field label="密码最大长度">
              <input
                type="number"
                min={8}
                max={24}
                className="input"
                value={policy.password_max_length}
                onChange={(event) =>
                  setNumber("password_max_length", event.target.value)
                }
              />
            </Field>
            <Field label="密码过期天数（留空不过期）">
              <input
                type="number"
                min={1}
                max={3650}
                className="input"
                value={policy.password_expire_days ?? ""}
                placeholder="例如 180"
                onChange={(event) =>
                  setNumber("password_expire_days", event.target.value, true)
                }
              />
            </Field>
          </div>
        </section>

        <section className="skill-center-card">
          <div className="skill-center-card-head">
            <div>
              <h2>登录失败锁定</h2>
              <p>高频失败由 Redis 实时拦截，累计到阈值后进入事件中心。</p>
            </div>
            <Clock3 className="h-5 w-5 text-[color:var(--accent-warn)]" />
          </div>
          <div className="grid gap-4 p-5 sm:grid-cols-2">
            <Field label="用户失败次数">
              <input
                type="number"
                min={3}
                className="input"
                value={policy.user_lock_failures}
                onChange={(event) =>
                  setNumber("user_lock_failures", event.target.value)
                }
              />
            </Field>
            <Field label="用户锁定时长（分钟）">
              <input
                type="number"
                min={1}
                className="input"
                value={policy.user_lock_minutes}
                onChange={(event) =>
                  setNumber("user_lock_minutes", event.target.value)
                }
              />
            </Field>
            <Field label="IP 失败次数">
              <input
                type="number"
                min={5}
                className="input"
                value={policy.ip_lock_failures}
                onChange={(event) =>
                  setNumber("ip_lock_failures", event.target.value)
                }
              />
            </Field>
            <Field label="IP 锁定时长（分钟）">
              <input
                type="number"
                min={1}
                className="input"
                value={policy.ip_lock_minutes}
                onChange={(event) =>
                  setNumber("ip_lock_minutes", event.target.value)
                }
              />
            </Field>
          </div>
        </section>
      </div>

      <section className="skill-center-card">
        <div className="skill-center-card-head">
          <div>
            <h2>密码提醒渠道</h2>
            <p>门户一级横幅为安全底线，始终启用。</p>
          </div>
          <ShieldCheck className="h-5 w-5 text-[color:var(--accent-success)]" />
        </div>
        <div className="grid gap-3 p-5 sm:grid-cols-3">
          {[
            ["banner", "门户安全横幅", "全局顶部持续提醒"],
            ["inbox", "通知中心", "保留可查看的完整通知"],
            ["feishu", "飞书通知", "已绑定飞书时同步提醒"],
          ].map(([value, title, note]) => (
            <label
              key={value}
              className="flex cursor-pointer gap-3 rounded-xl border border-[color:var(--border-color)] p-4"
            >
              <input
                type="checkbox"
                checked={policy.reminder_channels.includes(value)}
                disabled={value === "banner"}
                onChange={() => toggleChannel(value)}
              />
              <span>
                <strong className="block text-sm text-[color:var(--text-primary)]">
                  {title}
                </strong>
                <small className="mt-1 block text-xs text-[color:var(--text-muted)]">
                  {note}
                </small>
              </span>
            </label>
          ))}
        </div>
      </section>

      <div className="flex items-start gap-2 rounded-xl border border-[color:var(--border-color)] bg-[color:var(--bg-surface)] p-4 text-xs leading-6 text-[color:var(--text-muted)]">
        <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-[color:var(--accent-warn)]" />
        最小密码长度 8 位和初始密码强制修改属于平台安全底线，即使策略数据被修改，服务端仍会按底线执行。
      </div>
    </div>
  );
}

function Field({
  label,
  children,
}: {
  label: string;
  children: React.ReactNode;
}) {
  return (
    <label>
      <span className="label">{label}</span>
      {children}
    </label>
  );
}
