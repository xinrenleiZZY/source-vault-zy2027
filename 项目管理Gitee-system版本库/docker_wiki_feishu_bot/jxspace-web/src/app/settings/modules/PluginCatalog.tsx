"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { ModuleInfo, ModulesResponse } from "@/lib/module-api";
import { useAccountAdminToken } from "@/lib/use-account-admin-token";

interface Actor {
  portal_uid?: string;
  username?: string;
  display_name?: string;
  tenant_id?: string;
  tenant_code?: string;
}

interface PluginSource {
  id: string;
  name?: string;
  department?: string;
  description?: string;
  icon?: string;
  category?: string;
  tags?: string[];
  author?: string;
  homepage?: string;
  version?: string;
  plugin_type?: "service" | "task";
  owner?: string;
  created_by?: Actor;
  updated_by?: Actor;
  ui_mode?: "platform" | "iframe" | "external";
  page_path?: string;
  container_status?: string;
  registered?: boolean;
  active_release_id?: string | null;
  release_count?: number;
  source_kind?: string;
  source_metadata?: {
    source_kind?: string;
    created_by?: Actor;
    updated_by?: Actor;
  };
  error?: string;
}

interface RegisteredPlugin {
  id: string;
  name?: string;
  department?: string;
  description?: string;
  icon?: string;
  version?: string;
  pages?: Array<{ path?: string; label?: string }>;
  ui?: { mode?: string };
}

interface Marketplace {
  name?: string;
  source: string;
  git_ref: string;
  sparse_paths: string[];
  commit?: string;
  plugin_ids?: string[];
  synced_at?: string;
}

interface GitProxy {
  enabled: boolean;
  host: string;
  port: number;
  username: string;
  password_configured: boolean;
  updated_at?: string;
}

function messageFor(error: unknown, fallback: string) {
  const message = error instanceof Error ? error.message : fallback;
  if (message.includes("模块管理认证失败")) {
    return "发布管理 Token 不正确，请填写与服务端 JXSPACE_MODULE_ADMIN_TOKEN 相同的值。";
  }
  if (message.includes("尚未配置") && message.includes("TOKEN")) {
    return "服务端尚未配置 JXSPACE_MODULE_ADMIN_TOKEN。";
  }
  return message || fallback;
}

function actorName(actor?: Actor | null, fallback = "") {
  return (
    actor?.display_name ||
    actor?.username ||
    actor?.portal_uid ||
    fallback
  );
}

async function readJson(response: Response) {
  const payload = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(payload.detail || `HTTP ${response.status}`);
  }
  return payload;
}

function AppIcon({ icon, size = "md" }: { icon?: string; size?: "md" | "lg" }) {
  const value = (icon || "🧩").trim();
  const className =
    size === "lg" ? "h-14 w-14 rounded-2xl text-2xl" : "h-11 w-11 rounded-xl text-xl";
  if (value.startsWith("http://") || value.startsWith("https://")) {
    return (
      <span
        className={`flex ${className} shrink-0 items-center justify-center overflow-hidden`}
        style={{ backgroundColor: "var(--bg-tertiary)" }}
      >
        <img src={value} alt="" className="h-full w-full object-cover" />
      </span>
    );
  }
  return (
    <span
      className={`flex ${className} shrink-0 items-center justify-center`}
      style={{ backgroundColor: "var(--bg-tertiary)" }}
    >
      {value}
    </span>
  );
}

function statusLabel(value?: string) {
  const labels: Record<string, string> = {
    ok: "运行正常",
    degraded: "运行降级",
    down: "不可用",
    legacy: "旧实现",
    running: "容器运行中",
    not_created: "尚未创建容器",
    exited: "容器已停止",
    unavailable: "部署节点不可用",
  };
  return labels[value || ""] || value || "未知";
}

