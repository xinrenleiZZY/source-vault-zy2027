"use client";

import { useCallback, useEffect, useState } from "react";
import {
  Check,
  Inbox,
  Loader2,
  Send,
  Settings2,
  Share2,
  Undo2,
  X,
} from "lucide-react";

import { api, HttpError } from "@/lib/api";
import type { ResourceShareInfo, Role } from "@/lib/types";
import ResponsiveRoleTags from "@/components/ResponsiveRoleTags";
import RoleAccessModal from "@/components/RoleAccessModal";

type ResourceType = "app" | "vm";
type Direction = "outgoing" | "incoming";

interface OwnedResource {
  id: number;
  name: string;
}

interface TargetTenant {
  id: number;
  code: string;
  name: string;
}

interface Props {
  resourceType: ResourceType;
  resourceLabel: string;
  ownedResources: OwnedResource[];
  roles: Role[];
  canShare: boolean;
  canGrant: boolean;
  onChanged?: () => void | Promise<void>;
}

const STATUS_META: Record<
  ResourceShareInfo["status"],
  { label: string; className: string }
> = {
  pending: { label: "待接收租户确认", className: "warning" },
  active: { label: "已接受", className: "success" },
  rejected: { label: "接收租户已拒绝", className: "danger" },
  revoked_by_owner: { label: "所属租户已撤销", className: "danger" },
  revoked_by_target: { label: "接收租户已退出", className: "danger" },
  expired: { label: "已过期", className: "danger" },
};

