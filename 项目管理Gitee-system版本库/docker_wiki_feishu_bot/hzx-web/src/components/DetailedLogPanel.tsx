"use client";

import { useEffect, useState, useCallback, useRef } from "react";
import Link from "next/link";

export default function DetailedLogPanel() {
  const [content, setContent] = useState("");
  const [loading, setLoading] = useState(true);
  const [autoScroll, setAutoScroll] = useState(true);
  const [today, setToday] = useState("");
  const bottomRef = useRef<HTMLDivElement>(null);

  const fetchLog = useCallback(async () => {
    try {
      const res = await fetch("/api/monitor/detail-log");
      const data = await res.json();
      setContent(data.content || "");
      setToday(data.date || "");
    } catch {
      // ignore
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchLog();
    const timer = setInterval(fetchLog, 5000);
    return () => clearInterval(timer);
  }, [fetchLog]);

  useEffect(() => {
    if (autoScroll && bottomRef.current) {
      bottomRef.current.scrollIntoView({ behavior: "smooth" });
    }
  }, [content, autoScroll]);

  return (
    <div
      className="rounded-xl p-4 flex flex-col"
      style={{
        backgroundColor: "var(--card-bg)",
        border: "1px solid var(--border-color)",
        boxShadow: "var(--card-shadow)",
      }}
    >
      <div className="flex items-center justify-between mb-3 shrink-0">
        <div className="flex items-center gap-2">
          <h3 className="text-sm font-semibold" style={{ color: "var(--text-primary)" }}>
            📋 详细运行日志
          </h3>
          {today && (
            <span className="text-xs px-1.5 py-0.5 rounded" style={{ backgroundColor: "var(--bg-tertiary)", color: "var(--text-tertiary)" }}>
              {today.slice(0,4)}-{today.slice(4,6)}-{today.slice(6,8)}
            </span>
          )}
        </div>
        <div className="flex items-center gap-3">
          <Link
            href="/logs/files"
            className="text-xs underline hover:no-underline"
            style={{ color: "var(--accent-blue)" }}
          >
            历史日志
          </Link>
          <label className="flex items-center gap-1.5 text-xs" style={{ color: "var(--text-secondary)" }}>
            <input
              type="checkbox"
              checked={autoScroll}
              onChange={(e) => setAutoScroll(e.target.checked)}
              className="w-3 h-3"
            />
            自动滚动
          </label>
          <button
            onClick={fetchLog}
            className="text-xs px-2 py-1 rounded transition-colors hover:opacity-80"
            style={{ backgroundColor: "var(--bg-tertiary)", color: "var(--text-secondary)" }}
          >
            刷新
          </button>
        </div>
      </div>

      {loading ? (
        <div className="flex items-center justify-center py-8">
          <div className="w-5 h-5 border-2 border-blue-500 border-t-transparent rounded-full animate-spin" />
          <span className="ml-2 text-xs" style={{ color: "var(--text-tertiary)" }}>加载日志...</span>
        </div>
      ) : (
        <pre
          className="overflow-y-auto text-xs leading-relaxed p-3 rounded-lg font-mono whitespace-pre-wrap"
          style={{
            maxHeight: "500px",
            backgroundColor: "var(--bg-secondary)",
            color: "var(--text-primary)",
            border: "1px solid var(--border-color)",
          }}
        >
          {content || "暂无今日详细运行日志，等待新消息处理..."}
          <div ref={bottomRef} />
        </pre>
      )}
    </div>
  );
}
