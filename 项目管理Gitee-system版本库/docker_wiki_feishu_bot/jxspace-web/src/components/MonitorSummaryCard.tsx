import { getMonitorGroups, getMonitorLogs, getMonitorProducts } from "@/lib/api";
import Link from "next/link";

export default async function MonitorSummaryCard() {
  const [groups, logs, products] = await Promise.all([
    getMonitorGroups().catch(() => null),
    getMonitorLogs(5).catch(() => null),
    getMonitorProducts().catch(() => null),
  ]);

  const totalMessages = groups?.groups.reduce((s, g) => s + g.message_count, 0) || 0;
  const totalProducts = products?.total || 0;
  const recentLog = logs?.logs?.[0];

  return (
    <div className="jxspace-card">
      <div className="flex items-center justify-between mb-4">
        <div className="flex items-center gap-2">
          <h3 className="text-sm font-semibold" style={{ color: "var(--text-primary)" }}>
            📡 群监控状态
          </h3>
          {recentLog && (
            <span
              className="relative flex h-2 w-2"
            >
              <span
                className="animate-ping absolute inline-flex h-full w-full rounded-full opacity-75"
                style={{ backgroundColor: "var(--accent-green)" }}
              />
              <span
                className="relative inline-flex rounded-full h-2 w-2"
                style={{ backgroundColor: "var(--accent-green)" }}
              />
            </span>
          )}
        </div>
        <Link
          href="/monitor"
          className="text-xs hover:underline"
          style={{ color: "var(--accent-blue)" }}
        >
          查看详情 →
        </Link>
      </div>

      <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
        <div className="text-center">
          <p className="text-xl font-semibold" style={{ color: "var(--accent-blue)" }}>
            {groups?.total_groups || 0}
          </p>
          <p className="text-xs" style={{ color: "var(--text-secondary)" }}>监控群数</p>
        </div>
        <div className="text-center">
          <p className="text-xl font-semibold" style={{ color: "var(--accent-green)" }}>
            {totalMessages}
          </p>
          <p className="text-xs" style={{ color: "var(--text-secondary)" }}>处理消息</p>
        </div>
        <div className="text-center">
          <p className="text-xl font-semibold" style={{ color: "var(--accent-orange)" }}>
            {totalProducts}
          </p>
          <p className="text-xs" style={{ color: "var(--text-secondary)" }}>产品数</p>
        </div>
        <div className="text-center">
          <p className="text-xl font-semibold" style={{ color: "var(--text-primary)" }}>
            {logs?.total || 0}
          </p>
          <p className="text-xs" style={{ color: "var(--text-secondary)" }}>操作日志</p>
        </div>
      </div>

      {/* Recent activity */}
      {recentLog && (
        <div className="mt-3 pt-3 flex items-center gap-2 text-xs" style={{ borderTop: "1px solid var(--border-color)" }}>
          <span style={{ color: "var(--text-tertiary)" }}>最近活动:</span>
          <span style={{ color: "var(--text-secondary)" }}>{recentLog._ts}</span>
          <span
            className="px-1.5 py-0.5 rounded text-xs"
            style={{
              backgroundColor: recentLog.type === "message_received"
                ? "rgba(88,166,255,0.15)" : "rgba(63,185,80,0.15)",
              color: recentLog.type === "message_received" ? "var(--accent-blue)" : "var(--accent-green)",
            }}
          >
            {recentLog.type === "message_received" ? "收到消息" : "处理完成"}
          </span>
          {recentLog.products && (
            <span className="truncate max-w-32" style={{ color: "var(--text-tertiary)" }}>
              {recentLog.products.map((p) => p.name).join(", ")}
            </span>
          )}
        </div>
      )}

      {/* Processed groups status */}
      {groups && groups.groups.length > 0 && (
        <div className="mt-3 flex flex-wrap gap-2">
          {groups.groups.map((g) => (
            <div
              key={g.chat_id}
              className="flex items-center gap-1.5 px-2 py-1 rounded-md text-xs"
              style={{
                backgroundColor: g.message_count > 0
                  ? "rgba(63,185,80,0.1)"
                  : "var(--bg-tertiary)",
              }}
            >
              <span
                className="w-1.5 h-1.5 rounded-full"
                style={{
                  backgroundColor: g.message_count > 0
                    ? "var(--accent-green)"
                    : "var(--text-tertiary)",
                }}
              />
              <span style={{ color: "var(--text-secondary)" }}>{g.name}</span>
              {g.message_count > 0 && (
                <span style={{ color: "var(--accent-green)" }}>{g.message_count}</span>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
