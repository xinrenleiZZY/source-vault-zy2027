"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Loader2,
  RefreshCw,
  ShieldAlert,
  Unlock,
  X,
} from "lucide-react";

import {
  securityCenterApi,
  type SecurityCase,
} from "@/lib/security-center";
import { formatDateTime } from "@/lib/types";

const CASE_LABELS: Record<string, string> = {
  login_user_locked: "账户登录锁定",
  login_ip_locked: "IP 登录锁定",
  refresh_token_reuse: "Refresh Token 重用",
  session_revoked: "会话撤销",
  initial_password_bypass: "初始密码绕过尝试",
  third_party_denied: "第三方访问拒绝",
  employee_profile_identity_violation: "违规获取他人员工档案资料",
};

function employeeProfileViolationDetail(item: SecurityCase): string | null {
  if (item.case_type !== "employee_profile_identity_violation") return null;
  const metadata = item.metadata || {};
  const attemptedName = String(metadata.attempted_real_name || "—");
  const currentBinding = (
    metadata.current_binding &&
    typeof metadata.current_binding === "object"
      ? (metadata.current_binding as Record<string, unknown>)
      : null
  );
  const confirmedHistory = Array.isArray(metadata.confirmed_history)
    ? metadata.confirmed_history
    : [];
  const confirmedNames = [
    ...(currentBinding?.real_name ? [String(currentBinding.real_name)] : []),
    ...confirmedHistory.map((value) =>
      value && typeof value === "object"
        ? String((value as Record<string, unknown>).real_name || "")
        : ""
    ),
  ].filter(Boolean);
  const flow = String(metadata.flow || "");
  const flowText =
    flow === "change_while_bound"
      ? "已绑定状态下尝试更换姓名"
      : flow === "rebind_different_employee"
      ? "解绑后尝试确认其他员工"
      : "更换员工档案资料";
  const original = [...new Set(confirmedNames)].join("、") || "—";
  return `尝试获取：${attemptedName}；原确认员工：${original}；场景：${flowText}`;
}