export default function ResourceSharingPanel({
  resourceType,
  resourceLabel,
  ownedResources,
  roles,
  canShare,
  canGrant,
  onChanged,
}: Props) {
  const [tab, setTab] = useState<Direction>(canGrant ? "incoming" : "outgoing");
  const [outgoing, setOutgoing] = useState<ResourceShareInfo[]>([]);
  const [incoming, setIncoming] = useState<ResourceShareInfo[]>([]);
  const [tenants, setTenants] = useState<TargetTenant[]>([]);
  const [loading, setLoading] = useState(true);
  const [busyId, setBusyId] = useState<number | null>(null);
  const [message, setMessage] = useState<{ type: string; text: string } | null>(
    null,
  );
  const [shareOpen, setShareOpen] = useState(false);
  const [roleShare, setRoleShare] = useState<ResourceShareInfo | null>(null);

  const notify = (type: string, text: string) => {
    setMessage({ type, text });
    window.setTimeout(() => setMessage(null), 2800);
  };

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [outRows, inRows] = await Promise.all([
        canShare
          ? api.get<ResourceShareInfo[]>(
              `/api/resource-shares/outgoing?resource_type=${resourceType}`,
            )
          : Promise.resolve([]),
        canGrant
          ? api.get<ResourceShareInfo[]>(
              `/api/resource-shares/incoming?resource_type=${resourceType}`,
            )
          : Promise.resolve([]),
      ]);
      setOutgoing(outRows);
      setIncoming(inRows);
    } catch (error) {
      notify(
        "danger",
        error instanceof HttpError ? error.message : "共享列表加载失败",
      );
    } finally {
      setLoading(false);
    }
  }, [canGrant, canShare, resourceType]);

  useEffect(() => {
    const requested = new URLSearchParams(window.location.search).get("share");
    if (requested === "incoming" && canGrant) setTab("incoming");
    if (requested === "outgoing" && canShare) setTab("outgoing");
  }, [canGrant, canShare]);

  useEffect(() => {
    void load();
  }, [load]);

  const openShare = async () => {
    setShareOpen(true);
    if (tenants.length) return;
    try {
      setTenants(
        await api.get<TargetTenant[]>("/api/resource-shares/target-tenants"),
      );
    } catch (error) {
      notify(
        "danger",
        error instanceof HttpError ? error.message : "租户列表加载失败",
      );
      setShareOpen(false);
    }
  };

  const transition = async (
    share: ResourceShareInfo,
    action: "accept" | "reject" | "revoke",
    success: string,
  ) => {
    setBusyId(share.id);
    try {
      await api.post(`/api/resource-shares/${share.id}/${action}`);
      notify("success", success);
      await load();
      await onChanged?.();
    } catch (error) {
      notify(
        "danger",
        error instanceof HttpError ? error.message : "操作失败",
      );
    } finally {
      setBusyId(null);
    }
  };

  const current = tab === "outgoing" ? outgoing : incoming;
  const pendingCount = incoming.filter((item) => item.status === "pending").length;

  if (!canShare && !canGrant) return null;

  return (
    <section className="panel hud overflow-hidden">
      <div className="sharing-head">
        <div>
          <div className="flex items-center gap-2 font-semibold">
            <Share2
              className="w-4 h-4"
              style={{ color: "var(--accent-primary)" }}
            />
            {resourceLabel}共享
          </div>
          <div className="text-xs mt-1" style={{ color: "var(--text-muted)" }}>
            所属租户管理资源；接收租户接受后，只能在本租户配置角色访问范围。
          </div>
        </div>
        {canShare && (
          <button type="button" className="btn-primary" onClick={openShare}>
            <Send className="w-4 h-4" /> 共享给租户
          </button>
        )}
      </div>

      <div className="sharing-tabs">
        {canGrant && (
          <button
            type="button"
            className={tab === "incoming" ? "active" : ""}
            onClick={() => setTab("incoming")}
          >
            <Inbox className="w-3.5 h-3.5" /> 共享给我
            {pendingCount > 0 && <span>{pendingCount}</span>}
          </button>
        )}
        {canShare && (
          <button
            type="button"
            className={tab === "outgoing" ? "active" : ""}
            onClick={() => setTab("outgoing")}
          >
            <Send className="w-3.5 h-3.5" /> 我共享出去的
          </button>
        )}
      </div>

      {loading ? (
        <div className="py-8 text-center text-sm" style={{ color: "var(--text-muted)" }}>
          <Loader2 className="w-4 h-4 inline mr-2 animate-spin" /> 正在加载共享记录…
        </div>
      ) : current.length === 0 ? (
        <div className="py-8 text-center text-sm" style={{ color: "var(--text-muted)" }}>
          暂无{tab === "incoming" ? "接收的" : "发出的"}共享记录
        </div>
      ) : (
        <div className="admin-table-scroll" tabIndex={0}>
          <table className="table sharing-table">
            <thead>
              <tr>
                <th>{resourceLabel}</th>
                <th>{tab === "incoming" ? "所属租户" : "接收租户"}</th>
                <th>状态</th>
                <th>本租户访问角色</th>
                <th>创建时间</th>
                <th className="text-right">操作</th>
              </tr>
            </thead>
            <tbody>
              {current.map((item) => {
                const meta = STATUS_META[item.status];
                const open = item.status === "pending" || item.status === "active";
                return (
                  <tr key={item.id}>
                    <td className="font-medium">{item.resource_name}</td>
                    <td>
                      {tab === "incoming"
                        ? item.owner_tenant_name
                        : item.target_tenant_name}
                    </td>
                    <td>
                      <span className={`badge ${meta.className}`}>{meta.label}</span>
                      {item.expires_at && (
                        <div className="text-[11px] mt-1" style={{ color: "var(--text-muted)" }}>
                          截止 {new Date(item.expires_at).toLocaleString()}
                        </div>
                      )}
                    </td>
                    <td>
                      {tab === "incoming" && item.status === "active" ? (
                        <ResponsiveRoleTags
                          roles={roles.filter((role) =>
                            item.local_role_ids.includes(role.id),
                          )}
                          emptyLabel="尚未分配角色"
                          maxVisible={2}
                        />
                      ) : (
                        <span style={{ color: "var(--text-muted)" }}>—</span>
                      )}
                    </td>
                    <td className="text-xs" style={{ color: "var(--text-muted)" }}>
                      {new Date(item.created_at).toLocaleString()}
                    </td>
                    <td className="text-right whitespace-nowrap">
                      {tab === "incoming" && item.status === "pending" && (
                        <>
                          <button
                            type="button"
                            className="btn-primary !py-1.5 !px-3 text-xs mr-1"
                            disabled={busyId === item.id}
                            onClick={() =>
                              transition(item, "accept", "已接受资源共享")
                            }
                          >
                            <Check className="w-3.5 h-3.5" /> 接受
                          </button>
                          <button
                            type="button"
                            className="btn-ghost !py-1.5 !px-3 text-xs"
                            disabled={busyId === item.id}
                            onClick={() =>
                              transition(item, "reject", "已拒绝资源共享")
                            }
                          >
                            <X className="w-3.5 h-3.5" /> 拒绝
                          </button>
                        </>
                      )}
                      {tab === "incoming" && item.status === "active" && (
                        <>
                          <button
                            type="button"
                            className="btn-primary !py-1.5 !px-3 text-xs mr-1"
                            onClick={() => setRoleShare(item)}
                          >
                            <Settings2 className="w-3.5 h-3.5" /> 配置角色
                          </button>
                          <button
                            type="button"
                            className="btn-ghost !py-1.5 !px-3 text-xs"
                            disabled={busyId === item.id}
                            onClick={() =>
                              transition(item, "revoke", "已退出该资源共享")
                            }
                          >
                            <Undo2 className="w-3.5 h-3.5" /> 退出
                          </button>
                        </>
                      )}
                      {tab === "outgoing" && open && (
                        <button
                          type="button"
                          className="btn-ghost !py-1.5 !px-3 text-xs"
                          disabled={busyId === item.id}
                          onClick={() =>
                            transition(item, "revoke", "已撤销共享")
                          }
                          style={{ color: "var(--accent-danger)" }}
                        >
                          <Undo2 className="w-3.5 h-3.5" /> 撤销
                        </button>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}

      {shareOpen && (
        <ShareDialog
          resourceType={resourceType}
          resourceLabel={resourceLabel}
          resources={ownedResources}
          tenants={tenants}
          onClose={() => setShareOpen(false)}
          onDone={async () => {
            setShareOpen(false);
            notify("success", "共享请求已发送，等待接收租户确认");
            setTab("outgoing");
            await load();
            await onChanged?.();
          }}
        />
      )}

      {roleShare && (
        <RoleAccessModal
          title="配置共享资源访问角色"
          resourceName={roleShare.resource_name}
          description={`所属租户：${roleShare.owner_tenant_name}`}
          note="这里只修改当前租户自己的角色授权，不会修改资源所属租户或对方角色。"
          roles={roles}
          initialRoleIds={roleShare.local_role_ids}
          onClose={() => setRoleShare(null)}
          onSave={async (roleIds) => {
            await api.put(`/api/resource-shares/${roleShare.id}/roles`, {
              iam_role_ids: roleIds,
            });
            setRoleShare(null);
            notify("success", "本租户角色访问范围已更新");
            await load();
          }}
        />
      )}

      {message && (
        <div className="toast-wrap">
          <div className={`toast ${message.type}`}>{message.text}</div>
        </div>
      )}
    </section>
  );
}

function ShareDialog({
  resourceType,
  resourceLabel,
  resources,
  tenants,
  onClose,
  onDone,
}: {
  resourceType: ResourceType;
  resourceLabel: string;
  resources: OwnedResource[];
  tenants: TargetTenant[];
  onClose: () => void;
  onDone: () => Promise<void>;
}) {
  const [resourceId, setResourceId] = useState<number | "">(
    resources[0]?.id ?? "",
  );
  const [selected, setSelected] = useState<number[]>([]);
  const [expires, setExpires] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  const submit = async () => {
    if (!resourceId || !selected.length) return;
    setSaving(true);
    setError("");
    try {
      await api.post("/api/resource-shares", {
        resource_type: resourceType,
        resource_id: Number(resourceId),
        target_tenant_ids: selected,
        expires_at: expires ? new Date(expires).toISOString() : null,
      });
      await onDone();
    } catch (reason) {
      setError(reason instanceof HttpError ? reason.message : "共享发送失败");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="modal-mask" onClick={() => !saving && onClose()}>
      <div className="modal-body !max-w-[620px]" onClick={(e) => e.stopPropagation()}>
        <div className="flex items-center justify-between mb-4">
          <div>
            <h3 className="text-lg font-semibold">共享{resourceLabel}</h3>
            <div className="text-xs mt-1" style={{ color: "var(--text-muted)" }}>
              接收租户必须接受；所属租户不能代替对方分配角色。
            </div>
          </div>
          <button type="button" className="btn-ghost !p-2" onClick={onClose}>
            <X className="w-4 h-4" />
          </button>
        </div>
        <div className="space-y-4">
          <div>
            <label className="label">共享的资源 *</label>
            <select
              className="select"
              value={resourceId}
              onChange={(e) => setResourceId(Number(e.target.value))}
              disabled={!resources.length}
            >
              {resources.length ? (
                resources.map((item) => (
                  <option key={item.id} value={item.id}>
                    {item.name}
                  </option>
                ))
              ) : (
                <option value="">当前租户没有可共享资源</option>
              )}
            </select>
          </div>
          <div>
            <div className="flex items-center justify-between mb-1.5">
              <label className="label !mb-0">接收租户 *</label>
              <button
                type="button"
                className="text-xs"
                style={{ color: "var(--accent-primary)" }}
                onClick={() =>
                  setSelected(
                    selected.length === tenants.length
                      ? []
                      : tenants.map((item) => item.id),
                  )
                }
              >
                {selected.length === tenants.length ? "取消全选" : "全选"}
              </button>
            </div>
            <div className="sharing-tenant-grid">
              {tenants.length === 0 && (
                <span style={{ color: "var(--text-muted)" }}>没有其他可用租户</span>
              )}
              {tenants.map((tenant) => {
                const checked = selected.includes(tenant.id);
                return (
                  <label
                    key={tenant.id}
                    className={`sharing-tenant-option ${checked ? "checked" : ""}`}
                  >
                    <span className="min-w-0 flex-1">
                      <span className="block truncate font-medium">{tenant.name}</span>
                      <span className="block text-[11px]" style={{ color: "var(--text-muted)" }}>
                        {tenant.code}
                      </span>
                    </span>
                    <input
                      type="checkbox"
                      checked={checked}
                      onChange={() =>
                        setSelected((current) =>
                          current.includes(tenant.id)
                            ? current.filter((id) => id !== tenant.id)
                            : [...current, tenant.id],
                        )
                      }
                    />
                  </label>
                );
              })}
            </div>
          </div>
          <div>
            <label className="label">有效期（可选）</label>
            <input
              type="datetime-local"
              className="input"
              value={expires}
              onChange={(e) => setExpires(e.target.value)}
            />
          </div>
          {error && (
            <div className="text-sm" style={{ color: "var(--accent-danger)" }}>
              {error}
            </div>
          )}
        </div>
        <div className="flex justify-end gap-2 mt-5">
          <button type="button" className="btn-ghost" onClick={onClose} disabled={saving}>
            取消
          </button>
          <button
            type="button"
            className="btn-primary"
            disabled={saving || !resourceId || !selected.length}
            onClick={submit}
          >
            {saving ? <Loader2 className="w-4 h-4 animate-spin" /> : <Send className="w-4 h-4" />}
            {saving ? "发送中…" : "发送共享请求"}
          </button>
        </div>
      </div>
    </div>
  );
}

