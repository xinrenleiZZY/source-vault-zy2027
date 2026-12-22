"use client";

interface Props {
  overview: any;
  personStats: { name: string; role: string; total: number }[];
  dailyStats: { date: string; count: number; sent: number }[];
  preview: any;
}

export default function DataClient({ overview, personStats, dailyStats, preview }: Props) {
  return (
    <div className="space-y-6">
      {/* 概览 */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
        <div className="jxspace-card">
          <p className="text-xs uppercase tracking-wider" style={{ color: "var(--text-tertiary)" }}>总执行</p>
          <p className="text-2xl font-bold mt-1" style={{ color: "var(--accent-blue)" }}>{overview?.total_logs ?? 0}</p>
        </div>
        <div className="jxspace-card">
          <p className="text-xs uppercase tracking-wider" style={{ color: "var(--text-tertiary)" }}>总发送</p>
          <p className="text-2xl font-bold mt-1" style={{ color: "var(--accent-green)" }}>{overview?.total_sent ?? 0}</p>
        </div>
        <div className="jxspace-card">
          <p className="text-xs uppercase tracking-wider" style={{ color: "var(--text-tertiary)" }}>总更新</p>
          <p className="text-2xl font-bold mt-1" style={{ color: "var(--accent-orange)" }}>{overview?.total_updated ?? 0}</p>
        </div>
        <div className="jxspace-card">
          <p className="text-xs uppercase tracking-wider" style={{ color: "var(--text-tertiary)" }}>今日</p>
          <p className="text-2xl font-bold mt-1" style={{ color: "var(--accent-red)" }}>{overview?.today_logs ?? 0}</p>
        </div>
      </div>

      {/* 多维表格预览（实时拉取） */}
      {preview && (
        <div className="jxspace-card">
          <h3 className="text-sm font-semibold mb-3" style={{ color: "var(--text-primary)" }}>
            📋 多维表格实时数据
            <span className="ml-2 text-xs font-normal" style={{ color: "var(--text-tertiary)" }}>
              （从飞书实时拉取）
            </span>
          </h3>
          <div className="flex flex-wrap gap-4 mb-4">
            {preview.progress_count && Object.entries(preview.progress_count).map(([k, v]) => (
              <div key={k} className="px-3 py-2 rounded-lg text-xs" style={{ backgroundColor: "var(--bg-secondary)" }}>
                <span style={{ color: "var(--text-secondary)" }}>{k}：</span>
                <span className="font-bold" style={{ color: "var(--text-primary)" }}>{(v as number)}</span>
              </div>
            ))}
            <div className="px-3 py-2 rounded-lg text-xs font-bold" style={{ backgroundColor: "var(--bg-secondary)", color: "var(--accent-blue)" }}>
              总计：{preview.total} 条
            </div>
          </div>
          <div className="overflow-x-auto max-h-80 overflow-y-auto">
            <table className="w-full text-sm">
                <thead>
                  <tr style={{ backgroundColor: "var(--bg-secondary)" }}>
                    <th className="text-left px-3 py-2 font-medium text-xs" style={{ color: "var(--text-secondary)" }}>产品名</th>
                    <th className="text-left px-3 py-2 font-medium text-xs" style={{ color: "var(--text-secondary)" }}>跟进负责人</th>
                    <th className="text-left px-3 py-2 font-medium text-xs" style={{ color: "var(--text-secondary)" }}>要求结束时间</th>
                    <th className="text-left px-3 py-2 font-medium text-xs" style={{ color: "var(--text-secondary)" }}>进度</th>
                    <th className="text-left px-3 py-2 font-medium text-xs" style={{ color: "var(--text-secondary)" }}>负责人（开发）</th>
                    <th className="text-left px-3 py-2 font-medium text-xs" style={{ color: "var(--text-secondary)" }}>能给初稿时间</th>
                  </tr>
                </thead>
                <tbody>
                  {(preview.records || []).map((r: any, i: number) => (
                    <tr key={i} className="border-t" style={{ borderColor: "var(--border-color)" }}>
                      <td className="px-3 py-2 text-xs" style={{ color: "var(--text-primary)" }}>{r["产品名"] || "-"}</td>
                      <td className="px-3 py-2 text-xs" style={{ color: "var(--text-primary)" }}>{r["跟进负责人"] || r["跟进负责人.跟进负责人"] || "-"}</td>
                      <td className="px-3 py-2 text-xs" style={{ color: "var(--text-secondary)" }}>{r["要求结束时间"] || r["要求结束时间.要求结束时间"] || "-"}</td>
                      <td className="px-3 py-2 text-xs">
                        <span className="px-1.5 py-0.5 rounded" style={{
                          backgroundColor: r["进度"] === "已完成" ? "rgba(63,185,80,0.15)" : r["进度"] === "进行中" ? "rgba(88,166,255,0.15)" : "rgba(248,81,73,0.15)",
                          color: r["进度"] === "已完成" ? "var(--accent-green)" : r["进度"] === "进行中" ? "var(--accent-blue)" : "var(--accent-red)",
                        }}>
                          {r["进度"] || "-"}
                        </span>
                      </td>
                      <td className="px-3 py-2 text-xs" style={{ color: "var(--text-primary)" }}>{r["负责人（开发）"] || r["负责人（开发）.负责人（开发）"] || "-"}</td>
                      <td className="px-3 py-2 text-xs" style={{ color: "var(--text-secondary)" }}>{r["能够给到初稿的时间"] || r["能够给到初稿的时间.能够给到初稿的时间"] || "-"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
          </div>
        </div>
      )}

      {/* 按人统计 */}
      <div className="jxspace-card">
        <h3 className="text-sm font-semibold mb-3" style={{ color: "var(--text-primary)" }}>👤 按人统计</h3>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr style={{ backgroundColor: "var(--bg-secondary)" }}>
                <th className="text-left px-4 py-2 font-medium" style={{ color: "var(--text-secondary)" }}>姓名</th>
                <th className="text-left px-4 py-2 font-medium" style={{ color: "var(--text-secondary)" }}>角色</th>
                <th className="text-right px-4 py-2 font-medium" style={{ color: "var(--text-secondary)" }}>提醒次数</th>
              </tr>
            </thead>
            <tbody>
              {personStats.length === 0 ? (
                <tr><td colSpan={3} className="text-center py-4" style={{ color: "var(--text-tertiary)" }}>暂无数据</td></tr>
              ) : (
                personStats.map((p, i) => (
                  <tr key={i} className="border-t" style={{ borderColor: "var(--border-color)" }}>
                    <td className="px-4 py-2 font-medium" style={{ color: "var(--text-primary)" }}>{p.name}</td>
                    <td className="px-4 py-2 text-xs" style={{ color: "var(--text-secondary)" }}>{p.role}</td>
                    <td className="px-4 py-2 text-right" style={{ color: "var(--text-primary)" }}>{p.total}</td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* 每日趋势 */}
      {dailyStats.length > 0 && (
        <div className="jxspace-card">
          <h3 className="text-sm font-semibold mb-3" style={{ color: "var(--text-primary)" }}>📊 每日趋势</h3>
          <div className="flex items-end gap-2 h-32">
            {dailyStats.map((d, i) => {
              const maxCount = Math.max(...dailyStats.map(x => x.count), 1);
              const height = (d.count / maxCount) * 100;
              return (
                <div key={i} className="flex-1 flex flex-col items-center gap-1">
                  <span className="text-[10px]" style={{ color: "var(--text-tertiary)" }}>{d.sent}</span>
                  <div
                    className="w-full rounded-t"
                    style={{
                      height: `${Math.max(height, 4)}%`,
                      backgroundColor: "var(--accent-blue)",
                      opacity: 0.8,
                      minHeight: 4,
                    }}
                  />
                  <span className="text-[10px]" style={{ color: "var(--text-tertiary)" }}>{d.date.slice(5)}</span>
                </div>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
}
