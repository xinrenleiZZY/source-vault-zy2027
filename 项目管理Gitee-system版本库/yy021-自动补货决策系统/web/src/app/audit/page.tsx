"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import DateRangeFilter, {
  type DateRangePreset,
  type DateRangeValue,
} from "@/components/DateRangeFilter";
import AuditSummaryView from "@/components/AuditSummaryView";
import {
  api,
  type AuditOperationItem,
  type AuditSummary,
  type AuditVisitorIpItem,
  type AuditVisitorItem,
  type XiaohuiUsageItem,
} from "@/lib/api";
import { useAuth } from "@/lib/auth";
import styles from "./audit.module.css";

type TabKey = "visitors" | "operations" | "xiaohui" | "summary";
type IconName =
  | "globe"
  | "shield"
  | "bot"
  | "chart"
  | "refresh"
  | "search"
  | "download";

interface FiltersState {
  range: DateRangeValue;
  q: string;
  result: string;
  source: string;
  category: string;
  tool: string;
  replenishment: string;
  eventType: string;
  appCode: string;
  channel: string;
  moduleCode: string;
  maskIp: boolean;
}

const PAGE_SIZE_OPTIONS = [10, 15, 20, 50] as const;
const DEFAULT_PAGE_SIZE = 20;
const MAX_RANGE_DAYS = 180;

const TABS: Array<{ key: TabKey; label: string; icon: IconName }> = [
  { key: "visitors", label: "访客审计", icon: "globe" },
  { key: "operations", label: "操作审计", icon: "shield" },
  { key: "xiaohui", label: "小汇机器人审计", icon: "bot" },
  { key: "summary", label: "数据汇总", icon: "chart" },
];

const VIEW_CONFIG: Record<
  TabKey,
  {
    title: string;
    subtitle: string;
    tableTitle: string;
    searchPlaceholder: string;
    emptyText: string;
    icon: IconName;
  }
> = {
  visitors: {
    title: "访客访问明细",
    subtitle: "查看登录、页面访问和接口调用记录；高频轮询按分钟聚合，不保存业务正文。",
    tableTitle: "访客审计",
    searchPlaceholder: "搜索用户、显示名、客户端 IP、访问路径或 User-Agent",
    emptyText: "当前筛选条件下暂无访客记录",
    icon: "globe",
  },
  operations: {
    title: "操作审计明细",
    subtitle: "查看谁在本系统触发了分析、任务、同步和配置操作，并跟踪异步任务最终结果。",
    tableTitle: "操作审计",
    searchPlaceholder: "搜索操作人、操作说明、模块、动作或资源",
    emptyText: "当前筛选条件下暂无操作记录",
    icon: "shield",
  },
  xiaohui: {
    title: "小汇 Bot 调用明细",
    subtitle: "查看网页、飞书私聊和群聊的小汇请求；数据由主系统提供，不展示问题与回答正文。",
    tableTitle: "小汇 Bot 调用审计",
    searchPlaceholder: "搜索人员、门户用户名、身份标识或机器人名称",
    emptyText: "当前筛选条件下暂无小汇调用记录",
    icon: "bot",
  },
  summary: {
    title: "审计数据汇总",
    subtitle: "按所选时间范围汇总访客访问、业务操作、机器人使用人员和整体人员活跃情况。",
    tableTitle: "数据汇总",
    searchPlaceholder: "",
    emptyText: "所选区间暂无汇总数据",
    icon: "chart",
  },
};

const AUDIT_PRESETS: DateRangePreset[] = [
  { label: "今日", start: 0, end: 0 },
  { label: "昨日", start: -1, end: -1 },
  { label: "最近7天", start: -6, end: 0 },
  { label: "最近30天", start: -29, end: 0 },
  { label: "最近90天", start: -89, end: 0 },
  { label: "最近180天", start: -179, end: 0 },
];

const EVENT_OPTIONS = [
  { value: "", label: "全部类型" },
  { value: "page_view", label: "页面访问" },
  { value: "api_call", label: "接口访问" },
  { value: "login", label: "登录" },
  { value: "logout", label: "退出" },
];

const VISITOR_APP_OPTIONS = [
  { value: "", label: "全部应用" },
  { value: "api", label: "系统接口" },
  { value: "calculation", label: "计算结果" },
  { value: "calculation_detail", label: "计算结果详情" },
  { value: "products", label: "产品列表" },
  { value: "product_detail", label: "产品详情" },
  { value: "plans", label: "方案大厅" },
  { value: "plan_detail", label: "方案详情" },
  { value: "task_hall", label: "任务大厅" },
  { value: "sync_logs", label: "同步日志" },
  { value: "advance_add", label: "老品提前加订" },
  { value: "advance_add_manage", label: "提前加订管理" },
  { value: "product_costs", label: "产品成本管理" },
  { value: "board", label: "数据大屏" },
  { value: "dashboard", label: "仪表盘" },
  { value: "audit", label: "审计日志" },
  { value: "system", label: "认证/系统" },
];

