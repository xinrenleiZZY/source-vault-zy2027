"use client";

import { useEffect, useMemo, useState } from "react";
import {
  Building2,
  Check,
  Loader2,
  Pencil,
  Plus,
  Trash2,
  Users,
  X,
} from "lucide-react";

import { api, HttpError } from "@/lib/api";
import { hasPermission } from "@/lib/auth";
import { usePortalAuth } from "@/components/PortalAuthProvider";
import { useBrand } from "@/components/BrandProvider";
import type { MeResponse } from "@/lib/types";
import { formatDateTime } from "@/lib/types";
import SearchInput from "@/components/SearchInput";

interface TenantItem {
  id: number;
  code: string;
  name: string;
  short_name?: string | null;
  tenant_type: "group" | "company";
  parent_tenant_id?: number | null;
  parent_name?: string | null;
  domain?: string | null;
  logo_url?: string | null;
  locale?: string;
  time_zone?: string;
  max_user_count?: number | null;
  expire_at?: string | null;
  status: "active" | "suspended" | "closed";
  remark?: string | null;
  user_count: number;
  role_count: number;
  created_at?: string | null;
}

interface TenantForm {
  id?: number;
  code: string;
  name: string;
  short_name: string;
  tenant_type: "group" | "company";
  parent_tenant_id: string;
  domain: string;
  max_user_count: string;
  expire_at: string;
  status: "active" | "suspended" | "closed";
  remark: string;
}

interface TenantUser {
  id: number;
  username: string;
  display_name?: string | null;
  email?: string | null;
  status?: string;
}

interface TenantMember {
  user_id: number;
  username: string;
  display_name?: string | null;
  status?: string;
  membership_type: string;
  is_default: boolean;
  roles?: Array<{ id: number; name: string; role_code?: string }>;
}

const EMPTY_FORM: TenantForm = {
  code: "",
  name: "",
  short_name: "",
  tenant_type: "company",
  parent_tenant_id: "",
  domain: "",
  max_user_count: "",
  expire_at: "",
  status: "active",
  remark: "",
};

