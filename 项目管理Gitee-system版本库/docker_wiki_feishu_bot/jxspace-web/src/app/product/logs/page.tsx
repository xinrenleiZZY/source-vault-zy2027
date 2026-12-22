import { getReminderLogs } from "@/lib/product-api";
import LogsClient from "./LogsClient";

export default async function ProductLogsPage() {
  const logsData = await getReminderLogs(1, 100).catch(() => ({ total: 0, items: [] }));

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-semibold" style={{ color: "var(--text-primary)" }}>
            📜 任务日志
          </h1>
          <p className="text-sm mt-1" style={{ color: "var(--text-secondary)" }}>
            近期提醒执行日志（共 {logsData.total} 条）
          </p>
        </div>
      </div>

      <LogsClient logs={logsData.items} />
    </div>
  );
}
