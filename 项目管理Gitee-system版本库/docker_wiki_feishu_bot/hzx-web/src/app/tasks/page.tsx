import { getTasks } from "@/lib/api";
import Link from "next/link";

export default async function TasksPage() {
  const tasks = await getTasks().catch(() => []);

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-semibold" style={{ color: "var(--text-primary)" }}>
            📋 任务管理
          </h1>
          <p className="text-sm mt-1" style={{ color: "var(--text-secondary)" }}>
            共 {tasks.length} 个定时任务
          </p>
        </div>
      </div>

      <div
        className="rounded-xl overflow-hidden"
        style={{
          backgroundColor: "var(--card-bg)",
          border: "1px solid var(--border-color)",
          boxShadow: "var(--card-shadow)",
        }}
      >
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr style={{ backgroundColor: "var(--bg-secondary)" }}>
                <th className="text-left px-4 py-3 font-medium" style={{ color: "var(--text-secondary)" }}>名称</th>
                <th className="text-left px-4 py-3 font-medium" style={{ color: "var(--text-secondary)" }}>调度方式</th>
                <th className="text-left px-4 py-3 font-medium" style={{ color: "var(--text-secondary)" }}>状态</th>
                <th className="text-left px-4 py-3 font-medium" style={{ color: "var(--text-secondary)" }}>消息</th>
                <th className="text-right px-4 py-3 font-medium" style={{ color: "var(--text-secondary)" }}>运行次数</th>
                <th className="text-right px-4 py-3 font-medium" style={{ color: "var(--text-secondary)" }}>创建时间</th>
              </tr>
            </thead>
            <tbody>
              {tasks.length === 0 ? (
                <tr>
                  <td colSpan={6} className="text-center py-8" style={{ color: "var(--text-tertiary)" }}>
                    暂无任务
                  </td>
                </tr>
              ) : (
                tasks.map((task) => (
                  <tr
                    key={task.id}
                    className="border-t transition-colors [&:hover]:bg-[var(--hover-bg)]"
                    style={{ borderColor: "var(--border-color)" }}
                  >
                    <td className="px-4 py-3">
                      <Link
                        href={`/tasks/${task.id}`}
                        className="font-medium hover:underline"
                        style={{ color: "var(--accent-blue)" }}
                      >
                        {task.name}
                      </Link>
                    </td>
                    <td className="px-4 py-3 text-xs" style={{ color: "var(--text-secondary)" }}>
                      {task.schedule_type === "cron" ? (
                        <code className="px-1.5 py-0.5 rounded" style={{ backgroundColor: "var(--bg-tertiary)" }}>
                          {task.cron_expr}
                        </code>
                      ) : (
                        `每 ${task.interval_seconds}s`
                      )}
                    </td>
                    <td className="px-4 py-3">
                      {task.enabled ? (
                        <span className="text-xs font-medium px-2 py-0.5 rounded" style={{ color: "var(--accent-green)", backgroundColor: "rgba(63,185,80,0.15)" }}>启用</span>
                      ) : (
                        <span className="text-xs font-medium px-2 py-0.5 rounded" style={{ color: "var(--text-tertiary)", backgroundColor: "var(--bg-tertiary)" }}>停用</span>
                      )}
                    </td>
                    <td className="px-4 py-3 max-w-48 truncate text-xs" style={{ color: "var(--text-secondary)" }} title={task.message}>
                      {task.message}
                    </td>
                    <td className="px-4 py-3 text-right" style={{ color: "var(--text-primary)" }}>
                      {task.stats.total_runs}
                    </td>
                    <td className="px-4 py-3 text-right text-xs" style={{ color: "var(--text-tertiary)" }}>
                      {task.created_at}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
