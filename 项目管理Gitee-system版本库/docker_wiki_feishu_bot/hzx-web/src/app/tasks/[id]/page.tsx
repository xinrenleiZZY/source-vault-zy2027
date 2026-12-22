import { getTask } from "@/lib/api";
import Link from "next/link";

export default async function TaskDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  const task = await getTask(id).catch(() => null);
  if (!task) {
    return (
      <div className="text-center py-12">
        <p style={{ color: "var(--text-secondary)" }}>任务不存在</p>
        <Link href="/tasks" className="text-sm mt-2 inline-block hover:underline" style={{ color: "var(--accent-blue)" }}>
          ← 返回任务列表
        </Link>
      </div>
    );
  }

  const s = task.stats;

  return (
    <div className="space-y-6">
      <div>
        <Link href="/tasks" className="text-sm hover:underline" style={{ color: "var(--accent-blue)" }}>
          ← 返回任务列表
        </Link>
        <h1 className="text-2xl font-semibold mt-2" style={{ color: "var(--text-primary)" }}>
          {task.name}
        </h1>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        {/* Basic info */}
        <div
          className="rounded-xl p-6"
          style={{
            backgroundColor: "var(--card-bg)",
            border: "1px solid var(--border-color)",
            boxShadow: "var(--card-shadow)",
          }}
        >
          <h2 className="text-sm font-semibold mb-4" style={{ color: "var(--text-primary)" }}>
            基本信息
          </h2>
          <dl className="space-y-3 text-sm">
            {[
              ["状态", task.enabled ? "✅ 启用" : "⏸️ 停用"],
              ["调度类型", task.schedule_type === "cron" ? `Cron: ${task.cron_expr}` : `间隔: ${task.interval_seconds}s`],
              ["发送方式", task.send_type],
              ["消息内容", task.message],
              ["创建时间", task.created_at],
            ].map(([k, v]) => (
              <div key={k} className="flex justify-between">
                <dt style={{ color: "var(--text-secondary)" }}>{k}</dt>
                <dd className="text-right max-w-48 truncate" style={{ color: "var(--text-primary)" }} title={v}>{v}</dd>
              </div>
            ))}
          </dl>
        </div>

        {/* Stats */}
        <div
          className="rounded-xl p-6"
          style={{
            backgroundColor: "var(--card-bg)",
            border: "1px solid var(--border-color)",
            boxShadow: "var(--card-shadow)",
          }}
        >
          <h2 className="text-sm font-semibold mb-4" style={{ color: "var(--text-primary)" }}>
            运行统计
          </h2>
          <dl className="space-y-3 text-sm">
            {[
              ["总运行次数", s.total_runs.toString()],
              ["成功次数", s.success_count.toString()],
              ["失败次数", s.fail_count.toString()],
              ["上次运行", s.last_run_time || "-"],
              ["上次耗时", s.last_duration ? `${s.last_duration.toFixed(1)}s` : "-"],
            ].map(([k, v]) => (
              <div key={k} className="flex justify-between">
                <dt style={{ color: "var(--text-secondary)" }}>{k}</dt>
                <dd style={{ color: "var(--text-primary)" }}>{v}</dd>
              </div>
            ))}
          </dl>
        </div>
      </div>
    </div>
  );
}
