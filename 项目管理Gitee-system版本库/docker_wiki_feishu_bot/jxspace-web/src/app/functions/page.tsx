"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import {
  CatalogResponse,
  ModuleInfo,
  ModuleMenuItem,
  ModulesResponse,
  getCatalog,
  getModules,
} from "@/lib/module-api";
import { hasPermission } from "@/lib/permissions";

const STATUS: Record<string, { label: string; color: string; bg: string }> = {
  ok: { label: "正常", color: "var(--accent-green)", bg: "rgba(63,185,80,0.15)" },
  degraded: { label: "降级", color: "var(--accent-orange)", bg: "rgba(210,153,34,0.15)" },
  down: { label: "不可用", color: "var(--accent-red)", bg: "rgba(248,81,73,0.15)" },
  legacy: { label: "旧实现", color: "var(--text-tertiary)", bg: "var(--bg-tertiary)" },
  checking: { label: "检查中", color: "var(--accent-blue)", bg: "rgba(56,139,253,0.15)" },
};

function moduleEntry(module: ModuleInfo): string {
  if (module.external && module.ui?.mode === "iframe") {
    return `/functions/${module.id}`;
  }
  if (module.external && module.ui?.mode === "external" && module.ui.external_url) {
    return module.ui.external_url;
  }
  return module.pages?.[0]?.path || module.menu?.[0]?.path || `/functions/${module.id}`;
}

function pageEntry(module: ModuleInfo, page: ModuleMenuItem): string {
  if (module.external && module.ui?.mode === "iframe") {
    return `/functions/${module.id}?page=${encodeURIComponent(page.id || "")}`;
  }
  return page.path;
}

function ModuleCard({ module }: { module: ModuleInfo }) {
  const status = STATUS[module.status] || STATUS.checking;
  const tasks = module.tasks || [];
  return (
    <div className="jxspace-card flex flex-col">
      <div className="flex items-start justify-between gap-3">
        <div className="flex items-start gap-3">
          <span className="text-2xl">{module.menu?.[0]?.icon || module.pages?.[0]?.icon || "🧩"}</span>
          <div>
            <h3 className="font-semibold" style={{ color: "var(--text-primary)" }}>
              {module.name}
            </h3>
            <p className="text-xs mt-1" style={{ color: "var(--text-tertiary)" }}>
              {module.plugin_type === "task"
                ? "任务型应用"
                : module.kind === "event"
                  ? "服务型应用 · 事件监控"
                  : "服务型应用"}
            </p>
          </div>
        </div>
        <span className="text-xs px-2 py-1 rounded-full shrink-0"
          style={{ color: status.color, backgroundColor: status.bg }}>
          {status.label}
        </span>
      </div>

      <p className="text-sm mt-3 leading-6" style={{ color: "var(--text-secondary)" }}>
        {module.description || "暂无功能说明"}
      </p>

      <div className="mt-4">
        <p className="text-xs mb-2" style={{ color: "var(--text-tertiary)" }}>子页面</p>
        <div className="flex flex-wrap gap-2">
          {(module.pages || []).map((page) => (
            <Link key={page.id || page.path} href={pageEntry(module, page)}
              className="text-xs px-2.5 py-1 rounded-md"
              style={{ color: "var(--accent-blue)", backgroundColor: "var(--bg-tertiary)" }}>
              {page.icon || "📄"} {page.label}
            </Link>
          ))}
          {(!module.pages || module.pages.length === 0) && (
            <span className="text-xs" style={{ color: "var(--text-tertiary)" }}>暂无子页面</span>
          )}
        </div>
      </div>

      <div className="mt-4 space-y-2">
        {tasks.slice(0, 4).map((task) => (
          <div key={task.id} className="flex items-start justify-between gap-3 text-xs rounded-lg px-3 py-2"
            style={{ backgroundColor: "var(--bg-tertiary)" }}>
            <span style={{ color: "var(--text-primary)" }}>{task.name}</span>
            <span className="font-mono shrink-0" style={{ color: "var(--text-tertiary)" }}>
              {task.cron || task.trigger_type}
            </span>
          </div>
        ))}
        {tasks.length === 0 && (
          <div className="text-xs" style={{ color: "var(--text-tertiary)" }}>暂无任务定义</div>
        )}
      </div>

      <div className="mt-auto pt-4 flex items-center justify-between gap-3">
        <Link href={moduleEntry(module)}
          className="text-sm font-medium"
          style={{ color: "var(--accent-blue)" }}>
          进入功能 →
        </Link>
        <span className="text-[10px] font-mono" style={{ color: "var(--text-tertiary)" }}>
          {module.id}
        </span>
      </div>
    </div>
  );
}

