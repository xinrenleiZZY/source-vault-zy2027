"use client";

import { useEffect, useMemo, useState } from "react";
import {
  CalendarClock,
  CheckCircle2,
  Clock3,
  History,
  Loader2,
  RefreshCw,
  ShieldCheck,
  ShieldOff,
  Trash2,
  UserRound,
} from "lucide-react";

import { api, HttpError } from "@/lib/api";
import { hasPermission } from "@/lib/auth";
import { usePortalAuth } from "@/components/PortalAuthProvider";
import SearchInput from "@/components/SearchInput";
import type { MeResponse } from "@/lib/types";
import { formatDateTime } from "@/lib/types";

interface ImportExemption {
  id: number;
  user_id: number;
  username?: string | null;
  display_name?: string | null;
  app_code?: string | null;
  scope: string;
  reason?: string | null;
  granted_by_name?: string | null;
  starts_at: string;
  expires_at: string;
  status: "active" | "expired" | "revoked" | "scheduled";
  remaining_seconds: number;
}

export default function PermissionImportExemptionsPage() {
  const { me } = usePortalAuth();
  const [items, setItems] = useState<ImportExemption[]>([]);
  const [users, setUsers] = useState<
    Array<{ uid: number; username: string; display_name?: string | null }>
  >([]);
  const [apps, setApps] = useState<
    Array<{ id: number; name: string; app_code?: string | null }>
  >([]);
  const [userId, setUserId] = useState("");
  const [appCode, setAppCode] = useState("");
  const [durationValue, setDurationValue] = useState(1);
  const [durationUnit, setDurationUnit] = useState<
    "hour" | "day" | "month" | "year"
  >("day");
  const [reason, setReason] = useState("");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [canAssign, setCanAssign] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [statusFilter, setStatusFilter] = useState<
    "all" | ImportExemption["status"]
  >("all");
  const [recordQuery, setRecordQuery] = useState("");

  const load = async () => {
    if (!me) return;
    setLoading(true);
    setError(null);
    try {
      const [exemptions, userResult, appResult] = await Promise.all([
        api.get<{ items: ImportExemption[]; total: number }>(
          "/api/v1/iam/permission-import-exemptions?include_expired=true"
        ),
        api.get<{
          items: Array<{
            uid: number;
            username: string;
            display_name?: string | null;
          }>;
        }>("/api/v1/iam/users?page_size=200"),
        api.get<
          Array<{ id: number; name: string; app_code?: string | null }>
        >("/api/apps/all"),
      ]);
      setItems(exemptions.items || []);
      setUsers(userResult.items || []);
      setApps(appResult || []);
      setCanAssign(
        hasPermission(
          me.permissions,
          "iam:permission-import-exemption:assign"
        )
      );
      if (!userId && userResult.items?.length) {
        setUserId(String(userResult.items[0].uid));
      }
    } catch (err) {
      setError(err instanceof HttpError ? err.message : "读取免审授权失败");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const summary = useMemo(
    () => ({
      active: items.filter((item) => item.status === "active").length,
      scheduled: items.filter((item) => item.status === "scheduled").length,
      ended: items.filter(
        (item) => item.status === "expired" || item.status === "revoked",
      ).length,
      total: items.length,
    }),
    [items],
  );

  const filteredItems = useMemo(() => {
    const query = recordQuery.trim().toLowerCase();
    return items.filter((item) => {
      if (statusFilter !== "all" && item.status !== statusFilter) return false;
      if (!query) return true;
      return [
        item.display_name,
        item.username,
        item.app_code,
        item.scope,
        item.reason,
        item.granted_by_name,
      ]
        .filter(Boolean)
        .some((value) => String(value).toLowerCase().includes(query));
    });
  }, [items, recordQuery, statusFilter]);

  const grant = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!userId) {
      setError("请选择用户");
      return;
    }
    setSaving(true);
    setError(null);
    setMessage(null);
    try {
      await api.post("/api/v1/iam/permission-import-exemptions", {
        user_id: Number(userId),
        app_code: appCode || null,
        duration_value: durationValue,
        duration_unit: durationUnit,
        reason: reason.trim() || undefined,
      });
      setReason("");
      setMessage("免审授权已生效");
      await load();
    } catch (err) {
      setError(err instanceof HttpError ? err.message : "授予免审权失败");
    } finally {
      setSaving(false);
    }
  };

  const revoke = async (id: number) => {
    setSaving(true);
    setError(null);
    try {
      await api.delete(`/api/v1/iam/permission-import-exemptions/${id}`);
      setMessage("免审授权已撤销");
      await load();
    } catch (err) {
      setError(err instanceof HttpError ? err.message : "撤销免审权失败");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-5 animate-fade-in">
      <div>
        <h1 className="page-title">权限导入免审授权</h1>
        <div className="page-subtitle">
          允许指定用户在限定时间内直接导入权限点，不进入审批流程。
        </div>
      </div>

      {message ? (
        <div className="panel p-3 text-sm" style={{ color: "var(--accent-success)" }}>
          {message}
        </div>
      ) : null}
      {error ? (
        <div className="panel p-3 text-sm" style={{ color: "var(--accent-danger)" }}>
          {error}
        </div>
      ) : null}

      {canAssign ? <form className="panel permission-exemption-form" onSubmit={grant}>
        <div className="permission-exemption-head">
          <div className="permission-exemption-title">
            <ShieldCheck />
            <h2>新增免审授权</h2>
          </div>
          <span className="permission-exemption-hint">在限定时间内跳过权限导入审批</span>
        </div>
        <div className="permission-exemption-grid">
          <label className="permission-exemption-field is-user">
            <span className="label">用户</span>
            <select className="select" value={userId} onChange={(event) => setUserId(event.target.value)}>
              {users.map((user) => (
                <option key={user.uid} value={user.uid}>
                  {user.display_name || user.username} (@{user.username})
                </option>
              ))}
            </select>
          </label>
          <label className="permission-exemption-field is-app">
            <span className="label">应用范围</span>
            <select className="select" value={appCode} onChange={(event) => setAppCode(event.target.value)}>
              <option value="">全部应用</option>
              {apps
                .filter((app) => app.app_code)
                .map((app) => (
                  <option key={app.id} value={app.app_code || ""}>
                    {app.app_code} · {app.name}
                  </option>
                ))}
            </select>
          </label>
          <label className="permission-exemption-field">
            <span className="label">时长</span>
            <input
              type="number"
              min={1}
              max={120}
              className="input"
              value={durationValue}
              onChange={(event) =>
                setDurationValue(Math.max(1, Number(event.target.value) || 1))
              }
            />
          </label>
          <label className="permission-exemption-field">
            <span className="label">单位</span>
            <select
              className="select"
              value={durationUnit}
              onChange={(event) =>
                setDurationUnit(event.target.value as typeof durationUnit)
              }
            >
              <option value="hour">小时</option>
              <option value="day">天</option>
              <option value="month">月</option>
              <option value="year">年</option>
            </select>
          </label>
          <label className="permission-exemption-field is-reason">
            <span className="label">授权原因</span>
            <input
              className="input"
              value={reason}
              onChange={(event) => setReason(event.target.value)}
              placeholder="例如：临时导入 CRM 权限点"
            />
          </label>
          <button className="btn-primary permission-exemption-submit" disabled={saving || !userId}>
            {saving ? <Loader2 className="w-4 h-4 animate-spin" /> : null}
            授予免审权
          </button>
        </div>
      </form> : (
        <div className="panel p-4 text-sm" style={{ color: "var(--text-muted)" }}>
          当前账号只有查看权限，不能新增或撤销免审授权。
        </div>
      )}

      <div className="exemption-summary-grid">
        <div className="exemption-summary-card is-active">
          <span className="exemption-summary-icon"><CheckCircle2 /></span>
          <div><small>当前生效</small><strong>{summary.active}</strong></div>
        </div>
        <div className="exemption-summary-card is-scheduled">
          <span className="exemption-summary-icon"><Clock3 /></span>
          <div><small>等待生效</small><strong>{summary.scheduled}</strong></div>
        </div>
        <div className="exemption-summary-card is-ended">
          <span className="exemption-summary-icon"><ShieldOff /></span>
          <div><small>已失效</small><strong>{summary.ended}</strong></div>
        </div>
        <div className="exemption-summary-card">
          <span className="exemption-summary-icon"><History /></span>
          <div><small>全部记录</small><strong>{summary.total}</strong></div>
        </div>
      </div>

      <section className="panel hud exemption-records-panel">
        <div className="exemption-records-head">
          <div className="exemption-records-title">
            <span><History /></span>
            <div>
              <h2>授权记录</h2>
              <p>查看免审授权范围、有效期、授权原因和处理状态。</p>
            </div>
          </div>
          <button
            type="button"
            className="btn-ghost exemption-refresh"
            onClick={() => void load()}
            disabled={loading}
          >
            {loading ? <Loader2 className="w-4 h-4 animate-spin" /> : <RefreshCw className="w-4 h-4" />}
            刷新
          </button>
        </div>

        <div className="exemption-records-toolbar">
          <div className="exemption-filter-tabs" role="tablist" aria-label="授权状态筛选">
            {(
              [
                ["all", "全部"],
                ["active", "生效中"],
                ["scheduled", "未生效"],
                ["revoked", "已撤销"],
                ["expired", "已过期"],
              ] as const
            ).map(([value, label]) => (
              <button
                key={value}
                type="button"
                role="tab"
                aria-selected={statusFilter === value}
                className={statusFilter === value ? "active" : ""}
                onClick={() => setStatusFilter(value)}
              >
                {label}
              </button>
            ))}
          </div>
          <SearchInput
            value={recordQuery}
            onValueChange={setRecordQuery}
            containerClassName="exemption-record-search"
            placeholder="搜索用户 / 应用 / 原因 / 授权人"
            aria-label="搜索授权记录"
          />
        </div>

        {loading ? (
          <div className="exemption-record-state">
            <Loader2 className="w-5 h-5 animate-spin" />
            <span>正在读取授权记录…</span>
          </div>
        ) : items.length === 0 ? (
          <div className="exemption-record-state">
            <ShieldOff className="w-7 h-7 opacity-55" />
            <strong>暂无免审授权</strong>
            <span>新增授权后，记录会显示在这里。</span>
          </div>
        ) : filteredItems.length === 0 ? (
          <div className="exemption-record-state">
            <History className="w-7 h-7 opacity-55" />
            <strong>没有匹配的授权记录</strong>
            <span>请调整状态筛选或搜索关键词。</span>
          </div>
        ) : (
          <div className="exemption-record-list">
            <div className="exemption-record-columns" aria-hidden="true">
              <span>被授权用户 / 授权原因</span>
              <span>应用范围</span>
              <span>有效期</span>
              <span>授权人</span>
              <span>状态与操作</span>
            </div>
            {filteredItems.map((item) => {
              const userName =
                item.display_name || item.username || `用户 ${item.user_id}`;
              const initial = Array.from(userName.trim())[0]?.toUpperCase() || "U";
              const scopeLabel =
                item.scope === "all" ? "全部应用" : item.app_code || item.scope;
              return (
                <article
                  key={item.id}
                  className={`exemption-record-row is-${item.status}`}
                >
                  <div className="exemption-user-cell">
                    <span className="exemption-user-avatar">{initial}</span>
                    <div className="min-w-0">
                      <div className="exemption-user-name">
                        <strong>{userName}</strong>
                        {item.username && <span>@{item.username}</span>}
                      </div>
                      <p title={item.reason || "未填写原因"}>
                        {item.reason || "未填写授权原因"}
                      </p>
                    </div>
                  </div>

                  <div className="exemption-scope-cell" data-label="应用范围">
                    <span className={`badge ${item.scope === "all" ? "warn" : "primary"}`}>
                      {scopeLabel}
                    </span>
                    <small>{item.scope === "all" ? "不限应用编码" : "指定应用"}</small>
                  </div>

                  <div className="exemption-period-cell" data-label="有效期">
                    <div>
                      <CalendarClock />
                      <span>生效 {formatDateTime(item.starts_at)}</span>
                    </div>
                    <div>
                      <Clock3 />
                      <span>到期 {formatDateTime(item.expires_at)}</span>
                    </div>
                    {item.status === "active" && item.remaining_seconds > 0 && (
                      <small>剩余 {remainingLabel(item.remaining_seconds)}</small>
                    )}
                  </div>

                  <div className="exemption-grantor-cell" data-label="授权人">
                    <span className="exemption-grantor-avatar"><UserRound /></span>
                    <div>
                      <strong>{item.granted_by_name || "系统/未知"}</strong>
                      <small>授权人</small>
                    </div>
                  </div>

                  <div className="exemption-action-cell">
                    <span className={`badge ${statusClass(item.status)}`}>
                      {statusLabel(item.status)}
                    </span>
                    {canAssign &&
                    (item.status === "active" || item.status === "scheduled") ? (
                      <button
                        className="btn-ghost exemption-revoke-button"
                        onClick={() => void revoke(item.id)}
                        disabled={saving}
                      >
                        <Trash2 className="w-3.5 h-3.5" /> 撤销
                      </button>
                    ) : null}
                  </div>
                </article>
              );
            })}
          </div>
        )}
      </section>
    </div>
  );
}

function statusLabel(status: ImportExemption["status"]) {
  return {
    active: "生效中",
    scheduled: "未生效",
    expired: "已过期",
    revoked: "已撤销",
  }[status];
}

function statusClass(status: ImportExemption["status"]) {
  if (status === "active") return "success";
  if (status === "revoked") return "danger";
  if (status === "scheduled") return "warn";
  return "";
}

function remainingLabel(seconds: number) {
  const totalMinutes = Math.max(1, Math.floor(seconds / 60));
  const days = Math.floor(totalMinutes / 1440);
  const hours = Math.floor((totalMinutes % 1440) / 60);
  const minutes = totalMinutes % 60;
  if (days > 0) return `${days} 天 ${hours} 小时`;
  if (hours > 0) return `${hours} 小时 ${minutes} 分钟`;
  return `${minutes} 分钟`;
}
