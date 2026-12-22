"use client";

/**
 * 用户管理页（管理员）：
 *   - 表格列出用户（分页 + 搜索）
 *   - 新增 / 编辑 / 删除用户
 *   - 为用户分配角色（多选）
 *   - 最后一个 admin 保护（后端也保护）
 */
import { useEffect, useMemo, useRef, useState } from "react";
import {
  Loader2,
  Pencil,
  Plus,
  Shield,
  ShieldCheck,
  SlidersHorizontal,
  Trash2,
  UserPlus,
  X,
} from "lucide-react";

import { api, HttpError } from "@/lib/api";
import SearchInput from "@/components/SearchInput";
import ResponsiveRoleTags from "@/components/ResponsiveRoleTags";
import { hasPermission } from "@/lib/auth";
import { usePortalAuth } from "@/components/PortalAuthProvider";
import DataScopeEditor, {
  type DataScopeOrg,
  type DataScopeRule,
} from "@/components/DataScopeEditor";
import type { Paginated, Role, User } from "@/lib/types";
import { formatDateTime } from "@/lib/types";
import {
  PASSWORD_RULE,
  USERNAME_RULE,
  validatePassword,
  validateUsername,
} from "@/lib/validation";

interface UserFull extends User {
  roles: Role[];
}

// ---- 表单状态 ----
interface UserForm {
  id?: number;
  username: string;
  password: string; // 新建必填，编辑为空则不改
  display_name: string;
  email: string;
  enabled: boolean;
  role_ids: number[];
}

const EMPTY: UserForm = {
  username: "",
  password: "",
  display_name: "",
  email: "",
  enabled: true,
  role_ids: [],
};

