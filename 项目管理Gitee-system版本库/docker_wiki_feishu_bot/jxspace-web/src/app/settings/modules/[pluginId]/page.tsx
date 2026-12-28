"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useMemo, useState } from "react";
import { useAccountAdminToken } from "@/lib/use-account-admin-token";

interface Actor {
  portal_uid?: string;
  username?: string;
  display_name?: string;
  tenant_id?: string;
  tenant_code?: string;
}

interface Release {
  release_id: string;
  version: string;
  status: string;
  activated_at?: string;
  created_at?: string;
  container_id?: string;
  error?: string;
  created_by?: Actor;
  published_by?: Actor;
  published_at?: string;
  rollback_by?: Actor;
  disabled_by?: Actor;
  last_action?: {
    type?: string;
    by?: Actor;
    at?: string;
  };
}

interface DetailPayload {
  id: string;
  management_mode: "builtin" | "external" | "versioned" | "recognized";
  source_found: boolean;
  source_kind: string;
  source_metadata?: {
    source_kind?: string;
    created_by?: Actor;
    updated_by?: Actor;
  };
  manifest: Record<string, unknown>;
  registered: Record<string, unknown> | null;
  page_sources: Array<{
    route: string;
    found: boolean;
    main_site_found: boolean;
    source_kind: "plugin" | "main_site" | "missing";
    source_path: string;
    target_path: string;
  }>;
  releases: {
    active_release_id: string | null;
    releases: Release[];
  };
}

function errorText(error: unknown, fallback: string) {
  const message = error instanceof Error ? error.message : fallback;
  if (message.includes("模块管理认证失败")) {
    return "发布管理 Token 不正确，请重新填写。";
  }
  return message || fallback;
}

function actorFrom(value: unknown): Actor | null {
  if (!value || typeof value !== "object" || Array.isArray(value)) return null;
  const actor = value as Actor;
  return actor.display_name || actor.username || actor.portal_uid ? actor : null;
}

function actorName(actor?: Actor | null, fallback = "未记录") {
  return (
    actor?.display_name ||
    actor?.username ||
    actor?.portal_uid ||
    fallback
  );
}

function formatTime(value?: string) {
  if (!value) return "未记录";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return new Intl.DateTimeFormat("zh-CN", {
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  }).format(date);
}

function actionLabel(value?: string) {
  return (
    {
      publish: "发布",
      rollback: "回滚",
      disable: "停用",
      retire: "停止旧实例",
    }[value || ""] ||
    value ||
    "操作"
  );
}

async function jsonResponse(response: Response) {
  const payload = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(payload.detail || `HTTP ${response.status}`);
  return payload;
}

