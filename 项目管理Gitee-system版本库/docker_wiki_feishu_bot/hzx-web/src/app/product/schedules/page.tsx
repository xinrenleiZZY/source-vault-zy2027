import { getScheduleRules } from "@/lib/product-api";
import ScheduleClient from "./ScheduleClient";

export default async function SchedulesPage() {
  const rules = await getScheduleRules().catch(() => []);

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-semibold" style={{ color: "var(--text-primary)" }}>
            ⏰ 定时设置
          </h1>
          <p className="text-sm mt-1" style={{ color: "var(--text-secondary)" }}>
            配置每天自动执行提醒的时间
          </p>
        </div>
      </div>

      <ScheduleClient rules={rules} />
    </div>
  );
}
