"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useMemo, useState } from "react";
import {
  Activity,
  ArrowRight,
  Bot,
  Blocks,
  Loader2,
  MessageSquare,
  Monitor,
  Radio,
  ShieldCheck,
  Star,
  TrendingUp,
  Users,
} from "lucide-react";

import AppCard from "@/components/AppCard";
import AppIcon from "@/components/AppIcon";
import SiteDetailCard from "@/components/SiteDetailCard";
import { api } from "@/lib/api";
import { hasPermission } from "@/lib/auth";
import { getPortalHour } from "@/lib/types";
import type {
  AppInfo,
  DashboardStats,
  PortalDashboardResponse,
  VMInfo,
} from "@/lib/types";
import { usePortalAuth } from "@/components/PortalAuthProvider";

interface XiaohuiUsageStats {
  days: number;
  start_date: string;
  end_date: string;
  timezone: string;
  totals: {
    requests: number;
    users: number;
    replenishment_requests: number;
    replenishment_rate: number;
    successful_requests: number;
    success_rate: number;
    avg_duration_ms: number;
  };
  by_day: Array<{
    date: string;
    requests: number;
    users: number;
    replenishment_requests: number;
  }>;
  by_source: Array<{
    source: string;
    requests: number;
    users: number;
    replenishment_requests: number;
  }>;
  by_user: Array<{
    source: string;
    actor_ref: string;
    name: string;
    username: string | null;
    account_matched: boolean;
    portal_user_id: number | null;
    portal_username: string | null;
    portal_display_name: string | null;
    requests: number;
    replenishment_requests: number;
    replenishment_rate: number;
    last_used_at: string | null;
  }>;
  by_tool: Array<{ tool: string; requests: number }>;
  by_category: Array<{
    category: string;
    requests: number;
    rate: number;
  }>;
  by_tool_detail: Array<{
    category: string;
    tool: string;
    detail: string | null;
    requests: number;
  }>;
  note: string;
}

const SOURCE_LABELS: Record<string, string> = {
  web: "网页",
  feishu: "飞书",
  api: "API",
};

const TOOL_CATEGORY_LABELS: Record<string, string> = {
  replenishment: "补货系统",
  profit: "经营利润",
  lingxing_api: "领星接口",
  portal: "门户检索",
  monitor: "监控系统",
  knowledge: "飞书知识库",
  other: "其他工具",
};

const EMPTY_STATS: DashboardStats = {
  today_visitors: 0,
  online_users: 0,
  active_vms: 0,
  today_page_views: 0,
  today_app_accesses: 0,
  app_ranking: [],
  hourly: [],
  trend: [],
  timezone: "Asia/Shanghai",
  generated_at: "",
};

