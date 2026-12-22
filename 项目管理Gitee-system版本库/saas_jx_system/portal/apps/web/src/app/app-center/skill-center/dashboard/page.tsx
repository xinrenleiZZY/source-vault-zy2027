"use client";

// Skill center is integrated as an application-center sub-route.
import { useCallback, useEffect, useState } from "react";
import {
  Activity,
  Clock3,
  Layers3,
  Loader2,
  PlayCircle,
  RefreshCw,
} from "lucide-react";

import {
  runStatus,
  skillCenterApi,
  type ActiveSkill,
  type SkillCenterDashboard,
  type SkillDailyTrend,
  type SkillStatusCount,
} from "@/lib/skill-center";
import { formatDateTime } from "@/lib/types";

const EMPTY_DASHBOARD: SkillCenterDashboard = {
  summary: {},
  daily_trend: [],
  status_distribution: [],
  top_skills: [],
};

export default function SkillCenterDashboardPage() {
  const [data, setData] = useState<SkillCenterDashboard>(EMPTY_DASHBOARD);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async (silent = false) => {
    if (silent) setRefreshing(true);
    else setLoading(true);
    try {
      const result = await skillCenterApi.dashboard();
      setData({
        summary: result.summary || {},
        daily_trend: result.daily_trend || [],
        status_distribution: result.status_distribution || [],
        top_skills: result.top_skills || [],
      });
      setError(null);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "仪表盘加载失败");
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, []);

  useEffect(() => {
    void load();
    const timer = window.setInterval(() => {
      if (document.visibilityState === "visible") void load(true);
    }, 30_000);
    const onVisibility = () => {
      if (document.visibilityState === "visible") void load(true);
    };
    document.addEventListener("visibilitychange", onVisibility);
    return () => {
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", onVisibility);
    };
  }, [load]);

  const summary = data.summary || {};
  const loadCount = (summary.running || 0) + (summary.queued || 0);
  const kpis = [
    {
      label: "24h 执行次数",
      value: summary.runs_24h || 0,
      note: `成功 ${summary.success_24h || 0} · 失败 ${
        summary.failed_24h || 0
      }`,
      icon: <Activity className="h-5 w-5" />,
      tone: "",
    },
    {
      label: "24h 成功率",
      value: `${summary.success_rate_24h || 0}%`,
      note: `共 ${summary.runs_24h || 0} 次执行`,
      icon: <PlayCircle className="h-5 w-5" />,
      tone: "tone-green",
    },
    {
      label: "当前负载",
      value: loadCount,
      note: `运行中 ${summary.running || 0} · 排队 ${
        summary.queued || 0
      }`,
      icon: <Clock3 className="h-5 w-5" />,
      tone: "tone-amber",
    },
    {
      label: "已登记 Skill",
      value: summary.skill_count || 0,
      note: `启用 ${summary.enabled_skill_count || 0} 个`,
      icon: <Layers3 className="h-5 w-5" />,
      tone: "tone-violet",
    },
  ];

  return (
    <div className="skill-center-page">
      <div className="skill-center-heading">
        <div>
          <div className="skill-center-eyebrow">Skill Analytics</div>
          <h1>运行仪表盘</h1>
          <p>快速查看执行量、成功率和当前最活跃的 Skill。</p>
        </div>
        <button
          type="button"
          className="skill-center-freshness"
          onClick={() => void load(true)}
          disabled={refreshing}
        >
          {refreshing ? (
            <Loader2 className="h-3.5 w-3.5 animate-spin" />
          ) : (
            <RefreshCw className="h-3.5 w-3.5" />
          )}
          最近 7 天 · 每 10 秒更新
        </button>
      </div>

      {error ? <div className="skill-center-alert">{error}</div> : null}

      <div className="skill-center-kpi-grid">
        {kpis.map((item) => (
          <article key={item.label} className={`skill-center-kpi ${item.tone}`}>
            <div>
              <div className="skill-center-kpi-label">{item.label}</div>
              <div className="skill-center-kpi-value">
                {loading ? <span className="opacity-40">—</span> : item.value}
              </div>
              <div className="skill-center-kpi-note">{item.note}</div>
            </div>
            <div className="skill-center-kpi-icon">{item.icon}</div>
          </article>
        ))}
      </div>

      <div className="skill-center-two-column">
        <article className="skill-center-card">
          <div className="skill-center-card-head">
            <div>
              <h2>每日运行趋势</h2>
              <p>按成功、失败和其他状态拆分最近七天的执行量。</p>
            </div>
          </div>
          <div className="skill-center-chart-body">
            <DailyTrendChart data={data.daily_trend || []} />
          </div>
        </article>

        <article className="skill-center-card">
          <div className="skill-center-card-head">
            <div>
              <h2>状态分布</h2>
              <p>最近七天的运行结果构成。</p>
            </div>
          </div>
          <StatusDistribution data={data.status_distribution || []} />
        </article>
      </div>

      <article className="skill-center-card">
        <div className="skill-center-card-head">
          <div>
            <h2>活跃 Skill</h2>
            <p>最近七天执行次数 Top 5，条长表示执行量。</p>
          </div>
          <span className="skill-center-status-pill">TOP 5</span>
        </div>
        <ActiveSkills data={(data.top_skills || []).slice(0, 5)} />
      </article>
    </div>
  );
}