const OPERATION_MODULE_OPTIONS = [
  { value: "", label: "全部模块" },
  { value: "calculation", label: "分析计算" },
  { value: "task_hall", label: "任务大厅" },
  { value: "plans", label: "方案大厅" },
  { value: "sync", label: "同步中心" },
  { value: "products", label: "产品管理" },
  { value: "product_costs", label: "产品成本" },
  { value: "advance_add", label: "老品提前加订" },
  { value: "report", label: "采购日报" },
  { value: "festival", label: "节日日历" },
  { value: "export", label: "导出中心" },
  { value: "ai", label: "AI 评估" },
  { value: "operators", label: "运营人员" },
  { value: "config", label: "参数设置" },
  { value: "permissions", label: "权限管理" },
  { value: "audit", label: "审计日志" },
];

const XIAOHUI_CATEGORY_OPTIONS = [
  { value: "profit", label: "profit · 利润与经营" },
  { value: "sales", label: "sales · 销量与趋势" },
  { value: "inventory", label: "inventory · 库存与补货" },
  { value: "ads", label: "ads · 广告与 ACOS" },
  { value: "product", label: "product · 产品与标签" },
  { value: "logistics", label: "logistics · 物流与采购" },
];

const RESULT_STYLE: Record<string, { label: string; bg: string; color: string }> = {
  success: { label: "成功", bg: "#dcfce7", color: "#166534" },
  submitted: { label: "已提交", bg: "#dbeafe", color: "#1d4ed8" },
  failed: { label: "失败", bg: "#fee2e2", color: "#b91c1c" },
  denied: { label: "无权限", bg: "#ffedd5", color: "#9a3412" },
  cancelled: { label: "已取消", bg: "#f1f5f9", color: "#64748b" },
  interrupted: { label: "已中断", bg: "#ffedd5", color: "#9a3412" },
};

const EVENT_LABELS: Record<string, string> = {
  login: "登录",
  logout: "退出",
  page_view: "页面访问",
  api_call: "接口访问",
};

