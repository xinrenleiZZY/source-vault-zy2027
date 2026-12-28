"use client";

import { useEffect, useMemo, useState } from "react";
import {
  Building2,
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
import type { MeResponse, Role } from "@/lib/types";
import SearchInput from "@/components/SearchInput";
import ResponsiveRoleTags from "@/components/ResponsiveRoleTags";

interface Organization {
  id: number;
  parent_id?: number | null;
  code: string;
  name: string;
  org_type: string;
  path: string;
  depth: number;
  sort_order: number;
  status: "enabled" | "disabled";
  user_count: number;
  subtree_user_count: number;
}

interface OrgForm {
  id?: number;
  code: string;
  name: string;
  parent_id: string;
  org_type: "group" | "company" | "department" | "team";
  sort_order: number;
  status: "enabled" | "disabled";
}

interface OrgMemberUser {
  user_id: number;
  username: string;
  display_name?: string | null;
  email?: string | null;
  status?: string;
  org_ids: number[];
  primary_org_id?: number | null;
  roles?: {
    id: number;
    role_code: string;
    name: string;
  }[];
}

const EMPTY_FORM: OrgForm = {
  code: "",
  name: "",
  parent_id: "",
  org_type: "department",
  sort_order: 0,
  status: "enabled",
};

export default function OrganizationsPage() {
  const { me } = usePortalAuth();
  const [items, setItems] = useState<Organization[]>([]);
  const [canManage, setCanManage] = useState(false);
  const [loading, setLoading] = useState(true);
  const [modal, setModal] = useState<
    | { kind: "edit"; form: OrgForm }
    | { kind: "members"; org: Organization }
    | { kind: "delete"; org: Organization }
    | null
  >(null);
  const [saving, setSaving] = useState(false);
  const [toast, setToast] = useState<{ type: string; message: string } | null>(null);

  const showToast = (type: string, message: string) => {
    setToast({ type, message });
    window.setTimeout(() => setToast(null), 2600);
  };

  const load = async () => {
    if (!me) return;
    setLoading(true);
    try {
      const orgResult = await api.get<{
        items: Organization[];
        total: number;
      }>("/api/v1/iam/orgs");
      setItems(orgResult.items || []);
      setCanManage(hasPermission(me.permissions, "iam:org:manage"));
    } catch (error) {
      showToast("danger", error instanceof HttpError ? error.message : "组织架构加载失败");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void load();
  }, []);

  const save = async (form: OrgForm) => {
    setSaving(true);
    try {
      const payload = {
        code: form.code.trim(),
        name: form.name.trim(),
        parent_id: form.parent_id ? Number(form.parent_id) : null,
        org_type: form.org_type,
        sort_order: Number(form.sort_order) || 0,
        status: form.status,
      };
      if (form.id) {
        await api.patch(`/api/v1/iam/orgs/${form.id}`, {
          name: payload.name,
          parent_id: payload.parent_id,
          org_type: payload.org_type,
          sort_order: payload.sort_order,
          status: payload.status,
        });
      } else {
        await api.post("/api/v1/iam/orgs", payload);
      }
      setModal(null);
      await load();
      showToast("success", form.id ? "组织已更新" : "组织已创建");
    } catch (error) {
      showToast("danger", error instanceof HttpError ? error.message : "保存组织失败");
    } finally {
      setSaving(false);
    }
  };

  const remove = async (org: Organization) => {
    setSaving(true);
    try {
      await api.delete(`/api/v1/iam/orgs/${org.id}`);
      setModal(null);
      await load();
      showToast("success", "组织已删除");
    } catch (error) {
      showToast(
        "danger",
        error instanceof HttpError ? error.message : "删除组织失败"
      );
    } finally {
      setSaving(false);
    }
  };

  const typeLabel = useMemo(
    () =>
      ({
        group: "集团",
        company: "公司",
        department: "部门",
        team: "团队",
      }) as Record<string, string>,
    []
  );

  return (
    <div className="space-y-5 animate-fade-in">
      <div className="flex flex-col md:flex-row md:items-end md:justify-between gap-3">
        <div>
          <h1 className="page-title">组织架构</h1>
          <div className="page-subtitle">
            管理租户部门树、用户所属组织和数据范围基础，共 <b>{items.length}</b> 个节点。
          </div>
        </div>
        {canManage ? (
          <button
            className="btn-primary"
            onClick={() => setModal({ kind: "edit", form: { ...EMPTY_FORM } })}
          >
            <Plus className="w-4 h-4" /> 新增组织
          </button>
        ) : null}
      </div>

      <div className="panel hud overflow-hidden">
        <div
          className="admin-table-scroll"
          role="region"
          aria-label="组织架构列表，可横向和纵向滚动"
          tabIndex={0}
        >
          <table className="table admin-table orgs-table">
            <colgroup>
              <col style={{ width: 480 }} />
              <col style={{ width: 100 }} />
              <col style={{ width: 110 }} />
              <col style={{ width: 140 }} />
              <col style={{ width: 110 }} />
              <col style={{ width: 260 }} />
            </colgroup>
            <thead>
              <tr>
                <th scope="col">组织</th>
                <th scope="col">类型</th>
                <th scope="col">直属成员</th>
                <th scope="col" title="包含本组织及所有下级组织，按用户去重">
                  下级累计成员
                </th>
                <th scope="col">状态</th>
                <th scope="col" className="table-action-cell text-right">操作</th>
              </tr>
            </thead>
            <tbody>
            {loading ? (
              <tr>
                <td colSpan={6} className="py-10 text-center" style={{ color: "var(--text-muted)" }}>
                  <Loader2 className="w-5 h-5 animate-spin inline mr-2" />正在加载…
                </td>
              </tr>
            ) : items.length === 0 ? (
              <tr>
                <td colSpan={6} className="py-10 text-center" style={{ color: "var(--text-muted)" }}>
                  暂无组织节点
                </td>
              </tr>
            ) : (
              items.map((org) => (
                <tr key={org.id}>
                  <td>
                    <div
                      className="flex items-center gap-2"
                      style={{ paddingLeft: `${Math.max(0, org.depth - 1) * 20}px` }}
                    >
                      <Building2 className="w-4 h-4" style={{ color: "var(--accent-primary)" }} />
                      <div className="min-w-0 flex-1">
                        <div className="font-medium truncate" title={org.name}>{org.name}</div>
                        <code className="text-[11px] block truncate" title={`${org.code} · ${org.path}`} style={{ color: "var(--text-muted)" }}>
                          {org.code} · {org.path}
                        </code>
                      </div>
                    </div>
                  </td>
                  <td><span className="badge">{typeLabel[org.org_type] || org.org_type}</span></td>
                  <td>{org.user_count}</td>
                  <td title="包含本组织及所有下级组织，按用户去重">
                    {org.subtree_user_count}
                  </td>
                  <td>
                    <span className={`badge ${org.status === "enabled" ? "success" : "danger"}`}>
                      {org.status === "enabled" ? "启用" : "停用"}
                    </span>
                  </td>
                  <td className="table-action-cell text-right whitespace-nowrap">
                    <button
                      className="btn-ghost !py-1.5 !px-3 text-xs mr-1"
                      onClick={() => setModal({ kind: "members", org })}
                    >
                      <Users className="w-3.5 h-3.5" /> 成员
                    </button>
                    {canManage ? (
                      <>
                        <button
                          className="btn-ghost !py-1.5 !px-3 text-xs mr-1"
                          onClick={() =>
                            setModal({
                              kind: "edit",
                              form: {
                                id: org.id,
                                code: org.code,
                                name: org.name,
                                parent_id: org.parent_id
                                  ? String(org.parent_id)
                                  : "",
                                org_type:
                                  org.org_type as OrgForm["org_type"],
                                sort_order: org.sort_order,
                                status: org.status,
                              },
                            })
                          }
                        >
                          <Pencil className="w-3.5 h-3.5" /> 编辑
                        </button>
                        {(() => {
                          const hasChildren = items.some(
                            (item) => item.parent_id === org.id
                          );
                          const blocked =
                            hasChildren || org.user_count > 0;
                          const reason = hasChildren
                            ? "存在下级组织，不能删除"
                            : org.user_count > 0
                            ? `仍有 ${org.user_count} 名直属成员，不能删除`
                            : "删除组织";
                          return (
                            <button
                              className="btn-ghost !py-1.5 !px-3 text-xs"
                              disabled={blocked}
                              title={reason}
                              style={
                                blocked
                                  ? {
                                      opacity: 0.45,
                                      cursor: "not-allowed",
                                    }
                                  : {
                                      color: "var(--accent-danger)",
                                      borderColor:
                                        "color-mix(in srgb, var(--accent-danger) 35%, transparent)",
                                    }
                              }
                              onClick={() =>
                                !blocked &&
                                setModal({ kind: "delete", org })
                              }
                            >
                              <Trash2 className="w-3.5 h-3.5" /> 删除
                            </button>
                          );
                        })()}
                      </>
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
        <OrgEditModal
          form={modal.form}
          orgs={items}
          saving={saving}
          onClose={() => !saving && setModal(null)}
          onSubmit={save}
        />
      ) : null}

      {modal?.kind === "members" ? (
        <OrgMembersModal
          org={modal.org}
          canManage={canManage}
          onClose={() => setModal(null)}
          onSaved={async () => {
            setModal(null);
            await load();
            showToast("success", "组织成员已更新");
          }}
        />
      ) : null}

      {modal?.kind === "delete" ? (
        <div
          className="modal-mask"
          onClick={() => !saving && setModal(null)}
        >
          <div
            className="modal-body !max-w-[440px]"
            onClick={(event) => event.stopPropagation()}
          >
            <div className="flex items-center justify-between mb-3">
              <h3 className="text-lg font-semibold">删除组织</h3>
              <button
                className="btn-ghost !p-2"
                onClick={() => !saving && setModal(null)}
                disabled={saving}
              >
                <X className="w-4 h-4" />
              </button>
            </div>
            <div
              className="text-sm mb-5"
              style={{ color: "var(--text-secondary)" }}
            >
              确定删除组织「{modal.org.name}」吗？删除后该组织将不再出现在组织架构中。
            </div>
            <div className="flex justify-end gap-2">
              <button
                className="btn-ghost"
                onClick={() => setModal(null)}
                disabled={saving}
              >
                取消
              </button>
              <button
                className="btn-danger"
                onClick={() => void remove(modal.org)}
                disabled={saving}
              >
                {saving ? (
                  <Loader2 className="w-4 h-4 animate-spin" />
                ) : (
                  <Trash2 className="w-4 h-4" />
                )}
                确认删除
              </button>
            </div>
          </div>
        </div>
      ) : null}

      {toast ? <div className="toast-wrap"><div className={`toast ${toast.type}`}>{toast.message}</div></div> : null}
    </div>
  );
}

function OrgEditModal({
  form: initial,
  orgs,
  saving,
  onClose,
  onSubmit,
}: {
  form: OrgForm;
  orgs: Organization[];
  saving: boolean;
  onClose: () => void;
  onSubmit: (form: OrgForm) => Promise<void>;
}) {
  const [form, setForm] = useState(initial);
  const set = <K extends keyof OrgForm>(key: K, value: OrgForm[K]) =>
    setForm((current) => ({ ...current, [key]: value }));
  return (
    <div className="modal-mask" onClick={onClose}>
      <div className="modal-body !max-w-[520px]" onClick={(e) => e.stopPropagation()}>
        <div className="flex items-center justify-between mb-4">
          <h3 className="text-lg font-semibold">{form.id ? "编辑组织" : "新增组织"}</h3>
          <button className="btn-ghost !p-2" onClick={onClose} disabled={saving}><X className="w-4 h-4" /></button>
        </div>
        <form
          className="space-y-3"
          onSubmit={(e) => { e.preventDefault(); if (form.code && form.name) void onSubmit(form); }}
        >
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="label">组织编码 *</label>
              <input className="input font-mono" required disabled={!!form.id} value={form.code}
                onChange={(e) => set("code", e.target.value.toLowerCase())} />
            </div>
            <div>
              <label className="label">组织名称 *</label>
              <input className="input" required value={form.name} onChange={(e) => set("name", e.target.value)} />
            </div>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="label">上级组织</label>
              <select className="select" value={form.parent_id} onChange={(e) => set("parent_id", e.target.value)}>
                <option value="">无上级</option>
                {orgs.filter((org) => org.id !== form.id).map((org) => (
                  <option key={org.id} value={org.id}>{org.name}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="label">组织类型</label>
              <select className="select" value={form.org_type}
                onChange={(e) => set("org_type", e.target.value as OrgForm["org_type"])}>
                <option value="group">集团</option><option value="company">公司</option>
                <option value="department">部门</option><option value="team">团队</option>
              </select>
            </div>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="label">排序</label>
              <input type="number" className="input" value={form.sort_order}
                onChange={(e) => set("sort_order", Number(e.target.value) || 0)} />
            </div>
            <div>
              <label className="label">状态</label>
              <select className="select" value={form.status}
                onChange={(e) => set("status", e.target.value as OrgForm["status"])}>
                <option value="enabled">启用</option><option value="disabled">停用</option>
              </select>
            </div>
          </div>
          <div className="flex justify-end gap-2 pt-3">
            <button type="button" className="btn-ghost" onClick={onClose} disabled={saving}>取消</button>
            <button type="submit" className="btn-primary" disabled={saving || !form.code || !form.name}>
              {saving ? <Loader2 className="w-4 h-4 animate-spin" /> : null}保存
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

function OrgMembersModal({
  org,
  canManage,
  onClose,
  onSaved,
}: {
  org: Organization;
  canManage: boolean;
  onClose: () => void;
  onSaved: () => Promise<void>;
}) {
  const [users, setUsers] = useState<OrgMemberUser[]>([]);
  const [assignments, setAssignments] = useState<Record<number, { org_ids: number[]; primary_org_id?: number | null }>>({});
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [keyword, setKeyword] = useState("");
  const [roleId, setRoleId] = useState<number | "">("");
  const [roles, setRoles] = useState<Role[]>([]);

  useEffect(() => {
    let alive = true;
    (async () => {
      setLoading(true);
      try {
        const [data, roleCatalog] = await Promise.all([
          api.get<{ items: OrgMemberUser[] }>(
            "/api/v1/iam/orgs/user-assignments"
          ),
          api.get<Role[]>("/api/v1/iam/roles").catch(() => []),
        ]);
        if (!alive) return;
        setUsers(data.items || []);
        setRoles(roleCatalog);
        setAssignments(
          Object.fromEntries(
            (data.items || []).map((user) => [
              user.user_id,
              {
                org_ids: user.org_ids,
                primary_org_id: user.primary_org_id || null,
              },
            ])
          )
        );
      } catch (err) {
        if (alive) setError(err instanceof HttpError ? err.message : "读取组织成员失败");
      } finally {
        if (alive) setLoading(false);
      }
    })();
    return () => { alive = false; };
  }, [org.id]);

  const filtered = users.filter((user) => {
    const q = keyword.trim().toLowerCase();
    const matchesKeyword =
      !q ||
      user.username.toLowerCase().includes(q) ||
      (user.display_name || "").toLowerCase().includes(q) ||
      (user.email || "").toLowerCase().includes(q);
    const matchesRole =
      roleId === "" ||
      (user.roles || []).some((role) => role.id === roleId);
    return matchesKeyword && matchesRole;
  });

  const includedInFiltered = filtered.filter((user) =>
    (assignments[user.user_id]?.org_ids || []).includes(org.id)
  ).length;
  const allFilteredSelected =
    filtered.length > 0 && includedInFiltered === filtered.length;

  const setUserIncluded = (
    current: Record<
      number,
      { org_ids: number[]; primary_org_id?: number | null }
    >,
    userId: number,
    included: boolean
  ) => {
    const value = current[userId] || {
      org_ids: [],
      primary_org_id: null,
    };
    const currentlyIncluded = value.org_ids.includes(org.id);
    if (currentlyIncluded === included) return value;
    const org_ids = included
      ? [...value.org_ids, org.id]
      : value.org_ids.filter((id) => id !== org.id);
    return {
      org_ids,
      primary_org_id:
        value.primary_org_id === org.id && !included
          ? org_ids[0] || null
          : value.primary_org_id,
    };
  };

  const toggle = (userId: number) => {
    if (!canManage) return;
    setAssignments((current) => {
      const included = (current[userId]?.org_ids || []).includes(org.id);
      return {
        ...current,
        [userId]: setUserIncluded(current, userId, !included),
      };
    });
  };

  const toggleAllFiltered = () => {
    if (!canManage || filtered.length === 0) return;
    setAssignments((current) => {
      const next = { ...current };
      for (const user of filtered) {
        next[user.user_id] = setUserIncluded(
          current,
          user.user_id,
          !allFilteredSelected
        );
      }
      return next;
    });
  };

  const setPrimary = (userId: number) => {
    if (!canManage) return;
    setAssignments((current) => ({
      ...current,
      [userId]: {
        ...(current[userId] || { org_ids: [] }),
        primary_org_id: org.id,
      },
    }));
  };

  const save = async () => {
    setSaving(true);
    setError(null);
    try {
      const changed = users.filter((user) => {
        const originalIds = [...user.org_ids].sort((a, b) => a - b);
        const nextIds = [
          ...(assignments[user.user_id]?.org_ids || []),
        ].sort((a, b) => a - b);
        return (
          originalIds.join(",") !== nextIds.join(",") ||
          (user.primary_org_id || null) !==
            (assignments[user.user_id]?.primary_org_id || null)
        );
      });
      for (let index = 0; index < changed.length; index += 8) {
        await Promise.all(
          changed.slice(index, index + 8).map((user) =>
            api.put(`/api/v1/iam/users/${user.user_id}/orgs`, {
              org_ids: assignments[user.user_id]?.org_ids || [],
              primary_org_id:
                assignments[user.user_id]?.primary_org_id || null,
            })
          )
        );
      }
      await onSaved();
    } catch (err) {
      setError(err instanceof HttpError ? err.message : "保存组织成员失败");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="modal-mask" onClick={() => !saving && onClose()}>
      <div
        className="modal-body org-member-modal"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="org-member-head">
          <span className="org-member-head-icon">
            <Users />
          </span>
          <div className="min-w-0 flex-1">
            <h3>组织成员 · {org.name}</h3>
            <p>
              勾选表示加入该组织；主组织决定“本人/本部门/本部门及下级”的起点。
              主管还需要对应的管理权限，且目标用户必须位于其管理范围内。
            </p>
          </div>
          <button
            type="button"
            className="btn-ghost !p-2"
            onClick={onClose}
            disabled={saving}
            aria-label="关闭组织成员弹窗"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="org-member-toolbar">
          <SearchInput
            containerClassName="org-member-search"
            value={keyword}
            onValueChange={setKeyword}
            placeholder="搜索姓名、用户名或邮箱"
            aria-label="搜索组织成员"
          />
          <select
            className="input org-member-role-filter"
            value={roleId}
            onChange={(event) =>
              setRoleId(
                event.target.value ? Number(event.target.value) : ""
              )
            }
            aria-label="按角色筛选组织成员"
          >
            <option value="">全部角色</option>
            {roles.map((role) => (
              <option key={role.id} value={role.id}>
                {role.name}（{role.role_code}）
              </option>
            ))}
          </select>
          <button
            type="button"
            className="btn-ghost org-member-select-all"
            disabled={!canManage || filtered.length === 0}
            onClick={toggleAllFiltered}
            title="只作用于当前搜索和角色筛选结果"
          >
            {allFilteredSelected ? "取消全选" : "全选筛选结果"}
          </button>
          <span
            className="org-member-count"
          >
            当前已选 <b>{includedInFiltered}</b> / {filtered.length}
          </span>
        </div>

        {error ? (
          <div className="org-member-error">{error}</div>
        ) : null}

        <div className="org-member-list">
          {loading ? (
            <div className="org-member-empty">
              <Loader2 className="w-5 h-5 animate-spin" />
              <span>正在加载组织成员…</span>
            </div>
          ) : filtered.length === 0 ? (
            <div className="org-member-empty">
              <Users className="w-7 h-7 opacity-45" />
              <strong>没有匹配的成员</strong>
              <span>请调整姓名搜索或角色筛选条件。</span>
            </div>
          ) : filtered.map((user) => {
            const value = assignments[user.user_id] || { org_ids: [], primary_org_id: null };
            const included = value.org_ids.includes(org.id);
            const name = user.display_name || user.username;
            const initial = Array.from(name.trim())[0]?.toUpperCase() || "U";
            return (
              <div
                key={user.user_id}
                className={`org-member-row ${included ? "is-selected" : ""}`}
              >
                <label className="org-member-check">
                  <input
                    type="checkbox"
                    disabled={!canManage}
                    checked={included}
                    onChange={() => toggle(user.user_id)}
                    aria-label={`选择 ${name}`}
                  />
                </label>
                <span className="org-member-avatar">{initial}</span>
                <div className="org-member-identity">
                  <span className="org-member-name">
                    <strong>{name}</strong>
                    {user.status && user.status !== "active" ? (
                      <span className="badge warn">账号已停用</span>
                    ) : null}
                  </span>
                  <span className="org-member-account">
                    @{user.username}
                    {user.email ? <b>{user.email}</b> : null}
                  </span>
                </div>
                <div className="org-member-roles">
                  <ResponsiveRoleTags
                    roles={user.roles || []}
                    emptyLabel="无角色"
                  />
                </div>
                {included ? (
                  <button
                    type="button"
                    className={`org-member-primary ${value.primary_org_id === org.id ? "is-primary" : ""}`}
                    disabled={!canManage}
                    onClick={() => setPrimary(user.user_id)}
                  >
                    {value.primary_org_id === org.id ? "主组织" : "设为主组织"}
                  </button>
                ) : (
                  <span className="org-member-primary-placeholder" />
                )}
              </div>
            );
          })}
        </div>

        <div className="org-member-footer">
          <span>当前筛选结果已选择 {includedInFiltered} 名成员</span>
          <div>
            <button className="btn-ghost" onClick={onClose} disabled={saving}>取消</button>
            {canManage ? <button className="btn-primary" disabled={saving || loading} onClick={() => void save()}>
              {saving ? <Loader2 className="w-4 h-4 animate-spin" /> : null}保存成员
            </button> : null}
          </div>
        </div>
      </div>
    </div>
  );
}
