import { getPersonStats, getReminderOverview, getDailyStats } from "@/lib/product-api";
import Link from "next/link";
import DataClient from "./DataClient";

async function getBitablePreview() {
  try {
    const res = await fetch(`${process.env.API_BASE_URL || "http://localhost:7501"}/api/product/logs/preview`);
    if (!res.ok) return null;
    return res.json();
  } catch {
    return null;
  }
}

export default async function DataPage() {
  const [overview, personStats, dailyStats, preview] = await Promise.all([
    getReminderOverview().catch(() => null),
    getPersonStats().catch(() => []),
    getDailyStats(14).catch(() => []),
    getBitablePreview(),
  ]);

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-semibold" style={{ color: "var(--text-primary)" }}>
            📈 数据中心
          </h1>
          <p className="text-sm mt-1" style={{ color: "var(--text-secondary)" }}>
            概览统计与多维表格预览
          </p>
        </div>
      </div>

      <DataClient
        overview={overview}
        personStats={personStats}
        dailyStats={dailyStats}
        preview={preview}
      />
    </div>
  );
}
