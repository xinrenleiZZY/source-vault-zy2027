"use client";

/**
 * 角色管理页（管理员）：
 *   - 表格列出角色（系统角色标记 + 不可删）
 *   - 新增 / 编辑 / 删除自定义角色
 *   - 显示每个角色下的用户数（基于已加载 users 简易展示）
 */
import { useEffect, useState, type ChangeEvent } from "react";
import {
  Download,
  FileJson,
  FileText,
  Loader2,
  Pencil,
  Plus,
  Search,
  Shield,
  ShieldAlert,
  ShieldCheck,
  Trash2,
  Upload,
  X,
} from "lucide-react";
import { api, HttpError } from "@/lib/api";
import { hasPermission } from "@/lib/auth";
import { usePortalAuth } from "@/components/PortalAuthProvider";
import DataScopeEditor, {
  type DataScopeRule,
} from "@/components/DataScopeEditor";
import type { MeResponse, Role } from "@/lib/types";
import { formatDateTime } from "@/lib/types";

interface FormState {
  id?: number;
  name: string;
  role_code: string;
  description: string;
}

interface IamRole {
  id: number;
  legacy_role_id?: number | null;
  role_code: string;
  name: string;
  description?: string | null;
  role_type?: string;
  scope_level?: string;
  is_system?: boolean;
  is_assignable?: boolean;
  status?: string;
}

interface PermissionItem {
  id: number;
  code: string;
  name: string;
  module: string;
  is_system: boolean;
}

