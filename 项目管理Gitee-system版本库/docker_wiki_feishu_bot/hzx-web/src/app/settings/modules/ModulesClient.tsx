"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import type { ModuleInfo, ModulesResponse } from "@/lib/module-api";

const STATUS_STYLE: Record<string, { label: string; color: string; bg: string }> = {
  ok: { label: "正常", color: "var(--accent-green)", bg: "rgba(63,185,80,0.15)" },
  degraded: { label: "降级", color: "var(--accent-orange)", bg: "rgba(210,153,34,0.15)" },
  down: { label: "不可用", color: "var(--accent-red)", bg: "rgba(248,81,73,0.15)" },
  legacy: { label: "旧实现", color: "var(--text-tertiary)", bg: "var(--bg-tertiary)" },
  checking: { label: "检查中", color: "var(--accent-blue)", bg: "rgba(56,139,253,0.15)" },
};

function statusStyle(status: string) {
  return STATUS_STYLE[status] || STATUS_STYLE.checking;
}

function HealthLine({ label, value }: { label: string; value: unknown }) {
  if (value === undefined || value === null || value === "") return null;
  return (
    <div className="flex items-center justify-between gap-3 text-xs">
      <span style={{ color: "var(--text-tertiary)" }}>{label}</span>
      <span className="font-mono" style={{ color: "var(--text-secondary)" }}>
        {String(value)}
      </span>
    </div>
  );
}

function ModuleCard({ module }: { module: ModuleInfo }) {
  const style = statusStyle(module.status);
  const health = module.health || {};
  const scheduler = health.scheduler as { enabled?: boolean } | undefined;

  return (
    <div className="hzx-card">
      <div className="flex items-start justify-between gap-4">
        <div>
          <div className="flex items-center gap-2">
            <span className="text-xl">{module.menu[0]?.icon || "🧩"}</span>
            <h3 className="text-sm font-semibold" style={{ color: "var(--text-primary)" }}>
              {module.name}
            </h3>
          </div>
          <p className="text-xs mt-1" style={{ color: "var(--text-tertiary)" }}>
            {module.department} · {module.id}
          </p>
        </div>
        <span
          className="text-xs px-2 py-1 rounded-full shrink-0"
          style={{ color: style.color, backgroundColor: style.bg }}
        >
          {style.label}
        </span>
      </div>

      <div className="mt-4 grid grid-cols-2 gap-3 text-xs">
        <div>
          <p style={{ color: "var(--text-tertiary)" }}>应用版本</p>
          <p className="mt-1 font-medium" style={{ color: "var(--text-primary)" }}>
            {module.version || "-"}
          </p>
        </div>
        <div>
          <p style={{ color: "var(--text-tertiary)" }}>运行模式</p>
          <p className="mt-1 font-mono font-medium" style={{ color: "var(--text-primary)" }}>
            {module.backend}
          </p>
        </div>
      </div>

      {(health.database || health.settings_exists !== undefined || scheduler) && (
        <div className="mt-4 pt-3 space-y-2 border-t" style={{ borderColor: "var(--border-color)" }}>
          <HealthLine label="数据库" value={health.database} />
          <HealthLine label="配置文件" value={health.settings_exists === undefined ? undefined : health.settings_exists ? "已找到" : "缺失"} />
          <HealthLine label="定时调度" value={scheduler ? (scheduler.enabled ? "运行中" : "未启用") : undefined} />
          <HealthLine label="监控日志" value={health.monitor_log_exists === undefined ? undefined : health.monitor_log_exists ? "已找到" : "缺失"} />
        </div>
      )}

      {module.error && (
        <div className="mt-4 rounded-lg px-3 py-2 text-xs"
          style={{ color: "var(--accent-red)", backgroundColor: "rgba(248,81,73,0.12)" }}>
          {module.error}
        </div>
      )}

      <div className="mt-4 flex flex-wrap gap-2">
        {module.menu.map((item) => (
          <Link
            key={item.path}
            href={item.path}
            className="text-xs px-3 py-1.5 rounded-lg transition-opacity hover:opacity-80"
            style={{ color: "var(--accent-blue)", backgroundColor: "var(--bg-tertiary)" }}
          >
            {item.label} →
          </Link>
        ))}
      </div>
    </div>
  );
}

