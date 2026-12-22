"use client";

import Link from "next/link";
import { useEffect, useMemo, useRef, useState } from "react";
import {
  CatalogResponse,
  SearchResult,
  getCatalog,
  searchCatalog,
} from "@/lib/module-api";

const TYPE_LABEL: Record<string, string> = {
  module: "功能",
  page: "页面",
  task: "任务",
};

export default function SearchCenterPage() {
  const inputRef = useRef<HTMLInputElement>(null);
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<SearchResult[]>([]);
  const [catalog, setCatalog] = useState<CatalogResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    getCatalog().then(setCatalog).catch(() => setCatalog(null));
    inputRef.current?.focus();
  }, []);

  useEffect(() => {
    let cancelled = false;
    const timer = window.setTimeout(async () => {
      if (!query.trim()) {
        setResults([]);
        setLoading(false);
        return;
      }
      setLoading(true);
      setError("");
      try {
        const data = await searchCatalog(query);
        if (!cancelled) setResults(data.results);
      } catch (exc) {
        if (!cancelled) setError(exc instanceof Error ? exc.message : "搜索失败");
      } finally {
        if (!cancelled) setLoading(false);
      }
    }, 220);
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [query]);

  const popular = useMemo(
    () => (catalog?.departments || []).flatMap((group) =>
      group.modules.map((module) => ({
        path: module.pages?.[0]?.path || module.menu?.[0]?.path || `/functions/${module.id}`,
        title: module.name,
        department: module.department,
        icon: module.menu?.[0]?.icon || module.pages?.[0]?.icon || "🧩",
      })),
    ).slice(0, 10),
    [catalog],
  );

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold" style={{ color: "var(--text-primary)" }}>
          🔎 搜索中心
        </h1>
        <p className="text-sm mt-1" style={{ color: "var(--text-secondary)" }}>
          搜索功能、页面、任务和定时关键词，直接跳转到对应页面
        </p>
      </div>

      <div className="jxspace-card">
        <div className="relative">
          <span className="absolute left-4 top-1/2 -translate-y-1/2 text-xl">🔎</span>
          <input
            ref={inputRef}
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="例如：设计确认、采购进度、17:00 提醒、运行日志"
            className="w-full pl-12 pr-4 py-4 rounded-xl text-base outline-none"
            style={{
              color: "var(--text-primary)",
              backgroundColor: "var(--bg-secondary)",
              border: "1px solid var(--border-color)",
            }}
          />
        </div>
        <p className="text-xs mt-3" style={{ color: "var(--text-tertiary)" }}>
          当前搜索的是系统功能目录和任务目录。
        </p>
      </div>

      {error && (
        <div className="rounded-lg px-4 py-3 text-sm"
          style={{ color: "var(--accent-red)", backgroundColor: "rgba(248,81,73,0.12)" }}>
          {error}
        </div>
      )}

      {query.trim() ? (
        <div className="jxspace-card p-0 overflow-hidden">
          <div className="px-5 py-3 border-b flex items-center justify-between"
            style={{ borderColor: "var(--border-color)" }}>
            <span className="text-sm font-medium" style={{ color: "var(--text-primary)" }}>
              搜索结果
            </span>
            <span className="text-xs" style={{ color: "var(--text-tertiary)" }}>
              {loading ? "搜索中..." : `${results.length} 条`}
            </span>
          </div>
          <div className="divide-y" style={{ borderColor: "var(--border-color)" }}>
            {!loading && results.length === 0 && (
              <div className="px-5 py-10 text-center text-sm" style={{ color: "var(--text-tertiary)" }}>
                没有匹配的功能或任务
              </div>
            )}
            {results.map((item) => (
              <Link key={`${item.type}-${item.path}-${item.title}`} href={item.path}
                className="flex items-start gap-4 px-5 py-4 transition-colors hover:bg-[var(--hover-bg)]">
                <span className="text-2xl">{item.icon}</span>
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-medium" style={{ color: "var(--text-primary)" }}>{item.title}</span>
                    <span className="text-[10px] px-2 py-0.5 rounded-full"
                      style={{ color: "var(--accent-blue)", backgroundColor: "rgba(88,166,255,0.12)" }}>
                      {TYPE_LABEL[item.type] || item.type}
                    </span>
                  </div>
                  <p className="text-xs mt-1 truncate" style={{ color: "var(--text-secondary)" }}>
                    {item.department} · {item.subtitle}
                  </p>
                </div>
                <span style={{ color: "var(--text-tertiary)" }}>→</span>
              </Link>
            ))}
          </div>
        </div>
      ) : (
        <section className="space-y-3">
          <h2 className="text-lg font-semibold" style={{ color: "var(--text-primary)" }}>
            常用功能
          </h2>
          <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-3">
            {popular.map((item) => (
              <Link key={`${item.department}-${item.path}`} href={item.path} className="jxspace-card flex items-center gap-3">
                <span className="text-2xl">{item.icon}</span>
                <div>
                  <p className="text-sm font-medium" style={{ color: "var(--text-primary)" }}>{item.title}</p>
                  <p className="text-xs mt-1" style={{ color: "var(--text-tertiary)" }}>{item.department}</p>
                </div>
              </Link>
            ))}
          </div>
        </section>
      )}
    </div>
  );
}