export default function DashboardScreenPage() {
  const router = useRouter();
  const { me, apps } = usePortalAuth();
  const [vms, setVms] = useState<VMInfo[]>([]);
  const [favoriteAppIds, setFavoriteAppIds] = useState<number[]>([]);
  const [favoriteVmIds, setFavoriteVmIds] = useState<number[]>([]);
  const [stats, setStats] = useState<DashboardStats>(EMPTY_STATS);
  const [xiaohuiUsage, setXiaohuiUsage] =
    useState<XiaohuiUsageStats | null>(null);
  const [xiaohuiUsageLoading, setXiaohuiUsageLoading] = useState(true);
  const [loading, setLoading] = useState(true);
  const [err, setErr] = useState<string | null>(null);
  const [greeting, setGreeting] = useState("你好");

  useEffect(() => {
    const hour = getPortalHour();
    if (hour < 6) setGreeting("凌晨好");
    else if (hour < 11) setGreeting("上午好");
    else if (hour < 14) setGreeting("中午好");
    else if (hour < 18) setGreeting("下午好");
    else setGreeting("晚上好");
  }, []);

  useEffect(() => {
    let alive = true;
    void (async () => {
      try {
        const usage = await api.get<XiaohuiUsageStats>(
          "/api/analytics/xiaohui-usage?days=30"
        );
        if (alive) setXiaohuiUsage(usage);
      } catch {
        if (alive) setXiaohuiUsage(null);
      } finally {
        if (alive) setXiaohuiUsageLoading(false);
      }
    })();
    return () => {
      alive = false;
    };
  }, []);

  useEffect(() => {
    let alive = true;
    void (async () => {
      try {
        const result = await api.get<PortalDashboardResponse>("/api/portal/dashboard");
        if (!alive) return;
        setVms(result.vms || []);
        setFavoriteAppIds(result.favorites?.app_ids || []);
        setFavoriteVmIds(result.favorites?.vm_ids || []);
        setStats(result.stats);
      } catch (error: unknown) {
        if (alive) setErr(error instanceof Error ? error.message : "加载数据失败");
      } finally {
        if (alive) setLoading(false);
      }
    })();
    return () => {
      alive = false;
    };
  }, []);

  const favoriteApps = useMemo(() => {
    const appMap = new Map(apps.map((app) => [app.id, app]));
    return favoriteAppIds
      .map((id) => appMap.get(id))
      .filter((app): app is AppInfo => Boolean(app))
      .slice(0, 8);
  }, [apps, favoriteAppIds]);

  const favoriteVms = useMemo(() => {
    const vmMap = new Map(vms.map((vm) => [vm.id, vm]));
    return favoriteVmIds
      .map((id) => vmMap.get(id))
      .filter((vm): vm is VMInfo => Boolean(vm))
      .slice(0, 8);
  }, [vms, favoriteVmIds]);

  const setAppFavoriteState = (app: AppInfo, favorite: boolean) => {
    setFavoriteAppIds((current) =>
      favorite
        ? current.includes(app.id)
          ? current
          : [app.id, ...current]
        : current.filter((id) => id !== app.id)
    );
  };

  const removeVmFavorite = async (vm: VMInfo) => {
    setFavoriteVmIds((current) => current.filter((id) => id !== vm.id));
    try {
      await api.post(`/api/favorites/vm/${vm.id}/toggle`);
    } catch {
      setFavoriteVmIds((current) => [vm.id, ...current]);
    }
  };

  const kpis = [
    {
      label: "收录应用",
      value: apps.length,
      note: "当前账号可访问的应用",
      icon: <Blocks className="w-5 h-5" />,
      tone: "blue",
    },
    {
      label: "收录虚拟机",
      value: vms.length,
      note: "当前账号可访问的设备",
      icon: <Monitor className="w-5 h-5" />,
      tone: "violet",
    },
    {
      label: "今日访客",
      value: stats.today_visitors,
      note: "按真实客户端 IP 去重",
      icon: <Users className="w-5 h-5" />,
      tone: "blue",
    },
    {
      label: "用户在线",
      value: stats.online_users,
      note: "近 15 分钟活跃（10 分钟心跳）",
      icon: <Radio className="w-5 h-5" />,
      tone: "green",
    },
    {
      label: "远程使用中",
      value: stats.active_vms,
      note: "当前被占用的虚拟机",
      icon: <Monitor className="w-5 h-5" />,
      tone: "violet",
    },
    {
      label: "应用访问",
      value: stats.today_app_accesses,
      note: `今日页面浏览 ${stats.today_page_views} 次`,
      icon: <Activity className="w-5 h-5" />,
      tone: "amber",
    },
  ];

  return (
    <div className="space-y-6 animate-fade-in">
      <div className="flex flex-col md:flex-row md:items-end md:justify-between gap-3">
        <div>
          <h1 className="page-title">
            {greeting}，{me?.display_name || me?.username || "用户"} 👋
          </h1>
          <div className="page-subtitle">
            今日业务态势、收藏入口和远程资源状态集中呈现。
          </div>
        </div>
        {me && (
          <div className="flex flex-wrap gap-2">
            {me.roles.map((role) => (
              <span key={role} className={`badge ${role === "admin" ? "danger" : "primary"}`}>
                <ShieldCheck className="w-3 h-3" />
                {role}
              </span>
            ))}
          </div>
        )}
      </div>

      {err && (
        <div
          className="panel p-4"
          style={{
            borderColor: "color-mix(in srgb, var(--accent-danger) 40%, transparent)",
            background: "color-mix(in srgb, var(--accent-danger) 8%, transparent)",
            color: "var(--accent-danger)",
          }}
        >
          加载失败：{err}
        </div>
      )}

      <SiteDetailCard
        canViewSpecs={hasPermission(me?.permissions, "portal:site:spec_read")}
      />

      <DashboardVisualization stats={stats} loading={loading} kpis={kpis} />

      <XiaohuiUsagePanel
        data={xiaohuiUsage}
        loading={xiaohuiUsageLoading}
      />

      <section>
        <SectionHeading
          title="我的应用"
          description="仅显示已收藏应用，最多 8 个"
          count={favoriteApps.length}
          href="/app-center/apps"
          action="管理收藏"
        />
        {loading ? (
          <LoadingPanel label="正在加载收藏应用…" />
        ) : favoriteApps.length === 0 ? (
          <EmptyPanel
            icon={<Blocks className="w-9 h-9" />}
            title="还没有收藏应用"
            description="前往应用列表，点击卡片右上角星标即可固定到仪表盘。"
            href="/app-center/apps"
            action="去收藏应用"
          />
        ) : (
          <div className="app-card-grid">
            {favoriteApps.map((app) => (
              <AppCard
                key={app.id}
                app={app}
                isFavorite
                onFavoriteChange={(favorite) => setAppFavoriteState(app, favorite)}
              />
            ))}
          </div>
        )}
      </section>

      <section>
        <SectionHeading
          title="我的虚拟机"
          description="仅显示已收藏虚拟机，状态每 30 秒刷新"
          count={favoriteVms.length}
          href="/app-center/vms"
          action="管理收藏"
        />
        {loading ? (
          <LoadingPanel label="正在加载收藏虚拟机…" />
        ) : favoriteVms.length === 0 ? (
          <EmptyPanel
            icon={<Monitor className="w-9 h-9" />}
            title="还没有收藏虚拟机"
            description="前往虚拟机列表收藏常用设备，仪表盘最多展示 8 台。"
            href="/app-center/vms"
            action="去收藏虚拟机"
          />
        ) : (
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
            {favoriteVms.map((vm) => (
              <DashboardVmCard
                key={vm.id}
                vm={vm}
                onOpen={() => router.push("/app-center/vms")}
                onRemove={() => void removeVmFavorite(vm)}
              />
            ))}
          </div>
        )}
      </section>
    </div>
  );
}

