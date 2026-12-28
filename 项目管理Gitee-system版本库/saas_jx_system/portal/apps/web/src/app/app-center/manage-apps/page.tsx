"use client";

/**
 * 应用管理页（管理员）：
 *   - 表格列出所有应用（含禁用 / 角色 / 排序）
 *   - 新增 / 编辑 / 删除应用
 *   - 配置可见角色多选
 */
import { useEffect, useMemo, useRef, useState } from "react";
import {
  Blocks,
  ChevronLeft,
  ChevronRight,
  Eye,
  ImageUp,
  Loader2,
  Monitor,
  Pencil,
  Plus,
  Search,
  SlidersHorizontal,
  Trash2,
  X,
} from "lucide-react";

import { api, HttpError } from "@/lib/api";
import AppIcon, {
  BUILTIN_APP_ICONS,
  builtinAppIcon,
  BuiltinAppIcon,
  isImageIconValue,
} from "@/components/AppIcon";
import SearchInput from "@/components/SearchInput";
import ResponsiveRoleTags from "@/components/ResponsiveRoleTags";
import RoleAccessModal from "@/components/RoleAccessModal";
import { BUILTIN_EMOJI_CATALOG } from "@/lib/app-icon-emojis";
import {
  IMAGE_UPLOAD_LIMIT_BYTES,
  prepareImageForUpload,
} from "@/lib/image-upload";
import type { AppInfo, Role } from "@/lib/types";

interface AppFull extends AppInfo {
  roles: Role[];
}

interface FormState {
  id?: number;
  app_code: string;
  name: string;
  url: string;
  icon: string;
  description: string;
  category: string;
  health_check_url: string;
  health_check_enabled: boolean;
  open_mode: "new_tab" | "self" | "embedded";
  sort_order: number;
  enabled: boolean;
  role_ids: number[];
}

const EMPTY_FORM: FormState = {
  app_code: "",
  name: "",
  url: "",
  icon: "📦",
  description: "",
  category: "",
  health_check_url: "",
  health_check_enabled: true,
  open_mode: "new_tab",
  sort_order: 0,
  enabled: true,
  role_ids: [],
};
const ICON_LIBRARY_PAGE_SIZE = 20;

