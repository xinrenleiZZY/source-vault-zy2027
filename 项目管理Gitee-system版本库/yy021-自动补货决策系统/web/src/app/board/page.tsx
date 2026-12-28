"use client";

import {
  useCallback,
  useEffect,
  useId,
  useRef,
  useState,
  type CSSProperties,
  type ReactNode,
} from "react";
import styles from "./board.module.css";
import type { AnalysisPlan, DailyReport, OldProductAdvanceAddResult } from "@/lib/api";
import InventoryFreshnessBadge from "@/components/InventoryFreshnessBadge";

interface Kpi {
  label: string;
  value: number | string;
  color: string;
  hint?: string;
}

interface RiskItem {
  asin: string;
  product_level?: string;
  reason: string;
  inventory_days?: number;
}

interface AlertItem {
  asin: string;
  product_name?: string;
  alert_type?: string;
  alert_reason?: string;
  purchase_level?: string;
  purchase_score?: number;
  suggested_qty?: number;
  inventory_days?: number;
}

type ChartDatum = { label: string; value: number };
type PanelIconName = "score" | "levels" | "lifecycle" | "stockout" | "overstock" | "product" | "alert";

const PALETTE = [
  "#5ca8ff",
  "#47d6b2",
  "#ffbc5b",
  "#ff6b7a",
  "#a98bff",
  "#4ed1e8",
  "#f986c1",
  "#9bdc62",
  "#ff8f5b",
  "#7287ff",
];

const FALLBACK_KPIS: Kpi[] = [
  { label: "总 ASIN", value: "—", color: "#5ca8ff", hint: "商品总数" },
  { label: "立即采购", value: "—", color: "#ff6f7d", hint: "需尽快下单" },
  { label: "观察", value: "—", color: "#ffbc5b", hint: "持续关注" },
  { label: "暂停", value: "—", color: "#47d6b2", hint: "暂缓采购" },
  { label: "断货风险", value: "—", color: "#ff9955", hint: "库存告急" },
  { label: "库存积压", value: "—", color: "#a98bff", hint: "超过警戒" },
];

const ICON_PATHS: Record<PanelIconName, ReactNode> = {
  score: (
    <>
      <path d="M4 19V9M10 19V5M16 19v-7M22 19V3" />
      <path d="M2 19h22" />
    </>
  ),
  levels: (
    <>
      <circle cx="12" cy="12" r="7.5" />
      <path d="M12 4.5V12l5.4 3.1" />
    </>
  ),
  lifecycle: (
    <>
      <path d="M4 16.5c3.2-7.8 10.8-10.9 16.5-9" />
      <path d="m17 4.5 4.5 3-2.5 4.8" />
      <path d="M4 20h16" />
    </>
  ),
  stockout: (
    <>
      <path d="M12 3.5 21 20H3L12 3.5Z" />
      <path d="M12 9v5M12 17.3v.2" />
    </>
  ),
  overstock: (
    <>
      <path d="m4 8 8-4 8 4-8 4-8-4Z" />
      <path d="m4 8 8 4 8-4v8l-8 4-8-4V8Z" />
      <path d="M12 12v8" />
    </>
  ),
  product: (
    <>
      <path d="M5 5h14v14H5z" />
      <path d="M9 9h6M9 13h6M9 17h3" />
    </>
  ),
  alert: (
    <>
      <path d="M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9Z" />
      <path d="M10 21h4" />
    </>
  ),
};

function PanelIcon({ name }: { name: PanelIconName }) {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true">
      {ICON_PATHS[name]}
    </svg>
  );
}

// 平滑取整的 Y 轴最大刻度（1/2/2.5/5 ×10^n）
function niceMax(max: number) {
  if (max <= 0) return 1;
  const exp = Math.floor(Math.log10(max));
  const base = Math.pow(10, exp);
  const f = max / base;
  let nf = 10;
  if (f <= 1) nf = 1;
  else if (f <= 2) nf = 2;
  else if (f <= 2.5) nf = 2.5;
  else if (f <= 5) nf = 5;
  return nf * base;
}