function DashboardVisualization({
  stats,
  loading,
  kpis,
}: {
  stats: DashboardStats;
  loading: boolean;
  kpis: Array<{
    label: string;
    value: number;
    note: string;
    icon: React.ReactNode;
    tone: string;
  }>;
}) {
  const maxRank = Math.max(1, ...stats.app_ranking.map((item) => item.count));
  return (
    <section className="visual-dashboard panel">
      <div className="visual-grid-bg" aria-hidden />
      <div className="relative z-10">
        <div className="flex flex-col lg:flex-row lg:items-center lg:justify-between gap-3 mb-5">
          <div>
            <div className="flex items-center gap-2 text-xs uppercase tracking-[0.24em]" style={{ color: "var(--text-muted)" }}>
              <TrendingUp className="w-4 h-4" style={{ color: "var(--accent-primary)" }} />
              OPERATION OVERVIEW
            </div>
            <h2 className="text-xl font-bold mt-1" style={{ color: "var(--text-primary)" }}>
              门户运行态势
            </h2>
          </div>
          <div className="flex items-center gap-2 text-[11px]" style={{ color: "var(--text-muted)" }}>
            <span className="live-dot" />
            实时聚合 · 数据口径 {stats.timezone}
          </div>
        </div>

        <div className="grid grid-cols-2 lg:grid-cols-3 2xl:grid-cols-6 gap-3">
          {kpis.map((item) => (
            <div key={item.label} className={`visual-kpi tone-${item.tone}`}>
              <div className="visual-kpi-icon">{item.icon}</div>
              <div className="min-w-0">
                <div className="text-xs" style={{ color: "var(--text-muted)" }}>{item.label}</div>
                <div className="visual-kpi-value">
                  {loading ? <span className="opacity-40">—</span> : item.value}
                </div>
                <div className="text-[10px] truncate" style={{ color: "var(--text-muted)" }}>{item.note}</div>
              </div>
            </div>
          ))}
        </div>

        <div className="grid lg:grid-cols-[1.05fr_1.4fr] gap-4 mt-4">
          <div className="visual-chart-card">
            <div className="flex items-center justify-between mb-3">
              <div className="visual-chart-title">
                <Activity className="w-4 h-4" />
                应用访问排行榜
              </div>
              <span className="text-[10px]" style={{ color: "var(--text-muted)" }}>TODAY · TOP 6</span>
            </div>
            {stats.app_ranking.length === 0 ? (
              <div className="visual-empty">今日暂无应用访问记录</div>
            ) : (
              <div className="space-y-3">
                {stats.app_ranking.map((item, index) => (
                  <div key={item.app_id} className="ranking-row">
                    <span className={`ranking-index ${index < 3 ? "is-hot" : ""}`}>{String(index + 1).padStart(2, "0")}</span>
                    <AppIcon
                      icon={item.icon}
                      name={item.name}
                      className="ranking-icon"
                      fallback={<span aria-hidden>📦</span>}
                    />
                    <span className="ranking-name" title={item.name}>{item.name}</span>
                    <span className="ranking-track">
                      <i style={{ width: `${Math.max(8, (item.count / maxRank) * 100)}%` }} />
                    </span>
                    <strong>{item.count}</strong>
                  </div>
                ))}
              </div>
            )}
          </div>

          <div className="visual-chart-card">
            <div className="flex items-center justify-between mb-2">
              <div className="visual-chart-title">
                <Users className="w-4 h-4" />
                近 7 日访客趋势
              </div>
              <div className="flex items-center gap-3 text-[10px]" style={{ color: "var(--text-muted)" }}>
                <span><i className="legend-dot is-blue" />访客</span>
                <span><i className="legend-dot is-purple" />访问量</span>
              </div>
            </div>
            <TrendChart trend={stats.trend} />
            <HourlyBars hourly={stats.hourly} />
          </div>
        </div>
      </div>
    </section>
  );
}

