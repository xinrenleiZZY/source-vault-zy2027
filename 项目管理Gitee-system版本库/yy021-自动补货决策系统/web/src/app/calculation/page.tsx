"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import {
  api,
  type AnalysisPlan,
  type BatchStats,
  type DueStats,
  type OverviewItem,
  type OverviewResponse,
} from "@/lib/api";
import { ToastStack, useToasts } from "@/components/Toast";
import TableToolbar from "@/components/TableToolbar";
import ColumnConfigModal from "@/components/ColumnConfigModal";
import ExportFieldsModal from "@/components/ExportFieldsModal";
import CalcSearchBar from "@/components/CalcSearchBar";
import CalcDateRangePicker from "@/components/CalcDateRangePicker";
import MultiSelectFilter from "@/components/MultiSelectFilter";
import { useAuth } from "@/lib/auth";
import { parseAsins } from "@/lib/asins";
import { EMPTY_FILTER_VALUE } from "@/lib/filters";
import { type ColumnDef, useColumnVisibility } from "@/lib/table-columns";

const COLUMNS: ColumnDef<OverviewItem>[] = [
  { key: "asin", label: "ASIN", defaultVisible: true },
  { key: "product_name", label: "品名", defaultVisible: true },
  { key: "product_stage", label: "新老品", defaultVisible: true },
  { key: "primary_operator", label: "主运营负责人", defaultVisible: true },
  { key: "purchase_score", label: "评分", defaultVisible: true },
  { key: "base_score", label: "原始分", defaultVisible: true },
  { key: "purchase_level", label: "级别", defaultVisible: true },
  { key: "suggested_qty", label: "建议数量", defaultVisible: true },
  { key: "inventory_days", label: "库存天数", defaultVisible: true },
  { key: "purchase_trigger", label: "触发", defaultVisible: true },
  { key: "advance_add_label", label: "老品加订", defaultVisible: true },
  { key: "product_level", label: "产品等级", defaultVisible: false },
  { key: "life_cycle", label: "生命周期", defaultVisible: false },
  { key: "product_type", label: "产品类型", defaultVisible: false },
  { key: "available_stock", label: "可用库存", defaultVisible: false },
  { key: "replenishment_cycle", label: "补货周期", defaultVisible: false },
  { key: "calc_date", label: "计算日期", defaultVisible: false },
];

const STORAGE_KEY = "calc-column-visibility";
const PAGE_SIZES = [20, 30, 50, 100, 200];

// ── 导出字段：列表字段 + 额外可选的操作字段（反馈/采纳）──────────
const EXPORT_EXTRA_FIELDS: ColumnDef<OverviewItem>[] = [
  { key: "user_feedback", label: "反馈", defaultVisible: false },
  { key: "adopted", label: "采纳", defaultVisible: false },
];
const EXPORT_COLUMNS: ColumnDef<OverviewItem>[] = [...COLUMNS, ...EXPORT_EXTRA_FIELDS];

// ── 列表状态持久化（点开 ASIN 详情后返回时恢复筛选/分页） ──
const STATE_STORAGE_KEY = "calc-list-state";

/**
 * 单份筛选条件（草稿与已应用同一结构）
 * 语义：同一项内多选 = OR，项与项之间 = AND；keyword 与 asins 互斥。
 */
interface Filters {
  keyword: string;
  asins: string[];
  operator: string[];
  productLevel: string[];
  lifeCycle: string[];
  level: string[];
  dateFrom: string;
  dateTo: string;
  planId: number;
}

function emptyFilters(): Filters {
  return {
    keyword: "", asins: [], operator: [], productLevel: [], lifeCycle: [], level: [],
    dateFrom: "", dateTo: "", planId: 0,
  };
}

interface ListState {
  filters: Filters;
  /** 精确搜索框的原始文本（一行一项），用于恢复未提交的编辑内容 */
  asinText: string;
  page: number;
  pageSize: number;
}

/** 从 sessionStorage 恢复列表状态；无记录时用默认值（无筛选） */
function loadListState(): ListState {
  const fallback: ListState = { filters: emptyFilters(), asinText: "", page: 0, pageSize: 200 };
  try {
    const raw = sessionStorage.getItem(STATE_STORAGE_KEY);
    if (!raw) return fallback;
    const p = JSON.parse(raw) as Partial<ListState>;
    const strList = (v: unknown) => (Array.isArray(v) ? v.filter(x => typeof x === "string") as string[] : []);
    const str = (v: unknown) => (typeof v === "string" ? v : "");
    const f = (p.filters ?? {}) as Partial<Filters>;
    return {
      filters: {
        keyword: str(f.keyword),
        asins: strList(f.asins),
        operator: strList(f.operator),
        productLevel: strList(f.productLevel),
        lifeCycle: strList(f.lifeCycle),
        level: strList(f.level),
        dateFrom: str(f.dateFrom),
        dateTo: str(f.dateTo),
        planId: Number.isInteger(f.planId) && (f.planId as number) > 0 ? (f.planId as number) : 0,
      },
      asinText: str(p.asinText),
      page: Number.isInteger(p.page) && (p.page as number) >= 0 ? (p.page as number) : 0,
      pageSize: PAGE_SIZES.includes(p.pageSize as number) ? (p.pageSize as number) : 200,
    };
  } catch {
    return fallback;
  }
}

function cellValue(item: OverviewItem, key: keyof OverviewItem): string {
  const v = item[key];
  if (v === null || v === undefined) return "-";
  if (key === "suggested_qty" || key === "available_stock") return Number(v).toLocaleString();
  if (key === "purchase_score" || key === "base_score") return String(v);
  if (key === "calc_date") return String(v).slice(0, 10);
  return String(v);
}

