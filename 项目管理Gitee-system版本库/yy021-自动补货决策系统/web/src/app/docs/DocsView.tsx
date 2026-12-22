"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import WatermarkBanner from "@/components/WatermarkBanner";
import { groupSections, sectionHaystack, type DocBlock, type DocSection } from "@/lib/doc-types";
import { GUIDE_GROUPS, GUIDE_SECTIONS } from "@/lib/guide-docs";
import { DEV_GROUPS, DEV_SECTIONS } from "@/lib/dev-docs";

type DocTab = "guide" | "dev";

type OpenApiOperation = {
  summary?: string;
  description?: string;
  operationId?: string;
  tags?: string[];
  deprecated?: boolean;
};

type OpenApiSpec = {
  paths?: Record<string, Record<string, OpenApiOperation | unknown>>;
};

const HTTP_METHODS = ["get", "post", "put", "patch", "delete"] as const;

function apiSectionId(tag: string): string {
  const slug = tag
    .toLowerCase()
    .replace(/[^a-z0-9\u4e00-\u9fa5]+/g, "-")
    .replace(/^-+|-+$/g, "");
  return `api-catalog-${slug || "other"}`;
}

function operationSummary(operation: OpenApiOperation): string {
  const summary = (operation.summary || "").trim();
  if (summary) return summary;
  const description = (operation.description || "").trim().split(/\r?\n/)[0]?.trim();
  return description || operation.operationId || "—";
}

function buildOpenApiSections(spec: OpenApiSpec): DocSection[] {
  const byTag = new Map<string, string[][]>();
  const paths = Object.entries(spec.paths || {}).sort(([a], [b]) => a.localeCompare(b));
  for (const [path, pathItem] of paths) {
    for (const method of HTTP_METHODS) {
      const raw = pathItem[method];
      if (!raw || typeof raw !== "object") continue;
      const operation = raw as OpenApiOperation;
      const tag = operation.tags?.[0] || "其他";
      const rows = byTag.get(tag) || [];
      rows.push([
        method.toUpperCase(),
        path,
        `${operationSummary(operation)}${operation.deprecated ? "（已弃用）" : ""}`,
      ]);
      byTag.set(tag, rows);
    }
  }
  return [...byTag.entries()]
    .sort(([a], [b]) => a.localeCompare(b, "zh-CN"))
    .map(([tag, rows]) => ({
      id: apiSectionId(tag),
      group: "完整接口目录",
      icon: "🔌",
      title: `${tag}接口`,
      subtitle: `${rows.length} 个操作`,
      summary: `实时读取 FastAPI OpenAPI 自动生成，共 ${rows.length} 个 ${tag} 业务操作；新增路由后无需再手工同步目录。`,
      keywords: [tag, "OpenAPI", "完整接口", ...rows.map(row => row[1])],
      blocks: [{
        kind: "table" as const,
        head: ["方法", "路径", "接口说明"],
        rows,
      }],
    }));
}

const TABS: { key: DocTab; label: string; icon: string; hint: string }[] = [
  {
    key: "guide",
    label: "使用教程文档",
    icon: "📘",
    hint: "按页面维度讲解：每个页面有哪些数据、按钮做什么、怎么用",
  },
  {
    key: "dev",
    label: "开发者文档",
    icon: "🛠️",
    hint: "按功能维度讲解：每项能力的接入 API、数据表、实现要点",
  },
];