export default function FunctionsPage() {
  const [catalog, setCatalog] = useState<CatalogResponse | null>(null);
  const [runtime, setRuntime] = useState<ModulesResponse | null>(null);
  const [department, setDepartment] = useState("全部");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [permissions, setPermissions] = useState<string[]>([]);

  useEffect(() => {
    Promise.all([
      getCatalog(),
      getModules(),
      fetch("/api/auth/me", { cache: "no-store" }).then((response) =>
        response.ok ? response.json() : { user: { permissions: [] } },
      ),
    ])
      .then(([catalogData, runtimeData, sessionData]) => {
        setCatalog(catalogData);
        setRuntime(runtimeData);
        setPermissions(sessionData.user?.permissions || []);
      })
      .catch((exc) => setError(exc instanceof Error ? exc.message : "加载应用中心失败"))
      .finally(() => setLoading(false));
  }, []);

  const runtimeById = useMemo(
    () => new Map((runtime?.modules || []).map((item) => [item.id, item])),
    [runtime],
  );

  const departments = (catalog?.departments || []).map((group) => ({
    ...group,
    modules: group.modules.filter(
      (module) =>
        !module.external ||
        !module.permission ||
        hasPermission(permissions, module.permission),
    ),
  }));

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold" style={{ color: "var(--text-primary)" }}>
            🧩 应用中心
          </h1>
          <p className="text-sm mt-1" style={{ color: "var(--text-secondary)" }}>
            按部门和运行方式查看系统中的服务型与任务型应用
          </p>
        </div>
        <Link href="/dashboard/search" className="px-4 py-2 rounded-lg text-sm"
          style={{ color: "var(--accent-blue)", backgroundColor: "var(--bg-secondary)", border: "1px solid var(--border-color)" }}>
          🔎 搜索功能或任务
        </Link>
      </div>

      {error && (
        <div className="rounded-lg px-4 py-3 text-sm"
          style={{ color: "var(--accent-red)", backgroundColor: "rgba(248,81,73,0.12)" }}>
          {error}
        </div>
      )}

      <div className="flex flex-wrap gap-2">
        {["全部", ...departments.map((item) => item.name)].map((name) => (
          <button key={name} onClick={() => setDepartment(name)}
            className="px-3 py-1.5 rounded-lg text-sm"
            style={{
              color: department === name ? "#fff" : "var(--text-secondary)",
              backgroundColor: department === name ? "var(--accent-blue)" : "var(--bg-secondary)",
              border: "1px solid var(--border-color)",
            }}>
            {name}
          </button>
        ))}
      </div>

      {loading ? (
        <div className="jxspace-card animate-pulse h-40" />
      ) : departments.filter((item) => department === "全部" || item.name === department).map((group) => (
        <section key={group.name} className="space-y-3">
          <div className="flex items-center gap-3">
            <h2 className="text-lg font-semibold" style={{ color: "var(--text-primary)" }}>
              {group.name}
            </h2>
            <span className="text-xs px-2 py-0.5 rounded-full"
              style={{ color: "var(--text-secondary)", backgroundColor: "var(--bg-tertiary)" }}>
              {group.modules.length} 个功能
            </span>
          </div>
          <div className="grid grid-cols-1 xl:grid-cols-2 gap-4">
            {group.modules.map((base) => (
              <ModuleCard
                key={base.id}
                module={{ ...base, ...(runtimeById.get(base.id) || {}) }}
              />
            ))}
              {group.modules.length === 0 && (
                <div className="jxspace-card text-sm"
                  style={{ color: "var(--text-tertiary)", backgroundColor: "var(--bg-secondary)" }}>
                  暂无应用，等待插件发布。
                </div>
              )}
          </div>
        </section>
      ))}
    </div>
  );
}
