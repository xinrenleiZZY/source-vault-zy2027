"use client";

import { useCallback, useEffect, useState } from "react";

interface SystemLogEntry {
  id: string;
  timestamp: string;
  category: string;
  level: string;
  source: string;
  message: string;
}

interface LogCategory {
  id: string;
  label: string;
  count: number;
}

interface LogContainer {
  name: string;
  status: string;
}

interface SystemLogsPayload {
  generated_at: string;
  entries: SystemLogEntry[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
  categories: LogCategory[];
  sources: string[];
  containers: LogContainer[];
  warnings: string[];
}

const EMPTY_PAYLOAD: SystemLogsPayload = {
  generated_at: "",
  entries: [],
  total: 0,
  page: 1,
  page_size: 100,
  total_pages: 0,
  categories: [],
  sources: [],
  containers: [],
  warnings: [],
};

const PAGE_SIZES = [20, 50, 100, 200];

function formatTime(value: string) {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return new Intl.DateTimeFormat("zh-CN", {
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    hour12: false,
  }).format(date);
}

function pageItems(current: number, total: number) {
  if (total <= 7) {
    return Array.from({ length: total }, (_, index) => index + 1);
  }
  const values = new Set([
    1,
    total,
    Math.max(1, current - 1),
    current,
    Math.min(total, current + 1),
  ]);
  const sorted = [...values].sort((left, right) => left - right);
  const items: Array<number | "ellipsis"> = [];
  sorted.forEach((value, index) => {
    if (index > 0 && value - sorted[index - 1] > 1) {
      items.push("ellipsis");
    }
    items.push(value);
  });
  return items;
}

export default function LogsPage() {
  const [payload, setPayload] = useState<SystemLogsPayload>(EMPTY_PAYLOAD);
  const [category, setCategory] = useState("all");
  const [source, setSource] = useState("");
  const [queryInput, setQueryInput] = useState("");
  const [search, setSearch] = useState("");
  const [pageSize, setPageSize] = useState(100);
  const [page, setPage] = useState(1);
  const [autoRefresh, setAutoRefresh] = useState(true);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    const timer = window.setTimeout(() => {
      setSearch(queryInput.trim());
    }, 300);
    return () => window.clearTimeout(timer);
  }, [queryInput]);

  useEffect(() => {
    setPage(1);
  }, [search]);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const params = new URLSearchParams({
        limit: String(pageSize),
        offset: String((page - 1) * pageSize),
        category,
        search,
      });
      if (source) params.set("source", source);
      const response = await fetch(`/api/logs/system?${params.toString()}`, {
        cache: "no-store",
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) {
        throw new Error(data.detail || `HTTP ${response.status}`);
      }
      const next = data as SystemLogsPayload;
      if (next.total_pages > 0 && page > next.total_pages) {
        setPage(next.total_pages);
        return;
      }
      setPayload(next);
      setError("");
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "加载系统日志失败");
    } finally {
      setLoading(false);
    }
  }, [category, page, pageSize, search, source]);

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    if (!autoRefresh) return;
    const timer = window.setInterval(() => void load(), 120_000);
    return () => window.clearInterval(timer);
  }, [autoRefresh, load]);

  const totalCount = payload.categories.reduce(
    (total, item) => total + item.count,
    0,
  );
  const runningCount = payload.containers.filter(
    (item) => item.status === "running",
  ).length;
  const totalPages = Math.max(1, payload.total_pages);
  const start = payload.total ? (page - 1) * pageSize + 1 : 0;
  const end = Math.min(page * pageSize, payload.total);

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1
            className="text-2xl font-semibold"
            style={{ color: "var(--text-primary)" }}
          >
            📜 系统运行日志
          </h1>
          <p className="mt-1 text-sm" style={{ color: "var(--text-secondary)" }}>
            聚合当前 Compose 容器、API、代理、插件上传、镜像构建与发布状态，默认每页读取 100 条
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-3 text-xs">
          <span style={{ color: "var(--text-tertiary)" }}>
            容器 {runningCount}/{payload.containers.length} 运行中
          </span>
          <label
            className="flex cursor-pointer items-center gap-2 rounded-lg px-3 py-2"
            style={{
              color: "var(--text-secondary)",
              backgroundColor: "var(--bg-secondary)",
              border: "1px solid var(--border-color)",
            }}
          >
            <input
              type="checkbox"
              checked={autoRefresh}
              onChange={(event) => setAutoRefresh(event.target.checked)}
            />
            每 2 分钟自动刷新
          </label>
          <button
            type="button"
            onClick={() => void load()}
            className="rounded-lg px-3 py-2 font-medium text-white"
            style={{ backgroundColor: "var(--accent-blue)" }}
          >
            {loading ? "读取中…" : "立即刷新"}
          </button>
        </div>
      </div>

      {error && (
        <div
          role="alert"
          className="rounded-xl px-4 py-3 text-sm"
          style={{
            color: "var(--accent-red)",
            backgroundColor: "rgba(248,81,73,0.12)",
            border: "1px solid rgba(248,81,73,0.25)",
          }}
        >
          {error}
        </div>
      )}

      {payload.warnings.map((warning) => (
        <div
          key={warning}
          className="rounded-xl px-4 py-3 text-sm"
          style={{
            color: "var(--accent-orange)",
            backgroundColor: "rgba(210,153,34,0.12)",
            border: "1px solid rgba(210,153,34,0.25)",
          }}
        >
          {warning}
        </div>
      ))}

      <div
        className="rounded-2xl p-4"
        style={{
          backgroundColor: "var(--bg-secondary)",
          border: "1px solid var(--border-color)",
        }}
      >
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => {
              setCategory("all");
              setPage(1);
            }}
            className="rounded-lg px-3 py-2 text-xs font-medium"
            style={{
              color: category === "all" ? "#fff" : "var(--text-secondary)",
              backgroundColor:
                category === "all"
                  ? "var(--accent-blue)"
                  : "var(--bg-tertiary)",
            }}
          >
            全部 {totalCount}
          </button>
          {payload.categories.map((item) => (
            <button
              type="button"
              key={item.id}
              onClick={() => {
                setCategory(item.id);
                setPage(1);
              }}
              className="rounded-lg px-3 py-2 text-xs font-medium"
              style={{
                color:
                  category === item.id ? "#fff" : "var(--text-secondary)",
                backgroundColor:
                  category === item.id
                    ? "var(--accent-blue)"
                    : "var(--bg-tertiary)",
              }}
            >
              {item.label} {item.count}
            </button>
          ))}
        </div>

        <div className="mt-3 grid gap-3 lg:grid-cols-[minmax(0,1fr)_180px_140px]">
          <input
            value={queryInput}
            onChange={(event) => setQueryInput(event.target.value)}
            placeholder="搜索容器、插件、接口路径或错误内容"
            className="rounded-xl px-3 py-2.5 text-sm outline-none"
            style={{
              color: "var(--text-primary)",
              backgroundColor: "var(--bg-tertiary)",
              border: "1px solid var(--border-color)",
            }}
          />
          <select
            value={source}
            onChange={(event) => {
              setSource(event.target.value);
              setPage(1);
            }}
            className="rounded-xl px-3 py-2.5 text-sm outline-none"
            style={{
              color: "var(--text-primary)",
              backgroundColor: "var(--bg-tertiary)",
              border: "1px solid var(--border-color)",
            }}
          >
            <option value="">全部来源</option>
            {payload.sources.map((item) => (
              <option key={item} value={item}>
                {item}
              </option>
            ))}
          </select>
          <select
            value={pageSize}
            onChange={(event) => {
              setPageSize(Number(event.target.value));
              setPage(1);
            }}
            className="rounded-xl px-3 py-2.5 text-sm outline-none"
            style={{
              color: "var(--text-primary)",
              backgroundColor: "var(--bg-tertiary)",
              border: "1px solid var(--border-color)",
            }}
          >
            {PAGE_SIZES.map((size) => (
              <option key={size} value={size}>
                每页 {size} 条
              </option>
            ))}
          </select>
        </div>

        <div
          className="mt-3 flex flex-wrap justify-between gap-2 text-xs"
          style={{ color: "var(--text-tertiary)" }}
        >
          <span>
            显示 {start}–{end} / {payload.total} 条 · 第 {page} / {totalPages} 页
          </span>
          <span>上次刷新：{formatTime(payload.generated_at)}</span>
        </div>
      </div>

      <div
        className="overflow-hidden rounded-2xl"
        style={{
          backgroundColor: "var(--bg-secondary)",
          border: "1px solid var(--border-color)",
        }}
      >
        {payload.entries.length ? (
          <div>
            {payload.entries.map((entry) => (
              <div
                key={entry.id}
                className="grid gap-3 px-4 py-3 text-xs md:grid-cols-[145px_80px_110px_minmax(0,1fr)]"
                style={{ borderTop: "1px solid var(--border-color)" }}
              >
                <span
                  className="font-mono"
                  style={{ color: "var(--text-tertiary)" }}
                  title={entry.timestamp}
                >
                  {formatTime(entry.timestamp)}
                </span>
                <span
                  className="font-medium"
                  style={{
                    color:
                      entry.level === "error"
                        ? "var(--accent-red)"
                        : entry.level === "warning"
                          ? "var(--accent-orange)"
                          : "var(--text-secondary)",
                  }}
                >
                  {entry.level.toUpperCase()}
                </span>
                <span
                  className="truncate font-mono"
                  style={{ color: "var(--text-tertiary)" }}
                  title={entry.source}
                >
                  {entry.source}
                </span>
                <span
                  className="whitespace-pre-wrap break-words font-mono leading-5"
                  style={{
                    color:
                      entry.level === "error"
                        ? "var(--accent-red)"
                        : "var(--text-primary)",
                  }}
                >
                  {entry.message}
                </span>
              </div>
            ))}
          </div>
        ) : (
          <div
            className="px-4 py-12 text-center text-sm"
            style={{ color: "var(--text-tertiary)" }}
          >
            {loading ? "正在读取日志…" : "当前筛选条件下没有日志"}
          </div>
        )}
      </div>

      <div
        className="flex flex-wrap items-center justify-between gap-3 rounded-2xl p-4"
        style={{
          backgroundColor: "var(--bg-secondary)",
          border: "1px solid var(--border-color)",
        }}
      >
        <span className="text-xs" style={{ color: "var(--text-tertiary)" }}>
          每页 {pageSize} 条，共 {totalPages} 页
        </span>
        <div className="flex flex-wrap items-center gap-1.5">
          <button
            type="button"
            disabled={page <= 1 || loading}
            onClick={() => setPage(1)}
            className="rounded-lg px-2.5 py-1.5 text-xs disabled:opacity-40"
            style={{
              color: "var(--text-secondary)",
              backgroundColor: "var(--bg-tertiary)",
            }}
          >
            首页
          </button>
          <button
            type="button"
            disabled={page <= 1 || loading}
            onClick={() => setPage((current) => Math.max(1, current - 1))}
            className="rounded-lg px-2.5 py-1.5 text-xs disabled:opacity-40"
            style={{
              color: "var(--text-secondary)",
              backgroundColor: "var(--bg-tertiary)",
            }}
          >
            上一页
          </button>
          {pageItems(page, totalPages).map((item, index) =>
            item === "ellipsis" ? (
              <span
                key={`ellipsis-${index}`}
                className="px-1 text-xs"
                style={{ color: "var(--text-tertiary)" }}
              >
                …
              </span>
            ) : (
              <button
                type="button"
                key={item}
                disabled={loading}
                onClick={() => setPage(item)}
                className="min-w-8 rounded-lg px-2.5 py-1.5 text-xs"
                style={{
                  color: item === page ? "#fff" : "var(--text-secondary)",
                  backgroundColor:
                    item === page
                      ? "var(--accent-blue)"
                      : "var(--bg-tertiary)",
                }}
              >
                {item}
              </button>
            ),
          )}
          <button
            type="button"
            disabled={page >= totalPages || loading}
            onClick={() =>
              setPage((current) => Math.min(totalPages, current + 1))
            }
            className="rounded-lg px-2.5 py-1.5 text-xs disabled:opacity-40"
            style={{
              color: "var(--text-secondary)",
              backgroundColor: "var(--bg-tertiary)",
            }}
          >
            下一页
          </button>
          <button
            type="button"
            disabled={page >= totalPages || loading}
            onClick={() => setPage(totalPages)}
            className="rounded-lg px-2.5 py-1.5 text-xs disabled:opacity-40"
            style={{
              color: "var(--text-secondary)",
              backgroundColor: "var(--bg-tertiary)",
            }}
          >
            末页
          </button>
        </div>
      </div>
    </div>
  );
}