export default function DocsView() {
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();

  /** 无 ?tab= 参数时的兜底标签（点击标签页时先本地切换，再同步 URL） */
  const [fallbackTab, setFallbackTab] = useState<DocTab>("guide");
  const [query, setQuery] = useState("");
  const [activeId, setActiveId] = useState<string>("");
  const [copied, setCopied] = useState<string | null>(null);
  const [apiSections, setApiSections] = useState<DocSection[]>([]);
  const [apiCatalogError, setApiCatalogError] = useState<string | null>(null);
  const apiFetchedRef = useRef(false);
  const tocRef = useRef<HTMLElement | null>(null);

  // 标签页以 URL 为准（帮助按钮可深链到指定标签页），无参数时用本地状态
  const rawTab = searchParams.get("tab");
  const pageParam = searchParams.get("page");
  const urlTab: DocTab | null =
    rawTab === "dev" || rawTab === "guide"
      ? rawTab
      : pageParam
        ? DEV_SECTIONS.some(s => s.id === pageParam)
          ? "dev"
          : GUIDE_SECTIONS.some(s => s.id === pageParam)
            ? "guide"
            : null
        : null;
  const tab: DocTab = urlTab ?? fallbackTab;

  const sections = tab === "guide"
    ? GUIDE_SECTIONS
    : [...apiSections, ...DEV_SECTIONS];
  const groups = tab === "guide" ? GUIDE_GROUPS : DEV_GROUPS;

  useEffect(() => {
    if (tab !== "dev" || apiFetchedRef.current) return;
    apiFetchedRef.current = true;
    let cancelled = false;
    fetch("/openapi.json", { credentials: "same-origin" })
      .then(async response => {
        if (!response.ok) throw new Error(`HTTP ${response.status}`);
        return await response.json() as OpenApiSpec;
      })
      .then(spec => {
        if (!cancelled) setApiSections(buildOpenApiSections(spec));
      })
      .catch(error => {
        if (!cancelled) setApiCatalogError(error instanceof Error ? error.message : "接口目录加载失败");
      });
    return () => {
      cancelled = true;
    };
  }, [tab]);

  const keyword = query.trim().toLowerCase();
  const filtered = useMemo(() => {
    if (!keyword) return sections;
    return sections.filter(s => sectionHaystack(s).includes(keyword));
  }, [sections, keyword]);

  const grouped = useMemo(() => groupSections(filtered, groups), [filtered, groups]);

  useEffect(() => {
    const target = pageParam ?? (typeof window !== "undefined" ? window.location.hash.replace(/^#/, "") : "");
    if (!target) return;
    const timer = setTimeout(() => {
      const el = document.getElementById(target);
      if (el) {
        el.scrollIntoView({ behavior: "smooth", block: "start" });
        setActiveId(target);
      }
    }, 120);
    return () => clearTimeout(timer);
  }, [pageParam, tab]);

  // ── 目录高亮：取当前视口内最后一个已进入可视区的章节 ──
  useEffect(() => {
    const onScroll = () => {
      let current = "";
      for (const section of filtered) {
        const el = document.getElementById(section.id);
        if (el && el.getBoundingClientRect().top <= 140) current = section.id;
      }
      setActiveId(prev => (prev === current ? prev : current));
    };
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, [filtered, tab]);

  const switchTab = useCallback(
    (next: DocTab) => {
      setFallbackTab(next);
      setQuery("");
      const params = new URLSearchParams(Array.from(searchParams.entries()));
      params.set("tab", next);
      params.delete("page");
      router.replace(`${pathname}?${params.toString()}`, { scroll: false });
    },
    [pathname, router, searchParams]
  );

  const gotoSection = useCallback((id: string) => {
    setActiveId(id);
    document.getElementById(id)?.scrollIntoView({ behavior: "smooth", block: "start" });
  }, []);

  const copyLink = useCallback(
    async (id: string) => {
      const url = `${window.location.origin}${pathname}?tab=${tab}&page=${encodeURIComponent(id)}`;
      try {
        await navigator.clipboard.writeText(url);
        setCopied(id);
        setTimeout(() => setCopied(prev => (prev === id ? null : prev)), 1600);
      } catch {
        window.prompt("复制下面的链接：", url);
      }
    },
    [pathname, tab]
  );

  return (
    <div>
      <WatermarkBanner title="开发指南" subtitle="✦ 使用教程文档 · 开发者文档" marquee={false} />

      {/* 标签页 + 搜索 */}
      <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
        <div className="flex flex-wrap gap-2">
          {TABS.map(item => (
            <button
              key={item.key}
              onClick={() => switchTab(item.key)}
              className="px-4 py-2 rounded-md text-sm font-medium transition-all"
              style={{
                backgroundColor: tab === item.key ? "var(--accent-blue)" : "var(--bg-tertiary)",
                color: tab === item.key ? "#fff" : "var(--text-secondary)",
              }}
            >
              {item.icon} {item.label}
            </button>
          ))}
        </div>
        <div className="flex items-center gap-2">
          <input
            type="text"
            value={query}
            onChange={e => setQuery(e.target.value)}
            placeholder={tab === "guide" ? "搜索页面 / 按钮 / 字段…" : "搜索功能 / 接口 / 参数…"}
            className="text-sm px-3 py-1.5 rounded-md border w-64"
            style={{ backgroundColor: "var(--bg-secondary)", borderColor: "var(--border-color)", color: "var(--text-primary)" }}
          />
          {query && (
            <button
              onClick={() => setQuery("")}
              className="px-2 py-1.5 rounded-md text-xs font-medium"
              style={{ backgroundColor: "var(--bg-tertiary)", color: "var(--text-secondary)" }}
            >
              清空
            </button>
          )}
        </div>
      </div>

      <p className="text-sm mb-5" style={{ color: "var(--text-tertiary)" }}>
        {TABS.find(t => t.key === tab)?.hint}
        {" ｜ "}
        共 {filtered.length} 章{keyword ? `（关键词「${query.trim()}」）` : ""}
      </p>
      {tab === "dev" && apiCatalogError && (
        <div className="card mb-4 text-sm" style={{ borderLeft: "3px solid var(--accent-red)", color: "var(--accent-red)" }}>
          完整接口目录加载失败：{apiCatalogError}
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-[248px_1fr] gap-6">
        {/* ── 目录 ── */}
        <nav
          ref={tocRef}
          className="lg:sticky lg:top-4 self-start lg:max-h-[calc(100vh-2rem)] lg:overflow-y-auto rounded-xl p-3"
          style={{ backgroundColor: "var(--bg-secondary)", border: "1px solid var(--border-color)" }}
        >
          <p className="text-xs font-semibold mb-2 px-2" style={{ color: "var(--text-tertiary)" }}>
            目录
          </p>
          {grouped.length === 0 && (
            <p className="text-xs px-2 py-1" style={{ color: "var(--text-tertiary)" }}>
              无匹配章节
            </p>
          )}
          {grouped.map(group => (
            <div key={group.name} className="mb-3">
              <p className="text-xs font-semibold px-2 mb-1" style={{ color: "var(--text-secondary)" }}>
                {group.name}
              </p>
              <ul className="space-y-0.5">
                {group.items.map(section => {
                  const active = activeId === section.id;
                  return (
                    <li key={section.id}>
                      <button
                        onClick={() => gotoSection(section.id)}
                        className="w-full flex items-center gap-2 px-2 py-1.5 rounded-md text-left text-xs transition-all"
                        style={{
                          backgroundColor: active ? "var(--bg-tertiary)" : "transparent",
                          color: active ? "var(--text-primary)" : "var(--text-secondary)",
                          fontWeight: active ? 600 : 400,
                        }}
                      >
                        <span>{section.icon}</span>
                        <span className="flex-1 truncate">{section.title}</span>
                      </button>
                    </li>
                  );
                })}
              </ul>
            </div>
          ))}
        </nav>

        {/* ── 正文 ── */}
        <div className="space-y-6 min-w-0">
          {grouped.map(group => (
            <div key={group.name} className="space-y-6">
              {grouped.length > 1 && (
                <h2
                  className="text-sm font-semibold pt-1"
                  style={{ color: "var(--text-tertiary)", letterSpacing: "0.08em" }}
                >
                  {group.name}
                </h2>
              )}
              {group.items.map(section => (
                <DocSectionCard
                  key={section.id}
                  section={section}
                  copied={copied === section.id}
                  onCopy={() => copyLink(section.id)}
                />
              ))}
            </div>
          ))}
          {grouped.length === 0 && (
            <div className="card text-center py-12" style={{ color: "var(--text-tertiary)" }}>
              没有匹配「{query.trim()}」的章节，换个关键词试试。
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

function DocSectionCard({
  section,
  copied,
  onCopy,
}: {
  section: DocSection;
  copied: boolean;
  onCopy: () => void;
}) {
  return (
    <section
      id={section.id}
      className="card"
      style={{ scrollMarginTop: 16 }}
    >
      <div className="flex flex-wrap items-start justify-between gap-3 mb-1">
        <h3 className="text-lg font-semibold flex items-center gap-2" style={{ color: "var(--text-primary)" }}>
          <span>{section.icon}</span>
          {section.title}
          <span
            className="px-2 py-0.5 rounded text-[11px] font-mono"
            style={{ backgroundColor: "var(--bg-tertiary)", color: "var(--text-tertiary)" }}
          >
            {section.subtitle}
          </span>
        </h3>
        <button
          onClick={onCopy}
          className="px-2 py-1 rounded text-xs font-medium shrink-0"
          style={{ backgroundColor: "var(--bg-tertiary)", color: copied ? "var(--accent-green)" : "var(--text-secondary)" }}
          title="复制该章节的直达链接"
        >
          {copied ? "已复制 ✓" : "🔗 复制链接"}
        </button>
      </div>
      <p className="text-sm mb-4" style={{ color: "var(--text-secondary)", lineHeight: 1.7 }}>
        {section.summary}
      </p>
      <div className="space-y-4">
        {section.blocks.map((block, i) => (
          <Block key={i} block={block} />
        ))}
      </div>
    </section>
  );
}

function Block({ block }: { block: DocBlock }) {
  if (block.kind === "p") {
    return (
      <p className="text-sm" style={{ color: "var(--text-secondary)", lineHeight: 1.8 }}>
        {block.text}
      </p>
    );
  }

  if (block.kind === "note") {
    const warn = block.level === "warn";
    return (
      <div
        className="rounded-lg px-3 py-2 text-sm"
        style={{
          backgroundColor: warn ? "rgba(239,68,68,0.08)" : "rgba(59,130,246,0.08)",
          borderLeft: `3px solid ${warn ? "var(--accent-red)" : "var(--accent-blue)"}`,
          color: "var(--text-secondary)",
          lineHeight: 1.7,
        }}
      >
        <span className="mr-1">{warn ? "⚠️" : "💡"}</span>
        {block.text}
      </div>
    );
  }

  if (block.kind === "code") {
    return (
      <div>
        {block.title && (
          <p className="text-xs font-semibold mb-1" style={{ color: "var(--text-secondary)" }}>
            {block.title}
          </p>
        )}
        <pre
          className="rounded-lg p-3 overflow-x-auto text-xs"
          style={{ backgroundColor: "var(--bg-tertiary)", color: "var(--text-primary)", lineHeight: 1.7 }}
        >
          {block.text}
        </pre>
      </div>
    );
  }

  if (block.kind === "bullets") {
    return (
      <div>
        {block.title && (
          <p className="text-sm font-semibold mb-2" style={{ color: "var(--text-primary)" }}>
            {block.title}
          </p>
        )}
        <ul className="space-y-1.5">
          {block.items.map((item, i) => (
            <li
              key={i}
              className="text-sm flex gap-2"
              style={{ color: "var(--text-secondary)", lineHeight: 1.75 }}
            >
              <span style={{ color: "var(--text-tertiary)" }}>·</span>
              <span className="flex-1">{item}</span>
            </li>
          ))}
        </ul>
      </div>
    );
  }

  // table
  return (
    <div>
      {block.title && (
        <p className="text-sm font-semibold mb-2" style={{ color: "var(--text-primary)" }}>
          {block.title}
        </p>
      )}
      <div className="overflow-x-auto rounded-lg" style={{ border: "1px solid var(--border-color)" }}>
        <table className="data-table" style={{ minWidth: 560 }}>
          <thead>
            <tr>
              {block.head.map((h, i) => (
                <th key={i} className="text-left font-medium">
                  {h}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {block.rows.map((row, i) => (
              <tr key={i}>
                {row.map((cell, j) => (
                  <td
                    key={j}
                    className={j === 0 ? "font-medium align-top" : "align-top"}
                    style={{
                      color: j === 0 ? "var(--text-primary)" : "var(--text-secondary)",
                      lineHeight: 1.7,
                      ...(j === 0 ? { whiteSpace: "nowrap" } : {}),
                    }}
                  >
                    {cell}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
