"use client";

import { useEffect, useState, useCallback } from "react";

interface MonitorLog {
  type: string;
  chat_id?: string;
  [key: string]: unknown;
}

export default function MessageFlowClient() {
  const [logs, setLogs] = useState<MonitorLog[]>([]);
  const [loading, setLoading] = useState(true);

  const fetchLogs = useCallback(async () => {
    try {
      const res = await fetch("/api/monitor/logs?limit=30");
      const data = await res.json();
      setLogs(data.logs || []);
    } catch {
      // ignore
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchLogs();
    const timer = setInterval(fetchLogs, 60000); // 每 60 秒刷新
    return () => clearInterval(timer);
  }, [fetchLogs]);

  if (loading) {
    return (
      <div className="flex items-center justify-center py-12">
        <div className="w-5 h-5 border-2 border-blue-500 border-t-transparent rounded-full animate-spin" />
        <span className="ml-2 text-xs" style={{ color: "var(--text-tertiary)" }}>加载消息流...</span>
      </div>
    );
  }

  if (logs.length === 0) {
    return (
      <div className="text-center py-8" style={{ color: "var(--text-tertiary)" }}>
        <p>暂无群监控消息记录</p>
        <p className="text-xs mt-2">当飞书群中发送 @机器人 + "记录品名：" 后，消息将显示在这里</p>
      </div>
    );
  }

  return (
    <div className="space-y-2">
      {logs.map((log, i) => {
        const products = (log.products || []) as { name: string; price: string }[];
        const isReceived = log.type === "message_received";
        const isError = log.type === "send_error" || log.type === "send_skip";
        const isResend = log.type === "resend_result";
        const isComplete = log.type === "process_complete";
        const dotColor = isError ? "var(--accent-red)" : isResend ? "var(--accent-orange)" : isComplete ? "var(--accent-green)" : "var(--accent-blue)";
        return (
          <div
            key={`${log._ts}-${i}`}
            className="flex items-start gap-3 p-3 rounded-lg text-sm"
            style={{
              backgroundColor: isError ? "rgba(248,81,73,0.08)" : i % 2 === 0 ? "var(--bg-secondary)" : "transparent",
              borderLeft: isError ? "3px solid var(--accent-red)" : "none",
            }}
          >
            {/* Timeline dot */}
            <div className="flex flex-col items-center shrink-0">
              <div
                className="w-2.5 h-2.5 rounded-full mt-1.5"
                style={{ backgroundColor: dotColor }}
              />
              {i < logs.length - 1 && (
                <div className="w-px flex-1 min-h-4" style={{ backgroundColor: "var(--border-color)" }} />
              )}
            </div>

            {/* Content */}
            <div className="flex-1 min-w-0">
              <div className="flex items-center gap-2 flex-wrap">
                <span className="text-xs" style={{ color: "var(--text-tertiary)" }}>
                  {log._ts as string}
                </span>
                <span
                  className="text-xs px-1.5 py-0.5 rounded"
                  style={{
                    backgroundColor: isError ? "rgba(248,81,73,0.15)" : isResend ? "rgba(210,153,34,0.15)" : isReceived ? "rgba(88,166,255,0.15)" : "rgba(63,185,80,0.15)",
                    color: isError ? "var(--accent-red)" : isResend ? "var(--accent-orange)" : isReceived ? "var(--accent-blue)" : "var(--accent-green)",
                  }}
                >
                  {log.type === "send_error" ? "❌ 发送失败"
                    : log.type === "send_skip" ? "⏭️ 已跳过"
                    : log.type === "resend_result" ? "📤 重发结果"
                    : isReceived ? "收到消息"
                    : "处理完成"}
                </span>
                {log.chat_id && log.chat_id !== "system" && (
                  <span className="text-xs truncate max-w-32" style={{ color: "var(--text-secondary)" }}>
                    {log.chat_id === "oc_f57489fe7119d84bcb45567432bb8ae7" ? "测试群"
                      : log.chat_id === "oc_3a541bc4d7dad80f7834195eb4c7b19d" ? "亚马逊财务费用群"
                      : log.chat_id}
                  </span>
                )}
              </div>

              {isReceived && products.length > 0 && (
                <div className="mt-1.5 space-y-0.5">
                  {products.map((p, pi) => (
                    <div key={pi} className="flex gap-2 text-xs" style={{ color: "var(--text-primary)" }}>
                      <span>📦 {p.name}</span>
                      {p.price && <span style={{ color: "var(--text-tertiary)" }}>💰 {p.price}</span>}
                    </div>
                  ))}
                </div>
              )}

              {log.type === "process_complete" && (
                <div className="mt-1.5 flex gap-3 text-xs" style={{ color: "var(--text-secondary)" }}>
                  <span>✅ 匹配: <span style={{ color: "var(--accent-green)" }}>{log.matched as number}</span></span>
                  <span>❌ 未匹配: <span style={{
                    color: (log.unmatched as number) && (log.unmatched as number) > 0 ? "var(--accent-red)" : "var(--text-tertiary)",
                  }}>
                    {(log.unmatched as number) || 0}
                  </span></span>
                  <span>📊 总计: {log.total as number}</span>
                </div>
              )}

              {(isError || isResend) && (log.msg as string) && (
                <div className="mt-1.5 text-xs" style={{ color: "var(--text-secondary)" }}>
                  💬 {log.msg as string}
                </div>
              )}
            </div>
          </div>
        );
      })}
    </div>
  );
}