export default function RolesPage() {
  const { me } = usePortalAuth();
  const [items, setItems] = useState<Role[]>([]);
  const [loading, setLoading] = useState(true);
  const [toast, setToast] = useState<{ t: string; m: string } | null>(null);
  const showToast = (t: string, m: string) => {
    setToast({ t, m });
    setTimeout(() => setToast(null), 2600);
  };

  const [modal, setModal] = useState<
    | { kind: "edit"; form: FormState }
    | { kind: "delete"; id: number; name: string; system: boolean }
    | null
  >(null);
  const [saving, setSaving] = useState(false);
  const [canAssign, setCanAssign] = useState(false);
  const [myRoleIds, setMyRoleIds] = useState<Set<number>>(new Set());
  const [isAdminAccount, setIsAdminAccount] = useState(false);
  const [canDataScopeRead, setCanDataScopeRead] = useState(false);
  const [canDataScopeAssign, setCanDataScopeAssign] = useState(false);
  const [canRequestImport, setCanRequestImport] = useState(false);
  const [importOpen, setImportOpen] = useState(false);
  const [permissionModal, setPermissionModal] = useState<{
    roleId: number;
    roleName: string;
    roleCode: string;
    assigned: number[];
  } | null>(null);
  const [detailRole, setDetailRole] = useState<Role | null>(null);

  const load = async () => {
    if (!me) return;
    setLoading(true);
    try {
      const roles = await api.get<IamRole[]>("/api/v1/iam/roles");
      setItems(
        roles.map((role) => ({
          id: role.id,
          name: role.name,
          role_code: role.role_code,
          description: role.description,
          is_system: Boolean(role.is_system),
          created_at: undefined,
        }))
      );
      const currentRoleCodes = new Set(me.roles || []);
      setIsAdminAccount(currentRoleCodes.has("admin"));
      setMyRoleIds(
        new Set(
          roles
            .filter((role) => currentRoleCodes.has(role.role_code))
            .map((role) => role.id)
        )
      );
      setCanAssign(
        (me.permissions || []).includes("*") ||
        (me.permissions || []).includes("iam:permission:assign")
      );
      setCanDataScopeRead(
        hasPermission(me.permissions, "iam:data-scope:read")
      );
      setCanDataScopeAssign(
        hasPermission(me.permissions, "iam:data-scope:assign")
      );
      setCanRequestImport(
        (me.permissions || []).includes("*") ||
        (me.permissions || []).includes("iam:permission:assign") ||
        (me.permissions || []).includes("iam:permission:read")
      );
    } finally {
      setLoading(false);
    }
  };
  useEffect(() => { load(); }, []);

  const openNew = () => setModal({ kind: "edit", form: { name: "", role_code: "", description: "" } });
  const openEdit = (r: Role) =>
    setModal({ kind: "edit", form: { id: r.id, name: r.name, role_code: r.role_code, description: r.description || "" } });

  const save = async (form: FormState) => {
    setSaving(true);
    try {
      if (form.id) {
        await api.patch(`/api/v1/iam/roles/${form.id}`, {
          role_name: form.name,
          description: form.description || undefined,
        });
        showToast("success", "角色已更新");
      } else {
        await api.post("/api/v1/iam/roles", {
          role_name: form.name,
          role_code: form.role_code,
          description: form.description || undefined,
          role_type: "custom",
          scope_level: "tenant",
        });
        showToast("success", "角色已创建");
      }
      setModal(null);
      await load();
    } catch (e) {
      showToast("danger", e instanceof HttpError ? e.message : "保存失败");
    } finally {
      setSaving(false);
    }
  };

  const remove = async (id: number) => {
    setSaving(true);
    try {
      await api.delete(`/api/v1/iam/roles/${id}`);
      showToast("success", "已删除");
      setModal(null);
      await load();
    } catch (e) {
      showToast("danger", e instanceof HttpError ? e.message : "删除失败");
    } finally {
      setSaving(false);
    }
  };

  const openPermissions = async (role: Role) => {
    try {
      const permissions = await api.get<PermissionItem[]>("/api/v1/iam/permissions");
      const assigned = await api.get<number[]>(
        `/api/v1/iam/roles/${role.id}/permissions`
      );
      setPermissionModal({
        roleId: role.id,
        roleName: role.name,
        roleCode: role.role_code,
        assigned,
      });
      // Keep the catalogue available for the modal through a call-local cache.
      setPermissionCatalog(permissions);
    } catch (e) {
      showToast("danger", e instanceof HttpError ? e.message : "读取权限失败");
    }
  };

  const canEditRolePermissions = (role: Role) =>
    canAssign &&
    role.role_code !== "admin" &&
    (
      isAdminAccount ||
      (!role.is_system && !myRoleIds.has(role.id))
    );

  const [permissionCatalog, setPermissionCatalog] = useState<PermissionItem[]>([]);

  return (
    <div className="space-y-5 animate-fade-in">
      <div className="flex flex-col md:flex-row md:items-end md:justify-between gap-3">
        <div>
          <h1 className="page-title">角色管理</h1>
          <div className="page-subtitle">
            系统角色 <ShieldAlert className="w-3.5 h-3.5 inline align-[-2px]" /> 不可删除；可创建自定义角色。
            共 <b>{items.length}</b> 个角色。
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {canRequestImport ? (
            <button
              type="button"
              className="btn-ghost"
              onClick={() => setImportOpen(true)}
            >
              <Upload className="w-4 h-4" /> 导入权限点
            </button>
          ) : null}
          <button type="button" className="btn-primary" onClick={openNew}>
            <Plus className="w-4 h-4" /> 新增角色
          </button>
        </div>
      </div>

      <div className="panel hud overflow-hidden">
        <div
          className="admin-table-scroll"
          role="region"
          aria-label="角色列表，可横向和纵向滚动"
          tabIndex={0}
        >
          <table className="table admin-table roles-table">
            <colgroup>
              <col style={{ width: 60 }} />
              <col style={{ width: 230 }} />
              <col style={{ width: 300 }} />
              <col style={{ width: 140 }} />
              <col style={{ width: 180 }} />
              <col style={{ width: 320 }} />
            </colgroup>
            <thead>
              <tr>
                <th scope="col">#</th>
                <th scope="col">角色名称</th>
                <th scope="col">说明</th>
                <th scope="col">类型</th>
                <th scope="col">创建时间</th>
                <th scope="col" className="table-action-cell text-right">操作</th>
              </tr>
            </thead>
            <tbody>
            {loading && (
              <tr>
                <td colSpan={6} className="py-10 text-center" style={{color:"var(--text-muted)"}}>
                  <Loader2 className="w-5 h-5 inline-block mr-2 align-[-2px] animate-spin" />
                  正在加载…
                </td>
              </tr>
            )}
            {!loading && items.length === 0 && (
              <tr>
                <td colSpan={6} className="py-10 text-center" style={{color:"var(--text-muted)"}}>
                  <Shield className="w-8 h-8 mx-auto mb-2 opacity-60" />
                  暂无角色
                </td>
              </tr>
            )}
            {!loading && items.map((r) => (
              <tr key={r.id}>
                <td style={{color:"var(--text-muted)"}}>{r.id}</td>
                <td>
                  <div className="flex min-w-0 items-center gap-2">
                    <div
                      className="w-8 h-8 shrink-0 rounded-lg flex items-center justify-center"
                      style={{
                        background: r.is_system
                          ? "color-mix(in srgb, var(--accent-danger) 22%, transparent)"
                          : "color-mix(in srgb, var(--accent-primary) 22%, transparent)",
                        color: r.is_system ? "var(--accent-danger)" : "var(--accent-primary)",
                      }}
                    >
                      {r.is_system ? <ShieldAlert className="w-4 h-4" /> : <ShieldCheck className="w-4 h-4" />}
                    </div>
                    <div className="min-w-0 flex-1">
                      <div className="font-medium truncate" title={r.name}>{r.name}</div>
                      <code
                        className="block truncate text-[10px] leading-4"
                        style={{ color: "var(--accent-primary)" }}
                        title={r.role_code}
                      >
                        {r.role_code}
                      </code>
                    </div>
                  </div>
                </td>
                <td className="truncate" style={{color:"var(--text-secondary)"}} title={r.description || undefined}>
                  {r.description || <span style={{color:"var(--text-muted)"}}>—</span>}
                </td>
                <td>
                  {r.is_system ? (
                    <span className="badge danger">
                      <ShieldAlert className="w-3 h-3 inline mr-0.5" /> 系统预设
                    </span>
                  ) : (
                    <span className="badge primary">自定义</span>
                  )}
                </td>
                <td className="whitespace-nowrap" style={{color:"var(--text-muted)", fontSize:13}}>
                  {r.created_at ? formatDateTime(r.created_at) : "—"}
                </td>
                <td className="table-action-cell text-right whitespace-nowrap">
                  <button
                    type="button"
                    className="btn-ghost !py-1.5 !px-3 text-xs mr-1"
                    onClick={() => setDetailRole(r)}
                  >
                    <Shield className="w-3.5 h-3.5" /> 详情
                  </button>
                  <button
                    type="button"
                    className="btn-ghost !py-1.5 !px-3 text-xs mr-1"
                    disabled={!canEditRolePermissions(r)}
                    title={
                      r.role_code === "admin"
                        ? "admin 角色本身拥有全部权限，无需配置"
                        : !canEditRolePermissions(r)
                        ? "不能修改当前账号自身角色的权限"
                        : "配置权限"
                    }
                    style={
                      !canEditRolePermissions(r)
                        ? { opacity: 0.45, cursor: "not-allowed" }
                        : undefined
                    }
                    onClick={() =>
                      canEditRolePermissions(r) &&
                      openPermissions(r)
                    }
                  >
                    <ShieldCheck className="w-3.5 h-3.5" /> 权限
                  </button>
                  <button
                    type="button"
                    className="btn-ghost !py-1.5 !px-3 text-xs mr-1"
                    onClick={() => openEdit(r)}
                  >
                    <Pencil className="w-3.5 h-3.5" /> 编辑
                  </button>
                  <button
                    type="button"
                    className="btn-ghost !py-1.5 !px-3 text-xs"
                    disabled={r.is_system}
                    title={r.is_system ? "系统角色不可删除" : "删除"}
                    style={
                      r.is_system
                        ? { opacity: 0.45, cursor: "not-allowed" }
                        : { color: "var(--accent-danger)", borderColor: "color-mix(in srgb, var(--accent-danger) 35%, transparent)" }
                    }
                    onClick={() =>
                      !r.is_system &&
                      setModal({ kind: "delete", id: r.id, name: r.name, system: r.is_system })
                    }
                  >
                    <Trash2 className="w-3.5 h-3.5" /> 删除
                  </button>
                </td>
              </tr>
            ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* 编辑 */}
      {modal?.kind === "edit" && (
        <EditModal
          form={modal.form}
          saving={saving}
          onClose={() => !saving && setModal(null)}
          onSubmit={save}
        />
      )}
      {/* 删除确认 */}
      {modal?.kind === "delete" && (
        <ConfirmModal
          title="删除角色"
          body={`确定要删除角色「${modal.name}」吗？该角色下的成员将失去关联权限。`}
          danger
          confirmText="删除"
          saving={saving}
          onClose={() => !saving && setModal(null)}
          onConfirm={() => remove(modal.id)}
        />
      )}

      {permissionModal && (
        <PermissionModal
          roleCode={permissionModal.roleCode}
          roleName={permissionModal.roleName}
          roleId={permissionModal.roleId}
          permissions={permissionCatalog}
          assigned={permissionModal.assigned}
          onClose={() => setPermissionModal(null)}
          onSaved={async () => {
            setPermissionModal(null);
            showToast("success", "权限已保存");
          }}
        />
      )}

      {importOpen ? (
        <PermissionImportModal
          onClose={() => setImportOpen(false)}
          onImported={async (result) => {
            setImportOpen(false);
            await load();
            showToast(
              "success",
              result.approval_submitted
                ? `已提交审批，审批人：${result.approval?.assignee_name || "待处理"}`
                : `权限点导入完成：新增 ${result.summary.create}，更新 ${result.summary.update}`
            );
          }}
        />
      ) : null}

      {detailRole ? (
        <RoleDetailModal
          role={detailRole}
          canAssign={canEditRolePermissions(detailRole)}
          canDataScope={canDataScopeRead}
          canDataScopeAssign={
            canDataScopeAssign &&
            detailRole.role_code !== "admin" &&
            (isAdminAccount || !myRoleIds.has(detailRole.id))
          }
          onClose={() => setDetailRole(null)}
          onUpdated={async () => {
            setDetailRole(null);
            await load();
          }}
        />
      ) : null}

      {toast && (
        <div className="toast-wrap">
          <div className={`toast ${toast.t}`}>{toast.m}</div>
        </div>
      )}
    </div>
  );
}

function PermissionModal({
  roleCode,
  roleName,
  roleId,
  permissions,
  assigned,
  onClose,
  onSaved,
}: {
  roleCode: string;
  roleName: string;
  roleId: number;
  permissions: PermissionItem[];
  assigned: number[];
  onClose: () => void;
  onSaved: () => Promise<void>;
}) {
  const [selected, setSelected] = useState<Set<number>>(new Set(assigned));
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const hasChanges =
    selected.size !== assigned.length ||
    assigned.some((permissionId) => !selected.has(permissionId));
  const selectedItems = permissions
    .filter((permission) => selected.has(permission.id))
    .sort((left, right) => left.code.localeCompare(right.code));

  const save = async () => {
    setSaving(true);
    setError(null);
    try {
      await api.put(`/api/v1/iam/roles/${roleId}/permissions`, {
        permission_ids: Array.from(selected),
      });
      await onSaved();
    } catch (e) {
      setError(e instanceof HttpError ? e.message : "保存权限失败");
    } finally {
      setSaving(false);
    }
  };

  const exportPermissions = () => {
    downloadPermissionJson(
      `${safeFilename(roleCode)}-permissions.json`,
      {
        schema_version: "1.0",
        role_code: roleCode,
        role_name: roleName,
        exported_at: new Date().toISOString(),
        permissions: selectedItems.map(permissionFileEntry),
      }
    );
  };

  const downloadTemplate = () => {
    downloadPermissionJson(
      `${safeFilename(roleCode)}-permissions-template.json`,
      {
        schema_version: "1.0",
        role_code: roleCode,
        role_name: roleName,
        permissions: [],
        available_permissions: permissions
          .slice()
          .sort((left, right) => left.code.localeCompare(right.code))
          .map(permissionFileEntry),
      }
    );
  };

  const importPermissions = async (event: ChangeEvent<HTMLInputElement>) => {
    const input = event.target;
    const file = input.files?.[0];
    input.value = "";
    if (!file) return;

    setError(null);
    setNotice(null);
    try {
      const parsed = JSON.parse(await file.text()) as unknown;
      const document =
        parsed && typeof parsed === "object" && !Array.isArray(parsed)
          ? (parsed as Record<string, unknown>)
          : null;
      const importedRoleCode =
        typeof document?.role_code === "string"
          ? document.role_code.trim()
          : "";
      if (importedRoleCode && importedRoleCode !== roleCode) {
        throw new Error(
          `文件属于角色 ${importedRoleCode}，不能导入当前角色 ${roleCode}`
        );
      }
      if (
        document?.schema_version !== undefined &&
        String(document.schema_version) !== "1.0"
      ) {
        throw new Error("不支持该模板版本，请使用 schema_version 1.0");
      }

      const entries = Array.isArray(parsed)
        ? parsed
        : Array.isArray(document?.permissions)
        ? document.permissions
        : null;
      if (!entries) {
        throw new Error("JSON 缺少 permissions 数组");
      }

      const codes = new Set<string>();
      for (const entry of entries) {
        const value =
          typeof entry === "string"
            ? entry
            : entry && typeof entry === "object"
            ? (entry as Record<string, unknown>).code
            : null;
        if (typeof value !== "string" || !value.trim()) {
          throw new Error("permissions 中存在缺少 code 的权限项");
        }
        codes.add(value.trim());
      }

      const catalogByCode = new Map(
        permissions.map((permission) => [permission.code, permission])
      );
      const unknownCodes = Array.from(codes).filter(
        (code) => !catalogByCode.has(code)
      );
      if (unknownCodes.length) {
        const preview = unknownCodes.slice(0, 8).join("、");
        throw new Error(
          `发现 ${unknownCodes.length} 个未知权限码：${preview}${
            unknownCodes.length > 8 ? "…" : ""
          }`
        );
      }

      setSelected(
        new Set(
          Array.from(codes).map(
            (code) => catalogByCode.get(code)!.id
          )
        )
      );
      setNotice(
        `已导入 ${codes.size} 个权限，请点击“保存权限”写入当前角色`
      );
    } catch (importError) {
      setError(
        importError instanceof Error
          ? `导入失败：${importError.message}`
          : "导入失败：文件格式不正确"
      );
    }
  };

  return (
    <div className="modal-mask" onClick={onClose}>
      <div
        className="modal-body permission-modal"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="permission-modal-header">
          <div className="flex min-w-0 items-center gap-3">
            <div className="permission-modal-icon">
              <ShieldCheck className="h-5 w-5" />
            </div>
            <div className="min-w-0">
              <div className="flex flex-wrap items-center gap-2">
                <h3 className="text-lg font-semibold">配置角色权限</h3>
                <span className="badge primary">{roleCode}</span>
              </div>
              <div className="mt-1 text-xs" style={{ color: "var(--text-muted)" }}>
                {roleName} · 按应用分组选择和保存功能权限
              </div>
            </div>
          </div>
          <div className="permission-modal-actions">
            <button
              type="button"
              className="btn-ghost !py-1.5 !px-2.5 text-xs"
              onClick={exportPermissions}
              disabled={saving}
            >
              <Download className="w-3.5 h-3.5" /> 导出
            </button>
            <label
              className="btn-ghost !py-1.5 !px-2.5 text-xs"
              style={
                saving
                  ? { opacity: 0.5, cursor: "not-allowed" }
                  : { cursor: "pointer" }
              }
            >
              <Upload className="w-3.5 h-3.5" /> 导入
              <input
                type="file"
                className="sr-only"
                accept=".json,application/json"
                disabled={saving}
                onChange={(event) => void importPermissions(event)}
              />
            </label>
            <button
              type="button"
              className="btn-ghost !py-1.5 !px-2.5 text-xs"
              onClick={downloadTemplate}
              disabled={saving}
            >
              <FileJson className="w-3.5 h-3.5" /> 模板下载
            </button>
            <button
              type="button"
              className="btn-ghost !p-2"
              onClick={onClose}
              disabled={saving}
              aria-label="关闭"
            >
              <X className="w-4 h-4" />
            </button>
          </div>
        </div>
        <div className="permission-modal-scroll">
          <PermissionPicker
            permissions={permissions}
            selected={selected}
            onChange={setSelected}
          />
          {error ? (
            <div className="permission-error">{error}</div>
          ) : null}
          {notice ? (
            <div className="permission-import-notice">{notice}</div>
          ) : null}
        </div>
        <div className="permission-modal-footer">
          <div className="permission-save-summary">
            已选择 <strong>{selected.size}</strong> / {permissions.length} 项
            <span>{hasChanges ? " · 有未保存修改" : " · 暂无修改"}</span>
          </div>
          <div className="flex justify-end gap-2">
            <button className="btn-ghost" onClick={onClose} disabled={saving}>
              取消
            </button>
            <button
              className="btn-primary"
              onClick={() => void save()}
              disabled={saving || !hasChanges}
            >
              {saving ? <Loader2 className="w-4 h-4 animate-spin" /> : null}
              保存权限
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}

function permissionFileEntry(permission: PermissionItem) {
  return {
    code: permission.code,
    name: permission.name,
    module: permission.module,
    is_system: permission.is_system,
  };
}

function safeFilename(value: string): string {
  return value.replace(/[^a-zA-Z0-9._-]+/g, "_");
}

function downloadPermissionJson(filename: string, payload: unknown): void {
  const blob = new Blob([JSON.stringify(payload, null, 2)], {
    type: "application/json;charset=utf-8",
  });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

const PERMISSION_MODULE_LABELS: Record<string, string> = {
  "*": "平台级权限",
  portal: "门户基础",
  iam: "IAM 身份与权限",
  hcc: "主机资产中心",
  hzx_skill: "HZX Skill 管理",
  hzxtools: "HZX 工具管理平台",
};

function permissionModuleLabel(module: string) {
  return (
    PERMISSION_MODULE_LABELS[module] ||
    module.replace(/[_-]+/g, " ").replace(/\b\w/g, (char) => char.toUpperCase())
  );
}

function PermissionPicker({
  permissions,
  selected,
  onChange,
  disabled = false,
}: {
  permissions: PermissionItem[];
  selected: Set<number>;
  onChange: (next: Set<number>) => void;
  disabled?: boolean;
}) {
  const [query, setQuery] = useState("");
  const normalizedQuery = query.trim().toLowerCase();
  const groups = Array.from(
    permissions.reduce((map, item) => {
      if (!map.has(item.module)) map.set(item.module, []);
      map.get(item.module)!.push(item);
      return map;
    }, new Map<string, PermissionItem[]>())
  ).sort(([left], [right]) => {
    const order = ["*", "portal", "iam"];
    const leftIndex = order.indexOf(left);
    const rightIndex = order.indexOf(right);
    if (leftIndex !== -1 || rightIndex !== -1) {
      return (leftIndex === -1 ? order.length : leftIndex) -
        (rightIndex === -1 ? order.length : rightIndex);
    }
    return left.localeCompare(right);
  });
  const filteredGroups = groups
    .map(([module, items]) => [
      module,
      items.filter((permission) => {
        if (!normalizedQuery) return true;
        return (
          permission.name.toLowerCase().includes(normalizedQuery) ||
          permission.code.toLowerCase().includes(normalizedQuery) ||
          permissionModuleLabel(module).toLowerCase().includes(normalizedQuery)
        );
      }),
    ] as const)
    .filter(([, items]) => items.length > 0);
  const resultCount = filteredGroups.reduce(
    (count, [, items]) => count + items.length,
    0
  );

  const togglePermission = (permissionId: number, checked: boolean) => {
    if (disabled) return;
    const next = new Set(selected);
    if (checked) next.add(permissionId);
    else next.delete(permissionId);
    onChange(next);
  };

  const toggleGroup = (items: PermissionItem[], checked: boolean) => {
    if (disabled) return;
    const next = new Set(selected);
    for (const item of items) {
      if (checked) next.add(item.id);
      else next.delete(item.id);
    }
    onChange(next);
  };

  return (
    <div className="permission-picker">
      <div className="permission-picker-toolbar">
        <label className="permission-search">
          <Search className="h-4 w-4 shrink-0" />
          <input
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="搜索权限名称、权限码或所属应用"
            aria-label="搜索权限"
          />
          {query ? (
            <button
              type="button"
              onClick={() => setQuery("")}
              aria-label="清空搜索"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          ) : null}
        </label>
        <div className="permission-picker-count">
          已选 <strong>{selected.size}</strong> 项
          {normalizedQuery ? <span> · 匹配 {resultCount} 项</span> : null}
        </div>
      </div>

      {filteredGroups.length === 0 ? (
        <div className="permission-empty">
          <Search className="h-6 w-6" />
          <span>没有找到匹配的权限点</span>
        </div>
      ) : null}

      <div className="permission-groups">
        {filteredGroups.map(([module, items]) => {
          const selectedCount = items.filter((item) =>
            selected.has(item.id)
          ).length;
          const allSelected = selectedCount === items.length;
          return (
            <section className="permission-group" key={module}>
              <div className="permission-group-header">
                <div className="permission-group-title">
                  <span className="permission-group-mark">
                    {permissionModuleLabel(module).slice(0, 1)}
                  </span>
                  <div>
                    <strong>{permissionModuleLabel(module)}</strong>
                    <code>{module}</code>
                  </div>
                </div>
                <div className="permission-group-actions">
                  <span>
                    {selectedCount}/{items.length}
                  </span>
                  <button
                    type="button"
                    disabled={disabled}
                    onClick={() => toggleGroup(items, !allSelected)}
                  >
                    {allSelected ? "取消本组" : "全选本组"}
                  </button>
                </div>
              </div>
              <div className="permission-option-grid">
                {items.map((permission) => {
                  const checked = selected.has(permission.id);
                  return (
                    <label
                      key={permission.id}
                      className={`permission-option${checked ? " is-selected" : ""}${
                        disabled ? " is-disabled" : ""
                      }`}
                    >
                      <input
                        type="checkbox"
                        checked={checked}
                        disabled={disabled}
                        onChange={(event) =>
                          togglePermission(
                            permission.id,
                            event.target.checked
                          )
                        }
                      />
                      <span className="permission-option-copy">
                        <span className="permission-option-name">
                          {permission.name}
                        </span>
                        <code className="permission-option-code">
                          {permission.code}
                        </code>
                      </span>
                    </label>
                  );
                })}
              </div>
            </section>
          );
        })}
      </div>
    </div>
  );
}

interface PermissionImportItem {
  code: string;
  name: string;
  module: string;
  action: "create" | "update";
}

interface PermissionImportResult {
  ok: boolean;
  dry_run: boolean;
  app_code: string;
  app_name: string;
  app_registered: boolean;
  app_enabled: boolean;
  app_id: number | null;
  can_import: boolean;
  approval_required: boolean;
  approval_submitted?: boolean;
  approval?: {
    instance_id?: string;
    task_id?: string;
    assignee_id?: string;
    assignee_name?: string;
    title?: string;
    status?: string;
  };
  summary: {
    total: number;
    create: number;
    update: number;
    unchanged: number;
    errors: number;
  };
  items: PermissionImportItem[];
  errors: string[];
}

function PermissionImportModal({
  onClose,
  onImported,
}: {
  onClose: () => void;
  onImported: (result: PermissionImportResult) => Promise<void>;
}) {
  const [content, setContent] = useState("");
  const [format, setFormat] = useState<"auto" | "json" | "csv">("auto");
  const [fileName, setFileName] = useState("");
  const [preview, setPreview] = useState<PermissionImportResult | null>(null);
  const [loading, setLoading] = useState(false);
  const [importing, setImporting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const resetPreview = (value: string, nextFormat?: "auto" | "json" | "csv") => {
    setContent(value);
    if (nextFormat) setFormat(nextFormat);
    setPreview(null);
    setError(null);
  };

  const readFile = async (file: File | undefined) => {
    if (!file) return;
    try {
      const text = await file.text();
      const suffix = file.name.toLowerCase().endsWith(".json") ? "json" : "csv";
      setFileName(file.name);
      resetPreview(text, suffix);
    } catch {
      setError("读取文件失败，请尝试直接粘贴内容");
    }
  };

  const check = async () => {
    if (!content.trim()) {
      setError("请粘贴权限清单或选择 JSON/CSV 文件");
      return;
    }
    setLoading(true);
    setError(null);
    setPreview(null);
    try {
      const result = await api.post<PermissionImportResult>(
        "/api/v1/iam/permissions/import",
        { content, format, dry_run: true }
      );
      setPreview(result);
    } catch (err) {
      setError(err instanceof HttpError ? err.message : "预检失败");
    } finally {
      setLoading(false);
    }
  };

  const commit = async () => {
    if (!preview?.ok) return;
    setImporting(true);
    setError(null);
    try {
      const result = await api.post<PermissionImportResult>(
        "/api/v1/iam/permissions/import",
        { content, format, dry_run: false }
      );
      if (!result.ok || result.errors.length) {
        setPreview(result);
        setError("导入时发现错误，未写入任何权限点");
        return;
      }
      await onImported(result);
    } catch (err) {
      setError(err instanceof HttpError ? err.message : "导入失败");
    } finally {
      setImporting(false);
    }
  };

  const busy = loading || importing;

  return (
    <div className="modal-mask" onClick={() => !busy && onClose()}>
      <div
        className="modal-body !max-w-[860px]"
        onClick={(event) => event.stopPropagation()}
      >
        <div className="flex items-center justify-between mb-2">
          <div>
            <h3 className="text-lg font-semibold">导入权限点</h3>
            <div className="text-xs mt-1" style={{ color: "var(--text-muted)" }}>
              支持标准 JSON 或 CSV；导入只维护权限目录，不会自动分配给角色。
            </div>
          </div>
          <button className="btn-ghost !p-2" onClick={onClose} disabled={busy}>
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="grid md:grid-cols-[1fr_220px] gap-3 mb-4">
          <label
            className="rounded-lg border px-3 py-2.5 flex items-center gap-3 cursor-pointer text-sm"
            style={{ borderColor: "var(--border-color)", background: "var(--bg-surface-2)" }}
          >
            <FileText className="w-5 h-5" style={{ color: "var(--accent-primary)" }} />
            <span className="min-w-0 flex-1 truncate">
              {fileName || "选择 JSON / CSV 文件"}
            </span>
            <input
              type="file"
              accept=".json,.csv,application/json,text/csv"
              className="hidden"
              disabled={busy}
              onChange={(event) => void readFile(event.target.files?.[0])}
            />
          </label>
          <select
            className="select"
            value={format}
            disabled={busy}
            onChange={(event) =>
              resetPreview(content, event.target.value as "auto" | "json" | "csv")
            }
          >
            <option value="auto">自动识别格式</option>
            <option value="json">JSON</option>
            <option value="csv">CSV</option>
          </select>
        </div>

        <textarea
          className="textarea font-mono text-xs min-h-[240px]"
          value={content}
          disabled={busy}
          onChange={(event) => {
            setFileName("");
            resetPreview(event.target.value);
          }}
          placeholder={`可直接粘贴 JSON，例如：
{
  "schema_version": "1.0",
  "app_code": "crm",
  "app_name": "CRM 客户系统",
  "permissions": [
    {
      "code": "crm:customer:read",
      "name": "客户查看",
      "type": "api",
      "resource": "customer",
      "action": "read"
    }
  ]
}

CSV 表头：
code,name,type,resource,action,description,http_method,path_pattern,sort_order`}
        />

        {error ? (
          <div
            className="mt-3 rounded-lg px-3 py-2 text-sm"
            style={{
              color: "var(--accent-danger)",
              background: "color-mix(in srgb, var(--accent-danger) 10%, transparent)",
              border: "1px solid color-mix(in srgb, var(--accent-danger) 28%, transparent)",
            }}
          >
            {error}
          </div>
        ) : null}

        {preview ? (
          <div className="mt-4 space-y-3">
            <div className="grid grid-cols-2 md:grid-cols-5 gap-2">
              {[
                ["权限总数", preview.summary.total],
                ["新增", preview.summary.create],
                ["更新", preview.summary.update],
                ["无变化", preview.summary.unchanged],
                ["错误", preview.summary.errors],
              ].map(([label, value]) => (
                <div
                  key={String(label)}
                  className="rounded-lg p-2.5 text-center"
                  style={{ background: "var(--bg-surface-2)" }}
                >
                  <div className="text-lg font-semibold">{value}</div>
                  <div className="text-[11px]" style={{ color: "var(--text-muted)" }}>
                    {label}
                  </div>
                </div>
              ))}
            </div>
            <div
              className="text-xs rounded-lg px-3 py-2"
              style={{
                background: "var(--bg-surface-2)",
                color: "var(--text-secondary)",
              }}
            >
              应用：{preview.app_name} · {preview.app_code}
              {preview.app_registered
                ? ` · 应用编码已注册${preview.app_enabled ? "" : "（应用当前已停用）"}`
                : " · 应用编码未注册"}
              {preview.ok
                ? preview.can_import
                  ? " · 预检通过，可以确认导入"
                  : " · 预检通过，确认后将提交审批"
                : " · 请修正错误后重新预检"}
            </div>
            {preview.errors.length ? (
              <div
                className="max-h-36 overflow-auto rounded-lg p-3 text-xs space-y-1"
                style={{
                  background: "color-mix(in srgb, var(--accent-danger) 8%, transparent)",
                  color: "var(--accent-danger)",
                }}
              >
                {preview.errors.map((item, index) => (
                  <div key={`${item}-${index}`}>{item}</div>
                ))}
              </div>
            ) : (
              <div className="max-h-44 overflow-auto rounded-lg border" style={{ borderColor: "var(--border-color)" }}>
                {preview.items.slice(0, 100).map((item) => (
                  <div
                    key={item.code}
                    className="flex items-center gap-3 px-3 py-2 text-xs border-b last:border-b-0"
                    style={{ borderColor: "var(--border-color)" }}
                  >
                    <span className={`badge ${item.action === "create" ? "success" : "primary"}`}>
                      {item.action === "create" ? "新增" : "更新"}
                    </span>
                    <span className="font-medium">{item.name}</span>
                    <code className="ml-auto" style={{ color: "var(--text-muted)" }}>
                      {item.code}
                    </code>
                  </div>
                ))}
                {preview.items.length > 100 ? (
                  <div className="px-3 py-2 text-xs" style={{ color: "var(--text-muted)" }}>
                    仅展示前 100 条，共 {preview.items.length} 条变更。
                  </div>
                ) : null}
              </div>
            )}
          </div>
        ) : null}

        <div
          className="flex justify-end gap-2 pt-4 mt-4 border-t"
          style={{ borderColor: "var(--border-color)" }}
        >
          <button className="btn-ghost" onClick={onClose} disabled={busy}>
            取消
          </button>
          <button className="btn-ghost" onClick={() => void check()} disabled={busy}>
            {loading ? <Loader2 className="w-4 h-4 animate-spin" /> : null}
            预检
          </button>
          <button
            className="btn-primary"
            onClick={() => void commit()}
            disabled={busy || !preview?.ok || preview.summary.errors > 0}
          >
            {importing ? <Loader2 className="w-4 h-4 animate-spin" /> : <Upload className="w-4 h-4" />}
            {preview?.can_import ? "确认导入" : "提交审批"}
          </button>
        </div>
      </div>
    </div>
  );
}

interface PermissionImportApproval {
  task_id: string;
  instance_id: string;
  title: string;
  applicant_id?: string | null;
  applicant_name?: string | null;
  created_at?: string | null;
  app_code: string;
  app_name: string;
  content: string;
  format: "auto" | "json" | "csv";
  summary: Record<string, number>;
}

function PermissionImportApprovals({
  onClose,
  onCompleted,
}: {
  onClose: () => void;
  onCompleted: (message: string) => Promise<void>;
}) {
  const [items, setItems] = useState<PermissionImportApproval[]>([]);
  const [loading, setLoading] = useState(true);
  const [processing, setProcessing] = useState<string | null>(null);
  const [comments, setComments] = useState<Record<string, string>>({});
  const [error, setError] = useState<string | null>(null);

  const load = async () => {
    setLoading(true);
    setError(null);
    try {
      const result = await api.get<{
        items: PermissionImportApproval[];
        total: number;
      }>("/api/v1/iam/permissions/import-requests");
      setItems(result.items || []);
    } catch (err) {
      setError(err instanceof HttpError ? err.message : "读取审批任务失败");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void load();
  }, []);

  const decide = async (task: PermissionImportApproval, approved: boolean) => {
    setProcessing(task.task_id);
    setError(null);
    try {
      await api.post(
        `/api/v1/iam/permissions/import-requests/${task.task_id}/decision`,
        {
          approved,
          comment: comments[task.task_id]?.trim() || undefined,
        }
      );
      await onCompleted(
        approved
          ? "审批已通过，权限点已导入"
          : "审批已驳回，权限点未导入"
      );
    } catch (err) {
      setError(err instanceof HttpError ? err.message : "审批处理失败");
    } finally {
      setProcessing(null);
    }
  };

  return (
    <div className="modal-mask" onClick={() => !processing && onClose()}>
      <div
        className="modal-body !max-w-[900px]"
        onClick={(event) => event.stopPropagation()}
      >
        <div className="flex items-center justify-between mb-2">
          <div>
            <h3 className="text-lg font-semibold">权限点导入审批</h3>
            <div className="text-xs mt-1" style={{ color: "var(--text-muted)" }}>
              仅处理分配给当前账号的权限导入申请；批准后由门户执行导入。
            </div>
          </div>
          <button className="btn-ghost !p-2" onClick={onClose} disabled={!!processing}>
            <X className="w-4 h-4" />
          </button>
        </div>

        {error ? (
          <div className="my-3 text-sm" style={{ color: "var(--accent-danger)" }}>
            {error}
          </div>
        ) : null}

        <div className="max-h-[68vh] overflow-auto space-y-3 pr-1">
          {loading ? (
            <div className="p-10 text-center" style={{ color: "var(--text-muted)" }}>
              <Loader2 className="w-5 h-5 animate-spin inline mr-2" />
              正在读取审批任务…
            </div>
          ) : items.length === 0 ? (
            <div className="p-10 text-center" style={{ color: "var(--text-muted)" }}>
              当前没有待处理的权限导入审批。
            </div>
          ) : (
            items.map((task) => (
              <div
                key={task.task_id}
                className="rounded-xl border p-4"
                style={{ borderColor: "var(--border-color)" }}
              >
                <div className="flex flex-col md:flex-row md:items-start md:justify-between gap-3">
                  <div>
                    <div className="font-semibold">{task.title}</div>
                    <div className="text-xs mt-1" style={{ color: "var(--text-muted)" }}>
                      申请人：{task.applicant_name || task.applicant_id || "—"}
                      {task.created_at ? ` · ${formatDateTime(task.created_at)}` : ""}
                    </div>
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    <span className="badge primary">{task.app_code}</span>
                    <span className="badge">{task.app_name}</span>
                  </div>
                </div>
                <div className="grid grid-cols-2 md:grid-cols-5 gap-2 mt-3">
                  {[
                    ["总数", task.summary?.total || 0],
                    ["新增", task.summary?.create || 0],
                    ["更新", task.summary?.update || 0],
                    ["无变化", task.summary?.unchanged || 0],
                    ["错误", task.summary?.errors || 0],
                  ].map(([label, value]) => (
                    <div
                      key={String(label)}
                      className="rounded-lg p-2 text-center"
                      style={{ background: "var(--bg-surface-2)" }}
                    >
                      <strong>{value}</strong>
                      <span className="block text-[10px]" style={{ color: "var(--text-muted)" }}>
                        {label}
                      </span>
                    </div>
                  ))}
                </div>
                <details className="mt-3">
                  <summary className="cursor-pointer text-xs" style={{ color: "var(--accent-primary)" }}>
                    查看原始导入内容
                  </summary>
                  <pre
                    className="mt-2 max-h-52 overflow-auto rounded-lg p-3 text-[11px] whitespace-pre-wrap break-all"
                    style={{ background: "var(--bg-surface-2)", color: "var(--text-secondary)" }}
                  >
                    {task.content}
                  </pre>
                </details>
                <div className="grid md:grid-cols-[1fr_auto] gap-2 mt-3">
                  <input
                    className="input"
                    placeholder="审批意见（选填）"
                    value={comments[task.task_id] || ""}
                    onChange={(event) =>
                      setComments((current) => ({
                        ...current,
                        [task.task_id]: event.target.value,
                      }))
                    }
                  />
                  <div className="flex gap-2">
                    <button
                      className="btn-ghost"
                      disabled={!!processing}
                      style={{ color: "var(--accent-danger)" }}
                      onClick={() => void decide(task, false)}
                    >
                      驳回
                    </button>
                    <button
                      className="btn-primary"
                      disabled={!!processing}
                      onClick={() => void decide(task, true)}
                    >
                      {processing === task.task_id ? (
                        <Loader2 className="w-4 h-4 animate-spin" />
                      ) : null}
                      批准并导入
                    </button>
                  </div>
                </div>
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  );
}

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

function PermissionImportExemptions({ onClose }: { onClose: () => void }) {
  const [items, setItems] = useState<ImportExemption[]>([]);
  const [users, setUsers] = useState<Array<{ id: number; username: string; display_name?: string | null }>>([]);
  const [apps, setApps] = useState<Array<{ id: number; name: string; app_code?: string | null }>>([]);
  const [userId, setUserId] = useState("");
  const [appCode, setAppCode] = useState("");
  const [durationValue, setDurationValue] = useState(1);
  const [durationUnit, setDurationUnit] = useState<"hour" | "day" | "month" | "year">("day");
  const [reason, setReason] = useState("");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = async () => {
    setLoading(true);
    setError(null);
    try {
      const [exemptions, userResult, appResult] = await Promise.all([
        api.get<{ items: ImportExemption[]; total: number }>(
          "/api/v1/iam/permission-import-exemptions?include_expired=true"
        ),
        api.get<{ items: Array<{ id: number; username: string; display_name?: string | null }> }>(
          "/api/v1/iam/users?page_size=200"
        ),
        api.get<Array<{ id: number; name: string; app_code?: string | null }>>(
          "/api/apps/all"
        ),
      ]);
      setItems(exemptions.items || []);
      setUsers(userResult.items || []);
      setApps(appResult || []);
      if (!userId && userResult.items?.length) {
        setUserId(String(userResult.items[0].id));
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

  const grant = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!userId) {
      setError("请选择用户");
      return;
    }
    setSaving(true);
    setError(null);
    try {
      await api.post("/api/v1/iam/permission-import-exemptions", {
        user_id: Number(userId),
        app_code: appCode || null,
        duration_value: durationValue,
        duration_unit: durationUnit,
        reason: reason.trim() || undefined,
      });
      setReason("");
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
      await load();
    } catch (err) {
      setError(err instanceof HttpError ? err.message : "撤销免审权失败");
    } finally {
      setSaving(false);
    }
  };

  const statusLabel: Record<ImportExemption["status"], string> = {
    active: "生效中",
    scheduled: "未生效",
    expired: "已过期",
    revoked: "已撤销",
  };

  return (
    <div className="modal-mask" onClick={() => !saving && onClose()}>
      <div
        className="modal-body !max-w-[900px]"
        onClick={(event) => event.stopPropagation()}
      >
        <div className="flex items-center justify-between mb-3">
          <div>
            <h3 className="text-lg font-semibold">权限导入免审授权</h3>
            <div className="text-xs mt-1" style={{ color: "var(--text-muted)" }}>
              可限定应用编码；不选表示该用户全部应用免审。最长 10 年。
            </div>
          </div>
          <button className="btn-ghost !p-2" onClick={onClose} disabled={saving}>
            <X className="w-4 h-4" />
          </button>
        </div>

        <form
          onSubmit={grant}
          className="grid grid-cols-1 md:grid-cols-6 gap-2 rounded-xl border p-3"
          style={{ borderColor: "var(--border-color)", background: "var(--bg-surface-2)" }}
        >
          <div className="md:col-span-2">
            <label className="label">用户 *</label>
            <select className="select" value={userId} onChange={(event) => setUserId(event.target.value)}>
              {users.map((user) => (
                <option key={user.id} value={user.id}>
                  {user.display_name || user.username} (@{user.username})
                </option>
              ))}
            </select>
          </div>
          <div className="md:col-span-2">
            <label className="label">应用范围</label>
            <select className="select" value={appCode} onChange={(event) => setAppCode(event.target.value)}>
              <option value="">全部应用</option>
              {apps.filter((app) => app.app_code).map((app) => (
                <option key={app.id} value={app.app_code || ""}>
                  {app.app_code} · {app.name}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="label">时长</label>
            <input
              type="number"
              min={1}
              max={120}
              className="input"
              value={durationValue}
              onChange={(event) => setDurationValue(Math.max(1, Number(event.target.value) || 1))}
            />
          </div>
          <div>
            <label className="label">单位</label>
            <select
              className="select"
              value={durationUnit}
              onChange={(event) => setDurationUnit(event.target.value as typeof durationUnit)}
            >
              <option value="hour">小时</option>
              <option value="day">天</option>
              <option value="month">月</option>
              <option value="year">年</option>
            </select>
          </div>
          <div className="md:col-span-4">
            <label className="label">授权原因</label>
            <input
              className="input"
              value={reason}
              onChange={(event) => setReason(event.target.value)}
              placeholder="例如：临时导入 CRM 权限点"
            />
          </div>
          <div className="md:col-span-2 flex items-end">
            <button className="btn-primary w-full" disabled={saving || !userId}>
              {saving ? <Loader2 className="w-4 h-4 animate-spin" /> : null}
              授予免审权
            </button>
          </div>
        </form>

        {error ? (
          <div className="mt-3 text-sm" style={{ color: "var(--accent-danger)" }}>{error}</div>
        ) : null}

        <div className="mt-4 max-h-[42vh] overflow-auto rounded-xl border" style={{ borderColor: "var(--border-color)" }}>
          {loading ? (
            <div className="p-8 text-center" style={{ color: "var(--text-muted)" }}>
              <Loader2 className="w-5 h-5 animate-spin inline mr-2" />正在读取…
            </div>
          ) : items.length === 0 ? (
            <div className="p-8 text-center" style={{ color: "var(--text-muted)" }}>暂无免审授权</div>
          ) : (
            items.map((item) => (
              <div
                key={item.id}
                className="grid grid-cols-1 md:grid-cols-[1.2fr_1fr_1fr_auto] gap-2 items-center px-4 py-3 border-b last:border-b-0 text-sm"
                style={{ borderColor: "var(--border-color)" }}
              >
                <div>
                  <strong>{item.display_name || item.username || `用户 ${item.user_id}`}</strong>
                  <div className="text-[11px]" style={{ color: "var(--text-muted)" }}>
                    @{item.username || item.user_id} · {item.reason || "未填写原因"}
                  </div>
                </div>
                <div>
                  <span className={`badge ${item.scope === "all" ? "warn" : "primary"}`}>
                    {item.scope === "all" ? "全部应用" : item.scope}
                  </span>
                </div>
                <div className="text-xs" style={{ color: "var(--text-muted)" }}>
                  至 {formatDateTime(item.expires_at)}
                </div>
                <div className="flex items-center justify-end gap-2">
                  <span className={`badge ${item.status === "active" ? "success" : item.status === "revoked" ? "danger" : ""}`}>
                    {statusLabel[item.status] || item.status}
                  </span>
                  {item.status === "active" || item.status === "scheduled" ? (
                    <button
                      className="btn-ghost !px-3 !py-1 text-xs"
                      disabled={saving}
                      onClick={() => void revoke(item.id)}
                    >
                      撤销
                    </button>
                  ) : null}
                </div>
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  );
}

type RoleTab =
  | "basic"
  | "permissions"
  | "data_scope"
  | "inheritance"
  | "apps"
  | "vms"
  | "users"
  | "audit";

interface RoleUser {
  id: number;
  username: string;
  display_name?: string | null;
  roles: Array<{ id: number; name: string; role_code?: string }>;
}

interface AuditItem {
  id: number;
  created_at: string;
  module: string;
  action: string;
  resource_type?: string | null;
  resource_id?: string | null;
  username?: string | null;
}

function RoleDetailModal({
  role,
  canAssign,
  canDataScope,
  canDataScopeAssign,
  onClose,
  onUpdated,
}: {
  role: Role;
  canAssign: boolean;
  canDataScope: boolean;
  canDataScopeAssign: boolean;
  onClose: () => void;
  onUpdated: () => Promise<void>;
}) {
  const [tab, setTab] = useState<RoleTab>("basic");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [permissions, setPermissions] = useState<PermissionItem[]>([]);
  const [assignedPermissions, setAssignedPermissions] = useState<Set<number>>(
    new Set()
  );
  const [dataScopeRows, setDataScopeRows] = useState<DataScopeRule[]>([]);
  const [roles, setRoles] = useState<IamRole[]>([]);
  const [inherits, setInherits] = useState<Set<number>>(new Set());
  const [apps, setApps] = useState<
    Array<{ id: number; name: string; enabled: boolean; iam_role_ids?: number[] }>
  >([]);
  const [vms, setVms] = useState<
    Array<{ id: number; name: string; enabled: boolean; iam_role_ids?: number[] }>
  >([]);
  const [users, setUsers] = useState<RoleUser[]>([]);
  const [audit, setAudit] = useState<AuditItem[]>([]);

  useEffect(() => {
    let alive = true;
    (async () => {
      setLoading(true);
      setError(null);
      try {
        const [
          permissionCatalog,
          assigned,
          roleList,
          inherited,
          roleApps,
          roleVms,
          userList,
          auditList,
          scopeRows,
        ] = await Promise.all([
          api.get<PermissionItem[]>("/api/v1/iam/permissions"),
          api.get<number[]>(`/api/v1/iam/roles/${role.id}/permissions`),
          api.get<IamRole[]>("/api/v1/iam/roles"),
          api.get<IamRole[]>(`/api/v1/iam/roles/${role.id}/inherits`),
          api.get<
            Array<{ id: number; name: string; enabled: boolean }>
          >(`/api/v1/iam/roles/${role.id}/resources?resource_type=app`),
          api.get<
            Array<{ id: number; name: string; enabled: boolean }>
          >(`/api/v1/iam/roles/${role.id}/resources?resource_type=vm`),
          api.get<{ items: RoleUser[] }>("/api/v1/iam/users?page_size=200"),
          api.get<{ items: AuditItem[] }>("/api/v1/iam/audit-logs?page_size=200"),
          canDataScope
            ? api.get<Array<{
                resource_code: string;
                id: number;
                scope_type: "self" | "department" | "department_tree" | "tenant" | "all";
                field_mask: Record<string, unknown>;
              }>>(`/api/v1/iam/roles/${role.id}/data-scopes`)
            : Promise.resolve([]),
        ]);
        if (!alive) return;
        setPermissions(permissionCatalog);
        setAssignedPermissions(new Set(assigned));
        setRoles(roleList);
        setInherits(new Set(inherited.map((item) => item.id)));
        setApps(roleApps);
        setVms(roleVms);
        setUsers(userList.items || []);
        setAudit(
          (auditList.items || []).filter(
            (item) =>
              item.resource_type === "iam_role" &&
              String(item.resource_id) === String(role.id)
          )
        );
        setDataScopeRows(
          scopeRows.map((item) => ({
            id: item.id,
            resource_code: item.resource_code,
            scope_type: item.scope_type,
            org_ids: [],
            include_self: item.scope_type === "self",
            effect: "allow",
            field_mask: item.field_mask || {},
          }))
        );
      } catch (err) {
        if (!alive) return;
        setError(err instanceof HttpError ? err.message : "读取角色详情失败");
      } finally {
        if (alive) setLoading(false);
      }
    })();
    return () => {
      alive = false;
    };
  }, [role.id, canDataScope]);

  const visibleApps = apps;
  const visibleVms = vms;
  const assignedUsers = users.filter((user) =>
    (user.roles || []).some((item) => item.id === role.id)
  );
  const canEdit = canAssign && role.role_code !== "admin";

  const savePermissions = async () => {
    setSaving(true);
    setError(null);
    try {
      await api.put(`/api/v1/iam/roles/${role.id}/permissions`, {
        permission_ids: Array.from(assignedPermissions),
      });
      await onUpdated();
    } catch (err) {
      setError(err instanceof HttpError ? err.message : "保存权限失败");
    } finally {
      setSaving(false);
    }
  };

  const saveDataScope = async (rules: DataScopeRule[]) => {
    setSaving(true);
    setError(null);
    try {
      await api.put(`/api/v1/iam/roles/${role.id}/data-scopes`, {
        scopes: rules.map(({ resource_code, scope_type, field_mask }) => ({
          resource_code,
          scope_type,
          field_mask,
        })),
      });
      setDataScopeRows(rules);
      await onUpdated();
    } catch (err) {
      setError(err instanceof HttpError ? err.message : "保存数据范围失败");
    } finally {
      setSaving(false);
    }
  };

  const saveInheritance = async () => {
    setSaving(true);
    setError(null);
    try {
      await api.put(`/api/v1/iam/roles/${role.id}/inherits`, {
        inherits_role_ids: Array.from(inherits),
      });
      await onUpdated();
    } catch (err) {
      setError(err instanceof HttpError ? err.message : "保存继承关系失败");
    } finally {
      setSaving(false);
    }
  };

  const tabs: Array<{ id: RoleTab; label: string; count?: number }> = [
    { id: "basic", label: "基本信息" },
    { id: "permissions", label: "功能权限", count: assignedPermissions.size },
    ...(canDataScope
      ? [{ id: "data_scope" as const, label: "数据范围" }]
      : []),
    { id: "inheritance", label: "继承角色", count: inherits.size },
    { id: "apps", label: "可见应用", count: visibleApps.length },
    { id: "vms", label: "可见 VM", count: visibleVms.length },
    { id: "users", label: "已分配用户", count: assignedUsers.length },
    { id: "audit", label: "变更审计", count: audit.length },
  ];

  return (
    <div className="modal-mask" onClick={onClose}>
      <div
        className="modal-body !max-w-[980px]"
        onClick={(event) => event.stopPropagation()}
      >
        <div className="flex items-center justify-between mb-4">
          <div>
            <h3 className="text-lg font-semibold">{role.name}</h3>
            <div className="text-xs mt-1" style={{ color: "var(--text-muted)" }}>
              {role.role_code} · IAM 角色 ID {role.id}
            </div>
          </div>
          <button className="btn-ghost !p-2" onClick={onClose}>
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="flex gap-1 overflow-x-auto border-b pb-2 mb-4" style={{ borderColor: "var(--border-color)" }}>
          {tabs.map((item) => (
            <button
              key={item.id}
              type="button"
              className={`btn-ghost !px-3 !py-1.5 text-xs whitespace-nowrap ${
                tab === item.id ? "!border-[color:var(--accent-primary)]" : ""
              }`}
              onClick={() => setTab(item.id)}
            >
              {item.label}
              {typeof item.count === "number" ? ` ${item.count}` : ""}
            </button>
          ))}
        </div>

        {loading ? (
          <div className="p-10 text-center" style={{ color: "var(--text-muted)" }}>
            <Loader2 className="w-5 h-5 animate-spin inline mr-2" />
            正在读取角色详情…
          </div>
        ) : (
          <div className="max-h-[62vh] overflow-auto pr-1">
            {tab === "basic" ? (
              <dl className="grid grid-cols-1 md:grid-cols-2 gap-4 text-sm">
                <Detail label="角色名称" value={role.name} />
                <Detail label="角色编码" value={role.role_code} />
                <Detail label="IAM 角色 ID" value={String(role.id)} />
                <Detail label="类型" value={role.is_system ? "系统预设" : "业务角色"} />
                <Detail label="说明" value={role.description || "—"} wide />
              </dl>
            ) : null}

            {tab === "permissions" ? (
              <div className="space-y-4">
                {!canEdit ? (
                  <div className="text-xs" style={{ color: "var(--text-muted)" }}>
                    当前角色不可在此编辑权限。
                  </div>
                ) : null}
                <PermissionPicker
                  permissions={permissions}
                  selected={assignedPermissions}
                  onChange={setAssignedPermissions}
                  disabled={!canEdit}
                />
                {canEdit ? (
                  <div className="flex items-center justify-between gap-3 pt-1">
                    <span className="text-xs" style={{ color: "var(--text-muted)" }}>
                      已选择 {assignedPermissions.size} / {permissions.length} 项
                    </span>
                    <button
                      className="btn-primary"
                      disabled={saving}
                      onClick={() => void savePermissions()}
                    >
                      {saving ? <Loader2 className="w-4 h-4 animate-spin" /> : null}
                      保存功能权限
                    </button>
                  </div>
                ) : null}
              </div>
            ) : null}

            {tab === "data_scope" ? (
              <DataScopeEditor
                initial={dataScopeRows}
                canAssign={canDataScopeAssign}
                saving={saving}
                allowCustom={false}
                allowEffect={false}
                allowTime={false}
                allowIncludeSelf={false}
                onSave={saveDataScope}
              />
            ) : null}

            {tab === "inheritance" ? (
              <div className="space-y-3">
                {roles
                  .filter((item) => item.id !== role.id)
                  .map((item) => (
                    <label
                      key={item.id}
                      className="flex items-center gap-3 rounded-lg border p-3 text-sm"
                      style={{ borderColor: "var(--border-color)" }}
                    >
                      <input
                        type="checkbox"
                        disabled={!canEdit}
                        checked={inherits.has(item.id)}
                        onChange={(event) =>
                          setInherits((current) => {
                            const next = new Set(current);
                            if (event.target.checked) next.add(item.id);
                            else next.delete(item.id);
                            return next;
                          })
                        }
                      />
                      <span className="flex-1">{item.name}</span>
                      <code className="text-xs" style={{ color: "var(--text-muted)" }}>
                        {item.role_code}
                      </code>
                    </label>
                  ))}
                {canEdit ? (
                  <button className="btn-primary" disabled={saving} onClick={() => void saveInheritance()}>
                    {saving ? <Loader2 className="w-4 h-4 animate-spin" /> : null}
                    保存继承关系
                  </button>
                ) : null}
              </div>
            ) : null}

            {tab === "apps" ? <ResourceList rows={visibleApps} empty="该角色暂无可见应用" /> : null}
            {tab === "vms" ? <ResourceList rows={visibleVms} empty="该角色暂无可见虚拟机" /> : null}
            {tab === "users" ? (
              <div className="space-y-2">
                {assignedUsers.length === 0 ? (
                  <Empty text="该角色暂未分配用户" />
                ) : (
                  assignedUsers.map((user) => (
                    <div key={user.id} className="flex items-center justify-between rounded-lg border p-3" style={{ borderColor: "var(--border-color)" }}>
                      <span>{user.display_name || user.username}</span>
                      <code className="text-xs" style={{ color: "var(--text-muted)" }}>
                        @{user.username}
                      </code>
                    </div>
                  ))
                )}
              </div>
            ) : null}
            {tab === "audit" ? (
              <div className="space-y-2">
                {audit.length === 0 ? (
                  <Empty text="暂无该角色的变更审计" />
                ) : (
                  audit.map((item) => (
                    <div key={item.id} className="rounded-lg border p-3 text-sm" style={{ borderColor: "var(--border-color)" }}>
                      <div className="flex justify-between gap-3">
                        <strong>{item.action}</strong>
                        <span style={{ color: "var(--text-muted)" }}>
                          {formatDateTime(item.created_at)}
                        </span>
                      </div>
                      <div className="text-xs mt-1" style={{ color: "var(--text-muted)" }}>
                        {item.username || "system"} · {item.module}
                      </div>
                    </div>
                  ))
                )}
              </div>
            ) : null}
          </div>
        )}

        {error ? (
          <div className="text-sm mt-3" style={{ color: "var(--accent-danger)" }}>
            {error}
          </div>
        ) : null}
      </div>
    </div>
  );
}

function Detail({
  label,
  value,
  wide,
}: {
  label: string;
  value: string;
  wide?: boolean;
}) {
  return (
    <div className={wide ? "md:col-span-2" : ""}>
      <dt className="text-xs" style={{ color: "var(--text-muted)" }}>{label}</dt>
      <dd className="mt-1 font-medium break-all">{value}</dd>
    </div>
  );
}

function ResourceList({
  rows,
  empty,
}: {
  rows: Array<{ id: number; name: string; enabled: boolean }>;
  empty: string;
}) {
  if (rows.length === 0) return <Empty text={empty} />;
  return (
    <div className="space-y-2">
      {rows.map((item) => (
        <div key={item.id} className="flex items-center justify-between rounded-lg border p-3 text-sm" style={{ borderColor: "var(--border-color)" }}>
          <span>{item.name}</span>
          <span className={`badge ${item.enabled ? "success" : "danger"}`}>
            {item.enabled ? "启用" : "停用"}
          </span>
        </div>
      ))}
    </div>
  );
}

function Empty({ text }: { text: string }) {
  return (
    <div className="p-8 text-center text-sm" style={{ color: "var(--text-muted)" }}>
      {text}
    </div>
  );
}

function EditModal({
  form: init, saving, onClose, onSubmit,
}: {
  form: FormState; saving: boolean;
  onClose: () => void; onSubmit: (f: FormState) => Promise<void>;
}) {
  const [form, setForm] = useState<FormState>(init);
  return (
    <div className="modal-mask" onClick={onClose}>
      <div className="modal-body !max-w-[480px]" onClick={(e)=>e.stopPropagation()}>
        <div className="flex items-center justify-between mb-4">
          <h3 className="text-lg font-semibold">{form.id ? "编辑角色" : "新增角色"}</h3>
          <button className="btn-ghost !p-2" onClick={onClose} disabled={saving}>
            <X className="w-4 h-4" />
          </button>
        </div>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (form.name.trim() && (form.id || form.role_code.trim())) onSubmit(form);
          }}
          className="space-y-3"
        >
          <div>
            <label className="label">角色名称 *</label>
            <input
              className="input"
              required
              disabled={!!form.id && form.name === "admin"} /* 允许改 viewer 等其他名称 */
              value={form.name}
              onChange={(e)=>setForm({...form, name: e.target.value})}
              placeholder="如：部门主管、审计员"
            />
          </div>
          <div>
            <label className="label">角色编码 *</label>
            <input
              className="input"
              required
              disabled={!!form.id}
              pattern="[A-Za-z][A-Za-z0-9_-]*"
              value={form.role_code}
              onChange={(e)=>setForm({...form, role_code: e.target.value})}
              placeholder="如 executive、department_manager"
            />
            <div className="text-xs mt-1" style={{color:"var(--text-muted)"}}>
              创建后不可修改，供权限、SSO 和外部系统稳定引用。
            </div>
          </div>
          <div>
            <label className="label">描述</label>
            <textarea
              className="textarea"
              rows={3}
              value={form.description}
              onChange={(e)=>setForm({...form, description: e.target.value})}
              placeholder="简述该角色的用途"
            />
          </div>

          <div className="flex justify-end gap-2 pt-3 border-t" style={{borderColor:"var(--border-color)"}}>
            <button type="button" className="btn-ghost" onClick={onClose} disabled={saving}>取消</button>
            <button type="submit" className="btn-primary" disabled={!form.name.trim() || (!form.id && !form.role_code.trim()) || saving}>
              {saving ? <Loader2 className="w-4 h-4 animate-spin inline" /> : null}
              {saving ? "保存中…" : "保存"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

function ConfirmModal({
  title, body, confirmText, danger, saving, onClose, onConfirm,
}:{
  title: string; body: React.ReactNode; confirmText?: string;
  danger?: boolean; saving: boolean;
  onClose: () => void; onConfirm: () => void;
}) {
  return (
    <div className="modal-mask" onClick={onClose}>
      <div className="modal-body !max-w-[420px]" onClick={(e)=>e.stopPropagation()}>
        <div className="flex items-center justify-between mb-3">
          <h3 className="text-lg font-semibold">{title}</h3>
          <button className="btn-ghost !p-2" onClick={onClose} disabled={saving}>
            <X className="w-4 h-4" />
          </button>
        </div>
        <div className="text-sm mb-5" style={{color:"var(--text-secondary)"}}>{body}</div>
        <div className="flex justify-end gap-2">
          <button className="btn-ghost" onClick={onClose} disabled={saving}>取消</button>
          <button
            className={danger ? "btn-danger" : "btn-primary"}
            onClick={onConfirm} disabled={saving}>
            {saving ? <Loader2 className="w-4 h-4 animate-spin inline" /> : null}
            {confirmText || "确定"}
          </button>
        </div>
      </div>
    </div>
  );
}
