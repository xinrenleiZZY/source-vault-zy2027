"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import type { KfwSchedule } from "@/lib/kfw-api";
import { getKfwSchedules, updateKfwSchedule } from "@/lib/kfw-api";

export default function SchedulesClient() {
  const [items, setItems] = useState<KfwSchedule[]>([]);
  const [enabled, setEnabled] = useState(true);
  const [crons, setCrons] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState("");
  const [message, setMessage] = useState("");
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const response = await getKfwSchedules();
      setItems(response.data.items);
      setEnabled(response.data.enabled);
      setCrons(Object.fromEntries(response.data.items.map((item) => [item.task, item.cron])));
    } catch (exc) {
      setMessage(exc instanceof Error ? exc.message : "加载调度失败");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { load(); }, [load]);

  const save = async (item: KfwSchedule, patch: { cron?: string; enabled?: boolean }) => {
    setBusy(item.task);
    setMessage("");
    try {
      const response = await updateKfwSchedule(item.task, patch);
      setMessage(`${item.task} 已更新`);
      await load();
      if (!response.ok) setMessage(`更新失败：${response.message}`);
    } catch (exc) {
      setMessage(exc instanceof Error ? exc.message : "更新失败");
    } finally {
      setBusy("");
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold" style={{ color: "var(--text-primary)" }}>
            ⏰ 开发部任务调度
          </h1>
          <p className="text-sm mt-1" style={{ color: "var(--text-secondary)" }}>
            cron 为标准 5 字段；修改后由 kfw-service 持久化到 PostgreSQL
          </p>
        </div>
        <div className="flex gap-2">
          <Link href="/development" className="px-3 py-2 rounded-lg text-sm"
            style={{ color: "var(--accent-blue)", backgroundColor: "var(--bg-tertiary)" }}>
            ← 任务面板
          </Link>
          <button onClick={load} disabled={loading}
            className="px-3 py-2 rounded-lg text-sm font-medium text-white disabled:opacity-50"
            style={{ backgroundColor: "var(--accent-blue)" }}>
            刷新
          </button>
        </div>
      </div>

      {!enabled && (
        <div className="rounded-lg px-4 py-3 text-sm"
          style={{ color: "var(--accent-orange)", backgroundColor: "rgba(210,153,34,0.12)" }}>
          自带调度器总开关已关闭，定时任务需要由外部调度或手动触发。
        </div>
      )}
      {message && (
        <div className="rounded-lg px-4 py-2 text-sm"
          style={{ color: message.includes("失败") ? "var(--accent-red)" : "var(--accent-green)",
                   backgroundColor: message.includes("失败") ? "rgba(248,81,73,0.12)" : "rgba(63,185,80,0.12)" }}>
          {message}
        </div>
      )}

      <div className="jxspace-card overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr style={{ backgroundColor: "var(--bg-secondary)" }}>
              {["任务", "启用", "Cron", "下次执行", "操作"].map((label) => (
                <th key={label} className="text-left px-4 py-3 font-medium"
                  style={{ color: "var(--text-secondary)" }}>{label}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {items.map((item) => (
              <tr key={item.task} className="border-t" style={{ borderColor: "var(--border-color)" }}>
                <td className="px-4 py-3 font-mono" style={{ color: "var(--text-primary)" }}>{item.task}</td>
                <td className="px-4 py-3">
                  <span className="text-xs px-2 py-1 rounded-full"
                    style={{ color: item.enabled ? "var(--accent-green)" : "var(--text-tertiary)",
                             backgroundColor: "var(--bg-tertiary)" }}>
                    {item.enabled ? "启用" : "暂停"}
                  </span>
                </td>
                <td className="px-4 py-3">
                  <input
                    value={crons[item.task] ?? ""}
                    onChange={(event) => setCrons((prev) => ({ ...prev, [item.task]: event.target.value }))}
                    className="w-44 px-2 py-1 rounded text-xs font-mono outline-none"
                    style={{ color: "var(--text-primary)", backgroundColor: "var(--bg-secondary)",
                             border: "1px solid var(--border-color)" }}
                  />
                </td>
                <td className="px-4 py-3 text-xs" style={{ color: "var(--text-tertiary)" }}>
                  {item.next_run || "-"}
                </td>
                <td className="px-4 py-3">
                  <div className="flex gap-2">
                    <button onClick={() => save(item, { cron: crons[item.task] })} disabled={busy === item.task}
                      className="text-xs px-2 py-1 rounded"
                      style={{ color: "var(--accent-blue)", backgroundColor: "var(--bg-tertiary)" }}>
                      保存
                    </button>
                    <button onClick={() => save(item, { enabled: !item.enabled })} disabled={busy === item.task}
                      className="text-xs px-2 py-1 rounded"
                      style={{ color: item.enabled ? "var(--accent-red)" : "var(--accent-green)",
                               backgroundColor: "var(--bg-tertiary)" }}>
                      {item.enabled ? "暂停" : "启用"}
                    </button>
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {items.length === 0 && !loading && (
          <p className="p-6 text-sm" style={{ color: "var(--text-tertiary)" }}>暂无调度数据</p>
        )}
      </div>
    </div>
  );
}
