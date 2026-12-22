"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import type {
  PurchaseLogItem,
  PurchaseSchedulerStatus,
  PurchaseTask,
} from "@/lib/product-api";
import {
  getPurchaseLogs,
  getPurchaseSchedulerStatus,
  startPurchaseScheduler,
  stopPurchaseScheduler,
} from "@/lib/product-api";

const TASK_VISUALS: Record<string, { icon: string; color: string }> = {
  morning: { icon: "☀️", color: "var(--accent-blue)" },
  due: { icon: "⏰", color: "var(--accent-orange)" },
  nightly: { icon: "🔄", color: "#8250df" },
  // 历史日志槽位
  sample_due: { icon: "📦", color: "#8250df" },
  order_due: { icon: "🛒", color: "var(--accent-orange)" },
  evening: { icon: "🌙", color: "var(--accent-red)" },
};

function tasksFromStatus(status: PurchaseSchedulerStatus): PurchaseTask[] {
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

export default function PurchaseClient({ personCount }: { personCount: number }) {
  const [status, setStatus] = useState<PurchaseSchedulerStatus | null>(null);
  const [logs, setLogs] = useState<PurchaseLogItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");

  const load = useCallback(async () => {
    try {
      const [scheduler, logResult] = await Promise.all([
        getPurchaseSchedulerStatus(),
        getPurchaseLogs(8),
      ]);
      setStatus(scheduler);
      setLogs(logResult.logs);
    } catch (error) {
      setMessage(`❌ 加载失败：${error instanceof Error ? error.message : "未知错误"}`);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const toggleAll = async () => {
    const shouldStop = Boolean(status?.enabled_count);
    if (shouldStop && !confirm("确定停止全部采购进度定时任务？单项配置会保留。")) return;
    setBusy(true);
    setMessage("");
    try {
      const response = shouldStop ? await stopPurchaseScheduler() : await startPurchaseScheduler();
      setStatus(response.scheduler);
      setMessage(`✅ ${response.msg}`);
      setLogs((await getPurchaseLogs(8)).logs);
    } catch (error) {
      setMessage(`❌ 操作失败：${error instanceof Error ? error.message : "未知错误"}`);
    } finally {
      setBusy(false);
    }
  };

  const tasks = status ? tasksFromStatus(status) : [];
  const enabledCount = status?.enabled_count ?? tasks.filter((task) => task.enabled).length;
  const statusColor = (value: string) =>
    value === "success" ? "var(--accent-green)" : value === "skipped" ? "var(--accent-orange)" : "var(--accent-red)";
  const statusText = (value: string) =>
    value === "success" ? "成功" : value === "skipped" ? "待补充" : "失败";

  return (
    <div className="space-y-6">
      <section
        className="jxspace-card overflow-hidden"
        style={{
          background: enabledCount
            ? "linear-gradient(125deg, rgba(63,185,80,0.13), transparent 48%), linear-gradient(320deg, rgba(56,139,253,0.10), transparent 52%)"
            : "linear-gradient(125deg, rgba(139,148,158,0.10), transparent 52%)",
        }}
      >
        <div className="flex flex-wrap items-start justify-between gap-6">
          <div className="max-w-2xl">
            <div className="flex items-center gap-2">
              <span
                className="text-xs px-2.5 py-1 rounded-full font-medium"
                style={{
                  color: enabledCount ? "var(--accent-green)" : "var(--text-tertiary)",
                  backgroundColor: enabledCount ? "rgba(63,185,80,0.13)" : "var(--bg-tertiary)",
                }}
              >
                {enabledCount ? "● 自动提醒运行中" : "○ 自动提醒已暂停"}
              </span>
              <span className="text-xs" style={{ color: "var(--text-tertiary)" }}>
                北京时间 {status?.timezone || "Asia/Shanghai"}
              </span>
            </div>
            <h2 className="text-xl font-semibold mt-4" style={{ color: "var(--text-primary)" }}>
              采购进度自动跟进
            </h2>
            <p className="text-sm mt-2 leading-6" style={{ color: "var(--text-secondary)" }}>
              每周一、三、五进行两次填表检查；每天汇总寄样与下单到期记录，23:00 同步汇总表并处理历史清理。所有任务可独立启停、模拟和追踪运行结果。
            </p>
            <div className="flex flex-wrap gap-3 mt-5">
              {[0, 1, 2, 3].map((position) => {
                const task = tasks[position];
                if (!task) return null;
                const visual = TASK_VISUALS[task.slot] || { icon: "⏰", color: "var(--accent-blue)" };
                return (
                  <span
                    key={task.slot}
                    className="inline-flex items-center gap-2 text-xs px-2.5 py-1.5 rounded-lg"
                    style={{
                      color: task.enabled ? "var(--text-primary)" : "var(--text-tertiary)",
                      backgroundColor: "var(--bg-secondary)",
                      border: "1px solid var(--border-color)",
                    }}
                  >
                    <span>{visual.icon}</span>
                    <span>{task.time}</span>
                    <span
                      className="w-1.5 h-1.5 rounded-full"
                      style={{ backgroundColor: task.enabled ? "var(--accent-green)" : "var(--border-color)" }}
                    />
                  </span>
                );
              })}
            </div>
          </div>
          <div className="flex flex-col items-stretch gap-2 min-w-44">
            <div className="grid grid-cols-2 gap-2 text-center">
              <div className="rounded-xl px-3 py-3" style={{ backgroundColor: "var(--bg-secondary)" }}>
                <p className="text-2xl font-semibold" style={{ color: "var(--accent-green)" }}>{enabledCount}</p>
                <p className="text-xs mt-0.5" style={{ color: "var(--text-tertiary)" }}>运行任务</p>
              </div>
              <div className="rounded-xl px-3 py-3" style={{ backgroundColor: "var(--bg-secondary)" }}>
                <p className="text-2xl font-semibold" style={{ color: "var(--text-primary)" }}>{personCount}</p>
                <p className="text-xs mt-0.5" style={{ color: "var(--text-tertiary)" }}>采购人员</p>
              </div>
            </div>
            <Link
              href="/purchase/tasks"
              className="px-4 py-2.5 rounded-lg text-sm font-medium text-white text-center"
              style={{ backgroundColor: "var(--accent-blue)" }}
            >
              进入任务中心 →
            </Link>
            <button
              onClick={toggleAll}
              disabled={busy || loading}
              className="px-4 py-2.5 rounded-lg text-sm font-medium disabled:opacity-50"
              style={{
                color: enabledCount ? "var(--accent-red)" : "var(--accent-green)",
                backgroundColor: "var(--bg-secondary)",
                border: "1px solid var(--border-color)",
              }}
            >
              {busy ? "处理中..." : enabledCount ? "停止全部任务" : "启动全部任务"}
            </button>
          </div>
        </div>
      </section>

      {message && (
        <div
          className="rounded-lg px-4 py-2 text-sm"
          style={{
            color: message.includes("❌") ? "var(--accent-red)" : "var(--accent-green)",
            backgroundColor: message.includes("❌") ? "rgba(248,81,73,0.12)" : "rgba(63,185,80,0.12)",
          }}
        >
          {message}
        </div>
      )}

      <div className="grid grid-cols-1 xl:grid-cols-3 gap-4">
        <div className="xl:col-span-2 jxspace-card">
          <div className="flex items-center justify-between gap-3 mb-4">
            <div>
              <h3 className="text-sm font-semibold" style={{ color: "var(--text-primary)" }}>任务概览</h3>
              <p className="text-xs mt-1" style={{ color: "var(--text-tertiary)" }}>点击进入任务中心调整单项启停</p>
            </div>
            <Link href="/purchase/tasks" className="text-xs hover:underline" style={{ color: "var(--accent-blue)" }}>
              管理全部 →
            </Link>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            {tasks.map((task) => {
              const visual = TASK_VISUALS[task.slot] || { icon: "⏰", color: "var(--accent-blue)" };
              return (
                <Link
                  key={task.slot}
                  href="/purchase/tasks"
                  className="rounded-xl p-3 transition-colors hover:bg-[var(--hover-bg)]"
                  style={{ backgroundColor: "var(--bg-secondary)", border: "1px solid var(--border-color)" }}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="flex items-center gap-2 text-sm font-medium" style={{ color: "var(--text-primary)" }}>
                      <span>{visual.icon}</span>
                      {task.title}
                    </span>
                    <span
                      className="text-xs px-2 py-0.5 rounded-full"
                      style={{
                        color: task.enabled ? "var(--accent-green)" : "var(--text-tertiary)",
                        backgroundColor: task.enabled ? "rgba(63,185,80,0.12)" : "var(--bg-tertiary)",
                      }}
                    >
                      {task.enabled ? "运行中" : "已暂停"}
                    </span>
                  </div>
                  <p className="text-xs mt-2" style={{ color: visual.color }}>
                    {task.frequency ? `${task.frequency} ${task.time}` : task.schedule}
                  </p>
                  <p className="text-xs mt-1 truncate" style={{ color: "var(--text-tertiary)" }}>
                    下次：{task.next_run || "—"}
                  </p>
                </Link>
              );
            })}
          </div>
        </div>

        <div className="space-y-4">
          <Link href="/purchase/persons" className="jxspace-card block transition-transform hover:-translate-y-0.5">
            <div className="flex items-center gap-3">
              <div className="w-10 h-10 rounded-xl flex items-center justify-center text-lg" style={{ backgroundColor: "rgba(56,139,253,0.12)" }}>👥</div>
              <div>
                <p className="text-sm font-semibold" style={{ color: "var(--text-primary)" }}>采购人员</p>
                <p className="text-xs mt-0.5" style={{ color: "var(--text-tertiary)" }}>{personCount} 人 · 管理接收人与角色</p>
              </div>
            </div>
          </Link>
          <Link href="/purchase/logs" className="jxspace-card block transition-transform hover:-translate-y-0.5">
            <div className="flex items-center gap-3">
              <div className="w-10 h-10 rounded-xl flex items-center justify-center text-lg" style={{ backgroundColor: "rgba(210,153,34,0.12)" }}>📜</div>
              <div>
                <p className="text-sm font-semibold" style={{ color: "var(--text-primary)" }}>运行日志</p>
                <p className="text-xs mt-0.5" style={{ color: "var(--text-tertiary)" }}>查看每次任务结果与完整输出</p>
              </div>
            </div>
          </Link>
        </div>
      </div>

      <div className="jxspace-card">
        <div className="flex items-center justify-between gap-3 mb-3">
          <div>
            <h3 className="text-sm font-semibold" style={{ color: "var(--text-primary)" }}>最近运行</h3>
            <p className="text-xs mt-1" style={{ color: "var(--text-tertiary)" }}>最近 {logs.length} 次采购提醒执行结果</p>
          </div>
          <Link href="/purchase/logs" className="text-xs hover:underline" style={{ color: "var(--accent-blue)" }}>
            全部日志 →
          </Link>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr style={{ backgroundColor: "var(--bg-secondary)" }}>
                {["触发时间", "任务", "状态", "发送", "摘要"].map((label) => (
                  <th key={label} className={`px-4 py-3 font-medium ${label === "状态" || label === "发送" ? "text-center" : "text-left"}`} style={{ color: "var(--text-secondary)" }}>
                    {label}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {loading ? (
                <tr><td colSpan={5} className="text-center py-7" style={{ color: "var(--text-tertiary)" }}>加载中...</td></tr>
              ) : logs.length === 0 ? (
                <tr><td colSpan={5} className="text-center py-7" style={{ color: "var(--text-tertiary)" }}>暂无运行记录</td></tr>
              ) : logs.map((log) => (
                <tr key={log.id} className="border-t" style={{ borderColor: "var(--border-color)" }}>
                  <td className="px-4 py-3 font-mono text-xs whitespace-nowrap" style={{ color: "var(--text-secondary)" }}>{log.trigger_time}</td>
                  <td className="px-4 py-3" style={{ color: "var(--text-primary)" }}>{log.slot_name}</td>
                  <td className="px-4 py-3 text-center">
                    <span className="text-xs px-2 py-0.5 rounded-full" style={{ color: statusColor(log.status), backgroundColor: "var(--bg-tertiary)" }}>
                      {statusText(log.status)}
                    </span>
                  </td>
                  <td className="px-4 py-3 text-center" style={{ color: "var(--text-primary)" }}>{log.sent_count}</td>
                  <td className="px-4 py-3 text-xs max-w-md truncate" title={log.detail} style={{ color: "var(--text-tertiary)" }}>{log.detail || "-"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