function TrendChart({ trend }: { trend: DashboardStats["trend"] }) {
  if (trend.length === 0) {
    return <div className="visual-empty h-[150px]">暂无趋势数据</div>;
  }
  const width = 620;
  const height = 150;
  const padX = 14;
  const padY = 18;
  const max = Math.max(1, ...trend.map((item) => Math.max(item.visitors, item.accesses)));
  const points = (key: "visitors" | "accesses") =>
    trend
      .map((item, index) => {
        const x = padX + (index * (width - padX * 2)) / Math.max(1, trend.length - 1);
        const y = height - padY - (item[key] / max) * (height - padY * 2);
        return `${x},${y}`;
      })
      .join(" ");
  return (
    <div className="trend-chart">
      <svg viewBox={`0 0 ${width} ${height}`} role="img" aria-label="近七日访客与访问量趋势">
        {[0.25, 0.5, 0.75].map((ratio) => (
          <line
            key={ratio}
            x1={padX}
            x2={width - padX}
            y1={padY + (height - padY * 2) * ratio}
            y2={padY + (height - padY * 2) * ratio}
            stroke="currentColor"
            strokeOpacity="0.1"
            strokeDasharray="4 6"
          />
        ))}
        <polyline points={points("accesses")} fill="none" stroke="var(--accent-secondary)" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" />
        <polyline points={points("visitors")} fill="none" stroke="var(--accent-primary)" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" />
      </svg>
      <div className="trend-labels">
        {trend.map((item) => (
          <span key={item.date}>{item.date.slice(5)}</span>
        ))}
      </div>
    </div>
  );
}

function HourlyBars({ hourly }: { hourly: DashboardStats["hourly"] }) {
  const max = Math.max(1, ...hourly.map((item) => item.count));
  const shown = hourly.filter((_, index) => index % 2 === 0);
  return (
    <div className="mt-4 pt-3 border-t" style={{ borderColor: "var(--border-color)" }}>
      <div className="flex items-center justify-between mb-2">
        <span className="text-[10px] tracking-wider" style={{ color: "var(--text-muted)" }}>24H ACTIVITY</span>
        <span className="text-[10px]" style={{ color: "var(--text-muted)" }}>每 2 小时采样</span>
      </div>
      <div className="hourly-bars">
        {shown.map((item) => (
          <div key={item.hour} className="hourly-bar-wrap" title={`${item.hour} · ${item.count} 次`}>
            <i style={{ height: `${Math.max(4, (item.count / max) * 100)}%` }} />
            <span>{item.hour.slice(0, 2)}</span>
          </div>
        ))}
      </div>
    </div>
  );
}