function fmtDate(date: Date): string {
  const year = date.getFullYear();
  const month = String(date.getMonth() + 1).padStart(2, "0");
  const day = String(date.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

function shiftToday(days: number): Date {
  const date = new Date();
  date.setDate(date.getDate() + days);
  return date;
}

function defaultRange(): DateRangeValue {
  return { min: fmtDate(shiftToday(-29)), max: fmtDate(shiftToday(0)) };
}

function createFilters(range: DateRangeValue = defaultRange()): FiltersState {
  return {
    range: { ...range },
    q: "",
    result: "",
    source: "",
    category: "",
    tool: "",
    replenishment: "",
    eventType: "",
    appCode: "",
    channel: "",
    moduleCode: "",
    maskIp: false,
  };
}

function cloneFilters(filters: FiltersState): FiltersState {
  return { ...filters, range: { ...filters.range } };
}

function utcDay(value: string): number | null {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(value);
  if (!match) return null;
  return Date.UTC(Number(match[1]), Number(match[2]) - 1, Number(match[3]));
}

function inclusiveDays(range: DateRangeValue): number | null {
  if (!range.min || !range.max) return null;
  const start = utcDay(range.min);
  const end = utcDay(range.max);
  if (start == null || end == null) return null;
  return Math.round((end - start) / 86_400_000) + 1;
}

function validateRange(range: DateRangeValue, tab: TabKey): string | null {
  if (!range.min || !range.max) return "请选择完整的开始日期和结束日期";
  if (range.min > range.max) return "开始日期不能晚于结束日期";
  const span = inclusiveDays(range);
  if (span == null || span <= 0) return "日期范围格式不正确";
  if (span > MAX_RANGE_DAYS) return `时间范围最多选择 ${MAX_RANGE_DAYS} 天`;
  if (tab === "xiaohui") {
    const earliest = fmtDate(shiftToday(-(MAX_RANGE_DAYS - 1)));
    if (range.min < earliest) {
      return `小汇调用审计仅支持查询最近 ${MAX_RANGE_DAYS} 天`;
    }
  }
  return null;
}

function fmtTime(value: string | null | undefined): string {
  if (!value) return "-";
  const hasZone = /(?:Z|[+-]\d{2}:\d{2})$/i.test(value);
  const date = new Date(hasZone ? value : `${value.replace(" ", "T")}+08:00`);
  if (Number.isNaN(date.getTime())) return value.replace("T", " ").slice(0, 19);
  const parts = Object.fromEntries(
    new Intl.DateTimeFormat("zh-CN", {
      timeZone: "Asia/Shanghai",
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit",
      hour12: false,
    }).formatToParts(date)
      .filter((part) => part.type !== "literal")
      .map((part) => [part.type, part.value]),
  );
  return `${parts.year}-${parts.month}-${parts.day} ${parts.hour}:${parts.minute}:${parts.second}`;
}

function Icon({
  name,
  size = 16,
  className,
}: {
  name: IconName;
  size?: number;
  className?: string;
}) {
  const common = {
    width: size,
    height: size,
    viewBox: "0 0 24 24",
    fill: "none",
    stroke: "currentColor",
    strokeWidth: 1.8,
    strokeLinecap: "round" as const,
    strokeLinejoin: "round" as const,
    className,
    "aria-hidden": true,
  };
  if (name === "globe") {
    return (
      <svg {...common}>
        <circle cx="12" cy="12" r="9" />
        <path d="M3 12h18M12 3c2.6 2.5 4 5.5 4 9s-1.4 6.5-4 9c-2.6-2.5-4-5.5-4-9s1.4-6.5 4-9z" />
      </svg>
    );
  }
  if (name === "shield") {
    return (
      <svg {...common}>
        <path d="M12 3l7 3v5c0 4.5-2.9 8.5-7 10-4.1-1.5-7-5.5-7-10V6l7-3z" />
        <path d="M9 12l2 2 4-4" />
      </svg>
    );
  }
  if (name === "bot") {
    return (
      <svg {...common}>
        <rect x="4" y="7" width="16" height="12" rx="3" />
        <path d="M12 7V4M8.5 12h.01M15.5 12h.01M8 16h8" />
        <circle cx="12" cy="3.5" r="0.7" fill="currentColor" stroke="none" />
      </svg>
    );
  }
  if (name === "chart") {
    return (
      <svg {...common}>
        <path d="M4 20h16M6 16v-5M11 16V7M16 16v-8M21 16V4" />
        <path d="M4 11l5-3 4 2 5-5" />
      </svg>
    );
  }
  if (name === "refresh") {
    return (
      <svg {...common}>
        <path d="M20 7v5h-5" />
        <path d="M18.3 16a8 8 0 1 1 .7-8" />
      </svg>
    );
  }
  if (name === "search") {
    return (
      <svg {...common}>
        <circle cx="11" cy="11" r="6.5" />
        <path d="M16 16l4 4" />
      </svg>
    );
  }
  return (
    <svg {...common}>
      <path d="M12 3v12M7.5 10.5L12 15l4.5-4.5M4 20h16" />
    </svg>
  );
}

function ResultPill({ value }: { value: string | null | undefined }) {
  const style = RESULT_STYLE[value || ""] || {
    label: value || "-",
    bg: "#f1f5f9",
    color: "#475569",
  };
  return (
    <span
      className={styles.resultPill}
      style={{ backgroundColor: style.bg, color: style.color }}
    >
      {style.label}
    </span>
  );
}

export default function AuditPage() {
  const { can } = useAuth();
  const [tab, setTab] = useState<TabKey>("visitors");
  const [visitorView, setVisitorView] = useState<"detail" | "dedup">("detail");
  const [draft, setDraft] = useState<FiltersState>(() => createFilters());
  const [applied, setApplied] = useState<FiltersState>(() => createFilters());
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(DEFAULT_PAGE_SIZE);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [total, setTotal] = useState(0);
  const [totalPages, setTotalPages] = useState(1);
  const [visitors, setVisitors] = useState<AuditVisitorItem[]>([]);
  const [visitorIps, setVisitorIps] = useState<AuditVisitorIpItem[]>([]);
  const [visitorTotalVisits, setVisitorTotalVisits] = useState(0);
  const [operations, setOperations] = useState<AuditOperationItem[]>([]);
  const [xiaohui, setXiaohui] = useState<XiaohuiUsageItem[]>([]);
  const [summary, setSummary] = useState<AuditSummary | null>(null);
  const [expanded, setExpanded] = useState<number | string | null>(null);
  const requestSequence = useRef(0);

  const load = useCallback(async () => {
    const sequence = ++requestSequence.current;
    setLoading(true);
    setError(null);
    try {
      if (tab === "summary") {
        const data = await api.audit.summary({
          start_date: applied.range.min,
          end_date: applied.range.max,
        });
        if (sequence !== requestSequence.current) return;
        setSummary(data);
      } else if (tab === "visitors" && visitorView === "dedup") {
        const data = await api.audit.visitorIps({
          start_date: applied.range.min,
          end_date: applied.range.max,
          q: applied.q || undefined,
          result: applied.result || undefined,
          event_type: applied.eventType || undefined,
          app_code: applied.appCode || undefined,
          channel: applied.channel || undefined,
          page,
          page_size: pageSize,
        });
        if (sequence !== requestSequence.current) return;
        setVisitorIps(data.items);
        setVisitorTotalVisits(data.total_visits);
        setTotal(data.total);
        setTotalPages(data.total_pages);
      } else if (tab === "visitors") {
        const data = await api.audit.visitors({
          start_date: applied.range.min,
          end_date: applied.range.max,
          q: applied.q || undefined,
          result: applied.result || undefined,
          event_type: applied.eventType || undefined,
          app_code: applied.appCode || undefined,
          channel: applied.channel || undefined,
          mask_ip: applied.maskIp,
          page,
          page_size: pageSize,
        });
        if (sequence !== requestSequence.current) return;
        setVisitors(data.items);
        setTotal(data.total);
        setTotalPages(data.total_pages);
      } else if (tab === "operations") {
        const data = await api.audit.operations({
          start_date: applied.range.min,
          end_date: applied.range.max,
          q: applied.q || undefined,
          result: applied.result || undefined,
          module_code: applied.moduleCode || undefined,
          channel: applied.channel || undefined,
          page,
          page_size: pageSize,
        });
        if (sequence !== requestSequence.current) return;
        setOperations(data.items);
        setTotal(data.total);
        setTotalPages(data.total_pages);
      } else {
        const data = await api.audit.xiaohuiUsage({
          start_date: applied.range.min,
          end_date: applied.range.max,
          q: applied.q || undefined,
          source: applied.source || undefined,
          category: applied.category || undefined,
          status: applied.result || undefined,
          tool: applied.tool || undefined,
          replenishment:
            applied.replenishment === ""
              ? undefined
              : applied.replenishment === "true",
          page,
          page_size: pageSize,
        });
        if (sequence !== requestSequence.current) return;
        setXiaohui(data.items);
        setTotal(data.total);
        setTotalPages(data.total_pages);
      }
    } catch (reason) {
      if (sequence !== requestSequence.current) return;
      setError(reason instanceof Error ? reason.message : "审计数据加载失败");
    } finally {
      if (sequence === requestSequence.current) setLoading(false);
    }
  }, [applied, page, pageSize, tab, visitorView]);

  useEffect(() => {
    void load();
  }, [load]);

  const rangePending =
    draft.range.min !== applied.range.min ||
    draft.range.max !== applied.range.max;
  const pending = useMemo(
    () => JSON.stringify(draft) !== JSON.stringify(applied),
    [applied, draft],
  );

  function setDraftField<K extends keyof FiltersState>(
    key: K,
    value: FiltersState[K],
  ) {
    setError(null);
    setDraft((previous) => ({ ...previous, [key]: value }));
  }

  const toggleMaskIp = (checked: boolean) => {
    setError(null);
    setDraft((previous) => ({ ...previous, maskIp: checked }));
    setApplied((previous) => ({ ...previous, maskIp: checked }));
    setPage(1);
  };

  const changeVisitorView = (next: "detail" | "dedup") => {
    if (next === visitorView) return;
    if (next === "dedup") {
      setDraft((previous) => ({ ...previous, maskIp: false }));
      setApplied((previous) => ({ ...previous, maskIp: false }));
    }
    setVisitorView(next);
    setPage(1);
    setExpanded(null);
    setError(null);
  };

  const applyFilters = () => {
    const rangeError = validateRange(draft.range, tab);
    if (rangeError) {
      setError(rangeError);
      return;
    }
    setError(null);
    setPage(1);
    setApplied(cloneFilters(draft));
  };

  const changeTab = (next: TabKey) => {
    if (next === tab) return;
    const range =
      next === "xiaohui" && validateRange(draft.range, "xiaohui")
        ? defaultRange()
        : { ...draft.range };
    const reset = createFilters(range);
    reset.maskIp = draft.maskIp;
    setTab(next);
    setDraft(reset);
    setApplied(cloneFilters(reset));
    setVisitorView("detail");
    setPage(1);
    setExpanded(null);
    setError(null);
  };

  const exportHref = useMemo(() => {
    if (tab === "xiaohui" || tab === "summary") return "";
    const params = new URLSearchParams({
      kind: tab === "operations" ? "operations" : "visitors",
    });
    if (applied.range.min) params.set("start_date", applied.range.min);
    if (applied.range.max) params.set("end_date", applied.range.max);
    if (applied.q.trim()) params.set("q", applied.q.trim());
    if (applied.result) params.set("result", applied.result);
    if (applied.channel) params.set("channel", applied.channel);
    if (tab === "visitors") {
      if (applied.eventType) params.set("event_type", applied.eventType);
      if (applied.appCode) params.set("app_code", applied.appCode);
      if (applied.maskIp) params.set("mask_ip", "true");
    } else if (applied.moduleCode) {
      params.set("module_code", applied.moduleCode);
    }
    return `/api/v1/audit/export?${params.toString()}`;
  }, [applied, tab]);

  const config = VIEW_CONFIG[tab];
  const currentCount =
    tab === "visitors"
      ? (visitorView === "dedup" ? visitorIps.length : visitors.length)
      : tab === "operations"
        ? operations.length
        : xiaohui.length;

  return (
    <div className={styles.page}>
      <div className={styles.tabsBar} role="tablist" aria-label="审计日志页签">
        {TABS.map((item) => {
          const active = tab === item.key;
          return (
            <button
              key={item.key}
              type="button"
              role="tab"
              aria-selected={active}
              onClick={() => changeTab(item.key)}
              className={`${styles.tab} ${active ? styles.tabActive : ""}`}
            >
              <span className={styles.tabIcon}>
                <Icon name={item.icon} size={15} />
              </span>
              {item.label}
            </button>
          );
        })}
      </div>

      <div className={styles.sectionHeader}>
        <div className={styles.headingWrap}>
          <span className={styles.headingIcon}>
            <Icon name={config.icon} size={17} />
          </span>
          <div>
            <h1 className={styles.heading}>{config.title}</h1>
            <p className={styles.subheading}>{config.subtitle}</p>
          </div>
        </div>
        <button
          type="button"
          onClick={() => void load()}
          disabled={loading}
          className={styles.refreshButton}
        >
          <Icon
            name="refresh"
            size={14}
            className={loading ? styles.spin : undefined}
          />
          <span>{loading ? "加载中" : "刷新"}</span>
        </button>
      </div>

      <section className={styles.panel} aria-label={`${config.title}筛选条件`}>
        <div className={styles.filterGrid}>
          <div className={styles.field}>
            <span className={styles.label}>时间范围</span>
            <DateRangeFilter
              value={draft.range}
              onChange={(range) => setDraftField("range", range)}
              onSearch={applyFilters}
              onCancel={() =>
                setDraft((previous) => ({
                  ...previous,
                  range: { ...applied.range },
                }))
              }
              pending={rangePending}
              presets={AUDIT_PRESETS}
              style={{
                width: "100%",
                height: "2.55rem",
                padding: "0 0.78rem",
                borderRadius: "0.66rem",
                background:
                  "color-mix(in srgb, var(--bg-tertiary) 62%, var(--bg-secondary))",
                color: "var(--text-primary)",
                fontSize: "0.81rem",
              }}
            />
          </div>

          {tab === "visitors" && visitorView === "detail" && (
            <>
              <label className={styles.field}>
                <span className={styles.label}>类型</span>
                <select
                  className={styles.control}
                  value={draft.eventType}
                  onChange={(event) => setDraftField("eventType", event.target.value)}
                >
                  {EVENT_OPTIONS.map((option) => (
                    <option key={option.value} value={option.value}>{option.label}</option>
                  ))}
                </select>
              </label>
              <label className={styles.field}>
                <span className={styles.label}>应用</span>
                <select
                  className={styles.control}
                  value={draft.appCode}
                  onChange={(event) => setDraftField("appCode", event.target.value)}
                >
                  {VISITOR_APP_OPTIONS.map((option) => (
                    <option key={option.value} value={option.value}>{option.label}</option>
                  ))}
                </select>
              </label>
              <label className={styles.field}>
                <span className={styles.label}>渠道</span>
                <select
                  className={styles.control}
                  value={draft.channel}
                  onChange={(event) => setDraftField("channel", event.target.value)}
                >
                  <option value="">全部渠道</option>
                  <option value="web">Web</option>
                  <option value="api">API</option>
                </select>
              </label>
              <label className={styles.field}>
                <span className={styles.label}>结果</span>
                <select
                  className={styles.control}
                  value={draft.result}
                  onChange={(event) => setDraftField("result", event.target.value)}
                >
                  <option value="">全部结果</option>
                  <option value="success">成功</option>
                  <option value="failed">失败</option>
                  <option value="denied">无权限</option>
                </select>
              </label>
              {visitorView === "detail" && (
                <label
                  className={styles.checkField}
                  title="勾选后访客明细和导出文件中不显示客户端 IP"
                >
                  <input
                    type="checkbox"
                    checked={draft.maskIp}
                    onChange={(event) => toggleMaskIp(event.target.checked)}
                    className={styles.checkbox}
                  />
                  <span>访客IP去除</span>
                </label>
              )}
            </>
          )}

          {tab === "operations" && (
            <>
              <label className={styles.field}>
                <span className={styles.label}>模块</span>
                <select
                  className={styles.control}
                  value={draft.moduleCode}
                  onChange={(event) => setDraftField("moduleCode", event.target.value)}
                >
                  {OPERATION_MODULE_OPTIONS.map((option) => (
                    <option key={option.value} value={option.value}>{option.label}</option>
                  ))}
                </select>
              </label>
              <label className={styles.field}>
                <span className={styles.label}>渠道</span>
                <select
                  className={styles.control}
                  value={draft.channel}
                  onChange={(event) => setDraftField("channel", event.target.value)}
                >
                  <option value="">全部渠道</option>
                  <option value="web">Web</option>
                  <option value="api">API</option>
                </select>
              </label>
              <label className={styles.field}>
                <span className={styles.label}>结果</span>
                <select
                  className={styles.control}
                  value={draft.result}
                  onChange={(event) => setDraftField("result", event.target.value)}
                >
                  <option value="">全部结果</option>
                  <option value="success">成功</option>
                  <option value="submitted">已提交</option>
                  <option value="failed">失败</option>
                  <option value="denied">无权限</option>
                  <option value="cancelled">已取消</option>
                  <option value="interrupted">已中断</option>
                </select>
              </label>
            </>
          )}

          {tab === "xiaohui" && (
            <>
              <label className={styles.field}>
                <span className={styles.label}>来源</span>
                <select
                  className={styles.control}
                  value={draft.source}
                  onChange={(event) => setDraftField("source", event.target.value)}
                >
                  <option value="">全部来源</option>
                  <option value="feishu">飞书</option>
                  <option value="web">Web</option>
                  <option value="api">API</option>
                </select>
              </label>
              <label className={styles.field}>
                <span className={styles.label}>业务分类</span>
                <input
                  className={styles.control}
                  value={draft.category}
                  onChange={(event) => setDraftField("category", event.target.value)}
                  placeholder="全部分类"
                  list="audit-xiaohui-category-list"
                />
                <datalist id="audit-xiaohui-category-list">
                  {XIAOHUI_CATEGORY_OPTIONS.map((option) => (
                    <option key={option.value} value={option.value}>{option.label}</option>
                  ))}
                </datalist>
              </label>
              <label className={styles.field}>
                <span className={styles.label}>补货侧</span>
                <select
                  className={styles.control}
                  value={draft.replenishment}
                  onChange={(event) => setDraftField("replenishment", event.target.value)}
                >
                  <option value="">不限</option>
                  <option value="true">仅补货系统</option>
                  <option value="false">非补货系统</option>
                </select>
              </label>
              <label className={styles.field}>
                <span className={styles.label}>状态</span>
                <select
                  className={styles.control}
                  value={draft.result}
                  onChange={(event) => setDraftField("result", event.target.value)}
                >
                  <option value="">全部状态</option>
                  <option value="success">成功</option>
                  <option value="failed">失败</option>
                  <option value="cancelled">已取消</option>
                </select>
              </label>
              <label className={styles.field}>
                <span className={styles.label}>工具 / 子接口</span>
                <input
                  className={styles.control}
                  value={draft.tool}
                  onChange={(event) => setDraftField("tool", event.target.value)}
                  placeholder="query_profit / calc_detail"
                />
              </label>
            </>
          )}
        </div>

        {tab === "summary" ? (
          <div className={styles.searchRow}>
            <div className={styles.summaryHint}>
              选择统计区间后点击查询。访客汇总不包含按分钟聚合的高频轮询；机器人数据由主系统提供。
            </div>
            <button type="button" className={styles.primaryButton} disabled={loading} onClick={applyFilters}>
              <Icon name="search" size={14} />
              <span>查询</span>
              {pending && <span className={styles.pendingDot} aria-label="统计区间已修改" />}
            </button>
          </div>
        ) : (
          <form
            className={styles.searchRow}
            onSubmit={(event) => {
              event.preventDefault();
              applyFilters();
            }}
          >
            <div className={styles.searchBox}>
              <span className={styles.searchIcon}>
                <Icon name="search" size={15} />
              </span>
              <input
                className={styles.searchInput}
                value={draft.q}
                onChange={(event) => setDraftField("q", event.target.value)}
                placeholder={config.searchPlaceholder}
                aria-label={config.searchPlaceholder}
              />
            </div>
            <button type="submit" className={styles.primaryButton} disabled={loading}>
              <Icon name="search" size={14} />
              <span>查询</span>
              {pending && <span className={styles.pendingDot} aria-label="筛选条件已修改" />}
            </button>
            {((tab === "visitors" && visitorView === "detail") || tab === "operations") && can("func.audit.export") && (
              <a href={exportHref} className={styles.exportLink}>
                <Icon name="download" size={14} />
                <span>导出 CSV</span>
              </a>
            )}
          </form>
        )}
      </section>

      {error && <div className={styles.alert} role="alert">{error}</div>}

      {tab === "summary" ? (
        <AuditSummaryView summary={summary} loading={loading} />
      ) : (
      <section className={styles.tableCard} aria-label={config.tableTitle}>
        <div className={styles.tableHeader}>
          <div className={styles.tableHeaderTitle}>
            <span className={styles.tableHeaderIcon}>
              <Icon name={config.icon} size={15} />
            </span>
            {tab === "visitors" && visitorView === "dedup" ? "访客IP去重" : config.tableTitle}
          </div>
          <div className={styles.tableHeaderRight}>
            {tab === "visitors" && (
              <div className={styles.viewSwitch} role="group" aria-label="访客审计查看方式">
                <button
                  type="button"
                  className={`${styles.viewSwitchButton} ${visitorView === "detail" ? styles.viewSwitchActive : ""}`}
                  onClick={() => changeVisitorView("detail")}
                >
                  访问明细
                </button>
                <button
                  type="button"
                  className={`${styles.viewSwitchButton} ${visitorView === "dedup" ? styles.viewSwitchActive : ""}`}
                  onClick={() => changeVisitorView("dedup")}
                >
                  IP 去重
                </button>
              </div>
            )}
            <div className={styles.tableMeta}>
              {tab === "visitors" && visitorView === "dedup"
                ? `共 ${total.toLocaleString()} 个访客IP · ${visitorTotalVisits.toLocaleString()} 次访问`
                : `共 ${total.toLocaleString()} 条 · 时区 Asia/Shanghai`}
            </div>
          </div>
        </div>

        <div className={styles.tableWrap}>
          {tab === "visitors" && (
            <table className="data-table data-table-striped">
              <thead>
                <tr>
                  <th className="text-left">访问时间</th>
                  {!applied.maskIp && <th>客户端IP</th>}
                  <th>用户</th>
                  <th>类型</th>
                  <th>访问路径 / 应用</th>
                  <th>User-Agent</th>
                </tr>
              </thead>
              <tbody>
                {visitors.length === 0 ? (
                  <tr>
                    <td colSpan={applied.maskIp ? 5 : 6} className={styles.emptyCell}>
                      {loading ? "正在加载访客审计..." : config.emptyText}
                    </td>
                  </tr>
                ) : visitors.map((item) => (
                  <tr
                    key={item.id}
                    className={styles.row}
                    onClick={() => setExpanded(expanded === item.id ? null : item.id)}
                  >
                    <td className="whitespace-nowrap">{fmtTime(item.occurred_at)}</td>
                    {!applied.maskIp && (
                      <td className={`whitespace-nowrap ${styles.mono}`}>
                        {item.client_ip || "-"}
                      </td>
                    )}
                    <td className={styles.userCell}>
                      <div>{item.username || "-"}</div>
                      <div className={styles.subText}>{item.display_name || ""}</div>
                    </td>
                    <td>
                      <span className={styles.eventBadge}>
                        {EVENT_LABELS[item.event_type] || item.event_type}
                      </span>
                    </td>
                    <td>
                      <div className={styles.path}>
                        {item.app_name || item.app_code || "-"}
                      </div>
                      <div className={styles.mono}>
                        {item.method} {item.path}
                      </div>
                      {expanded === item.id && (
                        <div className={styles.detailMeta}>
                          Request ID: {item.request_id || "-"} · {item.result || "-"} ·{" "}
                          {item.duration_ms ?? "-"}ms · HTTP {item.status_code ?? "-"}
                        </div>
                      )}
                    </td>
                    <td className={styles.ua} title={item.user_agent || ""}>
                      {item.user_agent || "-"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}

          {tab === "visitors" && visitorView === "dedup" && (
            <table className="data-table data-table-striped">
              <thead>
                <tr>
                  <th className="text-left">客户端IP</th>
                  <th>访问人员 / 账号</th>
                  <th className="text-right">访问次数</th>
                  <th>首次访问</th>
                  <th>最近访问</th>
                  <th>主要应用</th>
                </tr>
              </thead>
              <tbody>
                {visitorIps.length === 0 ? (
                  <tr>
                    <td colSpan={6} className={styles.emptyCell}>
                      {loading ? "正在按客户端IP聚合..." : "当前时间范围内暂无访客IP记录"}
                    </td>
                  </tr>
                ) : visitorIps.map((item) => (
                  <tr
                    key={item.client_ip}
                    className={styles.row}
                    onClick={() => setExpanded(expanded === item.client_ip ? null : item.client_ip)}
                  >
                    <td className={`whitespace-nowrap ${styles.mono}`}>{item.client_ip}</td>
                    <td>
                      <div className={styles.toolList}>
                        {item.users.length === 0 ? (
                          <span className={styles.subText}>未登录 / 未知用户</span>
                        ) : item.users.slice(0, 3).map((user) => (
                          <span key={`${user.username}-${user.display_name}`} className={styles.eventBadge}>
                            {user.username || user.display_name || "未登录"}
                            {user.visit_count ? ` · ${user.visit_count}` : ""}
                          </span>
                        ))}
                        {item.users.length > 3 && (
                          <span className={styles.subText}>另有 {item.users.length - 3} 人</span>
                        )}
                      </div>
                      {expanded === item.client_ip && item.users.length > 0 && (
                        <div className={styles.detailMeta}>
                          {item.users.map((user) => (
                            <div key={`${user.username}-${user.display_name}-detail`}>
                              {user.username || "未登录"}
                              {user.display_name ? `（${user.display_name}）` : ""}
                              {" · "}{user.visit_count} 次 · 最近 {fmtTime(user.last_at)}
                            </div>
                          ))}
                        </div>
                      )}
                    </td>
                    <td className={`text-right ${styles.mono}`}>{item.visit_count.toLocaleString()}</td>
                    <td className="whitespace-nowrap">{fmtTime(item.first_visit_at)}</td>
                    <td className="whitespace-nowrap">{fmtTime(item.last_visit_at)}</td>
                    <td>
                      <div className={styles.toolList}>
                        {item.apps.slice(0, 3).map((app, index) => (
                          <span key={`${app.app_code}-${index}`} className={styles.toolBadge}>
                            {app.app_name || app.app_code || "未知应用"} · {app.count}
                          </span>
                        ))}
                        {item.apps.length > 3 && (
                          <span className={styles.subText}>+{item.apps.length - 3}</span>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}

          {tab === "operations" && (
            <table className="data-table data-table-striped">
              <thead>
                <tr>
                  <th className="text-left">时间</th>
                  <th>操作人</th>
                  <th>模块 / 动作</th>
                  <th>操作说明</th>
                  <th>资源</th>
                  <th>结果</th>
                </tr>
              </thead>
              <tbody>
                {operations.length === 0 ? (
                  <tr>
                    <td colSpan={6} className={styles.emptyCell}>
                      {loading ? "正在加载操作审计..." : config.emptyText}
                    </td>
                  </tr>
                ) : operations.map((item) => (
                  <tr
                    key={item.id}
                    className={styles.row}
                    onClick={() => setExpanded(expanded === item.id ? null : item.id)}
                  >
                    <td className="whitespace-nowrap">{fmtTime(item.occurred_at)}</td>
                    <td className={styles.userCell}>
                      <div>{item.username || "-"}</div>
                      <div className={styles.subText}>{item.display_name || ""}</div>
                    </td>
                    <td>
                      <span className={styles.moduleBadge}>
                        {item.module_name || item.module_code || "-"}
                      </span>
                      <span>{item.action_name || item.action_code || "-"}</span>
                    </td>
                    <td>
                      <div>{item.description || "-"}</div>
                      {expanded === item.id && (
                        <div className={styles.detailMeta}>
                          Request ID: {item.request_id || "-"}
                          {item.job_id ? ` · Job: ${item.job_id}` : ""}
                          {item.error ? ` · ${item.error}` : ""}
                        </div>
                      )}
                    </td>
                    <td className={styles.mono}>
                      {[item.resource_type, item.resource_id || item.resource_name]
                        .filter(Boolean)
                        .join(" ") || "-"}
                    </td>
                    <td><ResultPill value={item.result} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}

          {tab === "xiaohui" && (
            <table className="data-table data-table-striped">
              <thead>
                <tr>
                  <th className="text-left">调用时间</th>
                  <th>来源</th>
                  <th>调用人（主系统提供）</th>
                  <th>门户账号</th>
                  <th>调用工具</th>
                  <th>补货系统</th>
                  <th>状态</th>
                  <th>耗时</th>
                </tr>
              </thead>
              <tbody>
                {xiaohui.length === 0 ? (
                  <tr>
                    <td colSpan={8} className={styles.emptyCell}>
                      {loading ? "正在从主系统加载小汇调用审计..." : config.emptyText}
                    </td>
                  </tr>
                ) : xiaohui.map((item) => (
                  <tr
                    key={item.id}
                    className={styles.row}
                    onClick={() => setExpanded(expanded === item.id ? null : item.id)}
                  >
                    <td className="whitespace-nowrap">{fmtTime(item.created_at)}</td>
                    <td>{item.source || "-"}</td>
                    <td>
                      <div>{item.actor?.portal_display_name || item.actor?.name || "-"}</div>
                      <div className={styles.subText}>{item.actor?.name || ""}</div>
                    </td>
                    <td>
                      {item.actor?.account_matched ? (
                        item.actor?.portal_username || "-"
                      ) : (
                        <span className={styles.subText}>未匹配</span>
                      )}
                    </td>
                    <td>
                      <div className={styles.toolList}>
                        {(item.tools || []).map((toolItem, index) => (
                          <span key={index} className={styles.toolBadge}>
                            {toolItem.tool || toolItem.category || "-"}
                          </span>
                        ))}
                      </div>
                      {expanded === item.id && (
                        <div className={styles.detailMeta}>
                          群: {item.session?.chat_id || "-"} · 消息:{" "}
                          {item.session?.message_id || "-"} · 记录ID: {item.id}
                        </div>
                      )}
                    </td>
                    <td>{item.replenishment_used ? "是" : "否"}</td>
                    <td><ResultPill value={item.status} /></td>
                    <td>
                      {item.duration_ms != null ? `${item.duration_ms}ms` : "-"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>

        <div className={styles.pager}>
          <div className={styles.pagerInfo}>
            <span>
              第 {page} / {totalPages} 页
              {currentCount > 0 ? ` · 本页 ${currentCount} 条` : ""}
            </span>
            <label className={styles.pageSizeLabel}>
              每页
              <select
                className={styles.pageSizeSelect}
                value={pageSize}
                onChange={(event) => {
                  setPageSize(Number(event.target.value));
                  setPage(1);
                  setExpanded(null);
                }}
                aria-label="每页显示条数"
              >
                {PAGE_SIZE_OPTIONS.map((size) => (
                  <option key={size} value={size}>{size}</option>
                ))}
              </select>
              条
            </label>
          </div>
          <div className={styles.pagerButtons}>
            <button
              type="button"
              disabled={page <= 1 || loading}
              onClick={() => setPage((value) => value - 1)}
              className={styles.pagerButton}
            >
              上一页
            </button>
            <button
              type="button"
              disabled={page >= totalPages || loading}
              onClick={() => setPage((value) => value + 1)}
              className={styles.pagerButton}
            >
              下一页
            </button>
          </div>
        </div>
      </section>
      )}
    </div>
  );
}
