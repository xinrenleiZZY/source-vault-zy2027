import { getGroupStats } from "@/lib/api";

export default async function GroupSendRecord() {
  const groups = await getGroupStats().catch(() => []);
  if (groups.length === 0) {
    return (
      <div className="jxspace-card">
        <h3 className="text-sm font-semibold mb-2" style={{ color: "var(--text-primary)" }}>
          👥 群发送记录
        </h3>
        <p className="text-xs" style={{ color: "var(--text-tertiary)" }}>
          暂无发送记录
        </p>
      </div>
    );
  }

  const maxRuns = Math.max(...groups.map((g) => g.total_runs), 1);

  return (
    <div className="jxspace-card">
      <h3 className="text-sm font-semibold mb-4" style={{ color: "var(--text-primary)" }}>
        👥 群发送记录
      </h3>

      <div className="space-y-2.5">
        {groups.slice(0, 5).map((g) => (
          <div key={g.chat_id} className="flex items-center gap-3">
            <span
              className="text-xs w-16 truncate shrink-0"
              style={{ color: "var(--text-secondary)" }}
              title={g.name}
            >
              {g.name}
            </span>
            <div className="flex-1">
              <div
                className="h-1.5 rounded-full overflow-hidden"
                style={{ backgroundColor: "var(--bg-tertiary)" }}
              >
                <div
                  className="h-full rounded-full"
                  style={{
                    width: `${(g.total_runs / maxRuns) * 100}%`,
                    backgroundColor: "var(--accent-blue)",
                  }}
                />
              </div>
            </div>
            <span
              className="text-xs font-medium w-12 text-right shrink-0"
              style={{ color: "var(--text-primary)" }}
            >
              {g.total_runs}
            </span>
          </div>
        ))}
      </div>
    </div>
  );
}