function BarChart({ data, color = "#5ca8ff", height = 205 }: { data: ChartDatum[]; color?: string; height?: number }) {
  const gid = useId().replace(/:/g, "");
  const hasData = data.some((item) => Number(item.value) > 0);

  if (!hasData) {
    return <div className={styles.empty}>暂无图表数据</div>;
  }

  const total = data.reduce((sum, item) => sum + (Number(item.value) || 0), 0) || 1;
  const yMax = niceMax(Math.max(...data.map((item) => Number(item.value) || 0), 1));
  const w = 420;
  const padL = 38;
  const padR = 10;
  const padT = 24;
  const padB = 39;
  const plotW = w - padL - padR;
  const plotH = height;
  const bw = plotW / Math.max(data.length, 1);
  const barW = Math.min(bw * 0.52, 24);
  const base = padT + plotH;
  const ticks = [0, 0.25, 0.5, 0.75, 1];
  const fmt = (value: number) => {
    if (value >= 1000) {
      const k = value / 1000;
      return `${Number.isInteger(k) ? k : k.toFixed(1)}k`;
    }
    return `${Math.round(value)}`;
  };
  const points = data.map((item, index) => {
    const value = Number(item.value) || 0;
    const cx = padL + index * bw + bw * 0.5;
    const y = base - (yMax ? (value / yMax) * plotH : 0);
    return {
      cx,
      y,
      value,
      percentage: Math.round((value / total) * 100),
    };
  });
  const linePoints = points.map((point) => `${point.cx},${point.y}`).join(" ");

  return (
    <svg
      className={styles.chartSvg}
      viewBox={`0 0 ${w} ${height + padT + padB}`}
      role="img"
      aria-label="数据分布柱状图"
    >
      <defs>
        <linearGradient id={gid} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor={color} stopOpacity="0.95" />
          <stop offset="100%" stopColor={color} stopOpacity="0.16" />
        </linearGradient>
      </defs>
      {ticks.map((tick) => {
        const y = base - tick * plotH;
        return (
          <g key={tick}>
            <line
              x1={padL}
              x2={w - padR}
              y1={y}
              y2={y}
              stroke={tick === 0 ? "var(--chart-grid-major)" : "var(--chart-grid-minor)"}
              strokeDasharray={tick === 0 ? undefined : "2 4"}
            />
            <text x={padL - 7} y={y + 3.5} textAnchor="end" fontSize="8.5" fill="var(--chart-tick)">
              {fmt(yMax * tick)}
            </text>
          </g>
        );
      })}
      {points.map((point, index) => (
        <g key={`bar-${data[index].label}`}>
          <rect
            x={point.cx - barW / 2}
            y={point.y}
            width={barW}
            height={base - point.y}
            rx="3"
            fill={`url(#${gid})`}
          >
            <title>{`${data[index].label}: ${point.value.toLocaleString()}（${point.percentage}%）`}</title>
          </rect>
          {point.value > 0 && (
            <text x={point.cx} y={point.y - 7} textAnchor="middle" fontSize="8.5" fontWeight="600" fill="var(--chart-value)">
              {point.value.toLocaleString()}
            </text>
          )}
        </g>
      ))}
      <polyline
        points={linePoints}
        fill="none"
        stroke={color}
        strokeWidth="1.35"
        strokeLinecap="round"
        strokeLinejoin="round"
        opacity="0.7"
      />
      {points.map((point) => (
        point.value > 0 ? <circle key={`dot-${point.cx}`} cx={point.cx} cy={point.y} r="2.1" fill="var(--chart-dot)" stroke={color} strokeWidth="1.4" /> : null
      ))}
      {points.map((point, index) => (
        <g key={`label-${data[index].label}`}>
          <text x={point.cx} y={base + 15} textAnchor="middle" fontSize="8.5" fill="var(--chart-label)">
            {data[index].label}
          </text>
          {point.value > 0 && (
            <text x={point.cx} y={base + 28} textAnchor="middle" fontSize="7.5" fill="var(--chart-percent)">
              {point.percentage}%
            </text>
          )}
        </g>
      ))}
    </svg>
  );
}

