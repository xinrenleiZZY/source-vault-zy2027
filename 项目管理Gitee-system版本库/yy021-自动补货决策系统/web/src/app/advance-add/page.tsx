"use client";

import { Fragment, useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { api, type OldProductAdvanceAddResult } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import InventoryFreshnessBadge from "@/components/InventoryFreshnessBadge";
import styles from "./advance-add.module.css";

type AdvanceAddItem = OldProductAdvanceAddResult & {
  product_level: string | null;
  primary_operator: string | null;
  operator: string | null;
  category: string | null;
};

type DecisionKey = "purchase" | "observe" | "data_missing" | "blocked";

const DECISIONS: Array<{ key: DecisionKey | ""; label: string }> = [
  { key: "", label: "全部" },
  { key: "purchase", label: "建议采购" },
  { key: "observe", label: "观察" },
  { key: "data_missing", label: "数据待核实" },
  { key: "blocked", label: "禁止加订" },
];

const COLUMN_WIDTHS = [100, 240, 110, 122, 152, 140, 136, 104, 100, 102, 160] as const;
const TABLE_MIN_WIDTH = COLUMN_WIDTHS.reduce((total, width) => total + width, 0);

function localDateString() {
  const now = new Date();
  const offset = now.getTimezoneOffset() * 60_000;
  return new Date(now.getTime() - offset).toISOString().slice(0, 10);
}

function fmtPercent(value: number | null | undefined) {
  return value == null ? "—" : `${(value * 100).toFixed(1)}%`;
}

function decisionStyle(key: string | null | undefined) {
  if (key === "purchase") return { background: "#fef3c7", color: "#92400e" };
  if (key === "observe") return { background: "#dbeafe", color: "#1e40af" };
  if (key === "data_missing") return { background: "#fee2e2", color: "#b91c1c" };
  if (key === "blocked") return { background: "#e2e8f0", color: "#334155" };
  return { background: "var(--bg-tertiary)", color: "var(--text-tertiary)" };
}

export default function AdvanceAddPage() {
  const { can } = useAuth();
  const canManage = can("page.advance_add_manage");
  const [analysisDate, setAnalysisDate] = useState(localDateString);
  const [decision, setDecision] = useState<DecisionKey | "">("");
  const [keyword, setKeyword] = useState("");
  const [festival, setFestival] = useState("");
  const [productLevel, setProductLevel] = useState("");
  const [operator, setOperator] = useState("");
  const [data, setData] = useState<Awaited<ReturnType<typeof api.calculation.advanceAddResults>> | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [excluding, setExcluding] = useState<string | null>(null);
  const [excludedAsins, setExcludedAsins] = useState<Set<string>>(() => new Set());
  const [expanded, setExpanded] = useState<number | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const result = await api.calculation.advanceAddResults({
        analysis_date: analysisDate,
        decision: decision ? [decision] : undefined,
        keyword: keyword.trim() || undefined,
        festival: festival.trim() || undefined,
        product_level: productLevel || undefined,
        operator: operator.trim() || undefined,
        limit: 1000,
      });
      setData(result);
      setExcludedAsins(new Set(
        result.items.filter(item => item.is_excluded).map(item => item.asin),
      ));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "加载失败");
      setData(null);
    } finally {
      setLoading(false);
    }
  }, [analysisDate, decision, keyword, festival, productLevel, operator]);

  useEffect(() => {
    void load();
  }, [load]);

  const summary = data?.summary;
  const cards = useMemo(() => [
    { key: "total", label: "合计", hint: "当前分析日期进入 1–90 天窗口的可见结果", value: summary?.total ?? 0, color: "#0f766e" },
    { key: "purchase", label: "建议采购", hint: "上一个周期利润率 > 15%", value: summary?.purchase ?? 0, color: "#d97706" },
    { key: "observe", label: "观察", hint: "上一个周期利润率 0%–15%", value: summary?.observe ?? 0, color: "#2563eb" },
    { key: "data_missing", label: "数据待核实", hint: "利润、箱规、库存等关键数据不足", value: summary?.data_missing ?? 0, color: "#dc2626" },
    { key: "blocked", label: "禁止加订", hint: "上一个周期利润率为负，建议量固定为 0", value: summary?.blocked ?? 0, color: "#475569" },
  ], [summary]);

  const excludeItem = async (asin: string) => {
    setExcluding(asin);
    setError(null);
    try {
      const result = await api.calculation.addAdvanceAddExclusions([asin]);
      setExcludedAsins(current => new Set(current).add(asin));
      setNotice(result.message);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "加入排除列表失败");
    } finally {
      setExcluding(null);
    }
  };

  return (
    <div>
      <div className="flex flex-wrap items-start justify-between gap-3 mb-4">
        <div>
          <h1 className="text-2xl font-bold mb-2">老品提前加订</h1>
          <p className="text-sm" style={{ color: "var(--text-tertiary)" }}>
            独立于主补货评分，仅展示预计开售前 1–90 天的节日老品。同一天重新分析覆盖当天结果，历史分析日期保留。
          </p>
        </div>
        <div className="flex items-center gap-2">
          {canManage && (
            <Link href="/advance-add/manage"
              className="px-4 py-1.5 rounded-md text-sm font-medium border"
              style={{ borderColor: "var(--border-color)", color: "var(--text-primary)" }}>
              管理
            </Link>
          )}
          <button onClick={() => void load()} disabled={loading}
            className="px-4 py-1.5 rounded-md text-sm font-medium text-white"
            style={{ backgroundColor: loading ? "#94a3b8" : "var(--accent-blue)" }}>
            {loading ? "加载中..." : "刷新"}
          </button>
        </div>
      </div>

      <div className="card mb-4">
        <div className="flex flex-wrap items-end gap-3">
          <label className="text-sm">
            分析日期
            <input type="date" value={analysisDate} onChange={event => setAnalysisDate(event.target.value)}
              className="block mt-1 px-3 py-1.5 rounded-md border"
              style={{ backgroundColor: "var(--bg-secondary)", borderColor: "var(--border-color)", color: "var(--text-primary)" }} />
          </label>
          <label className="text-sm">
            分类
            <select value={decision} onChange={event => setDecision(event.target.value as DecisionKey | "")}
              className="block mt-1 px-3 py-1.5 rounded-md border"
              style={{ backgroundColor: "var(--bg-secondary)", borderColor: "var(--border-color)", color: "var(--text-primary)" }}>
              {DECISIONS.map(item => <option key={item.key} value={item.key}>{item.label}</option>)}
            </select>
          </label>
          <label className="text-sm">
            产品等级
            <select value={productLevel} onChange={event => setProductLevel(event.target.value)}
              className="block mt-1 px-3 py-1.5 rounded-md border"
              style={{ backgroundColor: "var(--bg-secondary)", borderColor: "var(--border-color)", color: "var(--text-primary)" }}>
              <option value="">全部等级</option>
              {["S", "A", "B", "C", "D"].map(level => <option key={level} value={level}>{level}</option>)}
            </select>
          </label>
          <label className="text-sm">
            节日
            <input value={festival} onChange={event => setFestival(event.target.value)} placeholder="精确节日名"
              className="block mt-1 px-3 py-1.5 rounded-md border w-40"
              style={{ backgroundColor: "var(--bg-secondary)", borderColor: "var(--border-color)", color: "var(--text-primary)" }} />
          </label>
          <label className="text-sm">
            负责人
            <input value={operator} onChange={event => setOperator(event.target.value)} placeholder="姓名模糊匹配"
              className="block mt-1 px-3 py-1.5 rounded-md border w-40"
              style={{ backgroundColor: "var(--bg-secondary)", borderColor: "var(--border-color)", color: "var(--text-primary)" }} />
          </label>
          <label className="text-sm">
            产品 / ASIN
            <input value={keyword} onChange={event => setKeyword(event.target.value)} placeholder="输入关键词"
              className="block mt-1 px-3 py-1.5 rounded-md border w-52"
              style={{ backgroundColor: "var(--bg-secondary)", borderColor: "var(--border-color)", color: "var(--text-primary)" }} />
          </label>
        </div>
      </div>

      <div className="grid grid-cols-2 lg:grid-cols-5 gap-4 mb-5">
        {cards.map(card => (
          <div key={card.key} className="stat-card" style={{ borderLeft: `4px solid ${card.color}` }}>
            <p className="text-sm" style={{ color: "var(--text-tertiary)" }}>{card.label}</p>
            <p className="text-3xl font-bold my-1" style={{ color: card.color }}>{card.value}</p>
            <p className="text-xs" style={{ color: "var(--text-tertiary)" }}>{card.hint}</p>
          </div>
        ))}
      </div>

      {error && <div className="card mb-4 text-sm" style={{ color: "var(--accent-red)" }}>{error}</div>}
      {notice && <div className="card mb-4 text-sm" style={{ borderLeft: "4px solid var(--accent-green)" }}>{notice}</div>}
      {!loading && !error && (!data || data.items.length === 0) && (
        <div className="card text-center py-12" style={{ color: "var(--text-tertiary)" }}>
          当前分析日期没有符合条件的老品提前加订结果
        </div>
      )}

      {data && data.items.length > 0 && (
        <div className={`data-table-wrap ${styles.scrollContainer}`}>
          <table className={`data-table data-table-striped ${styles.table}`} style={{ minWidth: TABLE_MIN_WIDTH }}>
            <colgroup>
              {COLUMN_WIDTHS.map((width, index) => <col key={index} style={{ width }} />)}
            </colgroup>
            <thead>
              <tr>
                <th className="text-left">分类</th>
                <th className="text-left">产品</th>
                <th className="text-left">节日</th>
                <th className="text-left">开售 / 剩余</th>
                <th className="text-right">上一个周期利润率</th>
                <th className="text-right">上一个周期总销量</th>
                <th className="text-right">当前可用库存</th>
                <th className="text-right">其中在途</th>
                <th className="text-right">建议量</th>
                <th className="text-left">负责人</th>
                <th className={`text-center ${styles.operationHeader}`}>操作</th>
              </tr>
            </thead>
            <tbody>
              {data.items.map(item => (
                <Fragment key={item.id}>
                  <tr className={styles.dataRow}>
                    <td className="py-2 pr-3 whitespace-nowrap">
                      <span className="px-2 py-0.5 rounded text-xs font-medium" style={decisionStyle(item.decision.key)}>
                        {item.decision.label}
                      </span>
                    </td>
                    <td className="py-2 pr-3">
                      <div className={`font-medium ${styles.productName}`} title={item.product_name || ""}>
                        {item.product_name || "-"}
                      </div>
                      <div className="font-mono text-xs" style={{ color: "var(--text-tertiary)" }}>{item.asin}</div>
                    </td>
                    <td className="py-2 pr-3">{item.festival_name || "-"}</td>
                    <td className="py-2 pr-3 whitespace-nowrap">
                      <div>{item.listing_date || "-"}</div>
                      <div className="text-xs" style={{ color: "var(--text-tertiary)" }}>剩 {item.days_until_listing} 天</div>
                    </td>
                    <td className="py-2 pr-3 text-right">{fmtPercent(item.history.profit_rate)}</td>
                    <td className="py-2 pr-3 text-right">{item.history.sales?.toLocaleString() ?? "-"}</td>
                    <td className="py-2 pr-3 text-right">{item.inventory.current_inventory?.toLocaleString() ?? "-"}</td>
                    <td className="py-2 pr-3 text-right">{item.inventory.in_transit_total?.toLocaleString() ?? "-"}</td>
                    <td className="py-2 pr-3 text-right font-semibold">{item.quantity.final_add_qty?.toLocaleString() ?? "-"}</td>
                    <td className="py-2 pr-3 text-xs">{item.primary_operator || item.operator || "-"}</td>
                    <td className={`py-2 text-center whitespace-nowrap ${styles.operationCell}`}>
                      <button onClick={() => setExpanded(current => current === item.id ? null : item.id)}
                        className="px-2 py-1 rounded text-xs mr-1" style={{ backgroundColor: "var(--bg-tertiary)" }}>
                        {expanded === item.id ? "收起" : "详情"}
                      </button>
                      <Link href={`/products/${item.asin}`} className="px-2 py-1 rounded text-xs mr-1"
                        style={{ backgroundColor: "var(--bg-tertiary)", color: "var(--accent-blue)" }}>
                        产品
                      </Link>
                      {canManage && (
                        <button
                          onClick={() => void excludeItem(item.asin)}
                          disabled={excluding === item.asin || excludedAsins.has(item.asin) || item.is_excluded}
                          className="px-2 py-1 rounded text-xs"
                          style={{
                            backgroundColor: excludedAsins.has(item.asin) || item.is_excluded ? "#e2e8f0" : "#fee2e2",
                            color: excludedAsins.has(item.asin) || item.is_excluded ? "var(--text-tertiary)" : "#b91c1c",
                          }}>
                          {excluding === item.asin ? "处理中" : excludedAsins.has(item.asin) || item.is_excluded ? "已排除" : "排除"}
                        </button>
                      )}
                    </td>
                  </tr>
                  {expanded === item.id && (
                    <tr>
                      <td colSpan={11} className="py-4" style={{ backgroundColor: "var(--bg-tertiary)" }}>
                        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 text-sm">
                          <div>
                            <p className="font-semibold mb-2">上一个周期</p>
                            <p>统计区间：{item.history.period_start || "—"} ～ {item.history.period_end || "—"}</p>
                            <p className="font-semibold mb-2 mt-3">当前可用库存构成</p>
                            <p>
                              FBA可售 {item.inventory.fba_available ?? "—"}
                              + FBA预留 {item.inventory.fba_reserved ?? "—"}
                              + FBA在途 {item.inventory.fba_inbound ?? "—"}
                              + 待调仓 {item.inventory.fba_fc_transfers ?? "—"}
                              + 本地仓 {item.inventory.local_stock ?? "—"}
                              + 采购待到货 {item.inventory.purchase_on_order ?? "—"}
                              = {item.inventory.current_inventory ?? "—"}
                            </p>
                            <div className="mt-2">
                              <InventoryFreshnessBadge compact />
                            </div>
                            <p className="font-semibold mb-2">加订数量</p>
                            {item.quantity.first_batch_completed_by_in_transit && (
                              <p className="mb-2 px-3 py-2 rounded-md text-xs"
                                style={{ backgroundColor: "#fef3c7", color: "#92400e" }}>
                                其中在途已有 {item.inventory.in_transit_total?.toLocaleString() ?? "—"} 件，
                                代表首批加订已经完成，最终建议量按 0 显示。
                              </p>
                            )}
                            <p>加订基数：{item.quantity.base_add_qty ?? "-"}</p>
                            <p>首批数量：{item.quantity.first_add_qty ?? "-"}</p>
                            <p>最终建议：{item.quantity.final_add_qty ?? "-"}</p>
                            <p>单箱数量：{item.quantity.box_quantity ?? "-"}</p>
                            <p>最近分析：{item.calc_date || "-"}</p>
                          </div>
                          <div>
                            <p className="font-semibold mb-2">数据待核实 / 风险</p>
                            {item.data_issues.length ? (
                              <ul className="space-y-1">
                                {item.data_issues.map((issue, index) => <li key={index}>• {issue}</li>)}
                              </ul>
                            ) : <p style={{ color: "var(--text-tertiary)" }}>无</p>}
                          </div>
                          {item.ai.analysis && (
                            <div className="lg:col-span-2">
                              <p className="font-semibold mb-2">规则解释</p>
                              <p className="whitespace-pre-wrap" style={{ color: "var(--text-secondary)" }}>{item.ai.analysis}</p>
                            </div>
                          )}
                        </div>
                      </td>
                    </tr>
                  )}
                </Fragment>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
