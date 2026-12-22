"use client";

import { useState } from "react";
import { triggerReminder } from "@/lib/product-api";

export default function TriggerButtons() {
  const [loading, setLoading] = useState<string | null>(null);
  const [msg, setMsg] = useState<string | null>(null);

  const handleTrigger = async (mode: string) => {
    setLoading(mode);
    setMsg(null);
    try {
      const result = await triggerReminder(mode);
      setMsg(
        `模式${mode}: 拉取 ${result.total_records || 0} 条记录，` +
        `进行中 ${result.active_tasks || 0} 条，` +
        `已发送 ${result.sent_count || 0} 条`
      );
    } catch (e: any) {
      setMsg(`失败: ${e.message}`);
    }
    setLoading(null);
  };

  return (
    <div>
      <div className="flex flex-wrap gap-3">
        {[
          { mode: "1", label: "模式1（明天截止）" },
          { mode: "2", label: "模式2（今天截止）" },
          { mode: "3", label: "模式3（初稿为空）" },
          { mode: "4", label: "模式4（原因为空）" },
        ].map(({ mode, label }) => (
          <button
            key={mode}
            onClick={() => handleTrigger(mode)}
            disabled={loading !== null}
            className="jxspace-btn text-xs"
          >
            {loading === mode ? "⏳ 执行中..." : `触发${label}`}
          </button>
        ))}
      </div>
      {msg && (
        <p className="mt-3 text-sm" style={{ color: "var(--accent-green)" }}>
          ✅ {msg}
        </p>
      )}
      {msg?.includes("失败") && (
        <p className="mt-3 text-sm" style={{ color: "var(--accent-red)" }}>
          {msg}
        </p>
      )}
    </div>
  );
}
