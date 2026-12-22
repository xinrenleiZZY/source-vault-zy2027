"use client";

/**
 * 虚拟机管理（管理员/GM）：
 *   - 表格列出所有虚拟机（含 IP/账号/密码/角色/状态）
 *   - 新增 / 编辑 / 删除虚拟机
 *   - 每行提供"打开"按钮（下载 .bat 连接脚本）
 */
import { useEffect, useMemo, useState } from "react";
import { Loader2, Monitor, Pencil, Plus, SlidersHorizontal, Trash2, X } from "lucide-react";
import { api, HttpError } from "@/lib/api";
import SearchInput from "@/components/SearchInput";
import ResponsiveRoleTags from "@/components/ResponsiveRoleTags";
import RoleAccessModal from "@/components/RoleAccessModal";
import type { Role } from "@/lib/types";
import { openVmRdp } from "@/lib/rdp";

interface VMFull {
  id: number; name: string; ip: string; port: number;
  username?: string | null; password_configured?: boolean;
  description?: string | null; sort_order: number; enabled: boolean;
  created_at: string; updated_at: string;
  roles: { id: number; name: string; role_code?: string }[];
  iam_role_ids?: number[];
}

interface VMForm {
  id?: number; name: string; ip: string; port: number;
  username: string; password: string; description: string;
  sort_order: number; enabled: boolean; role_ids: number[];
}

const EMPTY: VMForm = { name: "", ip: "", port: 3389, username: "", password: "", description: "", sort_order: 0, enabled: true, role_ids: [] };