export default function PluginCatalog() {
  const [adminToken, setAdminToken] = useAccountAdminToken();
  const [modules, setModules] = useState<ModuleInfo[]>([]);
  const [sources, setSources] = useState<PluginSource[]>([]);
  const [registry, setRegistry] = useState<RegisteredPlugin[]>([]);
  const [marketplaces, setMarketplaces] = useState<Marketplace[]>([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [query, setQuery] = useState("");
  const [uploadOverwrite, setUploadOverwrite] = useState(false);
  const [addOpen, setAddOpen] = useState(false);
  const [marketOpen, setMarketOpen] = useState(false);
  const [proxyOpen, setProxyOpen] = useState(false);
  const [proxy, setProxy] = useState<GitProxy>({
    enabled: false,
    host: "",
    port: 0,
    username: "",
    password_configured: false,
  });
  const [proxyForm, setProxyForm] = useState({
    enabled: false,
    host: "",
    port: "8080",
    username: "",
    password: "",
    clear_password: false,
  });
  const [market, setMarket] = useState({
    name: "",
    source: "",
    git_ref: "main",
    sparse_paths: "",
    overwrite: false,
  });
  const zipRef = useRef<HTMLInputElement | null>(null);
  const folderRef = useRef<HTMLInputElement | null>(null);

  const load = useCallback(async () => {
    setError("");
    try {
      const [
        moduleResponse,
        sourceResponse,
        registryResponse,
        marketResponse,
        proxyResponse,
      ] =
        await Promise.all([
          fetch("/api/modules", { cache: "no-store" }),
          fetch("/api/plugin-sources", { cache: "no-store" }),
          fetch("/api/plugin-registry", { cache: "no-store" }),
          fetch("/api/plugin-marketplaces", { cache: "no-store" }),
          fetch("/api/plugin-git-proxy", { cache: "no-store" }),
        ]);
      const [
        modulePayload,
        sourcePayload,
        registryPayload,
        marketPayload,
        proxyPayload,
      ] =
        await Promise.all([
          readJson(moduleResponse),
          readJson(sourceResponse),
          readJson(registryResponse),
          readJson(marketResponse),
          readJson(proxyResponse),
        ]);
      setModules((modulePayload as ModulesResponse).modules || []);
      setSources(sourcePayload.modules || []);
      setRegistry(registryPayload.modules || []);
      setMarketplaces(marketPayload.marketplaces || []);
      const nextProxy = proxyPayload as GitProxy;
      setProxy(nextProxy);
      setProxyForm({
        enabled: Boolean(nextProxy.enabled),
        host: nextProxy.host || "",
        port: String(nextProxy.port || 8080),
        username: nextProxy.username || "",
        password: "",
        clear_password: false,
      });
    } catch (exc) {
      setError(messageFor(exc, "加载应用·插件失败"));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const sourceById = useMemo(
    () => new Map(sources.map((source) => [source.id, source])),
    [sources],
  );
  const publishedIds = useMemo(
    () => new Set(modules.map((module) => module.id)),
    [modules],
  );
  const unpublished = sources.filter(
    (source) =>
      !publishedIds.has(source.id) &&
      !registry.some((plugin) => plugin.id === source.id),
  );
  const normalizedQuery = query.trim().toLowerCase();
  const filteredPublished = modules.filter((module) => {
    if (!normalizedQuery) return true;
    const source = sourceById.get(module.id);
    return [
      module.name,
      module.description,
      module.department,
      module.id,
      source?.author,
      source?.owner,
      actorName(source?.created_by),
      actorName(source?.updated_by),
      ...(source?.tags || []),
    ]
      .filter(Boolean)
      .join(" ")
      .toLowerCase()
      .includes(normalizedQuery);
  });

  function adminHeaders(json = false): HeadersInit {
    const token = adminToken.trim();
    return {
      ...(json ? { "Content-Type": "application/json" } : {}),
      ...(token ? { "X-JXSpace-Admin-Token": token } : {}),
    };
  }

  function ensureToken() {
    if (adminToken.trim()) return true;
    setNotice("");
    setError("执行安装、更新或发布前，请先填写发布管理 Token。");
    return false;
  }

  async function installSource(source: PluginSource) {
    if (!ensureToken()) return;
    const platform = source.ui_mode === "platform";
    const route = (source.page_path || "").replace(/^\//, "");
    const warning = platform
      ? `平台将识别并同步页面源码到 jxspace-web/src/app/${route || "<route>"}。\n\n安装完成后会自动重建 jxspace-web；重建期间所有页面会显示维护加载页，完成后自动刷新。`
      : "该应用使用容器内页面，不需要重建 jxspace-web。";
    if (
      !window.confirm(
        `构建并安装「${source.name || source.id}」？\n\n${warning}`,
      )
    ) {
      return;
    }
    setBusy(true);
    setError("");
    setNotice(`正在构建并安装 ${source.name || source.id}...`);
    try {
      const response = await fetch(
        `/api/plugin-sources/${encodeURIComponent(source.id)}/install`,
        { method: "POST", headers: adminHeaders() },
      );
      const payload = await readJson(response);
      const sync = payload.frontend_sync || {};
      const rebuild = payload.frontend_rebuild || {};
      const warnings = Array.isArray(sync.warnings) ? sync.warnings : [];
      const copied = Array.isArray(sync.copied) ? sync.copied : [];
      if (rebuild.ok && rebuild.attempted) {
        setNotice(
          `✅ 应用已安装，platform 页面已同步并自动重建 jxspace-web。${warnings.length ? ` ${warnings.join("；")}` : ""}`,
        );
      } else if (sync.rebuild_required) {
        setNotice(
          `✅ 应用已安装${copied.length ? `，页面已同步到 src/app/${copied.join(", src/app/")}` : ""}。自动重建未完成${rebuild.error ? `：${rebuild.error}` : ""}。请手动执行 docker compose up -d --build jxspace-web。${warnings.length ? ` ${warnings.join("；")}` : ""}`,
        );
      } else {
        setNotice(
          `✅ ${payload.module?.name || source.name || source.id} 已安装；本次操作人和发布人已记录为当前登录账号，后续更新会保留原创建人。${warnings.join("；")}`,
        );
      }
      await load();
    } catch (exc) {
      setNotice("");
      setError(messageFor(exc, "插件安装失败"));
    } finally {
      setBusy(false);
    }
  }

  async function uploadFiles(
    selected: FileList | null,
    mode: "zip" | "folder",
  ) {
    if (!selected?.length || !ensureToken()) return;
    const files = Array.from(selected);
    const form = new FormData();
    for (const file of files) {
      form.append("files", file);
      if (mode === "folder") {
        const relative =
          (file as File & { webkitRelativePath?: string }).webkitRelativePath ||
          file.name;
        form.append("paths", relative);
      }
    }
    form.append("overwrite", uploadOverwrite ? "true" : "false");
    setBusy(true);
    setError("");
    setNotice(
      mode === "zip"
        ? "正在上传并识别插件压缩包（推荐 ZIP）..."
        : "正在上传并识别插件文件夹...",
    );
    try {
      const payload = await readJson(
        await fetch("/api/plugin-intake/upload", {
          method: "POST",
          headers: adminHeaders(),
          body: form,
        }),
      );
      const imported = payload.imported || [];
      setNotice(
        `✅ 已识别并导入 ${imported.map((item: { name?: string; id: string }) => item.name || item.id).join("、")}，现在可在下方点击“+”构建安装。`,
      );
      await load();
    } catch (exc) {
      setNotice("");
      setError(messageFor(exc, "上传插件失败"));
    } finally {
      setBusy(false);
      setUploadOverwrite(false);
      if (zipRef.current) zipRef.current.value = "";
      if (folderRef.current) folderRef.current.value = "";
    }
  }

  async function saveGitProxy() {
    if (!ensureToken()) return;
    setBusy(true);
    setError("");
    setNotice("正在保存 Git 代理配置...");
    try {
      const payload = (await readJson(
        await fetch("/api/plugin-git-proxy", {
          method: "PUT",
          headers: adminHeaders(true),
          body: JSON.stringify({
            enabled: proxyForm.enabled,
            host: proxyForm.host,
            port: Number(proxyForm.port),
            username: proxyForm.username,
            password: proxyForm.password,
            clear_password: proxyForm.clear_password,
          }),
        }),
      )) as GitProxy;
      setProxy(payload);
      setProxyForm({
        enabled: payload.enabled,
        host: payload.host || "",
        port: String(payload.port || 8080),
        username: payload.username || "",
        password: "",
        clear_password: false,
      });
      setProxyOpen(false);
      setNotice(
        payload.enabled
          ? `✅ Git 代理已更新为 ${payload.host}:${payload.port}，后续拉取立即生效。`
          : "✅ Git 代理已停用。",
      );
    } catch (exc) {
      setNotice("");
      setError(messageFor(exc, "保存 Git 代理失败"));
    } finally {
      setBusy(false);
    }
  }

  async function importMarketplace() {
    if (!ensureToken()) return;
    if (!market.source.trim()) {
      setError("请填写 Git Source。");
      return;
    }
    setBusy(true);
    setError("");
    setNotice("正在按 Git ref 和稀疏路径拉取插件源码...");
    try {
      const payload = await readJson(
        await fetch("/api/plugin-intake/git", {
          method: "POST",
          headers: adminHeaders(true),
          body: JSON.stringify({
            source: market.source,
            git_ref: market.git_ref || "main",
            sparse_paths: market.sparse_paths,
            overwrite: market.overwrite,
            name: market.name,
          }),
        }),
      );
      const ids = (payload.imported || []).map(
        (item: { name?: string; id: string }) => item.name || item.id,
      );
      setNotice(
        `✅ 已拉取并识别 ${ids.join("、") || "插件源码"}，现在可在下方点击“+”安装。`,
      );
      setMarketOpen(false);
      setMarket({
        name: "",
        source: "",
        git_ref: "main",
        sparse_paths: "",
        overwrite: false,
      });
      await load();
    } catch (exc) {
      setNotice("");
      setError(messageFor(exc, "插件市场拉取失败"));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-end justify-between gap-5">
        <div>
          <h1 className="text-3xl font-semibold tracking-tight" style={{ color: "var(--text-primary)" }}>
            应用·插件
          </h1>
          <p className="mt-2 text-sm" style={{ color: "var(--text-secondary)" }}>
            发现、安装和更新 JXSpace 独立应用。所有登录用户均可使用，系统自动识别源码、页面、图标、归属和版本信息。
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <div className="relative">
            <span className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-sm opacity-55">⌕</span>
            <input
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="搜索应用·插件"
              className="w-60 rounded-xl py-2.5 pl-9 pr-3 text-sm outline-none"
              style={{
                color: "var(--text-primary)",
                backgroundColor: "var(--bg-secondary)",
                border: "1px solid var(--border-color)",
              }}
            />
          </div>
          <button
            type="button"
            onClick={() => void load()}
            disabled={loading}
            className="rounded-xl px-3.5 py-2.5 text-sm"
            style={{ color: "var(--text-secondary)", backgroundColor: "var(--bg-secondary)", border: "1px solid var(--border-color)" }}
            aria-label="刷新"
          >
            ↻
          </button>
          <div className="relative">
            <button
              type="button"
              onClick={() => setAddOpen((value) => !value)}
              className="rounded-xl px-4 py-2.5 text-sm font-medium text-white"
              style={{ backgroundColor: "var(--accent-blue)" }}
            >
              Add ▾
            </button>
            {addOpen && (
              <>
                <button
                  type="button"
                  className="fixed inset-0 z-30 cursor-default"
                  aria-label="关闭 Add 菜单"
                  onClick={() => setAddOpen(false)}
                />
                <div
                  className="absolute right-0 z-40 mt-2 w-64 overflow-hidden rounded-xl p-1.5 shadow-2xl"
                  style={{ backgroundColor: "var(--card-bg)", border: "1px solid var(--border-color)" }}
                >
                  {[
                    ["Git 仓库 / Marketplace", () => { setAddOpen(false); setMarketOpen(true); }],
                    ["Git 代理设置", () => { setAddOpen(false); setProxyOpen(true); }],
                    ["上传插件压缩包（推荐 ZIP）", () => { setAddOpen(false); zipRef.current?.click(); }],
                    ["上传插件文件夹", () => { setAddOpen(false); folderRef.current?.click(); }],
                    ["重新扫描本地文件夹", () => { setAddOpen(false); void load(); }],
                    ["下载模板与开发指南", () => { setAddOpen(false); window.location.assign("/api/plugin-development-kit"); }],
                  ].map(([label, action]) => (
                    <button
                      type="button"
                      key={String(label)}
                      onClick={action as () => void}
                      className="block w-full rounded-lg px-3 py-2.5 text-left text-sm hover:opacity-80"
                      style={{ color: "var(--text-primary)" }}
                    >
                      {String(label)}
                    </button>
                  ))}
                </div>
              </>
            )}
          </div>
        </div>
      </div>

      <div
        className="grid grid-cols-1 gap-4 rounded-2xl p-4 lg:grid-cols-[minmax(0,1fr)_auto] lg:items-end"
        style={{ backgroundColor: "var(--bg-secondary)", border: "1px solid var(--border-color)" }}
      >
        <label>
          <div className="mb-2 flex items-center justify-between gap-3">
            <span className="text-xs font-medium" style={{ color: "var(--text-secondary)" }}>
              发布管理 Token
            </span>
            <code className="text-xs" style={{ color: "var(--text-tertiary)" }}>
              JXSPACE_MODULE_ADMIN_TOKEN
            </code>
          </div>
          <input
            type="password"
            value={adminToken}
            onChange={(event) => setAdminToken(event.target.value)}
            placeholder="首次填写后按当前账号保存"
            className="w-full rounded-xl px-3 py-2.5 font-mono text-sm outline-none"
            style={{
              color: "var(--text-primary)",
              backgroundColor: "var(--bg-tertiary)",
              border: "1px solid var(--border-color)",
            }}
          />
        </label>
        <div className="flex flex-wrap items-center gap-3">
          <label
            className="flex cursor-pointer items-center gap-2 rounded-xl px-3 py-2 text-xs"
            style={{
              color: "var(--text-secondary)",
              backgroundColor: "var(--bg-tertiary)",
              border: "1px solid var(--border-color)",
            }}
          >
            <input
              type="checkbox"
              checked={uploadOverwrite}
              onChange={(event) => setUploadOverwrite(event.target.checked)}
            />
            上传时覆盖同 ID 插件
          </label>
          <span
            className="rounded-full px-3 py-1.5 text-xs"
            style={{
              color: adminToken ? "var(--accent-green)" : "var(--accent-orange)",
              backgroundColor: adminToken ? "rgba(63,185,80,0.12)" : "rgba(210,153,34,0.12)",
            }}
          >
            {adminToken ? "当前账号已保存" : "等待填写凭证"}
          </span>
        </div>
      </div>

      {(error || notice) && (
        <div
          role={error ? "alert" : "status"}
          className="rounded-xl px-4 py-3 text-sm leading-6"
          style={{
            color: error ? "var(--accent-red)" : "var(--text-secondary)",
            backgroundColor: error ? "rgba(248,81,73,0.12)" : "var(--bg-secondary)",
            border: `1px solid ${error ? "rgba(248,81,73,0.25)" : "var(--border-color)"}`,
          }}
        >
          {error || notice}
        </div>
      )}

      <section className="space-y-4">
        <div className="flex items-end justify-between gap-3">
          <div>
            <h2 className="text-base font-semibold" style={{ color: "var(--text-primary)" }}>
              已发布的应用
            </h2>
            <p className="mt-1 text-xs" style={{ color: "var(--text-tertiary)" }}>
              点击右侧“···”查看应用介绍、版本历史、更新和回滚。
            </p>
          </div>
          <span className="rounded-full px-2.5 py-1 text-xs" style={{ color: "var(--text-tertiary)", backgroundColor: "var(--bg-tertiary)" }}>
            {filteredPublished.length}
          </span>
        </div>

        {loading ? (
          <div className="grid grid-cols-1 gap-3 xl:grid-cols-2">
            {[1, 2, 3, 4].map((item) => (
              <div key={item} className="h-28 animate-pulse rounded-2xl" style={{ backgroundColor: "var(--bg-secondary)" }} />
            ))}
          </div>
        ) : (
          <div className="grid grid-cols-1 gap-3 xl:grid-cols-2">
            {filteredPublished.map((module) => {
              const source = sourceById.get(module.id);
              const icon = source?.icon || module.menu[0]?.icon || "🧩";
              const description = source?.description || module.description || "暂无应用介绍";
              const creator =
                actorName(source?.source_metadata?.created_by) ||
                actorName(source?.created_by || module.created_by) ||
                source?.owner ||
                module.owner ||
                "未记录";
              return (
                <article
                  key={module.id}
                  className="group flex min-h-[116px] items-center gap-4 rounded-2xl p-4 transition-transform hover:-translate-y-px"
                  style={{ backgroundColor: "var(--bg-secondary)", border: "1px solid var(--border-color)" }}
                >
                  <AppIcon icon={icon} size="lg" />
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <h3 className="truncate text-[15px] font-semibold" style={{ color: "var(--text-primary)" }}>
                        {module.name}
                      </h3>
                      <span className="rounded-full px-2 py-0.5 text-[10px]" style={{ color: "var(--text-tertiary)", backgroundColor: "var(--bg-tertiary)" }}>
                        {source?.plugin_type === "task" ? "任务型" : source?.ui_mode === "iframe" ? "独立页面" : "平台页面"}
                      </span>
                    </div>
                    <p className="mt-1.5 line-clamp-2 text-xs leading-5" style={{ color: "var(--text-secondary)" }}>
                      {description}
                    </p>
                    <div className="mt-2 flex flex-wrap items-center gap-3 text-[11px]" style={{ color: "var(--text-tertiary)" }}>
                      <span>{module.department}</span>
                      <span>v{source?.version || module.version || "1.0.0"}</span>
                      <span>创建人 {creator}</span>
                      <span>{statusLabel(module.status)}</span>
                    </div>
                  </div>
                  <Link
                    href={`/settings/modules/${encodeURIComponent(module.id)}`}
                    className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl text-lg tracking-widest"
                    style={{ color: "var(--text-secondary)", backgroundColor: "var(--bg-tertiary)" }}
                    aria-label={`查看 ${module.name} 插件详情`}
                    title="插件详情"
                  >
                    ···
                  </Link>
                </article>
              );
            })}
            {!filteredPublished.length && (
              <div className="rounded-2xl p-8 text-center text-sm" style={{ color: "var(--text-tertiary)", backgroundColor: "var(--bg-secondary)" }}>
                没有找到匹配的应用
              </div>
            )}
          </div>
        )}
      </section>

      <section className="space-y-4">
        <div className="flex items-end justify-between gap-3">
          <div>
            <h2 className="text-base font-semibold" style={{ color: "var(--text-primary)" }}>
              已识别但尚未发布
            </h2>
            <p className="mt-1 text-xs" style={{ color: "var(--text-tertiary)" }}>
              系统自动扫描 services 目录和导入缓存。点击“+”构建容器并智能同步页面。
            </p>
          </div>
          <span className="rounded-full px-2.5 py-1 text-xs" style={{ color: "var(--text-tertiary)", backgroundColor: "var(--bg-tertiary)" }}>
            {unpublished.length}
          </span>
        </div>

        {unpublished.length ? (
          <div className="grid grid-cols-1 gap-3 xl:grid-cols-2">
            {unpublished
              .filter((source) => {
                if (!normalizedQuery) return true;
                return [source.id, source.name, source.description, source.department, ...(source.tags || [])]
                  .filter(Boolean)
                  .join(" ")
                  .toLowerCase()
                  .includes(normalizedQuery);
              })
              .map((source) => (
                <article
                  key={source.id}
                  className="flex min-h-[108px] items-center gap-4 rounded-2xl p-4"
                  style={{ backgroundColor: "var(--bg-secondary)", border: "1px dashed var(--border-color)" }}
                >
                  <AppIcon icon={source.icon} size="lg" />
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <h3 className="truncate text-[15px] font-semibold" style={{ color: "var(--text-primary)" }}>
                        {source.name || source.id}
                      </h3>
                      <span className="rounded-full px-2 py-0.5 text-[10px]" style={{ color: "var(--accent-blue)", backgroundColor: "var(--bg-tertiary)" }}>
                        {source.source_metadata?.source_kind || source.source_kind || "local"}
                      </span>
                    </div>
                    <p className="mt-1 text-xs leading-5" style={{ color: "var(--text-secondary)" }}>
                      {source.description || "已识别到 module.json，等待构建安装。"}
                    </p>
                    <p className="mt-1 text-[11px]" style={{ color: "var(--text-tertiary)" }}>
                      {(() => {
                        const creator =
                          actorName(source.source_metadata?.created_by) ||
                          actorName(source.created_by) ||
                          source.owner ||
                          "";
                        const importer =
                          actorName(source.source_metadata?.updated_by) ||
                          actorName(source.updated_by) ||
                          creator;
                        return creator
                          ? `创建人 ${creator} · 最近导入 ${importer}`
                          : "首次安装时，系统会把创建人记录为当前登录账号。";
                      })()}
                    </p>
                    {source.error && <p className="mt-1 text-xs" style={{ color: "var(--accent-red)" }}>{source.error}</p>}
                  </div>
                  {!source.error && (
                    <button
                      type="button"
                      onClick={() => void installSource(source)}
                      disabled={busy}
                      className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl text-2xl transition-transform hover:scale-105 disabled:opacity-40"
                      style={{ color: "var(--accent-blue)", backgroundColor: "var(--bg-tertiary)" }}
                      title="构建并安装"
                      aria-label={`构建并安装 ${source.name || source.id}`}
                    >
                      +
                    </button>
                  )}
                </article>
              ))}
          </div>
        ) : (
          <div className="rounded-2xl px-5 py-8 text-center text-sm" style={{ color: "var(--text-tertiary)", backgroundColor: "var(--bg-secondary)", border: "1px dashed var(--border-color)" }}>
            没有等待安装的插件。可通过右上角 Add 导入 Git 仓库、压缩包（推荐 ZIP）或文件夹。
          </div>
        )}
      </section>

      {marketplaces.length > 0 && (
        <section className="rounded-2xl p-4" style={{ backgroundColor: "var(--bg-secondary)", border: "1px solid var(--border-color)" }}>
          <h3 className="text-sm font-semibold" style={{ color: "var(--text-primary)" }}>已配置的 Marketplace</h3>
          <div className="mt-3 space-y-2">
            {marketplaces.map((item) => (
              <div key={`${item.source}-${item.git_ref}-${item.sparse_paths.join(",")}`} className="flex flex-wrap items-center justify-between gap-3 rounded-xl px-3 py-2 text-xs" style={{ backgroundColor: "var(--bg-tertiary)" }}>
                <span className="font-mono" style={{ color: "var(--text-secondary)" }}>{item.source}</span>
                <span style={{ color: "var(--text-tertiary)" }}>
                  {item.name ? `${item.name} · ` : ""}
                  {item.git_ref} · {(item.plugin_ids || []).join(", ") || "无插件"}
                </span>
              </div>
            ))}
          </div>
        </section>
      )}

      <input
        ref={zipRef}
        type="file"
        accept=".zip,.rar,.7z,.tar,.tar.gz,.tgz,application/zip,application/x-rar-compressed,application/x-7z-compressed,application/x-tar,application/gzip"
        className="hidden"
        onChange={(event) => void uploadFiles(event.target.files, "zip")}
      />
      <input
        ref={folderRef}
        type="file"
        multiple
        className="hidden"
        {...({ webkitdirectory: "", directory: "" } as Record<string, string>)}
        onChange={(event) => void uploadFiles(event.target.files, "folder")}
      />

      {marketOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4" style={{ backgroundColor: "rgba(5,8,15,0.66)" }}>
          <div
            role="dialog"
            aria-modal="true"
            aria-labelledby="marketplace-title"
            className="w-full max-w-xl rounded-2xl p-6 shadow-2xl"
            style={{ backgroundColor: "var(--card-bg)", border: "1px solid var(--border-color)" }}
          >
            <div className="flex items-start justify-between gap-4">
              <div>
                <h2 id="marketplace-title" className="text-xl font-semibold" style={{ color: "var(--text-primary)" }}>
                  Add plugin marketplace
                </h2>
                <p className="mt-1 text-sm" style={{ color: "var(--text-secondary)" }}>
                  从 GitHub 仓库、Git URL 或受控 Git 服务拉取插件，并智能识别 module.json。
                </p>
              </div>
              <button type="button" onClick={() => setMarketOpen(false)} className="text-xl" style={{ color: "var(--text-tertiary)" }} aria-label="关闭">
                ×
              </button>
            </div>

            <div
              className="mt-5 flex flex-wrap items-center justify-between gap-3 rounded-xl px-3 py-2.5 text-xs"
              style={{ backgroundColor: "var(--bg-secondary)", border: "1px solid var(--border-color)" }}
            >
              <span style={{ color: "var(--text-secondary)" }}>
                Git 代理：
                {proxy.enabled
                  ? `${proxy.host}:${proxy.port}${proxy.username ? ` · ${proxy.username}` : ""}`
                  : "未启用"}
              </span>
              <button
                type="button"
                onClick={() => setProxyOpen(true)}
                style={{ color: "var(--accent-blue)" }}
              >
                修改代理
              </button>
            </div>

            <div className="mt-6 space-y-4">
              <label className="block">
                <span className="mb-1.5 block text-xs" style={{ color: "var(--text-secondary)" }}>Source</span>
                <input
                  value={market.source}
                  onChange={(event) => setMarket((current) => ({ ...current, source: event.target.value }))}
                  placeholder="owner/plugins 或 https://github.com/org/repo.git"
                  className="w-full rounded-xl px-3 py-2.5 text-sm outline-none"
                  style={{ color: "var(--text-primary)", backgroundColor: "var(--bg-secondary)", border: "1px solid var(--border-color)" }}
                />
              </label>
              <label className="block">
                <span className="mb-1.5 block text-xs" style={{ color: "var(--text-secondary)" }}>Marketplace name</span>
                <input
                  value={market.name}
                  onChange={(event) => setMarket((current) => ({ ...current, name: event.target.value }))}
                  placeholder="可选，用于本地识别和展示"
                  className="w-full rounded-xl px-3 py-2.5 text-sm outline-none"
                  style={{ color: "var(--text-primary)", backgroundColor: "var(--bg-secondary)", border: "1px solid var(--border-color)" }}
                />
              </label>
              <label className="block">
                <span className="mb-1.5 block text-xs" style={{ color: "var(--text-secondary)" }}>Git ref</span>
                <input
                  value={market.git_ref}
                  onChange={(event) => setMarket((current) => ({ ...current, git_ref: event.target.value }))}
                  placeholder="main、branch、tag 或 commit SHA"
                  className="w-full rounded-xl px-3 py-2.5 text-sm outline-none"
                  style={{ color: "var(--text-primary)", backgroundColor: "var(--bg-secondary)", border: "1px solid var(--border-color)" }}
                />
              </label>
              <label className="block">
                <span className="mb-1.5 block text-xs" style={{ color: "var(--text-secondary)" }}>Sparse paths</span>
                <textarea
                  value={market.sparse_paths}
                  onChange={(event) => setMarket((current) => ({ ...current, sparse_paths: event.target.value }))}
                  rows={3}
                  placeholder={"plugins/codex\nplugins/warehouse"}
                  className="w-full rounded-xl px-3 py-2.5 font-mono text-sm outline-none"
                  style={{ color: "var(--text-primary)", backgroundColor: "var(--bg-secondary)", border: "1px solid var(--border-color)" }}
                />
                <span className="mt-1 block text-[11px]" style={{ color: "var(--text-tertiary)" }}>
                  每行一个相对路径；留空则检出整个仓库。只检出包含 module.json 的插件目录更高效。
                </span>
              </label>
              <label className="flex items-center gap-2 text-xs" style={{ color: "var(--text-secondary)" }}>
                <input
                  type="checkbox"
                  checked={market.overwrite}
                  onChange={(event) => setMarket((current) => ({ ...current, overwrite: event.target.checked }))}
                />
                覆盖已识别的同名插件源码目录
              </label>
            </div>

            <div className="mt-6 flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setMarketOpen(false)}
                className="rounded-xl px-4 py-2.5 text-sm"
                style={{ color: "var(--text-secondary)", backgroundColor: "var(--bg-tertiary)" }}
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={() => void importMarketplace()}
                disabled={busy || !market.source.trim()}
                className="rounded-xl px-4 py-2.5 text-sm font-medium text-white disabled:opacity-40"
                style={{ backgroundColor: "var(--accent-blue)" }}
              >
                {busy ? "正在拉取..." : "Pull & identify"}
              </button>
            </div>
          </div>
        </div>
      )}

      {proxyOpen && (
        <div className="fixed inset-0 z-[60] flex items-center justify-center p-4" style={{ backgroundColor: "rgba(5,8,15,0.7)" }}>
          <div
            role="dialog"
            aria-modal="true"
            aria-labelledby="git-proxy-title"
            className="w-full max-w-lg rounded-2xl p-6 shadow-2xl"
            style={{ backgroundColor: "var(--card-bg)", border: "1px solid var(--border-color)" }}
          >
            <div className="flex items-start justify-between gap-4">
              <div>
                <h2 id="git-proxy-title" className="text-xl font-semibold" style={{ color: "var(--text-primary)" }}>
                  Git 代理设置
                </h2>
                <p className="mt-1 text-sm" style={{ color: "var(--text-secondary)" }}>
                  后续 Git clone、fetch 和稀疏检出会立即使用这里的配置。
                </p>
              </div>
              <button type="button" onClick={() => setProxyOpen(false)} className="text-xl" style={{ color: "var(--text-tertiary)" }} aria-label="关闭">
                ×
              </button>
            </div>

            <div className="mt-6 space-y-4">
              <label className="flex items-center gap-2 text-sm" style={{ color: "var(--text-primary)" }}>
                <input
                  type="checkbox"
                  checked={proxyForm.enabled}
                  onChange={(event) => setProxyForm((current) => ({ ...current, enabled: event.target.checked }))}
                />
                启用 HTTP/HTTPS Git 代理
              </label>
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-[minmax(0,1fr)_140px]">
                <label className="block">
                  <span className="mb-1.5 block text-xs" style={{ color: "var(--text-secondary)" }}>代理地址</span>
                  <input
                    value={proxyForm.host}
                    onChange={(event) => setProxyForm((current) => ({ ...current, host: event.target.value }))}
                    placeholder="127.0.0.1 或 proxy.example.com"
                    className="w-full rounded-xl px-3 py-2.5 text-sm outline-none"
                    style={{ color: "var(--text-primary)", backgroundColor: "var(--bg-secondary)", border: "1px solid var(--border-color)" }}
                  />
                </label>
                <label className="block">
                  <span className="mb-1.5 block text-xs" style={{ color: "var(--text-secondary)" }}>端口</span>
                  <input
                    type="number"
                    min={1}
                    max={65535}
                    value={proxyForm.port}
                    onChange={(event) => setProxyForm((current) => ({ ...current, port: event.target.value }))}
                    placeholder="7890"
                    className="w-full rounded-xl px-3 py-2.5 text-sm outline-none"
                    style={{ color: "var(--text-primary)", backgroundColor: "var(--bg-secondary)", border: "1px solid var(--border-color)" }}
                  />
                </label>
              </div>
              <label className="block">
                <span className="mb-1.5 block text-xs" style={{ color: "var(--text-secondary)" }}>代理账户（可选）</span>
                <input
                  value={proxyForm.username}
                  onChange={(event) => setProxyForm((current) => ({ ...current, username: event.target.value }))}
                  autoComplete="username"
                  placeholder="未认证代理可留空"
                  className="w-full rounded-xl px-3 py-2.5 text-sm outline-none"
                  style={{ color: "var(--text-primary)", backgroundColor: "var(--bg-secondary)", border: "1px solid var(--border-color)" }}
                />
              </label>
              <label className="block">
                <span className="mb-1.5 block text-xs" style={{ color: "var(--text-secondary)" }}>
                  代理密码（可选）{proxy.password_configured ? " · 已安全保存" : ""}
                </span>
                <input
                  type="password"
                  value={proxyForm.password}
                  onChange={(event) => setProxyForm((current) => ({ ...current, password: event.target.value }))}
                  disabled={proxyForm.clear_password}
                  autoComplete="current-password"
                  placeholder={proxy.password_configured ? "留空表示保持原密码" : "未认证代理可留空"}
                  className="w-full rounded-xl px-3 py-2.5 text-sm outline-none disabled:opacity-50"
                  style={{ color: "var(--text-primary)", backgroundColor: "var(--bg-secondary)", border: "1px solid var(--border-color)" }}
                />
              </label>
              {proxy.password_configured && (
                <label className="flex items-center gap-2 text-xs" style={{ color: "var(--text-secondary)" }}>
                  <input
                    type="checkbox"
                    checked={proxyForm.clear_password}
                    onChange={(event) => setProxyForm((current) => ({ ...current, clear_password: event.target.checked, password: "" }))}
                  />
                  清除已保存的代理密码
                </label>
              )}
              <p className="rounded-xl px-3 py-2.5 text-xs leading-5" style={{ color: "var(--text-tertiary)", backgroundColor: "var(--bg-secondary)" }}>
                密码会加密保存在服务端数据目录，查询接口只返回“已配置”，不会在页面或接口中显示明文。
              </p>
            </div>

            <div className="mt-6 flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setProxyOpen(false)}
                className="rounded-xl px-4 py-2.5 text-sm"
                style={{ color: "var(--text-secondary)", backgroundColor: "var(--bg-tertiary)" }}
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={() => void saveGitProxy()}
                disabled={busy}
                className="rounded-xl px-4 py-2.5 text-sm font-medium text-white disabled:opacity-40"
                style={{ backgroundColor: "var(--accent-blue)" }}
              >
                {busy ? "正在保存..." : "保存代理"}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
