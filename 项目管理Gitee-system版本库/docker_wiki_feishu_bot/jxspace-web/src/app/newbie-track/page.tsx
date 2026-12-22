"use client";

import { useCallback, useEffect, useMemo, useState } from "react";

interface SchedulerStatus {
  alive: boolean;
  tick_seconds: number;
  slots: string[];
  last_tick: string;
  last_slot: string;
  slot_runs: number;
  reply_total: number;
  last_error: string;
}

interface NewbieStatus {
  date: string;
  workday: boolean;
  total: number;
  filled: string[];
  missing: string[];
  issues: string[];
  summary: string;
  asks: Record<string, unknown>;
  scheduler: SchedulerStatus | null;
}

function shanghaiToday(): string {
  return new Intl.DateTimeFormat("sv-SE", {
    timeZone: "Asia/Shanghai",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).format(new Date());
}

const TASK_TIMES = [
  ["17:30", "首次填报提醒", "☀️"],
  ["17:50", "二次填报提醒", "⏰"],
  ["18:00", "填报汇总与待复核", "📋"],
  ["09:00", "带教复核提醒一", "🧑‍🏫"],
  ["09:30", "带教复核提醒二", "🔔"],
  ["10:00", "复核超时升级", "🚨"],
] as const;

export default function NewbieTrackPage() {
  const [day, setDay] = useState(shanghaiToday);
  const [status, setStatus] = useState<NewbieStatus | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");

  const load = useCallback(async (quiet = false) => {
    if (!quiet) setLoading(true);
    try {
      const response = await fetch(`/api/newbie-track/status?day=${encodeURIComponent(day)}`, {
        cache: "no-store",
      });
      const payload = await response.json();
      if (!response.ok) throw new Error(payload.detail || `HTTP ${response.status}`);
      setStatus(payload);
      if (!quiet) setMessage("");
    } catch (exc) {
      setMessage(`❌ 加载失败：${exc instanceof Error ? exc.message : "未知错误"}`);
    } finally {
      if (!quiet) setLoading(false);
    }
  }, [day]);

  useEffect(() => {
    load();
    const timer = window.setInterval(() => load(true), 20_000);
    return () => window.clearInterval(timer);
  }, [load]);

  async function reloadConfig() {
    setBusy(true);
    try {
      const response = await fetch("/api/newbie-track/reload", { method: "POST" });
      const payload = await response.json();
      if (!response.ok) throw new Error(payload.detail || `HTTP ${response.status}`);
      setMessage(`✅ 配置已重新加载，当前新人 ${payload.newcomers} 人`);
      await load();
    } catch (exc) {
      setMessage(`❌ 重新加载失败：${exc instanceof Error ? exc.message : "未知错误"}`);
    } finally {
      setBusy(false);
    }
  }

  const pending = useMemo(
    () => Object.keys(status?.asks || {}).length,
    [status],
  );

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold" style={{ color: "var(--text-primary)" }}>
            🧑‍🏫 新人带教跟踪
          </h1>
          <p className="text-sm mt-1" style={{ color: "var(--text-secondary)" }}>
            新人填报、带教复核与超时升级的每日执行状态
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <input
            type="date"
            value={day}
            onChange={(event) => setDay(event.target.value)}
            className="px-3 py-2 rounded-lg text-sm"
            style={{
              color: "var(--text-primary)",
              background: "var(--bg-secondary)",
              border: "1px solid var(--border-color)",
            }}
          />
          <button onClick={() => load()} disabled={loading} className="px-3 py-2 rounded-lg text-sm"
            style={{ color: "var(--accent-blue)", border: "1px solid var(--border-color)" }}>
            {loading ? "刷新中..." : "刷新"}
          </button>
          <button onClick={reloadConfig} disabled={busy} className="px-3 py-2 rounded-lg text-sm"
            style={{ color: "var(--text-primary)", border: "1px solid var(--border-color)" }}>
            {busy ? "处理中..." : "重新加载配置"}
          </button>
        </div>
      </div>

      {message && (
        <div className="rounded-lg px-4 py-3 text-sm"
          style={{
            color: message.startsWith("❌") ? "var(--accent-red)" : "var(--accent-green)",
            background: message.startsWith("❌") ? "rgba(248,81,73,0.12)" : "rgba(63,185,80,0.12)",
            border: "1px solid var(--border-color)",
          }}>
          {message}
        </div>
      )}

      <section className="jxspace-card overflow-hidden"
        style={{
          background: "linear-gradient(125deg, rgba(56,139,253,0.12), transparent 48%), linear-gradient(320deg, rgba(63,185,80,0.10), transparent 52%)",
        }}>
        <div className="flex flex-wrap items-start justify-between gap-5">
          <div>
            <div className="flex items-center gap-2">
              <span className="text-xs px-2.5 py-1 rounded-full"
                style={{
                  color: status?.workday ? "var(--accent-green)" : "var(--text-tertiary)",
                  backgroundColor: status?.workday ? "rgba(63,185,80,0.13)" : "var(--bg-tertiary)",
                }}>
                {status?.workday ? "● 今日为填报工作日" : "○ 今日非填报工作日"}
              </span>
              <span className="text-xs" style={{ color: "var(--text-tertiary)" }}>
                {status?.date || day}
              </span>
            </div>
            <h2 className="text-xl font-semibold mt-4" style={{ color: "var(--text-primary)" }}>
              今日带教执行状态
            </h2>
            <p className="text-sm mt-2" style={{ color: "var(--text-secondary)" }}>
              {status?.summary || "正在读取填报状态"}
            </p>
          </div>
          <div className="grid grid-cols-2 gap-2 min-w-64">
            <div className="rounded-xl px-4 py-3" style={{ backgroundColor: "var(--bg-secondary)" }}>
              <p className="text-2xl font-semibold" style={{ color: "var(--accent-green)" }}>{pending}</p>
              <p className="text-xs" style={{ color: "var(--text-tertiary)" }}>待复核</p>
            </div>
            <div className="rounded-xl px-4 py-3" style={{ backgroundColor: "var(--bg-secondary)" }}>
              <p className="text-2xl font-semibold" style={{ color: status?.scheduler?.alive ? "var(--accent-green)" : "var(--accent-red)" }}>
                {status?.scheduler?.alive ? "运行" : "停止"}
              </p>
              <p className="text-xs" style={{ color: "var(--text-tertiary)" }}>调度状态</p>
            </div>
          </div>
        </div>
      </section>

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
        {[
          ["应填人数", status?.total ?? 0, "var(--text-primary)"],
          ["已填人数", status?.filled.length ?? 0, "var(--accent-green)"],
          ["未填人数", status?.missing.length ?? 0, "var(--accent-red)"],
          ["待复核", pending, "var(--accent-orange)"],
        ].map(([label, value, color]) => (
          <div key={String(label)} className="jxspace-card">
            <p className="text-xs" style={{ color: "var(--text-tertiary)" }}>{label}</p>
            <p className="text-3xl font-semibold mt-1" style={{ color: String(color) }}>{value}</p>
          </div>
        ))}
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-3 gap-4">
        <section className="jxspace-card">
          <h2 className="text-sm font-semibold mb-3" style={{ color: "var(--accent-red)" }}>未填人员</h2>
          <div className="flex flex-wrap gap-2">
            {status?.missing.length ? status.missing.map((name) => (
              <span key={name} className="text-xs px-2.5 py-1 rounded-full"
                style={{ color: "var(--accent-red)", backgroundColor: "rgba(248,81,73,0.12)" }}>
                {name}
              </span>
            )) : <span className="text-sm" style={{ color: "var(--text-tertiary)" }}>暂无</span>}
          </div>
        </section>

        <section className="jxspace-card">
          <h2 className="text-sm font-semibold mb-3" style={{ color: "var(--accent-green)" }}>已填人员</h2>
          <div className="flex flex-wrap gap-2">
            {status?.filled.length ? status.filled.map((name) => (
              <span key={name} className="text-xs px-2.5 py-1 rounded-full"
                style={{ color: "var(--accent-green)", backgroundColor: "rgba(63,185,80,0.12)" }}>
                {name}
              </span>
            )) : <span className="text-sm" style={{ color: "var(--text-tertiary)" }}>暂无</span>}
          </div>
        </section>

        <section className="jxspace-card">
          <h2 className="text-sm font-semibold mb-3" style={{ color: "var(--text-primary)" }}>异常信息</h2>
          <div className="space-y-2">
            {status?.issues.length ? status.issues.map((issue) => (
              <p key={issue} className="text-xs" style={{ color: "var(--accent-red)" }}>{issue}</p>
            )) : <p className="text-sm" style={{ color: "var(--text-tertiary)" }}>暂无异常</p>}
          </div>
        </section>
      </div>

      <section className="jxspace-card">
        <div className="flex items-center justify-between gap-3 mb-4">
          <div>
            <h2 className="text-sm font-semibold" style={{ color: "var(--text-primary)" }}>每日任务时间表</h2>
            <p className="text-xs mt-1" style={{ color: "var(--text-tertiary)" }}>周一至周六执行，进程内调度</p>
          </div>
          <span className="text-xs" style={{ color: "var(--text-tertiary)" }}>
            最近 tick：{status?.scheduler?.last_tick || "-"}
          </span>
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-3 gap-3">
          {TASK_TIMES.map(([time, label, icon]) => (
            <div key={time} className="rounded-xl px-4 py-3"
              style={{ backgroundColor: "var(--bg-secondary)", border: "1px solid var(--border-color)" }}>
              <div className="flex items-center justify-between gap-2">
                <span className="text-sm font-medium" style={{ color: "var(--text-primary)" }}>{icon} {label}</span>
                <span className="text-xs font-mono" style={{ color: "var(--accent-blue)" }}>{time}</span>
              </div>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}