function DashboardVmCard({
  vm,
  onOpen,
  onRemove,
}: {
  vm: VMInfo;
  onOpen: () => void;
  onRemove: () => void;
}) {
  return (
    <div
      role="button"
      tabIndex={0}
      onClick={onOpen}
      onKeyDown={(event) => {
        if (event.target !== event.currentTarget) return;
        if (event.key === "Enter" || event.key === " ") {
          event.preventDefault();
          onOpen();
        }
      }}
      className="panel hud p-5 w-full text-left group no-select cursor-pointer relative"
    >
      <button
        type="button"
        className="favorite-button is-active"
        onClick={(event) => {
          event.stopPropagation();
          onRemove();
        }}
        title="取消收藏"
      >
        <Star className="w-4 h-4" fill="currentColor" />
      </button>
      <div className="flex items-start gap-4">
        <div className="dashboard-vm-icon">
          <Monitor className="w-7 h-7" />
        </div>
        <div className="min-w-0 flex-1 pr-6">
          <h3 className="font-semibold truncate" style={{ color: "var(--text-primary)", fontSize: 16 }}>
            {vm.name}
          </h3>
          <div className="text-xs mt-1 font-mono" style={{ color: "var(--accent-primary)" }}>
            {vm.ip}:{vm.port}
          </div>
          <span className={`vm-usage-pill is-compact ${vm.is_in_use ? "is-busy" : vm.is_pending ? "is-pending" : "is-idle"}`}>
            <i className={`status-dot ${vm.is_in_use ? "is-busy" : vm.is_pending ? "is-pending" : "is-idle"}`} />
            {vm.is_in_use
              ? vm.current_user_name || "账户使用中"
              : vm.is_pending
                ? vm.pending_owned_by_me
                  ? "待启动"
                  : `${vm.pending_user_name || "其他用户"}正在准备`
                : "当前无人使用"}
          </span>
          <div className="flex items-center justify-between mt-3 text-[11px]" style={{ color: "var(--text-muted)" }}>
            <span>今日 {vm.today_connections || 0} 次</span>
            <span className="flex items-center gap-1" style={{ color: "var(--accent-primary)" }}>
              查看详情 <ArrowRight className="w-3 h-3" />
            </span>
          </div>
        </div>
      </div>
    </div>
  );
}

