"use client";

import { useEffect, useState } from "react";
import {
  Activity,
  ChevronLeft,
  ChevronRight,
  Globe2,
  Loader2,
  Monitor,
  Radio,
  Search,
  ShieldCheck,
  Users,
} from "lucide-react";

import { api } from "@/lib/api";
import SearchInput from "@/components/SearchInput";
import { formatDateTime, PORTAL_TIME_ZONE } from "@/lib/types";
import type { VisitorResponse } from "@/lib/types";

function todayString(): string {
  return formatDateTime(new Date()).slice(0, 10);
}

export default function VisitorsPanel({ embedded = false }: { embedded?: boolean }) {
  const [day, setDay] = useState(todayString());
  const [eventType, setEventType] = useState("");
  const [deduplicate, setDeduplicate] = useState(false);
  const [query, setQuery] = useState("");
  const [appliedQuery, setAppliedQuery] = useState("");
  const [page, setPage] = useState(1);
  const [data, setData] = useState<VisitorResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    let alive = true;
    setLoading(true);
    const params = new URLSearchParams({
      day,
      page: String(page),
      page_size: "50",
    });
    if (appliedQuery) params.set("q", appliedQuery);
    if (eventType) params.set("event_type", eventType);
    if (deduplicate) params.set("deduplicate", "true");
    void api
      .get<VisitorResponse>(`/api/analytics/visitors?${params.toString()}`)
      .then((response) => {
        if (!alive) return;
        setData(response);
        setErr(null);
      })
      .catch((error: unknown) => {
        if (alive) setErr(error instanceof Error ? error.message : "加载访客记录失败");
      })
      .finally(() => {
        if (alive) setLoading(false);
      });
    return () => {
      alive = false;
    };
  }, [day, eventType, deduplicate, page, appliedQuery]);

  const submitSearch = () => {
    setPage(1);
    setAppliedQuery(query.trim());
  };

  return (
    <div className="space-y-5 animate-fade-in">
      <div className="flex flex-col lg:flex-row lg:items-end lg:justify-between gap-4">
        <div>
          {embedded ? (
            <div className="flex items-center gap-2 text-sm font-semibold" style={{ color: "var(--text-primary)" }}>
              <Globe2 className="w-4 h-4" style={{ color: "var(--accent-primary)" }} />
              访客访问明细
            </div>
          ) : (
            <h1 className="page-title">访客审计</h1>
          )}
          <div className="page-subtitle">
            查看门户页面访问和应用点击明细，客户端 IP 优先取 Nginx 的 X-Forwarded-For / X-Real-IP。
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <input
            type="date"
            className="input !w-auto"
            value={day}
            onChange={(event) => {
              setDay(event.target.value);
              setPage(1);
            }}
          />
          <select
            className="select !w-auto"
            value={eventType}
            onChange={(event) => {
              setEventType(event.target.value);
              setPage(1);
            }}
          >
            <option value="">全部记录</option>
            <option value="page">页面访问</option>
            <option value="app">应用点击</option>
          </select>
          <label
            className="flex items-center gap-2 text-sm cursor-pointer select-none px-2"
            style={{ color: "var(--text-secondary)" }}
          >
            <input
              type="checkbox"
              className="w-4 h-4"
              checked={deduplicate}
              onChange={(event) => {
                setDeduplicate(event.target.checked);
                setPage(1);
              }}
            />
            按 IP 去重
          </label>
          <SearchInput
            value={query}
            onValueChange={setQuery}
            onSubmit={submitSearch}
            containerClassName="!w-64 max-w-full"
            placeholder="搜索 IP / 用户 / 路径"
            aria-label="搜索访客记录"
          />
          <button type="button" className="btn-primary" onClick={submitSearch}>
            <Search className="w-4 h-4" /> 查询
          </button>
        </div>
      </div>

      {err && (
        <div className="panel p-4" style={{ borderColor: "color-mix(in srgb, var(--accent-danger) 40%, transparent)", color: "var(--accent-danger)" }}>
          {err}
        </div>
      )}

      <div className="grid grid-cols-2 xl:grid-cols-4 gap-4">
        <SummaryCard
          icon={<Globe2 className="w-5 h-5" />}
          label="独立 IP"
          value={data?.summary.distinct_ips || 0}
          note={`统计日期 ${data?.day || day}`}
          tone="blue"
        />
        <SummaryCard
          icon={<Activity className="w-5 h-5" />}
          label="访问记录"
          value={data?.summary.visits || 0}
          note="页面浏览 + 应用点击"
          tone="violet"
        />
        <SummaryCard
          icon={<Monitor className="w-5 h-5" />}
          label="应用点击"
          value={data?.summary.app_accesses || 0}
          note="用于访问排行榜"
          tone="amber"
        />
        <SummaryCard
          icon={<Radio className="w-5 h-5" />}
          label="当前在线"
          value={data?.summary.online_users || 0}
          note="近 15 分钟活跃（10 分钟心跳）"
          tone="green"
        />
      </div>

      <div className="panel hud overflow-hidden">
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2 px-4 py-3 border-b" style={{ borderColor: "var(--border-color)" }}>
          <div className="flex items-center gap-2 text-sm font-medium" style={{ color: "var(--text-primary)" }}>
            <ShieldCheck className="w-4 h-4" style={{ color: "var(--accent-primary)" }} />
            {deduplicate ? "IP 最近访问" : "IP 访问明细"}
          </div>
          <span className="text-xs" style={{ color: "var(--text-muted)" }}>
            共 {data?.total || 0} {deduplicate ? "个 IP" : "条"} · 时区 {data?.timezone || PORTAL_TIME_ZONE}
          </span>
        </div>
        <div className="overflow-x-auto">
          <table className="table">
            <thead>
              <tr>
                <th style={{ width: 150 }}>{deduplicate ? "最近访问时间" : "访问时间"}</th>
                <th style={{ width: 140 }}>客户端 IP</th>
                <th style={{ width: 150 }}>{deduplicate ? "最近用户" : "用户"}</th>
                <th style={{ width: 100 }}>{deduplicate ? "最近类型" : "类型"}</th>
                <th>{deduplicate ? "最近路径 / 应用" : "访问路径 / 应用"}</th>
                <th style={{ width: 240 }}>User-Agent</th>
              </tr>
            </thead>
            <tbody>
              {loading && (
                <tr>
                  <td colSpan={6} className="py-12 text-center" style={{ color: "var(--text-muted)" }}>
                    <Loader2 className="w-5 h-5 inline mr-2 animate-spin" /> 正在加载访问记录…
                  </td>
                </tr>
              )}
              {!loading && (data?.items.length || 0) === 0 && (
                <tr>
                  <td colSpan={6} className="py-12 text-center" style={{ color: "var(--text-muted)" }}>
                    <Users className="w-9 h-9 mx-auto mb-2 opacity-50" />
                    当前筛选条件下暂无访问记录
                  </td>
                </tr>
              )}
              {!loading && data?.items.map((item) => (
                <tr key={item.id}>
                  <td className="whitespace-nowrap font-mono text-xs">{formatDateTime(item.created_at, { seconds: true })}</td>
                  <td>
                    <span
                      className="visitor-ip"
                      title={
                        item.ip === "172.23.0.1"
                          ? "该记录来自旧入口或 Docker 网关，请刷新到 6690 后重新访问"
                          : item.ip
                      }
                    >
                      {item.ip === "172.23.0.1" ? "旧入口" : item.ip}
                    </span>
                    {deduplicate && (
                      <div className="text-[10px] mt-1" style={{ color: "var(--text-muted)" }}>
                        当日访问 {item.visit_count} 次
                      </div>
                    )}
                  </td>
                  <td>
                    <div className="font-medium">{item.display_name || item.username || "访客"}</div>
                    {item.username && item.display_name && (
                      <div className="text-[11px] font-mono" style={{ color: "var(--text-muted)" }}>{item.username}</div>
                    )}
                  </td>
                  <td>
                    <span className={`badge ${item.event_type === "app" ? "primary" : ""}`}>
                      {item.event_type === "app" ? "应用点击" : "页面访问"}
                    </span>
                  </td>
                  <td>
                    <div className="max-w-[300px] truncate font-mono text-xs" title={item.path}>{item.path}</div>
                    {item.app_name && (
                      <div className="text-[11px] mt-0.5" style={{ color: "var(--accent-primary)" }}>{item.app_name}</div>
                    )}
                  </td>
                  <td>
                    <div className="max-w-[230px] truncate text-[11px]" title={item.user_agent || ""} style={{ color: "var(--text-muted)" }}>
                      {item.user_agent || "—"}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="flex items-center justify-between gap-3 px-4 py-3 border-t" style={{ borderColor: "var(--border-color)" }}>
          <span className="text-xs" style={{ color: "var(--text-muted)" }}>
            第 {data?.page || page} / {data?.total_pages || 1} 页
          </span>
          <div className="flex gap-2">
            <button
              type="button"
              className="btn-ghost !py-1.5 !px-3"
              disabled={loading || page <= 1}
              onClick={() => setPage((current) => Math.max(1, current - 1))}
            >
              <ChevronLeft className="w-4 h-4" /> 上一页
            </button>
            <button
              type="button"
              className="btn-ghost !py-1.5 !px-3"
              disabled={loading || page >= (data?.total_pages || 1)}
              onClick={() => setPage((current) => current + 1)}
            >
              下一页 <ChevronRight className="w-4 h-4" />
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}

function SummaryCard({
  icon,
  label,
  value,
  note,
  tone,
}: {
  icon: React.ReactNode;
  label: string;
  value: number;
  note: string;
  tone: string;
}) {
  return (
    <div className={`panel p-4 hud visual-kpi tone-${tone}`} style={{ minHeight: 104 }}>
      <div className="flex items-center gap-3">
        <div className="visual-kpi-icon">{icon}</div>
        <div>
          <div className="text-xs" style={{ color: "var(--text-muted)" }}>{label}</div>
          <div className="text-2xl font-bold" style={{ color: "var(--text-primary)" }}>{value}</div>
        </div>
      </div>
      <div className="text-[10px] mt-2" style={{ color: "var(--text-muted)" }}>{note}</div>
    </div>
  );
}
