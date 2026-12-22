import { getStats } from "@/lib/api";

export default async function DashboardStats() {
  const stats = await getStats().catch(() => null);
  if (!stats) return null;

  const rate = stats.success_rate;
  const rateColor =
    rate === null
      ? "var(--text-tertiary)"
      : rate >= 90
      ? "var(--accent-green)"
      : rate >= 70
      ? "var(--accent-orange)"
      : "var(--accent-red)";

  return (
    <div className="jxspace-card">
      <h3 className="text-sm font-semibold mb-4" style={{ color: "var(--text-primary)" }}>
        📊 运行统计
      </h3>

      {/* Progress bars */}
      <div className="space-y-3">
        <div>
          <div className="flex justify-between text-xs mb-1">
            <span style={{ color: "var(--text-secondary)" }}>总运行次数</span>
            <span className="font-medium" style={{ color: "var(--text-primary)" }}>
              {stats.total_runs.toLocaleString()}
            </span>
          </div>
          <div
            className="h-2 rounded-full overflow-hidden"
            style={{ backgroundColor: "var(--bg-tertiary)" }}
          >
            <div
              className="h-full rounded-full transition-all"
              style={{
                width: `${Math.min(stats.total_runs / 10, 100)}%`,
                backgroundColor: "var(--accent-blue)",
              }}
            />
          </div>
        </div>
        <div>
          <div className="flex justify-between text-xs mb-1">
            <span style={{ color: "var(--text-secondary)" }}>今日运行</span>
            <span className="font-medium" style={{ color: "var(--text-primary)" }}>
              {stats.today_runs}
            </span>
          </div>
          <div
            className="h-2 rounded-full overflow-hidden"
            style={{ backgroundColor: "var(--bg-tertiary)" }}
          >
            <div
              className="h-full rounded-full transition-all"
              style={{
                width: `${Math.min(stats.today_runs * 5, 100)}%`,
                backgroundColor: "var(--accent-green)",
              }}
            />
          </div>
        </div>
      </div>

      {/* Stat grid */}
      <div className="mt-4 grid grid-cols-2 gap-3">
        <div
          className="rounded-lg p-3 text-center"
          style={{ backgroundColor: "var(--bg-secondary)" }}
        >
          <p className="text-lg font-semibold" style={{ color: "var(--accent-green)" }}>
            {stats.success_count.toLocaleString()}
          </p>
          <p className="text-xs" style={{ color: "var(--text-secondary)" }}>
            成功
          </p>
        </div>
        <div
          className="rounded-lg p-3 text-center"
          style={{ backgroundColor: "var(--bg-secondary)" }}
        >
          <p className="text-lg font-semibold" style={{ color: "var(--accent-red)" }}>
            {stats.fail_count.toLocaleString()}
          </p>
          <p className="text-xs" style={{ color: "var(--text-secondary)" }}>
            失败
          </p>
        </div>
        <div
          className="rounded-lg p-3 text-center"
          style={{ backgroundColor: "var(--bg-secondary)" }}
        >
          <p
            className="text-lg font-semibold"
            style={{ color: rateColor }}
          >
            {rate !== null ? `${rate}%` : "-"}
          </p>
          <p className="text-xs" style={{ color: "var(--text-secondary)" }}>
            成功率
          </p>
        </div>
        <div
          className="rounded-lg p-3 text-center"
          style={{ backgroundColor: "var(--bg-secondary)" }}
        >
          <p className="text-lg font-semibold" style={{ color: "var(--accent-blue)" }}>
            {stats.enabled_tasks}/{stats.total_tasks}
          </p>
          <p className="text-xs" style={{ color: "var(--text-secondary)" }}>
            启用/总任务
          </p>
        </div>
      </div>
    </div>
  );
}
