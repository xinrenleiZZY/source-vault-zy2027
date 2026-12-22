"use client";

import { useEffect, useMemo, useState } from "react";
import {
  Building2,
  CheckCircle2,
  Clock3,
  Loader2,
  Send,
  X,
} from "lucide-react";

import { api, HttpError } from "@/lib/api";
import SearchInput from "@/components/SearchInput";
import { formatDateTime } from "@/lib/types";

interface OrgOption {
  id: number;
  code: string;
  name: string;
  org_type: string;
  path: string;
  joined: boolean;
  pending_request_id?: number | null;
}

interface JoinedOrg {
  id: number;
  code: string;
  name: string;
  org_type: string;
  path: string;
  is_primary: boolean;
}

interface OrgJoinRequest {
  id: number;
  org_id: number;
  org_name?: string | null;
  status: string;
  reason?: string | null;
  assigned_approver_name?: string | null;
  decision_comment?: string | null;
  requested_at: string;
}

interface OrgJoinResponse {
  items: OrgOption[];
  joined: JoinedOrg[];
  requests: OrgJoinRequest[];
  can_request: boolean;
}

export default function OrganizationJoinPage() {
  const [data, setData] = useState<OrgJoinResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [keyword, setKeyword] = useState("");
  const [applyOrg, setApplyOrg] = useState<OrgOption | null>(null);
  const [reason, setReason] = useState("");
  const [saving, setSaving] = useState(false);

  const load = async () => {
    setLoading(true);
    setError(null);
    try {
      setData(
        await api.get<OrgJoinResponse>(
          "/api/v1/approval-center/organizations"
        )
      );
    } catch (err) {
      setError(err instanceof HttpError ? err.message : "组织信息加载失败");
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
      (org) =>
        !org.joined &&
        (!query ||
          org.name.toLowerCase().includes(query) ||
          org.code.toLowerCase().includes(query))
    );
  }, [data?.items, keyword]);

  const submit = async () => {
    if (!applyOrg) return;
    setSaving(true);
    setError(null);
    try {
      await api.post("/api/v1/approval-center/organizations/requests", {
        org_id: applyOrg.id,
        reason: reason.trim() || undefined,
      });
      setApplyOrg(null);
      setReason("");
      setMessage("加入组织申请已提交到审批中心");
      await load();
    } catch (err) {
      setError(err instanceof HttpError ? err.message : "申请提交失败");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-5 animate-fade-in">
      <div>
        <h1 className="page-title">加入组织</h1>
        <div className="page-subtitle">
          查看已加入组织，并申请加入当前租户中的其他组织。
        </div>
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
          正在加载组织信息…
        </div>
      ) : (
        <>
          <section className="panel hud p-5">
            <div className="flex items-center gap-2 mb-4">
              <CheckCircle2 className="w-5 h-5" style={{ color: "var(--accent-success)" }} />
              <h2 className="font-semibold">我已加入的组织</h2>
            </div>
            {(data?.joined || []).length === 0 ? (
              <div className="text-sm" style={{ color: "var(--text-muted)" }}>
                当前还没有已加入的组织。
              </div>
            ) : (
              <div className="grid md:grid-cols-2 xl:grid-cols-3 gap-3">
                {data?.joined.map((org) => (
                  <div
                    key={org.id}
                    className="rounded-xl border p-3"
                    style={{ borderColor: "var(--border-color)" }}
                  >
                    <div className="flex items-center gap-2 font-medium">
                      <Building2 className="w-4 h-4" />
                      {org.name}
                      {org.is_primary ? <span className="badge success">主组织</span> : null}
                    </div>
                    <div className="text-xs mt-2" style={{ color: "var(--text-muted)" }}>
                      {org.code} · {org.path}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </section>

          <section className="panel hud p-5">
            <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-3 mb-4">
              <div>
                <h2 className="font-semibold">可申请加入的组织</h2>
                <div className="text-xs mt-1" style={{ color: "var(--text-muted)" }}>
                  提交后进入审批中心，由组织管理员审批。
                </div>
              </div>
              <SearchInput
                value={keyword}
                onValueChange={setKeyword}
                containerClassName="!w-64 max-w-full"
                placeholder="搜索组织名称或编码"
                aria-label="搜索组织"
              />
            </div>

            {options.length === 0 ? (
              <div className="text-sm" style={{ color: "var(--text-muted)" }}>
                暂无可申请组织。
              </div>
            ) : (
              <div className="grid md:grid-cols-2 xl:grid-cols-3 gap-3">
                {options.map((org) => (
                  <div
                    key={org.id}
                    className="rounded-xl border p-4 flex flex-col justify-between gap-3"
                    style={{ borderColor: "var(--border-color)" }}
                  >
                    <div>
                      <div className="font-medium">{org.name}</div>
                      <div className="text-xs mt-1" style={{ color: "var(--text-muted)" }}>
                        {org.code} · {org.org_type}
                      </div>
                    </div>
                    {org.pending_request_id ? (
                      <button className="btn-ghost" disabled>
                        <Clock3 className="w-4 h-4" /> 待审批
                      </button>
                    ) : (
                      <button
                        className="btn-primary"
                        disabled={!data?.can_request}
                        onClick={() => setApplyOrg(org)}
                      >
                        <Send className="w-4 h-4" /> 申请加入
                      </button>
                    )}
                  </div>
                ))}
              </div>
            )}
          </section>

          <section className="panel hud overflow-hidden">
            <div className="p-4 border-b font-semibold" style={{ borderColor: "var(--border-color)" }}>
              我的加入申请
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
                      <div className="font-medium">{item.org_name || `组织 ${item.org_id}`}</div>
                      <div className="text-xs mt-1" style={{ color: "var(--text-muted)" }}>
                        {formatDateTime(item.requested_at)}
                        {item.assigned_approver_name ? ` · 审批人 ${item.assigned_approver_name}` : ""}
                      </div>
                      {item.reason ? <div className="text-sm mt-2">{item.reason}</div> : null}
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

      {applyOrg ? (
        <div className="modal-mask" onClick={() => !saving && setApplyOrg(null)}>
          <div className="modal-body !max-w-[520px]" onClick={(event) => event.stopPropagation()}>
            <div className="flex items-center justify-between mb-3">
              <h3 className="text-lg font-semibold">申请加入「{applyOrg.name}」</h3>
              <button className="btn-ghost !p-2" onClick={() => setApplyOrg(null)} disabled={saving}>
                <X className="w-4 h-4" />
              </button>
            </div>
            <textarea
              className="textarea"
              rows={3}
              maxLength={500}
              value={reason}
              onChange={(event) => setReason(event.target.value)}
              placeholder="申请说明（选填）"
            />
            <div className="flex justify-end gap-2 mt-4">
              <button className="btn-ghost" onClick={() => setApplyOrg(null)} disabled={saving}>
                取消
              </button>
              <button className="btn-primary" onClick={() => void submit()} disabled={saving}>
                {saving ? <Loader2 className="w-4 h-4 animate-spin" /> : <Send className="w-4 h-4" />}
                提交申请
              </button>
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
