import { getSenderStats } from "@/lib/api";

export default async function SenderRecord() {
  const senders = await getSenderStats().catch(() => []);
  if (senders.length === 0) {
    return (
      <div className="jxspace-card">
        <h3 className="text-sm font-semibold mb-2" style={{ color: "var(--text-primary)" }}>
          📤 发送人记录
        </h3>
        <p className="text-xs" style={{ color: "var(--text-tertiary)" }}>
          暂无发送记录
        </p>
      </div>
    );
  }

  const maxRuns = Math.max(...senders.map((s) => s.total_runs), 1);

  // 截断过长的 open_id/name
  const truncate = (s: string, len: number) =>
    s.length > len ? s.slice(0, len) + "…" : s;

  return (
    <div className="jxspace-card">
      <h3 className="text-sm font-semibold mb-4" style={{ color: "var(--text-primary)" }}>
        📤 发送人记录
      </h3>

      <div className="space-y-2.5">
        {senders.slice(0, 5).map((s) => (
          <div key={s.open_id} className="flex items-center gap-3">
            <span
              className="text-xs w-20 truncate shrink-0"
              style={{ color: "var(--text-secondary)" }}
              title={s.name}
            >
              {truncate(s.name, 12)}
            </span>
            <div className="flex-1">
              <div
                className="h-1.5 rounded-full overflow-hidden"
                style={{ backgroundColor: "var(--bg-tertiary)" }}
              >
                <div
                  className="h-full rounded-full"
                  style={{
                    width: `${(s.total_runs / maxRuns) * 100}%`,
                    backgroundColor: "var(--accent-orange)",
                  }}
                />
              </div>
            </div>
            <span
              className="text-xs font-medium w-12 text-right shrink-0"
              style={{ color: "var(--text-primary)" }}
            >
              {s.total_runs}
            </span>
          </div>
        ))}
      </div>
    </div>
  );
}
