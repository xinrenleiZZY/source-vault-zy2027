"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import type { PurchaseSchedulerStatus, PurchaseTask } from "@/lib/product-api";
import {
  getPurchaseSchedulerStatus,
  startPurchaseScheduler,
  startPurchaseTask,
  stopPurchaseScheduler,
  stopPurchaseTask,
  triggerPurchaseReminder,
} from "@/lib/product-api";

const TASK_APPEARANCE: Record<string, { icon: string; color: string; soft: string }> = {
  morning: { icon: "☀️", color: "var(--accent-blue)", soft: "rgba(56,139,253,0.12)" },
  due: { icon: "⏰", color: "var(--accent-orange)", soft: "rgba(210,153,34,0.13)" },
  nightly: { icon: "🔄", color: "#8250df", soft: "rgba(130,80,223,0.13)" },
  // 历史日志槽位
  sample_due: { icon: "📦", color: "#8250df", soft: "rgba(130,80,223,0.13)" },
  order_due: { icon: "🛒", color: "var(--accent-orange)", soft: "rgba(210,153,34,0.13)" },
  evening: { icon: "🌙", color: "var(--accent-red)", soft: "rgba(248,81,73,0.12)" },
};

const STATUS_LABEL: Record<string, string> = {
  success: "执行成功",
  failed: "执行失败",
  skipped: "待补充",
};

function normalizeTasks(status: PurchaseSchedulerStatus): PurchaseTask[] {
  if (status.tasks?.length) return status.tasks;
  return status.slots.map((slot) => ({
    id: slot.slot,
    slot: slot.slot,
    job_id: slot.slot,
    title: slot.name,
    name: slot.name,
    description: "",
    time: slot.time,
    frequency: "",
    schedule: `${slot.time} ${slot.name}`,
    enabled: slot.enabled ?? false,
    running: slot.enabled ?? false,
    next_run: null,
    last_run: null,
    last_status: null,
    last_sent_count: 0,
    last_detail: "",
  }));
}

