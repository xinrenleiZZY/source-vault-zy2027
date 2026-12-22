"use client";

import { useCallback, useEffect, useState } from "react";

interface StatusData {
  running: boolean;
  stopped: boolean;
  last_heartbeat: string;
}

export default function MonitorControl() {
  const [status, setStatus] = useState<StatusData | null>(null);
  const [loading, setLoading] = useState(true);
  const [phase, setPhase] = useState<"idle" | "stopping" | "starting">("idle");
  const [message, setMessage] = useState("");

  const fetchStatus = useCallback(async () => {
    try {
      const res = await fetch("/api/monitor/status", { cache: "no-store" });
      const data = await res.json();
      setStatus(data);
      return data as StatusData;
    } catch {
      const fallback = { running: false, stopped: false, last_heartbeat: "" };
      setStatus(fallback);
      return fallback;
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchStatus();
    const timer = setInterval(fetchStatus, 10000);
    return () => clearInterval(timer);
  }, [fetchStatus]);

  // 轮询等待目标状态生效（最长 40 秒）
  const waitFor = useCallback(async (wantRunning: boolean, timeoutMs = 40000) => {
    const start = Date.now();
    while (Date.now() - start < timeoutMs) {
      const data = await fetchStatus();
      if (data.running === wantRunning) return true;
      await new Promise((r) => setTimeout(r, 2000));
    }
    return false;
  }, [fetchStatus]);

  const doAction = useCallback(async (action: "start" | "stop") => {
    const wantRunning = action === "start";
    setPhase(wantRunning ? "starting" : "stopping");
    setMessage(wantRunning ? "正在启动监控..." : "正在停止监控...");
    try {
      const res = await fetch("/api/monitor/status", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ action }),
      });
      const data = await res.json();
      if (!res.ok) {
        setMessage(data.message || "操作失败");
        return;
      }
      const ok = await waitFor(wantRunning);
      if (ok) {
        setMessage(wantRunning ? "监控已启动" : "监控已停止");
        setTimeout(() => setMessage(""), 3000);
      } else {
        setMessage(wantRunning ? "启动超时，请稍后刷新页面" : "停止超时，请稍后刷新页面");
      }
    } catch {
      setMessage("网络错误");
    } finally {
      setPhase("idle");
      fetchStatus();
    }
  }, [fetchStatus, waitFor]);

  if (loading) {
    return (
      <div className="flex items-center gap-3">
        <div className="w-3 h-3 rounded-full bg-gray-400 animate-pulse" />
        <span className="text-sm" style={{ color: "var(--text-tertiary)" }}>检测监控状态...</span>
      </div>
    );
  }

  const isRunning = status?.running ?? false;
  const isStopped = status?.stopped ?? false;
  const busy = phase !== "idle";

  return (
    <div className="jxspace-card">
      <div className="flex items-center justify-between flex-wrap gap-3">
        <div className="flex items-center gap-3">
          {/* 状态指示灯 */}
          <span className="relative flex h-3 w-3">
            {isRunning ? (
              <>
                <span className="animate-ping absolute inline-flex h-full w-full rounded-full opacity-75" style={{ backgroundColor: "var(--accent-green)" }} />
                <span className="relative inline-flex rounded-full h-3 w-3" style={{ backgroundColor: "var(--accent-green)" }} />
              </>
            ) : (
              <span className="relative inline-flex rounded-full h-3 w-3" style={{ backgroundColor: "var(--text-tertiary)" }} />
            )}
          </span>
          <div>
            <span className="text-sm font-medium" style={{ color: "var(--text-primary)" }}>
              群监控守护进程
            </span>
            <span className="text-xs ml-2" style={{ color: isRunning ? "var(--accent-green)" : "var(--text-tertiary)" }}>
              {phase === "stopping"
                ? "正在停止"
                : phase === "starting"
                ? "正在启动"
                : isRunning
                ? "运行中"
                : isStopped
                ? "已停止"
                : "未启动"}
            </span>
          </div>
          {status?.last_heartbeat && (
            <span className="text-xs" style={{ color: "var(--text-tertiary)" }}>
              心跳: {status.last_heartbeat.split(" ")[1]}
            </span>
          )}
        </div>

        <div className="flex gap-2">
          {isRunning ? (
            <button
              onClick={() => doAction("stop")}
              disabled={busy}
              className="px-4 py-1.5 rounded-lg text-sm font-medium text-white transition-opacity disabled:opacity-50"
              style={{ backgroundColor: "var(--accent-red)" }}
            >
              {phase === "stopping" ? "正在停止..." : "停止监控"}
            </button>
          ) : (
            <button
              onClick={() => doAction("start")}
              disabled={busy}
              className="px-4 py-1.5 rounded-lg text-sm font-medium text-white transition-opacity disabled:opacity-50"
              style={{ backgroundColor: "var(--accent-green)" }}
            >
              {phase === "starting" ? "正在启动..." : "启动监控"}
            </button>
          )}
        </div>
      </div>

      {message && (
        <div
          className="mt-3 px-3 py-2 rounded-lg text-xs"
          style={{
            backgroundColor:
              message.includes("失败") || message.includes("错误") || message.includes("超时")
                ? "rgba(248,81,73,0.15)"
                : "rgba(63,185,80,0.15)",
            color:
              message.includes("失败") || message.includes("错误") || message.includes("超时")
                ? "var(--accent-red)"
                : "var(--accent-green)",
          }}
        >
          {message}
        </div>
      )}
    </div>
  );
}
