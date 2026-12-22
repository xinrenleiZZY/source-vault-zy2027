"use client";

/**
 * IT任务提醒（原生页）
 * 放置位置：jxspace-web/src/app/it-task-remind/page.tsx
 * 数据来源：/api/it-task-remind/*（由 jxspace-api 代理到 it-task-remind-service）
 */

import { useCallback, useEffect, useState } from "react";

interface RemindTask {
  task_name: string;
  department: string;
  priority: string;
  due: string;
}

interface RemindTarget {
  name: string;
  open_id: string | null;
  status: string;
  tasks: RemindTask[];
}

interface PreviewPayload {
  date: string;
  target_count: number;
  task_count: number;
  targets: RemindTarget[];
  text: string;
  meta: {
    records?: number;
    skipped_no_owner?: number;
    unresolved?: string[];
  };
}

interface HistoryRow {
  at: string;
  date: string;
  targets: number;
  tasks: number;
  message_id: string;
}

interface StatePayload {
  last_date: string | null;
  last_sent_at: string | null;
  history: HistoryRow[];
}

export default function ItTaskRemindPage() {
  const [preview, setPreview] = useState<PreviewPayload | null>(null);
  const [state, setState] = useState<StatePayload | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [previewRes, stateRes] = await Promise.all([
        fetch("/api/it-task-remind/preview", { cache: "no-store" }),
        fetch("/api/it-task-remind/state", { cache: "no-store" }),
      ]);
      const previewPayload = await previewRes.json();
      if (!previewRes.ok) {
        throw new Error(previewPayload.detail || `HTTP ${previewRes.status}`);
      }
      setPreview(previewPayload);
      if (stateRes.ok) {
        setState(await stateRes.json());
      }
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "加载失败");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  return (
    <div className="space-y-4">
      <header className="flex items-center justify-between">
        <div>
          <h1 className="text-lg font-semibold">📌 IT任务提醒</h1>
          <p className="text-xs text-gray-500">
            {preview
              ? `${preview.date} · ${preview.target_count} 人 / ${preview.task_count} 项`
              : "每天 10:00 在 IT 部群提醒未开始任务"}
          </p>
        </div>
        <button
          type="button"
          onClick={load}
          className="rounded border border-blue-500 px-3 py-1 text-sm text-blue-600 hover:bg-blue-50"
        >
          刷新
        </button>
      </header>

      {loading && <div className="rounded bg-white p-4 text-sm text-gray-500">加载中…</div>}
      {error && (
        <div className="rounded border border-red-200 bg-red-50 p-4 text-sm text-red-600">
          加载失败：{error}
        </div>
      )}

      {!loading && !error && preview && (
        <div className="grid gap-4 lg:grid-cols-2">
          <section className="rounded border border-gray-200 bg-white p-4">
            <h2 className="mb-3 text-sm font-medium">今日待提醒</h2>
            {preview.targets.length === 0 ? (
              <p className="text-sm text-gray-500">
                今天没有「未开始」且有 IT 对接人的任务，不会发消息。
              </p>
            ) : (
              <table className="w-full text-sm">
                <thead>
                  <tr className="text-left text-gray-500">
                    <th className="py-1">IT 对接人</th>
                    <th className="py-1">任务</th>
                    <th className="py-1">优先级</th>
                    <th className="py-1">预计完成</th>
                  </tr>
                </thead>
                <tbody>
                  {preview.targets.map((target) =>
                    target.tasks.map((task, index) => (
                      <tr key={`${target.name}-${task.task_name}`} className="border-t border-gray-100">
                        <td className="py-1">
                          {index === 0 ? (
                            <>
                              {target.name}
                              {!target.open_id && (
                                <span className="ml-1 text-xs text-amber-600">(未匹配群成员)</span>
                              )}
                            </>
                          ) : (
                            ""
                          )}
                        </td>
                        <td className="py-1">
                          {task.task_name}
                          <span className="ml-1 text-xs text-gray-400">{task.department}</span>
                        </td>
                        <td className="py-1">{task.priority}</td>
                        <td className="py-1">{task.due || "-"}</td>
                      </tr>
                    )),
                  )}
                </tbody>
              </table>
            )}
            {preview.meta && (
              <p className="mt-3 text-xs text-gray-400">
                读回 {preview.meta.records ?? "-"} 条，跳过无 IT 人员{" "}
                {preview.meta.skipped_no_owner ?? 0} 条
                {preview.meta.unresolved && preview.meta.unresolved.length > 0
                  ? `，未匹配：${preview.meta.unresolved.join("、")}`
                  : ""}
              </p>
            )}
          </section>

          <section className="rounded border border-gray-200 bg-white p-4">
            <h2 className="mb-3 text-sm font-medium">
              将要发送的群消息
              <span className="ml-2 text-xs font-normal text-gray-400">只读预览，不会真发</span>
            </h2>
            <pre className="max-h-[480px] overflow-auto whitespace-pre-wrap break-all rounded bg-gray-50 p-3 text-xs leading-6">
              {preview.text || "（无内容：今天不需要提醒）"}
            </pre>
          </section>

          <section className="rounded border border-gray-200 bg-white p-4 lg:col-span-2">
            <h2 className="mb-3 text-sm font-medium">最近发送记录</h2>
            {!state || state.history.length === 0 ? (
              <p className="text-sm text-gray-500">暂无记录</p>
            ) : (
              <table className="w-full text-sm">
                <thead>
                  <tr className="text-left text-gray-500">
                    <th className="py-1">时间</th>
                    <th className="py-1">人数 / 任务</th>
                    <th className="py-1">message_id</th>
                  </tr>
                </thead>
                <tbody>
                  {state.history.map((row) => (
                    <tr key={`${row.at}-${row.message_id}`} className="border-t border-gray-100">
                      <td className="py-1">{row.at}</td>
                      <td className="py-1">
                        {row.targets} 人 / {row.tasks} 项
                      </td>
                      <td className="py-1 text-xs text-gray-400">{row.message_id || "-"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </section>
        </div>
      )}
    </div>
  );
}