export default function UsersManagement({
  mode = "users",
}: {
  mode?: "users" | "employees";
}) {
  const employeeView = mode === "employees";
  const { me: currentUser } = usePortalAuth();
  const [items, setItems] = useState<UserFull[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [pageSize] = useState(20);
  const [roles, setRoles] = useState<Role[]>([]);
  const [q, setQ] = useState("");
  const [appliedQuery, setAppliedQuery] = useState("");
  const [roleId, setRoleId] = useState<number | "">("");
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [canCreate, setCanCreate] = useState(false);
  const [canUpdate, setCanUpdate] = useState(false);
  const [canDelete, setCanDelete] = useState(false);
  const [canPurge, setCanPurge] = useState(false);
  const [canResetPassword, setCanResetPassword] = useState(false);
  const [canAssignRoles, setCanAssignRoles] = useState(false);
  const [canReadDataScope, setCanReadDataScope] = useState(false);
  const [canAssignDataScope, setCanAssignDataScope] = useState(false);
  const [canReadOrg, setCanReadOrg] = useState(false);
  const [toast, setToast] = useState<{ t: string; m: string } | null>(null);
  const showToast = (t: string, m: string) => {
    setToast({ t, m });
    setTimeout(() => setToast(null), 2600);
  };

  const [modal, setModal] = useState<
    | { kind: "edit"; form: UserForm }
    | { kind: "roles"; id: number; username: string; name: string; role_ids: number[] }
    | { kind: "dataScope"; id: number; name: string }
    | { kind: "remove"; id: number; name: string }
    | null
  >(null);
  const [saving, setSaving] = useState(false);
  const loadSequenceRef = useRef(0);

  const load = async (p = page) => {
    const sequence = ++loadSequenceRef.current;
    setLoading(true);
    setLoadError(null);
    try {
      const u = await api.get<Paginated<UserFull>>(
        `/api/users?page=${p}&page_size=${pageSize}${
          appliedQuery.trim()
            ? `&keyword=${encodeURIComponent(appliedQuery.trim())}`
            : ""
        }${roleId ? `&role_id=${roleId}` : ""}${
          employeeView ? "&membership_type=employee" : ""
        }`
      );
      if (sequence !== loadSequenceRef.current) return;
      setItems(u.items);
      setTotal(u.total);
      const permissions = currentUser?.permissions || [];
      setCanCreate(hasPermission(permissions, "iam:user:create"));
      setCanUpdate(hasPermission(permissions, "iam:user:update"));
      setCanDelete(hasPermission(permissions, "iam:user:delete"));
      setCanPurge(hasPermission(permissions, "iam:user:purge"));
      setCanResetPassword(
        hasPermission(permissions, "iam:user:reset-password")
      );
      const canReadRoles = hasPermission(permissions, "iam:role:read");
      setCanAssignRoles(
        canReadRoles && hasPermission(permissions, "iam:role:assign")
      );
      setCanReadDataScope(
        hasPermission(permissions, "iam:data-scope:read")
      );
      setCanAssignDataScope(
        hasPermission(permissions, "iam:data-scope:assign")
      );
      setCanReadOrg(hasPermission(permissions, "iam:org:read"));
      if (canReadRoles) {
        try {
          const roleCatalog = await api.get<Role[]>("/api/v1/iam/roles");
          if (sequence === loadSequenceRef.current) setRoles(roleCatalog);
        } catch {
          // Role catalog is optional for read-only user management.
          if (sequence === loadSequenceRef.current) setRoles([]);
        }
      } else {
        setRoles([]);
      }
    } catch (error) {
      if (sequence !== loadSequenceRef.current) return;
      setLoadError(
        error instanceof HttpError
          ? error.message
          : "用户列表加载失败，请稍后重试"
      );
    } finally {
      if (sequence === loadSequenceRef.current) setLoading(false);
    }
  };

  useEffect(() => {
    const t = setTimeout(() => setAppliedQuery(q.trim()), 320);
    return () => clearTimeout(t);
  }, [q]);

  useEffect(() => {
    void load(page);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [page, appliedQuery, roleId]);

  const totalPages = Math.max(1, Math.ceil(total / pageSize));

  const openNew = () => setModal({ kind: "edit", form: { ...EMPTY } });
  const openEdit = (u: UserFull) =>
    setModal({
      kind: "edit",
      form: {
        id: u.id,
        username: u.username,
        password: "",
        display_name: u.display_name || "",
        email: u.email || "",
        enabled: u.enabled,
        role_ids: (u.roles || []).map((r) => r.id),
      },
    });

  const rolesForUsername = (username: string) =>
    roles.filter(
      (role) =>
        role.role_code !== "admin" ||
        (
          username.trim().toLowerCase() === "admin" &&
          currentUser?.username.toLowerCase() === "admin"
        )
    );

  const save = async (form: UserForm) => {
    setSaving(true);
    try {
      if (form.id) {
        const patch: any = {};
        if (form.display_name !== undefined) patch.display_name = form.display_name || null;
        if (form.email !== undefined) patch.email = form.email || null;
        patch.enabled = form.enabled;
        if (
          form.password &&
          canResetPassword &&
          currentUser?.id !== form.id
        ) {
          patch.password = form.password; // 空 = 不改
        }
        await api.put(`/api/users/${form.id}`, patch);
        if (canAssignRoles && currentUser?.id !== form.id) {
          await api.put(`/api/users/${form.id}/roles`, { iam_role_ids: form.role_ids });
        }
        showToast("success", "用户已更新");
      } else {
        await api.post("/api/users", {
          username: form.username,
          password: form.password,
          display_name: form.display_name || null,
          email: form.email || null,
          enabled: form.enabled,
          iam_role_ids: form.role_ids,
        });
        showToast("success", "用户已创建");
      }
      setModal(null);
      await load(page);
    } catch (e) {
      showToast("danger", e instanceof HttpError ? e.message : "保存失败");
    } finally {
      setSaving(false);
    }
  };

  const setRolesForUser = async (id: number, role_ids: number[]) => {
    setSaving(true);
    try {
      await api.put(`/api/users/${id}/roles`, { iam_role_ids: role_ids });
      showToast("success", "角色已更新");
      setModal(null);
      await load(page);
    } catch (e) {
      showToast("danger", e instanceof HttpError ? e.message : "更新失败");
    } finally {
      setSaving(false);
    }
  };

  const setDataScopesForUser = async (
    id: number,
    rules: DataScopeRule[]
  ) => {
    setSaving(true);
    try {
      await api.put(`/api/v1/iam/users/${id}/data-scopes`, {
        scopes: rules.map((rule) => ({
          resource_code: rule.resource_code,
          scope_type: rule.scope_type,
          org_ids: rule.org_ids,
          include_self: rule.include_self,
          effect: rule.effect,
          effective_from: rule.effective_from || null,
          effective_to: rule.effective_to || null,
          field_mask: rule.field_mask,
        })),
      });
      showToast("success", "用户数据范围已更新");
      setModal(null);
    } catch (e) {
      showToast("danger", e instanceof HttpError ? e.message : "更新失败");
    } finally {
      setSaving(false);
    }
  };

  const unbindFromTenant = async (id: number) => {
    setSaving(true);
    try {
      await api.delete(`/api/users/${id}/membership`);
      showToast("success", "已解绑当前租户，账号本身保留");
      setModal(null);
      if (items.length === 1 && page > 1) setPage(page - 1);
      else await load(page);
    } catch (e) {
      showToast("danger", e instanceof HttpError ? e.message : "解绑失败");
      setSaving(false);
    }
  };

  const permanentlyDelete = async (id: number) => {
    setSaving(true);
    try {
      await api.delete(`/api/users/${id}`);
      showToast("success", "用户账号及全部租户身份已永久删除");
      setModal(null);
      if (items.length === 1 && page > 1) setPage(page - 1);
      else await load(page);
    } catch (e) {
      showToast("danger", e instanceof HttpError ? e.message : "永久删除失败");
      setSaving(false);
    }
  };

  return (
    <div className="space-y-5 animate-fade-in">
      <div className="flex flex-col md:flex-row md:items-end md:justify-between gap-3">
        <div>
          <h1 className="page-title">{employeeView ? "员工列表" : "用户管理"}</h1>
          <div className="page-subtitle">
            {employeeView
              ? "查看当前租户员工账号、成员状态和角色。"
              : "管理门户账户、分配角色。"}
            共 <b>{total}</b> 位{employeeView ? "员工" : "用户"}。
          </div>
        </div>
        <div className="flex flex-wrap gap-2">
          <SearchInput
            value={q}
            onValueChange={setQ}
            containerClassName="!w-60 max-w-full"
            placeholder={employeeView ? "搜索员工姓名 / 账号 / 邮箱" : "搜索用户名 / 显示名 / 邮箱"}
            aria-label={employeeView ? "搜索员工" : "搜索用户"}
          />
          {roles.length > 0 ? (
            <select
              className="input !w-56"
              value={roleId}
              onChange={(event) => {
                setPage(1);
                setRoleId(
                  event.target.value ? Number(event.target.value) : ""
                );
              }}
              aria-label="按角色筛选用户"
              title="按角色筛选用户"
            >
              <option value="">全部角色</option>
              {roles.map((role) => (
                <option key={role.id} value={role.id}>
                  {role.name}（{role.role_code}）
                </option>
              ))}
            </select>
          ) : null}
          {canCreate && !employeeView ? (
            <button type="button" className="btn-primary" onClick={openNew}>
              <UserPlus className="w-4 h-4" /> 新增用户
            </button>
          ) : null}
        </div>
      </div>

      {loadError ? (
        <div
          role="alert"
          className="panel p-4 flex items-center gap-3"
          style={{
            color: "var(--accent-danger)",
            borderColor: "color-mix(in srgb, var(--accent-danger) 40%, var(--border-color))",
          }}
        >
          <ShieldCheck className="w-5 h-5 shrink-0" />
          <div className="flex-1">
            <div className="font-medium">用户列表加载失败</div>
            <div className="text-xs mt-1">{loadError}</div>
          </div>
          <button type="button" className="btn-ghost" onClick={() => void load(page)}>
            重试
          </button>
        </div>
      ) : null}

      <div className="panel hud overflow-hidden">
        <div
          className="admin-table-scroll"
          role="region"
          aria-label="用户列表，可横向和纵向滚动"
          tabIndex={0}
        >
          <table className={`table admin-table ${employeeView ? "employee-table" : "users-table"}`}>
            <colgroup>
              <col style={{ width: 60 }} />
              <col style={{ width: 190 }} />
              <col style={{ width: 130 }} />
              <col style={{ width: 190 }} />
              {!employeeView ? <col style={{ width: 300 }} /> : null}
              <col style={{ width: 96 }} />
              <col style={{ width: 180 }} />
              {!employeeView ? <col style={{ width: 250 }} /> : null}
            </colgroup>
            <thead>
              <tr>
                <th scope="col">序号</th>
                <th scope="col">用户名</th>
                <th scope="col">显示名</th>
                <th scope="col">邮箱</th>
                {!employeeView ? <th scope="col">角色</th> : null}
                <th scope="col">状态</th>
                <th scope="col">创建时间</th>
                {!employeeView ? (
                  <th scope="col" className="table-action-cell text-right">操作</th>
                ) : null}
              </tr>
            </thead>
            <tbody>
              {loading ? (
                <tr>
                  <td colSpan={employeeView ? 6 : 8} className="py-10 text-center" style={{color:"var(--text-muted)"}}>
                    <Loader2 className="w-5 h-5 inline-block mr-2 align-[-2px] animate-spin" />
                    正在加载…
                  </td>
                </tr>
              ) : items.length === 0 ? (
                <tr>
                  <td colSpan={employeeView ? 6 : 8} className="py-10 text-center" style={{color:"var(--text-muted)"}}>
                    {employeeView ? "无员工数据" : "无用户数据"}
                  </td>
                </tr>
              ) : (
                items.map((u, index) => (
                  <tr key={u.id}>
                    <td
                      title={`IAM 用户 ID：${u.uid ?? u.id}`}
                      style={{ color: "var(--text-muted)" }}
                    >
                      {(page - 1) * pageSize + index + 1}
                    </td>
                    <td>
                      <div className="flex items-center gap-2">
                        <div className="w-8 h-8 rounded-full flex items-center justify-center text-xs font-bold"
                             style={{background:"var(--accent-gradient)",color:"#fff"}}>
                          {(u.display_name || u.username).slice(0,1).toUpperCase()}
                        </div>
                        <span className="font-medium truncate" title={u.username}>{u.username}</span>
                      </div>
                    </td>
                    <td className="truncate" title={u.display_name || undefined}>
                      {u.display_name || <span style={{color:"var(--text-muted)"}}>—</span>}
                    </td>
                    <td className="truncate" title={u.email || undefined}>
                      {u.email || <span style={{color:"var(--text-muted)"}}>—</span>}
                    </td>
                    {!employeeView ? (
                      (() => {
                        const userRoles = u.roles || [];
                        const roleSummary = userRoles
                          .map((role) => `${role.name}（${role.role_code}）`)
                          .join("、");
                        return (
                          <td
                            className="overflow-hidden whitespace-nowrap"
                            title={roleSummary || "无角色"}
                          >
                            <ResponsiveRoleTags roles={userRoles} />
                          </td>
                        );
                      })()
                    ) : null}
                    <td>
                      {u.enabled
                        ? <span className="badge success">启用</span>
                        : <span className="badge danger">禁用</span>}
                    </td>
                    <td className="whitespace-nowrap" style={{color:"var(--text-muted)", fontSize:13}}>
                      {u.created_at ? formatDateTime(u.created_at) : "—"}
                    </td>
                    {!employeeView ? (
                    <td className="table-action-cell text-right whitespace-nowrap">
                      {canAssignRoles || canUpdate || canDelete || canPurge || canReadDataScope ? (
                        <>
                          {canAssignRoles ? (
                            <button
                              type="button"
                              className="btn-ghost !py-1.5 !px-3 text-xs mr-1"
                              disabled={currentUser?.id === u.id}
                              title={currentUser?.id === u.id ? "不能修改当前账号自身的角色" : "分配角色"}
                              onClick={() =>
                                currentUser?.id !== u.id &&
                                setModal({
                                  kind: "roles",
                                  id: u.id,
                                  username: u.username,
                                  name: u.display_name || u.username,
                                  role_ids: (u.roles||[]).map(r => r.id),
                                })
                              }
                            >
                              <Shield className="w-3.5 h-3.5" /> {currentUser?.id === u.id ? "本人角色" : "角色"}
                            </button>
                          ) : null}
                          {canReadDataScope ? (
                            <button
                              type="button"
                              className="btn-ghost !py-1.5 !px-3 text-xs mr-1"
                              onClick={() =>
                                setModal({
                                  kind: "dataScope",
                                  id: u.uid ?? u.id,
                                  name: u.display_name || u.username,
                                })
                              }
                            >
                              <SlidersHorizontal className="w-3.5 h-3.5" /> 范围
                            </button>
                          ) : null}
                          {canUpdate ? (
                            <button
                              type="button"
                              className="btn-ghost !py-1.5 !px-3 text-xs mr-1"
                              onClick={() => openEdit(u)}
                            >
                              <Pencil className="w-3.5 h-3.5" /> 编辑
                            </button>
                          ) : null}
                          {canDelete || canPurge ? (
                            <button
                              type="button"
                              className="btn-ghost !py-1.5 !px-3 text-xs"
                              disabled={currentUser?.id === u.id}
                              title={currentUser?.id === u.id ? "不能处理当前账号" : "解绑租户或永久删除账号"}
                              style={{ color:"var(--accent-danger)", borderColor:"color-mix(in srgb, var(--accent-danger) 35%, transparent)"}}
                              onClick={() =>
                                currentUser?.id !== u.id &&
                                setModal({ kind: "remove", id: u.id, name: u.display_name || u.username })
                              }
                            >
                              <Trash2 className="w-3.5 h-3.5" /> 解绑/删除
                            </button>
                          ) : null}
                        </>
                      ) : (
                        <span className="text-xs" style={{ color: "var(--text-muted)" }}>
                          只读
                        </span>
                      )}
                    </td>
                    ) : null}
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>

        {/* 分页 */}
        {totalPages > 1 && (
          <div className="flex items-center justify-between px-4 py-3" style={{borderTop:"1px solid var(--border-color)"}}>
            <div className="text-xs" style={{color:"var(--text-muted)"}}>
              第 {page} / {totalPages} 页 · 共 {total} 条
            </div>
            <div className="flex gap-1">
              <button className="btn-ghost !py-1.5 !px-3 text-xs" disabled={page<=1} onClick={()=>setPage(p=>p-1)}>上一页</button>
              <button className="btn-ghost !py-1.5 !px-3 text-xs" disabled={page>=totalPages} onClick={()=>setPage(p=>p+1)}>下一页</button>
            </div>
          </div>
        )}
      </div>

      {/* 用户表单弹窗 */}
      {modal?.kind === "edit" && (
        <UserEditModal
          roles={rolesForUsername(modal.form.username)}
          form={modal.form}
          rolesLocked={Boolean(modal.form.id && currentUser?.id === modal.form.id)}
          canResetPassword={canResetPassword}
          isSelf={Boolean(modal.form.id && currentUser?.id === modal.form.id)}
          saving={saving}
          onClose={() => !saving && setModal(null)}
          onSubmit={save}
        />
      )}

      {/* 角色分配弹窗 */}
      {modal?.kind === "roles" && (
        <RolesAssignModal
          roles={rolesForUsername(modal.username)}
          title={`为「${modal.name}」分配角色`}
          init={modal.role_ids}
          saving={saving}
          onClose={() => !saving && setModal(null)}
          onSubmit={(ids) => setRolesForUser(modal.id, ids)}
        />
      )}

      {modal?.kind === "dataScope" && (
        <UserDataScopeModal
          userId={modal.id}
          title={`配置「${modal.name}」的数据范围`}
          canAssign={canAssignDataScope}
          canReadOrg={canReadOrg}
          saving={saving}
          onClose={() => !saving && setModal(null)}
          onSubmit={(rules) => setDataScopesForUser(modal.id, rules)}
        />
      )}

      {/* 租户解绑 / 账号级永久删除 */}
      {modal?.kind === "remove" && (
        <UserRemovalModal
          name={modal.name}
          canUnbind={canDelete}
          canPurge={canPurge}
          saving={saving}
          onClose={() => !saving && setModal(null)}
          onUnbind={() => unbindFromTenant(modal.id)}
          onPurge={() => permanentlyDelete(modal.id)}
        />
      )}

      {toast && (
        <div className="toast-wrap">
          <div className={`toast ${toast.t}`}>{toast.m}</div>
        </div>
      )}
    </div>
  );
}

// =============================================================
// 用户表单
// =============================================================
function UserEditModal({
  roles,
  form: init,
  rolesLocked = false,
  canResetPassword,
  isSelf,
  saving,
  onClose,
  onSubmit,
}: {
  roles: Role[];
  form: UserForm;
  rolesLocked?: boolean;
  canResetPassword: boolean;
  isSelf: boolean;
  saving: boolean;
  onClose: () => void;
  onSubmit: (f: UserForm) => Promise<void>;
}) {
  const [form, setForm] = useState<UserForm>(init);
  const set = <K extends keyof UserForm>(k: K, v: UserForm[K]) =>
    setForm((f) => ({ ...f, [k]: v }));
  const toggleRole = (id: number) =>
    setForm((f) => ({
      ...f,
      role_ids: f.role_ids.includes(id) ? f.role_ids.filter(x=>x!==id) : [...f.role_ids, id],
    }));

  const canSubmit =
    (!!form.id || !validateUsername(form.username)) &&
    (form.id
      ? !form.password || !validatePassword(form.password)
      : !validatePassword(form.password));
  const passwordVisible = !form.id || (!isSelf && canResetPassword);

  return (
    <div className="modal-mask" onClick={onClose}>
      <div className="modal-body !max-w-[540px]" onClick={(e)=>e.stopPropagation()}>
        <div className="flex items-center justify-between mb-4">
          <h3 className="text-lg font-semibold">{form.id ? "编辑用户" : "新增用户"}</h3>
          <button className="btn-ghost !p-2" onClick={onClose} disabled={saving}>
            <X className="w-4 h-4" />
          </button>
        </div>
        <form
          onSubmit={(e) => { e.preventDefault(); if (canSubmit) onSubmit(form); }}
          className="space-y-3"
        >
          <div className={passwordVisible ? "grid grid-cols-2 gap-3" : "grid gap-3"}>
            <div>
              <label className="label">用户名 *</label>
              <input className="input" required
                     disabled={!!form.id}
                     value={form.username}
                     onChange={(e)=>set("username", e.target.value)} />
              <div className="text-[11px] mt-1" style={{color:"var(--text-muted)"}}>
                {form.id ? "用户名创建后不可修改" : USERNAME_RULE}
              </div>
            </div>
            {passwordVisible ? (
              <div>
                <label className="label">
                  {form.id ? "新密码（留空则不改）" : "密码 *"}
                </label>
                <input type="password" className="input"
                       required={!form.id}
                       value={form.password}
                       onChange={(e)=>set("password", e.target.value)}
                       placeholder={PASSWORD_RULE} />
                <div className="text-[11px] mt-1" style={{color:"var(--text-muted)"}}>
                  密码 {PASSWORD_RULE}
                </div>
              </div>
            ) : null}
          </div>
          {form.id && !passwordVisible ? (
            <div
              className="rounded-lg px-3 py-2 text-[11px]"
              style={{
                border: "1px solid var(--border-color)",
                background: "var(--bg-surface-2)",
                color: "var(--text-muted)",
              }}
            >
              {isSelf
                ? "当前账号的密码请在“个人设置 → 修改密码”中修改。"
                : "当前账号没有重置他人密码的权限。"}
            </div>
          ) : null}
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="label">显示名</label>
              <input className="input" value={form.display_name}
                     onChange={(e)=>set("display_name", e.target.value)} />
            </div>
            <div>
              <label className="label">邮箱</label>
              <input type="email" className="input" value={form.email}
                     onChange={(e)=>set("email", e.target.value)} />
            </div>
          </div>
          <div>
            <label className="label">角色</label>
            <div
              className="flex flex-wrap gap-2 p-3 rounded-lg"
              style={{
                border: "1px solid var(--border-color)",
                background: "var(--bg-surface-2)",
                opacity: rolesLocked ? 0.65 : 1,
              }}
            >
              {roles.length === 0
                ? <span style={{color:"var(--text-muted)"}}>暂无角色，请到角色管理创建</span>
                : roles.map((r) => {
                    const checked = form.role_ids.includes(r.id);
                    return (
                      <label key={r.id}
                             className={`flex items-center gap-1.5 px-3 py-1.5 rounded-full cursor-pointer text-sm border
                               ${checked ? "badge primary" : "badge"}`}
                             style={{background: checked ? undefined : "var(--bg-surface)"}}>
                        <input type="checkbox" className="w-3.5 h-3.5"
                               checked={checked}
                               disabled={rolesLocked}
                               onChange={() => toggleRole(r.id)} />
                        {r.name}
                        {r.is_system && <span className="text-[10px] opacity-70">(系统)</span>}
                      </label>
                    );
                  })}
            </div>
            {rolesLocked ? (
              <div className="text-[11px] mt-1.5" style={{ color: "var(--accent-warn)" }}>
                当前账号不能修改自身角色。
              </div>
            ) : null}
          </div>
          <label className="flex items-center gap-2 cursor-pointer" style={{color:"var(--text-secondary)"}}>
            <input type="checkbox" className="w-4 h-4"
                   checked={form.enabled}
                   onChange={(e)=>set("enabled", e.target.checked)} />
            启用该账户
          </label>

          <div className="flex justify-end gap-2 pt-3 border-t" style={{borderColor:"var(--border-color)"}}>
            <button type="button" className="btn-ghost" onClick={onClose} disabled={saving}>取消</button>
            <button type="submit" className="btn-primary" disabled={!canSubmit || saving}>
              {saving ? <Loader2 className="w-4 h-4 animate-spin inline" /> : null}
              {saving ? "保存中…" : "保存"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

// =============================================================
// 角色分配弹窗
// =============================================================
function RolesAssignModal({
  roles, title, init, saving, onClose, onSubmit,
}:{
  roles: Role[];
  title: string;
  init: number[];
  saving: boolean;
  onClose: () => void;
  onSubmit: (ids: number[]) => Promise<void>;
}) {
  const [ids, setIds] = useState<number[]>(init);
  const toggle = (id: number) =>
    setIds((arr) => (arr.includes(id) ? arr.filter((x) => x !== id) : [...arr, id]));

  return (
    <div className="modal-mask" onClick={onClose}>
      <div className="modal-body !max-w-[500px]" onClick={(e)=>e.stopPropagation()}>
        <div className="flex items-center justify-between mb-4">
          <h3 className="text-lg font-semibold">{title}</h3>
          <button className="btn-ghost !p-2" onClick={onClose} disabled={saving}>
            <X className="w-4 h-4" />
          </button>
        </div>
        <div className="flex flex-wrap gap-2 p-3 rounded-lg mb-4"
             style={{border:"1px solid var(--border-color)", background:"var(--bg-surface-2)"}}>
          {roles.map((r) => {
            const checked = ids.includes(r.id);
            return (
              <label key={r.id}
                     className={`flex items-center gap-1.5 px-3 py-1.5 rounded-full cursor-pointer text-sm border
                       ${checked ? "badge primary" : "badge"}`}
                     style={{background: checked ? undefined : "var(--bg-surface)"}}>
                <input type="checkbox" className="w-3.5 h-3.5" checked={checked}
                       onChange={() => toggle(r.id)} />
                {r.name}
                {r.is_system && <span className="text-[10px] opacity-70">(系统)</span>}
              </label>
            );
          })}
        </div>
        <div className="flex justify-end gap-2 pt-3 border-t" style={{borderColor:"var(--border-color)"}}>
          <button type="button" className="btn-ghost" onClick={onClose} disabled={saving}>取消</button>
          <button type="button" className="btn-primary" onClick={() => onSubmit(ids)} disabled={saving}>
            {saving ? <Loader2 className="w-4 h-4 animate-spin inline" /> : null}
            {saving ? "保存中…" : "保存"}
          </button>
        </div>
      </div>
    </div>
  );
}

function UserDataScopeModal({
  userId,
  title,
  canAssign,
  canReadOrg,
  saving,
  onClose,
  onSubmit,
}: {
  userId: number;
  title: string;
  canAssign: boolean;
  canReadOrg: boolean;
  saving: boolean;
  onClose: () => void;
  onSubmit: (rules: DataScopeRule[]) => Promise<void>;
}) {
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [rules, setRules] = useState<DataScopeRule[]>([]);
  const [orgs, setOrgs] = useState<DataScopeOrg[]>([]);

  useEffect(() => {
    let alive = true;
    (async () => {
      try {
        const [scopeRows, orgResult] = await Promise.all([
          api.get<
            Array<{
              id: number;
              resource_code: string;
              scope_type: DataScopeRule["scope_type"];
              org_ids: number[];
              include_self: boolean;
              effect: "allow" | "deny";
              effective_from?: string | null;
              effective_to?: string | null;
              field_mask: Record<string, unknown>;
            }>
          >(`/api/v1/iam/users/${userId}/data-scopes`),
          canReadOrg
            ? api.get<{ items: DataScopeOrg[]; total: number }>(
                "/api/v1/iam/orgs"
              )
            : Promise.resolve({ items: [], total: 0 }),
        ]);
        if (!alive) return;
        setRules(
          scopeRows.map((row) => ({
            ...row,
            org_ids: row.org_ids || [],
            field_mask: row.field_mask || {},
          }))
        );
        setOrgs(orgResult.items || []);
      } catch (err) {
        if (!alive) return;
        setError(
          err instanceof HttpError ? err.message : "读取用户数据范围失败"
        );
      } finally {
        if (alive) setLoading(false);
      }
    })();
    return () => {
      alive = false;
    };
  }, [canReadOrg, userId]);

  return (
    <div className="modal-mask" onClick={onClose}>
      <div
        className="modal-body !max-w-[920px]"
        onClick={(event) => event.stopPropagation()}
      >
        <div className="flex items-center justify-between mb-4">
          <div>
            <h3 className="text-lg font-semibold">{title}</h3>
            <div className="text-xs mt-1" style={{ color: "var(--text-muted)" }}>
              用户范围在角色范围之上扩大或收窄；排除规则优先。
            </div>
          </div>
          <button
            type="button"
            className="btn-ghost !p-2"
            onClick={onClose}
            disabled={saving}
          >
            <X className="w-4 h-4" />
          </button>
        </div>
        {loading ? (
          <div className="py-10 text-center" style={{ color: "var(--text-muted)" }}>
            <Loader2 className="w-5 h-5 inline-block mr-2 animate-spin" />
            正在读取数据范围…
          </div>
        ) : error ? (
          <div className="panel p-4" style={{ color: "var(--accent-danger)" }}>
            {error}
          </div>
        ) : (
          <DataScopeEditor
            initial={rules}
            orgs={orgs}
            canAssign={canAssign}
            saving={saving}
            allowCustom={canReadOrg}
            onSave={onSubmit}
          />
        )}
      </div>
    </div>
  );
}

// =============================================================
// 租户解绑 / 账号删除弹窗
// =============================================================
function UserRemovalModal({
  name,
  canUnbind,
  canPurge,
  saving,
  onClose,
  onUnbind,
  onPurge,
}: {
  name: string;
  canUnbind: boolean;
  canPurge: boolean;
  saving: boolean;
  onClose: () => void;
  onUnbind: () => void;
  onPurge: () => void;
}) {
  return (
    <div className="modal-mask" onClick={onClose}>
      <div
        className="modal-body !max-w-[560px]"
        onClick={(event) => event.stopPropagation()}
      >
        <div className="flex items-center justify-between mb-3">
          <h3 className="text-lg font-semibold">处理用户「{name}」</h3>
          <button className="btn-ghost !p-2" onClick={onClose} disabled={saving}>
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="space-y-3 mb-5">
          <div
            className="rounded-lg border p-3"
            style={{ borderColor: "var(--border-color)" }}
          >
            <div className="font-medium text-sm">解绑当前租户</div>
            <div className="text-xs mt-1" style={{ color: "var(--text-muted)" }}>
              仅移除该用户在当前租户中的成员身份、角色、组织关系和当前租户会话。
              全局账号及其他租户身份继续保留。
            </div>
          </div>
          <div
            className="rounded-lg border p-3"
            style={{
              borderColor: "color-mix(in srgb, var(--accent-danger) 40%, var(--border-color))",
            }}
          >
            <div className="font-medium text-sm" style={{ color: "var(--accent-danger)" }}>
              永久删除账号
            </div>
            <div className="text-xs mt-1" style={{ color: "var(--text-muted)" }}>
              这是账号级删除：会关闭账号，并移除其在全部租户中的成员、角色、
              组织关系和全部会话。通过管理界面无法恢复。
            </div>
          </div>
        </div>

        <div className="flex flex-wrap justify-end gap-2">
          <button className="btn-ghost" onClick={onClose} disabled={saving}>
            取消
          </button>
          {canUnbind ? (
            <button
              className="btn-ghost"
              onClick={onUnbind}
              disabled={saving}
              style={{
                color: "var(--accent-warn)",
                borderColor:
                  "color-mix(in srgb, var(--accent-warn) 40%, var(--border-color))",
              }}
            >
              {saving ? <Loader2 className="w-4 h-4 animate-spin inline" /> : null}
              解绑当前租户
            </button>
          ) : null}
          {canPurge ? (
            <button className="btn-danger" onClick={onPurge} disabled={saving}>
              {saving ? <Loader2 className="w-4 h-4 animate-spin inline" /> : null}
              永久删除（全部租户）
            </button>
          ) : null}
        </div>
      </div>
    </div>
  );
}