export default function VMsPage() {
  const [items, setItems] = useState<VMFull[]>([]);
  const [roles, setRoles] = useState<Role[]>([]);
  const [loading, setLoading] = useState(true);
  const [q, setQ] = useState("");
  const [toast, setToast] = useState<{ t: string; m: string } | null>(null);
  const [modal, setModal] = useState<
    | { kind: "edit"; form: VMForm }
    | { kind: "delete"; id: number; name: string }
    | { kind: "roles"; item: VMFull }
    | null
  >(null);
  const [saving, setSaving] = useState(false);

  const showToast = (t: string, m: string) => { setToast({ t, m }); setTimeout(() => setToast(null), 2600); };

  const filtered = useMemo(() => {
    const kw = q.trim().toLowerCase();
    if (!kw) return items;
    return items.filter((v) => v.name.toLowerCase().includes(kw) || v.ip.toLowerCase().includes(kw) || (v.description || "").toLowerCase().includes(kw));
  }, [items, q]);

  const reload = async () => {
    try {
      const [vms, currentRoles] = await Promise.all([
        api.get<VMFull[]>("/api/vms/all"),
        api.get<Role[]>("/api/v1/iam/roles"),
      ]);
      setItems(vms); setRoles(currentRoles);
    } finally { setLoading(false); }
  };
  useEffect(() => {
    reload();
  }, []);

  const openNew = () => setModal({ kind: "edit", form: { ...EMPTY } });
  const openEdit = (v: VMFull) => setModal({ kind: "edit", form: { id: v.id, name: v.name, ip: v.ip, port: v.port, username: v.username || "", password: "", description: v.description || "", sort_order: v.sort_order, enabled: v.enabled, role_ids: v.iam_role_ids || (v.roles || []).map((r) => r.id) } });

  const save = async (form: VMForm) => {
    setSaving(true);
    try {
      const payload: any = { name: form.name, ip: form.ip, port: Number(form.port) || 3389, username: form.username || null, description: form.description || undefined, sort_order: Number(form.sort_order) || 0, enabled: form.enabled };
      if (form.password) payload.password = form.password;
      if (form.id) {
        await api.put(`/api/vms/${form.id}`, payload);
        showToast("success", "虚拟机已更新");
      } else {
        const created = await api.post<VMFull>("/api/vms", { ...payload, iam_role_ids: form.role_ids });
        showToast("success", "虚拟机已创建");
      }
      setModal(null); await reload();
    } catch (e) { showToast("danger", e instanceof HttpError ? e.message : "保存失败"); }
    finally { setSaving(false); }
  };

  const saveRoles = async (item: VMFull, roleIds: number[]) => {
    await api.put(`/api/vms/${item.id}/roles`, {
      iam_role_ids: roleIds,
    });
    showToast("success", "虚拟机角色配置已更新");
    setModal(null);
    await reload();
  };

  const remove = async (id: number) => {
    setSaving(true);
    try { await api.delete(`/api/vms/${id}`); showToast("success", "已删除"); setModal(null); await reload(); }
    catch (e) { showToast("danger", e instanceof HttpError ? e.message : "删除失败"); }
    finally { setSaving(false); }
  };

  const connectVM = async (vm: VMFull) => {
    try {
      const session = await api.post<{ session_id: number; session_token: string }>(
        `/api/vms/${vm.id}/connect`
      );
      openVmRdp(vm, { id: session.session_id, token: session.session_token });
    } catch (e) {
      showToast("danger", e instanceof HttpError ? e.message : "连接失败");
    }
  };

  return (
    <div className="space-y-5 animate-fade-in">
      <div className="flex flex-col md:flex-row md:items-end md:justify-between gap-3">
        <div>
          <h1 className="page-title">虚拟机管理</h1>
          <div className="page-subtitle">管理企业内网虚拟机信息，配置 IP / 账号 / 密码 / 可见角色。共 <b>{items.length}</b> 台。</div>
        </div>
        <div className="flex gap-2">
          <div className="relative">
            <SearchInput
              value={q}
              onValueChange={setQ}
              containerClassName="!w-64 max-w-full"
              placeholder="搜索名称 / IP"
              aria-label="搜索虚拟机管理列表"
            />
          </div>
          <button type="button" className="btn-primary" onClick={openNew}><Plus className="w-4 h-4" /> 新增虚拟机</button>
        </div>
      </div>

      <div className="panel hud overflow-hidden">
        <div
          className="admin-table-scroll"
          role="region"
          aria-label="虚拟机列表，可横向和纵向滚动"
          tabIndex={0}
        >
          <table className="table admin-table vms-table">
            <colgroup>
              <col style={{ width: 160 }} />
              <col style={{ width: 150 }} />
              <col style={{ width: 120 }} />
              <col style={{ width: 120 }} />
              <col style={{ width: 280 }} />
              <col style={{ width: 100 }} />
              <col style={{ width: 280 }} />
              <col style={{ width: 350 }} />
            </colgroup>
            <thead>
              <tr>
                <th scope="col">名称</th>
                <th scope="col">IP 地址</th>
                <th scope="col">账号</th>
                <th scope="col">密码状态</th>
                <th scope="col">描述</th>
                <th scope="col">状态</th>
                <th scope="col">可见角色</th>
                <th scope="col" className="table-action-cell text-right">操作</th>
              </tr>
            </thead>
            <tbody>
              {loading && (
                <tr><td colSpan={8} className="py-10 text-center" style={{ color: "var(--text-muted)" }}><Loader2 className="w-5 h-5 inline-block mr-2 animate-spin" />正在加载…</td></tr>
              )}
              {!loading && filtered.length === 0 && (
                <tr><td colSpan={8} className="py-10 text-center" style={{ color: "var(--text-muted)" }}>{q ? "没有匹配的虚拟机" : "暂无虚拟机，点击右上角新增"}</td></tr>
              )}
              {!loading && filtered.map((v) => (
                <tr key={v.id}>
                  <td><div className="font-medium truncate" title={v.name}>{v.name}</div></td>
                  <td className="truncate" title={v.ip}><span className="font-mono text-xs" style={{ color: "var(--accent-primary)" }}>{v.ip}</span></td>
                  <td className="truncate" title={v.username || undefined}>{v.username || <span style={{ color: "var(--text-muted)" }}>—</span>}</td>
                  <td>{v.password_configured ? <span className="badge success">已加密</span> : <span style={{ color: "var(--text-muted)" }}>—</span>}</td>
                  <td className="truncate" title={v.description || undefined}>{v.description || <span style={{ color: "var(--text-muted)" }}>—</span>}</td>
                  <td>{v.enabled ? <span className="badge success">启用</span> : <span className="badge danger">禁用</span>}</td>
                  <td>
                    <ResponsiveRoleTags
                      roles={v.roles || []}
                      emptyLabel="未配置角色"
                    />
                  </td>
                  <td className="table-action-cell text-right whitespace-nowrap">
                    <button type="button" onClick={() => connectVM(v)} className="btn-ghost !py-1.5 !px-3 text-xs mr-1" style={{ color: "var(--accent-green)", borderColor: "color-mix(in srgb, var(--accent-green) 35%, transparent)" }}>
                      <Monitor className="w-3.5 h-3.5" /> 打开
                    </button>
                    <button type="button" onClick={() => setModal({ kind: "roles", item: v })} className="btn-primary !py-1.5 !px-3 text-xs mr-1">
                      <SlidersHorizontal className="w-3.5 h-3.5" /> 配置角色
                    </button>
                    <button type="button" onClick={() => openEdit(v)} className="btn-ghost !py-1.5 !px-3 text-xs mr-1"><Pencil className="w-3.5 h-3.5" /> 编辑</button>
                    <button type="button" onClick={() => setModal({ kind: "delete", id: v.id, name: v.name })} className="btn-ghost !py-1.5 !px-3 text-xs" style={{ color: "var(--accent-danger)", borderColor: "color-mix(in srgb, var(--accent-danger) 35%, transparent)" }}><Trash2 className="w-3.5 h-3.5" /> 删除</button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Edit Modal */}
      {modal?.kind === "edit" && (
        <div className="modal-mask" onClick={() => !saving && setModal(null)}>
          <div className="modal-body !max-w-[620px]" onClick={(e) => e.stopPropagation()}>
            <div className="flex items-center justify-between mb-4">
              <h3 className="text-lg font-semibold" style={{ color: "var(--text-primary)" }}>{modal.form.id ? "编辑虚拟机" : "新增虚拟机"}</h3>
              <button type="button" className="btn-ghost !p-2" onClick={() => !saving && setModal(null)} disabled={saving}><X className="w-4 h-4" /></button>
            </div>
            <EditForm form={modal.form} roles={roles} saving={saving} onClose={() => setModal(null)} onSubmit={save} />
          </div>
        </div>
      )}

      {modal?.kind === "roles" && (
        <RoleAccessModal
          title="配置虚拟机可见角色"
          resourceName={modal.item.name}
          roles={roles}
          initialRoleIds={modal.item.iam_role_ids || modal.item.roles.map((r) => r.id)}
          onClose={() => setModal(null)}
          onSave={(roleIds) => saveRoles(modal.item, roleIds)}
        />
      )}

      {/* Delete confirm */}
      {modal?.kind === "delete" && (
        <div className="modal-mask" onClick={() => !saving && setModal(null)}>
          <div className="modal-body !max-w-[420px]" onClick={(e) => e.stopPropagation()}>
            <div className="flex items-center justify-between mb-3"><h3 className="text-lg font-semibold" style={{ color: "var(--text-primary)" }}>删除虚拟机</h3><button type="button" className="btn-ghost !p-2" onClick={() => !saving && setModal(null)} disabled={saving}><X className="w-4 h-4" /></button></div>
            <div className="text-sm mb-5" style={{ color: "var(--text-secondary)" }}>确定要删除虚拟机「{modal.name}」吗？该操作无法恢复。</div>
            <div className="flex justify-end gap-2">
              <button type="button" className="btn-ghost" onClick={() => setModal(null)} disabled={saving}>取消</button>
              <button type="button" className="btn-danger" onClick={() => remove(modal.id)} disabled={saving}>{saving ? <Loader2 className="w-4 h-4 animate-spin inline" /> : null}删除</button>
            </div>
          </div>
        </div>
      )}

      {toast && (<div className="toast-wrap"><div className={`toast ${toast.t}`}>{toast.m}</div></div>)}
    </div>
  );
}

function EditForm({ form: init, roles, saving, onClose, onSubmit }: { form: VMForm; roles: Role[]; saving: boolean; onClose: () => void; onSubmit: (f: VMForm) => Promise<void> }) {
  const [form, setForm] = useState<VMForm>(init);
  const set = <K extends keyof VMForm>(k: K, v: VMForm[K]) => setForm((f) => ({ ...f, [k]: v }));
  const toggleRole = (id: number) => setForm((f) => ({ ...f, role_ids: f.role_ids.includes(id) ? f.role_ids.filter((x) => x !== id) : [...f.role_ids, id] }));
  const can = !!form.name.trim() && !!form.ip.trim();
  return (
    <form onSubmit={(e) => { e.preventDefault(); if (can) onSubmit(form); }} className="space-y-3">
      <div className="grid grid-cols-2 gap-3">
        <div><label className="label">名称 *</label><input className="input" required value={form.name} onChange={(e) => set("name", e.target.value)} placeholder="例如：主服务器" /></div>
        <div><label className="label">IP 地址 *</label><input className="input" required value={form.ip} onChange={(e) => set("ip", e.target.value)} placeholder="192.168.0.1" /></div>
      </div>
      <div className="grid grid-cols-3 gap-3">
        <div><label className="label">端口</label><input type="number" className="input" value={form.port} onChange={(e) => set("port", Number(e.target.value) || 3389)} /></div>
        <div><label className="label">账号</label><input className="input" value={form.username} onChange={(e) => set("username", e.target.value)} placeholder="Administrator" /></div>
        <div><label className="label">密码（留空不修改）</label><input className="input" type="password" value={form.password} onChange={(e) => set("password", e.target.value)} placeholder="输入新密码" /></div>
      </div>
      <div><label className="label">描述</label><textarea className="textarea" rows={2} value={form.description} onChange={(e) => set("description", e.target.value)} placeholder="简要描述" /></div>
      <div className="grid grid-cols-2 gap-3">
        <div><label className="label">排序</label><input type="number" className="input" value={form.sort_order} onChange={(e) => set("sort_order", Number(e.target.value) || 0)} /></div>
        <div><label className="label">启用</label><label className="flex items-center gap-2 mt-2 cursor-pointer" style={{ color: "var(--text-secondary)" }}><input type="checkbox" className="w-4 h-4" checked={form.enabled} onChange={(e) => set("enabled", e.target.checked)} />启用后对授权角色可见</label></div>
      </div>
      {!form.id && <div>
        <div className="flex items-center justify-between gap-2 mb-1.5">
          <label className="label !mb-0">首次创建可见角色（可选）</label>
          <span className="text-[11px]" style={{ color: "var(--text-muted)" }}>已选择 {form.role_ids.length} 个</span>
        </div>
        <div
          className="grid max-h-60 grid-cols-1 gap-2 overflow-auto rounded-lg p-3 sm:grid-cols-2"
          style={{ border: "1px solid var(--border-color)", background: "var(--bg-surface-2)" }}
        >
          {roles.length === 0 ? (
            <span style={{ color: "var(--text-muted)" }}>暂无角色</span>
          ) : roles.map((r) => {
            const checked = form.role_ids.includes(r.id);
            return (
              <label
                key={r.id}
                className={[
                  "flex min-w-0 items-center gap-2 rounded-lg border px-3 py-2 cursor-pointer text-sm transition-colors",
                  checked
                    ? "border-[var(--accent-primary)] bg-[color-mix(in_srgb,var(--accent-primary)_10%,var(--bg-surface))]"
                    : "border-[var(--border-color)] bg-[var(--bg-surface)]",
                ].join(" ")}
              >
                <span className="min-w-0 flex-1">
                  <span className="block truncate font-medium" title={r.name}>{r.name}</span>
                  <span className="block truncate text-[10px]" style={{ color: "var(--text-muted)" }}>
                    {r.role_code}{r.is_system ? " · 系统角色" : ""}
                  </span>
                </span>
                <input
                  type="checkbox"
                  className="w-4 h-4 shrink-0"
                  checked={checked}
                  onChange={() => toggleRole(r.id)}
                />
              </label>
            );
          })}
        </div>
      </div>}
      <div className="flex justify-end gap-2 pt-3 border-t" style={{ borderColor: "var(--border-color)" }}>
        <button type="button" className="btn-ghost" onClick={onClose} disabled={saving}>取消</button>
        <button type="submit" className="btn-primary" disabled={!can || saving}>{saving ? <Loader2 className="w-4 h-4 animate-spin" /> : null}{saving ? "保存中…" : "保存"}</button>
      </div>
    </form>
  );
}
