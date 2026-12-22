"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { api, type DailyReport, type DailyReportResultsPage } from "@/lib/api";
import ConfirmButton from "@/components/ConfirmButton";
import { useAuth } from "@/lib/auth";

const LEVEL_STYLE: Record<string, { bg: string; color: string }> = {
  "立即采购": { bg: "#fef3c7", color: "#92400e" },
  "观察": { bg: "#dbeafe", color: "#1e40af" },
  "暂停": { bg: "#f1f5f9", color: "#64748b" },
  "终止": { bg: "#fee2e2", color: "#dc2626" },
  "未触发": { bg: "#f1f5f9", color: "#64748b" },
};

const ALERT_STYLE: Record<string, { bg: string; color: string }> = {
  "立即采购": { bg: "#fef3c7", color: "#92400e" },
  "观察": { bg: "#dbeafe", color: "#1e40af" },
  "断货风险": { bg: "#fee2e2", color: "#dc2626" },
};

function fmtPercent(value: number | null | undefined) {
  return value == null ? "—" : `${(value * 100).toFixed(1)}%`;
}

export default function DailyReportPage() {
  const { can } = useAuth();
  const canPush = can("func.daily_report.push");
  const canAi = can("func.ai.evaluate");
  const [report, setReport] = useState<DailyReport | null>(null);
  const [resultPage, setResultPage] = useState<DailyReportResultsPage | null>(null);
  const [loading, setLoading] = useState(true);
  const [pushing, setPushing] = useState(false);
  const [aiRunning, setAiRunning] = useState(false);
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);

  const loadReport = useCallback(() => {
    setLoading(true);
    Promise.all([
      api.calculation.dailyReportSummary(),
      api.calculation.dailyReportResults({ page: 1, page_size: 50 }),
    ])
      .then(([summary, results]) => {
        setReport(summary);
        setResultPage(results);
      })
      .catch(() => setReport(null))
      .finally(() => setLoading(false));
  }, []);

  const loadResultPage = async (page: number) => {
    const next = await api.calculation.dailyReportResults({
      page,
      page_size: resultPage?.page_size ?? 50,
    });
    setResultPage(next);
    setReport((current) => current ? {
      ...current,
      calc_date: next.calc_date,
      data_date: next.data_date,
    } : current);
  };

  useEffect(() => { loadReport(); }, [loadReport]);

  const pushToFeishu = async () => {
    setPushing(true);
    setMessage(null);
    try {
      const res = await api.calculation.pushReport();
      setMessage({ ok: true, text: `${res.message}（${res.summary.immediate_count} 个立即采购，已@负责人）` });
    } catch (e) {
      setMessage({ ok: false, text: e instanceof Error ? e.message : "推送失败" });
    } finally {
      setPushing(false);
    }
  };

  const genAiReport = async () => {
    setAiRunning(true);
    setMessage(null);
    try {
      const enriched = await api.ai.dailyReport();
      setReport(enriched);
      setMessage({ ok: true, text: "AI 日报已生成（每条重点提醒含全面分析）" });
    } catch (e) {
      setMessage({ ok: false, text: e instanceof Error ? e.message : "AI 日报生成失败" });
    } finally {
      setAiRunning(false);
    }
  };

  const stats = [
    ["总 ASIN", report?.total_asins, ""],
    ["立即采购", report?.immediate_count, "var(--accent-orange)"],
    ["观察", report?.observe_count, "var(--accent-blue)"],
    ["暂停", report?.pause_count, "var(--accent-green)"],
    ["断货风险", report?.stockout_count, "var(--accent-red)"],
  ] as const;

  return (
    <div>
      <div className="flex flex-wrap items-center justify-between gap-3 mb-6">
        <h1 className="text-2xl font-bold">采购日报</h1>
        <div className="flex gap-2">
          <button onClick={genAiReport} disabled={aiRunning || !canAi}
            className="px-4 py-1.5 rounded-md text-sm font-medium"
            style={{ backgroundColor: aiRunning ? "#94a3b8" : "var(--bg-tertiary)", color: "var(--text-primary)" }}>
            {aiRunning ? "AI 生成中..." : "AI 生成日报"}
          </button>
          {report && <ConfirmButton onConfirm={pushToFeishu} disabled={pushing || !canPush}
            confirmText="确认推送到飞书？"
            className="px-4 py-1.5 rounded-md text-sm font-medium text-white"
            style={{ backgroundColor: pushing ? "#94a3b8" : "var(--accent-green)" }}>{pushing ? "推送中..." : "推送飞书（@负责人）"}</ConfirmButton>}
        </div>
      </div>
      {message && (
        <div className="card mb-4 text-sm" style={{ borderLeft: `4px solid ${message.ok ? "var(--accent-green)" : "var(--accent-red)"}`, color: message.ok ? "inherit" : "var(--accent-red)" }}>
          {message.text}
        </div>
      )}
      {loading && <p>加载中...</p>}
      {!loading && !report && <div className="card text-center py-12" style={{ color: "var(--text-tertiary)" }}>暂无日报数据</div>}
      {report && (
        <>
          <p className="text-sm mb-4" style={{ color: "var(--text-tertiary)" }}>
            日期：{report.calc_date}{report.data_date && report.data_date !== report.calc_date ? `（数据截至 ${report.data_date}）` : ""}
          </p>
          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-4 mb-6">
            {stats.map(([label, val, color]) => (
              <div key={label} className="stat-card" style={{ borderLeft: color ? `4px solid ${color}` : "" }}>
                <p className="text-sm" style={{ color: "var(--text-tertiary)" }}>{label}</p>
                <p className="text-2xl font-bold" style={{ color: color || "inherit" }}>{val ?? "-"}</p>
              </div>
            ))}
          </div>
          <div className="card mb-6 text-sm" style={{ borderLeft: "4px solid #16a34a" }}>
            <span className="font-semibold">🌱 老品季节性提前加订：</span>
            <span className="ml-2">建议采购 {report.advance_add_summary?.purchase ?? 0}</span>
            <span className="mx-2">｜</span>
            <span>建议观察 {report.advance_add_summary?.observe ?? 0}</span>
            <span className="mx-2">｜</span>
            <span>数据待核实 {report.advance_add_summary?.data_missing ?? 0}</span>
          </div>
          {(report.advance_add_items?.length ?? 0) > 0 && (
            <div className="card mb-6">
              <h2 className="text-lg font-semibold mb-3">🌱 老品提前加订明细</h2>
              <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
                {(["purchase", "observe", "data_missing"] as const).map(key => {
                  const labels = { purchase: "建议采购", observe: "观察", data_missing: "数据待核实" };
                  const rows = (report.advance_add_items ?? []).filter(item => item.decision.key === key);
                  return (
                    <div key={key} className="rounded-lg p-3" style={{ backgroundColor: "var(--bg-tertiary)" }}>
                      <p className="font-semibold mb-2">{labels[key]}（{rows.length}）</p>
                      {rows.length === 0 && <p className="text-xs" style={{ color: "var(--text-tertiary)" }}>无</p>}
                      {rows.slice(0, 8).map(item => (
                        <div key={item.id} className="py-2 text-xs" style={{ borderTop: "1px solid var(--border-color)" }}>
                          <div className="font-medium">{item.product_name || item.asin}</div>
                          <div style={{ color: "var(--text-tertiary)" }}>
                            {item.asin} ｜ 开售 {item.listing_date || "-"} ｜ 上一个周期利润率 {fmtPercent(item.history.profit_rate)}
                            {key !== "data_missing" && ` ｜ 建议 ${item.quantity.final_add_qty ?? "-"} 件`}
                          </div>
                          {key === "data_missing" && item.data_issues.length > 0 && (
                            <div style={{ color: "var(--accent-red)" }}>{item.data_issues[0]}</div>
                          )}
                        </div>
                      ))}
                      {rows.length > 8 && (
                        <Link href={`/advance-add`} className="text-xs" style={{ color: "var(--accent-blue)" }}>
                          另有 {rows.length - 8} 个，查看完整清单 →
                        </Link>
                      )}
                    </div>
                  );
                })}
              </div>
            </div>
          )}

          {report.ai_summary && (
            <div className="card mb-6" style={{ borderLeft: "4px solid var(--accent-blue)" }}>
              <h2 className="text-lg font-semibold mb-2">🤖 AI 日报总结</h2>
              <p className="text-sm whitespace-pre-wrap" style={{ color: "var(--text-secondary)" }}>{report.ai_summary}</p>
            </div>
          )}

          <div className="card mb-6 overflow-x-auto">
            <h2 className="text-lg font-semibold mb-3">🔔 重点提醒（TOP{report.top_alerts.length}）</h2>
            {report.top_alerts.length === 0 && <p className="text-sm" style={{ color: "var(--text-tertiary)" }}>今日暂无风险提醒，整体库存状况良好</p>}
            {report.top_alerts.length > 0 && (
              <table className="data-table data-table-striped">
                <thead><tr>
                  <th className="text-left">ASIN</th>
                  <th className="text-left">产品名称</th>
                  <th className="text-center">提醒</th>
                  <th className="text-center">级别</th>
                  <th className="text-center">主运营负责人</th>
                  <th className="text-right">评分</th>
                  <th className="text-right">原始分</th>
                  <th className="text-right">利润率</th>
                  <th className="text-right">建议数量</th>
                  <th className="text-right">库存天数</th>
                  <th className="text-left">分析</th>
                </tr></thead>
                <tbody>{report.top_alerts.map(a => {
                  const ls = LEVEL_STYLE[a.purchase_level || ""] || LEVEL_STYLE["未触发"];
                  const as = ALERT_STYLE[a.alert_type || ""] || null;
                  return (
                    <tr key={a.asin}>
                      <td className="py-2 pr-3 font-mono text-xs whitespace-nowrap">{a.asin}</td>
                      <td className="py-2 pr-3 truncate max-w-[180px]">{a.product_name || "-"}</td>
                      <td className="py-2 pr-3 text-center">
                        {as && <span className="px-2 py-0.5 rounded text-xs font-medium" style={{ backgroundColor: as.bg, color: as.color }}>{a.alert_type}</span>}
                      </td>
                      <td className="py-2 pr-3 text-center">
                        {a.purchase_level && <span className="px-2 py-0.5 rounded text-xs font-medium" style={{ backgroundColor: ls.bg, color: ls.color }}>{a.purchase_level}</span>}
                      </td>
                      <td className="py-2 pr-3">
                        <span className="flex flex-wrap gap-1">
                          {a.primary_operator ? (
                            <span className="px-1.5 py-0.5 rounded text-xs font-medium" style={{ backgroundColor: "var(--bg-tertiary)" }}>{a.primary_operator}</span>
                          ) : "-"}
                        </span>
                      </td>
                      <td className="py-2 pr-3 text-right font-bold">{a.purchase_score ?? "-"}</td>
                      <td className="py-2 pr-3 text-right">{a.base_score ?? "-"}</td>
                      <td className="py-2 pr-3 text-right">
                        {a.profit_rate != null ? `${(a.profit_rate * 100).toFixed(1)}%` : "-"}
                      </td>
                      <td className="py-2 pr-3 text-right font-mono">{a.suggested_qty?.toLocaleString() ?? "-"}</td>
                      <td className="py-2 pr-3 text-right">{a.inventory_days ?? "-"}</td>
                      <td className="py-2 text-xs max-w-[300px]">
                        <span style={{ color: a.ai_analysis ? "var(--text-secondary)" : "var(--text-tertiary)" }}>
                          {a.alert_type === "断货风险"
                            ? (a.alert_reason || a.ai_analysis || a.purchase_trigger || "-")
                            : (a.ai_analysis || a.alert_reason || a.purchase_trigger || "-")}
                        </span>
                      </td>
                    </tr>
                  );
                })}</tbody>
              </table>
            )}
          </div>

          {(resultPage?.items.length ?? 0) > 0 && (
            <div className="card">
              <h2 className="text-lg font-semibold mb-3">所有 ASIN 结果（{resultPage?.result_total ?? 0}）</h2>
              <div className="overflow-x-auto max-h-96 overflow-y-auto">
                <table className="data-table">
                  <thead><tr>
                    <th className="text-left">ASIN</th>
                    <th className="text-left">产品名称</th>
                    <th className="text-left">主运营负责人</th>
                    <th className="text-center">评分</th>
                    <th className="text-center">原始分</th>
                    <th className="text-center">级别</th>
                    <th className="text-right">库存天数</th>
                    <th className="text-right">可用库存</th>
                    <th className="text-right">补货周期</th>
                    <th className="text-right">建议数量</th>
                  </tr></thead>
                  <tbody>{resultPage?.items.map((r, i) => (
                    <>
                      <tr key={r.asin || i}>
                        <td className="py-1.5 pr-3 font-mono text-xs whitespace-nowrap">{r.asin}</td>
                        <td className="py-1.5 pr-3 text-xs max-w-[200px] truncate">{r.product_name || "-"}</td>
                        <td className="py-1.5 pr-3 text-xs">
                          {r.primary_operator ? (
                            <span className="px-1.5 py-0.5 rounded text-[10px] font-medium mr-1" style={{ backgroundColor: "var(--bg-tertiary)" }}>{r.primary_operator}</span>
                          ) : "-"}
                        </td>
                        <td className="py-1.5 pr-3 text-center">{r.purchase_score ?? "-"}</td>
                        <td className="py-1.5 pr-3 text-center">{r.base_score ?? "-"}</td>
                        <td className="py-1.5 pr-3 text-center">
                          <span className="px-1.5 py-0.5 rounded text-xs" style={{
                            backgroundColor: r.purchase_level === "立即采购" ? "#fef3c7" : r.purchase_level === "观察" ? "#dbeafe" : "#f1f5f9",
                          }}>{r.purchase_level || "-"}</span></td>
                        <td className="py-1.5 pr-3 text-right">{r.inventory_days ?? "-"}</td>
                        <td className="py-1.5 pr-3 text-right font-mono">{r.available_stock?.toLocaleString() ?? "-"}</td>
                        <td className="py-1.5 pr-3 text-right">{r.replenishment_cycle ?? "-"}</td>
                        <td className="py-1.5 text-right font-mono">{r.suggested_qty?.toLocaleString() ?? "-"}</td>
                      </tr>
                      <tr key={`${r.asin || i}-detail`} style={{ background: "var(--bg-secondary)" }}>
                        <td colSpan={10} className="px-4 py-2 text-xs" style={{ color: "var(--text-secondary)" }}>
                          <div className="space-y-1">
                            {r.sales_trend && <div>📉 销量趋势：{r.sales_trend.text}</div>}
                            {(r.thirty_spend != null || r.acos_30d != null || r.profit_rate != null || r.est_profit_rate != null) && (
                              <div>
                                📣 广告/利润：
                                {r.thirty_spend != null && <>30天花费 ${r.thirty_spend.toFixed(2)}</>}
                                {r.ad_spend_ratio != null && <>（占销售额 {r.ad_spend_ratio}%）</>}
                                {r.acos_30d != null && <>｜ACOS {Math.round(r.acos_30d * 100)}%</>}
                                {r.profit_rate != null && <>｜利润率 {(r.profit_rate * 100).toFixed(1)}%</>}
                                {r.profit_rate == null && r.est_profit_rate != null && <>｜估算毛利率 {(r.est_profit_rate * 100).toFixed(1)}%</>}
                                {r.profit_rate == null && r.est_profit_rate == null && <>｜利润率待回填</>}
                              </div>
                            )}
                            {r.cost_table?.channels && (
                              <div>
                                📊 成本表（三渠道）：
                                {(["sea", "air", "express"] as const).map(mode => {
                                  const c = r.cost_table?.channels[mode];
                                  if (!c) return null;
                                  if (c.profit == null) return `${c.label} 未计算（缺少计费重量）`;
                                  const m = c.margin != null ? Math.round(c.margin * 100) : 0;
                                  return `${c.label} $${c.profit.toFixed(2)}（${m}%）${c.profitable ? "" : " ✗"}`;
                                }).filter(Boolean).join(" ｜ ")}
                                {r.cost_price_cny != null && r.cost_price != null && <>｜采购成本 ￥{r.cost_price_cny}（${r.cost_price.toFixed(2)}/件）</>}
                                {r.cost_table?.is_peak ? "（旺季运费）" : "（淡季运费）"}
                              </div>
                            )}
                            <div>
                              ⚡ 触发：{r.purchase_trigger || "-"}
                              {r.forecast_total != null && <> ｜ 📈 未来预测：{r.forecast_total.toLocaleString()} 件（{(r.forecast_months || []).map(m => `${parseInt(m.month.slice(5), 10)}月${m.forecast_qty}`).join(" · ") || "-"}）</>}
                            </div>
                            {r.score_detail_text && <div>🧮 评分明细：{r.score_detail_text}</div>}
                            {r.batch_plan_text && <div>📦 批次规划：{r.batch_plan_text}</div>}
                            {r.ai_analysis && <div>🤖 AI 分析：{r.ai_analysis}</div>}
                          </div>
                        </td>
                      </tr>
                    </>
                  ))}</tbody>
                </table>
              </div>
              <div className="mt-4 flex flex-wrap items-center justify-between gap-3 text-sm">
                <span style={{ color: "var(--text-tertiary)" }}>
                  第 {resultPage?.page ?? 1} / {resultPage?.total_pages ?? 1} 页
                </span>
                <div className="flex gap-2">
                  <button
                    type="button"
                    disabled={!resultPage || resultPage.page <= 1}
                    onClick={() => resultPage && void loadResultPage(resultPage.page - 1)}
                    className="rounded-md px-3 py-1.5 disabled:opacity-40"
                    style={{ backgroundColor: "var(--bg-tertiary)" }}
                  >
                    上一页
                  </button>
                  <button
                    type="button"
                    disabled={!resultPage || resultPage.page >= resultPage.total_pages}
                    onClick={() => resultPage && void loadResultPage(resultPage.page + 1)}
                    className="rounded-md px-3 py-1.5 disabled:opacity-40"
                    style={{ backgroundColor: "var(--bg-tertiary)" }}
                  >
                    下一页
                  </button>
                </div>
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
}