function DailyTrendChart({ data }: { data: SkillDailyTrend[] }) {
  if (!data.length) {
    return <div className="skill-center-empty">最近七天暂无运行数据</div>;
  }
  const max = Math.max(1, ...data.map((item) => item.total || 0));
  const width = 760;
  const height = 260;
  const chartLeft = 42;
  const chartRight = 742;
  const chartTop = 18;
  const chartBottom = 218;
  const step = (chartRight - chartLeft) / Math.max(data.length, 1);
  const barWidth = Math.min(16, Math.max(8, step / 6));
  const groupWidth = barWidth * 3 + 8;

  return (
    <div>
      <div className="skill-center-legend">
        <span>
          <i className="skill-center-dot" style={{ background: "#10b981" }} />
          成功
        </span>
        <span>
          <i className="skill-center-dot" style={{ background: "#f43f5e" }} />
          失败
        </span>
        <span>
          <i className="skill-center-dot" style={{ background: "#94a3b8" }} />
          其他状态
        </span>
      </div>
      <div className="overflow-x-auto">
        <svg
          className="skill-center-trend"
          viewBox={`0 0 ${width} ${height}`}
          role="img"
          aria-label="最近七天 Skill 运行趋势"
        >
          {[0, 1, 2, 3, 4].map((index) => {
            const y = chartTop + ((chartBottom - chartTop) * index) / 4;
            const value = Math.round(max * (1 - index / 4));
            return (
              <g key={index}>
                <line
                  x1={chartLeft}
                  x2={chartRight}
                  y1={y}
                  y2={y}
                  stroke="currentColor"
                  strokeOpacity="0.13"
                  strokeDasharray={index === 4 ? undefined : "4 5"}
                />
                <text
                  x={chartLeft - 10}
                  y={y + 4}
                  textAnchor="end"
                  fontSize="10"
                  fill="currentColor"
                  opacity="0.6"
                >
                  {value}
                </text>
              </g>
            );
          })}
          {data.map((item, dayIndex) => {
            const center = chartLeft + step * dayIndex + step / 2;
            const start = center - groupWidth / 2;
            const values = [
              ["success", item.success || 0, "#10b981"],
              ["failed", item.failed || 0, "#f43f5e"],
              ["other", item.other || 0, "#94a3b8"],
            ] as const;
            return (
              <g key={item.date || dayIndex}>
                {values.map(([key, value, color], index) => {
                  const h =
                    value > 0
                      ? Math.max(
                          2,
                          (value / max) * (chartBottom - chartTop)
                        )
                      : 0;
                  return (
                    <rect
                      key={key}
                      x={start + index * (barWidth + 4)}
                      y={chartBottom - h}
                      width={barWidth}
                      height={h}
                      rx="3"
                      fill={color}
                    >
                      <title>
                        {formatTrendDate(item.date)} ·{" "}
                        {key === "success"
                          ? "成功"
                          : key === "failed"
                          ? "失败"
                          : "其他"}
                        ：{value}
                      </title>
                    </rect>
                  );
                })}
                <text
                  x={center}
                  y={244}
                  textAnchor="middle"
                  fontSize="10"
                  fontWeight="600"
                  fill="currentColor"
                  opacity="0.62"
                >
                  {formatTrendDate(item.date)}
                </text>
                {item.total ? (
                  <text
                    x={center}
                    y={
                      chartBottom -
                      (item.total / max) * (chartBottom - chartTop) -
                      7
                    }
                    textAnchor="middle"
                    fontSize="9"
                    fontWeight="700"
                    fill="currentColor"
                    opacity="0.72"
                  >
                    {item.total}
                  </text>
                ) : null}
              </g>
            );
          })}
        </svg>
      </div>
    </div>
  );
}