export default function CalculationPage() {
  const router = useRouter();
  const { can } = useAuth();
  const canBatch = can("func.calc.batch");
  const canSingle = can("func.calc.single");
  const canNotify = can("func.result.notify");
  const canFeedback = can("func.result.feedback");
  const canAdopt = can("func.result.adopt");
  const canEditAsinList = can("func.asin_list.edit");
  const [initial] = useState<ListState>(loadListState);
  const [data, setData] = useState<OverviewResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [running, setRunning] = useState(false);
  // 已应用（真正查询用）与草稿（面板里改的）两份状态：只有点「搜索」才把草稿提升为已应用
  const [applied, setApplied] = useState<Filters>(initial.filters);
  const [draft, setDraft] = useState<Filters>(initial.filters);
  const [keywordDraft, setKeywordDraft] = useState(initial.filters.keyword);
  const [asinText, setAsinText] = useState(initial.asinText);
  const [operatorNames, setOperatorNames] = useState<string[]>([]);
  const [plans, setPlans] = useState<AnalysisPlan[]>([]);
  const [page, setPage] = useState(initial.page);
  const [pageSize, setPageSize] = useState(initial.pageSize);
  const [batchStats, setBatchStats] = useState<BatchStats | null>(null);
  const [dueStats, setDueStats] = useState<DueStats | null>(null);
  const [progress, setProgress] = useState<{ total: number; done: number; percent: number; current_asin: string | null; stage?: string | null } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [showColumnConfig, setShowColumnConfig] = useState(false);
  const [showMoreFeatures, setShowMoreFeatures] = useState(false);
  const [analyzing, setAnalyzing] = useState<Record<string, boolean>>({});
  const [sending, setSending] = useState<Record<string, boolean>>({});
  const [feedbackTarget, setFeedbackTarget] = useState<OverviewItem | null>(null);
  const [feedbackText, setFeedbackText] = useState("");
  const [feedbackSaving, setFeedbackSaving] = useState(false);
  const [adopting, setAdopting] = useState<Record<string, boolean>>({});
  const [excludeTarget, setExcludeTarget] = useState<OverviewItem | null>(null);
  const [excludeSaving, setExcludeSaving] = useState(false);
  const [showExportFields, setShowExportFields] = useState(false);
  // 列显隐（本机记忆）——共享 hook，与其它列表页同一套交互
  const { visibility, visibleColumns, toggleColumn, setAll: setAllColumns, reset: resetColumns } =
    useColumnVisibility(STORAGE_KEY, COLUMNS);
  // 顶部提示通知（导出工单提交/完成）
  const { items: toasts, push: pushToast, close: closeToast } = useToasts();

  // 行内操作触发列表刷新时，保留当前滚动位置（窗口 + 表格内部），避免刷新后跳回顶部
  const tableWrapRef = useRef<HTMLDivElement | null>(null);
  const scrollRestoreRef = useRef<{ win: number; tbl: number } | null>(null);
  // 列表请求序号：快速改筛选时，丢弃过期响应，避免旧结果覆盖新结果
  const loadSeqRef = useRef(0);

  /** 草稿归一：关键词与精确列表互斥（有精确列表时忽略关键词） */
  const normalizeDraft = useCallback((): Filters => {
    const asins = parseAsins(asinText);
    return {
      ...draft,
      keyword: asins.length ? "" : keywordDraft.trim(),
      asins,
    };
  }, [draft, keywordDraft, asinText]);

  /** 点「搜索」/面板里的「搜索」：应用全部草稿条件并回到第 1 页 */
  const applySearch = useCallback(() => {
    const next = normalizeDraft();
    setDraft(next);
    setApplied(next);
    setPage(0);
  }, [normalizeDraft]);

  /** 【重置】：清空草稿与已应用条件，回到默认视图 */
  const resetAll = useCallback(() => {
    const empty = emptyFilters();
    setDraft(empty);
    setKeywordDraft("");
    setAsinText("");
    setApplied(empty);
    setPage(0);
  }, []);

  // 有未应用的改动时高亮「搜索」按钮，避免"改了没生效"的困惑
  const pending = useMemo(
    () => JSON.stringify(normalizeDraft()) !== JSON.stringify(applied),
    [normalizeDraft, applied],
  );

  // 已应用的精确列表对应的文本框内容（落盘与面板回显用，避免把未提交的草稿写进去）
  const asinTextAfterApply = useMemo(
    () => (applied.asins.length ? applied.asins.join("\n") : ""),
    [applied.asins],
  );

  const load = useCallback((opts?: { keepScroll?: boolean }) => {
    if (opts?.keepScroll) {
      scrollRestoreRef.current = {
        win: typeof window !== "undefined" ? window.scrollY : 0,
        tbl: tableWrapRef.current?.scrollTop ?? 0,
      };
    }
    setLoading(true);
    const seq = ++loadSeqRef.current;
    api.calculation
      .overview({
        keyword: applied.keyword || undefined,
        asins: applied.asins.length ? applied.asins : undefined,
        operator: applied.operator.length ? applied.operator : undefined,
        product_level: applied.productLevel.length ? applied.productLevel : undefined,
        life_cycle: applied.lifeCycle.length ? applied.lifeCycle : undefined,
        purchase_level: applied.level.length ? applied.level : undefined,
        calc_date_from: applied.dateFrom || undefined,
        calc_date_to: applied.dateTo || undefined,
        plan_id: applied.planId || undefined,
        skip: page * pageSize,
        limit: pageSize,
      })
      .then(d => { if (seq === loadSeqRef.current) setData(d); })
      .catch((e: Error) => {
        if (seq === loadSeqRef.current) {
          setData(null);
          setError(e.message);
        }
      })
      .finally(() => { if (seq === loadSeqRef.current) setLoading(false); });
  }, [applied, page, pageSize]);

  useEffect(() => { load(); }, [load]);

  // 刷新完成后，把之前记录的滚动位置恢复回去（DOM 更新后再执行）
  useEffect(() => {
    const snap = scrollRestoreRef.current;
    if (!snap || loading) return;
    scrollRestoreRef.current = null;
    const raf = requestAnimationFrame(() => {
      if (tableWrapRef.current) tableWrapRef.current.scrollTop = snap.tbl;
      if (typeof window !== "undefined") window.scrollTo(0, snap.win);
    });
    return () => cancelAnimationFrame(raf);
  }, [data, loading, notice]);

  // 列表状态写入 sessionStorage：点开 ASIN 详情返回后可恢复筛选与分页
  useEffect(() => {
    try {
      sessionStorage.setItem(
        STATE_STORAGE_KEY,
        // 只存「已应用」的筛选（草稿不落盘），返回页面时列表与看到的条件一致
        JSON.stringify({ filters: applied, asinText: asinTextAfterApply, page, pageSize }),
      );
    } catch {
      /* ignore */
    }
  }, [applied, asinTextAfterApply, page, pageSize]);

  // 恢复的分页超出当前结果范围时回退到最后一页
  useEffect(() => {
    if (!data) return;
    const tp = Math.max(1, Math.ceil(data.total / pageSize));
    if (page > tp - 1) setPage(tp - 1);
  }, [data, page, pageSize]);

  useEffect(() => {
    api.operators.distinctNames().then(r => setOperatorNames(r.names)).catch(() => setOperatorNames([]));
    api.plans.list().then(result => setPlans(result.items)).catch(() => setPlans([]));
  }, []);

  useEffect(() => {
    api.calculation.dueStats().then(setDueStats).catch(() => setDueStats(null));
  }, []);

  const triggerDue = async () => {
    setRunning(true);
    setError(null);
    setProgress({ total: 0, done: 0, percent: 0, current_asin: null });
    try {
      const res = await api.calculation.triggerDue();
      for (;;) {
        const job = await api.calculation.getJob(res.job_id);
        if (job.progress) setProgress(job.progress);
        if (job.status !== "running") break;
        await new Promise(r => setTimeout(r, 2000));
      }
      const job = await api.calculation.getJob(res.job_id);
      if (job.status === "failed") throw new Error(job.error || "计算失败");
      setBatchStats(job.stats);
      api.calculation.dueStats().then(setDueStats).catch(() => null);
      load({ keepScroll: true });
    } catch (e) {
      setError(e instanceof Error ? e.message : "按频率计算失败");
    } finally {
      setRunning(false);
      setProgress(null);
    }
  };

  const triggerBatch = async () => {
    setRunning(true);
    setError(null);
    setProgress({ total: 0, done: 0, percent: 0, current_asin: null });
    try {
      const res = await api.calculation.triggerBatch();
      for (;;) {
        const job = await api.calculation.getJob(res.job_id);
        if (job.progress) setProgress(job.progress);
        if (job.status !== "running") break;
        await new Promise(r => setTimeout(r, 2000));
      }
      const job = await api.calculation.getJob(res.job_id);
      if (job.status === "failed") throw new Error(job.error || "计算失败");
      setBatchStats(job.stats);
      load({ keepScroll: true });
    } catch (e) {
      setError(e instanceof Error ? e.message : "批量计算失败");
    } finally {
      setRunning(false);
      setProgress(null);
    }
  };

  // 刷新当前页面：保持筛选与分页，重新拉取列表（保留滚动位置）
  const refreshList = () => load({ keepScroll: true });

  // 打开「更多功能」时顺带刷新到期统计（点过早/晚计算后数字会变）
  const openMoreFeatures = () => {
    setShowMoreFeatures(true);
    api.calculation.dueStats().then(setDueStats).catch(() => null);
  };

  // 筛选条件摘要（导出工单「数据范围」展示用）
  const calcFilterSummary = () => {
    const parts: string[] = [];
    const planName = plans.find(plan => plan.id === applied.planId)?.name;
    if (planName) parts.push(`方案 ${planName}`);
    if (applied.asins.length) parts.push(`精确搜索 ${applied.asins.length} 个 ASIN`);
    else if (applied.keyword) parts.push(`关键词 ${applied.keyword}`);
    if (applied.operator.length) parts.push(`负责人 ${applied.operator.join(" / ")}`);
    if (applied.productLevel.length) parts.push(`产品等级 ${applied.productLevel.join(" / ")}`);
    if (applied.lifeCycle.length) parts.push(`生命周期 ${applied.lifeCycle.join(" / ")}`);
    if (applied.level.length) parts.push(`级别 ${applied.level.join(" / ")}`);
    parts.push(
      applied.dateFrom || applied.dateTo
        ? `计算日期 ${applied.dateFrom || "最早"} ~ ${applied.dateTo || "最新"}`
        : "计算日期 最近一次结果",
    );
    return parts.join(" ｜ ");
  };

  const analyzeOne = async (asin: string) => {
    setAnalyzing(prev => ({ ...prev, [asin]: true }));
    setError(null);
    setNotice(null);
    setProgress({ total: 2, done: 0, percent: 0, current_asin: asin, stage: "准备计算" });
    try {
      const res = await api.calculation.analyze(asin);
      let job = await api.calculation.getJob(res.job_id);
      while (job.status === "running") {
        if (job.progress) setProgress(job.progress);
        await new Promise(r => setTimeout(r, 2000));
        job = await api.calculation.getJob(res.job_id);
      }
      if (job.status === "failed") throw new Error(job.error || "分析失败");
      const stats = job.stats as unknown as {
        skipped?: boolean;
        reason?: string;
        error?: string;
        notify?: { sent: boolean; reason?: string; operator?: string };
      } | null;
      if (stats?.error) {
        setError(`分析失败：${stats.error}`);
      } else if (stats?.skipped) {
        setNotice(`已跳过：${stats.reason || "不满足计算条件"}`);
      } else if (stats?.notify?.sent) {
        setNotice(`分析完成，已私发结果给负责人「${stats.notify.operator}」`);
      } else if (stats?.notify?.reason) {
        setNotice(`分析完成，未私发：${stats.notify.reason}`);
      } else {
        setNotice("分析完成");
      }
      load({ keepScroll: true });
    } catch (e) {
      setError(e instanceof Error ? e.message : "分析失败");
    } finally {
      setAnalyzing(prev => ({ ...prev, [asin]: false }));
      setProgress(null);
    }
  };

  const sendNow = async (asin: string) => {
    setSending(prev => ({ ...prev, [asin]: true }));
    setError(null);
    setNotice(null);
    try {
      const res = await api.calculation.notify(asin);
      // 仅提示不刷新列表，但提示卡片会插入表格上方，记录滚动位置以便恢复
      scrollRestoreRef.current = {
        win: typeof window !== "undefined" ? window.scrollY : 0,
        tbl: tableWrapRef.current?.scrollTop ?? 0,
      };
      if (res.notify?.sent) {
        setNotice(`已将 ${asin} 的分析报告私发给负责人「${res.notify.operator}」（${res.calc_date || ""}）`);
      } else {
        setNotice(`未发送：${res.notify?.reason || "未知原因"}`);
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "发送失败");
    } finally {
      setSending(prev => ({ ...prev, [asin]: false }));
    }
  };

  const openFeedback = (item: OverviewItem) => {
    setFeedbackTarget(item);
    setFeedbackText(item.user_feedback || "");
  };

  const saveFeedback = async () => {
    if (!feedbackTarget) return;
    if (!feedbackText.trim()) {
      setError("反馈内容不能为空");
      return;
    }
    setFeedbackSaving(true);
    setError(null);
    try {
      await api.calculation.feedback({
        asin: feedbackTarget.asin,
        calc_date: feedbackTarget.calc_date ? feedbackTarget.calc_date.slice(0, 10) : undefined,
        feedback: feedbackText.trim(),
        operator: feedbackTarget.primary_operator || undefined,
      });
      setFeedbackTarget(null);
      load({ keepScroll: true });
    } catch (e) {
      setError(e instanceof Error ? e.message : "反馈保存失败");
    } finally {
      setFeedbackSaving(false);
    }
  };

  const adopt = async (item: OverviewItem) => {
    const key = item.asin + (item.calc_date || "");
    setAdopting(prev => ({ ...prev, [key]: true }));
    setError(null);
    setNotice(null);
    try {
      await api.calculation.adopt({
        asin: item.asin,
        calc_date: item.calc_date ? item.calc_date.slice(0, 10) : undefined,
        operator: item.primary_operator || undefined,
        adopted: !item.adopted,
        confidence: 95,
      });
      setNotice(`已${item.adopted ? "取消" : "采纳"} ${item.asin}${item.calc_date ? `（${item.calc_date.slice(0, 10)}）` : ""} 的分析结果`);
      load({ keepScroll: true });
    } catch (e) {
      setError(e instanceof Error ? e.message : "采纳失败");
    } finally {
      setAdopting(prev => ({ ...prev, [key]: false }));
    }
  };

  const confirmExclude = async () => {
    if (!excludeTarget) return;
    setExcludeSaving(true);
    setError(null);
    setNotice(null);
    try {
      const res = await api.products.asinListAction("exclude", [excludeTarget.asin]);
      setNotice(`已排除 ${excludeTarget.asin}（状态变更 ${res.status_changed} 条），10 分钟内自动刷新状态`);
      setExcludeTarget(null);
      load({ keepScroll: true });
    } catch (e) {
      setError(e instanceof Error ? e.message : "排除失败");
    } finally {
      setExcludeSaving(false);
    }
  };

  const totalPages = data ? Math.max(1, Math.ceil(data.total / pageSize)) : 1;
  const levelOrder = ["S", "A", "B", "C", "D"];
  const levelSummary = dueStats
    ? levelOrder
        .filter(lv => dueStats.by_level[lv])
        .map(lv => {
          const info = dueStats.by_level[lv];
          return `${lv}级 ${info.due}/${info.total}（${info.frequency_days}天）`;
        })
        .join(" ｜ ")
    : "";

  return (
    <div>
      <ToastStack items={toasts} onClose={closeToast} />
      <div className="flex flex-wrap items-center justify-between gap-3 mb-6">
        <h1 className="text-2xl font-bold">计算结果</h1>
        <div className="flex gap-2 items-center flex-wrap">
          <button
            onClick={openMoreFeatures}
            className="px-2.5 py-1 rounded-md text-xs font-medium"
            style={{
              backgroundColor: showMoreFeatures ? "var(--accent-blue)" : "var(--bg-tertiary)",
              color: showMoreFeatures ? "#fff" : "var(--text-primary)",
            }}
            title="自动分析ASIN并发送、今日到期与各级频率概览"
          >
            更多功能
          </button>
          <button
            onClick={resetAll}
            className="px-2.5 py-1 rounded-md text-xs font-medium"
            style={{ backgroundColor: "var(--bg-tertiary)", color: "var(--text-primary)" }}
            title="重置全部搜索与筛选条件"
          >
            重置
          </button>
          <CalcSearchBar
            keyword={keywordDraft}
            onKeywordChange={setKeywordDraft}
            asinText={asinText}
            onAsinTextChange={setAsinText}
            appliedAsinCount={applied.asins.length}
            onSearch={applySearch}
            onClearPrecise={() => {
              setAsinText("");
              const next = { ...applied, asins: [] };
              setApplied(next);
              setDraft(prev => ({ ...prev, asins: [] }));
              setPage(0);
            }}
            pending={pending}
          />
          <MultiSelectFilter
            label="级别"
            allLabel="全部级别"
            options={["立即采购", "观察", "暂停"].map(v => ({ value: v, label: v }))}
            value={draft.level}
            onChange={next => setDraft(prev => ({ ...prev, level: next }))}
            onSearch={applySearch}
          />
          <MultiSelectFilter
            label="负责人"
            allLabel="全部负责人"
            options={operatorNames.map(n => ({ value: n, label: n }))}
            emptyOption={{ label: "未分配", value: EMPTY_FILTER_VALUE }}
            value={draft.operator}
            onChange={next => setDraft(prev => ({ ...prev, operator: next }))}
            onSearch={applySearch}
          />
          <MultiSelectFilter
            label="产品等级"
            allLabel="全部产品等级"
            options={["S", "A", "B", "C", "D"].map(l => ({ value: l, label: `${l} 级` }))}
            emptyOption={{ label: "未定级", value: EMPTY_FILTER_VALUE }}
            value={draft.productLevel}
            onChange={next => setDraft(prev => ({ ...prev, productLevel: next }))}
            onSearch={applySearch}
          />
          <MultiSelectFilter
            label="生命周期"
            allLabel="全部生命周期"
            options={["启动期", "增长期", "热卖期", "成熟期", "下降期"].map(v => ({ value: v, label: v }))}
            emptyOption={{ label: "未知", value: EMPTY_FILTER_VALUE }}
            value={draft.lifeCycle}
            onChange={next => setDraft(prev => ({ ...prev, lifeCycle: next }))}
            onSearch={applySearch}
          />
          <label className="flex items-center gap-2 text-xs">
            <span style={{ color: "var(--text-tertiary)" }}>方案</span>
            <select
              value={draft.planId || ""}
              onChange={event => setDraft(previous => ({ ...previous, planId: Number(event.target.value) || 0 }))}
              className="px-2 py-1 rounded-md text-xs min-w-[140px]"
              style={{ backgroundColor: "var(--bg-tertiary)", border: "1px solid var(--border-color)", color: "var(--text-primary)" }}
            >
              <option value="">全部方案</option>
              {plans.map(plan => <option key={plan.id} value={plan.id}>{plan.name}（{plan.asin_count}）</option>)}
            </select>
          </label>
          <CalcDateRangePicker
            value={{ from: draft.dateFrom, to: draft.dateTo }}
            onChange={next => setDraft(prev => ({ ...prev, dateFrom: next.from, dateTo: next.to }))}
            onSearch={applySearch}
          />
          <button
            onClick={triggerDue}
            disabled={running || !canBatch}
            className="px-3 py-1 rounded-md text-xs font-medium text-white"
            style={{ backgroundColor: running ? "#94a3b8" : "var(--accent-green)" }}
          >
            {running ? "计算中..." : "按频率计算"}
          </button>
          <button
            onClick={triggerBatch}
            disabled={running || !canBatch}
            className="px-3 py-1 rounded-md text-xs font-medium text-white"
            style={{ backgroundColor: running ? "#94a3b8" : "var(--accent-blue)" }}
          >
            全量重算
          </button>
        </div>
      </div>

      {showMoreFeatures && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4" style={{ backgroundColor: "rgba(15,23,42,0.5)" }}
          onClick={() => setShowMoreFeatures(false)}>
          <div className="card w-full max-w-3xl max-h-[90vh] overflow-y-auto"
            style={{ backgroundColor: "var(--bg-secondary)" }}
            onClick={e => e.stopPropagation()}>
            <div className="flex items-start justify-between gap-3 mb-3">
              <div>
                <h3 className="text-lg font-semibold">更多功能</h3>
                <p className="text-xs mt-1" style={{ color: "var(--text-tertiary)" }}>
                  自动分析并私发的开关（待启用）、今日到期与各级计算频率概览
                </p>
              </div>
              <button onClick={() => setShowMoreFeatures(false)} aria-label="关闭"
                className="px-2 py-1 rounded text-sm font-medium" style={{ backgroundColor: "var(--bg-tertiary)" }}>
                关闭
              </button>
            </div>

            {/* ── 自动分析ASIN并发送（功能区块占位，暂不启动，触发条件后续补充） ── */}
            <div className="rounded-lg p-3 mb-4" style={{ backgroundColor: "var(--bg-primary)" }}>
              <div className="flex items-start justify-between gap-4">
                <div>
                  <h4 className="text-sm font-semibold mb-1">
                    自动分析ASIN并发送
                    <span className="ml-2 px-1.5 py-0.5 rounded text-[10px]" style={{ backgroundColor: "var(--bg-tertiary)", color: "var(--text-tertiary)" }}>
                      未启用 · 条件待补充
                    </span>
                  </h4>
                  <p className="text-xs" style={{ color: "var(--text-tertiary)" }}>
                    启用后将自动执行：重新拉取三项数据（同步销量数据 / 同步库存数据 / 同步待到货量）→ 分析 → 私发负责人。
                    触发条件（ASIN 范围、频率等）后续补充。
                  </p>
                </div>
                <label className="inline-flex items-center gap-2 text-sm whitespace-nowrap cursor-not-allowed mt-1" style={{ color: "var(--text-tertiary)" }}>
                  <input type="checkbox" disabled readOnly checked={false} />
                  自动分析
                </label>
              </div>
            </div>

            {/* ── 今日到期 ── */}
            <div className="rounded-lg p-3 text-sm" style={{ backgroundColor: "var(--bg-primary)" }}>
              <h4 className="text-sm font-semibold mb-2">今日到期</h4>
              {dueStats ? (
                <>
                  <p style={{ color: "var(--text-tertiary)" }}>
                    今日到期 <strong style={{ color: "var(--text-primary)" }}>{dueStats.due}</strong> / {dueStats.total} 个产品
                  </p>
                  {levelSummary && <p className="mt-1" style={{ color: "var(--text-secondary)" }}>{levelSummary}</p>}
                </>
              ) : (
                <p style={{ color: "var(--text-tertiary)" }}>到期统计暂无数据</p>
              )}
            </div>
          </div>
        </div>
      )}

      {error && <div className="card mb-4" style={{ borderLeft: "4px solid var(--accent-red)", color: "var(--accent-red)" }}>{error}</div>}
      {notice && <div className="card mb-4" style={{ borderLeft: "4px solid var(--accent-green)", color: "var(--text-primary)" }}>{notice}</div>}
      {progress && progress.total > 0 && (
        <div className="card mb-4 text-sm">
          <div className="flex justify-between text-xs mb-1" style={{ color: "var(--text-tertiary)" }}>
            <span>计算进度 {progress.done}/{progress.total}</span>
            <span className="font-mono">{progress.percent}%</span>
          </div>
          <div style={{ height: 8, borderRadius: 4, backgroundColor: "var(--bg-tertiary)", overflow: "hidden" }}>
            <div style={{ height: "100%", width: `${progress.percent}%`, backgroundColor: "var(--accent-green)", transition: "width .5s" }} />
          </div>
          {(progress.stage || progress.current_asin) && (
            <p className="text-[10px] font-mono mt-1 truncate" style={{ color: "var(--text-tertiary)" }}>
              {progress.stage ? `当前步骤: ${progress.stage}` : `正在计算: ${progress.current_asin}`}
            </p>
          )}
        </div>
      )}
      {batchStats && (
        <div className="card mb-4 text-sm" style={{ borderLeft: "4px solid var(--accent-green)" }}>
          计算完成：到期 <strong>{batchStats.due ?? batchStats.total}</strong> / 跳过 <strong>{batchStats.skipped ?? 0}</strong>，
          成功 <strong>{batchStats.success}</strong> / 失败 <strong>{batchStats.failed}</strong>，
          🛒 立即采购 <strong>{batchStats.immediate}</strong> ｜ 👀 观察 <strong>{batchStats.observe}</strong> ｜ ⏸ 暂停 <strong>{batchStats.pause}</strong>
        </div>
      )}

      <div className="flex flex-wrap items-center justify-between gap-3 mb-3">
        <p className="text-sm" style={{ color: "var(--text-tertiary)" }}>
          共 {data?.total ?? "-"} 个产品（全部 ASIN，含未计算的原始数据）
        </p>
        <TableToolbar
          onRefresh={refreshList}
          refreshing={loading}
          helpDocId="page-calculation"
          helpLabel="帮助：计算结果使用教程（开发指南）"
          onExport={() => setShowExportFields(true)}
          onOpenColumnConfig={() => setShowColumnConfig(true)}
          columnConfigOpen={showColumnConfig}
        />
      </div>
      {loading && <p>加载中...</p>}
      {!loading && (!data || data.items.length === 0) && (
        <div className="card text-center py-12" style={{ color: "var(--text-tertiary)" }}>暂无数据</div>
      )}
      {data && data.items.length > 0 && (
        <div ref={tableWrapRef} className="data-table-wrap" style={{ maxHeight: "calc(100vh - 240px)" }}>
          <table className="data-table data-table-striped data-table-compact">
            <thead>
              <tr>
                {visibleColumns.map(c => (
                  <th key={c.key} className="text-left">{c.label}</th>
                ))}
                <th className="text-center">操作</th>
              </tr>
            </thead>
            <tbody>
              {data.items.map(item => (
                <tr
                  key={item.asin}
                  onClick={() => {
                    const d = item.calc_date ? item.calc_date.slice(0, 10) : "";
                    router.push(`/calculation/${item.asin}${d ? `?calc_date=${encodeURIComponent(d)}` : ""}`);
                  }}
                  className="cursor-pointer"
                >
                  {visibleColumns.map(c => {
                    if (c.key === "purchase_level") {
                      const lv = item.purchase_level;
                      return (
                        <td key={c.key} className="py-2 pr-3 whitespace-nowrap">
                          {lv && (
                            <span className="px-2 py-0.5 rounded text-xs font-medium"
                              style={{ backgroundColor: lv === "立即采购" ? "#fef3c7" : lv === "观察" ? "#dbeafe" : "#f1f5f9" }}>
                              {lv}
                            </span>
                          )}
                        </td>
                      );
                    }
                    if (c.key === "purchase_score") {
                      return (
                        <td key={c.key} className="py-2 pr-3 font-bold">{item.purchase_score ?? "-"}</td>
                      );
                    }
                    if (c.key === "advance_add_label") {
                      const key = item.advance_add_decision;
                      const style = key === "purchase"
                        ? { backgroundColor: "#fef3c7", color: "#92400e" }
                        : key === "observe"
                          ? { backgroundColor: "#dbeafe", color: "#1e40af" }
                          : key === "data_missing"
                            ? { backgroundColor: "#fee2e2", color: "#b91c1c" }
                            : { backgroundColor: "var(--bg-tertiary)", color: "var(--text-tertiary)" };
                      return (
                        <td key={c.key} className="py-2 pr-3 whitespace-nowrap">
                          <span className="px-2 py-0.5 rounded text-xs font-medium" style={style}>
                            {item.advance_add_label || "-"}
                          </span>
                        </td>
                      );
                    }
                    if (c.key === "asin") {
                      return <td key={c.key} className="py-2 pr-3 font-mono text-xs whitespace-nowrap">{item.asin}</td>;
                    }
                    return (
                      <td key={c.key} className="py-2 pr-3 truncate max-w-[170px]">{cellValue(item, c.key)}</td>
                    );
                  })}
                  <td className="py-2 text-center" onClick={e => e.stopPropagation()}>
                    <div className="flex gap-0.5 justify-center">
                      <button
                        onClick={() => sendNow(item.asin)}
                        disabled={sending[item.asin] || !canNotify}
                        className="px-1.5 py-0.5 rounded text-[11px] font-medium text-white whitespace-nowrap"
                        style={{ backgroundColor: sending[item.asin] ? "#94a3b8" : "var(--accent-blue, #2563eb)" }}
                        title="不重新计算，直接把该 ASIN 最新一次分析报告私发给负责人"
                      >
                        {sending[item.asin] ? "发送中" : "立刻发送"}
                      </button>
                      <button
                        onClick={() => analyzeOne(item.asin)}
                        disabled={analyzing[item.asin] || !canSingle}
                        className="px-1.5 py-0.5 rounded text-[11px] font-medium text-white whitespace-nowrap"
                        style={{ backgroundColor: analyzing[item.asin] ? "#94a3b8" : "var(--accent-green)" }}
                      >
                        {analyzing[item.asin] ? "分析中" : "立即分析"}
                      </button>
                      <button
                        onClick={() => openFeedback(item)}
                        disabled={!canFeedback}
                        className="px-1.5 py-0.5 rounded text-[11px] font-medium whitespace-nowrap"
                        style={{ backgroundColor: item.user_feedback ? "var(--accent-yellow, #fbbf24)" : "var(--bg-tertiary)", color: item.user_feedback ? "#1f2937" : "var(--text-primary)" }}
                        title={item.user_feedback ? `已有反馈：${item.user_feedback}` : "写入/修改对该 ASIN 该日期计算结果的反馈"}
                      >
                        {item.user_feedback ? "反馈✓" : "反馈"}
                      </button>
                      <button
                        onClick={() => adopt(item)}
                        disabled={adopting[item.asin + (item.calc_date || "")] || !canAdopt}
                        className="px-1.5 py-0.5 rounded text-[11px] font-medium whitespace-nowrap"
                        style={{ backgroundColor: item.adopted ? "var(--accent-green)" : "var(--bg-tertiary)", color: item.adopted ? "#fff" : "var(--text-primary)" }}
                        title={item.adopted
                          ? `已采纳（${item.adopted_confidence ?? 95}% 正确率）${item.adopted_at ? `，时间 ${item.adopted_at.slice(0, 16)}` : ""}${item.adopted_by ? `，操作人 ${item.adopted_by}` : ""}`
                          : "确认该日该 ASIN 分析已采纳（正确率达到 95%）"}
                      >
                        {adopting[item.asin + (item.calc_date || "")] ? "提交中" : item.adopted ? "已采纳✓" : "采纳"}
                      </button>
                      <button
                        onClick={() => setExcludeTarget(item)}
                        disabled={!canEditAsinList}
                        className="px-1.5 py-0.5 rounded text-[11px] font-medium whitespace-nowrap"
                        style={{ backgroundColor: "var(--bg-tertiary)", color: "var(--accent-red)" }}
                        title="将该 ASIN 加入排除列表（清洗时强制停用并标记「已排除」，不再参与计算/日报）"
                      >
                        排除
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {data && data.total > pageSize && (
        <div className="flex items-center justify-between mt-4 text-sm">
          <span style={{ color: "var(--text-tertiary)" }}>
            第 {page + 1} / {totalPages} 页
          </span>
          <div className="flex items-center gap-2">
            <select
              value={pageSize}
              onChange={e => { setPageSize(Number(e.target.value)); setPage(0); }}
              className="px-2 py-1 rounded border text-xs"
              style={{ backgroundColor: "var(--bg-secondary)", borderColor: "var(--border-color)", color: "var(--text-primary)" }}
            >
              {PAGE_SIZES.map(n => <option key={n} value={n}>{n} 条/页</option>)}
            </select>
            <button
              disabled={page === 0}
              onClick={() => setPage(p => Math.max(0, p - 1))}
              className="px-3 py-1.5 rounded-md"
              style={{ backgroundColor: page === 0 ? "var(--bg-tertiary)" : "var(--accent-blue)", color: page === 0 ? "var(--text-tertiary)" : "#fff" }}
            >
              上一页
            </button>
            <button
              disabled={page + 1 >= totalPages}
              onClick={() => setPage(p => Math.min(totalPages - 1, p + 1))}
              className="px-3 py-1.5 rounded-md"
              style={{ backgroundColor: page + 1 >= totalPages ? "var(--bg-tertiary)" : "var(--accent-blue)", color: page + 1 >= totalPages ? "var(--text-tertiary)" : "#fff" }}
            >
              下一页
            </button>
          </div>
        </div>
      )}

      {showColumnConfig && (
        <ColumnConfigModal
          columns={COLUMNS}
          visibility={visibility}
          onToggle={key => toggleColumn(key)}
          onSetAll={setAllColumns}
          onReset={resetColumns}
          onClose={() => setShowColumnConfig(false)}
          hint="勾选需要在表格中显示的字段（默认：ASIN / 品名 / 新老品 / 主运营负责人 / 评分 / 原始分 / 级别 / 建议数量 / 库存天数 / 触发），选择会记忆在本机"
        />
      )}

      {showExportFields && (
        <ExportFieldsModal
          columns={EXPORT_COLUMNS}
          visibility={visibility}
          total={data?.total ?? 0}
          rangeText="当前筛选数据结果（全量不分页，非仅当前页）"
          exportSource="calculation"
          buildParams={() => ({
            // 与列表同一份「已应用」条件，保证"导出的就是当前筛选结果"
            keyword: applied.keyword || undefined,
            asins: applied.asins.length ? applied.asins : undefined,
            operator: applied.operator.length ? applied.operator : undefined,
            product_level: applied.productLevel.length ? applied.productLevel : undefined,
            life_cycle: applied.lifeCycle.length ? applied.lifeCycle : undefined,
            purchase_level: applied.level.length ? applied.level : undefined,
            calc_date_from: applied.dateFrom || undefined,
            calc_date_to: applied.dateTo || undefined,
            plan_id: applied.planId || undefined,
          })}
          summary={calcFilterSummary()}
          sourcePath="/calculation"
          onClose={() => setShowExportFields(false)}
          pushToast={pushToast}
        />
      )}

      {excludeTarget && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center"
          style={{ backgroundColor: "rgba(0,0,0,0.45)" }}
          onClick={() => !excludeSaving && setExcludeTarget(null)}
        >
          <div
            className="card w-full max-w-md p-5"
            style={{ backgroundColor: "var(--bg-secondary)" }}
            onClick={e => e.stopPropagation()}
          >
            <h3 className="text-base font-semibold mb-1">确认排除该 ASIN？</h3>
            <p className="text-xs mb-3" style={{ color: "var(--text-tertiary)" }}>
              ASIN: <span className="font-mono">{excludeTarget.asin}</span>
              {excludeTarget.product_name ? ` ｜ ${excludeTarget.product_name}` : ""}
            </p>
            <p className="text-xs mb-4" style={{ color: "var(--accent-red)" }}>
              排除后将写入排除列表，清洗时强制停用并标记「已排除」，不再参与计算与日报，10 分钟内自动刷新状态。
            </p>
            <div className="flex justify-end gap-2">
              <button
                onClick={() => setExcludeTarget(null)}
                disabled={excludeSaving}
                className="px-3 py-1.5 rounded-md text-sm"
                style={{ backgroundColor: "var(--bg-tertiary)", color: "var(--text-primary)" }}
              >
                取消
              </button>
              <button
                onClick={confirmExclude}
                disabled={excludeSaving}
                className="px-4 py-1.5 rounded-md text-sm font-medium text-white"
                style={{ backgroundColor: excludeSaving ? "#94a3b8" : "var(--accent-red)" }}
              >
                {excludeSaving ? "排除中..." : "确认排除"}
              </button>
            </div>
          </div>
        </div>
      )}

      {feedbackTarget && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center"
          style={{ backgroundColor: "rgba(0,0,0,0.45)" }}
          onClick={() => !feedbackSaving && setFeedbackTarget(null)}
        >
          <div
            className="card w-full max-w-md p-5"
            style={{ backgroundColor: "var(--bg-secondary)" }}
            onClick={e => e.stopPropagation()}
          >
            <h3 className="text-base font-semibold mb-1">结果反馈</h3>
            <p className="text-xs mb-3" style={{ color: "var(--text-tertiary)" }}>
              ASIN: <span className="font-mono">{feedbackTarget.asin}</span>
              {feedbackTarget.product_name ? ` ｜ ${feedbackTarget.product_name}` : ""}
              {feedbackTarget.calc_date ? ` ｜ 计算日期 ${feedbackTarget.calc_date.slice(0, 10)}` : ""}
            </p>
            <textarea
              value={feedbackText}
              onChange={e => setFeedbackText(e.target.value)}
              rows={4}
              placeholder="填写对该 ASIN 该日期计算结果的评价/纠偏（如：实际断货时间、市场变化、备货调整意见等），将作为后续 AI 评估的参考依据..."
              className="w-full text-sm p-2 rounded-md border"
              style={{ backgroundColor: "var(--bg-primary)", borderColor: "var(--border-color)", color: "var(--text-primary)" }}
            />
            <div className="flex justify-end gap-2 mt-4">
              <button
                onClick={() => setFeedbackTarget(null)}
                disabled={feedbackSaving}
                className="px-3 py-1.5 rounded-md text-sm"
                style={{ backgroundColor: "var(--bg-tertiary)", color: "var(--text-primary)" }}
              >
                取消
              </button>
              <button
                onClick={saveFeedback}
                disabled={feedbackSaving}
                className="px-4 py-1.5 rounded-md text-sm font-medium text-white"
                style={{ backgroundColor: feedbackSaving ? "#94a3b8" : "var(--accent-green)" }}
              >
                {feedbackSaving ? "保存中..." : "保存反馈"}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
