"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import {
  api,
  type AnalysisPlan,
  type AnalysisPlanPayload,
  type PlanAsinCandidate,
  type PlanAsinFilterPayload,
  type PlanOptions,
  type PlanSelectionMode,
} from "@/lib/api";
import { useAuth } from "@/lib/auth";
import PlanTaskModal from "@/components/PlanTaskModal";
import AsinCandidateModal from "@/components/AsinCandidateModal";

const EMPTY_PAYLOAD: AnalysisPlanPayload = {
  name: "",
  product_level_mode: "all",
  product_levels: [],
  life_cycle_mode: "all",
  life_cycles: [],
  operator_mode: "all",
  operators: [],
  category_mode: "all",
  categories: [],
  asin_mode: "all",
  asins: [],
  with_daily_report: true,
  with_board_image: false,
};

const DIMENSIONS = [
  { key: "product_level", label: "产品等级", options: "levels" },
  { key: "life_cycle", label: "生命周期", options: "lifecycles" },
  { key: "operator", label: "负责人", options: "operators" },
  { key: "category", label: "分类", options: "categories" },
  { key: "asin", label: "ASIN", options: "asins" },
] as const;

const MODE_LABELS: Record<PlanSelectionMode, string> = {
  all: "全选",
  multiple: "多选",
  single: "单选",
};

function fmtTime(value: string | null): string {
  return value ? value.replace("T", " ").slice(0, 16) : "-";
}

function dimensionText(plan: AnalysisPlan, key: keyof AnalysisPlan["dimensions"]): string {
  const dimension = plan.dimensions[key];
  if (dimension.mode === "all") return "全选";
  return `${dimension.mode_label} · ${dimension.values.join("、") || "-"}`;
}

function dimensionPayloadValue(payload: AnalysisPlanPayload, key: string): {
  mode: PlanSelectionMode;
  values: string[];
} {
  if (key === "product_level") return { mode: payload.product_level_mode, values: payload.product_levels };
  if (key === "life_cycle") return { mode: payload.life_cycle_mode, values: payload.life_cycles };
  if (key === "operator") return { mode: payload.operator_mode, values: payload.operators };
  if (key === "category") return { mode: payload.category_mode, values: payload.categories };
  return { mode: payload.asin_mode, values: payload.asins };
}

function withDimension(
  payload: AnalysisPlanPayload,
  key: string,
  mode: PlanSelectionMode,
  values: string[],
): AnalysisPlanPayload {
  if (key === "product_level") return { ...payload, product_level_mode: mode, product_levels: values };
  if (key === "life_cycle") return { ...payload, life_cycle_mode: mode, life_cycles: values };
  if (key === "operator") return { ...payload, operator_mode: mode, operators: values };
  if (key === "category") return { ...payload, category_mode: mode, categories: values };
  return { ...payload, asin_mode: mode, asins: values };
}

function modeOptions(key: string, options: PlanOptions): string[] {
  if (key === "product_level") return options.product_levels;
  if (key === "life_cycle") return options.life_cycles;
  if (key === "operator") return options.operators;
  if (key === "category") return options.categories;
  return [];
}

function ModeControl({ value, onChange }: { value: PlanSelectionMode; onChange: (mode: PlanSelectionMode) => void }) {
  return (
    <div className="inline-flex p-0.5 rounded-lg" style={{ backgroundColor: "var(--bg-tertiary)" }}>
      {(["all", "multiple", "single"] as const).map(mode => (
        <button key={mode} type="button" onClick={() => onChange(mode)}
          className="px-2.5 py-1 rounded-md text-xs font-medium"
          style={{
            backgroundColor: value === mode ? "var(--bg-secondary)" : "transparent",
            color: value === mode ? "var(--text-primary)" : "var(--text-tertiary)",
            boxShadow: value === mode ? "0 1px 4px rgba(15,23,42,.12)" : "none",
          }}>
          {MODE_LABELS[mode]}
        </button>
      ))}
    </div>
  );
}