export default function TenantsPage() {
  const { me } = usePortalAuth();
  const [items, setItems] = useState<TenantItem[]>([]);
  const [canManage, setCanManage] = useState(false);
  const [canDeleteTenant, setCanDeleteTenant] = useState(false);
  const [currentTenantId, setCurrentTenantId] = useState<number | null>(null);
  const [loading, setLoading] = useState(true);
  const [toast, setToast] = useState<{ type: string; message: string } | null>(null);
  const [modal, setModal] = useState<
    | { kind: "edit"; form: TenantForm }
    | { kind: "members"; tenant: TenantItem }
    | { kind: "deleteTenant"; tenant: TenantItem }
    | null
  >(null);
  const [saving, setSaving] = useState(false);

  const showToast = (type: string, message: string) => {
    setToast({ type, message });
    window.setTimeout(() => setToast(null), 2800);
  };

  const load = async () => {
    if (!me) return;
    setLoading(true);
    try {
      const tenantResult = await api.get<{
        items: TenantItem[];
        total: number;
      }>("/api/v1/iam/tenants");
      setItems(tenantResult.items || []);
      setCanManage(hasPermission(me.permissions, "iam:tenant:manage"));
      setCurrentTenantId(me.tenant_id ?? null);
      setCanDeleteTenant(
        hasPermission(me.permissions, "iam:tenant:delete") &&
          Boolean(me.roles?.includes("admin"))
      );
    } catch (error) {
      showToast("danger", error instanceof HttpError ? error.message : "租户列表加载失败");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void load();
  }, []);

  const openNew = () =>
    setModal({ kind: "edit", form: { ...EMPTY_FORM } });

  const openEdit = (tenant: TenantItem) =>
    setModal({
      kind: "edit",
      form: {
        id: tenant.id,
        code: tenant.code,
        name: tenant.name,
        short_name: tenant.short_name || "",
        tenant_type: tenant.tenant_type,
        parent_tenant_id: tenant.parent_tenant_id ? String(tenant.parent_tenant_id) : "",
        domain: tenant.domain || "",
        max_user_count: tenant.max_user_count ? String(tenant.max_user_count) : "",
        expire_at: tenant.expire_at ? tenant.expire_at.slice(0, 16) : "",
        status: tenant.status,
        remark: tenant.remark || "",
      },
    });

  const save = async (form: TenantForm) => {
    setSaving(true);
    try {
      const payload = {
        name: form.name.trim(),
        short_name: form.short_name.trim() || null,
        tenant_type: form.tenant_type,
        parent_tenant_id: form.parent_tenant_id ? Number(form.parent_tenant_id) : null,
        domain: form.domain.trim() || null,
        max_user_count: form.max_user_count ? Number(form.max_user_count) : null,
        expire_at: form.expire_at ? new Date(form.expire_at).toISOString() : null,
        status: form.status,
        remark: form.remark.trim() || null,
      };
      if (form.id) {
        await api.patch(`/api/v1/iam/tenants/${form.id}`, payload);
        showToast("success", "租户已更新");
      } else {
        await api.post("/api/v1/iam/tenants", {
          ...payload,
          code: form.code.trim().toLowerCase(),
        });
        showToast("success", "租户已创建，当前管理员已自动加入并分配租户管理员角色");
      }
      setModal(null);
      await load();
    } catch (error) {
      showToast("danger", error instanceof HttpError ? error.message : "保存租户失败");
    } finally {
      setSaving(false);
    }
  };

  const removeTenant = async (tenant: TenantItem) => {
    setSaving(true);
    try {
      await api.delete(`/api/v1/iam/tenants/${tenant.id}`);
      setModal(null);
      await load();
      showToast("success", `租户「${tenant.name}」已删除`);
    } catch (error) {
      showToast(
        "danger",
        error instanceof HttpError ? error.message : "删除租户失败"
      );
    } finally {
      setSaving(false);
    }
  };

  const statusMeta: Record<TenantItem["status"], { label: string; className: string }> = {
    active: { label: "正常", className: "success" },
    suspended: { label: "暂停", className: "warn" },
    closed: { label: "关停", className: "danger" },
  };

  return (
    <div className="space-y-5 animate-fade-in">
      <div className="flex flex-col md:flex-row md:items-end md:justify-between gap-3">
        <div>
          <h1 className="page-title">租户管理</h1>
          <div className="page-subtitle">
            管理集团和公司租户、成员关系及租户状态，共 <b>{items.length}</b> 个租户。
          </div>
        </div>
        {canManage ? (
          <button type="button" className="btn-primary" onClick={openNew}>
            <Plus className="w-4 h-4" /> 新增租户
          </button>
        ) : null}
      </div>

      <div className="panel hud overflow-hidden">
        <div
          className="admin-table-scroll"
          role="region"
          aria-label="租户列表，可横向和纵向滚动"
          tabIndex={0}
        >
          <table className="table admin-table tenants-table">
            <colgroup>
              <col style={{ width: 70 }} />
              <col style={{ width: 220 }} />
              <col style={{ width: 100 }} />
              <col style={{ width: 180 }} />
              <col style={{ width: 200 }} />
              <col style={{ width: 90 }} />
              <col style={{ width: 90 }} />
              <col style={{ width: 100 }} />
              <col style={{ width: 170 }} />
              <col style={{ width: 200 }} />
            </colgroup>
            <thead>
              <tr>
                <th scope="col">#</th>
                <th scope="col">租户名称</th>
                <th scope="col">类型</th>
                <th scope="col">上级租户</th>
                <th scope="col">域名</th>
                <th scope="col">成员</th>
                <th scope="col">角色</th>
                <th scope="col">状态</th>
                <th scope="col">创建时间</th>
                <th scope="col" className="table-action-cell text-right">操作</th>
              </tr>
            </thead>
            <tbody>
              {loading ? (
                <tr>
                  <td colSpan={10} className="py-10 text-center" style={{ color: "var(--text-muted)" }}>
                    <Loader2 className="w-5 h-5 animate-spin inline mr-2" />正在加载…
                  </td>
                </tr>
              ) : items.length === 0 ? (
                <tr>
                  <td colSpan={10} className="py-10 text-center" style={{ color: "var(--text-muted)" }}>
                    暂无租户
                  </td>
                </tr>
              ) : (
                items.map((tenant) => (
                  <tr key={tenant.id}>
                    <td style={{ color: "var(--text-muted)" }}>{tenant.id}</td>
                    <td>
                      <div className="flex items-center gap-2">
                        <Building2 className="w-4 h-4" style={{ color: "var(--accent-primary)" }} />
                        <div className="min-w-0 flex-1">
                          <div className="font-medium truncate" title={tenant.name}>{tenant.name}</div>
                          <code className="text-[11px] block truncate" title={tenant.code} style={{ color: "var(--text-muted)" }}>
                            {tenant.code}
                          </code>
                        </div>
                      </div>
                    </td>
                    <td>
                      <span className="badge">{tenant.tenant_type === "group" ? "集团" : "公司"}</span>
                    </td>
                    <td className="truncate" title={tenant.parent_name || undefined}>
                      {tenant.parent_name || <span style={{ color: "var(--text-muted)" }}>—</span>}
                    </td>
                    <td className="truncate" title={tenant.domain || undefined}>
                      {tenant.domain || <span style={{ color: "var(--text-muted)" }}>—</span>}
                    </td>
                    <td>{tenant.user_count}</td>
                    <td>{tenant.role_count}</td>
                    <td>
                      <span className={`badge ${statusMeta[tenant.status]?.className || ""}`}>
                        {statusMeta[tenant.status]?.label || tenant.status}
                      </span>
                    </td>
                    <td className="whitespace-nowrap" style={{ color: "var(--text-muted)", fontSize: 13 }}>
                      {formatDateTime(tenant.created_at)}
                    </td>
                    <td className="table-action-cell text-right whitespace-nowrap">
                      <button
                        className="btn-ghost !py-1.5 !px-3 text-xs mr-1"
                        onClick={() => setModal({ kind: "members", tenant })}
                      >
                        <Users className="w-3.5 h-3.5" /> 成员
                      </button>
                      {canManage ? (
                        <button
                          className="btn-ghost !py-1.5 !px-3 text-xs"
                          onClick={() => openEdit(tenant)}
                        >
                          <Pencil className="w-3.5 h-3.5" /> 编辑
                        </button>
                      ) : null}
                      {canDeleteTenant ? (
                        <button
                          className="btn-ghost !py-1.5 !px-3 text-xs ml-1"
                          disabled={currentTenantId === tenant.id}
                          title={
                            currentTenantId === tenant.id
                              ? "不能删除当前正在使用的租户"
                              : "删除租户（仅 admin）"
                          }
                          style={{
                            color: "var(--accent-danger)",
                            borderColor:
                              "color-mix(in srgb, var(--accent-danger) 35%, transparent)",
                            opacity: currentTenantId === tenant.id ? 0.5 : 1,
                          }}
                          onClick={() =>
                            currentTenantId !== tenant.id &&
                            setModal({ kind: "deleteTenant", tenant })
                          }
                        >
                          <Trash2 className="w-3.5 h-3.5" /> 删除
                        </button>
                      ) : null}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {modal?.kind === "edit" ? (
        <TenantEditModal
          form={modal.form}
          tenants={items}
          saving={saving}
          canManage={canManage}
          onClose={() => !saving && setModal(null)}
          onSubmit={save}
        />
      ) : null}

      {modal?.kind === "members" ? (
        <TenantMembersModal
          tenant={modal.tenant}
          canManage={canManage}
          onClose={() => setModal(null)}
          onSaved={async () => {
            setModal(null);
            await load();
            showToast("success", "租户成员已更新");
          }}
        />
      ) : null}

      {modal?.kind === "deleteTenant" ? (
        <TenantDeleteModal
          tenant={modal.tenant}
          saving={saving}
          onClose={() => !saving && setModal(null)}
          onConfirm={() => removeTenant(modal.tenant)}
        />
      ) : null}

      {toast ? (
        <div className="toast-wrap">
          <div className={`toast ${toast.type}`}>{toast.message}</div>
        </div>
      ) : null}
    </div>
  );
}

function TenantDeleteModal({
  tenant,
  saving,
  onClose,
  onConfirm,
}: {
  tenant: TenantItem;
  saving: boolean;
  onClose: () => void;
  onConfirm: () => void;
}) {
  return (
    <div className="modal-mask" onClick={onClose}>
      <div
        className="modal-body !max-w-[520px]"
        onClick={(event) => event.stopPropagation()}
      >
        <div className="flex items-center justify-between mb-3">
          <h3 className="text-lg font-semibold">删除租户</h3>
          <button className="btn-ghost !p-2" onClick={onClose} disabled={saving}>
            <X className="w-4 h-4" />
          </button>
        </div>
        <div
          className="rounded-lg border p-3 text-sm"
          style={{
            borderColor:
              "color-mix(in srgb, var(--accent-danger) 40%, var(--border-color))",
            color: "var(--text-secondary)",
          }}
        >
          确定删除租户「<b>{tenant.name}</b>」（<code>{tenant.code}</code>）吗？
          <div className="text-xs mt-2" style={{ color: "var(--text-muted)" }}>
            删除后租户将关闭，全部成员关系、租户角色、组织关系和当前租户会话都会移除。
            用户账号本身保留，但不再拥有该租户访问权。此操作仅允许 admin 执行，
            且不能删除当前正在使用的租户。
          </div>
        </div>
        <div className="flex justify-end gap-2 mt-5">
          <button className="btn-ghost" onClick={onClose} disabled={saving}>
            取消
          </button>
          <button className="btn-danger" onClick={onConfirm} disabled={saving}>
            {saving ? <Loader2 className="w-4 h-4 animate-spin inline" /> : null}
            删除租户
          </button>
        </div>
      </div>
    </div>
  );
}

function TenantEditModal({
  form: initial,
  tenants,
  saving,
  canManage,
  onClose,
  onSubmit,
}: {
  form: TenantForm;
  tenants: TenantItem[];
  saving: boolean;
  canManage: boolean;
  onClose: () => void;
  onSubmit: (form: TenantForm) => Promise<void>;
}) {
  const brand = useBrand();
  const [form, setForm] = useState(initial);
  const set = <K extends keyof TenantForm>(key: K, value: TenantForm[K]) =>
    setForm((current) => ({ ...current, [key]: value }));
  const canSubmit =
    canManage &&
    !!form.code.trim() &&
    !!form.name.trim() &&
    !saving;

  return (
    <div className="modal-mask" onClick={onClose}>
      <div className="modal-body !max-w-[640px]" onClick={(event) => event.stopPropagation()}>
        <div className="flex items-center justify-between mb-4">
          <h3 className="text-lg font-semibold">{form.id ? "编辑租户" : "新增租户"}</h3>
          <button className="btn-ghost !p-2" onClick={onClose} disabled={saving}>
            <X className="w-4 h-4" />
          </button>
        </div>
        <form
          className="space-y-3"
          onSubmit={(event) => {
            event.preventDefault();
            if (canSubmit) void onSubmit(form);
          }}
        >
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="label">租户编码 *</label>
              <input
                className="input font-mono"
                required
                disabled={!!form.id}
                pattern="^[a-z][a-z0-9_-]{1,31}$"
                value={form.code}
                onChange={(event) => set("code", event.target.value.toLowerCase())}
                placeholder="hzx_subcompany"
              />
            </div>
            <div>
              <label className="label">租户类型 *</label>
              <select
                className="select"
                value={form.tenant_type}
                onChange={(event) => set("tenant_type", event.target.value as TenantForm["tenant_type"])}
              >
                <option value="company">公司</option>
                <option value="group">集团</option>
              </select>
            </div>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="label">租户名称 *</label>
              <input
                className="input"
                required
                value={form.name}
                onChange={(event) => set("name", event.target.value)}
                placeholder={`例如：${brand.group.shortName}子公司`}
              />
            </div>
            <div>
              <label className="label">租户简称</label>
              <input
                className="input"
                value={form.short_name}
                onChange={(event) => set("short_name", event.target.value)}
              />
            </div>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="label">上级租户</label>
              <select
                className="select"
                value={form.parent_tenant_id}
                onChange={(event) => set("parent_tenant_id", event.target.value)}
              >
                <option value="">无上级</option>
                {tenants
                  .filter((tenant) => tenant.id !== form.id)
                  .map((tenant) => (
                    <option key={tenant.id} value={tenant.id}>
                      {tenant.name} ({tenant.code})
                    </option>
                  ))}
              </select>
            </div>
            <div>
              <label className="label">绑定域名</label>
              <input
                className="input"
                value={form.domain}
                onChange={(event) => set("domain", event.target.value)}
                placeholder="sub.company.com"
              />
            </div>
          </div>
          <div className="grid grid-cols-3 gap-3">
            <div>
              <label className="label">最大用户数</label>
              <input
                type="number"
                min={1}
                className="input"
                value={form.max_user_count}
                onChange={(event) => set("max_user_count", event.target.value)}
                placeholder="不限"
              />
            </div>
            <div>
              <label className="label">到期时间</label>
              <input
                type="datetime-local"
                className="input"
                value={form.expire_at}
                onChange={(event) => set("expire_at", event.target.value)}
              />
            </div>
            <div>
              <label className="label">状态</label>
              <select
                className="select"
                value={form.status}
                onChange={(event) => set("status", event.target.value as TenantForm["status"])}
              >
                <option value="active">正常</option>
                <option value="suspended">暂停</option>
                <option value="closed">关停</option>
              </select>
            </div>
          </div>
          <div>
            <label className="label">备注</label>
            <textarea
              className="textarea"
              rows={3}
              value={form.remark}
              onChange={(event) => set("remark", event.target.value)}
            />
          </div>
          <div className="flex justify-end gap-2 pt-3 border-t" style={{ borderColor: "var(--border-color)" }}>
            <button type="button" className="btn-ghost" onClick={onClose} disabled={saving}>
              取消
            </button>
            <button type="submit" className="btn-primary" disabled={!canSubmit}>
              {saving ? <Loader2 className="w-4 h-4 animate-spin" /> : null}
              {saving ? "保存中…" : "保存"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

function TenantMembersModal({
  tenant,
  canManage,
  onClose,
  onSaved,
}: {
  tenant: TenantItem;
  canManage: boolean;
  onClose: () => void;
  onSaved: () => Promise<void>;
}) {
  const [users, setUsers] = useState<TenantUser[]>([]);
  const [selected, setSelected] = useState<Record<number, { membership_type: string; is_default: boolean }>>({});
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [keyword, setKeyword] = useState("");

  useEffect(() => {
    let alive = true;
    (async () => {
      setLoading(true);
      try {
        const [optionResult, memberResult] = await Promise.all([
          canManage
            ? api.get<{ items: TenantUser[] }>("/api/v1/iam/tenants/user-options")
            : Promise.resolve({ items: [] }),
          api.get<{ items: TenantMember[] }>(`/api/v1/iam/tenants/${tenant.id}/members`),
        ]);
        if (!alive) return;
        const allUsers = [...optionResult.items];
        for (const member of memberResult.items) {
          if (!allUsers.some((user) => user.id === member.user_id)) {
            allUsers.push({
              id: member.user_id,
              username: member.username,
              display_name: member.display_name,
              status: member.status,
            });
          }
        }
        setUsers(allUsers);
        setSelected(
          Object.fromEntries(
            memberResult.items.map((member) => [
              member.user_id,
              {
                membership_type: member.membership_type,
                is_default: member.is_default,
              },
            ])
          )
        );
      } catch (err) {
        if (alive) setError(err instanceof HttpError ? err.message : "读取租户成员失败");
      } finally {
        if (alive) setLoading(false);
      }
    })();
    return () => {
      alive = false;
    };
  }, [canManage, tenant.id]);

  const visibleUsers = useMemo(() => {
    const query = keyword.trim().toLowerCase();
    if (!query) return users;
    return users.filter(
      (user) =>
        user.username.toLowerCase().includes(query) ||
        (user.display_name || "").toLowerCase().includes(query) ||
        (user.email || "").toLowerCase().includes(query)
    );
  }, [keyword, users]);
  const inactiveSelectedCount = Object.keys(selected).filter((userId) => {
    const user = users.find((item) => item.id === Number(userId));
    return Boolean(user?.status && user.status !== "active");
  }).length;

  const toggle = (userId: number) => {
    if (!canManage) return;
    setSelected((current) => {
      const next = { ...current };
      if (next[userId]) delete next[userId];
      else next[userId] = { membership_type: "employee", is_default: false };
      return next;
    });
  };

  const setDefault = (userId: number) => {
    if (!canManage) return;
    setSelected((current) =>
      Object.fromEntries(
        Object.entries(current).map(([id, value]) => [
          Number(id),
          { ...value, is_default: Number(id) === userId },
        ])
      )
    );
  };

  const save = async () => {
    setSaving(true);
    setError(null);
    try {
      await api.put(`/api/v1/iam/tenants/${tenant.id}/members`, {
        members: Object.entries(selected).map(([userId, value]) => ({
          user_id: Number(userId),
          membership_type: value.membership_type,
          is_default: value.is_default,
        })),
      });
      await onSaved();
    } catch (err) {
      setError(err instanceof HttpError ? err.message : "保存租户成员失败");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="modal-mask" onClick={() => !saving && onClose()}>
      <div className="modal-body !max-w-[760px]" onClick={(event) => event.stopPropagation()}>
        <div className="flex items-center justify-between mb-3">
          <div>
            <h3 className="text-lg font-semibold">租户成员 · {tenant.name}</h3>
            <div className="text-xs mt-1" style={{ color: "var(--text-muted)" }}>
              已选择 {Object.keys(selected).length} 人
              {inactiveSelectedCount
                ? `，其中 ${inactiveSelectedCount} 个停用账号仅保留现有关系`
                : ""}
              ；加入两个以上租户后可切换。
            </div>
          </div>
          <button className="btn-ghost !p-2" onClick={onClose} disabled={saving}>
            <X className="w-4 h-4" />
          </button>
        </div>
        <SearchInput
          containerClassName="mb-3"
          value={keyword}
          onValueChange={setKeyword}
          placeholder="搜索用户名、显示名或邮箱"
          aria-label="搜索租户成员"
        />
        {error ? <div className="mb-3 text-sm" style={{ color: "var(--accent-danger)" }}>{error}</div> : null}
        <div className="max-h-[55vh] overflow-auto rounded-xl border" style={{ borderColor: "var(--border-color)" }}>
          {loading ? (
            <div className="p-10 text-center" style={{ color: "var(--text-muted)" }}>
              <Loader2 className="w-5 h-5 animate-spin inline mr-2" />正在加载…
            </div>
          ) : (
            visibleUsers.map((user) => {
              const value = selected[user.id];
              const inactive = Boolean(user.status && user.status !== "active");
              return (
                <div
                  key={user.id}
                  className="flex flex-col md:flex-row md:items-center gap-2 px-4 py-3 border-b last:border-b-0"
                  style={{ borderColor: "var(--border-color)" }}
                >
                  <label className="flex items-center gap-3 flex-1 cursor-pointer">
                    <input
                      type="checkbox"
                      disabled={!canManage}
                      checked={!!value}
                      onChange={() => toggle(user.id)}
                    />
                    <span>
                      <span className="flex flex-wrap items-center gap-1.5">
                        <strong>{user.display_name || user.username}</strong>
                        {inactive ? <span className="badge warn">账号已停用</span> : null}
                      </span>
                      <small className="block opacity-60">@{user.username} {user.email || ""}</small>
                      {inactive ? (
                        <small className="block" style={{ color: "var(--accent-warn)" }}>
                          可取消勾选以移除租户关系；停用账号不能重新新增。
                        </small>
                      ) : null}
                    </span>
                  </label>
                  {value ? (
                    <div className="flex items-center gap-2">
                      <select
                        className="select !w-28"
                        disabled={!canManage || inactive}
                        value={value.membership_type}
                        onChange={(event) =>
                          setSelected((current) => ({
                            ...current,
                            [user.id]: { ...current[user.id], membership_type: event.target.value },
                          }))
                        }
                      >
                        <option value="employee">员工</option>
                        <option value="guest">访客</option>
                        <option value="supplier">供应商</option>
                        <option value="service">系统账号</option>
                      </select>
                      <button
                        type="button"
                        className={`badge ${value.is_default ? "success" : ""}`}
                        disabled={!canManage || inactive}
                        onClick={() => setDefault(user.id)}
                      >
                        {value.is_default ? <Check className="w-3 h-3" /> : null}
                        默认租户
                      </button>
                    </div>
                  ) : null}
                </div>
              );
            })
          )}
        </div>
        <div className="flex justify-end gap-2 pt-4">
          <button className="btn-ghost" onClick={onClose} disabled={saving}>取消</button>
          {canManage ? (
            <button className="btn-primary" onClick={() => void save()} disabled={saving || loading}>
              {saving ? <Loader2 className="w-4 h-4 animate-spin" /> : null}
              保存成员
            </button>
          ) : null}
        </div>
      </div>
    </div>
  );
}
