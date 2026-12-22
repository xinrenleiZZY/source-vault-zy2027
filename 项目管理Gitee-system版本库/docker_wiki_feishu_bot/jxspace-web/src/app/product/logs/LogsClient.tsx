"use client";

interface Props {
  logs: any[];
}

export default function LogsClient({ logs }: Props) {
  return (
    <div className="jxspace-card">
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr style={{ backgroundColor: "var(--bg-secondary)" }}>
              <th className="text-left px-4 py-3 font-medium" style={{ color: "var(--text-secondary)" }}>时间</th>
              <th className="text-left px-4 py-3 font-medium" style={{ color: "var(--text-secondary)" }}>模式</th>
              <th className="text-right px-4 py-3 font-medium" style={{ color: "var(--text-secondary)" }}>总记录</th>
              <th className="text-right px-4 py-3 font-medium" style={{ color: "var(--text-secondary)" }}>进行中</th>
              <th className="text-right px-4 py-3 font-medium" style={{ color: "var(--text-secondary)" }}>发送</th>
              <th className="text-right px-4 py-3 font-medium" style={{ color: "var(--text-secondary)" }}>更新</th>
              <th className="text-left px-4 py-3 font-medium" style={{ color: "var(--text-secondary)" }}>状态</th>
            </tr>
          </thead>
          <tbody>
            {logs.length === 0 ? (
              <tr><td colSpan={7} className="text-center py-8" style={{ color: "var(--text-tertiary)" }}>暂无执行日志</td></tr>
            ) : (
              logs.map((log, i) => (
                <tr key={i} className="border-t transition-colors hover:bg-[var(--hover-bg)]" style={{ borderColor: "var(--border-color)" }}>
                  <td className="px-4 py-3 text-xs" style={{ color: "var(--text-secondary)" }}>
                    {log.trigger_time?.replace("T", " ").slice(0, 16) || "-"}
                  </td>
                  <td className="px-4 py-3 text-xs" style={{ color: "var(--text-primary)" }}>
                    {log.mode_name || `模式${log.mode}`}
                  </td>
                  <td className="px-4 py-3 text-right" style={{ color: "var(--text-primary)" }}>{log.total_records}</td>
                  <td className="px-4 py-3 text-right" style={{ color: "var(--text-primary)" }}>{log.active_tasks}</td>
                  <td className="px-4 py-3 text-right" style={{ color: "var(--accent-green)" }}>{log.sent_count}</td>
                  <td className="px-4 py-3 text-right" style={{ color: "var(--accent-orange)" }}>{log.updated_count}</td>
                  <td className="px-4 py-3">
                    <span className="text-xs px-1.5 py-0.5 rounded" style={{
                      color: log.status === "success" ? "var(--accent-green)" : "var(--accent-red)",
                      backgroundColor: log.status === "success" ? "rgba(63,185,80,0.15)" : "rgba(248,81,73,0.15)",
                    }}>
                      {log.status === "success" ? "✅ 成功" : "❌ 失败"}
                    </span>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