function DonutChart({ data, size = 154 }: { data: ChartDatum[]; size?: number }) {
  const filtered = data.filter((item) => Number(item.value) > 0);
  const total = filtered.reduce((sum, item) => sum + (Number(item.value) || 0), 0);

  if (filtered.length === 0 || total === 0) {
    return <div className={styles.empty}>暂无图表数据</div>;
  }

  const cx = size / 2;
  const cy = size / 2;
  const radius = size / 2 - 13;
  const stroke = 19;
  const circumference = 2 * Math.PI * radius;
  let accumulated = 0;
  const segments = filtered.map((item, index) => {
    const value = Number(item.value) || 0;
    const fraction = value / total;
    const dash = fraction * circumference;
    const offset = -accumulated * circumference;
    accumulated += fraction;
    return {
      label: item.label,
      value,
      color: PALETTE[index % PALETTE.length],
      dash,
      offset,
      fraction,
    };
  });
  const max = filtered.reduce((best, item) => (Number(item.value) > Number(best.value) ? item : best));
  const maxIndex = filtered.findIndex((item) => item.label === max.label);
  const maxPct = Math.round((Number(max.value) / total) * 100);

  return (
    <div className={styles.donutLayout}>
      <svg
        className={styles.donutSvg}
        viewBox={`0 0 ${size} ${size}`}
        width={size}
        height={size}
        role="img"
        aria-label={`采购等级分布，共 ${total.toLocaleString()} 个`}
      >
        <circle cx={cx} cy={cy} r={radius} fill="none" stroke="var(--chart-ring-track)" strokeWidth={stroke} />
        {segments.map((segment, index) => (
          <circle
            key={segment.label}
            cx={cx}
            cy={cy}
            r={radius}
            fill="none"
            stroke={segment.color}
            strokeWidth={stroke}
            strokeDasharray={`${Math.max(segment.dash - 2.5, 0)} ${circumference - Math.max(segment.dash - 2.5, 0)}`}
            strokeDashoffset={segment.offset}
            transform={`rotate(-90 ${cx} ${cy})`}
          >
            <title>{`${segment.label}: ${segment.value.toLocaleString()}（${Math.round(segment.fraction * 100)}%）`}</title>
          </circle>
        ))}
        <circle cx={cx} cy={cy} r={radius - stroke / 2 - 3} fill="var(--chart-center)" stroke="var(--chart-center-border)" />
        <text x={cx} y={cy + 1} textAnchor="middle" fontSize="18" fontWeight="650" fill="var(--chart-total)">
          {total.toLocaleString()}
        </text>
        <text x={cx} y={cy + 16} textAnchor="middle" fontSize="8" fill="var(--chart-tick)" letterSpacing="1">
          TOTAL
        </text>
      </svg>
      <div className={styles.legend}>
        {segments.map((segment) => (
          <div key={segment.label} className={styles.legendRow}>
            <span className={styles.legendDot} style={{ backgroundColor: segment.color, color: segment.color }} />
            <span className={styles.legendLabel}>{segment.label}</span>
            <b className={styles.legendValue}>{segment.value.toLocaleString()}</b>
            <span className={styles.legendPct}>{Math.round(segment.fraction * 100)}%</span>
          </div>
        ))}
        <div className={styles.legendTop}>
          <span>最大占比</span>
          <b>{max.label}</b>
          <span className={styles.legendPct}>{maxPct}%</span>
        </div>
      </div>
    </div>
  );
}

function Panel({
  title,
  kicker,
  icon,
  accent,
  meta,
  section,
  children,
}: {
  title: string;
  kicker: string;
  icon: PanelIconName;
  accent: string;
  meta?: string;
  section?: string;
  children: ReactNode;
}) {
  return (
    <section
      className={styles.panel}
      style={{ "--panel-accent": accent } as CSSProperties}
      data-board-section={section}
    >
      <header className={styles.panelHead}>
        <span className={styles.panelIcon}>
          <PanelIcon name={icon} />
        </span>
        <div className={styles.panelTitleWrap}>
          <h2 className={styles.panelTitle}>{title}</h2>
          <div className={styles.panelKicker}>{kicker}</div>
        </div>
        {meta && <span className={styles.panelMeta}>{meta}</span>}
      </header>
      <div className={styles.panelBody}>{children}</div>
    </section>
  );
}