function formatTrendDate(value: string): string {
  if (!value) return "—";
  const date = new Date(`${value}T00:00:00`);
  if (Number.isNaN(date.getTime())) return value;
  return `${date.getMonth() + 1}/${date.getDate()}`;
}

function StatusDistribution({ data }: { data: SkillStatusCount[] }) {
  const total = data.reduce((sum, item) => sum + (item.count || 0), 0);
  let cursor = 0;
  const segments = data
    .filter((item) => item.count > 0)
    .map((item) => {
      const start = cursor;
      cursor += total ? (item.count / total) * 100 : 0;
      return `${runStatus(item.status).color} ${start}% ${cursor}%`;
    });
  const background = total
    ? `conic-gradient(from -90deg, ${segments.join(", ")})`
    : "conic-gradient(var(--border-color) 0 100%)";

  if (!data.length) {
    return <div className="skill-center-empty">最近七天暂无状态数据</div>;
  }

  return (
    <div className="skill-center-donut-wrap">
      <div
        className="skill-center-donut"
        style={{ background }}
        role="img"
        aria-label={`最近七天共运行 ${total} 次`}
      >
        <div className="skill-center-donut-center">
          <strong>{total}</strong>
          <span>7 天运行</span>
        </div>
      </div>
      <div className="skill-center-status-list">
        {data.map((item) => {
          const meta = runStatus(item.status);
          return (
            <div className="skill-center-status-row" key={item.status}>
              <i
                className="skill-center-dot"
                style={{ background: meta.color, borderRadius: 999 }}
              />
              <span>{meta.label}</span>
              <strong>{item.count}</strong>
              <em>
                {total ? `${((item.count / total) * 100).toFixed(1)}%` : "0%"}
              </em>
            </div>
          );
        })}
      </div>
    </div>
  );
}

function ActiveSkills({ data }: { data: ActiveSkill[] }) {
  if (!data.length) {
    return (
      <div className="skill-center-empty">
        登记并运行 Skill 后，这里会展示执行排行。
      </div>
    );
  }
  const max = Math.max(1, ...data.map((item) => item.runs_7d || 0));
  return (
    <div className="overflow-x-auto">
      <div className="skill-center-rank-list">
        <div className="skill-center-legend sm:pl-[232px]">
          <span>
            <i className="skill-center-dot" style={{ background: "#10b981" }} />
            成功
          </span>
          <span>
            <i className="skill-center-dot" style={{ background: "#f43f5e" }} />
            失败
          </span>
          <span>
            <i className="skill-center-dot" style={{ background: "#cbd5e1" }} />
            其他
          </span>
        </div>
        {data.map((item, index) => {
          const runs = item.runs_7d || 0;
          const success = item.success_7d || 0;
          const failed = item.failed_7d || 0;
          const other = Math.max(0, runs - success - failed);
          return (
            <div
              className={`skill-center-rank ${index < 3 ? "is-hot" : ""}`}
              key={`${item.instance_id || item.skill_id || index}`}
            >
              <span className="skill-center-rank-index">{index + 1}</span>
              <span className="skill-center-rank-name">
                <strong>{item.instance_name || item.skill_name || "未命名 Skill"}</strong>
                <span>
                  {item.department_name || "未分配部门"} ·{" "}
                  {item.endpoint_name || "终端已移除"}
                </span>
              </span>
              <span
                className="skill-center-rank-track"
                title={`执行 ${runs} 次`}
              >
                <span
                  className="skill-center-rank-fill"
                  style={{ width: `${(runs / max) * 100}%` }}
                >
                  {success ? (
                    <i
                      style={{
                        width: `${(success / runs) * 100}%`,
                        background: "#10b981",
                      }}
                    />
                  ) : null}
                  {failed ? (
                    <i
                      style={{
                        width: `${(failed / runs) * 100}%`,
                        background: "#f43f5e",
                      }}
                    />
                  ) : null}
                  {other ? (
                    <i
                      style={{
                        width: `${(other / runs) * 100}%`,
                        background: "#cbd5e1",
                      }}
                    />
                  ) : null}
                </span>
              </span>
              <span className="skill-center-rank-total">
                <strong>{runs}</strong> 次
                <span>24h {item.runs_24h || 0}</span>
              </span>
              <span className="text-right">
                <span
                  className={`skill-center-status-pill ${
                    runStatus(item.last_status).className
                  }`}
                >
                  {runStatus(item.last_status).label}
                </span>
                <span className="skill-center-muted mt-1 block">
                  {item.last_run_at ? formatDateTime(item.last_run_at) : "—"}
                </span>
              </span>
            </div>
          );
        })}
      </div>
    </div>
  );
}