export default function ModulesClient() {
  const [data, setData] = useState<ModulesResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [pluginText, setPluginText] = useState("");
  const [pluginMessage, setPluginMessage] = useState("");
  const [pluginBusy, setPluginBusy] = useState(false);
  const [plugins, setPlugins] = useState<any[]>([]);
  const [sources, setSources] = useState<any[]>([]);
  const [releaseHistory, setReleaseHistory] = useState<Record<string, any>>({});
  const [adminToken, setAdminToken] = useState("");

  const load = useCallback(async () => {
    setError("");
    try {
      const res = await fetch("/api/modules", { cache: "no-store" });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      setData(await res.json());
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "加载应用运行状态失败");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
    const timer = window.setInterval(load, 30000);
    return () => window.clearInterval(timer);
  }, [load]);

  const loadPlugins = useCallback(async () => {
    try {
      const response = await fetch("/api/plugin-registry", { cache: "no-store" });
      const payload = await response.json();
      setPlugins(payload.modules || []);
    } catch {
      setPlugins([]);
    }
  }, []);

  const loadSources = useCallback(async () => {
    try {
      const response = await fetch("/api/plugin-sources", { cache: "no-store" });
      const payload = await response.json();
      setSources(payload.modules || []);
    } catch {
      setSources([]);
    }
  }, []);

  useEffect(() => {
    loadPlugins();
    loadSources();
  }, [loadPlugins, loadSources]);

  function adminHeaders(json = false): HeadersInit {
    return {
      ...(json ? { "Content-Type": "application/json" } : {}),
      ...(adminToken ? { "X-HZX-Admin-Token": adminToken } : {}),
    };
  }

  async function registerPlugin() {
    setPluginBusy(true);
    setPluginMessage("");
    try {
      const manifest = JSON.parse(pluginText);
      const response = await fetch("/api/plugin-registry", {
        method: "POST",
        headers: adminHeaders(true),
        body: JSON.stringify(manifest),
      });
      const payload = await response.json();
      if (!response.ok) throw new Error(payload.detail || payload.message || `HTTP ${response.status}`);
      setPluginMessage(`✅ 已注册 ${payload.module?.name || manifest.id}`);
      setPluginText("");
      await Promise.all([load(), loadPlugins()]);
    } catch (exc) {
      setPluginMessage(`❌ ${exc instanceof Error ? exc.message : "注册失败"}`);
    } finally {
      setPluginBusy(false);
    }
  }

  async function deletePlugin(moduleId: string) {
    if (!window.confirm(`确认删除第三方模块 ${moduleId} 的注册？`)) return;
    setPluginBusy(true);
    try {
      const response = await fetch(`/api/plugin-registry/${encodeURIComponent(moduleId)}`, {
        method: "DELETE",
        headers: adminHeaders(),
      });
      if (!response.ok) {
        const payload = await response.json();
        throw new Error(payload.detail || `HTTP ${response.status}`);
      }
      setPluginMessage(`✅ 已删除 ${moduleId}`);
      await Promise.all([load(), loadPlugins(), loadSources()]);
    } catch (exc) {
      setPluginMessage(`❌ ${exc instanceof Error ? exc.message : "删除失败"}`);
    } finally {
      setPluginBusy(false);
    }
  }

  async function installSource(moduleId: string) {
    setPluginBusy(true);
    setPluginMessage(`正在构建并启动 ${moduleId}，首次构建可能需要几分钟...`);
    try {
      const response = await fetch(`/api/plugin-sources/${encodeURIComponent(moduleId)}/install`, {
        method: "POST",
        headers: adminHeaders(),
      });
      const payload = await response.json();
      if (!response.ok) throw new Error(payload.detail || `HTTP ${response.status}`);
      setPluginMessage(
        `✅ ${payload.module?.name || moduleId} 业务容器已启动并完成注册。` +
        `${payload.module?.ui?.mode === "platform" ? "如原生页面有改动，请确认 hzx-web 已重新构建。" : ""}`,
      );
      await Promise.all([load(), loadPlugins(), loadSources()]);
    } catch (exc) {
      setPluginMessage(`❌ ${exc instanceof Error ? exc.message : "模块安装失败"}`);
    } finally {
      setPluginBusy(false);
    }
  }

  async function uninstallSource(moduleId: string) {
    if (!window.confirm(`确认停止并移除 ${moduleId} 容器？数据库默认保留。`)) return;
    setPluginBusy(true);
    try {
      const response = await fetch(`/api/plugin-sources/${encodeURIComponent(moduleId)}`, {
        method: "DELETE",
        headers: adminHeaders(),
      });
      const payload = await response.json();
      if (!response.ok) throw new Error(payload.detail || `HTTP ${response.status}`);
      setPluginMessage(`✅ ${moduleId} 容器已移除，目录注册已撤销`);
      await Promise.all([load(), loadPlugins(), loadSources()]);
    } catch (exc) {
      setPluginMessage(`❌ ${exc instanceof Error ? exc.message : "模块卸载失败"}`);
    } finally {
      setPluginBusy(false);
    }
  }

  async function loadReleaseHistory(moduleId: string) {
    try {
      const response = await fetch(
        `/api/plugin-releases/${encodeURIComponent(moduleId)}`,
        { cache: "no-store" },
      );
      const payload = await response.json();
      if (!response.ok) throw new Error(payload.detail || `HTTP ${response.status}`);
      setReleaseHistory((current) => ({ ...current, [moduleId]: payload }));
    } catch (exc) {
      setPluginMessage(`❌ ${exc instanceof Error ? exc.message : "加载版本历史失败"}`);
    }
  }

  async function rollbackRelease(moduleId: string, releaseId: string) {
    if (!window.confirm(`确认将 ${moduleId} 切回版本 ${releaseId}？`)) return;
    setPluginBusy(true);
    try {
      const response = await fetch(
        `/api/plugin-releases/${encodeURIComponent(moduleId)}/rollback`,
        {
          method: "POST",
          headers: adminHeaders(true),
          body: JSON.stringify({ release_id: releaseId }),
        },
      );
      const payload = await response.json();
      if (!response.ok) throw new Error(payload.detail || `HTTP ${response.status}`);
      setPluginMessage(`✅ ${moduleId} 已切回 ${releaseId}`);
      await Promise.all([
        load(),
        loadPlugins(),
        loadSources(),
        loadReleaseHistory(moduleId),
      ]);
    } catch (exc) {
      setPluginMessage(`❌ ${exc instanceof Error ? exc.message : "应用回滚失败"}`);
    } finally {
      setPluginBusy(false);
    }
  }

  async function retireRelease(moduleId: string, releaseId: string) {
    if (!window.confirm(`确认停止非活动版本 ${releaseId} 的实例？镜像和历史记录会保留。`)) return;
    setPluginBusy(true);
    try {
      const response = await fetch(
        `/api/plugin-releases/${encodeURIComponent(moduleId)}/${encodeURIComponent(releaseId)}/retire`,
        { method: "POST", headers: adminHeaders() },
      );
      const payload = await response.json();
      if (!response.ok) throw new Error(payload.detail || `HTTP ${response.status}`);
      setPluginMessage(`✅ ${releaseId} 实例已停止，镜像和历史记录仍保留`);
      await Promise.all([
        load(),
        loadSources(),
        loadReleaseHistory(moduleId),
      ]);
    } catch (exc) {
      setPluginMessage(`❌ ${exc instanceof Error ? exc.message : "停止旧实例失败"}`);
    } finally {
      setPluginBusy(false);
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold" style={{ color: "var(--text-primary)" }}>
            🧩 应用运行状态
          </h1>
          <p className="text-sm mt-1" style={{ color: "var(--text-secondary)" }}>
            统一查看服务型应用与任务型应用的版本、运行模式和健康检查
          </p>
        </div>
        <button
          onClick={load}
          disabled={loading}
          className="px-4 py-2 rounded-lg text-sm font-medium text-white disabled:opacity-50"
          style={{ backgroundColor: "var(--accent-blue)" }}
        >
          {loading ? "检查中..." : "刷新状态"}
        </button>
      </div>

      {error && (
        <div className="rounded-lg px-4 py-2 text-sm"
          style={{ color: "var(--accent-red)", backgroundColor: "rgba(248,81,73,0.15)" }}>
          {error}
        </div>
      )}

      {data && (
        <>
          <div className="grid grid-cols-2 sm:grid-cols-5 gap-3">
            {[
              ["全部", data.summary.total, "var(--text-primary)"],
              ["正常", data.summary.ok, "var(--accent-green)"],
              ["降级", data.summary.degraded, "var(--accent-orange)"],
              ["不可用", data.summary.down, "var(--accent-red)"],
              ["旧实现", data.summary.legacy, "var(--text-secondary)"],
            ].map(([label, value, color]) => (
              <div key={String(label)} className="hzx-card">
                <p className="text-xs" style={{ color: "var(--text-tertiary)" }}>{label}</p>
                <p className="text-2xl font-bold mt-1" style={{ color: String(color) }}>{value}</p>
              </div>
            ))}
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
            {data.modules.map((module) => (
              <ModuleCard key={module.id} module={module} />
            ))}
          </div>

          <p className="text-xs" style={{ color: "var(--text-tertiary)" }}>
            最近检查：{data.checked_at}
          </p>
        </>
      )}

      <section className="hzx-card space-y-4">
        <div>
          <h2 className="text-lg font-semibold" style={{ color: "var(--text-primary)" }}>
            🔌 应用发布
          </h2>
          <p className="text-sm mt-1" style={{ color: "var(--text-secondary)" }}>
            新应用以不可变版本独立发布。平台先启动候选容器并完成健康检查，再切换活动版本；
            失败时原版本继续提供服务。
          </p>
        </div>

        <label className="block">
          <span className="block text-xs mb-1" style={{ color: "var(--text-tertiary)" }}>
            发布管理 Token（对应 HZX_MODULE_ADMIN_TOKEN）
          </span>
          <input
            type="password"
            value={adminToken}
            onChange={(event) => setAdminToken(event.target.value)}
            placeholder="未配置可留空"
            className="w-full px-3 py-2 rounded-lg text-sm outline-none font-mono"
            style={{
              color: "var(--text-primary)",
              backgroundColor: "var(--bg-secondary)",
              border: "1px solid var(--border-color)",
            }}
          />
        </label>

        <div>
          <h3 className="text-sm font-semibold mb-2" style={{ color: "var(--text-primary)" }}>
            📦 源码自动部署
          </h3>
          <p className="text-xs mb-3" style={{ color: "var(--text-secondary)" }}>
            扫描 <code>services/&lt;module-id&gt;-service/module.json</code>。点击安装后自动构建镜像、
            创建容器、等待健康检查并注册。它不会把新的 Next.js 路由注入正在运行的
            <code> hzx-web</code>；原生页面修改后必须先重新构建前端。
          </p>
          <div className="space-y-2">
            {sources.length === 0 && (
              <div className="text-xs py-3" style={{ color: "var(--text-tertiary)" }}>
                未发现可部署源码模块。可从 <code>services/_module-template</code> 复制模板。
              </div>
            )}
            {sources.map((source) => (
              <div key={source.source} className="flex flex-wrap items-center justify-between gap-3 rounded-lg px-3 py-2"
                style={{ backgroundColor: "var(--bg-tertiary)" }}>
                <div>
                  <span className="text-sm font-medium" style={{ color: "var(--text-primary)" }}>
                    {source.name || source.id}
                  </span>
                  <span className="text-xs ml-2" style={{ color: "var(--text-tertiary)" }}>
                    {source.id} · {source.plugin_type === "task" ? "任务型" : "服务型"} · {source.container_status}
                  </span>
                  <p className="text-xs mt-1 font-mono" style={{ color: "var(--text-tertiary)" }}>
                    访问权限：{source.permission}
                  </p>
                  {source.ui_mode === "platform" && (
                    <p className="text-xs mt-1" style={{ color: "var(--accent-blue)" }}>
                      原生页面：{source.page_path || "-"}（需先随 hzx-web 构建）
                    </p>
                  )}
                  {source.error && (
                    <p className="text-xs mt-1" style={{ color: "var(--accent-red)" }}>{source.error}</p>
                  )}
                </div>
                {!source.error && (
                  <div className="flex items-center gap-2">
                    <button onClick={() => installSource(source.id)} disabled={pluginBusy}
                      className="text-xs px-3 py-1.5 rounded text-white disabled:opacity-50"
                      style={{ backgroundColor: source.registered ? "var(--accent-orange)" : "var(--accent-green)" }}>
                      {source.registered ? "重新构建" : "构建并安装"}
                    </button>
                    {source.registered && (
                      <button onClick={() => uninstallSource(source.id)} disabled={pluginBusy}
                        className="text-xs" style={{ color: "var(--accent-red)" }}>
                        停止并移除
                      </button>
                    )}
                    <button
                      onClick={() => loadReleaseHistory(source.id)}
                      className="text-xs"
                      style={{ color: "var(--accent-blue)" }}
                    >
                      版本历史
                    </button>
                  </div>
                )}
              </div>
            ))}
          </div>
          {sources.map((source) => {
            const history = releaseHistory[source.id];
            if (!history) return null;
            return (
              <div
                key={`history-${source.id}`}
                className="rounded-lg p-3 space-y-2"
                style={{ backgroundColor: "var(--bg-secondary)", border: "1px solid var(--border-color)" }}
              >
                <div className="flex items-center justify-between gap-3">
                  <p className="text-xs font-semibold" style={{ color: "var(--text-primary)" }}>
                    {source.name || source.id} · 版本历史
                  </p>
                  <span className="text-xs font-mono" style={{ color: "var(--text-tertiary)" }}>
                    活动版本：{history.active_release_id || "无"}
                  </span>
                </div>
                {(history.releases || []).slice().reverse().map((release: any) => {
                  const active = release.release_id === history.active_release_id;
                  return (
                    <div
                      key={release.release_id}
                      className="flex flex-wrap items-center justify-between gap-2 rounded-md px-3 py-2"
                      style={{ backgroundColor: "var(--bg-tertiary)" }}
                    >
                      <div>
                        <span className="text-xs font-mono" style={{ color: "var(--text-primary)" }}>
                          {release.version} · {release.release_id}
                        </span>
                        <span className="text-xs ml-2" style={{ color: "var(--text-tertiary)" }}>
                          {active ? "当前活动" : release.status}
                        </span>
                        {release.error && (
                          <p className="text-xs mt-1" style={{ color: "var(--accent-red)" }}>
                            {release.error}
                          </p>
                        )}
                      </div>
                      <div className="flex items-center gap-3">
                        {!active && !["failed", "building", "verifying"].includes(release.status) && (
                          <button
                            onClick={() => rollbackRelease(source.id, release.release_id)}
                            disabled={pluginBusy}
                            className="text-xs"
                            style={{ color: "var(--accent-blue)" }}
                          >
                            回滚到此版本
                          </button>
                        )}
                        {!active && release.container_id && (
                          <button
                            onClick={() => retireRelease(source.id, release.release_id)}
                            disabled={pluginBusy}
                            className="text-xs"
                            style={{ color: "var(--accent-red)" }}
                          >
                            停止旧实例
                          </button>
                        )}
                      </div>
                    </div>
                  );
                })}
              </div>
            );
          })}
        </div>

        {plugins.length > 0 && (
          <div className="space-y-2">
            {plugins.map((plugin) => (
              <div key={plugin.id} className="flex flex-wrap items-center justify-between gap-3 rounded-lg px-3 py-2"
                style={{ backgroundColor: "var(--bg-tertiary)" }}>
                <div>
                  <span className="text-sm font-medium" style={{ color: "var(--text-primary)" }}>
                    {plugin.name}
                  </span>
                  <span className="text-xs ml-2" style={{ color: "var(--text-tertiary)" }}>
                    {plugin.department} · {plugin.id}
                  </span>
                </div>
                <div className="flex items-center gap-3">
                  <span className="text-xs font-mono" style={{ color: "var(--text-tertiary)" }}>
                    {plugin.service_url}
                  </span>
                  <button onClick={() => deletePlugin(plugin.id)} disabled={pluginBusy}
                    className="text-xs" style={{ color: "var(--accent-red)" }}>
                    删除注册
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}

        <textarea
          value={pluginText}
          onChange={(event) => setPluginText(event.target.value)}
          rows={12}
          placeholder={'在此粘贴 module.json，例如：\n{\n  "id": "warehouse-alert",\n  "name": "仓库预警",\n  "department": "仓储部",\n  "service_url": "http://warehouse-alert-service:8000",\n  "pages": [{"id":"overview","label":"仓库预警","path":"/warehouse-alert"}],\n  "ui": {"mode":"platform"}\n}'}
          className="w-full rounded-lg px-3 py-3 font-mono text-xs outline-none"
          style={{
            color: "var(--text-primary)",
            backgroundColor: "var(--bg-secondary)",
            border: "1px solid var(--border-color)",
          }}
        />
        <div className="flex flex-wrap items-center justify-between gap-3">
          <span className="text-xs"
            style={{ color: pluginMessage.startsWith("❌") || pluginMessage.startsWith("✅") ? "var(--text-secondary)" : "var(--text-tertiary)" }}>
            {pluginMessage || "发布成功后会自动进入应用中心、搜索索引和运行状态面板。"}
          </span>
          <button onClick={registerPlugin} disabled={pluginBusy || !pluginText.trim()}
            className="px-4 py-2 rounded-lg text-sm font-medium text-white disabled:opacity-50"
            style={{ backgroundColor: "var(--accent-blue)" }}>
            {pluginBusy ? "处理中..." : "验证并注册"}
          </button>
        </div>
      </section>
    </div>
  );
}