function RiskList({ items, overstock = false }: { items: RiskItem[]; overstock?: boolean }) {
  const label = overstock ? "积压预警" : "断货预警";
  const caption = overstock ? "库存水位高于健康区间" : "可售周期进入紧急区间";

  return (
    <div className={styles.riskBody}>
      <div className={`${styles.riskSummary} ${overstock ? styles.overstock : ""}`}>
        <strong className={styles.riskSummaryValue}>{items.length}</strong>
        <span className={styles.riskSummaryCopy}>
          <b>{label}</b>
          {caption}
        </span>
      </div>
      {items.length === 0 ? (
        <div className={styles.empty}>暂无风险信号</div>
      ) : (
        <ul className={styles.riskList}>
          {items.slice(0, 7).map((item, index) => (
            <li key={`${item.asin}-${index}`} className={styles.riskRow}>
              <span className={styles.riskRank}>{String(index + 1).padStart(2, "0")}</span>
              <div className={styles.riskMain}>
                <div className={styles.riskIdentity}>
                  <span className={styles.riskAsin}>{item.asin}</span>
                  {item.product_level && <span className={styles.riskLevel}>{item.product_level}</span>}
                </div>
                <p className={styles.riskReason} title={item.reason}>{item.reason}</p>
              </div>
              <span className={`${styles.riskDays} ${overstock ? styles.overstock : ""}`}>
                {item.inventory_days != null ? `${Math.round(item.inventory_days)}天` : "关注"}
              </span>
            </li>
          ))}
        </ul>
      )}
      <div className={styles.riskFooter}>按风险信号排序 · 显示 TOP {Math.min(items.length, 7)}</div>
    </div>
  );
}

function levelClass(level?: string) {
  if (level === "立即采购") return `${styles.levelPill} ${styles.immediate}`;
  if (level === "观察") return `${styles.levelPill} ${styles.observe}`;
  if (level === "暂停") return `${styles.levelPill} ${styles.pause}`;
  return styles.levelPill;
}

async function fetchOverviewAll(planId: number | null, pageSize = 1000) {
  const fetchPage = async (skip: number) => {
    const params = new URLSearchParams({
      limit: String(pageSize),
      skip: String(skip),
    });
    if (planId != null) params.set("plan_id", String(planId));
    const response = await fetch(`/api/v1/calculation/results/overview?${params.toString()}`);
    return response.json();
  };

  const first = await fetchPage(0);
  if (!Array.isArray(first?.items)) return null;

  const items = [...first.items];
  const total = Number(first.total) || items.length;
  for (let skip = items.length; skip < total; skip += pageSize) {
    const page = await fetchPage(skip);
    if (!Array.isArray(page?.items) || page.items.length === 0) break;
    items.push(...page.items);
  }
  return { ...first, items, total };
}