function AsinSelector({
  mode,
  values,
  filter,
  onChange,
}: {
  mode: PlanSelectionMode;
  values: string[];
  filter: PlanAsinFilterPayload;
  onChange: (values: string[]) => void;
}) {
  const [keywordInput, setKeywordInput] = useState("");
  const [keyword, setKeyword] = useState("");
  const [results, setResults] = useState<PlanAsinCandidate[]>([]);
  const [remaining, setRemaining] = useState<number | null>(null);
  const [searching, setSearching] = useState(false);
  const [manual, setManual] = useState("");
  const [showCandidates, setShowCandidates] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [chipsExpanded, setChipsExpanded] = useState(false);
  const [chipsOverflow, setChipsOverflow] = useState(false);
  const chipsRef = useRef<HTMLDivElement | null>(null);
  const selectedKey = values.join(",");
  const filterKey = JSON.stringify(filter);

  const loadCandidates = useCallback(async () => {
    if (mode === "all") return;
    setSearching(true);
    setError(null);
    try {
      const result = await api.plans.asinCandidates({
        ...filter,
        keyword: keyword || undefined,
        exclude_asins: values,
        limit: 30,
      });
      setResults(result.items);
      setRemaining(result.total);
    } catch (reason) {
      setResults([]);
      setRemaining(null);
      setError(reason instanceof Error ? reason.message : "搜索剩余 ASIN 失败");
    } finally {
      setSearching(false);
    }
  }, [filterKey, keyword, mode, selectedKey]);

  useEffect(() => {
    void loadCandidates();
  }, [loadCandidates]);

  useEffect(() => {
    setChipsExpanded(false);
    const frame = requestAnimationFrame(() => {
      const element = chipsRef.current;
      setChipsOverflow(Boolean(element && element.scrollHeight > element.clientHeight + 1));
    });
    return () => cancelAnimationFrame(frame);
  }, [selectedKey]);

  useEffect(() => {
    const element = chipsRef.current;
    if (!element || chipsExpanded || typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(() => {
      setChipsOverflow(element.scrollHeight > element.clientHeight + 1);
    });
    observer.observe(element);
    return () => observer.disconnect();
  }, [chipsExpanded, selectedKey]);

  const choose = (asin: string) => {
    if (mode === "single") onChange([asin]);
    else if (values.includes(asin)) onChange(values.filter(value => value !== asin));
    else onChange([...values, asin]);
  };
  const addManual = () => {
    const items = manual.split(/[\s,，;；]+/).map(value => value.trim().toUpperCase()).filter(Boolean);
    if (!items.length) return;
    onChange(mode === "single" ? [items[0]] : Array.from(new Set([...values, ...items])));
    setManual("");
  };

  if (mode === "all") {
    return <p className="text-xs mt-3" style={{ color: "var(--text-tertiary)" }}>全选：当前及未来匹配其他维度条件的全部在售 ASIN。</p>;
  }
  return (
    <div className="mt-3 rounded-xl p-3" style={{ backgroundColor: "var(--bg-primary)", border: "1px solid var(--border-color)" }}>
      <div className="flex flex-wrap items-center gap-2 mb-3">
        <span className="text-xs" style={{ color: "var(--text-tertiary)" }}>
          {remaining == null ? "按前面维度计算剩余候选" : `前面维度匹配的剩余 ASIN：${remaining} 个`}
        </span>
        <button type="button" onClick={() => setShowCandidates(true)}
          className="ml-auto px-3 py-1.5 rounded-lg text-xs font-semibold"
          style={{ backgroundColor: "rgba(37,99,235,.10)", color: "var(--accent-blue)", border: "1px solid rgba(37,99,235,.24)" }}>
          快速多选 · ASIN 可选列表
        </button>
      </div>
      {values.length > 0 && (
        <div className="mb-3">
          <div
            ref={chipsRef}
            className="flex flex-wrap gap-1.5 overflow-hidden"
            style={{
              maxHeight: chipsExpanded ? "none" : 54,
              overflowY: chipsExpanded ? "visible" : "hidden",
            }}
          >
            {values.map(asin => (
              <button key={asin} type="button" onClick={() => choose(asin)}
                className="px-2 py-1 rounded-md text-xs font-mono flex items-center gap-1"
                style={{ backgroundColor: "rgba(37,99,235,.10)", color: "var(--accent-blue)" }}>
                {asin} <span aria-hidden>×</span>
              </button>
            ))}
          </div>
          {chipsOverflow && (
            <button type="button"
              onClick={() => setChipsExpanded(previous => !previous)}
              className="mt-1.5 px-2.5 py-1 rounded-md text-xs font-medium"
              style={{ backgroundColor: "var(--bg-tertiary)", color: "var(--accent-blue)" }}>
              {chipsExpanded ? "收起已选 ASIN" : `展开全部（已选 ${values.length} 个）`}
            </button>
          )}
        </div>
      )}
      <div className="flex flex-wrap gap-2 mb-3">
        <input value={keywordInput} onChange={event => setKeywordInput(event.target.value)}
          onKeyDown={event => {
            if (event.key === "Enter") {
              event.preventDefault();
              setKeyword(keywordInput.trim());
            }
          }}
          placeholder="在前面的筛选范围中搜索 ASIN / 品名"
          className="flex-1 min-w-[180px] px-3 py-1.5 rounded-lg text-sm"
          style={{ backgroundColor: "var(--bg-secondary)", border: "1px solid var(--border-color)", color: "var(--text-primary)" }} />
        <button type="button" onClick={() => setKeyword(keywordInput.trim())} disabled={searching}
          className="px-3 py-1.5 rounded-lg text-xs font-medium"
          style={{ backgroundColor: "var(--bg-tertiary)", color: "var(--text-primary)" }}>
          {searching ? "搜索中" : "搜索 ASIN"}
        </button>
      </div>
      {error && <p className="text-xs mb-2" style={{ color: "var(--accent-red)" }}>{error}</p>}
      {results.length > 0 && (
        <div className="max-h-40 overflow-y-auto rounded-lg mb-3" style={{ backgroundColor: "var(--bg-secondary)" }}>
          {results.map(item => {
            const selected = values.includes(item.asin);
            return (
              <button key={item.asin} type="button" onClick={() => choose(item.asin)}
                className="w-full text-left px-3 py-2 flex items-center gap-3 border-b last:border-b-0"
                style={{ borderColor: "var(--border-color)", backgroundColor: selected ? "rgba(16,185,129,.08)" : "transparent" }}>
                <span className="w-4 text-center" style={{ color: selected ? "var(--accent-green)" : "var(--text-tertiary)" }}>
                  {selected ? "✓" : "+"}
                </span>
                <span className="font-mono text-xs">{item.asin}</span>
                <span className="text-xs truncate" style={{ color: "var(--text-secondary)" }}>{item.product_name}</span>
                <span className="ml-auto text-[10px]" style={{ color: "var(--text-tertiary)" }}>
                  {item.product_level || "-"} · {item.life_cycle || "未知"}
                </span>
              </button>
            );
          })}
        </div>
      )}
      {!searching && !results.length && !error && (
        <p className="text-xs mb-3 px-2 py-3 rounded-lg" style={{ color: "var(--text-tertiary)", backgroundColor: "var(--bg-tertiary)" }}>
          当前条件下没有更多可选 ASIN，可调整前面的产品等级、生命周期、负责人或分类。
        </p>
      )}
      <div className="flex flex-wrap gap-2">
        <input value={manual} onChange={event => setManual(event.target.value)}
          onKeyDown={event => { if (event.key === "Enter") { event.preventDefault(); addManual(); } }}
          placeholder={mode === "single" ? "也可直接填写一个 ASIN" : "粘贴多个 ASIN，逗号/空格分隔"}
          className="flex-1 min-w-[220px] px-3 py-1.5 rounded-lg text-sm font-mono"
          style={{ backgroundColor: "var(--bg-secondary)", border: "1px solid var(--border-color)", color: "var(--text-primary)" }} />
        <button type="button" onClick={addManual}
          className="px-3 py-1.5 rounded-lg text-xs font-medium"
          style={{ backgroundColor: "rgba(16,185,129,.10)", color: "var(--accent-green)" }}>
          添加 ASIN
        </button>
      </div>
      <AsinCandidateModal
        open={showCandidates}
        mode={mode}
        filter={filter}
        initialSelected={values}
        onClose={() => setShowCandidates(false)}
        onApply={onChange}
      />
    </div>
  );
}

function PlanEditor({
  open,
  plan,
  options,
  onClose,
  onSaved,
}: {
  open: boolean;
  plan: AnalysisPlan | null;
  options: PlanOptions;
  onClose: () => void;
  onSaved: (message: string) => void;
}) {
  const { user } = useAuth();
  const [payload, setPayload] = useState<AnalysisPlanPayload>(EMPTY_PAYLOAD);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const asinFilter = useMemo<PlanAsinFilterPayload>(() => ({
    product_level_mode: payload.product_level_mode,
    product_levels: payload.product_levels,
    life_cycle_mode: payload.life_cycle_mode,
    life_cycles: payload.life_cycles,
    operator_mode: payload.operator_mode,
    operators: payload.operators,
    category_mode: payload.category_mode,
    categories: payload.categories,
  }), [
    payload.product_level_mode,
    payload.product_levels,
    payload.life_cycle_mode,
    payload.life_cycles,
    payload.operator_mode,
    payload.operators,
    payload.category_mode,
    payload.categories,
  ]);

  useEffect(() => {
    if (!open) return;
    setError(null);
    if (!plan) {
      setPayload({ ...EMPTY_PAYLOAD });
      return;
    }
    setPayload({
      name: plan.name,
      product_level_mode: plan.dimensions.product_level.mode,
      product_levels: plan.dimensions.product_level.values,
      life_cycle_mode: plan.dimensions.life_cycle.mode,
      life_cycles: plan.dimensions.life_cycle.values,
      operator_mode: plan.dimensions.operator.mode,
      operators: plan.dimensions.operator.values,
      category_mode: plan.dimensions.category.mode,
      categories: plan.dimensions.category.values,
      asin_mode: plan.dimensions.asin.mode,
      asins: plan.dimensions.asin.values,
      with_daily_report: plan.with_daily_report,
      with_board_image: plan.with_board_image,
    });
  }, [open, plan]);

  const setMode = (key: string, nextMode: PlanSelectionMode) => {
    const current = dimensionPayloadValue(payload, key);
    let values = nextMode === "all" ? [] : current.values;
    if (nextMode === "single" && values.length > 1) values = values.slice(0, 1);
    setPayload(previous => withDimension(previous, key, nextMode, values));
  };
  const toggleValue = (key: string, value: string) => {
    const current = dimensionPayloadValue(payload, key);
    let values: string[];
    if (current.mode === "single") values = [value];
    else if (current.values.includes(value)) values = current.values.filter(item => item !== value);
    else values = [...current.values, value];
    setPayload(previous => withDimension(previous, key, current.mode, values));
  };
  const save = async () => {
    if (!payload.name.trim()) {
      setError("请填写方案名称");
      return;
    }
    setSaving(true);
    setError(null);
    try {
      const body = { ...payload, operator: user?.display_name || user?.username || undefined };
      if (plan) await api.plans.update(plan.id, body);
      else await api.plans.create(body);
      onSaved(plan ? "方案已更新" : "方案已创建");
      onClose();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "保存方案失败");
    } finally {
      setSaving(false);
    }
  };

  if (!open) return null;
  return (
    <div className="fixed inset-0 z-[65] flex items-center justify-center p-4"
      style={{ backgroundColor: "rgba(15,23,42,.58)", backdropFilter: "blur(4px)" }}
      onClick={onClose}>
      <div className="card w-full max-w-4xl max-h-[94vh] overflow-y-auto"
        style={{ backgroundColor: "var(--bg-secondary)" }}
        onClick={event => event.stopPropagation()}>
        <div className="flex items-start justify-between gap-4 mb-5">
          <div>
            <p className="text-xs font-semibold tracking-[.18em] uppercase" style={{ color: "var(--accent-green)" }}>
              Analysis Plan
            </p>
            <h2 className="text-xl font-bold mt-1">{plan ? "编辑方案" : "创建方案"}</h2>
            <p className="text-xs mt-1" style={{ color: "var(--text-tertiary)" }}>
              每个维度独立选择全选、多选或单选；维度之间取交集，最终解析为任务可用 ASIN 集合。
            </p>
          </div>
          <button type="button" onClick={onClose} disabled={saving}
            className="w-8 h-8 rounded-lg text-lg"
            style={{ backgroundColor: "var(--bg-tertiary)", color: "var(--text-secondary)" }}>×</button>
        </div>

        <label className="block text-sm mb-5">
          <span className="block mb-1.5 font-medium">方案名称</span>
          <input value={payload.name} onChange={event => setPayload(previous => ({ ...previous, name: event.target.value }))}
            maxLength={120} placeholder="例如：S/A 级增长期重点补货方案"
            className="w-full px-3 py-2.5 rounded-lg"
            style={{ backgroundColor: "var(--bg-tertiary)", border: "1px solid var(--border-color)", color: "var(--text-primary)" }} />
        </label>

        <div className="space-y-4">
          {DIMENSIONS.map(dimension => {
            const current = dimensionPayloadValue(payload, dimension.key);
            const candidates = modeOptions(dimension.key, options);
            return (
              <div key={dimension.key} className="rounded-xl p-4" style={{ backgroundColor: "var(--bg-primary)", border: "1px solid var(--border-color)" }}>
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <span className="text-sm font-semibold">{dimension.label}</span>
                    <span className="ml-2 text-[11px]" style={{ color: "var(--text-tertiary)" }}>
                      {current.mode === "all" ? "不限制" : `已选 ${current.values.length} 项`}
                    </span>
                  </div>
                  <ModeControl value={current.mode} onChange={mode => setMode(dimension.key, mode)} />
                </div>
                {dimension.key === "asin" ? (
                  <AsinSelector mode={current.mode} values={current.values} filter={asinFilter}
                    onChange={values => setPayload(previous => withDimension(previous, dimension.key, current.mode, values))} />
                ) : current.mode !== "all" && (
                  <div className="flex flex-wrap gap-2 mt-3 max-h-44 overflow-y-auto">
                    {candidates.map(value => {
                      const active = current.values.includes(value);
                      return (
                        <button key={value} type="button" onClick={() => toggleValue(dimension.key, value)}
                          className="px-2.5 py-1 rounded-lg text-xs"
                          style={{
                            backgroundColor: active ? "rgba(37,99,235,.12)" : "var(--bg-tertiary)",
                            color: active ? "var(--accent-blue)" : "var(--text-secondary)",
                            border: `1px solid ${active ? "rgba(37,99,235,.35)" : "transparent"}`,
                            fontWeight: active ? 600 : 400,
                          }}>
                          {value}
                        </button>
                      );
                    })}
                    {!candidates.length && <span className="text-xs" style={{ color: "var(--text-tertiary)" }}>暂无可选值</span>}
                  </div>
                )}
              </div>
            );
          })}
        </div>

        <div className="rounded-xl p-4 mt-4 flex flex-wrap gap-6" style={{ backgroundColor: "var(--bg-primary)", border: "1px solid var(--border-color)" }}>
          <label className="flex items-center gap-2 cursor-pointer text-sm">
            <input type="checkbox" checked={payload.with_daily_report}
              onChange={event => setPayload(previous => ({
                ...previous,
                with_daily_report: event.target.checked,
                with_board_image: event.target.checked ? previous.with_board_image : false,
              }))} />
            生成并推送日报
          </label>
          <label className="flex items-center gap-2 cursor-pointer text-sm" style={{ opacity: payload.with_daily_report ? 1 : .45 }}>
            <input type="checkbox" disabled={!payload.with_daily_report} checked={payload.with_board_image}
              onChange={event => setPayload(previous => ({ ...previous, with_board_image: event.target.checked }))} />
            附带推送方案大屏大图
          </label>
        </div>

        {error && <div className="rounded-lg px-3 py-2 text-sm mt-4" style={{ color: "var(--accent-red)", backgroundColor: "rgba(239,68,68,.08)" }}>{error}</div>}
        <div className="flex justify-end gap-2 mt-5">
          <button type="button" onClick={onClose} disabled={saving}
            className="px-4 py-2 rounded-lg text-sm"
            style={{ backgroundColor: "var(--bg-tertiary)", color: "var(--text-secondary)" }}>取消</button>
          <button type="button" onClick={save} disabled={saving}
            className="px-5 py-2 rounded-lg text-sm font-semibold text-white disabled:opacity-45"
            style={{ background: "linear-gradient(135deg, var(--accent-green), #0f766e)" }}>
            {saving ? "保存中..." : "保存方案"}
          </button>
        </div>
      </div>
    </div>
  );
}

