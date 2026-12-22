"use client";

import { useEffect, useState } from "react";
import Link from "next/link";

interface LogFile {
  filename: string;
  date: string;
  size: number;
  size_kb: number;
}

export default function LogFilesPage() {
  const [files, setFiles] = useState<LogFile[]>([]);
  const [loading, setLoading] = useState(true);
  const [selectedFile, setSelectedFile] = useState<string | null>(null);
  const [fileContent, setFileContent] = useState("");
  const [contentLoading, setContentLoading] = useState(false);

  useEffect(() => {
    fetch("/api/monitor/log-files")
      .then((r) => r.json())
      .then((data) => setFiles(data.files || []))
      .catch(() => {})
      .finally(() => setLoading(false));
  }, []);

  const openFile = async (filename: string) => {
    setSelectedFile(filename);
    setContentLoading(true);
    setFileContent("");
    try {
      const res = await fetch(`/api/monitor/log-files/${filename}`);
      const data = await res.json();
      setFileContent(data.content || "文件为空");
    } catch {
      setFileContent("读取失败");
    } finally {
      setContentLoading(false);
    }
  };

  const formatSize = (kb: number) => {
    if (kb > 1024) return `${(kb / 1024).toFixed(1)} MB`;
    return `${kb} KB`;
  };

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-semibold" style={{ color: "var(--text-primary)" }}>
            📋 群监控详细日志
          </h1>
          <p className="text-sm mt-1" style={{ color: "var(--text-secondary)" }}>
            monitor_detail_YYYYMMDD.log · 采购群监控历史记录
          </p>
        </div>
        <Link
          href="/monitor"
          className="text-xs underline hover:no-underline"
          style={{ color: "var(--accent-blue)" }}
        >
          ← 返回群监控
        </Link>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-4 gap-6">
        {/* 左侧文件列表 */}
        <div
          className="rounded-xl p-4"
          style={{
            backgroundColor: "var(--card-bg)",
            border: "1px solid var(--border-color)",
            boxShadow: "var(--card-shadow)",
          }}
        >
          <h2 className="text-sm font-semibold mb-3" style={{ color: "var(--text-primary)" }}>
            日志列表
          </h2>
          {loading ? (
            <p className="text-xs" style={{ color: "var(--text-tertiary)" }}>加载中...</p>
          ) : files.length === 0 ? (
            <p className="text-xs" style={{ color: "var(--text-tertiary)" }}>暂无日志文件</p>
          ) : (
            <ul className="space-y-1">
              {files.map((f) => (
                <li key={f.filename}>
                  <button
                    onClick={() => openFile(f.filename)}
                    className="w-full text-left px-3 py-2 rounded-lg text-xs transition-colors"
                    style={{
                      backgroundColor: selectedFile === f.filename ? "var(--hover-bg)" : "transparent",
                      color: selectedFile === f.filename ? "var(--accent-blue)" : "var(--text-secondary)",
                    }}
                  >
                    <div className="font-medium">{f.date}</div>
                    <div className="text-xs opacity-60">{formatSize(f.size_kb)}</div>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>

        {/* 右侧日志内容 */}
        <div
          className="lg:col-span-3 rounded-xl p-4 flex flex-col"
          style={{
            backgroundColor: "var(--card-bg)",
            border: "1px solid var(--border-color)",
            boxShadow: "var(--card-shadow)",
          }}
        >
          <div className="flex items-center justify-between mb-3 shrink-0">
            <h2 className="text-sm font-semibold" style={{ color: "var(--text-primary)" }}>
              {selectedFile ? selectedFile.replace("monitor_detail_", "").replace(".log", "") : "选择日志文件"}
            </h2>
          </div>
          <div
            className="overflow-y-auto text-xs leading-relaxed p-3 rounded-lg font-mono whitespace-pre-wrap"
            style={{
              maxHeight: "600px",
              minHeight: "300px",
              backgroundColor: "var(--bg-secondary)",
              color: "var(--text-primary)",
              border: "1px solid var(--border-color)",
            }}
          >
            {!selectedFile && (
              <p className="text-center py-8" style={{ color: "var(--text-tertiary)" }}>请从左侧选择一个日志文件</p>
            )}
            {contentLoading && (
              <div className="flex items-center justify-center py-8">
                <div className="w-5 h-5 border-2 border-blue-500 border-t-transparent rounded-full animate-spin" />
                <span className="ml-2 text-xs" style={{ color: "var(--text-tertiary)" }}>加载中...</span>
              </div>
            )}
            {!contentLoading && selectedFile && fileContent}
          </div>
        </div>
      </div>
    </div>
  );
}
