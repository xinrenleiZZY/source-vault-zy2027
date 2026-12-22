import { getRecentLogs } from "@/lib/api";
import Link from "next/link";

export default async function RunLogFeed() {
  const logs = await getRecentLogs(10).catch(() => []);
  if (logs.length === 0) {
    return (
      <div className="jxspace-card">
        <h3 className="text-sm font-semibold mb-2" style={{ color: "var(--text-primary)" }}>
          📜 最近运行日志
        </h3>
        <p className="text-xs" style={{ color: "var(--text-tertiary)" }}>
          暂无运行日志
        </p>
      </div>
    );
  }

  return (
    <div className="jxspace-card">
      <div className="flex items-center justify-between mb-3">
        <h3 className="text-sm font-semibold" style={{ color: "var(--text-primary)" }}>
          📜 最近运行日志
        </h3>
        <Link
          href="/logs"
          className="text-xs hover:underline"
          style={{ color: "var(--accent-blue)" }}
        >
          查看全部 →
        </Link>
      </div>

      <div className="space-y-1">
        {logs.map((log, i) => {
          const isSuccess = log.status === "success";
          return (
            <div
              key={`${log.task_id}-${i}`}
              className="flex items-center gap-2 py-1.5 px-2 rounded-md text-xs"
              style={{ backgroundColor: i % 2 === 0 ? "var(--bg-secondary)" : "transparent" }}
            >
              <span
                className="shrink-0"
                style={{ color: "var(--text-tertiary)" }}
              >
                {log.time.split(" ")[1] || log.time}
              </span>
              <span
                className="shrink-0 font-medium max-w-24 truncate"
                style={{ color: "var(--text-primary)" }}
                title={log.task_name}
              >
                {log.task_name}
              </span>
              <span
                className="shrink-0 font-medium"
                style={{ color: isSuccess ? "var(--accent-green)" : "var(--accent-red)" }}
              >
                {isSuccess ? "✅" : "❌"}
              </span>
              {log.duration > 0 && (
                <span style={{ color: "var(--text-tertiary)" }}>
                  {log.duration.toFixed(1)}s
                </span>
              )}
              {log.error && (
                <span className="truncate" style={{ color: "var(--accent-red)" }}>
                  {log.error}
                </span>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}
