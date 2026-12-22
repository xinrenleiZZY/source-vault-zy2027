"use client";

import { Fragment, useCallback, useEffect, useMemo, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import {
  api,
  type AnalysisPlan,
  type AnalysisPlanReport,
  type CalculationResult,
  type DailyAlert,
} from "@/lib/api";
import { useAuth } from "@/lib/auth";
import PlanTaskModal from "@/components/PlanTaskModal";

const LEVEL_STYLE: Record<string, { bg: string; color: string }> = {
  "立即采购": { bg: "rgba(245,158,11,.14)", color: "#b45309" },
  "观察": { bg: "rgba(37,99,235,.12)", color: "#1d4ed8" },
  "暂停": { bg: "rgba(100,116,139,.12)", color: "#475569" },
  "暂无结果": { bg: "rgba(148,163,184,.12)", color: "#64748b" },
};

const ALERT_STYLE: Record<string, { bg: string; color: string }> = {
  "立即采购": { bg: "rgba(245,158,11,.14)", color: "#b45309" },
  "观察": { bg: "rgba(37,99,235,.12)", color: "#1d4ed8" },
  "断货风险": { bg: "rgba(239,68,68,.12)", color: "#dc2626" },
};

function fmtTime(value: string | null | undefined): string {
  return value ? value.replace("T", " ").slice(0, 16) : "-";
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return value !== null && typeof value === "object" && !Array.isArray(value);
}

function structuredText(value: unknown): string {
  if (value === null || value === undefined) return "-";
  if (typeof value === "string") return value.trim() || "-";
  if (typeof value === "number" || typeof value === "boolean") return String(value);
  try {
    return JSON.stringify(value, null, 2) || "-";
  } catch {
    return String(value);
  }
}

/**
 * 方案报告中的 batch_plan 是对象，明细接口中是 JSON 字符串；历史数据还可能是
 * 空字符串、带 JSON 的字符串或字段名拼写不完全一致。这里统一转成文本，避免
 * React 将对象直接作为子节点渲染（React error #31）。
 */
function formatBatchPlan(value: unknown): string {
  if (value === null || value === undefined) return "-";
  if (typeof value === "string") {
    const text = value.trim();
    if (!text || text === "{}" || text === "[]") return "-";
    if (text.startsWith("{") || text.startsWith("[")) {
      try {
        return formatBatchPlan(JSON.parse(text));
      } catch {
        return text;
      }
    }
    return text;
  }
  if (Array.isArray(value)) {
    const parts = value.map(formatBatchPlan).filter(part => part !== "-");
    return parts.length ? parts.join("；") : "-";
  }
  if (!isRecord(value)) return String(value);

  const rawBatches = value.batches ?? value.battches;
  if (Array.isArray(rawBatches) && rawBatches.length) {
    const parts = rawBatches.map((item, index) => {
      if (!isRecord(item)) return null;
      const batchNo = item.batch_no ?? index + 1;
      const method = typeof item.method === "string" ? item.method : "";
      const qty = item.qty;
      const days = item.days;
      const orderDate = item.order_date;
      const arrivalDate = item.arrival_date;
      let text = `${batchNo}.${method}${qty ?? "-"}件`;
      if (orderDate || arrivalDate) {
        text += `（下单${orderDate || "?"}/到货${arrivalDate || "?"}）`;
      } else if (days !== null && days !== undefined && days !== "") {
        text += `（${days}天）`;
      }
      return text;
    }).filter((part): part is string => Boolean(part));
    if (parts.length) return parts.join("；");
  }

  if (value.total_qty !== null && value.total_qty !== undefined) {
    return `共 ${value.total_qty} 件`;
  }
  return structuredText(value);
}

function levelBadge(level: string | null) {
  const style = LEVEL_STYLE[level || ""] || LEVEL_STYLE["暂无结果"];
  return (
    <span className="px-2 py-0.5 rounded-full text-xs font-semibold whitespace-nowrap"
      style={{ backgroundColor: style.bg, color: style.color }}>
      {level || "-"}
    </span>
  );
}

function AlertTable({ alerts }: { alerts: DailyAlert[] }) {
  if (!alerts.length) {
    return <p className="text-sm py-5" style={{ color: "var(--text-tertiary)" }}>本方案当日暂无重点风险提醒。</p>;
  }
  return (
    <div className="overflow-x-auto">
      <table className="data-table data-table-striped">
        <thead>
          <tr>
            <th className="text-left">ASIN</th>
            <th className="text-left">产品</th>
            <th className="text-center">提醒</th>
            <th className="text-center">级别</th>
            <th className="text-right">评分</th>
            <th className="text-right">建议量</th>
            <th className="text-right">库存天数</th>
            <th className="text-left">分析</th>
          </tr>
        </thead>
        <tbody>
          {alerts.map(alert => {
            const style = ALERT_STYLE[alert.alert_type || ""] || LEVEL_STYLE[alert.purchase_level || ""] || LEVEL_STYLE["暂无结果"];
            return (
              <tr key={alert.asin}>
                <td className="font-mono text-xs whitespace-nowrap">{alert.asin}</td>
                <td className="max-w-[190px] truncate text-xs">{alert.product_name || "-"}</td>
                <td className="text-center">
                  <span className="px-2 py-0.5 rounded-full text-[11px] font-semibold"
                    style={{ backgroundColor: style.bg, color: style.color }}>
                    {alert.alert_type || "-"}
                  </span>
                </td>
                <td className="text-center">{levelBadge(alert.purchase_level)}</td>
                <td className="text-right font-bold">{alert.purchase_score ?? "-"}</td>
                <td className="text-right font-mono">{alert.suggested_qty?.toLocaleString() ?? "-"}</td>
                <td className="text-right">{alert.inventory_days ?? "-"}</td>
                <td className="max-w-[380px] text-xs" style={{ color: "var(--text-secondary)" }}>
                  {alert.ai_analysis || alert.alert_reason || alert.purchase_trigger || "-"}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

function ResultTable({ results }: { results: CalculationResult[] }) {
  const [expanded, setExpanded] = useState<Set<string>>(new Set());
  const toggle = (asin: string) => setExpanded(previous => {
    const next = new Set(previous);
    if (next.has(asin)) next.delete(asin);
    else next.add(asin);
    return next;
  });
  if (!results.length) {
    return <p className="text-sm py-5" style={{ color: "var(--text-tertiary)" }}>暂无 ASIN 分析结果。</p>;
  }
  return (
    <div className="overflow-x-auto max-h-[680px] overflow-y-auto">
      <table className="data-table data-table-compact data-table-striped">
        <thead className="sticky top-0 z-10" style={{ backgroundColor: "var(--bg-secondary)" }}>
          <tr>
            <th className="text-left">ASIN</th>
            <th className="text-left">产品名称</th>
            <th className="text-left">负责人</th>
            <th className="text-center">级别</th>
            <th className="text-right">评分</th>
            <th className="text-right">建议量</th>
            <th className="text-right">库存天数</th>
            <th className="text-right">可用库存</th>
            <th className="text-right">补货周期</th>
            <th className="text-center">详情</th>
          </tr>
        </thead>
        <tbody>
          {results.map((result, index) => {
            const key = result.asin || `result-${index}`;
            const isExpanded = expanded.has(key);
            return (
              <Fragment key={key}>
                <tr>
                  <td className="font-mono text-xs whitespace-nowrap">{result.asin}</td>
                  <td className="max-w-[230px] truncate text-xs">{result.product_name || "-"}</td>
                  <td className="text-xs whitespace-nowrap">{result.primary_operator || result.operator || "-"}</td>
                  <td className="text-center">{levelBadge(result.purchase_level)}</td>
                  <td className="text-right font-bold">{result.purchase_score ?? "-"}</td>
                  <td className="text-right font-mono">{result.suggested_qty?.toLocaleString() ?? "-"}</td>
                  <td className="text-right">{result.inventory_days ?? "-"}</td>
                  <td className="text-right font-mono">{result.available_stock?.toLocaleString() ?? "-"}</td>
                  <td className="text-right">{result.replenishment_cycle ?? "-"}</td>
                  <td className="text-center">
                    <button type="button" onClick={() => toggle(key)}
                      className="px-2 py-0.5 rounded-md text-[11px]"
                      style={{ backgroundColor: "var(--bg-tertiary)", color: "var(--accent-blue)" }}>
                      {isExpanded ? "收起" : "展开"}
                    </button>
                  </td>
                </tr>
                {isExpanded && (
                  <tr key={`${key}-detail`} style={{ backgroundColor: "rgba(148,163,184,.05)" }}>
                    <td colSpan={10} className="px-5 py-3 text-xs" style={{ color: "var(--text-secondary)" }}>
                      <div className="grid grid-cols-1 lg:grid-cols-2 gap-x-8 gap-y-2">
                        <p>⚡ 触发：{result.purchase_trigger || "-"}</p>
                        <p>📈 未来预测：{result.forecast_total?.toLocaleString() ?? "-"} 件</p>
                        <p>📉 销量趋势：{result.sales_trend?.text || "-"}</p>
                        <p>💹 利润率：{result.profit_rate != null ? `${(result.profit_rate * 100).toFixed(1)}%` : "-"}</p>
                        <p className="lg:col-span-2 whitespace-pre-wrap break-words">🧮 评分明细：{structuredText(result.score_detail_text ?? result.score_detail)}</p>
                        <p className="lg:col-span-2 whitespace-pre-wrap break-words">📦 批次规划：{formatBatchPlan(result.batch_plan_text ?? result.batch_plan)}</p>
                        <p className="lg:col-span-2">🤖 AI 分析：{result.ai_analysis || "-"}</p>
                      </div>
                    </td>
                  </tr>
                )}
              </Fragment>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

export default function PlanReportPage() {
  const params = useParams<{ id: string }>();
  const router = useRouter();
  const { can, user } = useAuth();
  const planId = Number(params.id);
  const canExecute = can("func.calc.task_hall");
  const canAdopt = can("func.result.adopt");
  const [plan, setPlan] = useState<AnalysisPlan | null>(null);
  const [reports, setReports] = useState<AnalysisPlanReport[]>([]);
  const [selectedDate, setSelectedDate] = useState("");
  const [report, setReport] = useState<AnalysisPlanReport | null>(null);
  const [loading, setLoading] = useState(true);
  const [adopting, setAdopting] = useState(false);
  const [showTask, setShowTask] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const loadReports = useCallback(async () => {
    if (!Number.isFinite(planId) || planId <= 0) {
      setError("方案 ID 不正确");
      setLoading(false);
      return;
    }
    setLoading(true);
    try {
      const [planData, reportData] = await Promise.all([
        api.plans.get(planId),
        api.plans.reports(planId),
      ]);
      setPlan(planData);
      setReports(reportData.items);
      const requested = new URLSearchParams(window.location.search).get("report_date");
      const nextDate = requested && reportData.items.some(item => item.analysis_date === requested)
        ? requested
        : reportData.items[0]?.analysis_date || "";
      setSelectedDate(previous => previous && reportData.items.some(item => item.analysis_date === previous) ? previous : nextDate);
      setError(null);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "加载方案分析失败");
    } finally {
      setLoading(false);
    }
  }, [planId]);

  useEffect(() => { void loadReports(); }, [loadReports]);

  useEffect(() => {
    if (!selectedDate) {
      setReport(null);
      return;
    }
    setLoading(true);
    api.plans
      .report(planId, selectedDate)
      .then(setReport)
      .catch(reason => setError(reason instanceof Error ? reason.message : "加载分析报告失败"))
      .finally(() => setLoading(false));
  }, [planId, selectedDate]);

  const summary = report?.summary;
  const distributions = useMemo(() => {
    if (!report) return [];
    return [
      { label: "立即采购", value: report.immediate_count, color: "#f59e0b" },
      { label: "观察", value: report.observe_count, color: "#2563eb" },
      { label: "暂停", value: report.pause_count, color: "#10b981" },
      { label: "断货风险", value: report.stockout_count, color: "#ef4444" },
      { label: "库存积压", value: report.overstock_count, color: "#8b5cf6" },
    ];
  }, [report]);
  const distributionTotal = Math.max(1, ...distributions.map(item => item.value));

  const adopt = async () => {
    if (!report) return;
    let note = report.adoption_note || "";
    if (!report.adopted) {
      const input = window.prompt("可选：填写采纳备注，便于下一次 AI 联合分析引用", note);
      if (input === null) return;
      note = input;
    }
    setAdopting(true);
    setError(null);
    try {
      const updated = await api.plans.adoptReport(planId, report.analysis_date, {
        adopted: !report.adopted,
        operator: user?.display_name || user?.username || undefined,
        note,
      });
      setReport(previous => previous ? { ...previous, ...updated } : previous);
      setReports(previous => previous.map(item => (
        item.analysis_date === report.analysis_date ? { ...item, ...updated } : item
      )));
      setNotice(report.adopted ? "已取消采纳" : "已采纳，该结论将进入本方案下一次 AI 联合分析");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "采纳操作失败");
    } finally {
      setAdopting(false);
    }
  };

  return (
    <div>
      <div className="rounded-2xl p-5 sm:p-7 mb-5 relative overflow-hidden"
        style={{ background: "linear-gradient(125deg, #0f172a 0%, #123b46 48%, #1e3a8a 100%)", color: "#f8fafc" }}>
        <div className="absolute right-[-80px] top-[-110px] w-80 h-80 rounded-full" style={{ background: "radial-gradient(circle, rgba(56,189,248,.32), transparent 66%)" }} />
        <div className="relative flex flex-wrap items-start justify-between gap-5">
          <div>
            <button type="button" onClick={() => router.push("/plans")}
              className="text-xs mb-3 px-2.5 py-1 rounded-full"
              style={{ backgroundColor: "rgba(255,255,255,.10)", color: "rgba(255,255,255,.82)" }}>
              ← 返回方案大厅
            </button>
            <p className="text-[10px] font-semibold tracking-[.24em] uppercase" style={{ color: "#7dd3fc" }}>Plan Intelligence Dashboard</p>
            <h1 className="text-2xl sm:text-3xl font-bold mt-1">{plan?.name || "方案分析详情"}</h1>
            <p className="text-sm mt-2 max-w-2xl" style={{ color: "rgba(255,255,255,.64)" }}>
              {plan ? `${plan.asin_count} 个 ASIN · 创建人 ${plan.created_by || "-"} · 最后更新 ${fmtTime(plan.updated_at)}` : "正在加载方案信息..."}
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <button type="button" onClick={() => setShowTask(true)} disabled={!canExecute || !plan}
              className="px-3 py-2 rounded-xl text-sm font-medium disabled:opacity-40"
              style={{ backgroundColor: "rgba(255,255,255,.12)", color: "#fff" }}>
              执行方案
            </button>
            {report && (
              <button type="button" onClick={adopt} disabled={adopting || !canAdopt}
                className="px-4 py-2 rounded-xl text-sm font-semibold disabled:opacity-40"
                style={{
                  backgroundColor: report.adopted ? "#34d399" : "#f8fafc",
                  color: report.adopted ? "#064e3b" : "#0f172a",
                }}>
                {adopting ? "提交中..." : report.adopted ? "已采纳 ✓" : "采纳本报告"}
              </button>
            )}
          </div>
        </div>
        <div className="relative flex flex-wrap items-center gap-3 mt-5">
          <label className="text-xs" style={{ color: "rgba(255,255,255,.65)" }}>报告日期</label>
          <select value={selectedDate} onChange={event => {
            const value = event.target.value;
            setSelectedDate(value);
            router.replace(`/plans/${planId}${value ? `?report_date=${encodeURIComponent(value)}` : ""}`);
          }}
            className="px-3 py-1.5 rounded-lg text-sm"
            style={{ backgroundColor: "rgba(255,255,255,.10)", border: "1px solid rgba(255,255,255,.18)", color: "#fff" }}>
            {!reports.length && <option value="">暂无报告</option>}
            {reports.map(item => (
              <option key={item.analysis_date} value={item.analysis_date} style={{ color: "#111827" }}>
                {item.analysis_date}{item.adopted ? " · 已采纳" : ""}
              </option>
            ))}
          </select>
          {report?.adopted && (
            <span className="text-xs px-2.5 py-1 rounded-full" style={{ backgroundColor: "rgba(52,211,153,.16)", color: "#a7f3d0" }}>
              {report.adopted_by || "已采纳"} · {fmtTime(report.adopted_at)}
            </span>
          )}
        </div>
      </div>

      {error && <div className="card mb-4" style={{ borderLeft: "4px solid var(--accent-red)", color: "var(--accent-red)" }}>{error}</div>}
      {notice && <div className="card mb-4" style={{ borderLeft: "4px solid var(--accent-green)" }}>{notice}</div>}
      {loading && <div className="card text-center py-12" style={{ color: "var(--text-tertiary)" }}>加载方案分析...</div>}

      {!loading && !report && (
        <div className="card text-center py-16">
          <p className="text-5xl mb-3">🛰️</p>
          <h2 className="text-lg font-semibold">该方案还没有分析报告</h2>
          <p className="text-sm mt-2 mb-5" style={{ color: "var(--text-tertiary)" }}>前往任务大厅按方案执行分析，完成后即可在这里按日期查看。</p>
          <button type="button" onClick={() => router.push("/task-hall")}
            className="px-5 py-2 rounded-lg text-sm font-semibold text-white"
            style={{ backgroundColor: "var(--accent-blue)" }}>前往任务大厅</button>
        </div>
      )}

      {!loading && report && summary && (
        <>
          <div className="grid grid-cols-2 md:grid-cols-3 xl:grid-cols-6 gap-3 mb-5">
            {[
              ["方案 ASIN", report.total_asins, "#0f766e"],
              ["已有结果", report.result_count, "#0ea5e9"],
              ["立即采购", report.immediate_count, "#f59e0b"],
              ["观察", report.observe_count, "#2563eb"],
              ["暂停", report.pause_count, "#10b981"],
              ["断货 / 积压", `${report.stockout_count}/${report.overstock_count}`, "#ef4444"],
            ].map(([label, value, color]) => (
              <div key={String(label)} className="stat-card card">
                <p className="text-xs" style={{ color: "var(--text-tertiary)" }}>{label}</p>
                <p className="text-2xl font-bold mt-1" style={{ color: String(color) }}>{value}</p>
              </div>
            ))}
          </div>

          <div className="grid grid-cols-1 xl:grid-cols-[1.55fr_1fr] gap-5 mb-5">
            <section className="card" style={{ borderTop: "3px solid var(--accent-blue)" }}>
              <div className="flex items-center justify-between gap-3 mb-3">
                <div>
                  <p className="text-[10px] font-semibold tracking-[.18em] uppercase" style={{ color: "var(--accent-blue)" }}>AI Joint Analysis</p>
                  <h2 className="text-lg font-semibold mt-0.5">🤖 AI 总结</h2>
                </div>
                <span className="text-[11px]" style={{ color: "var(--text-tertiary)" }}>分析日 {report.analysis_date}</span>
              </div>
              <p className="text-sm leading-7 whitespace-pre-wrap" style={{ color: "var(--text-secondary)" }}>
                {report.ai_summary || summary.ai_summary || "暂无 AI 总结"}
              </p>
              {report.adoption_note && (
                <div className="mt-4 rounded-lg px-3 py-2 text-xs" style={{ backgroundColor: "rgba(16,185,129,.08)", color: "var(--text-secondary)" }}>
                  采纳备注：{report.adoption_note}
                </div>
              )}
            </section>

            <section className="card">
              <h2 className="text-lg font-semibold mb-4">结构分布</h2>
              <div className="space-y-3">
                {distributions.map(item => (
                  <div key={item.label}>
                    <div className="flex justify-between text-xs mb-1">
                      <span>{item.label}</span>
                      <span className="font-mono font-semibold">{item.value}</span>
                    </div>
                    <div className="h-2 rounded-full overflow-hidden" style={{ backgroundColor: "var(--bg-tertiary)" }}>
                      <div className="h-full rounded-full transition-all" style={{ width: `${item.value / distributionTotal * 100}%`, backgroundColor: item.color }} />
                    </div>
                  </div>
                ))}
              </div>
              <div className="grid grid-cols-3 gap-2 mt-5 pt-4 border-t text-center" style={{ borderColor: "var(--border-color)" }}>
                <div><p className="text-xs" style={{ color: "var(--text-tertiary)" }}>成功</p><p className="font-bold">{report.success_count}</p></div>
                <div><p className="text-xs" style={{ color: "var(--text-tertiary)" }}>失败</p><p className="font-bold" style={{ color: report.failed_count ? "var(--accent-red)" : "inherit" }}>{report.failed_count}</p></div>
                <div><p className="text-xs" style={{ color: "var(--text-tertiary)" }}>数据日</p><p className="font-bold text-sm">{report.data_date || "-"}</p></div>
              </div>
            </section>
          </div>

          <section className="card mb-5">
            <div className="flex items-center justify-between gap-3 mb-3">
              <h2 className="text-lg font-semibold">🔔 每日重点提醒 TOP{summary.top_alerts.length}</h2>
              <span className="text-xs px-2 py-1 rounded-full" style={{ backgroundColor: "var(--bg-tertiary)", color: "var(--text-tertiary)" }}>
                仅限本方案 ASIN
              </span>
            </div>
            <AlertTable alerts={summary.top_alerts} />
          </section>

          <section className="card">
            <div className="flex flex-wrap items-end justify-between gap-2 mb-3">
              <div>
                <h2 className="text-lg font-semibold">所有 ASIN 结果</h2>
                <p className="text-xs mt-1" style={{ color: "var(--text-tertiary)" }}>
                  口径与采购日报一致，包含未生成结果的方案 ASIN
                </p>
              </div>
              <span className="text-xs" style={{ color: "var(--text-tertiary)" }}>{(summary.results ?? []).length} 个 ASIN</span>
            </div>
            <ResultTable results={summary.results ?? []} />
          </section>
        </>
      )}

      <PlanTaskModal
        open={showTask}
        initialPlanId={plan?.id ?? planId}
        onClose={() => setShowTask(false)}
        onCreated={message => {
          setNotice(message);
          window.setTimeout(() => { void loadReports(); }, 3000);
        }}
      />
    </div>
  );
}