export default function PluginDetailPage() {
  const params = useParams<{ pluginId: string }>();
  const pluginId = useMemo(
    () => decodeURIComponent(String(params.pluginId || "")),
    [params.pluginId],
  );
  const [adminToken, setAdminToken] = useAccountAdminToken();
  const [detail, setDetail] = useState<DetailPayload | null>(null);
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [form, setForm] = useState({
    name: "",
    description: "",
    icon: "",
    category: "",
    department: "",
    tags: "",
    author: "",
    homepage: "",
    version: "",
  });

  const load = useCallback(async () => {
    setError("");
    try {
      const payload = (await jsonResponse(
        await fetch(`/api/plugin-details/${encodeURIComponent(pluginId)}`, {
          cache: "no-store",
        }),
      )) as DetailPayload;
      setDetail(payload);
      const manifest = payload.manifest || {};
      setForm({
        name: String(manifest.name || payload.registered?.name || ""),
        description: String(
          manifest.description || payload.registered?.description || "",
        ),
        icon: String(manifest.icon || payload.registered?.icon || "🧩"),
        category: String(
          manifest.category || payload.registered?.category || "",
        ),
        department: String(
          manifest.department || payload.registered?.department || "",
        ),
        tags: Array.isArray(manifest.tags)
          ? manifest.tags.join(", ")
          : String(manifest.tags || ""),
        author: String(manifest.author || payload.registered?.author || ""),
        homepage: String(
          manifest.homepage || payload.registered?.homepage || "",
        ),
        version: String(
          manifest.version ||
            payload.registered?.version ||
            payload.releases.releases.find(
              (item) => item.release_id === payload.releases.active_release_id,
            )?.version ||
            "1.0.0",
        ),
      });
    } catch (exc) {
      setError(errorText(exc, "加载插件详情失败"));
    } finally {
      setLoading(false);
    }
  }, [pluginId]);

  useEffect(() => {
    void load();
  }, [load]);

  function headers(json = false): HeadersInit {
    const token = adminToken.trim();
    return {
      ...(json ? { "Content-Type": "application/json" } : {}),
      ...(token ? { "X-JXSpace-Admin-Token": token } : {}),
    };
  }

  function requireToken() {
    if (adminToken.trim()) return true;
    setError("请先填写发布管理 Token。");
    return false;
  }

  async function saveMetadata() {
    if (!requireToken()) return false;
    setBusy(true);
    setError("");
    setMessage("正在保存应用信息...");
    try {
      const payload = (await jsonResponse(
        await fetch(`/api/plugin-details/${encodeURIComponent(pluginId)}`, {
          method: "PATCH",
          headers: headers(true),
          body: JSON.stringify({
            ...form,
            tags: form.tags,
          }),
        }),
      )) as DetailPayload;
      setDetail(payload);
      setMessage("✅ 应用信息已保存，更新人已记录为当前登录账号。");
      return true;
    } catch (exc) {
      setMessage("");
      setError(errorText(exc, "保存应用信息失败"));
      return false;
    } finally {
      setBusy(false);
    }
  }

  async function publishVersion() {
    if (!requireToken() || !detail?.source_found) return;
    if (
      !window.confirm(
        `保存应用信息并发布版本 ${form.version}？\n\nplatform 页面会先同步到 jxspace-web/src/app；发布后会自动重建 jxspace-web，期间页面显示维护加载状态。`,
      )
    ) {
      return;
    }
    const saved = await saveMetadata();
    if (!saved) return;
    setBusy(true);
    setError("");
    setMessage(`正在构建并发布 ${pluginId} ${form.version}...`);
    try {
      const payload = await jsonResponse(
        await fetch(
          `/api/plugin-sources/${encodeURIComponent(pluginId)}/install`,
          { method: "POST", headers: headers() },
        ),
      );
      const sync = payload.frontend_sync || {};
      const rebuild = payload.frontend_rebuild || {};
      setMessage(
        rebuild.ok && rebuild.attempted
          ? "✅ 新版本已发布，platform 页面已自动重建并切换。"
          : sync.rebuild_required
            ? `✅ 新版本已发布，页面已同步；自动重建未完成${rebuild.error ? `：${rebuild.error}` : ""}，请手动重建 jxspace-web。`
          : "✅ 新版本已发布，发布人已记录为当前登录账号。",
      );
      await load();
    } catch (exc) {
      setMessage("");
      setError(errorText(exc, "新版本发布失败"));
    } finally {
      setBusy(false);
    }
  }

  async function rollback(releaseId: string) {
    if (!requireToken()) return;
    if (!window.confirm(`确认回滚到版本 ${releaseId}？`)) return;
    setBusy(true);
    setError("");
    try {
      const payload = await jsonResponse(
        await fetch(
          `/api/plugin-releases/${encodeURIComponent(pluginId)}/rollback`,
          {
            method: "POST",
            headers: headers(true),
            body: JSON.stringify({ release_id: releaseId }),
          },
        ),
      );
      const rebuild = payload.frontend_rebuild || {};
      setMessage(
        rebuild.ok && rebuild.attempted
          ? "✅ 已回滚，platform 页面已自动重建并切换。"
          : payload.frontend_sync?.rebuild_required
            ? `✅ 已回滚并恢复页面快照；自动重建未完成${rebuild.error ? `：${rebuild.error}` : ""}，请手动重建 jxspace-web。`
          : "✅ 已回滚到目标版本，回滚操作人已记录。",
      );
      await load();
    } catch (exc) {
      setError(errorText(exc, "版本回滚失败"));
    } finally {
      setBusy(false);
    }
  }

  async function retire(releaseId: string) {
    if (!requireToken()) return;
    if (!window.confirm(`确认停止非活动版本 ${releaseId} 的容器？`)) return;
    setBusy(true);
    try {
      await jsonResponse(
        await fetch(
          `/api/plugin-releases/${encodeURIComponent(pluginId)}/${encodeURIComponent(releaseId)}/retire`,
          { method: "POST", headers: headers() },
        ),
      );
      setMessage("✅ 旧实例已停止，操作人和操作时间已写入版本历史。");
      await load();
    } catch (exc) {
      setError(errorText(exc, "停止旧版本失败"));
    } finally {
      setBusy(false);
    }
  }

  async function disableApp() {
    if (!requireToken()) return;
    if (!window.confirm(`确认停用 ${pluginId}？数据库和发布历史会保留。`)) return;
    setBusy(true);
    try {
      await jsonResponse(
        await fetch(
          detail?.source_found
            ? `/api/plugin-sources/${encodeURIComponent(pluginId)}`
            : `/api/plugin-registry/${encodeURIComponent(pluginId)}`,
          { method: "DELETE", headers: headers() },
        ),
      );
      setMessage("✅ 应用已停用，停用操作人已记录。");
      await load();
    } catch (exc) {
      setError(errorText(exc, "停用应用失败"));
    } finally {
      setBusy(false);
    }
  }

  const releases = detail?.releases.releases || [];
  const activeRelease = detail?.releases.active_release_id;
  const createdBy =
    actorFrom(detail?.manifest.created_by) ||
    detail?.source_metadata?.created_by ||
    null;
  const updatedBy =
    actorFrom(detail?.manifest.updated_by) ||
    detail?.source_metadata?.updated_by ||
    null;
  const creatorLabel =
    actorName(createdBy, "") ||
    String(detail?.manifest.owner || "") ||
    (detail?.management_mode === "builtin" ? "系统内置" : "未记录");
  const updaterLabel =
    actorName(updatedBy, "") ||
    (detail?.management_mode === "builtin" ? "系统内置" : "未记录");
  const updatedAtLabel = formatTime(
    String(detail?.manifest.updated_at || ""),
  );
  const managementLabel: Record<string, string> = {
    builtin: "内置兼容应用",
    external: "外部注册应用",
    versioned: "版本化插件",
    recognized: "已识别源码",
  };

  return (
    <div className="space-y-7">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <Link href="/settings/modules" className="text-xs" style={{ color: "var(--accent-blue)" }}>
            ← 返回应用·插件
          </Link>
          <h1 className="mt-3 text-3xl font-semibold" style={{ color: "var(--text-primary)" }}>
            {form.name || pluginId}
          </h1>
          <p className="mt-1 text-sm font-mono" style={{ color: "var(--text-tertiary)" }}>
            {pluginId}
          </p>
          {detail && (
            <span
              className="mt-3 inline-flex rounded-full px-3 py-1 text-xs"
              style={{ color: "var(--text-secondary)", backgroundColor: "var(--bg-tertiary)" }}
            >
              {managementLabel[detail.management_mode] || detail.management_mode}
            </span>
          )}
        </div>
        <button
          type="button"
          onClick={() => void load()}
          className="rounded-xl px-4 py-2.5 text-sm"
          style={{ color: "var(--text-secondary)", backgroundColor: "var(--bg-secondary)", border: "1px solid var(--border-color)" }}
        >
          刷新
        </button>
      </div>

      {(error || message) && (
        <div
          className="rounded-xl px-4 py-3 text-sm"
          style={{
            color: error ? "var(--accent-red)" : "var(--text-secondary)",
            backgroundColor: error ? "rgba(248,81,73,0.12)" : "var(--bg-secondary)",
            border: `1px solid ${error ? "rgba(248,81,73,0.25)" : "var(--border-color)"}`,
          }}
        >
          {error || message}
        </div>
      )}

      {loading ? (
        <div className="h-64 animate-pulse rounded-2xl" style={{ backgroundColor: "var(--bg-secondary)" }} />
      ) : detail && (
        <div className="grid grid-cols-1 gap-6 xl:grid-cols-[minmax(0,1.2fr)_minmax(320px,0.8fr)]">
          <section className="space-y-5 rounded-2xl p-5" style={{ backgroundColor: "var(--bg-secondary)", border: "1px solid var(--border-color)" }}>
            <div>
              <h2 className="text-lg font-semibold" style={{ color: "var(--text-primary)" }}>应用介绍</h2>
              <p className="mt-1 text-xs" style={{ color: "var(--text-tertiary)" }}>
                修改介绍、图标、分类和下一版本号，不会改变当前活动容器，直到点击“发布新版本”。
              </p>
              <div
                className="mt-3 grid grid-cols-1 gap-2 rounded-xl p-3 text-xs sm:grid-cols-2"
                style={{ backgroundColor: "var(--bg-tertiary)" }}
              >
                <div className="flex justify-between gap-3">
                  <span style={{ color: "var(--text-tertiary)" }}>创建人</span>
                  <span style={{ color: "var(--text-secondary)" }}>{creatorLabel}</span>
                </div>
                <div className="flex justify-between gap-3">
                  <span style={{ color: "var(--text-tertiary)" }}>最近更新人</span>
                  <span style={{ color: "var(--text-secondary)" }}>{updaterLabel}</span>
                </div>
                <div className="flex justify-between gap-3">
                  <span style={{ color: "var(--text-tertiary)" }}>最近更新时间</span>
                  <span style={{ color: "var(--text-secondary)" }}>{updatedAtLabel}</span>
                </div>
              </div>
              {detail.management_mode === "builtin" && (
                <p
                  className="mt-3 rounded-xl px-3 py-2.5 text-xs leading-5"
                  style={{ color: "var(--accent-orange)", backgroundColor: "rgba(210,153,34,0.12)" }}
                >
                  这是当前系统的内置兼容应用，仍由固定 Compose 服务与 jxspace-web 页面管理，
                  尚未迁入版本化插件发布器，因此没有版本历史，也不能从本页直接发布新版本。
                </p>
              )}
            </div>

            <label className="block">
              <span className="mb-2 block text-xs" style={{ color: "var(--text-secondary)" }}>
                发布管理 Token
              </span>
              <input
                type="password"
                value={adminToken}
                onChange={(event) => setAdminToken(event.target.value)}
                placeholder="首次填写后按当前账号保存"
                className="w-full rounded-xl px-3 py-2.5 font-mono text-sm outline-none"
                style={{ color: "var(--text-primary)", backgroundColor: "var(--bg-tertiary)", border: "1px solid var(--border-color)" }}
              />
            </label>

            <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
              {[
                ["name", "应用名称", "仓库预警"],
                ["icon", "图标", "🧩 或 https://.../icon.png"],
                ["version", "下一版本号", "1.2.0"],
                ["category", "分类", "仓储 / 自动化"],
                ["department", "所属部门", "仓储部"],
                ["tags", "标签（逗号分隔）", "库存, 预警, 日常"],
                ["author", "作者 / 团队", "平台开发组"],
                ["homepage", "主页地址", "https://example.com/app"],
              ].map(([key, label, placeholder]) => (
                <label key={key} className="block">
                  <span className="mb-1.5 block text-xs" style={{ color: "var(--text-secondary)" }}>
                    {label}
                  </span>
                  <input
                    value={form[key as keyof typeof form]}
                    onChange={(event) => setForm((current) => ({ ...current, [key]: event.target.value }))}
                    placeholder={placeholder}
                    disabled={!detail.source_found && key === "version"}
                    className="w-full rounded-xl px-3 py-2.5 text-sm outline-none disabled:opacity-50"
                    style={{ color: "var(--text-primary)", backgroundColor: "var(--bg-tertiary)", border: "1px solid var(--border-color)" }}
                  />
                </label>
              ))}
            </div>

            <label className="block">
              <span className="mb-1.5 block text-xs" style={{ color: "var(--text-secondary)" }}>应用介绍</span>
              <textarea
                value={form.description}
                onChange={(event) => setForm((current) => ({ ...current, description: event.target.value }))}
                rows={5}
                placeholder="说明应用解决的问题、主要功能和使用方式"
                className="w-full rounded-xl px-3 py-2.5 text-sm outline-none"
                style={{ color: "var(--text-primary)", backgroundColor: "var(--bg-tertiary)", border: "1px solid var(--border-color)" }}
              />
            </label>

            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                onClick={() => void saveMetadata()}
                disabled={busy}
                className="rounded-xl px-4 py-2.5 text-sm font-medium"
                style={{ color: "var(--accent-blue)", backgroundColor: "var(--bg-tertiary)" }}
              >
                保存应用信息
              </button>
              {detail.source_found && detail.management_mode !== "builtin" && (
                <button
                  type="button"
                  onClick={() => void publishVersion()}
                  disabled={busy}
                  className="rounded-xl px-4 py-2.5 text-sm font-medium text-white disabled:opacity-50"
                  style={{ backgroundColor: "var(--accent-blue)" }}
                >
                  {busy ? "处理中..." : "保存并发布新版本"}
                </button>
              )}
              <button
                type="button"
                onClick={() => void disableApp()}
                disabled={busy}
                className="ml-auto rounded-xl px-4 py-2.5 text-sm"
                style={{ color: "var(--accent-red)", backgroundColor: "var(--bg-tertiary)" }}
              >
                停用应用
              </button>
            </div>
          </section>

          <div className="space-y-6">
            <section className="rounded-2xl p-5" style={{ backgroundColor: "var(--bg-secondary)", border: "1px solid var(--border-color)" }}>
              <h2 className="text-base font-semibold" style={{ color: "var(--text-primary)" }}>运行与页面</h2>
              <div className="mt-4 space-y-3 text-xs">
                <div className="flex justify-between gap-3">
                  <span style={{ color: "var(--text-tertiary)" }}>源码目录</span>
                  <span style={{ color: "var(--text-secondary)" }}>{detail.source_found ? "已识别" : "外部注册"}</span>
                </div>
                <div className="flex justify-between gap-3">
                  <span style={{ color: "var(--text-tertiary)" }}>来源</span>
                  <span style={{ color: "var(--text-secondary)" }}>{detail.source_kind}</span>
                </div>
                <div className="flex justify-between gap-3">
                  <span style={{ color: "var(--text-tertiary)" }}>创建人</span>
                  <span style={{ color: "var(--text-secondary)" }}>{creatorLabel}</span>
                </div>
                <div className="flex justify-between gap-3">
                  <span style={{ color: "var(--text-tertiary)" }}>最近更新人</span>
                  <span style={{ color: "var(--text-secondary)" }}>{updaterLabel}</span>
                </div>
                <div className="flex justify-between gap-3">
                  <span style={{ color: "var(--text-tertiary)" }}>当前活动版本</span>
                  <span className="font-mono" style={{ color: "var(--text-secondary)" }}>{activeRelease || "无"}</span>
                </div>
              </div>
              {detail.page_sources?.length > 0 && (
                <div className="mt-4 space-y-2">
                  {detail.page_sources.map((page) => (
                    <div key={page.route} className="rounded-xl p-3 text-xs" style={{ backgroundColor: "var(--bg-tertiary)" }}>
                      <div className="flex items-center justify-between gap-3">
                        <span style={{ color: "var(--text-primary)" }}>{page.route}</span>
                        <span
                          style={{
                            color:
                              page.source_kind === "missing"
                                ? "var(--accent-orange)"
                                : "var(--accent-green)",
                          }}
                        >
                          {page.source_kind === "plugin"
                            ? "插件页面源码"
                            : page.source_kind === "main_site"
                              ? "主站内置页面"
                              : "缺少页面源码"}
                        </span>
                      </div>
                      <p className="mt-1 font-mono" style={{ color: "var(--text-tertiary)" }}>
                        {page.source_kind === "plugin"
                          ? `${page.source_path} → ${page.target_path}`
                          : page.source_kind === "main_site"
                            ? `${page.target_path} · 由 jxspace-web 直接提供`
                            : "请在插件 web/<route>/ 提供页面"}
                      </p>
                    </div>
                  ))}
                </div>
              )}
            </section>

            <section className="rounded-2xl p-5" style={{ backgroundColor: "var(--bg-secondary)", border: "1px solid var(--border-color)" }}>
              <div className="flex items-center justify-between gap-3">
                <h2 className="text-base font-semibold" style={{ color: "var(--text-primary)" }}>版本历史</h2>
                <span className="text-xs" style={{ color: "var(--text-tertiary)" }}>{releases.length} 个版本</span>
              </div>
              <div className="mt-4 space-y-2">
                {releases.length === 0 && (
                  <p className="rounded-xl px-3 py-4 text-xs" style={{ color: "var(--text-tertiary)", backgroundColor: "var(--bg-tertiary)" }}>
                    该应用尚未通过版本发布器发布。
                  </p>
                )}
                {releases.slice().reverse().map((release) => {
                  const active = release.release_id === activeRelease;
                  const latestAction = release.last_action;
                  const rollbackBy = actorFrom(release.rollback_by);
                  const disabledBy = actorFrom(release.disabled_by);
                  return (
                    <div key={release.release_id} className="rounded-xl p-3" style={{ backgroundColor: "var(--bg-tertiary)" }}>
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div>
                          <span className="text-xs font-semibold" style={{ color: "var(--text-primary)" }}>v{release.version}</span>
                          <span className="ml-2 text-[11px]" style={{ color: active ? "var(--accent-green)" : "var(--text-tertiary)" }}>
                            {active ? "当前活动" : release.status}
                          </span>
                        </div>
                        <div className="flex items-center gap-3 text-xs">
                          {!active && !["failed", "building", "verifying"].includes(release.status) && (
                            <button type="button" disabled={busy} onClick={() => void rollback(release.release_id)} style={{ color: "var(--accent-blue)" }}>
                              回滚
                            </button>
                          )}
                          {!active && release.container_id && (
                            <button type="button" disabled={busy} onClick={() => void retire(release.release_id)} style={{ color: "var(--accent-red)" }}>
                              停止实例
                            </button>
                          )}
                        </div>
                      </div>
                      <p className="mt-1 truncate font-mono text-[10px]" style={{ color: "var(--text-tertiary)" }}>
                        {release.release_id}
                      </p>
                      <div
                        className="mt-2 grid grid-cols-1 gap-1 border-t pt-2 text-[10px] sm:grid-cols-2"
                        style={{
                          color: "var(--text-tertiary)",
                          borderColor: "var(--border-color)",
                        }}
                      >
                        <span>创建人：{actorName(actorFrom(release.created_by))}</span>
                        <span>发布人：{actorName(actorFrom(release.published_by))}</span>
                        <span>
                          发布时间：{formatTime(release.published_at || release.created_at)}
                        </span>
                        {rollbackBy && (
                          <span>回滚人：{actorName(rollbackBy)}</span>
                        )}
                        {disabledBy && (
                          <span>停用人：{actorName(disabledBy)}</span>
                        )}
                        {latestAction?.type && (
                          <span>
                            最近操作：{actionLabel(latestAction.type)} ·{" "}
                            {actorName(actorFrom(latestAction.by))} ·{" "}
                            {formatTime(latestAction.at)}
                          </span>
                        )}
                      </div>
                      {release.error && <p className="mt-1 text-[11px]" style={{ color: "var(--accent-red)" }}>{release.error}</p>}
                    </div>
                  );
                })}
              </div>
            </section>
          </div>
        </div>
      )}
    </div>
  );
}