export default function PlanHallPage() {
  const router = useRouter();
  const { can } = useAuth();
  const canManage = can("func.plan.manage");
  const canExecute = can("func.calc.task_hall");
  const [plans, setPlans] = useState<AnalysisPlan[]>([]);
  const [options, setOptions] = useState<PlanOptions>({
    product_levels: ["S", "A", "B", "C", "D"],
    life_cycles: ["启动期", "增长期", "热卖期", "成熟期", "下降期", "未知"],
    operators: [],
    categories: [],
  });
  const [loading, setLoading] = useState(true);
  const [keyword, setKeyword] = useState("");
  const [editing, setEditing] = useState<AnalysisPlan | null | undefined>(undefined);
  const [viewing, setViewing] = useState<AnalysisPlan | null>(null);
  const [taskPlanId, setTaskPlanId] = useState<number | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [planResult, planOptions] = await Promise.all([api.plans.list(), api.plans.options()]);
      setPlans(planResult.items);
      setOptions(planOptions);
      setError(null);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "加载方案失败");
    } finally {
      setLoading(false);
    }
  }, []);
  useEffect(() => { void load(); }, [load]);

  const shown = useMemo(() => {
    const text = keyword.trim().toLowerCase();
    if (!text) return plans;
    return plans.filter(plan => plan.name.toLowerCase().includes(text));
  }, [keyword, plans]);

  const stats = useMemo(() => ({
    total: plans.length,
    asins: plans.reduce((sum, plan) => sum + plan.asin_count, 0),
    reported: plans.filter(plan => plan.last_analyzed_at).length,
    push: plans.filter(plan => plan.with_daily_report).length,
  }), [plans]);

  const remove = async (plan: AnalysisPlan) => {
    if (!window.confirm(`确认删除方案「${plan.name}」？历史方案报告也会同时删除。`)) return;
    try {
      const result = await api.plans.remove(plan.id);
      setNotice(result.message);
      await load();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "删除方案失败");
    }
  };

  return (
    <div>
      <div className="rounded-2xl p-5 sm:p-6 mb-5 overflow-hidden relative"
        style={{ background: "linear-gradient(120deg, rgba(15,118,110,.16), rgba(37,99,235,.14), rgba(245,158,11,.07))", border: "1px solid var(--border-color)" }}>
        <div className="absolute -right-8 -top-12 w-52 h-52 rounded-full" style={{ background: "radial-gradient(circle, rgba(37,99,235,.18), transparent 68%)" }} />
        <div className="relative flex flex-wrap items-start justify-between gap-4">
          <div>
            <p className="text-xs font-semibold tracking-[.22em] uppercase" style={{ color: "var(--accent-blue)" }}>Analysis Studio</p>
            <h1 className="text-3xl font-bold mt-1">方案大厅</h1>
            <p className="text-sm mt-2 max-w-2xl" style={{ color: "var(--text-secondary)" }}>
              自定义单/多 ASIN 分析范围，让方案成为任务大厅创建任务和结果筛选的统一口径。
            </p>
          </div>
          <div className="flex gap-2">
            <button type="button" onClick={() => setTaskPlanId(plans[0]?.id ?? null)} disabled={!canExecute || !plans.length}
              className="px-4 py-2 rounded-xl text-sm font-medium disabled:opacity-45"
              style={{ backgroundColor: "var(--bg-secondary)", color: "var(--accent-blue)", border: "1px solid var(--border-color)" }}>
              按方案创建任务
            </button>
            <button type="button" onClick={() => setEditing(null)} disabled={!canManage}
              className="px-5 py-2 rounded-xl text-sm font-semibold text-white disabled:opacity-45"
              style={{ background: "linear-gradient(135deg, #0f766e, var(--accent-blue))" }}>
              + 创建方案
            </button>
          </div>
        </div>
      </div>

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 mb-5">
        {[
          ["方案总数", stats.total, "个"],
          ["覆盖 ASIN", stats.asins, "个次"],
          ["已分析方案", stats.reported, "个"],
          ["自动推送日报", stats.push, "个"],
        ].map(([label, value, unit]) => (
          <div key={String(label)} className="card">
            <p className="text-xs" style={{ color: "var(--text-tertiary)" }}>{label}</p>
            <p className="text-2xl font-bold mt-1">{value}<span className="text-xs font-normal ml-1" style={{ color: "var(--text-tertiary)" }}>{unit}</span></p>
          </div>
        ))}
      </div>

      {error && <div className="card mb-4" style={{ borderLeft: "4px solid var(--accent-red)", color: "var(--accent-red)" }}>{error}</div>}
      {notice && <div className="card mb-4" style={{ borderLeft: "4px solid var(--accent-green)" }}>{notice}</div>}

      <div className="card mb-4 flex flex-wrap items-center gap-3">
        <div>
          <h2 className="text-lg font-semibold">方案列表</h2>
          <p className="text-xs mt-0.5" style={{ color: "var(--text-tertiary)" }}>共 {shown.length} 个方案，更新时间和分析状态一目了然</p>
        </div>
        <input value={keyword} onChange={event => setKeyword(event.target.value)}
          placeholder="搜索方案名称"
          className="ml-auto px-3 py-1.5 rounded-lg text-sm min-w-[210px]"
          style={{ backgroundColor: "var(--bg-tertiary)", border: "1px solid var(--border-color)", color: "var(--text-primary)" }} />
        <button type="button" onClick={() => void load()} disabled={loading}
          className="px-3 py-1.5 rounded-lg text-sm"
          style={{ backgroundColor: "var(--bg-tertiary)", color: "var(--text-secondary)" }}>
          {loading ? "刷新中" : "刷新"}
        </button>
      </div>

      <div className="data-table-wrap">
        <table className="data-table data-table-striped">
          <thead>
            <tr>
              <th className="text-left">方案</th>
              <th className="text-left">方案范围</th>
              <th className="text-right">ASIN 数</th>
              <th className="text-center">自动日报</th>
              <th className="text-left">创建 / 更新时间</th>
              <th className="text-left">人员</th>
              <th className="text-left">最后分析</th>
              <th className="text-right">操作</th>
            </tr>
          </thead>
          <tbody>
            {shown.map(plan => (
              <tr key={plan.id}>
                <td className="min-w-[180px]">
                  <div className="font-semibold">{plan.name}</div>
                  <div className="text-[11px] font-mono mt-0.5" style={{ color: "var(--text-tertiary)" }}>PLAN-{String(plan.id).padStart(4, "0")}</div>
                </td>
                <td className="min-w-[320px]">
                  <div className="flex flex-wrap gap-1.5">
                    {DIMENSIONS.slice(0, 4).map(dimension => (
                      <span key={dimension.key} className="px-2 py-0.5 rounded-md text-[11px] max-w-[220px] truncate"
                        title={dimensionText(plan, dimension.key)}
                        style={{ backgroundColor: "var(--bg-tertiary)", color: "var(--text-secondary)" }}>
                        {dimension.label}：{dimensionText(plan, dimension.key)}
                      </span>
                    ))}
                    {plan.dimensions.asin.mode !== "all" && (
                      <span className="px-2 py-0.5 rounded-md text-[11px]" style={{ backgroundColor: "rgba(37,99,235,.10)", color: "var(--accent-blue)" }}>
                        ASIN：{dimensionText(plan, "asin")}
                      </span>
                    )}
                  </div>
                </td>
                <td className="text-right font-mono font-semibold">{plan.asin_count}</td>
                <td className="text-center">
                  <div className="text-xs font-medium" style={{ color: plan.with_daily_report ? "var(--accent-green)" : "var(--text-tertiary)" }}>
                    {plan.with_daily_report ? "日报" : "不推送"}
                  </div>
                  <div className="text-[10px]" style={{ color: "var(--text-tertiary)" }}>{plan.with_board_image ? "+ 大屏大图" : "不带图"}</div>
                </td>
                <td className="text-xs whitespace-nowrap">
                  <div>建 {fmtTime(plan.created_at)}</div>
                  <div style={{ color: "var(--text-tertiary)" }}>改 {fmtTime(plan.updated_at)}</div>
                </td>
                <td className="text-xs">
                  <div>建 {plan.created_by || "-"}</div>
                  <div style={{ color: "var(--text-tertiary)" }}>编 {plan.updated_by || "-"}</div>
                </td>
                <td className="text-xs whitespace-nowrap">{fmtTime(plan.last_analyzed_at)}</td>
                <td className="text-right whitespace-nowrap">
                  <div className="inline-flex gap-1">
                    <button type="button" onClick={() => setEditing(plan)} disabled={!canManage}
                      className="px-2 py-1 rounded-md text-[11px] disabled:opacity-40"
                      style={{ backgroundColor: "var(--bg-tertiary)", color: "var(--text-primary)" }}>编辑</button>
                    <button type="button" onClick={() => void remove(plan)} disabled={!canManage}
                      className="px-2 py-1 rounded-md text-[11px] disabled:opacity-40"
                      style={{ backgroundColor: "rgba(239,68,68,.08)", color: "var(--accent-red)" }}>删除</button>
                    <button type="button" onClick={() => setViewing(plan)}
                      className="px-2 py-1 rounded-md text-[11px]"
                      style={{ backgroundColor: "var(--bg-tertiary)", color: "var(--text-secondary)" }}>查看</button>
                    <button type="button" onClick={() => router.push(`/plans/${plan.id}`)}
                      className="px-2 py-1 rounded-md text-[11px] font-medium text-white"
                      style={{ backgroundColor: "var(--accent-blue)" }}>分析详情</button>
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {!loading && !shown.length && (
          <div className="text-center py-14">
            <p className="text-4xl mb-2">🧩</p>
            <p className="text-sm" style={{ color: "var(--text-tertiary)" }}>暂无方案，创建第一个自定义分析方案</p>
          </div>
        )}
      </div>

      <PlanEditor
        open={editing !== undefined}
        plan={editing || null}
        options={options}
        onClose={() => setEditing(undefined)}
        onSaved={message => { setNotice(message); void load(); }}
      />
      <PlanTaskModal
        open={taskPlanId !== null}
        initialPlanId={taskPlanId}
        onClose={() => setTaskPlanId(null)}
        onCreated={message => { setNotice(message); }}
      />

      {viewing && (
        <div className="fixed inset-0 z-[60] flex items-center justify-center p-4"
          style={{ backgroundColor: "rgba(15,23,42,.55)" }} onClick={() => setViewing(null)}>
          <div className="card w-full max-w-2xl" style={{ backgroundColor: "var(--bg-secondary)" }} onClick={event => event.stopPropagation()}>
            <div className="flex justify-between gap-4 mb-4">
              <div>
                <h3 className="text-lg font-semibold">{viewing.name}</h3>
                <p className="text-xs mt-1" style={{ color: "var(--text-tertiary)" }}>{viewing.asin_count} 个 ASIN · 方案 ID {viewing.id}</p>
              </div>
              <button type="button" onClick={() => setViewing(null)} className="w-8 h-8 rounded-lg"
                style={{ backgroundColor: "var(--bg-tertiary)" }}>×</button>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              {DIMENSIONS.map(dimension => (
                <div key={dimension.key} className="rounded-lg p-3" style={{ backgroundColor: "var(--bg-tertiary)" }}>
                  <div className="text-xs font-semibold mb-1">{dimension.label}</div>
                  <div className="text-sm break-words">{dimensionText(viewing, dimension.key)}</div>
                </div>
              ))}
            </div>
            <div className="grid grid-cols-2 gap-3 mt-3 text-xs" style={{ color: "var(--text-secondary)" }}>
              <p>创建：{fmtTime(viewing.created_at)} · {viewing.created_by || "-"}</p>
              <p>更新：{fmtTime(viewing.updated_at)} · {viewing.updated_by || "-"}</p>
              <p>最后分析：{fmtTime(viewing.last_analyzed_at)}</p>
              <p>日报推送：{viewing.with_daily_report ? "是" : "否"} · 大屏图：{viewing.with_board_image ? "是" : "否"}</p>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
