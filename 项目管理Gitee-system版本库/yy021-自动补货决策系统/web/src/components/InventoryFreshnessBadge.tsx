"use client";

import { useEffect, useState } from "react";
import { api, type InventorySyncStatus } from "@/lib/api";

function fmtDateTime(value: string | null | undefined): string {
  if (!value) return "—";
  const date = new Date(/(?:Z|[+-]\d{2}:\d{2})$/i.test(value) ? value : `${value.replace(" ", "T")}+08:00`);
  if (Number.isNaN(date.getTime())) return value.replace("T", " ").slice(0, 19);
  const parts = Object.fromEntries(
    new Intl.DateTimeFormat("zh-CN", {
      timeZone: "Asia/Shanghai",
      year: "numeric", month: "2-digit", day: "2-digit",
      hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false,
    }).formatToParts(date)
      .filter((part) => part.type !== "literal")
      .map((part) => [part.type, part.value]),
  );
  return `${parts.year}-${parts.month}-${parts.day} ${parts.hour}:${parts.minute}:${parts.second}`;
}

export default function InventoryFreshnessBadge({
  compact = false,
  className = "",
}: {
  compact?: boolean;
  className?: string;
}) {
  const [data, setData] = useState<InventorySyncStatus | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let active = true;
    const load = () => {
      api.ops.inventoryStatus()
        .then((next) => {
          if (!active) return;
          setData(next);
          setFailed(false);
        })
        .catch(() => {
          if (active) setFailed(true);
        });
    };
    load();
    const timer = window.setInterval(load, 60_000);
    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, []);

  if (failed && !data) {
    return (
      <span className={`inline-flex items-center gap-1.5 rounded-md px-2 py-1 text-xs ${className}`}
        style={{ backgroundColor: "rgba(239,68,68,.08)", color: "var(--accent-red)" }}>
        库存时点获取失败
      </span>
    );
  }
  if (!data) {
    return (
      <span className={`inline-flex items-center rounded-md px-2 py-1 text-xs ${className}`}
        style={{ backgroundColor: "var(--bg-tertiary)", color: "var(--text-tertiary)" }}>
        库存时点读取中…
      </span>
    );
  }

  const lastFailed = ["failed", "cooling", "interrupted"].includes(data.last_status || "");
  let label = "库存数据正常";
  let color = "#15803d";
  let background = "rgba(34,197,94,.09)";
  if (data.state === "unavailable") {
    label = "暂无库存同步记录";
    color = "var(--accent-red)";
    background = "rgba(239,68,68,.09)";
  } else if (data.is_stale) {
    label = data.is_running ? "库存数据已过期 · 同步中" : "库存数据已过期";
    color = "var(--accent-red)";
    background = "rgba(239,68,68,.10)";
  } else if (data.is_running) {
    label = "库存同步中";
    color = "var(--accent-blue)";
    background = "rgba(59,130,246,.10)";
  } else if (lastFailed) {
    label = "库存同步失败（数据尚新）";
    color = "var(--accent-orange)";
    background = "rgba(249,115,22,.10)";
  }

  const title = [
    `库存数据时点：${fmtDateTime(data.inventory_synced_at)}`,
    `同步状态：${data.is_running ? "running" : data.last_status || "unknown"}`,
    data.age_minutes != null ? `数据年龄：${data.age_minutes} 分钟（过期阈值 ${data.stale_after_minutes} 分钟）` : null,
    data.last_error ? `最近异常：${data.last_error}` : null,
  ].filter(Boolean).join("\n");

  if (compact) {
    return (
      <span className={`inline-flex items-center gap-1.5 rounded px-2 py-0.5 text-xs font-medium ${className}`}
        style={{ color, backgroundColor: background }} title={title}>
        <span className="inline-block h-1.5 w-1.5 rounded-full" style={{ backgroundColor: color }} />
        {label}
      </span>
    );
  }

  return (
    <div className={`inline-flex flex-wrap items-center gap-2 rounded-lg border px-3 py-1.5 text-xs ${className}`}
      style={{ borderColor: "var(--border-color)", backgroundColor: "var(--bg-secondary)" }}
      title={title}>
      <span style={{ color: "var(--text-tertiary)" }}>
        库存时点：<strong style={{ color: "var(--text-secondary)", fontWeight: 600 }}>{fmtDateTime(data.inventory_synced_at)}</strong>
      </span>
      <span className="inline-flex items-center gap-1.5 rounded px-2 py-0.5 font-medium"
        style={{ color, backgroundColor: background }}>
        <span className="inline-block h-1.5 w-1.5 rounded-full" style={{ backgroundColor: color }} />
        {label}
      </span>
    </div>
  );
}