export default function AppsPage() {
  const [items, setItems] = useState<AppFull[]>([]);
  const [roles, setRoles] = useState<Role[]>([]);
  const [loading, setLoading] = useState(true);
  const [toast, setToast] = useState<{ t: string; m: string } | null>(null);
  const [q, setQ] = useState("");

  // 弹窗
  const [modal, setModal] = useState<
    | { kind: "edit"; form: FormState }
    | { kind: "delete"; id: number; name: string }
    | { kind: "roles"; item: AppFull }
    | null
  >(null);
  const [saving, setSaving] = useState(false);

  const filtered = useMemo(() => {
    const kw = q.trim().toLowerCase();
    if (!kw) return items;
    return items.filter(
      (a) =>
        a.name.toLowerCase().includes(kw) ||
        (a.app_code || "").toLowerCase().includes(kw) ||
        (a.description || "").toLowerCase().includes(kw) ||
        (a.category || "").toLowerCase().includes(kw) ||
        a.url.toLowerCase().includes(kw)
    );
  }, [items, q]);

  const showToast = (t: string, m: string) => {
    setToast({ t, m });
    setTimeout(() => setToast(null), 2600);
  };

  const reload = async () => {
    try {
      const [apps, currentRoles] = await Promise.all([
        api.get<AppFull[]>("/api/apps/all"),
        api.get<Role[]>("/api/v1/iam/roles"),
      ]);
      setItems(apps);
      setRoles(currentRoles);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    reload();
  }, []);

  const openNew = () => setModal({ kind: "edit", form: { ...EMPTY_FORM } });
  const openEdit = (a: AppFull) =>
    setModal({
      kind: "edit",
      form: {
        id: a.id,
        app_code: a.app_code || "",
        name: a.name,
        url: a.url,
        icon: a.icon || "📦",
        description: a.description || "",
        category: a.category || "",
        health_check_url: a.health_check_url || "",
        health_check_enabled: a.health_check_enabled !== false,
        open_mode: (a.open_mode as any) || "new_tab",
        sort_order: a.sort_order,
        enabled: a.enabled,
        role_ids: a.iam_role_ids || (a.roles || []).map((r) => r.id),
      },
    });

  const save = async (form: FormState, iconFile?: File | null) => {
    setSaving(true);
    try {
      const payload = {
        app_code: form.app_code.trim(),
        name: form.name,
        url: form.url,
        icon: form.icon || "📦",
        description: form.description || undefined,
        category: form.category || undefined,
        health_check_url: form.health_check_url.trim() || null,
        health_check_enabled: form.health_check_enabled,
        open_mode: form.open_mode,
        sort_order: Number(form.sort_order) || 0,
        enabled: form.enabled,
      };
      if (form.id) {
        await api.put(`/api/apps/${form.id}`, payload);
        showToast("success", "应用已更新");
      } else {
        const created = await api.post<AppFull>("/api/apps", {
          ...payload,
          iam_role_ids: form.role_ids,
        });
        if (iconFile && created) {
          try {
            const data = new FormData();
            data.append("file", iconFile);
            await api.upload(`/api/apps/${created.id}/icon`, data);
          } catch (error) {
            showToast(
              "danger",
              `应用已创建，但图标上传失败：${
                error instanceof HttpError ? error.message : "请稍后重试"
              }`
            );
            setModal(null);
            await reload();
            return;
          }
        }
        if (form.role_ids.length >= 0 && created) {
          // 已经在 create 时支持 role_ids，不必再请求
        }
        showToast("success", "应用已创建");
      }
      setModal(null);
      await reload();
    } catch (e) {
      showToast("danger", e instanceof HttpError ? e.message : "保存失败");
    } finally {
      setSaving(false);
    }
  };

  const saveRoles = async (item: AppFull, roleIds: number[]) => {
    await api.put(`/api/apps/${item.id}/roles`, {
      iam_role_ids: roleIds,
    });
    showToast("success", "应用角色配置已更新");
    setModal(null);
    await reload();
  };

  const remove = async (id: number) => {
    setSaving(true);
    try {
      await api.delete(`/api/apps/${id}`);
      showToast("success", "已删除");
      setModal(null);
      await reload();
    } catch (e) {
      showToast("danger", e instanceof HttpError ? e.message : "删除失败");
    } finally {
      setSaving(false);
    }
  };

  const openApp = (app: AppFull) => {
    if (!app.enabled || !app.url) return;
    void api
      .post(
        "/api/analytics/app-access",
        { app_id: app.id, path: "/app-center/manage-apps" },
        { keepalive: true }
      )
      .catch(() => undefined);
    if (app.open_mode === "embedded") {
      window.location.href = `/apps/${app.id}`;
    } else if (app.open_mode === "self") {
      window.location.href = app.url;
    } else {
      window.open(app.url, "_blank", "noopener,noreferrer");
    }
  };

  return (
    <div className="space-y-5 animate-fade-in">
      <HeaderBar
        count={items.length}
        onNew={openNew}
        q={q}
        setQ={setQ}
      />

      <div className="panel hud overflow-hidden">
        <div
          className="admin-table-scroll"
          role="region"
          aria-label="应用列表，可横向和纵向滚动"
          tabIndex={0}
        >
          <table className="table admin-table apps-table">
            <colgroup>
              <col style={{ width: 72 }} />
              <col style={{ width: 260 }} />
              <col style={{ width: 260 }} />
              <col style={{ width: 150 }} />
              <col style={{ width: 120 }} />
              <col style={{ width: 96 }} />
              <col style={{ width: 150 }} />
              <col style={{ width: 280 }} />
              <col style={{ width: 350 }} />
            </colgroup>
            <thead>
              <tr>
                <th scope="col">图标</th>
                <th scope="col">应用名称</th>
                <th scope="col">URL</th>
                <th scope="col">分类</th>
                <th scope="col">打开方式</th>
                <th scope="col">排序</th>
                <th scope="col">状态</th>
                <th scope="col">可见角色</th>
                <th scope="col" className="table-action-cell text-right">操作</th>
              </tr>
            </thead>
            <tbody>
              {loading && (
                <tr>
                  <td colSpan={9} className="py-10 text-center" style={{ color: "var(--text-muted)" }}>
                    <Loader2 className="w-5 h-5 inline-block mr-2 align-[-2px] animate-spin" />
                    正在加载…
                  </td>
                </tr>
              )}
              {!loading && filtered.length === 0 && (
                <tr>
                  <td colSpan={9} className="py-10 text-center" style={{ color: "var(--text-muted)" }}>
                    <Blocks className="w-8 h-8 mx-auto mb-2 opacity-60" />
                    {q ? "没有匹配的应用" : "暂无应用，点击右上角新增"}
                  </td>
                </tr>
              )}
              {!loading &&
                filtered.map((a) => (
                  <tr key={a.id}>
                    <td>
                      <AppIcon
                        icon={a.icon}
                        name={a.name}
                        className="app-icon-preview w-10 h-10 rounded-lg"
                      />
                    </td>
                    <td>
                      <div className="font-medium truncate" title={a.name}>{a.name}</div>
                      <div className="text-xs mt-0.5">
                        {a.app_code ? (
                          <code style={{ color: "var(--accent-primary)" }}>{a.app_code}</code>
                        ) : (
                          <span style={{ color: "var(--accent-warn)" }}>未登记应用编码</span>
                        )}
                      </div>
                      {a.description && (
                        <div className="text-xs mt-0.5 truncate" title={a.description} style={{ color: "var(--text-muted)" }}>
                          {a.description}
                        </div>
                      )}
                    </td>
                    <td className="max-w-[260px] truncate" title={a.url}>
                      <a
                        href={a.url}
                        target="_blank"
                        rel="noreferrer noopener"
                        style={{ color: "var(--accent-primary)" }}
                      >
                        {a.url}
                      </a>
                    </td>
                    <td>{a.category ? <span className="badge">{a.category}</span> : <span style={{color:"var(--text-muted)"}}>—</span>}</td>
                    <td>
                      <span className={`badge ${a.open_mode === "self" ? "warn" : "primary"}`}>
                        {a.open_mode === "self" ? "当前页跳转" : "新标签页"}
                      </span>
                    </td>
                    <td>{a.sort_order}</td>
                    <td>
                      <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
                        {a.enabled ? (
                          <span className="badge success">已启用</span>
                        ) : (
                          <span className="badge danger">已禁用</span>
                        )}
                        <span
                          className={`app-health app-health-${a.health_status || "unknown"}`}
                          title={[
                            a.health_error,
                            a.health_latency_ms != null
                              ? `${a.health_latency_ms}ms`
                              : null,
                          ]
                            .filter(Boolean)
                            .join(" · ")}
                        >
                          <i />
                          {appHealthLabel(a.health_status)}
                        </span>
                      </div>
                    </td>
                    <td>
                      <ResponsiveRoleTags
                        roles={a.roles || []}
                        emptyLabel="未配置角色"
                      />
                    </td>
                    <td className="table-action-cell text-right whitespace-nowrap">
                      <button
                        type="button"
                        onClick={() => openApp(a)}
                        disabled={!a.enabled}
                        className="btn-ghost !py-1.5 !px-3 text-xs mr-1"
                        title={a.enabled ? "打开应用" : "应用已停用"}
                      >
                        <Monitor className="w-3.5 h-3.5" /> 打开
                      </button>
                      <button
                        type="button"
                        onClick={() => setModal({ kind: "roles", item: a })}
                        className="btn-primary !py-1.5 !px-3 text-xs mr-1"
                      >
                        <SlidersHorizontal className="w-3.5 h-3.5" /> 配置角色
                      </button>
                      <button
                        type="button"
                        onClick={() => openEdit(a)}
                        className="btn-ghost !py-1.5 !px-3 text-xs mr-1"
                      >
                        <Pencil className="w-3.5 h-3.5" /> 编辑
                      </button>
                      <button
                        type="button"
                        onClick={() => setModal({ kind: "delete", id: a.id, name: a.name })}
                        className="btn-ghost !py-1.5 !px-3 text-xs"
                        style={{ color: "var(--accent-danger)", borderColor: "color-mix(in srgb, var(--accent-danger) 35%, transparent)" }}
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

      {/* Edit Modal */}
      {modal?.kind === "edit" && (
        <EditModal
          roles={roles}
          form={modal.form}
          saving={saving}
          onClose={() => !saving && setModal(null)}
          onSubmit={save}
        />
      )}

      {modal?.kind === "roles" && (
        <RoleAccessModal
          title="配置应用可见角色"
          resourceName={modal.item.name}
          roles={roles}
          initialRoleIds={modal.item.iam_role_ids || modal.item.roles.map((r) => r.id)}
          onClose={() => setModal(null)}
          onSave={(roleIds) => saveRoles(modal.item, roleIds)}
        />
      )}

      {/* Delete confirm */}
      {modal?.kind === "delete" && (
        <ConfirmModal
          title="删除应用"
          body={`确定要删除应用「${modal.name}」吗？该操作无法恢复。`}
          confirmText="删除"
          danger
          saving={saving}
          onClose={() => !saving && setModal(null)}
          onConfirm={() => remove(modal.id)}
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
// 子组件：表头
// =============================================================
function HeaderBar({
  count,
  onNew,
  q,
  setQ,
}: {
  count: number;
  onNew: () => void;
  q: string;
  setQ: (s: string) => void;
}) {
  return (
    <div className="flex flex-col md:flex-row md:items-end md:justify-between gap-3">
      <div>
        <h1 className="page-title">应用管理</h1>
        <div className="page-subtitle">
          注册 / 编辑企业子系统（OA / ERP / BI 等），配置跳转 URL 与可见角色。
          共 <b>{count}</b> 个已注册应用。
        </div>
      </div>
      <div className="flex gap-2">
        <SearchInput
          value={q}
          onValueChange={setQ}
          containerClassName="!w-64 max-w-full"
          placeholder="搜索名称 / 编码 / URL / 描述"
          aria-label="搜索应用管理列表"
        />
        <button type="button" className="btn-primary" onClick={onNew}>
          <Plus className="w-4 h-4" /> 新增应用
        </button>
      </div>
    </div>
  );
}

function appHealthLabel(status?: string | null): string {
  return {
    healthy: "正常",
    degraded: "响应慢",
    down: "不可用",
    disabled: "未检查",
    unknown: "未检测",
  }[status || "unknown"] || "未检测";
}

// =============================================================
// 子组件：编辑弹窗
// =============================================================
function EditModal({
  roles,
  form: init,
  saving,
  onClose,
  onSubmit,
}: {
  roles: Role[];
  form: FormState;
  saving: boolean;
  onClose: () => void;
  onSubmit: (f: FormState, iconFile?: File | null) => Promise<void>;
}) {
  const [form, setForm] = useState<FormState>(init);
  const [uploadingIcon, setUploadingIcon] = useState(false);
  const [compressingIcon, setCompressingIcon] = useState(false);
  const [uploadProgress, setUploadProgress] = useState<number | null>(null);
  const [pendingIconFile, setPendingIconFile] = useState<File | null>(null);
  const [pendingIconPreview, setPendingIconPreview] = useState<string | null>(null);
  const [iconError, setIconError] = useState<string | null>(null);
  const [iconNotice, setIconNotice] = useState<string | null>(null);
  const [iconLibraryOpen, setIconLibraryOpen] = useState(false);
  const [iconPreviewOpen, setIconPreviewOpen] = useState(false);
  const [iconLibraryTab, setIconLibraryTab] = useState<"linear" | "emoji">(
    "linear"
  );
  const [iconSearch, setIconSearch] = useState("");
  const [iconLibraryPage, setIconLibraryPage] = useState(1);
  const iconInputRef = useRef<HTMLInputElement>(null);
  const set = <K extends keyof FormState>(k: K, v: FormState[K]) =>
    setForm((f) => ({ ...f, [k]: v }));
  const toggleRole = (id: number) =>
    setForm((f) => ({
      ...f,
      role_ids: f.role_ids.includes(id)
        ? f.role_ids.filter((x) => x !== id)
        : [...f.role_ids, id],
    }));

  const canSubmit =
    !!form.app_code.trim() && !!form.name.trim() && !!form.url.trim();
  const storedIcon = (form.icon || "").trim();
  const imageIcon = pendingIconPreview || (isImageIconValue(storedIcon) ? storedIcon : null);
  const builtinIcon = builtinAppIcon(storedIcon);
  const emojiIcon =
    !imageIcon && !builtinIcon && storedIcon && storedIcon !== "📦" ? storedIcon : null;
  const hasVisualIcon = Boolean(imageIcon || builtinIcon || emojiIcon);
  const selectedBuiltinName = builtinIcon?.label || null;
  const iconDisplayName = imageIcon
    ? pendingIconPreview
      ? "待上传图片"
      : "自定义图片"
    : selectedBuiltinName || emojiIcon || "选择图标";
  const iconDisplayKind = imageIcon
    ? pendingIconPreview
      ? "保存后上传到 OSS"
      : "OSS 图片"
    : builtinIcon
    ? "内置线性图标"
    : emojiIcon
    ? "Emoji 图标"
    : "内置图标 / 上传图片";
  const iconLibraryQuery = iconSearch.trim().toLowerCase();
  const filteredLinearIcons = useMemo(
    () =>
      BUILTIN_APP_ICONS.filter((item) => {
        if (!iconLibraryQuery) return true;
        return (
          item.label.toLowerCase().includes(iconLibraryQuery) ||
          item.token.toLowerCase().includes(iconLibraryQuery)
        );
      }),
    [iconLibraryQuery]
  );
  const filteredEmojiIcons = useMemo(
    () =>
      BUILTIN_EMOJI_CATALOG.filter((item) => {
        if (!iconLibraryQuery) return true;
        return (
          item.name.toLowerCase().includes(iconLibraryQuery) ||
          item.icon.includes(iconLibraryQuery)
        );
      }),
    [iconLibraryQuery]
  );
  const emojiTotalPages = Math.max(
    1,
    Math.ceil(filteredEmojiIcons.length / ICON_LIBRARY_PAGE_SIZE)
  );
  const emojiPage = Math.min(iconLibraryPage, emojiTotalPages);
  const pagedEmojiIcons = filteredEmojiIcons.slice(
    (emojiPage - 1) * ICON_LIBRARY_PAGE_SIZE,
    emojiPage * ICON_LIBRARY_PAGE_SIZE
  );

  useEffect(
    () => () => {
      if (pendingIconPreview) URL.revokeObjectURL(pendingIconPreview);
    },
    [pendingIconPreview]
  );

  const validateIconFile = (file: File): string | null => {
    const ext = file.name.split(".").pop()?.toLowerCase() || "";
    if (!["png", "jpg", "jpeg", "gif", "webp"].includes(ext)) {
      return "只支持 PNG / JPG / GIF / WebP 图片";
    }
    return null;
  };

  const uploadIconFile = async (file: File) => {
    const validation = validateIconFile(file);
    if (validation) {
      setIconError(validation);
      return;
    }
    setIconError(null);
    setIconNotice(null);

    let uploadFile = file;
    let wasCompressed = false;
    if (file.size > IMAGE_UPLOAD_LIMIT_BYTES) {
      setCompressingIcon(true);
      try {
        const prepared = await prepareImageForUpload(file);
        uploadFile = prepared.file;
        wasCompressed = prepared.compressed;
      } catch (error) {
        setIconError(
          error instanceof Error
            ? error.message
            : "图片自动压缩失败，请更换其他图片后重试"
        );
        return;
      } finally {
        setCompressingIcon(false);
      }
    }

    if (!form.id) {
      setPendingIconFile(uploadFile);
      setPendingIconPreview(URL.createObjectURL(uploadFile));
      if (wasCompressed) {
        setIconNotice("图片超过 2MB，已经自动压缩上传");
      }
      return;
    }
    setUploadingIcon(true);
    setUploadProgress(8);
    const timer = window.setInterval(() => {
      setUploadProgress((current) =>
        current === null ? current : Math.min(90, current + 12)
      );
    }, 120);
    try {
      const data = new FormData();
      data.append("file", uploadFile);
      const result = await api.upload<{ icon: string }>(
        `/api/apps/${form.id}/icon`,
        data
      );
      set("icon", result.icon);
      setUploadProgress(100);
      if (wasCompressed) {
        setIconNotice("图片超过 2MB，已经自动压缩上传");
      }
    } catch (error) {
      setIconError(
        error instanceof HttpError ? error.message : "应用图标上传失败"
      );
    } finally {
      window.clearInterval(timer);
      setUploadingIcon(false);
      window.setTimeout(() => setUploadProgress(null), 240);
    }
  };

  const uploadIcon = (event: React.ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (file) void uploadIconFile(file);
  };

  const selectBuiltinIcon = (token: string) => {
    setPendingIconFile(null);
    setPendingIconPreview(null);
    set("icon", token);
    setIconError(null);
    setIconNotice(null);
    setIconLibraryOpen(false);
  };

  const selectEmojiIcon = (icon: string) => {
    setPendingIconFile(null);
    setPendingIconPreview(null);
    set("icon", icon);
    setIconError(null);
    setIconNotice(null);
    setIconLibraryOpen(false);
  };

  const openIconLibrary = () => {
    setIconLibraryOpen(true);
    setIconSearch("");
    setIconLibraryPage(1);
  };

  const changeIconLibraryTab = (tab: "linear" | "emoji") => {
    setIconLibraryTab(tab);
    setIconSearch("");
    setIconLibraryPage(1);
  };

  return (
    <div className="modal-mask" onClick={onClose}>
      <div className="modal-body app-edit-modal !max-w-[960px]" onClick={(e) => e.stopPropagation()}>
        <div className="app-edit-head">
          <div>
            <h3 className="text-lg font-semibold" style={{ color: "var(--text-primary)" }}>
            {form.id ? "编辑应用" : "新增应用"}
            </h3>
            <div className="text-xs mt-1" style={{ color: "var(--text-muted)" }}>
              应用编码为全局唯一权限命名空间；角色配置使用列表中的独立按钮。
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

        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (canSubmit) onSubmit(form, pendingIconFile);
          }}
          className="app-edit-form"
        >
          <section className="app-edit-section">
            <div className="app-edit-section-head">
              <span>01</span>
              <div>
                <strong>基础信息</strong>
                <small>应用身份、访问入口与展示内容</small>
              </div>
            </div>

            <div className="app-edit-basic-grid">
              <div className="app-edit-icon-upload-area">
                <label className="label">应用图标 *</label>
                <button
                  type="button"
                  className="app-icon-selector"
                  onClick={openIconLibrary}
                  disabled={uploadingIcon || compressingIcon}
                  aria-label="选择应用图标"
                >
                  <span className="app-icon-selector-slot">
                    {imageIcon ? (
                      <img src={imageIcon} alt="" />
                    ) : null}
                    {builtinIcon ? (
                      <BuiltinAppIcon
                        token={storedIcon}
                        name={form.name || "应用"}
                        className="app-icon-selector-glyph"
                      />
                    ) : null}
                    {emojiIcon ? (
                      <span className="app-icon-selector-emoji">{emojiIcon}</span>
                    ) : null}
                    {!hasVisualIcon ? <ImageUp aria-hidden /> : null}
                  </span>
                  <span className="app-icon-selector-copy">
                    <strong>{iconDisplayName}</strong>
                    <small>{iconDisplayKind}</small>
                  </span>
                  <ChevronRight aria-hidden />
                </button>

                <button
                  type="button"
                  className={`app-icon-preview-card ${
                    hasVisualIcon ? "has-icon" : "is-empty"
                  }`}
                  onClick={() => {
                    if (
                      hasVisualIcon &&
                      !uploadingIcon &&
                      !compressingIcon
                    ) {
                      setIconPreviewOpen(true);
                    }
                  }}
                  disabled={
                    !hasVisualIcon || uploadingIcon || compressingIcon
                  }
                  aria-label={
                    hasVisualIcon ? "放大查看应用图标" : "选择图标后可查看预览"
                  }
                >
                  {!hasVisualIcon ? (
                    <span className="app-icon-preview-empty">
                      <ImageUp aria-hidden />
                      <small>选择图标后显示预览</small>
                    </span>
                  ) : null}
                  {imageIcon ? (
                    <img
                      className="app-icon-preview-image"
                      src={imageIcon}
                      alt="应用图标预览"
                    />
                  ) : null}
                  {builtinIcon ? (
                    <BuiltinAppIcon
                      token={storedIcon}
                      name={form.name || "应用"}
                      className="app-icon-preview-glyph"
                    />
                  ) : null}
                  {emojiIcon ? (
                    <span className="app-icon-preview-emoji">{emojiIcon}</span>
                  ) : null}
                  {hasVisualIcon && !uploadingIcon && !compressingIcon ? (
                    <span className="app-icon-preview-eye">
                      <Eye aria-hidden />
                      <small>查看详情</small>
                    </span>
                  ) : null}
                  {compressingIcon ? (
                    <span className="app-icon-preview-loading">
                      <strong>压缩中…</strong>
                      <i>
                        <b style={{ width: "62%" }} />
                      </i>
                    </span>
                  ) : null}
                  {uploadingIcon ? (
                    <span className="app-icon-preview-loading">
                      <strong>{Math.round(uploadProgress || 0)}%</strong>
                      <i>
                        <b
                          style={{
                            width: `${Math.max(4, uploadProgress || 0)}%`,
                          }}
                        />
                      </i>
                    </span>
                  ) : null}
                </button>

                {iconError ? (
                  <div className="app-edit-icon-error">{iconError}</div>
                ) : null}
                {iconNotice ? (
                  <div className="app-edit-icon-notice">{iconNotice}</div>
                ) : null}
                <input
                  ref={iconInputRef}
                  type="file"
                  accept="image/png,image/jpeg,image/gif,image/webp"
                  className="hidden"
                  onChange={uploadIcon}
                />
              </div>

              <div className="app-edit-fields-grid">
                <div className="app-edit-field">
                  <label className="label">应用编码 *</label>
                  <input
                    className="input font-mono"
                    required
                    pattern="^[a-z][a-z0-9_-]{0,63}$"
                    value={form.app_code}
                    onChange={(e) => set("app_code", e.target.value.toLowerCase())}
                    placeholder="例如：crm、yy021、wms"
                  />
                  <div className="app-edit-help">
                    作为权限点命名空间；存在权限点后不可修改。
                  </div>
                </div>
                <div className="app-edit-field">
                  <label className="label">名称 *</label>
                  <input
                    className="input"
                    required
                    value={form.name}
                    onChange={(e) => set("name", e.target.value)}
                    placeholder="例如：OA系统"
                  />
                </div>
                <div className="app-edit-field is-wide">
                  <label className="label">访问 URL *</label>
                  <input
                    className="input"
                    required
                    type="url"
                    value={form.url}
                    onChange={(e) => set("url", e.target.value)}
                    placeholder="http://192.168.0.193:8080"
                  />
                </div>
                <div className="app-edit-field is-wide">
                  <label className="label">描述</label>
                  <textarea
                    className="textarea"
                    rows={2}
                    value={form.description}
                    onChange={(e) => set("description", e.target.value)}
                    placeholder="简单介绍一下这个系统"
                  />
                </div>
              </div>
            </div>
          </section>

          <section className="app-edit-section">
            <div className="app-edit-section-head">
              <span>02</span>
              <div>
                <strong>运行配置</strong>
                <small>分类、打开方式、健康检查与启用状态</small>
              </div>
            </div>

            <div className="app-edit-config-grid">
              <div className="app-edit-field is-span-2">
                <label className="label">健康检查地址（可选）</label>
                <input
                  className="input"
                  type="url"
                  value={form.health_check_url}
                  onChange={(e) => set("health_check_url", e.target.value)}
                  placeholder="留空时检查应用 URL，例如 http://192.168.0.193:7800/api/health"
                />
                <div className="app-edit-help">
                  由门户后端定时探测并缓存到 Redis，不从浏览器直接访问。
                </div>
              </div>

              <div className="app-edit-switches">
                <label>
                  <input
                    type="checkbox"
                    checked={form.enabled}
                    onChange={(e) => set("enabled", e.target.checked)}
                  />
                  <span>
                    <strong>启用应用</strong>
                    <small>对已授权角色可见</small>
                  </span>
                </label>
                <label>
                  <input
                    type="checkbox"
                    checked={form.health_check_enabled}
                    onChange={(e) => set("health_check_enabled", e.target.checked)}
                  />
                  <span>
                    <strong>后台健康检查</strong>
                    <small>定时探测应用状态</small>
                  </span>
                </label>
              </div>

              <div className="app-edit-field">
                <label className="label">分类</label>
                <input
                  className="input"
                  value={form.category}
                  onChange={(e) => set("category", e.target.value)}
                  placeholder="办公 / 数据 / 运维"
                />
              </div>
              <div className="app-edit-field">
                <label className="label">打开方式</label>
                <select
                  className="select"
                  value={form.open_mode}
                  onChange={(e) =>
                    set(
                      "open_mode",
                      e.target.value as "new_tab" | "self" | "embedded"
                    )
                  }
                >
                  <option value="new_tab">新标签页打开（推荐）</option>
                  <option value="embedded">门户内嵌</option>
                  <option value="self">当前页跳转</option>
                </select>
              </div>
              <div className="app-edit-field">
                <label className="label">排序（越小越靠前）</label>
                <input
                  type="number"
                  className="input"
                  value={form.sort_order}
                  onChange={(e) => set("sort_order", Number(e.target.value) || 0)}
                />
              </div>
            </div>
          </section>

          {!form.id && <div className="app-edit-roles">
            <div className="flex items-center justify-between gap-2 mb-1.5">
              <label className="label !mb-0">首次创建可见角色（可选）</label>
              <span className="text-[11px]" style={{ color: "var(--text-muted)" }}>
                已选择 {form.role_ids.length} 个
              </span>
            </div>
            <div
              className="grid max-h-60 grid-cols-1 gap-2 overflow-auto rounded-lg p-3 sm:grid-cols-2"
              style={{ border: "1px solid var(--border-color)", background: "var(--bg-surface-2)" }}
            >
              {roles.length === 0 ? (
                <span style={{ color: "var(--text-muted)" }}>暂无角色</span>
              ) : (
                roles.map((r) => {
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
                          {r.role_code}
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
                })
              )}
            </div>
          </div>}

          <div className="app-edit-actions">
            <button
              type="button"
              className="btn-ghost"
              onClick={onClose}
              disabled={saving}
            >
              取消
            </button>
            <button
              type="submit"
              className="btn-primary"
              disabled={!canSubmit || saving}
            >
              {saving ? <Loader2 className="w-4 h-4 animate-spin" /> : null}
              {saving ? "保存中…" : "保存"}
            </button>
          </div>
        </form>

        {iconPreviewOpen ? (
          <div
            className="app-icon-detail-mask"
            onClick={() => setIconPreviewOpen(false)}
          >
            <section
              className="app-icon-detail-dialog"
              role="dialog"
              aria-modal="true"
              aria-label="应用图标详情"
              onClick={(event) => event.stopPropagation()}
            >
              <header className="app-icon-detail-head">
                <div>
                  <h3>图标预览</h3>
                  <p>{iconDisplayName}</p>
                </div>
                <button
                  type="button"
                  className="btn-ghost !p-2"
                  onClick={() => setIconPreviewOpen(false)}
                  aria-label="关闭图标预览"
                >
                  <X className="w-4 h-4" />
                </button>
              </header>
              <div className="app-icon-detail-stage">
                {imageIcon ? (
                  <img src={imageIcon} alt={iconDisplayName} />
                ) : null}
                {builtinIcon ? (
                  <BuiltinAppIcon
                    token={storedIcon}
                    name={iconDisplayName}
                    className="app-icon-detail-glyph"
                  />
                ) : null}
                {emojiIcon ? (
                  <span className="app-icon-detail-emoji">{emojiIcon}</span>
                ) : null}
              </div>
              <footer className="app-icon-detail-foot">
                <span>{iconDisplayKind}</span>
                <small>该图标将用于应用列表、工作台与最近访问</small>
              </footer>
            </section>
          </div>
        ) : null}

        {iconLibraryOpen ? (
          <div
            className="app-icon-library-mask"
            onClick={() => setIconLibraryOpen(false)}
          >
            <section
              className="app-icon-library-dialog"
              role="dialog"
              aria-modal="true"
              aria-label="选择内置应用图标"
              onClick={(event) => event.stopPropagation()}
            >
              <header className="app-icon-library-head">
                <div>
                  <h3>选择内置图标</h3>
                  <p>统一线性图标与常用 Emoji，支持搜索、翻页和自定义上传。</p>
                </div>
                <button
                  type="button"
                  className="btn-ghost !p-2"
                  onClick={() => setIconLibraryOpen(false)}
                  aria-label="关闭内置图标选择"
                >
                  <X className="w-4 h-4" />
                </button>
              </header>

              <div className="app-icon-library-toolbar">
                <div
                  className="app-icon-library-tabs"
                  role="tablist"
                  aria-label="图标类型"
                >
                  <button
                    type="button"
                    role="tab"
                    aria-selected={iconLibraryTab === "linear"}
                    className={iconLibraryTab === "linear" ? "is-active" : ""}
                    onClick={() => changeIconLibraryTab("linear")}
                  >
                    线性图标
                    <span>{BUILTIN_APP_ICONS.length}</span>
                  </button>
                  <button
                    type="button"
                    role="tab"
                    aria-selected={iconLibraryTab === "emoji"}
                    className={iconLibraryTab === "emoji" ? "is-active" : ""}
                    onClick={() => changeIconLibraryTab("emoji")}
                  >
                    Emoji
                    <span>{BUILTIN_EMOJI_CATALOG.length}</span>
                  </button>
                </div>
                <label className="app-icon-library-search">
                  <Search aria-hidden />
                  <input
                    type="search"
                    value={iconSearch}
                    onChange={(event) => {
                      setIconSearch(event.target.value);
                      setIconLibraryPage(1);
                    }}
                    placeholder={
                      iconLibraryTab === "emoji"
                        ? "搜索 Emoji 名称或字符"
                        : "搜索线性图标"
                    }
                    aria-label="搜索内置图标"
                  />
                </label>
              </div>

              {iconLibraryTab === "linear" ? (
                <div className="app-icon-library-grid">
                  {filteredLinearIcons.map((item) => {
                    const active = storedIcon === item.token;
                    return (
                      <button
                        key={item.token}
                        type="button"
                        title={item.label}
                        aria-label={item.label}
                        className={`app-icon-library-option ${
                          active ? "is-active" : ""
                        }`}
                        onClick={() => selectBuiltinIcon(item.token)}
                      >
                        <BuiltinAppIcon
                          token={item.token}
                          name={item.label}
                          className="app-icon-library-glyph"
                        />
                        {active ? <i aria-hidden /> : null}
                      </button>
                    );
                  })}
                  {filteredLinearIcons.length === 0 ? (
                    <div className="app-icon-library-empty">
                      没有找到匹配的线性图标
                    </div>
                  ) : null}
                  <button
                    type="button"
                    className="app-icon-library-option is-upload"
                    onClick={() => {
                      iconInputRef.current?.click();
                      setIconLibraryOpen(false);
                    }}
                  >
                    <Plus aria-hidden />
                    <small>上传</small>
                  </button>
                </div>
              ) : (
                <>
                  <div className="app-icon-library-grid">
                    {pagedEmojiIcons.map((item) => {
                      const active =
                        storedIcon === item.icon && !imageIcon;
                      return (
                        <button
                          key={`${item.icon}-${item.name}`}
                          type="button"
                          title={item.name}
                          aria-label={item.name}
                          className={`app-icon-library-option is-emoji ${
                            active ? "is-active" : ""
                          }`}
                          onClick={() => selectEmojiIcon(item.icon)}
                        >
                          <span>{item.icon}</span>
                          {active ? <i aria-hidden /> : null}
                        </button>
                      );
                    })}
                    {pagedEmojiIcons.length === 0 ? (
                      <div className="app-icon-library-empty">
                        没有找到匹配的 Emoji
                      </div>
                    ) : null}
                    <button
                      type="button"
                      className="app-icon-library-option is-upload"
                      onClick={() => {
                        iconInputRef.current?.click();
                        setIconLibraryOpen(false);
                      }}
                    >
                      <Plus aria-hidden />
                      <small>上传</small>
                    </button>
                  </div>
                  <div className="app-icon-library-pagination">
                    <button
                      type="button"
                      disabled={emojiPage <= 1}
                      onClick={() =>
                        setIconLibraryPage((current) => Math.max(1, current - 1))
                      }
                    >
                      <ChevronLeft />
                      上一页
                    </button>
                    <span>
                      第 <b>{emojiPage}</b> / {emojiTotalPages} 页
                      <small>共 {filteredEmojiIcons.length} 个</small>
                    </span>
                    <button
                      type="button"
                      disabled={emojiPage >= emojiTotalPages}
                      onClick={() =>
                        setIconLibraryPage((current) =>
                          Math.min(emojiTotalPages, current + 1)
                        )
                      }
                    >
                      下一页
                      <ChevronRight />
                    </button>
                  </div>
                </>
              )}

              <footer className="app-icon-library-foot">
                <span>
                  当前选中：
                  <b>
                    {selectedBuiltinName ||
                      (imageIcon
                        ? "自定义图片"
                        : emojiIcon
                        ? `Emoji ${emojiIcon}`
                        : "未选择")}
                  </b>
                </span>
                <button
                  type="button"
                  className="btn-ghost"
                  onClick={() => setIconLibraryOpen(false)}
                >
                  取消
                </button>
              </footer>
            </section>
          </div>
        ) : null}
      </div>
    </div>
  );
}

// =============================================================
// 子组件：通用确认弹窗
// =============================================================
function ConfirmModal({
  title,
  body,
  confirmText = "确定",
  danger,
  saving,
  onClose,
  onConfirm,
}: {
  title: string;
  body: React.ReactNode;
  confirmText?: string;
  danger?: boolean;
  saving: boolean;
  onClose: () => void;
  onConfirm: () => void;
}) {
  return (
    <div className="modal-mask" onClick={onClose}>
      <div className="modal-body !max-w-[420px]" onClick={(e) => e.stopPropagation()}>
        <div className="flex items-center justify-between mb-3">
          <h3 className="text-lg font-semibold" style={{ color: "var(--text-primary)" }}>{title}</h3>
          <button type="button" className="btn-ghost !p-2" onClick={onClose} disabled={saving}>
            <X className="w-4 h-4" />
          </button>
        </div>
        <div className="text-sm mb-5" style={{ color: "var(--text-secondary)" }}>{body}</div>
        <div className="flex justify-end gap-2">
          <button type="button" className="btn-ghost" onClick={onClose} disabled={saving}>取消</button>
          <button
            type="button"
            className={danger ? "btn-danger" : "btn-primary"}
            onClick={onConfirm}
            disabled={saving}
          >
            {saving ? <Loader2 className="w-4 h-4 animate-spin inline" /> : null}
            {confirmText}
          </button>
        </div>
      </div>
    </div>
  );
}