function XiaohuiUsagePanel({
  data,
  loading,
}: {
  data: XiaohuiUsageStats | null;
  loading: boolean;
}) {
  const [selectedCategory, setSelectedCategory] =
    useState("replenishment");
  if (loading) {
    return <LoadingPanel label="正在加载小汇使用统计…" />;
  }
  if (!data) {
    return (
      <div className="panel p-5 text-sm" style={{ color: "var(--text-muted)" }}>
        小汇使用统计暂时不可用。
      </div>
    );
  }

  const totals = data.totals;
  const categoryMap = new Map(
    data.by_category.map((item) => [item.category, item])
  );
  const categoryOptions = [
    "replenishment",
    "profit",
    "lingxing_api",
    "portal",
    "monitor",
    "knowledge",
    "other",
  ].map((category) => ({
    category,
    requests: categoryMap.get(category)?.requests || 0,
    rate: categoryMap.get(category)?.rate || 0,
  }));
  const selectedCategoryData =
    categoryOptions.find((item) => item.category === selectedCategory)
    || categoryOptions[0];
  const maxCategory = Math.max(
    1,
    ...categoryOptions.map((item) => item.requests)
  );
  const recentDays = data.by_day.slice(-14);
  const maxDay = Math.max(
    1,
    ...recentDays.map((item) => item.requests)
  );
  const users = data.by_user.slice(0, 12);
  const kpis = [
    {
      label: "近30天请求",
      value: totals.requests.toLocaleString(),
      note: `成功 ${totals.successful_requests.toLocaleString()} 次`,
    },
    {
      label: "使用人数",
      value: totals.users.toLocaleString(),
      note: "按网页账号或飞书 openID 去重",
    },
    {
      label:
        selectedCategory === "replenishment"
          ? "补货系统侧"
          : TOOL_CATEGORY_LABELS[selectedCategory] || selectedCategory,
      value: selectedCategoryData.requests.toLocaleString(),
      note: `占全部请求 ${selectedCategoryData.rate.toFixed(1)}%`,
    },
    {
      label: "平均响应",
      value:
        totals.avg_duration_ms > 0
          ? `${(totals.avg_duration_ms / 1000).toFixed(1)}s`
          : "—",
      note: `成功率 ${totals.success_rate.toFixed(1)}%`,
    },
  ];
  return (
    <section className="panel p-5 hud">
      <div className="flex flex-col md:flex-row md:items-end md:justify-between gap-3 mb-4">
        <div>
          <div className="text-xs uppercase tracking-[0.2em]" style={{ color: "var(--text-muted)" }}>
            XIAOHUI USAGE
          </div>
          <h2 className="text-lg font-semibold mt-1 flex items-center gap-2">
            <Bot className="w-5 h-5" style={{ color: "var(--accent-primary)" }} />
            小汇使用统计
          </h2>
          <div className="text-xs mt-1" style={{ color: "var(--text-muted)" }}>
            {data.start_date} 至 {data.end_date} · 按实际问答请求统计
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <label
            className="flex items-center gap-2 text-xs"
            style={{ color: "var(--text-muted)" }}
          >
            分类筛选
            <select
              value={selectedCategory}
              onChange={(event) => setSelectedCategory(event.target.value)}
              className="rounded-lg px-2.5 py-1.5 text-xs outline-none"
              style={{
                color: "var(--text-primary)",
                background: "var(--bg-surface-2)",
                border: "1px solid var(--border-color)",
              }}
            >
              {categoryOptions.map((item) => (
                <option key={item.category} value={item.category}>
                  {TOOL_CATEGORY_LABELS[item.category] || item.category}
                  （{item.requests}）
                </option>
              ))}
            </select>
          </label>
          {data.by_source.map((item) => (
            <span key={item.source} className="badge">
              {SOURCE_LABELS[item.source] || item.source} {item.requests}
            </span>
          ))}
        </div>
      </div>

      <div className="grid grid-cols-2 xl:grid-cols-4 gap-3">
        {kpis.map((item) => (
          <div
            key={item.label}
            className="rounded-xl p-3"
            style={{
              background: "var(--bg-surface-2)",
              border: "1px solid var(--border-color)",
            }}
          >
            <div className="text-xs" style={{ color: "var(--text-muted)" }}>
              {item.label}
            </div>
            <div className="text-2xl font-bold mt-1" style={{ color: "var(--accent-primary)" }}>
              {item.value}
            </div>
            <div className="text-[11px] mt-1" style={{ color: "var(--text-muted)" }}>
              {item.note}
            </div>
          </div>
        ))}
      </div>

      <div
        className="rounded-xl p-4 mb-4"
        style={{ background: "var(--bg-surface-2)" }}
      >
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-1 mb-3">
          <div className="text-sm font-semibold">业务分类使用对比</div>
          <div className="text-[11px]" style={{ color: "var(--text-muted)" }}>
            当前：{TOOL_CATEGORY_LABELS[selectedCategory] || selectedCategory}
            {" · "}
            {selectedCategoryData.requests} 次
            {" · "}
            {selectedCategoryData.rate.toFixed(1)}%
          </div>
        </div>
        <div className="space-y-2">
          {categoryOptions.map((item) => {
            const active = item.category === selectedCategory;
            return (
              <button
                type="button"
                key={item.category}
                onClick={() => setSelectedCategory(item.category)}
                className="w-full grid grid-cols-[116px_1fr_72px] items-center gap-3 text-left"
              >
                <span
                  className="text-xs truncate"
                  style={{
                    color: active
                      ? "var(--text-primary)"
                      : "var(--text-muted)",
                    fontWeight: active ? 600 : 400,
                  }}
                >
                  {TOOL_CATEGORY_LABELS[item.category] || item.category}
                </span>
                <span
                  className="h-2.5 rounded-full overflow-hidden"
                  style={{
                    background: "color-mix(in srgb, var(--border-color) 55%, transparent)",
                  }}
                >
                  <span
                    className="block h-full rounded-full transition-all"
                    style={{
                      width: `${Math.max(item.requests ? 4 : 0, (item.requests / maxCategory) * 100)}%`,
                      background: active
                        ? "linear-gradient(90deg, var(--accent-primary), var(--accent-secondary))"
                        : "color-mix(in srgb, var(--accent-primary) 42%, transparent)",
                    }}
                  />
                </span>
                <span
                  className="text-right text-xs font-mono"
                  style={{
                    color: active
                      ? "var(--accent-primary)"
                      : "var(--text-muted)",
                  }}
                >
                  {item.requests} · {item.rate.toFixed(0)}%
                </span>
              </button>
            );
          })}
        </div>
        <div className="text-[10px] mt-3" style={{ color: "var(--text-muted)" }}>
          一次请求可能同时调用多个业务系统，因此各分类次数可以重叠。
        </div>
      </div>

      <div className="grid xl:grid-cols-[0.85fr_1.4fr] gap-4 mt-4">
        <div
          className="rounded-xl p-4"
          style={{ background: "var(--bg-surface-2)" }}
        >
          <div className="text-sm font-semibold mb-3 flex items-center gap-2">
            <Activity className="w-4 h-4" style={{ color: "var(--accent-green)" }} />
            最近 14 天请求
          </div>
          <div className="h-36 flex items-end gap-1.5">
            {recentDays.map((item) => (
              <div
                key={item.date}
                className="flex-1 min-w-0 h-full flex flex-col justify-end items-center gap-1"
                title={`${item.date}：${item.requests} 次，补货侧 ${item.replenishment_requests} 次`}
              >
                <div className="text-[9px]" style={{ color: "var(--text-muted)" }}>
                  {item.requests || ""}
                </div>
                <div
                  className="w-full rounded-t"
                  style={{
                    height: `${Math.max(item.requests ? 8 : 2, (item.requests / maxDay) * 100)}%`,
                    background: item.replenishment_requests
                      ? "linear-gradient(180deg, var(--accent-primary), var(--accent-secondary))"
                      : "color-mix(in srgb, var(--accent-primary) 34%, transparent)",
                  }}
                />
                <div className="text-[8px] rotate-0" style={{ color: "var(--text-muted)" }}>
                  {item.date.slice(5)}
                </div>
              </div>
            ))}
          </div>
        </div>

        <div
          className="rounded-xl p-4 overflow-hidden"
          style={{ background: "var(--bg-surface-2)" }}
        >
          <div className="text-sm font-semibold mb-3 flex items-center gap-2">
            <MessageSquare className="w-4 h-4" style={{ color: "var(--accent-secondary)" }} />
            人员使用排行
          </div>
          {users.length === 0 ? (
            <div className="text-xs py-8 text-center" style={{ color: "var(--text-muted)" }}>
              统计开启后还没有小汇请求
            </div>
          ) : (
            <div className="overflow-auto max-h-44">
              <table className="w-full text-xs">
                <thead style={{ color: "var(--text-muted)" }}>
                  <tr>
                    <th className="text-left font-medium pb-2">人员</th>
                    <th className="text-left font-medium pb-2">来源</th>
                    <th className="text-right font-medium pb-2">请求</th>
                    <th className="text-right font-medium pb-2">补货侧</th>
                    <th className="text-right font-medium pb-2">最近使用</th>
                  </tr>
                </thead>
                <tbody>
                  {users.map((item) => (
                    <tr
                      key={`${item.source}-${item.actor_ref}`}
                      style={{ borderTop: "1px solid var(--border-color)" }}
                    >
                      <td className="py-2 pr-3">
                        <div className="font-medium" style={{ color: "var(--text-primary)" }}>
                          {item.name || "未解析用户"}
                        </div>
                        <div className="text-[10px]" style={{ color: "var(--text-muted)" }}>
                          {item.actor_ref}
                        </div>
                        <div
                          className="text-[10px] mt-0.5"
                          style={{
                            color: item.account_matched
                              ? "var(--accent-green)"
                              : "var(--accent-warn)",
                          }}
                        >
                          {item.account_matched
                            ? `门户账户：${item.portal_username || item.portal_display_name || "已匹配"}`
                            : "尚未匹配门户账户"}
                        </div>
                      </td>
                      <td className="py-2 pr-3">
                        <span className="badge">
                          {SOURCE_LABELS[item.source] || item.source}
                        </span>
                      </td>
                      <td className="text-right py-2 font-mono font-semibold">
                        {item.requests}
                      </td>
                      <td className="text-right py-2 font-mono">
                        {item.replenishment_requests}
                        <span className="text-[10px] ml-1" style={{ color: "var(--text-muted)" }}>
                          {item.replenishment_rate.toFixed(0)}%
                        </span>
                      </td>
                      <td className="text-right py-2 text-[10px]" style={{ color: "var(--text-muted)" }}>
                        {item.last_used_at
                          ? new Date(item.last_used_at).toLocaleString("zh-CN", {
                              timeZone: data.timezone,
                              month: "2-digit",
                              day: "2-digit",
                              hour: "2-digit",
                              minute: "2-digit",
                            })
                          : "—"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>

      {data.by_tool_detail.length > 0 && (
        <div
          className="rounded-xl p-4 mt-4"
          style={{ background: "var(--bg-surface-2)" }}
        >
          <div className="text-sm font-semibold mb-3">
            接口与业务工具分布
          </div>
          <div className="flex flex-wrap gap-2">
            {data.by_tool_detail.slice(0, 20).map((item) => (
              <span
                key={`${item.category}-${item.tool}-${item.detail || ""}`}
                className="inline-flex items-center gap-2 px-2.5 py-1.5 rounded-lg text-[11px]"
                style={{
                  border: "1px solid var(--border-color)",
                  background: "color-mix(in srgb, var(--accent-primary) 7%, transparent)",
                  color: "var(--text-secondary)",
                }}
              >
                <strong style={{ color: "var(--text-primary)" }}>
                  {TOOL_CATEGORY_LABELS[item.category] || item.category}
                </strong>
                <span>{item.detail || item.tool}</span>
                <b style={{ color: "var(--accent-primary)" }}>{item.requests}</b>
              </span>
            ))}
          </div>
        </div>
      )}

      <div className="text-[11px] mt-3" style={{ color: "var(--text-muted)" }}>
        {data.note} “补货系统侧”指实际调用自动补货决策系统工具，
        或在明确补货决策问题中预取了权威补货计算结果。
      </div>
    </section>
  );
}

function SectionHeading({
  title,
  description,
  count,
  href,
  action,
}: {
  title: string;
  description: string;
  count: number;
  href: string;
  action: string;
}) {
  return (
    <div className="flex items-end justify-between gap-3 mb-3">
      <div>
        <div className="flex items-center gap-2">
          <h2 className="text-base font-semibold" style={{ color: "var(--text-primary)" }}>{title}</h2>
          <span className="badge primary">{count} / 8</span>
        </div>
        <div className="text-xs mt-1" style={{ color: "var(--text-muted)" }}>{description}</div>
      </div>
      <Link href={href} className="flex items-center gap-1 text-xs font-medium" style={{ color: "var(--accent-primary)" }}>
        {action} <ArrowRight className="w-3.5 h-3.5" />
      </Link>
    </div>
  );
}

function LoadingPanel({ label }: { label: string }) {
  return (
    <div className="panel p-10 hud flex items-center justify-center gap-2" style={{ color: "var(--text-muted)" }}>
      <Loader2 className="w-5 h-5 animate-spin" /> {label}
    </div>
  );
}

function EmptyPanel({
  icon,
  title,
  description,
  href,
  action,
}: {
  icon: React.ReactNode;
  title: string;
  description: string;
  href: string;
  action: string;
}) {
  return (
    <div className="panel p-10 hud text-center" style={{ color: "var(--text-muted)" }}>
      <div className="mx-auto mb-3 w-fit opacity-50">{icon}</div>
      <div className="font-medium" style={{ color: "var(--text-secondary)" }}>{title}</div>
      <div className="text-xs mt-1">{description}</div>
      <Link href={href} className="btn-ghost mt-4 !inline-flex">
        <Star className="w-4 h-4" /> {action}
      </Link>
    </div>
  );
}
