"use client";

import Link from "next/link";
import { useParams, useRouter, useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";
import { CatalogResponse, ModuleInfo, getCatalog } from "@/lib/module-api";

export default function ModuleHostPage() {
  const params = useParams<{ moduleId: string }>();
  const router = useRouter();
  const searchParams = useSearchParams();
  const [catalog, setCatalog] = useState<CatalogResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const moduleId = String(params.moduleId || "");
  const pageId = searchParams.get("page") || "";

  useEffect(() => {
    getCatalog().then(setCatalog).finally(() => setLoading(false));
  }, []);

  const module: ModuleInfo | undefined = catalog?.departments
    .flatMap((group) => group.modules)
    .find((item) => item.id === moduleId);
  const legacyPath = `/functions/${moduleId}`;
  const configuredPlatformEntry =
    module?.external && module.ui?.mode === "platform"
      ? module.pages?.[0]?.path || module.menu?.[0]?.path || ""
      : "";
  const platformEntry =
    configuredPlatformEntry && configuredPlatformEntry !== legacyPath
      ? configuredPlatformEntry
      : "";

  useEffect(() => {
    if (!platformEntry) return;
    router.replace(platformEntry);
  }, [platformEntry, router]);

  if (loading) {
    return <div className="jxspace-card animate-pulse h-64" />;
  }

  if (!module) {
    return (
      <div className="jxspace-card">
        <h1 className="text-lg font-semibold" style={{ color: "var(--text-primary)" }}>模块不存在</h1>
        <p className="text-sm mt-2" style={{ color: "var(--text-secondary)" }}>
          该模块尚未注册或已被移除。
        </p>
        <Link href="/functions" className="inline-block mt-4 text-sm" style={{ color: "var(--accent-blue)" }}>
          ← 返回应用中心
        </Link>
      </div>
    );
  }

  if (platformEntry) {
    return <div className="jxspace-card animate-pulse h-64" />;
  }

  if (configuredPlatformEntry) {
    return (
      <div className="jxspace-card">
        <h1 className="text-lg font-semibold" style={{ color: "var(--accent-red)" }}>模块页面配置错误</h1>
        <p className="text-sm mt-2" style={{ color: "var(--text-secondary)" }}>
          `platform` 模式必须指向主站原生页面，不能用通用承载地址作为页面路径。
        </p>
        <Link href="/functions" className="inline-block mt-4 text-sm" style={{ color: "var(--accent-blue)" }}>
          ← 返回应用中心
        </Link>
      </div>
    );
  }

  if (!module.external) {
    const entry = module.pages?.[0]?.path || module.menu?.[0]?.path || "/functions";
    return (
      <div className="jxspace-card">
        <h1 className="text-xl font-semibold" style={{ color: "var(--text-primary)" }}>{module.name}</h1>
        <p className="text-sm mt-2" style={{ color: "var(--text-secondary)" }}>{module.description}</p>
        <Link href={entry} className="inline-block mt-4 px-4 py-2 rounded-lg text-sm"
          style={{ color: "#fff", backgroundColor: "var(--accent-blue)" }}>
          进入模块 →
        </Link>
      </div>
    );
  }

  if (module.ui?.mode === "external" && module.ui.external_url) {
    return (
      <div className="jxspace-card">
        <h1 className="text-xl font-semibold" style={{ color: "var(--text-primary)" }}>{module.name}</h1>
        <a href={module.ui.external_url} target="_blank" rel="noreferrer"
          className="inline-block mt-4 px-4 py-2 rounded-lg text-sm"
          style={{ color: "#fff", backgroundColor: "var(--accent-blue)" }}>
          打开外部页面 →
        </a>
      </div>
    );
  }

  const pages = module.pages || [];
  const activePage = pages.find((page) => page.id === pageId) || pages[0];
  const moduleQuery = activePage?.id
    ? `?page=${encodeURIComponent(activePage.id)}`
    : "";
  const src = `/api/module-ui/${encodeURIComponent(module.id)}/${moduleQuery}`;
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold" style={{ color: "var(--text-primary)" }}>{module.name}</h1>
          <p className="text-xs mt-1" style={{ color: "var(--text-tertiary)" }}>
            {module.department} · {module.description}
          </p>
        </div>
        <Link href="/functions" className="text-sm" style={{ color: "var(--accent-blue)" }}>
          ← 应用中心
        </Link>
      </div>
      {pages.length > 0 && (
        <div className="flex flex-wrap gap-2">
          {pages.map((page) => {
            const active = page.id === activePage?.id;
            return (
              <Link
                key={page.id || page.path}
                href={`/functions/${module.id}?page=${encodeURIComponent(page.id || "")}`}
                className="text-xs px-3 py-1.5 rounded-lg"
                style={{
                  color: active ? "#fff" : "var(--text-secondary)",
                  backgroundColor: active ? "var(--accent-blue)" : "var(--bg-secondary)",
                  border: "1px solid var(--border-color)",
                }}
              >
                {page.icon || "📄"} {page.label}
              </Link>
            );
          })}
        </div>
      )}
      <div className="rounded-lg overflow-hidden border" style={{ borderColor: "var(--border-color)" }}>
        <iframe
          src={src}
          title={module.name}
          className="w-full"
          style={{ height: "calc(100vh - 180px)", border: 0, background: "#fff" }}
          sandbox="allow-downloads allow-forms allow-modals allow-popups allow-same-origin allow-scripts"
        />
      </div>
    </div>
  );
}
