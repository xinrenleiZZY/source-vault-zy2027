"use client";

import { useCallback, useEffect, useState } from "react";
import { api, type AnalysisPlan } from "@/lib/api";
import { useAuth } from "@/lib/auth";

interface Props {
  open: boolean;
  initialPlanId?: number | null;
  onClose: () => void;
  onCreated?: (message: string) => void;
}

function estimateText(seconds: number, asinCount: number): string {
  const minutes = Math.max(1, Math.ceil(seconds / 60));
  return `${asinCount} 个 ASIN，预计约 ${minutes} 分钟（5 路并发计算，不含外部数据同步等待）`;
}

export default function PlanTaskModal({ open, initialPlanId, onClose, onCreated }: Props) {
  const { user } = useAuth();
  const [plans, setPlans] = useState<AnalysisPlan[]>([]);
  const [planId, setPlanId] = useState<number | null>(initialPlanId ?? null);
  const [mode, setMode] = useState<"immediate" | "scheduled">("immediate");
  const [runAt, setRunAt] = useState("");
  const [estimate, setEstimate] = useState<{ asin_count: number; estimated_seconds: number } | null>(null);
  const [withReport, setWithReport] = useState(true);
  const [withImage, setWithImage] = useState(false);
  const [loading, setLoading] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    setLoading(true);
    api.plans
      .list()
      .then(result => {
        setPlans(result.items);
        setPlanId(previous => {
          if (initialPlanId) return initialPlanId;
          if (previous && result.items.some(plan => plan.id === previous)) return previous;
          return result.items[0]?.id ?? null;
        });
      })
      .catch(reason => setError(reason instanceof Error ? reason.message : "加载方案失败"))
      .finally(() => setLoading(false));
  }, [open, initialPlanId]);

  useEffect(() => {
    const selected = plans.find(plan => plan.id === planId);
    if (!selected) return;
    setWithReport(selected.with_daily_report);
    setWithImage(selected.with_board_image);
    setEstimate(null);
    api.plans
      .estimate(selected.id)
      .then(value => setEstimate({ asin_count: value.asin_count, estimated_seconds: value.estimated_seconds }))
      .catch(() => setEstimate({ asin_count: selected.asin_count, estimated_seconds: Math.max(15, selected.asin_count * 2.5) }));
  }, [planId, plans]);

  const submit = useCallback(async () => {
    if (!planId) {
      setError("请选择方案");
      return;
    }
    if (mode === "scheduled" && !runAt) {
      setError("请选择定时执行时间");
      return;
    }
    setSubmitting(true);
    setError(null);
    try {
      const result = await api.plans.createTask(planId, {
        mode,
        run_at: mode === "scheduled" ? runAt : undefined,
        operator: user?.display_name || user?.username || undefined,
        with_daily_report: withReport,
        with_board_image: withReport && withImage,
      });
      onCreated?.(result.message);
      onClose();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "创建方案任务失败");
    } finally {
      setSubmitting(false);
    }
  }, [mode, onClose, onCreated, planId, runAt, user, withImage, withReport]);

  if (!open) return null;
  const selected = plans.find(plan => plan.id === planId);

  return (
    <div className="fixed inset-0 z-[70] flex items-center justify-center p-4"
      style={{ backgroundColor: "rgba(15,23,42,.58)", backdropFilter: "blur(4px)" }}
      onClick={onClose}>
      <div className="card w-full max-w-2xl max-h-[92vh] overflow-y-auto"
        style={{ backgroundColor: "var(--bg-secondary)" }}
        onClick={event => event.stopPropagation()}>
        <div className="flex items-start justify-between gap-4 mb-5">
          <div>
            <p className="text-xs font-semibold tracking-[.18em] uppercase" style={{ color: "var(--accent-blue)" }}>
              Plan Task Builder
            </p>
            <h2 className="text-xl font-bold mt-1">按方案创建任务</h2>
            <p className="text-xs mt-1" style={{ color: "var(--text-tertiary)" }}>
              任务会先解析方案中的精确 ASIN 集合，再执行分析并生成当日方案报告。
            </p>
          </div>
          <button type="button" onClick={onClose} disabled={submitting}
            className="w-8 h-8 rounded-lg text-lg"
            style={{ backgroundColor: "var(--bg-tertiary)", color: "var(--text-secondary)" }}>×</button>
        </div>

        <label className="block text-sm mb-4">
          <span className="block mb-1.5 font-medium">选择方案</span>
          <select value={planId ?? ""} onChange={event => setPlanId(Number(event.target.value) || null)}
            className="w-full px-3 py-2 rounded-lg"
            style={{ backgroundColor: "var(--bg-tertiary)", border: "1px solid var(--border-color)", color: "var(--text-primary)" }}>
            {!plans.length && <option value="">{loading ? "加载中..." : "暂无可用方案"}</option>}
            {plans.map(plan => <option key={plan.id} value={plan.id}>{plan.name}（{plan.asin_count} 个 ASIN）</option>)}
          </select>
        </label>

        {selected && (
          <div className="rounded-xl p-4 mb-4" style={{ background: "linear-gradient(135deg, rgba(37,99,235,.10), rgba(16,185,129,.08))", border: "1px solid var(--border-color)" }}>
            <div className="flex flex-wrap items-center gap-2 mb-2">
              <span className="text-sm font-semibold">{selected.name}</span>
              <span className="px-2 py-0.5 rounded-full text-[11px]" style={{ backgroundColor: "var(--bg-tertiary)", color: "var(--text-secondary)" }}>
                {selected.asin_count} 个 ASIN
              </span>
            </div>
            <p className="text-xs" style={{ color: "var(--text-secondary)" }}>
              {estimate ? estimateText(estimate.estimated_seconds, estimate.asin_count) : "正在评估运行时间..."}
            </p>
          </div>
        )}

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 mb-4">
          {([
            ["immediate", "立即执行", "提交后直接进入执行队列"],
            ["scheduled", "定时执行", "由独立调度服务在指定时间运行"],
          ] as const).map(([value, label, hint]) => (
            <button key={value} type="button" onClick={() => setMode(value)}
              className="text-left rounded-xl p-4"
              style={{
                border: `1px solid ${mode === value ? "var(--accent-blue)" : "var(--border-color)"}`,
                backgroundColor: mode === value ? "rgba(37,99,235,.08)" : "var(--bg-tertiary)",
              }}>
              <div className="font-semibold text-sm">{label}</div>
              <div className="text-xs mt-1" style={{ color: "var(--text-tertiary)" }}>{hint}</div>
            </button>
          ))}
        </div>

        {mode === "scheduled" && (
          <label className="block text-sm mb-4">
            <span className="block mb-1.5 font-medium">执行时间</span>
            <input type="datetime-local" value={runAt} onChange={event => setRunAt(event.target.value)}
              className="w-full px-3 py-2 rounded-lg"
              style={{ backgroundColor: "var(--bg-tertiary)", border: "1px solid var(--border-color)", color: "var(--text-primary)" }} />
          </label>
        )}

        <div className="flex flex-wrap gap-5 mb-5 text-sm">
          <label className="flex items-center gap-2 cursor-pointer">
            <input type="checkbox" checked={withReport} onChange={event => setWithReport(event.target.checked)} />
            生成并推送方案日报
          </label>
          <label className="flex items-center gap-2 cursor-pointer" style={{ opacity: withReport ? 1 : .45 }}>
            <input type="checkbox" disabled={!withReport} checked={withImage}
              onChange={event => setWithImage(event.target.checked)} />
            附带推送方案大屏大图
          </label>
        </div>

        {error && <div className="rounded-lg px-3 py-2 text-sm mb-4" style={{ color: "var(--accent-red)", backgroundColor: "rgba(239,68,68,.08)" }}>{error}</div>}

        <div className="flex justify-end gap-2">
          <button type="button" onClick={onClose} disabled={submitting}
            className="px-4 py-2 rounded-lg text-sm"
            style={{ backgroundColor: "var(--bg-tertiary)", color: "var(--text-secondary)" }}>取消</button>
          <button type="button" onClick={submit} disabled={submitting || loading || !planId}
            className="px-5 py-2 rounded-lg text-sm font-semibold text-white disabled:opacity-45"
            style={{ background: "linear-gradient(135deg, var(--accent-blue), #0f766e)" }}>
            {submitting ? "提交中..." : mode === "scheduled" ? "登记定时任务" : "立即执行"}
          </button>
        </div>
      </div>
    </div>
  );
}
