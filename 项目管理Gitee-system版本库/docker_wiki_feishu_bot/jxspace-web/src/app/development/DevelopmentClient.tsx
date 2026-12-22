"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import type { KfwMeta, KfwTask } from "@/lib/kfw-api";
import { getKfwMeta, runKfwTask } from "@/lib/kfw-api";

function TaskCard({
  task,
  busy,
  onRun,
}: {
  task: KfwTask;
  busy: boolean;
  onRun: (task: KfwTask, dryRun: boolean) => void;
}) {
  return (
    <div className="jxspace-card flex flex-col">
      <div className="flex items-start justify-between gap-3">
        <div>
          <h3 className="text-sm font-semibold" style={{ color: "var(--text-primary)" }}>
            {task.title}
          </h3>
          <p className="text-xs mt-1 font-mono" style={{ color: "var(--text-tertiary)" }}>
            {task.task}
          </p>
        </div>
        <span className="text-xs px-2 py-1 rounded-full"
          style={{ color: "var(--accent-orange)", backgroundColor: "rgba(210,153,34,0.15)" }}>
          会产生飞书消息
        </span>
      </div>

      <p className="text-sm mt-3 leading-6" style={{ color: "var(--text-secondary)" }}>
        {task.description}
      </p>
      <p className="text-xs mt-3 leading-5" style={{ color: "var(--text-tertiary)" }}>
        {task.date_semantics}
      </p>

      <div className="mt-auto pt-4 flex flex-wrap gap-2">
        <button
          onClick={() => onRun(task, true)}
          disabled={busy}
          className="px-3 py-2 rounded-lg text-sm font-medium disabled:opacity-50"
          style={{ color: "var(--accent-blue)", backgroundColor: "var(--bg-tertiary)" }}
        >
          {busy ? "提交中..." : "🧪 模拟执行"}
        </button>
        <button
          onClick={() => onRun(task, false)}
          disabled={busy}
          className="px-3 py-2 rounded-lg text-sm font-medium text-white disabled:opacity-50"
          style={{ backgroundColor: "var(--accent-red)" }}
        >
          真实执行
        </button>
      </div>
      <p className="text-[11px] mt-2" style={{ color: "var(--text-tertiary)" }}>
        默认 cron：{task.default_cron}
      </p>
    </div>
  );
}

export default function DevelopmentClient() {
  const [meta, setMeta] = useState<KfwMeta | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState("");
  const [message, setMessage] = useState("");

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const response = await getKfwMeta();
      setMeta(response.data);
    } catch (exc) {
      setMessage(exc instanceof Error ? exc.message : "加载任务失败");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const run = useCallback(async (task: KfwTask, dryRun: boolean) => {
    if (!dryRun) {
      const okay = window.confirm(
        `确定真实执行「${task.title}」吗？\n\n这会读取飞书表格并可能发送消息或写入汇总表。`,
      );
      if (!okay) return;
    }
    setBusy(task.task);
    setMessage("");
    try {
      const response = await runKfwTask(task.task, { dry_run: dryRun }, true);
      if (!response.ok) {
        setMessage(`执行失败：${response.message}（${response.code}）`);
      } else {
        setMessage(
          `${dryRun ? "模拟" : "真实"}任务已提交${response.run_id ? `，run_id=${response.run_id}` : ""}。执行结果请到运行日志查看。`,
        );
      }
    } catch (exc) {
      setMessage(exc instanceof Error ? exc.message : "提交任务失败");
    } finally {
      setBusy("");
    }
  }, []);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold" style={{ color: "var(--text-primary)" }}>
            🧾 开发部日常问题记录
          </h1>
          <p className="text-sm mt-1" style={{ color: "var(--text-secondary)" }}>
            催填、检查、未填通报和周汇总
          </p>
        </div>
        <div className="flex gap-2">
          <Link href="/development/config" className="px-3 py-2 rounded-lg text-sm"
            style={{ color: "var(--accent-blue)", backgroundColor: "var(--bg-tertiary)" }}>
            ⚙️ 配置中心
          </Link>
          <Link href="/development/schedules" className="px-3 py-2 rounded-lg text-sm"
            style={{ color: "var(--accent-blue)", backgroundColor: "var(--bg-tertiary)" }}>
            ⏰ 调度设置
          </Link>
          <Link href="/development/logs" className="px-3 py-2 rounded-lg text-sm"
            style={{ color: "var(--accent-blue)", backgroundColor: "var(--bg-tertiary)" }}>
            📜 运行日志
          </Link>
          <button onClick={load} disabled={loading}
            className="px-3 py-2 rounded-lg text-sm font-medium text-white disabled:opacity-50"
            style={{ backgroundColor: "var(--accent-blue)" }}>
            {loading ? "加载中" : "刷新"}
          </button>
        </div>
      </div>

      {meta && (
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
          <div className="jxspace-card">
            <p className="text-xs" style={{ color: "var(--text-tertiary)" }}>任务数量</p>
            <p className="text-2xl font-bold mt-1" style={{ color: "var(--text-primary)" }}>{meta.tasks.length}</p>
          </div>
          <div className="jxspace-card">
            <p className="text-xs" style={{ color: "var(--text-tertiary)" }}>自带调度</p>
            <p className="text-lg font-semibold mt-1" style={{ color: meta.scheduler_enabled ? "var(--accent-green)" : "var(--accent-orange)" }}>
              {meta.scheduler_enabled ? "运行中" : "已关闭"}
            </p>
          </div>
          <div className="jxspace-card">
            <p className="text-xs" style={{ color: "var(--text-tertiary)" }}>安全模式</p>
            <p className="text-lg font-semibold mt-1" style={{ color: meta.dry_run ? "var(--accent-green)" : "var(--accent-red)" }}>
              {meta.dry_run ? "Dry-run" : "真实执行"}
            </p>
          </div>
          <div className="jxspace-card">
            <p className="text-xs" style={{ color: "var(--text-tertiary)" }}>星期口径</p>
            <p className="text-sm font-medium mt-2" style={{ color: "var(--text-secondary)" }}>周一至周六填写</p>
          </div>
        </div>
      )}

      {meta?.dry_run && (
        <div className="rounded-lg px-4 py-3 text-sm"
          style={{ color: "var(--accent-green)", backgroundColor: "rgba(63,185,80,0.12)" }}>
          当前服务处于 dry-run：模拟执行不会发送消息或写入汇总表；“真实执行”按钮会按确认结果覆盖单次 dry-run。
        </div>
      )}

      {message && (
        <div className="rounded-lg px-4 py-3 text-sm"
          style={{ color: message.includes("失败") ? "var(--accent-red)" : "var(--accent-blue)",
                   backgroundColor: message.includes("失败") ? "rgba(248,81,73,0.12)" : "rgba(56,139,253,0.12)" }}>
          {message}
        </div>
      )}

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {meta?.tasks.map((task) => (
          <TaskCard key={task.task} task={task} busy={busy === task.task} onRun={run} />
        ))}
      </div>

      {!meta && !loading && (
        <div className="jxspace-card text-sm" style={{ color: "var(--text-secondary)" }}>
          暂无任务元信息，请检查 kfw-service。
        </div>
      )}
    </div>
  );
}