export default function BoardPage() {
  const [kpis, setKpis] = useState<Kpi[]>([]);
  const [scoreBuckets, setScoreBuckets] = useState<ChartDatum[]>([]);
  const [levelDist, setLevelDist] = useState<ChartDatum[]>([]);
  const [stockout, setStockout] = useState<RiskItem[]>([]);
  const [overstock, setOverstock] = useState<RiskItem[]>([]);
  const [lifecycle, setLifecycle] = useState<ChartDatum[]>([]);
  const [levels, setLevels] = useState<ChartDatum[]>([]);
  const [alerts, setAlerts] = useState<AlertItem[]>([]);
  const [advanceAdd, setAdvanceAdd] = useState<NonNullable<DailyReport["advance_add_summary"]> | null>(null);
  const [advanceItems, setAdvanceItems] = useState<OldProductAdvanceAddResult[]>([]);
  const [now, setNow] = useState<Date | null>(null);
  const [updatedAt, setUpdatedAt] = useState("");
  const [plans, setPlans] = useState<AnalysisPlan[]>([]);
  const [selectedPlanId, setSelectedPlanId] = useState<number | null>(null);
  const [planMenuOpen, setPlanMenuOpen] = useState(false);
  const planSwitcherRef = useRef<HTMLDivElement | null>(null);
  const loadSequence = useRef(0);

  const load = useCallback((planId: number | null) => {
    const sequence = ++loadSequence.current;
    const planQuery = planId != null ? `&plan_id=${encodeURIComponent(String(planId))}` : "";
    Promise.all([
      fetch(`/api/v1/calculation/daily-report/summary${planQuery}`).then((response) => response.json()).catch(() => null),
      fetch(`/api/v1/calculation/risks${planQuery ? `?${planQuery.slice(1)}` : ""}`).then((response) => response.json()).catch(() => null),
      fetch(`/api/v1/products/stats/lifecycle${planQuery ? `?${planQuery.slice(1)}` : ""}`).then((response) => response.json()).catch(() => null),
      fetchOverviewAll(planId).catch(() => null),
    ]).then(([report, risks, life, overview]) => {
      if (sequence !== loadSequence.current) return;
      if (report) {
        setKpis([
          { label: "总 ASIN", value: report.total_asins ?? "-", color: "#5ca8ff", hint: "商品总数" },
          { label: "立即采购", value: report.immediate_count ?? 0, color: "#ff6f7d", hint: "需尽快下单" },
          { label: "观察", value: report.observe_count ?? 0, color: "#ffbc5b", hint: "持续关注" },
          { label: "暂停", value: report.pause_count ?? 0, color: "#47d6b2", hint: "暂缓采购" },
          { label: "断货风险", value: report.stockout_count ?? 0, color: "#ff9955", hint: "库存告急" },
          { label: "库存积压", value: report.overstock_count ?? 0, color: "#a98bff", hint: "超过警戒" },
        ]);
        setAlerts(report.top_alerts ?? []);
        setAdvanceAdd(report.advance_add_summary ?? null);
        setAdvanceItems((report.advance_add_items ?? []) as OldProductAdvanceAddResult[]);
        setLevelDist([
          { label: "立即采购", value: report.immediate_count ?? 0 },
          { label: "观察", value: report.observe_count ?? 0 },
          { label: "暂停", value: report.pause_count ?? 0 },
          { label: "未触发", value: report.not_triggered_count ?? 0 },
          { label: "终止", value: report.terminate_count ?? 0 },
        ]);
      }
      if (risks) {
        setStockout(risks.stockout ?? []);
        setOverstock(risks.overstock ?? []);
      }
      if (life) {
        setLifecycle((life.by_life_cycle ?? []).map((item: Record<string, unknown>) => ({
          label: String(item.label ?? "-"),
          value: Number(item.count ?? item.value ?? 0),
        })));
        setLevels((life.by_product_level ?? []).map((item: Record<string, unknown>) => ({
          label: String(item.label ?? "-"),
          value: Number(item.count ?? item.value ?? 0),
        })));
      }
      if (overview?.items) {
        const buckets = Array.from({ length: 10 }, () => 0);
        (overview.items as Array<Record<string, unknown>>).forEach((item) => {
          const score = Number(item.purchase_score);
          if (Number.isFinite(score)) {
            const index = Math.max(0, Math.min(Math.floor(score / 10), 9));
            buckets[index] += 1;
          }
        });
        setScoreBuckets(buckets.map((value, index) => ({ label: `${index * 10}-${index * 10 + 9}`, value })));
      }
      setUpdatedAt(new Date().toLocaleTimeString("zh-CN", { hour12: false }));
    });
  }, []);

  useEffect(() => {
    document.body.classList.add("board-mode");
    setNow(new Date());
    const clock = window.setInterval(() => setNow(new Date()), 1000);
    return () => {
      document.body.classList.remove("board-mode");
      window.clearInterval(clock);
    };
  }, []);

  useEffect(() => {
    const requested = Number(new URLSearchParams(window.location.search).get("plan_id"));
    if (Number.isFinite(requested) && requested > 0) setSelectedPlanId(requested);
    fetch("/api/v1/plans")
      .then((response) => response.json())
      .then((payload) => setPlans(Array.isArray(payload?.items) ? payload.items : []))
      .catch(() => setPlans([]));
  }, []);

  useEffect(() => {
    load(selectedPlanId);
    const refresh = window.setInterval(() => load(selectedPlanId), 60000);
    return () => window.clearInterval(refresh);
  }, [load, selectedPlanId]);

  useEffect(() => {
    if (!planMenuOpen) return;
    const onPointerDown = (event: PointerEvent) => {
      if (event.target instanceof Node && !planSwitcherRef.current?.contains(event.target)) {
        setPlanMenuOpen(false);
      }
    };
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") setPlanMenuOpen(false);
    };
    document.addEventListener("pointerdown", onPointerDown);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("pointerdown", onPointerDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [planMenuOpen]);

  const choosePlan = (planId: number | null) => {
    setSelectedPlanId(planId);
    setPlanMenuOpen(false);
    const url = new URL(window.location.href);
    if (planId == null) url.searchParams.delete("plan_id");
    else url.searchParams.set("plan_id", String(planId));
    window.history.replaceState(null, "", `${url.pathname}${url.search}${url.hash}`);
  };

  const timeText = now
    ? `${String(now.getHours()).padStart(2, "0")}:${String(now.getMinutes()).padStart(2, "0")}:${String(now.getSeconds()).padStart(2, "0")}`
    : "--:--:--";
  const dateText = now
    ? `${now.toLocaleDateString("zh-CN", { year: "numeric", month: "2-digit", day: "2-digit" }).replace(/\//g, ".")} ${now.toLocaleDateString("zh-CN", { weekday: "short" })}`
    : "----.--.--";
  const displayKpis = kpis.length > 0 ? kpis : FALLBACK_KPIS;
  const maxKpiValue = Math.max(...displayKpis.map((item) => Number(item.value) || 0), 1);
  const selectedPlan = plans.find((plan) => plan.id === selectedPlanId) || null;

  return (
    <div
      className={styles.shell}
      data-report-board="auto-replenishment"
      data-board-ready={kpis.length === 6 ? "true" : "false"}
    >
      <header className={styles.header}>
        <div className={styles.headerCopy}>
          <div className={styles.eyebrow}>
            <span className={styles.liveTag}>
              <i className={styles.liveDot} />
              LIVE
            </span>
            <span>AUTO REPLENISHMENT INTELLIGENCE</span>
            <div ref={planSwitcherRef} className={styles.planSwitcher}>
              <button
                type="button"
                className={`${styles.planSwitchButton}${selectedPlan ? ` ${styles.hasPlan}` : ""}`}
                aria-haspopup="listbox"
                aria-expanded={planMenuOpen}
                onClick={() => setPlanMenuOpen((open) => !open)}
              >
                <span>切换方案</span>
                {selectedPlan && <b title={selectedPlan.name}>{selectedPlan.name}</b>}
                <svg viewBox="0 0 12 12" aria-hidden="true">
                  <path d="m2.5 4.5 3.5 3 3.5-3" />
                </svg>
              </button>
              {planMenuOpen && (
                <div className={styles.planMenu} role="listbox" aria-label="数据大屏方案范围">
                  <button
                    type="button"
                    role="option"
                    aria-selected={selectedPlanId == null}
                    className={selectedPlanId == null ? styles.planOptionActive : ""}
                    onClick={() => choosePlan(null)}
                  >
                    <span>
                      <strong>全部 ASIN</strong>
                      <small>默认，按有效计算结果统计</small>
                    </span>
                    {selectedPlanId == null && <i>✓</i>}
                  </button>
                  {plans.map((plan) => (
                    <button
                      key={plan.id}
                      type="button"
                      role="option"
                      aria-selected={selectedPlanId === plan.id}
                      className={selectedPlanId === plan.id ? styles.planOptionActive : ""}
                      onClick={() => choosePlan(plan.id)}
                    >
                      <span>
                        <strong>{plan.name}</strong>
                        <small>{plan.asin_count} 个 ASIN</small>
                      </span>
                      {selectedPlanId === plan.id && <i>✓</i>}
                    </button>
                  ))}
                  {plans.length === 0 && <p className={styles.planMenuEmpty}>暂无可选方案</p>}
                </div>
              )}
            </div>
          </div>
          <h1 className={styles.title}>自动补货决策 <span>·</span> 数据大屏</h1>
          <p className={styles.subtitle}>聚合商品库存、采购评分与风险信号，为今日补货动作提供清晰依据</p>
          <div style={{ marginTop: "0.55rem" }}><InventoryFreshnessBadge compact /></div>
        </div>
        <div className={styles.clockPanel}>
          <div className={styles.clockBlock}>
            <small>LOCAL TIME</small>
            <strong>{timeText}</strong>
          </div>
          <span className={styles.clockDivider} />
          <div className={styles.dateBlock}>
            <b>{dateText}</b>
            <span>更新于 {updatedAt || "同步中"} · 60S 自动刷新</span>
          </div>
        </div>
      </header>

      <div className={styles.kpiGrid}>
        {displayKpis.map((item) => {
          const numericValue = Number(item.value);
          const progress = item.label === "总 ASIN"
            ? 100
            : Number.isFinite(numericValue)
              ? Math.max(4, Math.min((numericValue / maxKpiValue) * 100, 100))
              : 0;
          return (
            <article
              key={item.label}
              className={styles.kpiCard}
              style={{ "--accent": item.color } as CSSProperties}
              data-board-kpi={item.label}
              data-kpi-value={String(item.value)}
            >
              <div className={styles.kpiHead}>
                <span>{item.label}</span>
                <i className={styles.kpiSignal} />
              </div>
              <div className={styles.kpiValue}>{item.value}</div>
              <div className={styles.kpiFoot}>
                <span>{item.hint}</span>
                <span className={styles.kpiTrack}><i style={{ width: `${progress}%` }} /></span>
              </div>
            </article>
          );
        })}
      </div>

      <div className={styles.chartGrid}>
        <Panel title="评分分布" kicker="PURCHASE SCORE" icon="score" accent="#5ca8ff" meta={`${scoreBuckets.reduce((sum, item) => sum + item.value, 0).toLocaleString()} 个样本`}>
          <div className={styles.chartFrame}>
            <BarChart data={scoreBuckets} color="#5ca8ff" />
          </div>
        </Panel>
        <Panel title="采购等级分布" kicker="DECISION MIX" icon="levels" accent="#47d6b2" meta="实时结构">
          <div className={styles.chartFrame}>
            <DonutChart data={levelDist} />
          </div>
        </Panel>
        <Panel title="生命周期分布" kicker="PRODUCT LIFECYCLE" icon="lifecycle" accent="#a98bff" meta="全量商品">
          <div className={styles.chartFrame}>
            <BarChart data={lifecycle} color="#a98bff" />
          </div>
        </Panel>
      </div>

      <div className={styles.riskGrid}>
        <Panel title="断货风险 TOP" kicker="STOCKOUT SIGNAL" icon="stockout" accent="#ff6b7a" meta="紧急">
          <RiskList items={stockout} />
        </Panel>
        <Panel title="库存积压 TOP" kicker="OVERSTOCK SIGNAL" icon="overstock" accent="#ffbc5b" meta="关注">
          <RiskList items={overstock} overstock />
        </Panel>
        <Panel title="产品等级分布" kicker="PRODUCT TIER" icon="product" accent="#4ed1e8" meta="S 至 D">
          <div className={styles.chartFrame}>
            <BarChart data={levels} color="#4ed1e8" />
          </div>
        </Panel>
      </div>

      {(advanceAdd?.total ?? 0) > 0 && (
        <Panel
          title="老品提前加订"
          kicker="SEASONAL ADVANCE ORDER"
          icon="alert"
          accent="#47d6b2"
          meta={`建议采购 ${advanceAdd?.purchase ?? 0} · 观察 ${advanceAdd?.observe ?? 0} · 待核实 ${advanceAdd?.data_missing ?? 0}`}
          section="advance-add"
        >
          <div className={styles.tableScroller}>
            <table className={styles.alertTable}>
              <thead>
                <tr>
                  <th>分类</th>
                  <th>ASIN</th>
                  <th>产品</th>
                  <th>开售日期</th>
                  <th>距开售</th>
                  <th style={{ textAlign: "right" }}>上一个周期利润率</th>
                  <th style={{ textAlign: "right" }}>建议量</th>
                </tr>
              </thead>
              <tbody>
                {advanceItems.slice(0, 12).map((item) => (
                  <tr key={item.id}>
                    <td><span className={styles.alertType}>{item.decision.label}</span></td>
                    <td className={styles.asinCell}>{item.asin}</td>
                    <td className={styles.productCell}>
                      <div className={styles.productName} title={item.product_name || "-"}>
                        {item.product_name || "-"}
                      </div>
                      <div className={styles.productReason}>
                        {item.decision.key === "data_missing" && item.data_issues[0]
                          ? item.data_issues[0]
                          : item.festival_name || "节日老品"}
                      </div>
                    </td>
                    <td>{item.listing_date || "-"}</td>
                    <td>{item.days_until_listing} 天</td>
                    <td className={styles.scoreCell}>
                      {item.history.profit_rate == null
                        ? "-"
                        : `${(item.history.profit_rate * 100).toFixed(1)}%`}
                    </td>
                    <td className={styles.qtyCell}>
                      {item.quantity.final_add_qty?.toLocaleString() ?? "-"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Panel>
      )}

        <Panel
          title="每日重点提醒 TOP"
          kicker="ACTION REQUIRED"
          icon="alert"
          accent="#ff9955"
          meta={`${alerts.length} 条提醒`}
          section="alerts"
        >
        {alerts.length === 0 ? (
          <div className={styles.alertEmpty}>今日暂无重点提醒</div>
        ) : (
          <div className={styles.tableScroller}>
            <table className={styles.alertTable}>
              <thead>
                <tr>
                  <th className={styles.rankCell}>#</th>
                  <th>ASIN</th>
                  <th>产品 / 提醒原因</th>
                  <th>提醒</th>
                  <th>级别</th>
                  <th style={{ textAlign: "right" }}>决策评分</th>
                  <th style={{ textAlign: "right" }}>建议量</th>
                </tr>
              </thead>
              <tbody>
                {alerts.slice(0, 12).map((alert, index) => {
                  const score = Number(alert.purchase_score);
                  const scoreWidth = Number.isFinite(score) ? Math.max(0, Math.min(score, 100)) : 0;
                  return (
                    <tr key={`${alert.asin}-${index}`}>
                      <td className={styles.rankCell}>{String(index + 1).padStart(2, "0")}</td>
                      <td className={styles.asinCell}>{alert.asin}</td>
                      <td className={styles.productCell}>
                        <div className={styles.productName} title={alert.product_name || "-"}>{alert.product_name || "-"}</div>
                        <div className={styles.productReason}>
                          {alert.alert_reason || (alert.inventory_days != null ? `当前可售 ${Math.round(alert.inventory_days)} 天` : "等待补货判断")}
                        </div>
                      </td>
                      <td><span className={styles.alertType}>{alert.alert_type || "-"}</span></td>
                      <td><span className={levelClass(alert.purchase_level)}>{alert.purchase_level || "-"}</span></td>
                      <td className={styles.scoreCell}>
                        <div className={styles.scoreTop}>
                          <b>{Number.isFinite(score) ? score.toFixed(1) : "-"}</b>
                          <span className={styles.scoreTrack}><i style={{ width: `${scoreWidth}%` }} /></span>
                        </div>
                      </td>
                      <td className={styles.qtyCell}>{alert.suggested_qty?.toLocaleString() ?? "-"}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </Panel>
    </div>
  );
}
