"use client";

import { useEffect, useMemo, useState } from "react";
import {
  Building2,
  CheckCircle2,
  Clock3,
  Loader2,
  Plus,
  Send,
  X,
} from "lucide-react";

import { api, HttpError } from "@/lib/api";
import SearchInput from "@/components/SearchInput";
import { formatDateTime } from "@/lib/types";

interface JoinedTenant {
  id: number;
  code: string;
  name: string;
  is_default: boolean;
  membership_type: string;
  is_current: boolean;
}

interface TenantOption {
  id: number;
  code: string;
  name: string;
  tenant_type: string;
  joined: boolean;
  pending_request_id?: number | null;
}

interface TenantJoinRequestItem {
  id: number;
  target_tenant_id: number;
  target_tenant_name?: string | null;
  target_tenant_code?: string | null;
  status: string;
  reason?: string | null;
  assigned_approver_name?: string | null;
  requested_at: string;
}

interface TenantJoinResponse {
  joined: JoinedTenant[];
  items: TenantOption[];
  requests: TenantJoinRequestItem[];
  can_request: boolean;
}

export default function MyTenantsPage() {
  const [data, setData] = useState<TenantJoinResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [open, setOpen] = useState(false);
  const [keyword, setKeyword] = useState("");
  const [selectedId, setSelectedId] = useState("");
  const [reason, setReason] = useState("");
  const [saving, setSaving] = useState(false);

  const load = async () => {
    setLoading(true);
    setError(null);
    try {
      setData(
        await api.get<TenantJoinResponse>(
          "/api/v1/approval-center/tenants"
        )
      );
    } catch (err) {
      setError(err instanceof HttpError ? err.message : "租户列表加载失败");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void load();
  }, []);

  const options = useMemo(() => {
    const query = keyword.trim().toLowerCase();
    return (data?.items || []).filter(
      (tenant) =>
        !query ||
        tenant.code.toLowerCase().includes(query) ||
        tenant.name.toLowerCase().includes(query)
    );
  }, [data?.items, keyword]);

  const submit = async () => {
    setSaving(true);
    setError(null);
    const exact = (data?.items || []).find(
      (tenant) => tenant.code.toLowerCase() === keyword.trim().toLowerCase()
    );
    const tenantId = Number(selectedId || exact?.id || 0);
    if (!tenantId && !keyword.trim()) {
      setError("请选择或输入租户");
      setSaving(false);
      return;
    }
    try {
      await api.post("/api/v1/approval-center/tenants/requests", {
        tenant_id: tenantId || undefined,
        tenant_code: tenantId ? undefined : keyword.trim() || undefined,
        reason: reason.trim() || undefined,
      });
      setOpen(false);
      setKeyword("");
      setSelectedId("");
      setReason("");
      setMessage("加入租户申请已提交到审批中心");
      await load();
    } catch (err) {
      setError(err instanceof HttpError ? err.message : "申请提交失败");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-5 animate-fade-in">
      <div className="flex flex-col md:flex-row md:items-end md:justify-between gap-3">
        <div>
          <h1 className="page-title">租户列表</h1>
          <div className="page-subtitle">
            查看当前账号已加入的租户，并申请加入其他租户。
          </div>
        </div>
        <button
          className="btn-primary"
          disabled={!data?.can_request}
          onClick={() => setOpen(true)}
        >
          <Plus className="w-4 h-4" /> 加入租户
        </button>
      </div>

      {message ? (
        <div className="panel p-3 text-sm" style={{ color: "var(--accent-success)" }}>
          <CheckCircle2 className="w-4 h-4 inline mr-1" />
          {message}
        </div>
      ) : null}
      {error ? (
        <div className="panel p-3 text-sm" style={{ color: "var(--accent-danger)" }}>
          {error}
        </div>
      ) : null}

      {loading ? (
        <div className="panel p-10 text-center" style={{ color: "var(--text-muted)" }}>
          <Loader2 className="w-5 h-5 inline mr-2 animate-spin" />
          正在加载租户…
        </div>
      ) : (
        <>
          <section className="panel hud p-5">
            <h2 className="font-semibold mb-4">我已加入的租户</h2>
            {(data?.joined || []).length === 0 ? (
              <div className="text-sm" style={{ color: "var(--text-muted)" }}>
                暂无已加入租户。
              </div>
            ) : (
              <div className="grid md:grid-cols-2 xl:grid-cols-3 gap-3">
                {data?.joined.map((tenant) => (
                  <div
                    key={tenant.id}
                    className="rounded-xl border p-4"
                    style={{ borderColor: "var(--border-color)" }}
                  >
                    <div className="flex items-center gap-2">
                      <Building2 className="w-4 h-4" />
                      <span className="font-medium">{tenant.name}</span>
                      {tenant.is_current ? <span className="badge primary">当前</span> : null}
                      {tenant.is_default ? <span className="badge success">默认</span> : null}
                    </div>
                    <div className="text-xs mt-2" style={{ color: "var(--text-muted)" }}>
                      {tenant.code} · {tenant.membership_type}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </section>

          <section className="panel hud overflow-hidden">
            <div className="p-4 border-b font-semibold" style={{ borderColor: "var(--border-color)" }}>
              我的租户加入申请
            </div>
            {(data?.requests || []).length === 0 ? (
              <div className="p-6 text-sm" style={{ color: "var(--text-muted)" }}>
                暂无申请记录
              </div>
            ) : (
              <div className="divide-y">
                {data?.requests.map((item) => (
                  <div key={item.id} className="p-4 flex flex-col md:flex-row md:items-center gap-2">
                    <div className="flex-1">
                      <div className="font-medium">
                        {item.target_tenant_name || item.target_tenant_code}
                      </div>
                      <div className="text-xs mt-1" style={{ color: "var(--text-muted)" }}>
                        {formatDateTime(item.requested_at)}
                        {item.assigned_approver_name
                          ? ` · 审批人 ${item.assigned_approver_name}`
                          : ""}
                      </div>
                    </div>
                    <span className={`badge ${statusClass(item.status)}`}>
                      {statusLabel(item.status)}
                    </span>
                  </div>
                ))}
              </div>
            )}
          </section>
        </>
      )}

      {open ? (
        <div className="modal-mask" onClick={() => !saving && setOpen(false)}>
          <div className="modal-body !max-w-[600px]" onClick={(event) => event.stopPropagation()}>
            <div className="flex items-center justify-between mb-4">
              <h3 className="text-lg font-semibold">申请加入租户</h3>
              <button className="btn-ghost !p-2" onClick={() => setOpen(false)} disabled={saving}>
                <X className="w-4 h-4" />
              </button>
            </div>
            <div className="space-y-3">
              <div>
                <label className="label">搜索租户名称或编码</label>
                <SearchInput
                  value={keyword}
                  onValueChange={(value) => {
                    setKeyword(value);
                    setSelectedId("");
                  }}
                  placeholder="输入名称或租户编码"
                  aria-label="搜索租户"
                />
              </div>
              <div>
                <label className="label">选择租户</label>
                <select
                  className="select"
                  value={selectedId}
                  onChange={(event) => {
                    setSelectedId(event.target.value);
                    const selected = data?.items.find(
                      (item) => String(item.id) === event.target.value
                    );
                    if (selected) setKeyword(selected.code);
                  }}
                >
                  <option value="">请选择</option>
                  {options
                    .filter((tenant) => !tenant.pending_request_id)
                    .map((tenant) => (
                      <option key={tenant.id} value={tenant.id}>
                        {tenant.name} ({tenant.code})
                      </option>
                    ))}
                </select>
              </div>
              <div>
                <label className="label">申请说明</label>
                <textarea
                  className="textarea"
                  rows={3}
                  maxLength={500}
                  value={reason}
                  onChange={(event) => setReason(event.target.value)}
                  placeholder="填写加入原因（选填）"
                />
              </div>
              <div className="flex justify-end gap-2">
                <button className="btn-ghost" onClick={() => setOpen(false)} disabled={saving}>
                  取消
                </button>
                <button className="btn-primary" onClick={() => void submit()} disabled={saving}>
                  {saving ? <Loader2 className="w-4 h-4 animate-spin" /> : <Send className="w-4 h-4" />}
                  申请加入
                </button>
              </div>
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}

function statusLabel(status: string) {
  return {
    pending: "待审批",
    approved: "已通过",
    rejected: "已驳回",
    cancelled: "已取消",
  }[status] || status;
}

function statusClass(status: string) {
  if (status === "approved") return "success";
  if (status === "rejected") return "danger";
  if (status === "pending") return "warn";
  return "";
}