export default function SecurityEventsPage() {
  const [items, setItems] = useState<SecurityCase[]>([]);
  const [status, setStatus] = useState("open");
  const [severity, setSeverity] = useState("");
  const [query, setQuery] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [action, setAction] = useState<{
    item: SecurityCase;
    kind: "unlock" | "resolve";
  } | null>(null);
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const params = new URLSearchParams({ limit: "300" });
      if (status) params.set("status", status);
      if (severity) params.set("severity", severity);
      if (query.trim()) params.set("query", query.trim());
      setItems(await securityCenterApi.events(params));
      setError(null);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "安全事件加载失败");
    } finally {
      setLoading(false);
    }
  }, [query, severity, status]);

  useEffect(() => {
    void load();
  }, [load]);

  const summary = useMemo(
    () => ({
      open: items.filter((item) => item.status === "open").length,
      locked: items.filter(
        (item) =>
          item.status === "open" &&
          ["login_user_locked", "login_ip_locked"].includes(item.case_type)
      ).length,
      resolved: items.filter((item) => item.status === "resolved").length,
      expired: items.filter((item) => item.status === "expired").length,
    }),
    [items]
  );

  const submitAction = async () => {
    if (!action || !reason.trim()) return;
    setBusy(true);
    try {
      if (action.kind === "unlock") {
        await securityCenterApi.unlock(
          action.item.target_type as "user" | "ip",
          action.item.target_id,
          reason.trim()
        );
      } else {
        await securityCenterApi.resolve(action.item.id, reason.trim());
      }
      setAction(null);
      setReason("");
      await load();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "事件处理失败");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="skill-center-page">
      <div className="skill-center-heading">
        <div>
          <div className="skill-center-eyebrow">Security Cases</div>
          <h1>安全事件中心</h1>
          <p>统一查看风险名单、登录锁定、异常事件和管理员处置记录。</p>
        </div>
        <button
          type="button"
          className="btn-ghost"
          disabled={loading}
          onClick={() => void load()}
        >
          <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} />
          刷新
        </button>
      </div>

      {error ? <div className="skill-center-alert">{error}</div> : null}

      <div className="skill-center-kpi-grid">
        <SummaryCard
          label="当前打开"
          value={summary.open}
          note="需要关注的安全事件"
          icon={<ShieldAlert className="h-5 w-5" />}
          tone="tone-violet"
        />
        <SummaryCard
          label="登录锁定名单"
          value={summary.locked}
          note="账户与 IP 临时锁定"
          icon={<Unlock className="h-5 w-5" />}
          tone="tone-amber"
        />
        <SummaryCard
          label="已处理"
          value={summary.resolved}
          note="已由管理员闭环"
          icon={<CheckCircle2 className="h-5 w-5" />}
          tone="tone-green"
        />
        <SummaryCard
          label="自动过期"
          value={summary.expired}
          note="到期自动解除"
          icon={<AlertTriangle className="h-5 w-5" />}
        />
      </div>

      <div className="skill-center-toolbar">
        <label className="skill-center-field">
          <span>状态</span>
          <select
            className="select"
            value={status}
            onChange={(event) => setStatus(event.target.value)}
          >
            <option value="open">待处理</option>
            <option value="resolved">已处理</option>
            <option value="expired">已过期</option>
            <option value="">全部</option>
          </select>
        </label>
        <label className="skill-center-field">
          <span>级别</span>
          <select
            className="select"
            value={severity}
            onChange={(event) => setSeverity(event.target.value)}
          >
            <option value="">全部</option>
            <option value="critical">严重</option>
            <option value="error">错误</option>
            <option value="warning">警告</option>
            <option value="info">信息</option>
          </select>
        </label>
        <label className="skill-center-field grow">
          <span>搜索</span>
          <input
            className="input"
            value={query}
            placeholder="事件编号、账户、IP 或原因"
            onChange={(event) => setQuery(event.target.value)}
          />
        </label>
      </div>

      <div className="skill-center-table-wrap">
        <table className="skill-center-table">
          <thead>
            <tr>
              <th>事件 / 时间</th>
              <th>类型</th>
              <th>目标</th>
              <th>原因</th>
              <th>状态</th>
              <th>到期 / 处理</th>
              <th className="text-right">操作</th>
            </tr>
          </thead>
          <tbody>
            {loading ? (
              <tr>
                <td colSpan={7}>
                  <div className="skill-center-empty">
                    <Loader2 className="mx-auto h-5 w-5 animate-spin" />
                  </div>
                </td>
              </tr>
            ) : items.length === 0 ? (
              <tr>
                <td colSpan={7}>
                  <div className="skill-center-empty">暂无安全事件</div>
                </td>
              </tr>
            ) : (
              items.map((item) => (
                <tr key={item.id}>
                  <td>
                    <div className="skill-center-primary-cell font-mono">
                      {item.case_no}
                    </div>
                    <div className="skill-center-muted mt-1">
                      {formatDateTime(item.occurred_at, { seconds: true })}
                    </div>
                  </td>
                  <td>{CASE_LABELS[item.case_type] || item.case_type}</td>
                  <td>
                    <div className="skill-center-primary-cell">
                      {item.target_label || item.target_id}
                    </div>
                    <div className="skill-center-muted font-mono">
                      {item.target_type} · {item.target_id}
                    </div>
                  </td>
                  <td className="max-w-[360px]">
                    <div>{item.reason}</div>
                    {employeeProfileViolationDetail(item) ? (
                      <div
                        className="skill-center-muted mt-1"
                        style={{ color: "var(--text-secondary)" }}
                      >
                        {employeeProfileViolationDetail(item)}
                      </div>
                    ) : null}
                  </td>
                  <td>
                    <span
                      className={`skill-center-status-pill ${
                        item.status === "open"
                          ? "danger"
                          : item.status === "resolved"
                          ? "success"
                          : ""
                      }`}
                    >
                      {item.status === "open"
                        ? "待处理"
                        : item.status === "resolved"
                        ? "已处理"
                        : "已过期"}
                    </span>
                  </td>
                  <td>
                    {item.resolved_at
                      ? formatDateTime(item.resolved_at, { seconds: true })
                      : item.expires_at
                      ? formatDateTime(item.expires_at, { seconds: true })
                      : "—"}
                    {item.resolution ? (
                      <div className="skill-center-muted mt-1 max-w-[240px]">
                        {item.resolution}
                      </div>
                    ) : null}
                  </td>
                  <td className="text-right">
                    {item.status === "open" ? (
                      <button
                        type="button"
                        className="btn-ghost !px-3 !py-1.5 text-xs"
                        onClick={() => {
                          setAction({
                            item,
                            kind: ["login_user_locked", "login_ip_locked"].includes(
                              item.case_type
                            )
                              ? "unlock"
                              : "resolve",
                          });
                          setReason("");
                        }}
                      >
                        {["login_user_locked", "login_ip_locked"].includes(
                          item.case_type
                        )
                          ? "解除锁定"
                          : "处理事件"}
                      </button>
                    ) : (
                      <span className="skill-center-muted">已闭环</span>
                    )}
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      {action ? (
        <div
          className="skill-center-modal-backdrop"
          onMouseDown={(event) => {
            if (event.target === event.currentTarget && !busy) setAction(null);
          }}
        >
          <section className="skill-center-modal" role="dialog" aria-modal="true">
            <div className="skill-center-modal-head">
              <h2>
                {action.kind === "unlock" ? "解除登录锁定" : "处理安全事件"}
              </h2>
              <button
                type="button"
                className="btn-ghost !p-2"
                disabled={busy}
                onClick={() => setAction(null)}
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <div className="space-y-4 p-5">
              <p className="text-sm text-[color:var(--text-secondary)]">
                目标：{action.item.target_label || action.item.target_id}
                <br />
                {action.kind === "unlock" && action.item.target_type === "ip"
                  ? "解除 IP 锁定会影响该 IP 的全部账号，请确认操作范围。"
                  : action.item.reason}
                {employeeProfileViolationDetail(action.item) ? (
                  <>
                    <br />
                    {employeeProfileViolationDetail(action.item)}
                  </>
                ) : null}
              </p>
              <label>
                <span className="label">处理原因 *</span>
                <textarea
                  className="textarea"
                  value={reason}
                  onChange={(event) => setReason(event.target.value)}
                  placeholder="填写核验结果和处理原因"
                />
              </label>
              <div className="flex justify-end gap-2">
                <button
                  type="button"
                  className="btn-ghost"
                  disabled={busy}
                  onClick={() => setAction(null)}
                >
                  取消
                </button>
                <button
                  type="button"
                  className="btn-primary"
                  disabled={busy || reason.trim().length < 2}
                  onClick={() => void submitAction()}
                >
                  {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
                  确认处理
                </button>
              </div>
            </div>
          </section>
        </div>
      ) : null}
    </div>
  );
}

function SummaryCard({
  label,
  value,
  note,
  icon,
  tone = "",
}: {
  label: string;
  value: number;
  note: string;
  icon: React.ReactNode;
  tone?: string;
}) {
  return (
    <article className={`skill-center-kpi ${tone}`}>
      <div>
        <div className="skill-center-kpi-label">{label}</div>
        <div className="skill-center-kpi-value">{value}</div>
        <div className="skill-center-kpi-note">{note}</div>
      </div>
      <div className="skill-center-kpi-icon">{icon}</div>
    </article>
  );
}
