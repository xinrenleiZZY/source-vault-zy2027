import { getAppLogs } from "@/lib/api";

export default async function LogsPage() {
  const logs = await getAppLogs(200).catch(() => ({ content: "暂无日志" }));

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold" style={{ color: "var(--text-primary)" }}>
          📜 系统运行日志
        </h1>
        <p className="text-sm mt-1" style={{ color: "var(--text-secondary)" }}>
          app.log 实时内容（最近 200 行）
        </p>
      </div>

      <div
        className="rounded-xl overflow-hidden"
        style={{
          backgroundColor: "var(--card-bg)",
          border: "1px solid var(--border-color)",
          boxShadow: "var(--card-shadow)",
        }}
      >
        <pre
          className="p-4 text-xs leading-relaxed overflow-auto max-h-[70vh]"
          style={{
            color: "var(--text-primary)",
            fontFamily: "'JetBrains Mono', 'Fira Code', monospace",
          }}
        >
          {logs.content || "暂无日志内容"}
        </pre>
      </div>
    </div>
  );
}
