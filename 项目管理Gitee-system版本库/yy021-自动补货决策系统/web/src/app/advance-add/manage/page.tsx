"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";
import { api, type AdvanceAddManagement } from "@/lib/api";

type FilterableItem = {
  asin: string;
  product_name: string | null;
  festival_name: string | null;
  primary_operator: string | null;
};

function localDateString() {
  const now = new Date();
  const offset = now.getTimezoneOffset() * 60_000;
  return new Date(now.getTime() - offset).toISOString().slice(0, 10);
}

function decisionStyle(key: string | null | undefined) {
  if (key === "purchase") return { background: "#fef3c7", color: "#92400e" };
  if (key === "observe") return { background: "#dbeafe", color: "#1e40af" };
  if (key === "data_missing") return { background: "#fee2e2", color: "#b91c1c" };
  return { background: "var(--bg-tertiary)", color: "var(--text-tertiary)" };
}

function matchesFilters(
  item: FilterableItem,
  keyword: string,
  festival: string,
  operator: string,
) {
  const text = keyword.trim().toLowerCase();
  if (text && !`${item.asin} ${item.product_name || ""}`.toLowerCase().includes(text)) {
    return false;
  }
  if (festival && item.festival_name !== festival) {
    return false;
  }
  if (operator && item.primary_operator !== operator) {
    return false;
  }
  return true;
}

