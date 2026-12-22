"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import type { KfwLog, KfwTask } from "@/lib/kfw-api";
import { getKfwLog, getKfwMeta } from "@/lib/kfw-api";

export default function LogsClient() {
  const [tasks, setTasks] = useState<KfwTask[]>([]);
  const [selected, setSelected] = useState("check");
  const [log, setLog] = useState<KfwLog | null>(null);
  const [loading, setLoading] = useState(false);
  const [message, setMessage] = useState("");

  useEffect(() => {
    getKfwMeta()
      .then((response) => {
        setTasks(response.data.tasks);
        if (response.data.tasks.length > 0) setSelected(response.data.tasks[0].task);
      })
      .catch((exc) => setMessage(exc instanceof Error ? exc.message : "加载任务失败"));
  }, []);

  const load = useCallback(async (task: string) => {
    setLoading(true);
    setMessage("");
    try {
      const response = await getKfwLog(task, 300);
      setLog(response.data);
    } catch (exc) {
      setMessage(exc instanceof Error ? exc.message : "读取日志失败");
      setLog(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { load(selected); }, [selected, load]);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold" style={{ color: "var(--text-primary)" }}>
            📜 开发部任务日志
          </h1>
          <p className="text-sm mt-1" style={{ color: "var(--text-secondary)" }}>
            查看每个任务最新一次运行的日志尾部
          </p>
        </div>
        <Link href="/development" className="px-3 py-2 rounded-lg text-sm"
          style={{ color: "var(--accent-blue)", backgroundColor: "var(--bg-tertiary)" }}>
          ← 任务面板
        </Link>
      </div>

      <div className="flex flex-wrap gap-2">
        {tasks.map((task) => (
          <button key={task.task} onClick={() => setSelected(task.task)}
            className="px-3 py-2 rounded-lg text-sm font-medium"
            style={{ color: selected === task.task ? "#fff" : "var(--text-secondary)",
                     backgroundColor: selected === task.task ? "var(--accent-blue)" : "var(--bg-tertiary)" }}>
            {task.title}
          </button>
        ))}
        <button onClick={() => load(selected)} disabled={loading}
          className="px-3 py-2 rounded-lg text-sm font-medium text-white disabled:opacity-50"
          style={{ backgroundColor: "var(--accent-green)" }}>
          {loading ? "读取中..." : "刷新日志"}
        </button>
      </div>

      {message && (
        <div className="rounded-lg px-4 py-2 text-sm"
          style={{ color: "var(--accent-red)", backgroundColor: "rgba(248,81,73,0.12)" }}>
          {message}
        </div>
      )}

      <div className="jxspace-card">
        <div className="flex items-center justify-between gap-3 mb-3">
          <p className="text-xs font-mono" style={{ color: "var(--text-tertiary)" }}>
            {log?.path || "暂无日志文件"}
          </p>
          <p className="text-xs" style={{ color: "var(--text-tertiary)" }}>
            {log?.mtime || ""}
          </p>
        </div>
        <pre className="text-xs leading-5 overflow-auto max-h-[560px] p-3 rounded-lg"
          style={{ color: "var(--text-secondary)", backgroundColor: "var(--bg-secondary)" }}>
          {log?.lines?.length ? log.lines.join("\n") : "暂无日志内容"}
        </pre>
      </div>
    </div>
  );
}
