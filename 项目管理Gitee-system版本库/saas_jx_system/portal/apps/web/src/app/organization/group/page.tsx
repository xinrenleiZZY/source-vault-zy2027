"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import {
  Building2,
  CalendarDays,
  Globe2,
  Loader2,
  Pencil,
  Save,
  ShieldCheck,
  Users,
  X,
} from "lucide-react";

import { api, HttpError } from "@/lib/api";
import { hasPermission } from "@/lib/auth";
import { usePortalAuth } from "@/components/PortalAuthProvider";
import type { MeResponse } from "@/lib/types";
import { formatDateTime } from "@/lib/types";
import BrandLogo from "@/components/BrandLogo";

interface GroupTenant {
  id: number;
  code: string;
  name: string;
  short_name?: string | null;
  tenant_type: "group" | "company";
  domain?: string | null;
  logo_url?: string | null;
  locale?: string;
  time_zone?: string;
  max_user_count?: number | null;
  status: "active" | "suspended" | "closed";
  remark?: string | null;
  user_count?: number;
  role_count?: number;
  created_at?: string | null;
  details_visible: boolean;
}

export default function GroupInfoPage() {
  const { me } = usePortalAuth();
  const [tenant, setTenant] = useState<GroupTenant | null>(null);
  const [canManage, setCanManage] = useState(false);
  const [loading, setLoading] = useState(true);
  const [editing, setEditing] = useState(false);
  const [remark, setRemark] = useState("");
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState<{ kind: "ok" | "error"; text: string } | null>(null);

  const load = async () => {
    if (!me) return;
    setLoading(true);
    try {
      const tenantResponse = await api.get<GroupTenant>(
        "/api/v1/iam/group-profile"
      );
      setTenant(tenantResponse);
      setRemark(tenantResponse.remark || "");
      setCanManage(hasPermission(me.permissions, "iam:tenant:manage"));
    } catch (error) {
      setMessage({
        kind: "error",
        text: error instanceof HttpError ? error.message : "集团信息加载失败",
      });
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void load();
  }, []);

  const statusMeta = useMemo(
    () =>
      ({
        active: { label: "正常运营", className: "success" },
        suspended: { label: "暂停", className: "warn" },
        closed: { label: "关停", className: "danger" },
      }) as const,
    []
  );

  const saveRemark = async () => {
    if (!tenant) return;
    setSaving(true);
    setMessage(null);
    try {
      await api.patch(`/api/v1/iam/tenants/${tenant.id}`, {
        remark: remark.trim() || null,
      });
      setTenant((current) => (current ? { ...current, remark: remark.trim() || null } : current));
      setEditing(false);
      setMessage({ kind: "ok", text: "公司介绍已更新" });
    } catch (error) {
      setMessage({
        kind: "error",
        text: error instanceof HttpError ? error.message : "公司介绍保存失败",
      });
    } finally {
      setSaving(false);
    }
  };

  if (loading) {
    return (
      <div className="panel hud p-10 text-center" style={{ color: "var(--text-muted)" }}>
        <Loader2 className="w-5 h-5 inline mr-2 animate-spin" />
        正在加载集团信息…
      </div>
    );
  }

  if (!tenant) {
    return (
      <div className="panel hud p-10 text-center space-y-2" style={{ color: "var(--text-muted)" }}>
        <Building2 className="w-9 h-9 mx-auto opacity-60" />
        <div>暂无可展示的集团信息</div>
      </div>
    );
  }

  const status = statusMeta[tenant.status];

  return (
    <div className="space-y-5 animate-fade-in">
      <div className="flex flex-col md:flex-row md:items-end md:justify-between gap-3">
        <div>
          <h1 className="page-title">集团信息</h1>
          <div className="page-subtitle">展示集团概览和公司介绍，介绍内容可在此维护。</div>
        </div>
        {canManage ? (
          <Link href="/organization/tenants" className="btn-ghost">
            <Building2 className="w-4 h-4" />
            租户管理
          </Link>
        ) : null}
      </div>

      {message ? (
        <div
          className="panel p-3 text-sm"
          style={{
            color: message.kind === "ok" ? "var(--accent-success)" : "var(--accent-danger)",
            borderColor:
              message.kind === "ok"
                ? "color-mix(in srgb, var(--accent-success) 35%, var(--border-color))"
                : "color-mix(in srgb, var(--accent-danger) 35%, var(--border-color))",
          }}
        >
          {message.text}
        </div>
      ) : null}

      <section
        className="panel hud overflow-hidden p-6 md:p-8"
        style={{
          background:
            "radial-gradient(circle at 88% 0%, color-mix(in srgb, var(--accent-primary) 14%, transparent), transparent 38%), var(--bg-surface)",
        }}
      >
        <div className="flex flex-col md:flex-row md:items-center gap-5">
          <BrandLogo
            src={tenant.logo_url || "/api/branding/logo"}
            alt={`${tenant.name} Logo`}
            className="portal-brand-avatar"
            style={{ width: 76, height: 76, flexBasis: 76 }}
          />
          <div className="min-w-0 flex-1">
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="text-2xl font-bold truncate" style={{ color: "var(--text-primary)" }}>
                {tenant.name}
              </h2>
              <span className={`badge ${status.className}`}>{status.label}</span>
              <span className="badge primary">集团</span>
            </div>
            <div className="mt-2 flex flex-wrap gap-x-5 gap-y-2 text-sm" style={{ color: "var(--text-muted)" }}>
              <span>编码：{tenant.code}</span>
              {tenant.short_name ? <span>简称：{tenant.short_name}</span> : null}
              {tenant.domain ? <span>域名：{tenant.domain}</span> : null}
              {tenant.time_zone ? <span>时区：{tenant.time_zone}</span> : null}
            </div>
          </div>
        </div>
      </section>

      {tenant.details_visible ? (
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          <InfoMetric icon={<Users className="w-5 h-5" />} label="成员数量" value={tenant.user_count ?? 0} />
          <InfoMetric icon={<ShieldCheck className="w-5 h-5" />} label="角色数量" value={tenant.role_count ?? 0} />
          <InfoMetric
            icon={<Globe2 className="w-5 h-5" />}
            label="访问域名"
            value={tenant.domain || "未配置"}
            compact
          />
          <InfoMetric
            icon={<CalendarDays className="w-5 h-5" />}
            label="创建时间"
            value={tenant.created_at ? formatDateTime(tenant.created_at) : "—"}
            compact
          />
        </div>
      ) : (
        <div className="panel p-3 text-xs" style={{ color: "var(--text-muted)" }}>
          当前账号无集团详细参数查看权限。
        </div>
      )}

      <section className="panel hud p-6">
        <div className="flex items-center justify-between gap-3 mb-4">
          <div>
            <h2 className="text-base font-semibold" style={{ color: "var(--text-primary)" }}>
              公司介绍
            </h2>
            <div className="text-xs mt-1" style={{ color: "var(--text-muted)" }}>
              用于集团概况、主营业务、愿景和企业文化展示。
            </div>
          </div>
          {canManage && !editing ? (
            <button type="button" className="btn-ghost !py-2 !px-3 text-xs" onClick={() => setEditing(true)}>
              <Pencil className="w-3.5 h-3.5" />
              编辑介绍
            </button>
          ) : null}
        </div>

        {editing ? (
          <div className="space-y-3">
            <textarea
              className="textarea"
              rows={7}
              maxLength={500}
              value={remark}
              onChange={(event) => setRemark(event.target.value)}
              placeholder="填写公司简介、主营业务、发展愿景等内容"
            />
            <div className="flex items-center justify-between gap-3">
              <span className="text-xs" style={{ color: "var(--text-muted)" }}>
                {remark.length} / 500
              </span>
              <div className="flex gap-2">
                <button
                  type="button"
                  className="btn-ghost"
                  onClick={() => {
                    setRemark(tenant.remark || "");
                    setEditing(false);
                  }}
                  disabled={saving}
                >
                  <X className="w-4 h-4" />
                  取消
                </button>
                <button type="button" className="btn-primary" onClick={saveRemark} disabled={saving}>
                  {saving ? <Loader2 className="w-4 h-4 animate-spin" /> : <Save className="w-4 h-4" />}
                  保存介绍
                </button>
              </div>
            </div>
          </div>
        ) : (
          <div
            className="rounded-xl p-5 text-sm leading-8 whitespace-pre-wrap"
            style={{
              color: tenant.remark ? "var(--text-secondary)" : "var(--text-muted)",
              background: "var(--bg-surface-2)",
              border: "1px solid var(--border-color)",
            }}
          >
            {tenant.remark || "暂未填写公司介绍。管理员可在本页维护集团概况、主营业务和企业文化等内容。"}
          </div>
        )}
      </section>
    </div>
  );
}

function InfoMetric({
  icon,
  label,
  value,
  compact = false,
}: {
  icon: React.ReactNode;
  label: string;
  value: string | number;
  compact?: boolean;
}) {
  return (
    <div className="panel hud p-4 flex items-center gap-3">
      <div
        className="w-10 h-10 rounded-xl flex items-center justify-center shrink-0"
        style={{
          color: "var(--accent-primary)",
          background: "color-mix(in srgb, var(--accent-primary) 10%, var(--bg-surface-2))",
        }}
      >
        {icon}
      </div>
      <div className="min-w-0">
        <div className="text-xs" style={{ color: "var(--text-muted)" }}>{label}</div>
        <div className={`font-semibold truncate ${compact ? "text-sm" : "text-xl"}`} title={String(value)}>
          {value}
        </div>
      </div>
    </div>
  );
}