export default function AdvanceAddManagementPage() {
  const [analysisDate, setAnalysisDate] = useState(localDateString);
  const [data, setData] = useState<AdvanceAddManagement | null>(null);
  const [activeTab, setActiveTab] = useState<"current" | "excluded">("current");
  const [keyword, setKeyword] = useState("");
  const [festivalFilter, setFestivalFilter] = useState("");
  const [operatorFilter, setOperatorFilter] = useState("");
  const [asinInput, setAsinInput] = useState("");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setData(await api.calculation.advanceAddManagement(analysisDate));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "加载失败");
      setData(null);
    } finally {
      setLoading(false);
    }
  }, [analysisDate]);

  useEffect(() => {
    void load();
  }, [load]);

  const festivalOptions = useMemo(() => Array.from(new Set(
    [...(data?.current_items ?? []), ...(data?.exclusion_items ?? [])]
      .map(item => item.festival_name)
      .filter((value): value is string => Boolean(value)),
  )).sort((left, right) => left.localeCompare(right, "zh-CN")), [data]);

  const operatorOptions = useMemo(() => Array.from(new Set(
    [...(data?.current_items ?? []), ...(data?.exclusion_items ?? [])]
      .map(item => item.primary_operator)
      .filter((value): value is string => Boolean(value)),
  )).sort((left, right) => left.localeCompare(right, "zh-CN")), [data]);

  const filteredCurrentItems = useMemo(
    () => (data?.current_items ?? []).filter(item =>
      matchesFilters(item, keyword, festivalFilter, operatorFilter)
    ),
    [data, festivalFilter, keyword, operatorFilter],
  );
  const filteredExclusionItems = useMemo(
    () => (data?.exclusion_items ?? []).filter(item =>
      matchesFilters(item, keyword, festivalFilter, operatorFilter)
    ),
    [data, festivalFilter, keyword, operatorFilter],
  );

  const addExclusions = async () => {
    const asins = Array.from(new Set(
      asinInput.toUpperCase().split(/[\s,;，；]+/).map(value => value.trim()).filter(Boolean),
    ));
    if (!asins.length) {
      setError("请输入至少一个 ASIN");
      return;
    }
    const invalid = asins.filter(asin => !/^[A-Z0-9]{10}$/.test(asin));
    if (invalid.length) {
      setError(`ASIN 格式不正确：${invalid.join("、")}`);
      return;
    }
    setSaving(true);
    setError(null);
    try {
      const result = await api.calculation.addAdvanceAddExclusions(asins);
      setNotice(`${result.message}；本次新增 ${result.added.length} 个`);
      setAsinInput("");
      await load();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "加入排除列表失败");
    } finally {
      setSaving(false);
    }
  };

  const removeExclusion = async (asin: string) => {
    if (!window.confirm(`确认从排除列表移除 ${asin}？移除后下次分析将恢复老品提前加订分析。`)) {
      return;
    }
    setSaving(true);
    setError(null);
    try {
      const result = await api.calculation.removeAdvanceAddExclusion(asin);
      setNotice(result.message);
      await load();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "移除失败");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div>
      <div className="flex flex-wrap items-start justify-between gap-3 mb-4">
        <div>
          <h1 className="text-2xl font-bold mb-2">老品提前加订管理</h1>
          <p className="text-sm" style={{ color: "var(--text-tertiary)" }}>
            当前列表展示所选分析日期进入 1–90 天窗口的可见结果；排除后仅跳过老品提前加订分析，不影响普通 ASIN 补货分析。
          </p>
        </div>
        <Link href="/advance-add"
          className="px-4 py-1.5 rounded-md text-sm font-medium border"
          style={{ borderColor: "var(--border-color)", color: "var(--text-primary)" }}>
          返回提前加订
        </Link>
      </div>

      <div className="card mb-4">
        <div className="flex flex-wrap items-end gap-3">
          <label className="text-sm">
            分析日期
            <input type="date" value={analysisDate}
              onChange={event => setAnalysisDate(event.target.value)}
              className="block mt-1 px-3 py-1.5 rounded-md border"
              style={{ background: "var(--bg-secondary)", borderColor: "var(--border-color)", color: "var(--text-primary)" }} />
          </label>
          <label className="text-sm">
            节日
            <select value={festivalFilter} onChange={event => setFestivalFilter(event.target.value)}
              className="block mt-1 px-3 py-1.5 rounded-md border min-w-36"
              style={{ background: "var(--bg-secondary)", borderColor: "var(--border-color)", color: "var(--text-primary)" }}>
              <option value="">全部节日</option>
              {festivalOptions.map(festival => <option key={festival} value={festival}>{festival}</option>)}
            </select>
          </label>
          <label className="text-sm">
            负责人
            <select value={operatorFilter} onChange={event => setOperatorFilter(event.target.value)}
              className="block mt-1 px-3 py-1.5 rounded-md border min-w-36"
              style={{ background: "var(--bg-secondary)", borderColor: "var(--border-color)", color: "var(--text-primary)" }}>
              <option value="">全部负责人</option>
              {operatorOptions.map(operator => <option key={operator} value={operator}>{operator}</option>)}
            </select>
          </label>
          <label className="text-sm">
            ASIN / 产品
            <input value={keyword} onChange={event => setKeyword(event.target.value)}
              placeholder="输入 ASIN 或产品名模糊查询"
              className="block mt-1 px-3 py-1.5 rounded-md border w-64"
              style={{ background: "var(--bg-secondary)", borderColor: "var(--border-color)", color: "var(--text-primary)" }} />
          </label>
          <button onClick={() => {
            setKeyword("");
            setFestivalFilter("");
            setOperatorFilter("");
          }} className="px-3 py-1.5 rounded-md text-sm border"
            style={{ borderColor: "var(--border-color)", color: "var(--text-secondary)" }}>
            清空筛选
          </button>
          <button onClick={() => void load()} disabled={loading}
            className="px-4 py-1.5 rounded-md text-sm font-medium text-white"
            style={{ backgroundColor: loading ? "#94a3b8" : "var(--accent-blue)" }}>
            {loading ? "加载中..." : "刷新"}
          </button>
        </div>
      </div>

      {error && <div className="card mb-4 text-sm" style={{ color: "var(--accent-red)" }}>{error}</div>}
      {notice && <div className="card mb-4 text-sm" style={{ borderLeft: "4px solid var(--accent-green)" }}>{notice}</div>}

      <div className="flex gap-2 mb-4">
        <button onClick={() => setActiveTab("current")}
          className="px-4 py-2 rounded-md text-sm font-medium"
          style={{
            background: activeTab === "current" ? "var(--accent-blue)" : "var(--bg-secondary)",
            color: activeTab === "current" ? "#ffffff" : "var(--text-secondary)",
          }}>
          当前列表 ({filteredCurrentItems.length}/{data?.current_count ?? 0})
        </button>
        <button onClick={() => setActiveTab("excluded")}
          className="px-4 py-2 rounded-md text-sm font-medium"
          style={{
            background: activeTab === "excluded" ? "var(--accent-blue)" : "var(--bg-secondary)",
            color: activeTab === "excluded" ? "#ffffff" : "var(--text-secondary)",
          }}>
          排除列表 ({filteredExclusionItems.length}/{data?.exclusion_count ?? 0})
        </button>
      </div>

      {activeTab === "current" && (
        <div className="data-table-wrap" style={{ maxHeight: "72vh" }}>
          <table className="data-table data-table-striped">
            <thead>
              <tr>
                <th className="text-left">ASIN</th>
                <th className="text-left">产品</th>
                <th className="text-left">分类</th>
                <th className="text-left">节日</th>
                <th className="text-left">开售 / 剩余</th>
                <th className="text-left">负责人</th>
                <th className="text-center">操作</th>
              </tr>
            </thead>
            <tbody>
              {filteredCurrentItems.map(item => (
                <tr key={item.asin}>
                  <td className="font-mono text-xs whitespace-nowrap">{item.asin}</td>
                  <td>{item.product_name || "-"}</td>
                  <td>
                    <span className="px-2 py-0.5 rounded text-xs font-medium" style={decisionStyle(item.decision?.key)}>
                      {item.decision?.label || "-"}
                    </span>
                  </td>
                  <td>{item.festival_name || "-"}</td>
                  <td className="whitespace-nowrap">
                    {item.listing_date || "-"}
                    <span className="block text-xs" style={{ color: "var(--text-tertiary)" }}>
                      剩 {item.days_until_listing ?? "-"} 天
                    </span>
                  </td>
                  <td>{item.primary_operator || "-"}</td>
                  <td className="text-center">
                    <button onClick={async () => {
                      setSaving(true);
                      setError(null);
                      try {
                        const result = await api.calculation.addAdvanceAddExclusions([item.asin]);
                        setNotice(result.message);
                        await load();
                      } catch (reason) {
                        setError(reason instanceof Error ? reason.message : "加入排除列表失败");
                      } finally {
                        setSaving(false);
                      }
                    }} disabled={saving || item.is_excluded}
                      className="px-2 py-1 rounded text-xs"
                      style={{
                        backgroundColor: item.is_excluded ? "#e2e8f0" : "#fee2e2",
                        color: item.is_excluded ? "var(--text-tertiary)" : "#b91c1c",
                      }}>
                      {item.is_excluded ? "下次生效" : "排除"}
                    </button>
                  </td>
                </tr>
              ))}
              {!loading && !filteredCurrentItems.length && (
                <tr><td colSpan={7} className="text-center py-10" style={{ color: "var(--text-tertiary)" }}>
                  {(data?.current_items ?? []).length ? "当前筛选条件下没有匹配 ASIN" : "当前分析日期没有可见的提前加订 ASIN"}
                </td></tr>
              )}
            </tbody>
          </table>
        </div>
      )}

      {activeTab === "excluded" && (
        <div className="space-y-4">
          <div className="card">
            <p className="font-semibold mb-2">添加排除 ASIN</p>
            <p className="text-xs mb-3" style={{ color: "var(--text-tertiary)" }}>
              支持一次输入多个 ASIN，使用空格、逗号或换行分隔。排除后下次分析生效。
            </p>
            <div className="flex flex-wrap gap-2">
              <textarea value={asinInput} onChange={event => setAsinInput(event.target.value)}
                placeholder="例如：B0BPT2BV66"
                rows={3}
                className="flex-1 min-w-[280px] px-3 py-2 rounded-md border resize-y"
                style={{ background: "var(--bg-secondary)", borderColor: "var(--border-color)", color: "var(--text-primary)" }} />
              <button onClick={() => void addExclusions()} disabled={saving}
                className="self-start px-4 py-2 rounded-md text-sm font-medium text-white"
                style={{ backgroundColor: saving ? "#94a3b8" : "var(--accent-blue)" }}>
                {saving ? "处理中..." : "加入排除列表"}
              </button>
            </div>
          </div>

          <div className="data-table-wrap" style={{ maxHeight: "60vh" }}>
            <table className="data-table data-table-striped">
              <thead>
                <tr>
                  <th className="text-left">ASIN</th>
                  <th className="text-left">产品</th>
                  <th className="text-left">节日</th>
                  <th className="text-left">负责人</th>
                  <th className="text-left">加入时间</th>
                  <th className="text-center">操作</th>
                </tr>
              </thead>
              <tbody>
                {filteredExclusionItems.map(item => (
                  <tr key={item.id}>
                    <td className="font-mono text-xs whitespace-nowrap">{item.asin}</td>
                    <td>{item.product_name || "-"}</td>
                    <td>{item.festival_name || "-"}</td>
                    <td>{item.primary_operator || "-"}</td>
                    <td className="whitespace-nowrap">{item.created_at ? new Date(item.created_at).toLocaleString("zh-CN") : "-"}</td>
                    <td className="text-center">
                      <button onClick={() => void removeExclusion(item.asin)} disabled={saving}
                        className="px-2 py-1 rounded text-xs"
                        style={{ backgroundColor: "var(--bg-tertiary)", color: "var(--accent-red)" }}>
                        删除
                      </button>
                    </td>
                  </tr>
                ))}
                {!loading && !filteredExclusionItems.length && (
                  <tr><td colSpan={6} className="text-center py-10" style={{ color: "var(--text-tertiary)" }}>
                    {(data?.exclusion_items ?? []).length ? "当前筛选条件下没有匹配 ASIN" : "排除列表为空"}
                  </td></tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