export default function TaskCenterClient() {
  const [status, setStatus] = useState<PurchaseSchedulerStatus | null>(null);
  const [busy, setBusy] = useState("");
  const [message, setMessage] = useState("");
  const [loading, setLoading] = useState(true);

  const load = useCallback(async (quiet = false) => {
    if (!quiet) setLoading(true);
    try {
      setStatus(await getPurchaseSchedulerStatus());
    } catch (error) {
      setMessage(`❌ 加载任务失败：${error instanceof Error ? error.message : "未知错误"}`);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const setMessageTone = (text: string) => {
    setMessage(text);
  };

  const toggleTask = async (task: PurchaseTask) => {
    if (task.enabled && !confirm(`确定停止「${task.title}」？停止后不会影响其他任务。`)) {
      return;
    }
    setBusy(`toggle:${task.slot}`);
    setMessage("");
    try {
      const response = task.enabled
        ? await stopPurchaseTask(task.slot)
        : await startPurchaseTask(task.slot);
      setStatus(response.scheduler);
      setMessageTone(`✅ ${task.title}${task.enabled ? "已停止" : "已启动"}`);
    } catch (error) {
      setMessageTone(`❌ 操作失败：${error instanceof Error ? error.message : "未知错误"}`);
    } finally {
      setBusy("");
    }
  };

  const toggleAll = async () => {
    const shouldStop = Boolean(status?.enabled_count);
    if (shouldStop && !confirm("确定停止全部定时任务？各任务配置会保留。")) return;
    setBusy("all");
    setMessage("");
    try {
      const response = shouldStop ? await stopPurchaseScheduler() : await startPurchaseScheduler();
      setStatus(response.scheduler);
      setMessageTone(`✅ ${response.msg}`);
    } catch (error) {
      setMessageTone(`❌ 操作失败：${error instanceof Error ? error.message : "未知错误"}`);
    } finally {
      setBusy("");
    }
  };

  const runTask = async (task: PurchaseTask, dryRun: boolean) => {
    if (!dryRun && !confirm(`确定立即执行「${task.title}」并发送飞书消息？`)) return;
    setBusy(`run:${task.slot}:${dryRun ? "dry" : "real"}`);
    setMessage("");
    try {
      const result = await triggerPurchaseReminder(task.slot, dryRun);
      const icon = dryRun ? "🧪" : result.status === "success" ? "✅" : "❌";
      setMessageTone(`${icon} ${task.title}：${result.detail || `发送 ${result.sent_count || 0} 条`}`);
      if (!dryRun) await load(true);
    } catch (error) {
      setMessageTone(`❌ 执行失败：${error instanceof Error ? error.message : "未知错误"}`);
    } finally {
      setBusy("");
    }
  };

  const tasks = status ? normalizeTasks(status) : [];
  const enabledCount = status?.enabled_count ?? tasks.filter((task) => task.enabled).length;
  const allEnabled = status?.all_enabled ?? (tasks.length > 0 && tasks.every((task) => task.enabled));

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <div className="flex items-center gap-2 text-xs mb-2" style={{ color: "var(--text-tertiary)" }}>
            <Link href="/purchase" className="hover:underline">产品采购进度</Link>
            <span>/</span>
            <span>任务中心</span>
          </div>
          <h1 className="text-2xl font-semibold" style={{ color: "var(--text-primary)" }}>
            ⏱ 采购进度任务中心
          </h1>
          <p className="text-sm mt-1" style={{ color: "var(--text-secondary)" }}>
            四项定时任务独立启停，配置持久化；时间为北京时间（{status?.timezone || "Asia/Shanghai"}）。
          </p>
        </div>
        <div className="flex gap-2">
          <button
            onClick={() => load()}
            disabled={loading}
            className="px-3 py-2 rounded-lg text-sm font-medium disabled:opacity-50"
            style={{ color: "var(--text-secondary)", backgroundColor: "var(--bg-tertiary)" }}
          >
            {loading ? "刷新中..." : "刷新状态"}
          </button>
          <button
            onClick={toggleAll}
            disabled={busy === "all" || loading}
            className="px-4 py-2 rounded-lg text-sm font-medium text-white disabled:opacity-50"
            style={{ backgroundColor: enabledCount ? "var(--accent-red)" : "var(--accent-green)" }}
          >
            {enabledCount ? "全部停止" : "全部启动"}
          </button>
        </div>
      </div>

      <div
        className="jxspace-card"
        style={{
          background: enabledCount
            ? "linear-gradient(135deg, rgba(63,185,80,0.12), var(--bg-secondary) 62%)"
            : "linear-gradient(135deg, rgba(139,148,158,0.10), var(--bg-secondary) 62%)",
        }}
      >
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-4">
            <div
              className="w-12 h-12 rounded-2xl flex items-center justify-center text-xl"
              style={{
                color: enabledCount ? "var(--accent-green)" : "var(--text-tertiary)",
                backgroundColor: enabledCount ? "rgba(63,185,80,0.14)" : "var(--bg-tertiary)",
              }}
            >
              {enabledCount ? "●" : "○"}
            </div>
            <div>
              <p className="text-sm font-semibold" style={{ color: "var(--text-primary)" }}>
                {enabledCount ? `调度运行中 · ${enabledCount} / ${tasks.length || 4} 项任务启用` : "全部任务已暂停"}
              </p>
              <p className="text-xs mt-1" style={{ color: "var(--text-secondary)" }}>
                {status?.days || "加载定时任务配置中..."}
              </p>
            </div>
          </div>
          <div className="flex gap-5 text-center">
            <div>
              <p className="text-xl font-semibold" style={{ color: "var(--accent-green)" }}>{enabledCount}</p>
              <p className="text-xs" style={{ color: "var(--text-tertiary)" }}>运行中</p>
            </div>
            <div>
              <p className="text-xl font-semibold" style={{ color: "var(--text-secondary)" }}>{tasks.length - enabledCount}</p>
              <p className="text-xs" style={{ color: "var(--text-tertiary)" }}>已暂停</p>
            </div>
            <div>
              <p className="text-xl font-semibold" style={{ color: allEnabled ? "var(--accent-green)" : "var(--accent-orange)" }}>
                {allEnabled ? "正常" : "部分"}
              </p>
              <p className="text-xs" style={{ color: "var(--text-tertiary)" }}>总览</p>
            </div>
          </div>
        </div>
      </div>

      {message && (
        <div
          className="rounded-lg px-4 py-2 text-sm break-words"
          style={{
            backgroundColor: message.includes("❌") ? "rgba(248,81,73,0.12)" : "rgba(63,185,80,0.12)",
            color: message.includes("❌") ? "var(--accent-red)" : "var(--accent-green)",
          }}
        >
          {message}
        </div>
      )}

      {loading && tasks.length === 0 ? (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          {[0, 1, 2, 3].map((item) => (
            <div key={item} className="jxspace-card h-64 animate-pulse" style={{ backgroundColor: "var(--bg-tertiary)" }} />
          ))}
        </div>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          {tasks.map((task) => {
            const appearance = TASK_APPEARANCE[task.slot] || {
              icon: "⏰",
              color: "var(--accent-blue)",
              soft: "rgba(56,139,253,0.12)",
            };
            const toggling = busy === `toggle:${task.slot}`;
            const realRunning = busy === `run:${task.slot}:real`;
            const dryRunning = busy === `run:${task.slot}:dry`;
            return (
              <section
                key={task.slot}
                className="jxspace-card flex flex-col"
                style={{
                  borderTop: `3px solid ${task.enabled ? appearance.color : "var(--border-color)"}`,
                  opacity: task.enabled ? 1 : 0.78,
                }}
              >
                <div className="flex items-start justify-between gap-3">
                  <div className="flex items-start gap-3">
                    <div
                      className="w-10 h-10 rounded-xl flex items-center justify-center text-lg shrink-0"
                      style={{ backgroundColor: appearance.soft }}
                    >
                      {appearance.icon}
                    </div>
                    <div>
                      <div className="flex flex-wrap items-center gap-2">
                        <h2 className="text-base font-semibold" style={{ color: "var(--text-primary)" }}>{task.title}</h2>
                        <span
                          className="text-xs px-2 py-0.5 rounded-full"
                          style={{
                            color: task.enabled ? "var(--accent-green)" : "var(--text-tertiary)",
                            backgroundColor: task.enabled ? "rgba(63,185,80,0.13)" : "var(--bg-tertiary)",
                          }}
                        >
                          {task.enabled ? "运行中" : "已暂停"}
                        </span>
                      </div>
                      <p className="text-xs mt-1" style={{ color: appearance.color }}>
                        {task.frequency ? `${task.frequency} ${task.time}` : task.schedule}
                      </p>
                    </div>
                  </div>
                  <button
                    type="button"
                    role="switch"
                    aria-checked={task.enabled}
                    aria-label={`${task.enabled ? "停止" : "启动"}${task.title}`}
                    onClick={() => toggleTask(task)}
                    disabled={toggling}
                    className="relative w-11 h-6 rounded-full shrink-0 transition-colors disabled:opacity-50"
                    style={{ backgroundColor: task.enabled ? "var(--accent-green)" : "var(--bg-tertiary)" }}
                  >
                    <span
                      className="absolute top-1 w-4 h-4 rounded-full bg-white transition-all"
                      style={{ left: task.enabled ? 24 : 4 }}
                    />
                  </button>
                </div>

                <p className="text-sm mt-4 min-h-10" style={{ color: "var(--text-secondary)" }}>
                  {task.description || task.name}
                </p>

                <div className="grid grid-cols-2 gap-3 mt-4 text-xs">
                  <div className="rounded-lg p-3" style={{ backgroundColor: "var(--bg-secondary)" }}>
                    <p style={{ color: "var(--text-tertiary)" }}>下次执行</p>
                    <p className="mt-1 font-mono" style={{ color: task.next_run ? "var(--text-primary)" : "var(--text-tertiary)" }}>
                      {task.next_run || "—"}
                    </p>
                  </div>
                  <div className="rounded-lg p-3" style={{ backgroundColor: "var(--bg-secondary)" }}>
                    <p style={{ color: "var(--text-tertiary)" }}>最近执行</p>
                    <p className="mt-1" style={{ color: "var(--text-primary)" }}>
                      {task.last_run ? (
                        <>
                          <span
                            style={{
                              color: task.last_status === "success"
                                ? "var(--accent-green)"
                                : task.last_status === "skipped"
                                  ? "var(--accent-orange)"
                                  : "var(--accent-red)",
                            }}
                          >
                            {STATUS_LABEL[task.last_status || ""] || task.last_status}
                          </span>
                          <span className="font-mono ml-1" style={{ color: "var(--text-tertiary)" }}>{task.last_run}</span>
                        </>
                      ) : "暂无记录"}
                    </p>
                  </div>
                </div>

                {task.last_detail && (
                  <p className="text-xs mt-3 line-clamp-2" title={task.last_detail} style={{ color: "var(--text-tertiary)" }}>
                    {task.last_detail}
                  </p>
                )}

                <div className="flex flex-wrap gap-2 mt-auto pt-5">
                  <button
                    onClick={() => runTask(task, false)}
                    disabled={Boolean(busy)}
                    className="flex-1 min-w-28 px-3 py-2 rounded-lg text-sm font-medium text-white disabled:opacity-50"
                    style={{ backgroundColor: appearance.color }}
                  >
                    {realRunning ? "执行中..." : "▶ 立即执行"}
                  </button>
                  <button
                    onClick={() => runTask(task, true)}
                    disabled={Boolean(busy)}
                    className="px-3 py-2 rounded-lg text-sm font-medium disabled:opacity-50"
                    style={{ color: "var(--text-secondary)", backgroundColor: "var(--bg-tertiary)" }}
                  >
                    {dryRunning ? "模拟中..." : "🧪 模拟"}
                  </button>
                  <Link
                    href={`/purchase/logs?slot=${task.slot}`}
                    className="px-3 py-2 rounded-lg text-sm font-medium"
                    style={{ color: "var(--accent-blue)", backgroundColor: "var(--bg-tertiary)" }}
                  >
                    运行记录
                  </Link>
                </div>
              </section>
            );
          })}
        </div>
      )}

      <div className="rounded-xl px-4 py-3 text-xs leading-5"
        style={{ color: "var(--text-secondary)", backgroundColor: "rgba(56,139,253,0.08)", border: "1px solid rgba(56,139,253,0.18)" }}>
        任务启停会立即生效并持久化。停止单个任务不会影响其他任务；“全部停止”会保留每个任务的选择，点击“全部启动”时按上次配置恢复。
      </div>
    </div>
  );
}
