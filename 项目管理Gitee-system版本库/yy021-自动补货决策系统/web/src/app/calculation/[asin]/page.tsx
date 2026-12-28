"use client";

import { Suspense, useEffect, useRef, useState } from "react";
import type { ReactNode } from "react";
import { useParams, useRouter, useSearchParams } from "next/navigation";
import Link from "next/link";
import {
  api,
  type CalculationDetail,
  type CalculationStep,
  type CostTable,
  type HistoryItem,
  type OldProductAdvanceAddResult,
} from "@/lib/api";
import InventoryFreshnessBadge from "@/components/InventoryFreshnessBadge";

/** 比率统一展示为一位小数（0.328 → 32.8%），与产品基础信息保持一致 */
function fmtPercent(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(Number(value))) return "—";
  return `${(Number(value) * 100).toFixed(1)}%`;
}

function fmtDateTime(value: string | null | undefined): string {
  if (!value) return "—";
  return value.replace("T", " ").slice(0, 19);
}

export default function CalculationDetailPage() {
  return (
    <Suspense fallback={<p>加载中...</p>}>
      <CalculationDetailContent />
    </Suspense>
  );
}

function CalculationDetailContent() {
  const params = useParams();
  const router = useRouter();
  const searchParams = useSearchParams();
  const asin = params.asin as string;
  const dateParam = searchParams.get("calc_date") || "";
  const loadedAsin = useRef<string | null>(null);
  const [result, setResult] = useState<CalculationDetail | null>(null);
  const [steps, setSteps] = useState<CalculationStep[]>([]);
  const [history, setHistory] = useState<HistoryItem[]>([]);
  const [availableDates, setAvailableDates] = useState<string[]>([]);
  const [latestCalcDate, setLatestCalcDate] = useState<string>("");
  const [loading, setLoading] = useState(true);
  const [switching, setSwitching] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [expandedStep, setExpandedStep] = useState<number | null>(null);
  const [aiResult, setAiResult] = useState<any>(null);
  const [aiLoading, setAiLoading] = useState(false);
  const [aiError, setAiError] = useState<string | null>(null);
  const [advanceAdd, setAdvanceAdd] = useState<OldProductAdvanceAddResult | null>(null);
  const [advanceAiLoading, setAdvanceAiLoading] = useState(false);
  const [advanceAiError, setAdvanceAiError] = useState<string | null>(null);
  const [costTable, setCostTable] = useState<CostTable | null>(null);
  const [simPrice, setSimPrice] = useState<string>("");
  const [costLoading, setCostLoading] = useState(false);
  const [costError, setCostError] = useState<string | null>(null);

  useEffect(() => {
    let alive = true;
    if (loadedAsin.current === asin) {
      setSwitching(true);
    } else {
      setLoading(true);
      setResult(null);
    }
    setError(null);
    Promise.all([
      api.calculation.detail(asin, dateParam || undefined),
      api.calculation.costTable(asin).catch(() => null),
    ]).then(([detail, cost]) => {
      if (!alive) return;
      setResult(detail);
      setSteps(detail.steps || []);
      setHistory(detail.history || []);
      setAvailableDates(detail.available_dates || []);
      setLatestCalcDate(detail.latest_calc_date || detail.calc_date);
      setAiResult(
        detail.ai_evaluation && detail.ai_evaluation.status !== "none"
          ? detail.ai_evaluation
          : null
      );
      setAdvanceAdd(detail.old_product_advance_add || null);
      setCostTable(cost);
      loadedAsin.current = asin;
    }).catch((e: Error) => {
      if (!alive) return;
      setResult(null);
      setError(e.message);
    }).finally(() => {
      if (alive) {
        setLoading(false);
        setSwitching(false);
      }
    });
    return () => { alive = false; };
  }, [asin, dateParam]);

  if (loading) return <p>加载中...</p>;
  if (error) {
    const noResult = error.includes("暂无计算结果");
    return (
      <div className="card text-center py-12">
        {noResult ? (
          <p style={{ color: "var(--text-tertiary)" }}>
            暂无计算结果，<Link href={`/products/${asin}`} style={{ color: "var(--accent-blue)" }}>返回产品页</Link>
          </p>
        ) : (
          <>
            <p className="mb-3" style={{ color: "var(--accent-red)" }}>加载失败：{error}</p>
            <Link href="/calculation" style={{ color: "var(--accent-blue)" }}>返回列表</Link>
          </>
        )}
      </div>
    );
  }
  if (!result?.id) return <div className="card text-center py-12" style={{ color: "var(--text-tertiary)" }}>暂无计算结果，<Link href={`/products/${asin}`} style={{ color: "var(--accent-blue)" }}>返回产品页</Link></div>;

  let scoreDetail: Record<string, any> = {};
  if (typeof result.score_detail === "string") {
    try { scoreDetail = JSON.parse(result.score_detail || "{}"); } catch {}
  } else if (result.score_detail && !Array.isArray(result.score_detail)) {
    scoreDetail = result.score_detail;
  }

  const runAi = async () => {
    if (!result?.is_latest) return;
    setAiLoading(true);
    setAiError(null);
    try {
      setAiResult(await api.ai.evaluate(asin));
    } catch (e) {
      setAiError(e instanceof Error ? e.message : "AI 分析失败");
    } finally {
      setAiLoading(false);
    }
  };

  const refreshAdvanceAdd = async () => {
    setAdvanceAiLoading(true);
    setAdvanceAiError(null);
    try {
      const response = await api.calculation.refreshAdvanceAdd(asin);
      setAdvanceAdd(response.data || null);
    } catch (e) {
      setAdvanceAiError(e instanceof Error ? e.message : "老品提前加订分析失败");
    } finally {
      setAdvanceAiLoading(false);
    }
  };

  const recalcCost = async () => {
    setCostLoading(true);
    setCostError(null);
    try {
      const price = simPrice.trim() === "" ? undefined : Number(simPrice);
      setCostTable(await api.calculation.costTable(asin, price));
    } catch (e) {
      setCostError(e instanceof Error ? e.message : "成本表计算失败");
    } finally {
      setCostLoading(false);
    }
  };

  return (
    <div>
      <Link href="/calculation" className="text-sm mb-4 inline-block" style={{ color: "var(--accent-blue)" }}>← 返回列表</Link>
      <h1 className="text-xl font-bold mb-1">
        <span className="font-mono">{asin}</span>
        {result.product_name && (
          <span className="ml-2" style={{ color: "var(--text-secondary)", fontWeight: 500 }}>{result.product_name}</span>
        )}
        {result.product_stage && (
          <span className="ml-2 px-2 py-0.5 rounded text-xs font-medium"
            style={{ backgroundColor: result.product_stage === "新品" ? "#dbeafe" : "#f1f5f9",
                     color: result.product_stage === "新品" ? "#1e40af" : "#64748b" }}>
            {result.product_stage}
          </span>
        )}
      </h1>
      <div className="flex flex-wrap items-center gap-3 mb-6 text-sm">
        <span style={{ color: "var(--text-tertiary)" }}>计算日期：</span>
        <select
          value={result.calc_date}
          disabled={switching || aiLoading}
          onChange={e => {
            const d = e.target.value;
            router.replace(`/calculation/${asin}?calc_date=${encodeURIComponent(d)}`, { scroll: false });
          }}
          className="px-2 py-1 rounded border text-sm"
          style={{ backgroundColor: "var(--bg-secondary)", borderColor: "var(--border-color)", color: "var(--text-primary)" }}
        >
          {(availableDates.length ? availableDates : [result.calc_date]).map(d => (
            <option key={d} value={d}>{d}{d === latestCalcDate ? "（最新）" : ""}</option>
          ))}
        </select>
        {!result.is_latest && (
          <span className="px-2 py-0.5 rounded text-xs font-medium" style={{ backgroundColor: "#fef3c7", color: "#92400e" }}>
            历史报告
          </span>
        )}
        <span className="text-xs" style={{ color: "var(--text-tertiary)" }}>
          数据版本：{result.data_version ?? "未记录"}
        </span>
        <span className="text-xs" style={{ color: "var(--text-tertiary)" }}>
          库存时点：{fmtDateTime(result.inventory_snapshot_at)}
        </span>
        <InventoryFreshnessBadge compact />
        {result.is_stale && (
          <span
            className="px-2 py-0.5 rounded text-xs font-medium"
            style={{ backgroundColor: "#fee2e2", color: "#991b1b" }}
            title={result.stale_reason || "产品数据已更新，请重新分析"}
          >
            数据已过期，请重新分析
          </span>
        )}
        {switching && <span className="text-xs" style={{ color: "var(--text-tertiary)" }}>切换中...</span>}
        <span className="text-sm" style={{ color: "var(--text-tertiary)" }}>基础信息利润率：</span>
        <span className="text-sm font-semibold" style={{ color: "var(--text-primary)" }}>
          {result.profit_rate != null ? fmtPercent(result.profit_rate) : "—（未回填）"}
        </span>
        {result.profit_rate != null && (
          <span className="text-xs" style={{ color: "var(--text-tertiary)" }}>经营利润报表回填</span>
        )}
      </div>

      <div className="card mb-6 text-center py-8" style={{ borderLeft: `6px solid ${(result.purchase_score ?? 0) >= 80 ? "#fef3c7" : "#f1f5f9"}` }}>
        <p className="text-sm mb-1" style={{ color: "var(--text-tertiary)" }}>采购评分</p>
        <p className="text-5xl font-bold mb-2" style={{ color: (result.purchase_score ?? 0) >= 80 ? "#92400e" : "#475569" }}>{result.purchase_score}</p>
        <span className="px-3 py-1 rounded text-sm font-medium"
          style={{ backgroundColor: result.purchase_level === "立即采购" ? "#fef3c7" : result.purchase_level === "观察" ? "#dbeafe" : "#f1f5f9" }}>
          {result.purchase_level}
        </span>
        {result.base_score != null && result.base_score !== result.purchase_score && (
          <p className="mt-2 text-sm" style={{ color: "var(--text-secondary)" }}>
            原始公式分：<b>{result.base_score}</b>
            <span className="ml-1 text-xs" style={{ color: "var(--text-tertiary)" }}>（特例加订/不加订调整前）</span>
          </p>
        )}
      </div>

      <div className="card mb-6">
        <div className="flex items-center justify-between mb-3">
          <h2 className="text-lg font-semibold">
            🤖 DeepSeek AI 评估
            <span className="ml-2 text-xs font-normal" style={{ color: "var(--text-tertiary)" }}>{result.calc_date}</span>
          </h2>
          {result.is_latest ? (
            <button onClick={runAi} disabled={aiLoading}
              className="px-3 py-1.5 rounded-md text-sm font-medium text-white"
              style={{ backgroundColor: aiLoading ? "#94a3b8" : "var(--accent-blue)" }}>
              {aiLoading ? "评估中..." : aiResult ? "重新评估" : "AI 评估"}
            </button>
          ) : (
            <span className="text-xs" style={{ color: "var(--text-tertiary)" }}>历史报告 · 只读</span>
          )}
        </div>
        {aiError && <p className="text-sm" style={{ color: "var(--accent-red)" }}>{aiError}</p>}
        <p className="text-sm mb-2" style={{ color: "var(--text-secondary)" }}>
          基础信息利润率：
          <b style={{ color: "var(--text-primary)" }}>{fmtPercent(result.profit_rate)}</b>
          <span className="ml-1 text-xs" style={{ color: "var(--text-tertiary)" }}>
            （产品基础信息 / 经营利润报表口径）
          </span>
        </p>
            {aiResult && (
              <div className="text-sm space-y-2">
                {aiResult.factors && Object.keys(aiResult.factors).length > 0 && (
                  <div className="rounded-md p-3" style={{ backgroundColor: "var(--bg-tertiary)" }}>
                    <p className="text-xs font-semibold mb-1" style={{ color: "var(--text-secondary)" }}>多维评估</p>
                    <div className="grid grid-cols-2 gap-x-4 gap-y-1">
                      {Object.entries(aiResult.factors).map(([k, v]) => (
                        <p key={k} className="text-xs" style={{ color: "var(--text-secondary)" }}>
                          <span className="font-medium" style={{ color: "var(--text-primary)" }}>{k}：</span>{String(v)}
                        </p>
                      ))}
                    </div>
                  </div>
                )}
                {aiResult.forecast && (
              <div className="rounded-md p-3" style={{ backgroundColor: "var(--bg-tertiary)" }}>
                <p className="text-xs font-semibold mb-1" style={{ color: "var(--text-secondary)" }}>📈 未来销量评估</p>
                <p className="whitespace-pre-wrap" style={{ color: "var(--text-secondary)" }}>
                  {aiResult.forecast.assessment || ""}
                  {aiResult.forecast.suggested_forecast_total != null && (
                    <span className="ml-1">建议预测总量：<b>{Number(aiResult.forecast.suggested_forecast_total).toLocaleString()}</b></span>
                  )}
                  {aiResult.forecast.trend && <span className="ml-1">趋势：{aiResult.forecast.trend}</span>}
                </p>
              </div>
            )}
            <p>
              <span className="text-xs" style={{ color: "var(--text-tertiary)" }}>结论：</span>
              <span className="px-2 py-0.5 rounded text-xs font-medium"
                style={{ backgroundColor: aiResult.conclusion === "建议采购" ? "#fef3c7" : aiResult.conclusion === "观察" ? "#dbeafe" : "#f1f5f9" }}>
                {aiResult.conclusion ?? "-"}
              </span>
              {aiResult.suggested_qty != null && <span className="ml-2">建议数量：<b>{Number(aiResult.suggested_qty).toLocaleString()}</b></span>}
              {aiResult.confidence && <span className="ml-2">信心：{aiResult.confidence}</span>}
            </p>
            <p className="whitespace-pre-wrap" style={{ color: "var(--text-secondary)" }}>{aiResult.reason || aiResult.error || ""}</p>
            {aiResult.risks?.length > 0 && (
              <ul className="list-disc pl-5 text-xs" style={{ color: "var(--accent-red)" }}>
                {aiResult.risks.map((r: string, i: number) => <li key={i}>{r}</li>)}
              </ul>
            )}
            {aiResult.status === "fallback" && <p className="text-xs" style={{ color: "var(--text-tertiary)" }}>AI 调用失败，已回退到规则原因。</p>}
          </div>
        )}
        {!aiResult && !aiError && (
          result.is_latest ? (
            <p className="text-sm" style={{ color: "var(--text-tertiary)" }}>基于销量趋势、库存、成本表利润、近30天历史，由 DeepSeek 生成综合采购建议。</p>
          ) : (
            <p className="text-sm" style={{ color: "var(--text-tertiary)" }}>该日期没有保存 AI 评估记录。</p>
          )
        )}
      </div>

      {advanceAdd?.decision.visible && (
        <OldProductAdvanceAddCard
          data={advanceAdd}
          latest={result.is_latest}
          loading={advanceAiLoading}
          error={advanceAiError}
          onRefresh={refreshAdvanceAdd}
        />
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="card">
          <h2 className="text-lg font-semibold mb-4">评分明细</h2>
          {Object.entries(scoreDetail).length === 0 && <p style={{ color: "var(--text-tertiary)" }}>暂无评分明细</p>}
          {(() => {
            // 新品判定：优先用结果的产品阶段（权威），再兜底看门禁字段。
            // 硬规则/过季拦截的 score_detail 只有 {level,suggested_qty,reason,...}（无 triggered/steps），
            // 仅按字段判断会误判成老品分支 → 评分明细空白（无图无数）。
            const isNewDecision = result.product_stage === "新品"
              || scoreDetail.triggered !== undefined
              || Array.isArray(scoreDetail.steps);
            const isDim = (d: any) => d && typeof d === "object" && !Array.isArray(d) && typeof d.value === "number";
            // 评分维度可能嵌套在 scoreDetail["四维评分"]（新品门禁，2026-10-10 起）、
            // 历史记录的 scoreDetail["六维评分"]，或平铺在顶层（老品），统一提取
            const dimsSource: Record<string, any> =
              scoreDetail["四维评分"] && typeof scoreDetail["四维评分"] === "object"
                ? scoreDetail["四维评分"]
                : scoreDetail["六维评分"] && typeof scoreDetail["六维评分"] === "object"
                  ? scoreDetail["六维评分"]
                  : scoreDetail;
            const dimEntries = Object.entries(dimsSource).filter(([, d]) => isDim(d));
            const specialEntries = Object.entries(scoreDetail).filter(
              ([k, d]) => !isDim(d) && k !== "六维评分" && k !== "四维评分" && k !== "score_4d"
            );
            const LEVEL3: Record<string, string> = { "立即采购": "立即采购", "建议采购": "立即采购", "观察": "观察", "暂停": "暂停", "未触发": "暂停", "终止": "暂停" };
            const fmtSpecial = (k: string, d: any) => {
              if ((k === "特例加订" || k === "特例不加订") && Array.isArray(d)) {
                return (
                  <ul className="list-disc pl-4 space-y-0.5">
                    {d.map((c: any, i: number) => (
                      <li key={i}><b>{c.name || `情况${c.id}`}</b>：{c.detail}</li>
                    ))}
                  </ul>
                );
              }
              if (k === "特例加订建议量" && d && typeof d === "object") {
                return <span>建议量 <b>{d.qty}</b>（来源：{d.source || "规则建议量"}；AI原始建议 {d.ai_qty ?? "-"}）：{d.detail || ""}</span>;
              }
              if (k === "建议量来源" && d && typeof d === "object") {
                return <span>建议量 <b>{d.qty}</b>（来源：{d.source || "-"}；AI原始建议 {d.ai_qty ?? "-"}）：{d.detail || ""}</span>;
              }
              if (k === "AI否决加订" && d && typeof d === "object") {
                return <span>AI 结论 <b>{d.conclusion}</b>：{d.reason || ""}</span>;
              }
              return typeof d === "string" ? d : JSON.stringify(d);
            };
            if (isNewDecision) {
              // 新品门禁决策：等级/建议量/原因/门禁步骤/三渠道盈利/特例判定
              const steps = Array.isArray(scoreDetail.steps) ? scoreDetail.steps : [];
              const ct = scoreDetail.cost_table || {};
              return (
                <div className="space-y-3 text-sm">
                  <FourDimScorePanel
                    dims={dimsSource}
                    score4d={scoreDetail["score_4d"] || null}
                    steps={steps}
                    reason={scoreDetail.reason}
                  />
                  {scoreDetail.level && (
                    <div className="flex items-center gap-2">
                      <span className="text-xs" style={{ color: "var(--text-tertiary)" }}>决策等级</span>
                      <span className="px-2 py-0.5 rounded text-xs font-medium"
                        style={{ backgroundColor: LEVEL3[scoreDetail.level] === "立即采购" ? "#fef3c7" : LEVEL3[scoreDetail.level] === "观察" ? "#dbeafe" : "#f1f5f9" }}>
                        {LEVEL3[scoreDetail.level] || scoreDetail.level}
                      </span>
                      {scoreDetail["原始等级"] && scoreDetail["原始等级"] !== scoreDetail.level && (
                        <span className="text-[11px]" style={{ color: "var(--text-tertiary)" }}>
                          （新品门禁原判：{scoreDetail["原始等级"]}，被特例判定覆盖）
                        </span>
                      )}
                    </div>
                  )}
                  {scoreDetail.suggested_qty != null && (
                    <p>建议数量：<b>{Number(scoreDetail.suggested_qty).toLocaleString()}</b> 件</p>
                  )}
                  {scoreDetail.reason && <p className="text-xs" style={{ color: "var(--text-secondary)" }}>{scoreDetail.reason}</p>}
                  {steps.length > 0 && (
                    <div>
                      <p className="text-xs font-semibold mb-1" style={{ color: "var(--text-secondary)" }}>新品门禁流程</p>
                      <ul className="space-y-1">
                        {steps.map((s: any, i: number) => (
                          <li key={i} className="text-xs flex items-start gap-2">
                            <span className="px-1.5 py-0.5 rounded text-[10px] font-bold shrink-0"
                              style={{ backgroundColor: s.status === "pass" ? "#dcfce7" : "#fee2e2", color: s.status === "pass" ? "#166534" : "#dc2626" }}>
                              {s.status === "pass" ? "通过" : "未过"}
                            </span>
                            <span style={{ color: "var(--text-primary)" }}>{s.name}</span>
                            <span className="flex-1" style={{ color: "var(--text-tertiary)" }}>{s.reason}</span>
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}
                  {ct.channels && (
                    <div className="grid grid-cols-3 gap-2">
                      {(["sea", "air", "express"] as const).map(m => {
                        const c = ct.channels[m];
                        if (!c) return null;
                        return (
                          <div key={m} className="rounded-md p-2 text-center"
                            style={{ backgroundColor: c.profitable ? "rgba(34,197,94,.1)" : "rgba(239,68,68,.08)" }}>
                            <p className="text-[11px]" style={{ color: "var(--text-tertiary)" }}>{c.label}</p>
                            <p className="text-sm font-bold" style={{ color: c.profitable ? "#166534" : "#dc2626" }}>${c.profit?.toFixed(2)}</p>
                            <p className="text-[10px]" style={{ color: "var(--text-tertiary)" }}>{c.margin != null ? `${(c.margin * 100).toFixed(1)}%` : "-"}</p>
                          </div>
                        );
                      })}
                    </div>
                  )}
                  {Object.entries(scoreDetail).filter(([k]) => k === "特例加订" || k === "特例不加订").map(([k, d]) => (
                    <div key={k} className="text-xs" style={{ color: "var(--text-secondary)" }}>
                      <b>{k}：</b>{fmtSpecial(k, d)}
                    </div>
                  ))}
                </div>
              );
            }
            // 老品六维评分 / 新品四维评分（通用维度展示）
            return (
              <div>
                {dimEntries.length > 0 && <SixDimRadar dims={dimsSource} />}
                <div className="space-y-4">
                  {dimEntries.map(([key, detail]: [string, any]) => {
                    const raw = detail.value || 0;
                    const weightPct = Math.round((detail.weight || 0) * 100);
                    return (
                      <div key={key}>
                        <div className="flex justify-between text-sm mb-1">
                          <span>{detail.label || key}</span>
                          <span className="font-medium">{raw}分</span>
                        </div>
                        <div className="w-full h-2 rounded-full" style={{ backgroundColor: "var(--bg-tertiary)" }}>
                          <div className="h-2 rounded-full transition-all"
                            style={{ width: `${Math.min(raw, 100)}%`, backgroundColor: raw >= 80 ? "var(--accent-green)" : raw >= 60 ? "var(--accent-orange)" : "var(--accent-red)" }} />
                        </div>
                        <p className="text-[10px] mt-0.5" style={{ color: "var(--text-tertiary)" }}>
                          权重 {weightPct}%{detail.detail ? `｜${detail.detail}` : ""}
                        </p>
                      </div>
                    );
                  })}
                </div>
                {specialEntries.length > 0 && (
                  <div className="mt-4 pt-3 space-y-1.5" style={{ borderTop: "1px solid var(--border-color)" }}>
                    {specialEntries.map(([k, d]) => (
                      <div key={k} className="text-xs" style={{ color: "var(--text-secondary)" }}>
                        <b>{k}：</b>{fmtSpecial(k, d)}
                      </div>
                    ))}
                  </div>
                )}
              </div>
            );
          })()}
        </div>

        <div className="card">
          <h2 className="text-lg font-semibold mb-4">决策数据</h2>
          {[
            ["采购触发", result.purchase_trigger],
            ["建议采购数量", result.suggested_qty?.toLocaleString()],
            ["库存覆盖天数", result.inventory_days != null ? result.inventory_days + " 天" : "-"],
            ["补货周期", result.replenishment_cycle != null ? result.replenishment_cycle + " 天" : "-"],
            ["预测总销量", result.forecast_total?.toLocaleString()],
            ["紧急程度评分", result.urgency_score != null ? result.urgency_score : "-"],
          ].map(([label, value]) => (
            <div key={label} className="flex justify-between py-2 text-sm" style={{ borderBottom: "1px solid var(--border-color)" }}>
              <span style={{ color: "var(--text-tertiary)" }}>{label}</span>
              <span className="font-bold">{value ?? "-"}</span>
            </div>
          ))}
        </div>
      </div>

      {/* 成本表（三渠道 Profit） */}
      <div className="card mt-6">
        <div className="flex flex-wrap items-center justify-between gap-2 mb-2">
          <h2 className="text-lg font-semibold">📊 成本表（三渠道 Profit）</h2>
          <div className="flex items-center gap-2 text-sm">
            <input
              type="number"
              step="0.01"
              min="0"
              placeholder={costTable?.price != null ? `竞对售价（当前 $${costTable.price}）` : "竞对旺季售价 $"}
              value={simPrice}
              onChange={e => setSimPrice(e.target.value)}
              className="px-2 py-1 rounded border"
              style={{ width: 170, borderColor: "var(--border-color)", background: "var(--bg-secondary)" }}
            />
            <button onClick={recalcCost} disabled={costLoading}
              className="px-3 py-1 rounded-md text-xs font-medium text-white"
              style={{ backgroundColor: costLoading ? "#94a3b8" : "var(--accent-blue)" }}>
              {costLoading ? "重算中..." : "模拟售价重算"}
            </button>
          </div>
        </div>
        <p className="text-xs mb-3" style={{ color: "var(--text-tertiary)" }}>
          售价 − 采购单价 − 运费(折算USD) − FBA费 − 佣金 = 单件利润；填竞对旺季售价可推断我们旺季可达到的售价。
          {costTable
            ? `（当前为${costTable.is_peak ? "旺季" : "淡季"}运费单价：海运￥${costTable.channels.sea?.freight_fee ?? "-"}/kg、空派￥${costTable.channels.air?.freight_fee ?? "-"}/kg、快递￥${costTable.channels.express?.freight_fee ?? "-"}/kg）`
            : ""}
          {costTable?.freight_basis === "weight" ? ` ｜ 单件运费 = 运费单价 × 四源最大计费重量（${costTable.chargeable_weight_kg ?? costTable.weight_kg ?? 0} kg，${costTable.chargeable_weight_label ?? "-"}）` : costTable ? " ｜ 四种重量来源均缺失；运费和利润未计算" : ""}
        </p>
        {costError && <p className="text-xs mb-2" style={{ color: "var(--accent-red)" }}>{costError}</p>}
        {!costTable && !costError && <p className="text-sm" style={{ color: "var(--text-tertiary)" }}>加载中...</p>}
        {costTable && (
          <>
            <table className="w-full text-sm mb-3">
              <thead><tr style={{ borderBottom: "1px solid var(--border-color)" }}>
                <th className="text-left py-2 pr-3">渠道</th>
                <th className="text-right py-2 pr-3">售价($)</th>
                <th className="text-right py-2 pr-3">运费单价(¥/kg)</th>
                <th className="text-right py-2 pr-3">单件运费($)</th>
                <th className="text-right py-2 pr-3">单件利润($)</th>
                <th className="text-right py-2 pr-3">毛利率</th>
                <th className="text-center py-2">是否盈利</th>
              </tr></thead>
              <tbody>
                {(["sea", "air", "express"] as const).map(mode => {
                  const c = costTable.channels[mode];
                  if (!c) return null;
                  return (
                    <tr key={mode} style={{ borderBottom: "1px solid var(--border-color)" }}>
                      <td className="py-2 pr-3">{c.label}</td>
                      <td className="py-2 pr-3 text-right">${costTable.price.toFixed(2)}</td>
                      <td className="py-2 pr-3 text-right">￥{c.freight_fee}/kg</td>
                      <td className="py-2 pr-3 text-right">{c.freight_fee_usd != null ? `$${c.freight_fee_usd.toFixed(2)}` : "-"}</td>
                      <td className="py-2 pr-3 text-right font-mono" style={{ color: c.profit == null ? "var(--text-tertiary)" : c.profit >= 0 ? "var(--accent-green)" : "var(--accent-red)" }}>
                        {c.profit != null ? `$${c.profit.toFixed(2)}` : "-"}
                      </td>
                      <td className="py-2 pr-3 text-right">{c.margin != null ? `${(c.margin * 100).toFixed(1)}%` : "-"}</td>
                      <td className="py-2 text-center">
                        <span className="px-2 py-0.5 rounded text-xs font-medium"
                          style={{ backgroundColor: c.profit == null ? "var(--bg-tertiary)" : c.profitable ? "#dcfce7" : "#fee2e2", color: c.profit == null ? "var(--text-tertiary)" : c.profitable ? "#166534" : "#dc2626" }}>
                          {c.profit == null ? "未计算" : c.profitable ? "盈利" : "亏损"}
                        </span>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
            <p className="text-sm" style={{ borderLeft: `4px solid ${costTable.conclusion_ok ? "var(--accent-green)" : "var(--accent-red)"}`, paddingLeft: 10 }}>
              {costTable.conclusion}
            </p>
            {costTable.cost_price_cny != null && (
              <p className="text-xs mt-2" style={{ color: "var(--text-tertiary)" }}>
                采购成本（ERP cg_price，人民币）：￥{costTable.cost_price_cny} / 件（≈ ${costTable.unit_cost.toFixed(4)} USD，按汇率 {costTable.exchange_rate ?? 7.2}）
              </p>
            )}
            <p className="text-xs mt-1" style={{ color: "var(--text-tertiary)" }}>
              显示毛重：{costTable.display_weight_kg?.toFixed(6) ?? "-"} kg（{costTable.display_weight_label ?? "-"}）｜ 计费重量：{costTable.chargeable_weight_kg?.toFixed(6) ?? "-"} kg（{costTable.chargeable_weight_label ?? "-"}）｜ 体积重：{costTable.volume_weight_kg?.toFixed(6) ?? "-"} kg ｜ 仓储费：${costTable.storage_fee?.toFixed(4) ?? "-"} / 件 / 月
              {costTable.storage_fee_basis === "volume"
                ? `（${costTable.storage_volume_cf?.toFixed(4) ?? 0} ft³ × $${costTable.storage_rate_usd_per_cf?.toFixed(2) ?? "-"}/ft³，${costTable.is_storage_peak ? "10-12月旺季" : "1-9月淡季"}）`
                : costTable.storage_fee_basis === "override"
                  ? "（成本表手工覆盖）"
                  : "（缺少包装尺寸，使用兜底值）"}
            </p>
            {costTable.channels.sea && (
              <p className="text-xs mt-1" style={{ color: "var(--text-tertiary)" }}>
                海运成本明细：MC ${costTable.channels.sea.mc?.toFixed(2)}（采购+运费）｜P卡 ${costTable.channels.sea.packing_card?.toFixed(2)}｜分拣 ${costTable.channels.sea.sorting_fee?.toFixed(2)}｜佣金 ${costTable.channels.sea.referral_fee?.toFixed(2)}｜入库 ${costTable.channels.sea.inbound_fee?.toFixed(2)}｜仓储 ${costTable.channels.sea.storage_fee?.toFixed(2)}｜广告 ${costTable.channels.sea.ad_fee?.toFixed(2)}｜退货 ${costTable.channels.sea.return_loss?.toFixed(2)}｜附加 ${costTable.channels.sea.misc_fee?.toFixed(2)}
              </p>
            )}
          </>
        )}
      </div>

      {/* 历史对比趋势 */}
      <div className="card mt-6">
        <h2 className="text-lg font-semibold mb-1">历史对比趋势</h2>
        <p className="text-sm mb-4" style={{ color: "var(--text-tertiary)" }}>
          同一 ASIN 不同计算日期的采购评分与建议数量变化（共 {history.length} 次）
        </p>
        {history.length < 2 && (
          <p style={{ color: "var(--text-tertiary)" }}>暂无足够历史数据，连续多日计算后将在此形成趋势。</p>
        )}
        {history.length >= 2 && (
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <TrendChart
              title="采购评分"
              items={history}
              valueOf={h => h.purchase_score ?? 0}
              max={100}
              color="var(--accent-blue)"
            />
            <TrendChart
              title="建议采购数量"
              items={history}
              valueOf={h => h.suggested_qty ?? 0}
              max={Math.max(...history.map(h => h.suggested_qty ?? 0), 1)}
              color="var(--accent-green)"
            />
          </div>
        )}
      </div>

      {/* 分析过程溯源 */}
      <div className="card mt-6">
        <h2 className="text-lg font-semibold mb-1">分析过程溯源</h2>
        <p className="text-sm mb-4" style={{ color: "var(--text-tertiary)" }}>
          每一步的输入数据、分析结果和判断依据（共 {steps.length} 步）
        </p>
        {steps.length === 0 && <p style={{ color: "var(--text-tertiary)" }}>暂无步骤记录（需重新触发计算后生成）</p>}
        <div className="space-y-2">
          {steps.map(step => (
            <div key={step.step_no} className="rounded-lg" style={{ border: "1px solid var(--border-color)" }}>
              <button
                className="w-full flex items-center gap-3 px-4 py-3 text-left"
                onClick={() => setExpandedStep(expandedStep === step.step_no ? null : step.step_no)}
              >
                <span className="w-7 h-7 rounded-full flex items-center justify-center text-xs font-bold"
                  title={step.step_no >= 100 ? "新品决策步骤" : undefined}
                  style={{ backgroundColor: step.status === "error" ? "#fee2e2" : "var(--bg-tertiary)", color: step.status === "error" ? "#dc2626" : "var(--text-primary)" }}>
                  {step.step_no >= 100 ? `N${step.step_no - 100}` : step.step_no}
                </span>
                <span className="flex-1 font-medium text-sm">{step.step_name}</span>
                {step.reason && <span className="text-xs truncate max-w-[40%]" style={{ color: "var(--text-tertiary)" }}>{step.reason}</span>}
                <span className="text-xs" style={{ color: "var(--text-tertiary)" }}>{expandedStep === step.step_no ? "▲" : "▼"}</span>
              </button>
              {expandedStep === step.step_no && (
                <div className="px-4 pb-4 pt-1 text-sm space-y-3" style={{ borderTop: "1px solid var(--border-color)" }}>
                  {step.reason && (
                    <div>
                      <p className="text-xs mb-1 font-medium" style={{ color: "var(--text-tertiary)" }}>判断依据</p>
                      <p className="whitespace-pre-wrap">{step.reason}</p>
                    </div>
                  )}
                  {step.output != null && (
                    <div>
                      <p className="text-xs mb-1 font-medium" style={{ color: "var(--text-tertiary)" }}>分析结果</p>
                      <pre className="rounded p-2 overflow-x-auto text-xs" style={{ backgroundColor: "var(--bg-tertiary)" }}>
                        {JSON.stringify(step.output, null, 2)}
                      </pre>
                    </div>
                  )}
                  {step.input != null && (
                    <div>
                      <p className="text-xs mb-1 font-medium" style={{ color: "var(--text-tertiary)" }}>输入数据</p>
                      <pre className="rounded p-2 overflow-x-auto text-xs" style={{ backgroundColor: "var(--bg-tertiary)" }}>
                        {JSON.stringify(step.input, null, 2)}
                      </pre>
                    </div>
                  )}
                  {step.computed_at && (
                    <p className="text-xs" style={{ color: "var(--text-tertiary)" }}>计算时间：{step.computed_at}</p>
                  )}
                </div>
              )}
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

const TREND_PLOT_H = 128;
const TREND_COL_W = 40;

function TrendChart({ title, items, valueOf, max, color }: {
  title: string;
  items: HistoryItem[];
  valueOf: (h: HistoryItem) => number;
  max: number;
  color: string;
}) {
  const safeMax = max > 0 ? max : 1;
  return (
    <div>
      <h3 className="text-sm font-semibold mb-3">{title}</h3>
      <div className="overflow-x-auto pb-1">
        <div className="min-w-max">
          <div className="flex items-end gap-1">
            {items.map(h => {
              const v = valueOf(h);
              const hgt = v > 0 ? Math.min(Math.max((v / safeMax) * TREND_PLOT_H, 4), TREND_PLOT_H) : 2;
              return (
                <div key={h.calc_date} className="shrink-0 flex flex-col items-center" style={{ width: TREND_COL_W }}
                  title={`${h.calc_date}：${v}`}>
                  <span className="w-full h-4 leading-4 text-center text-[10px] truncate"
                    style={{ color: "var(--text-secondary)" }}>
                    {v > 0 ? v : ""}
                  </span>
                  <div className="w-5 rounded-t" style={{ height: `${hgt}px`, backgroundColor: color, opacity: v > 0 ? 0.9 : 0.3 }} />
                </div>
              );
            })}
          </div>
          <div className="flex items-start gap-1 border-t pt-1" style={{ borderColor: "var(--border-color)" }}>
            {items.map(h => (
              <span key={h.calc_date} className="shrink-0 text-center text-[10px] whitespace-nowrap"
                style={{ width: TREND_COL_W, color: "var(--text-tertiary)" }}>
                {h.calc_date.slice(5)}
              </span>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}

/** 评分雷达图（新品四维 / 老品六维，纯 SVG，无第三方依赖）
 *  threshold: 门槛分（0-100），会在图上画出虚线门槛环；
 *  muted: 未评分占位态（灰色、不显示分值）
 */
function SixDimRadar({ dims, threshold, muted = false }: {
  dims: Record<string, any>;
  threshold?: number;
  muted?: boolean;
}) {
  const entries = Object.entries(dims || {}).filter(
    ([, d]) => d && typeof d === "object" && !Array.isArray(d) && typeof d.value === "number"
  );
  if (entries.length === 0) return null;

  // 4 维时把轴错开 45°（落在四个对角），避免左右两条水平轴的标签与分值文字相互重叠
  const W = 380, H = 300, cx = W / 2, cy = H / 2 + 4;
  const offset = entries.length === 4 ? 45 : 0;
  const R = entries.length === 4 ? 94 : 86;
  const pt = (i: number, ratio: number): [number, number] => {
    const ang = ((-90 + offset + i * (360 / entries.length)) * Math.PI) / 180;
    return [cx + R * ratio * Math.cos(ang), cy + R * ratio * Math.sin(ang)];
  };
  // 文本对齐：按所在方位决定 start/middle/end，避免长中文标签跑出画布
  const anchorAt = (x: number): "start" | "middle" | "end" =>
    x - cx > 14 ? "start" : x - cx < -14 ? "end" : "middle";
  const grid = [0.25, 0.5, 0.75, 1]
    .map(r => entries.map((_, i) => pt(i, r).join(",")).join(" "));
  const valuePoly = entries
    .map(([, d], i) => pt(i, Math.min(Math.max((d.value || 0) / 100, 0), 1)).join(","))
    .join(" ");
  const ringPoly = typeof threshold === "number"
    ? entries.map((_, i) => pt(i, Math.min(Math.max(threshold / 100, 0), 1)).join(",")).join(" ")
    : null;

  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="w-full max-w-md mx-auto" role="img" aria-label="评分雷达图">
      {grid.map((points, i) => (
        <polygon key={i} points={points} fill="none" stroke="var(--border-color)" strokeWidth={1} />
      ))}
      {ringPoly && (
        <polygon points={ringPoly} fill="none" stroke="#f59e0b" strokeWidth={1.5}
          strokeDasharray="5 4" />
      )}
      {entries.map(([k, d], i) => {
        const [x, y] = pt(i, 1.26);
        const [vx, vy] = pt(i, 1);
        const [lx, ly] = pt(i, 1.08);
        const value = Math.round(d.value || 0);
        return (
          <g key={k}>
            <line x1={cx} y1={cy} x2={vx} y2={vy} stroke="var(--border-color)" strokeWidth={1} />
            <text x={x} y={y} textAnchor={anchorAt(x)} dominantBaseline="middle" fontSize="10.5"
              fill="var(--text-secondary)">
              {d.label || k}
            </text>
            <text x={lx} y={ly} textAnchor={anchorAt(lx)} dominantBaseline="middle" fontSize="11" fontWeight="bold"
              fill={muted ? "var(--text-tertiary)" : "var(--text-primary)"}>
              {muted ? "—" : value}
            </text>
          </g>
        );
      })}
      <polygon points={valuePoly}
        fill={muted ? "rgba(148,163,184,.12)" : "rgba(59,130,246,.22)"}
        stroke={muted ? "#94a3b8" : "#3b82f6"} strokeWidth={2} strokeLinejoin="round" />
    </svg>
  );
}

// 新品四维评分维度顺序（与后端 calc_new_product_score_4d 的 FOUR_DIM_WEIGHTS 一致）
const FOUR_DIM_ORDER = ["ad_score", "gross_profit_score", "cost_profit_score", "remaining_days_score"];
const FOUR_DIM_LABELS: Record<string, string> = {
  ad_score: "广告指标(ACOS)",
  gross_profit_score: "近30天毛利率",
  cost_profit_score: "成本表单件利润",
  remaining_days_score: "到货后剩余售卖天数",
};

/** 四维评分可视化面板：雷达图（含门槛环）+ 总分/门槛进度 + 维度明细
 *
 *  - 已评分：展示四维雷达、总分与门槛线、各维度分值/权重/贡献/判定依据；
 *  - 未进入评分（被前置门禁拦截）：展示灰色四维框架 + 拦截原因，避免"评分明细空白"。
 */
function FourDimScorePanel({ dims, score4d, steps, reason }: {
  dims: Record<string, any>;
  score4d: any;
  steps: any[];
  reason?: string;
}) {
  const hasDims = !!dims && Object.keys(dims).length > 0;
  // 真实维度 = 带数值 value 的对象（score_detail 顶层混有 triggered/level/plan 等非维度字段）
  const realDimKeys = hasDims
    ? Object.keys(dims).filter(k => dims[k] && typeof dims[k] === "object" && typeof dims[k].value === "number")
    : [];
  const hasRealDims = realDimKeys.length > 0;
  // 四维按固定顺序展示；历史记录若是六维评分，则按原顺序全量展示；无评分则展示四维空框架
  const orderedKeys = hasRealDims
    ? (FOUR_DIM_ORDER.some(k => realDimKeys.includes(k)) ? FOUR_DIM_ORDER.filter(k => realDimKeys.includes(k)) : realDimKeys)
    : FOUR_DIM_ORDER;
  const entries: [string, any][] = orderedKeys.map((k): [string, any] => [
    k,
    (hasRealDims ? dims[k] : null) || { value: 0, weight: FOUR_DIM_ORDER.includes(k) ? (k === "ad_score" || k === "gross_profit_score" ? 0.3 : 0.2) : 0,
                   label: FOUR_DIM_LABELS[k] || k },
  ]);
  const weightedTotal = hasRealDims
    ? entries.reduce((sum, [, d]) => sum + (Number(d.value) || 0) * (Number(d.weight) || 0), 0)
    : null;
  const total = score4d?.total != null ? Number(score4d.total) : (weightedTotal != null ? Math.round(weightedTotal * 10) / 10 : null);
  const threshold = score4d?.pass_score != null ? Number(score4d.pass_score) : 85;
  const passed = total != null ? total >= threshold : null;
  // 未评分时：取门禁流程里第一条未通过的步骤作为拦截原因
  const failedStep = (steps || []).find((s: any) => s && s.status === "fail");
  const blocked = !hasRealDims
    ? (failedStep ? `${failedStep.name}：${failedStep.reason || ""}` : (reason || "未通过前置门禁，未进入四维评分"))
    : null;

  return (
    <div className="space-y-3">
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-3 items-center">
        <SixDimRadar dims={Object.fromEntries(entries)} threshold={threshold} muted={!hasRealDims} />
        <div className="space-y-2">
          <div className="flex items-end gap-2">
            <span className="text-3xl font-bold"
              style={{ color: total == null ? "var(--text-tertiary)" : passed ? "var(--accent-green)" : "var(--accent-orange)" }}>
              {total == null ? "未评分" : total}
            </span>
            {total != null && (
              <span className="text-xs mb-1" style={{ color: "var(--text-tertiary)" }}>总分 / 100</span>
            )}
            {total != null && (
              <span className="px-2 py-0.5 rounded text-xs font-medium mb-1"
                style={{ backgroundColor: passed ? "#dcfce7" : "#fef3c7", color: passed ? "#166534" : "#a16207" }}>
                {passed ? "达标" : "未达门槛"}
              </span>
            )}
          </div>
          {/* 门槛进度条：85 分处画门槛刻度 */}
          <div className="relative h-2 rounded-full" style={{ backgroundColor: "var(--bg-tertiary)" }}>
            <div className="h-2 rounded-full transition-all"
              style={{
                width: `${Math.min(Math.max((total ?? 0), 0), 100)}%`,
                backgroundColor: passed ? "var(--accent-green)" : "var(--accent-orange)",
              }} />
            <div className="absolute top-[-3px] h-[14px] w-[2px]" title={`门槛 ${threshold} 分`}
              style={{ left: `${Math.min(threshold, 100)}%`, backgroundColor: "#f59e0b" }} />
          </div>
          <p className="text-[10px]" style={{ color: "var(--text-tertiary)" }}>
            门槛 {threshold} 分（虚线为门槛环）；总分 = Σ(维度分 × 权重)，满分 100
          </p>
          {fourDimNotes(score4d)}
        </div>
      </div>

      {!hasRealDims && (
        <div className="rounded-lg p-2.5 text-xs" style={{ backgroundColor: "rgba(245,158,11,.08)", color: "var(--text-secondary)" }}>
          <b style={{ color: "#a16207" }}>未进入四维评分</b>：{blocked}
          <div className="mt-1 text-[11px]" style={{ color: "var(--text-tertiary)" }}>
            四维评分只在通过前置门禁（新品触发条件 → ACOS → 成本表 → 剩余售卖天数）后计算，
            总分 ≥ {threshold} 分才触发采购。
          </div>
        </div>
      )}

      <div className="space-y-2">
        {entries.map(([key, d]: [string, any]) => {
          const value = Number(d.value) || 0;
          const weightPct = Math.round((Number(d.weight) || 0) * 100);
          const contribution = Math.round(value * (Number(d.weight) || 0) * 10) / 10;
          const color = !hasRealDims ? "#94a3b8" : value >= 80 ? "var(--accent-green)"
            : value >= 60 ? "var(--accent-orange)" : "var(--accent-red)";
          return (
            <div key={key}>
              <div className="flex justify-between text-xs mb-0.5">
                <span>{d.label || FOUR_DIM_LABELS[key] || key}</span>
                <span className="font-medium" style={{ color }}>
                  {hasRealDims ? `${value}分` : "未计算"}
                  <span className="ml-1 font-normal" style={{ color: "var(--text-tertiary)" }}>
                    ×{weightPct}%{hasRealDims ? ` = ${contribution}` : ""}
                  </span>
                </span>
              </div>
              <div className="w-full h-1.5 rounded-full" style={{ backgroundColor: "var(--bg-tertiary)" }}>
                <div className="h-1.5 rounded-full transition-all"
                  style={{ width: `${Math.min(Math.max(value, 0), 100)}%`, backgroundColor: color }} />
              </div>
              {hasRealDims && d.detail && (
                <p className="text-[10px] mt-0.5" style={{ color: "var(--text-tertiary)" }}>{d.detail}</p>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}

/** 四维评分附注：毛利为负需人工审核（后端 score_4d.notes） */
function fourDimNotes(score4d: any) {
  const notes: string[] = Array.isArray(score4d?.notes) ? score4d.notes : [];
  if (notes.length === 0) return null;
  return (
    <div className="space-y-1">
      {notes.map((n, i) => (
        <p key={i} className="text-[11px] rounded px-2 py-1"
          style={{ backgroundColor: "rgba(239,68,68,.08)", color: "#b91c1c" }}>
          {n}
        </p>
      ))}
    </div>
  );
}

function OldProductAdvanceAddCard({
  data,
  latest,
  loading,
  error,
  onRefresh,
}: {
  data: OldProductAdvanceAddResult;
  latest: boolean;
  loading: boolean;
  error: string | null;
  onRefresh: () => void;
}) {
  const isPurchase = data.decision.key === "purchase";
  const isMissing = data.decision.key === "data_missing";
  const color = isPurchase ? "#b45309" : isMissing ? "#b91c1c" : "#1d4ed8";
  const quantity = data.quantity;
  const showFirstQty = quantity.first_add_qty != null && !isMissing;
  const showFinalQty = quantity.final_add_qty != null
    && (isPurchase || (data.decision.key === "observe" && quantity.final_add_qty > 0));
  const risks = Array.from(new Set([
    ...(data.ai.risks || []),
    ...(data.data_issues || []),
  ]));
  const inventoryText = data.inventory.current_inventory != null
    ? `${data.inventory.current_inventory.toLocaleString()} 套`
    : "数据缺失";
  const inTransitText = data.inventory.in_transit_total != null
    ? `${data.inventory.in_transit_total.toLocaleString()} 套`
    : "数据缺失";
  const field = (label: string, value: ReactNode) => (
    <div className="flex justify-between gap-4 py-1.5 text-sm"
      style={{ borderBottom: "1px solid var(--border-color)" }}>
      <span className="shrink-0" style={{ color: "var(--text-tertiary)" }}>{label}</span>
      <span className="text-right font-medium" style={{ color: "var(--text-primary)" }}>{value}</span>
    </div>
  );

  return (
    <div className="card mb-6" style={{ borderLeft: `6px solid ${color}` }}>
      <div className="flex flex-wrap items-start justify-between gap-3 mb-3">
        <div>
          <h2 className="text-lg font-semibold" style={{ color }}>
            {data.decision.title}
          </h2>
          <p className="text-xs mt-1" style={{ color: "var(--text-tertiary)" }}>
            独立老品季节性提前加订计算，不参与本页现有补货评分与采购建议
          </p>
        </div>
        {latest && (
          <button
            onClick={onRefresh}
            disabled={loading}
            className="px-3 py-1.5 rounded-md text-sm font-medium text-white"
            style={{ backgroundColor: loading ? "#94a3b8" : "var(--accent-blue)" }}
          >
            {loading ? "分析中..." : "刷新AI分析"}
          </button>
        )}
      </div>

      <p className="font-semibold mb-2">老品加订第一批提醒：</p>
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-x-8">
        <div>
          {field("产品品名", data.product_name || "—")}
          {field("ASIN", data.asin)}
          {field("预计开售日期", data.listing_date || "—")}
          {field("距开售日期", `${data.days_until_listing} 天`)}
          {field("上一个周期总销量", data.history.sales != null ? `${data.history.sales.toLocaleString()} 套` : "历史数据缺失")}
          {field("上一个周期利润率", fmtPercent(data.history.profit_rate))}
          {field("上一个周期区间", data.history.period_start && data.history.period_end ? `${data.history.period_start} ～ ${data.history.period_end}` : "无数据")}
        </div>
        <div>
          {field("上一周期广告总花费", data.history.ad_spend != null ? `$${data.history.ad_spend.toFixed(2)}` : "无数据")}
          {field("上一周期广告归因销售额", data.history.ad_sales != null ? `$${data.history.ad_sales.toFixed(2)}` : "无数据")}
          {field("上一周期广告总 ACOS", fmtPercent(data.history.acos))}
          {field("当前 Listing 评分", data.listing_rating != null ? data.listing_rating.toFixed(1) : "无数据")}
          {field("当前可用库存", inventoryText)}
          {field(
            "库存组成",
            `FBA可售 ${data.inventory.fba_available ?? "—"} + FBA预留 ${data.inventory.fba_reserved ?? "—"} + FBA在途 ${data.inventory.fba_inbound ?? "—"} + 待调仓 ${data.inventory.fba_fc_transfers ?? "—"} + 本地仓 ${data.inventory.local_stock ?? "—"} + 采购待到货 ${data.inventory.purchase_on_order ?? "—"}`,
          )}
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-x-8 mt-1">
        {field(
          "其中在途库存（已计入当前可用库存）",
          inTransitText,
        )}
        {field(
          "在途组成",
          `FBA在途 ${data.inventory.fba_inbound ?? "—"} + 采购待到货 ${data.inventory.purchase_on_order ?? "—"}`,
        )}
        {isPurchase && showFirstQty && field(
          "首批建议加订数量",
          `${quantity.first_add_qty?.toLocaleString()} 套`,
        )}
        {isPurchase && showFinalQty && field(
          "最终建议第一批采购数量",
          `${quantity.final_add_qty?.toLocaleString()} 套`,
        )}
        {!isPurchase && showFinalQty && field(
          "加订数量",
          `${quantity.final_add_qty?.toLocaleString()} 套`,
        )}
        {quantity.first_add_qty != null && !quantity.box_quantity && field(
          "整箱状态",
          `${quantity.first_add_qty.toLocaleString()} 套（理论量，箱规待补）`,
        )}
      </div>

      <div className="rounded-md p-3 mt-3" style={{ backgroundColor: "var(--bg-tertiary)" }}>
        <p className="text-xs font-semibold mb-1" style={{ color: "var(--text-secondary)" }}>
          {data.ai.status === "success" ? "AI 分析结论" : "规则说明"}
        </p>
        <p className="text-sm whitespace-pre-wrap" style={{ color: "var(--text-secondary)" }}>
          {data.ai.analysis || "AI 分析尚未生成，可点击“刷新AI分析”。"}
        </p>
        {data.ai.status !== "success" && data.ai.analysis && (
          <p className="text-[11px] mt-1" style={{ color: "var(--text-tertiary)" }}>
            AI 未启用或调用失败，当前展示规则说明，不影响加订分类和数量。
          </p>
        )}
      </div>

      <div className="mt-3">
        <p className="text-xs font-semibold mb-1" style={{ color: "var(--text-secondary)" }}>
          采购风险及 Listing 优化提醒
        </p>
        {risks.length > 0 ? (
          <ul className="list-disc pl-5 text-xs space-y-0.5" style={{ color: "var(--text-secondary)" }}>
            {risks.map((risk, i) => <li key={`${risk}-${i}`}>{risk}</li>)}
          </ul>
        ) : (
          <p className="text-xs" style={{ color: "var(--text-tertiary)" }}>暂无额外风险提示。</p>
        )}
      </div>

      <details className="mt-3 text-xs" style={{ color: "var(--text-tertiary)" }}>
        <summary className="cursor-pointer">查看数据来源与计算口径</summary>
        <div className="mt-2 space-y-1">
          <p>预计开售日期：festival_calendar.listing_start。</p>
          <p>上一个周期：{data.history.period_start || "—"} ～ {data.history.period_end || "—"}，覆盖 {data.history.months ?? 0} 个自然月。</p>
          <p>销量、利润：领星经营利润报表按上一完整生命周期区间汇总；不再使用去年整年。</p>
          <p>Listing评分：products.stars；箱规：products.box_quantity。</p>
          <p>库存：products为主，缺失项使用最新inventory_snapshots补充。</p>
          <p>利润率使用领星经营利润报表官方 grossRate；销量使用同一报表的 totalSalesQuantity。</p>
          <p>公式扣减库存 = FBA可售 + FBA预留（总） + FBA在途 + 待调仓 + 本地仓库 + 采购待到货，与普通分析的可用库存口径一致。</p>
          <p>箱规缺失时仅展示理论加订量，不输出最终采购数量。</p>
        </div>
      </details>

      {error && <p className="text-sm mt-2" style={{ color: "var(--accent-red)" }}>{error}</p>}
    </div>
  );
}
