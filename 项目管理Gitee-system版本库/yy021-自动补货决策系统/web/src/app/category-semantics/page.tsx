"use client";

import { useCallback, useEffect, useState } from "react";
import { api, type CategorySemanticItem, type CategorySemanticPage } from "@/lib/api";
import { ToastStack, useToasts } from "@/components/Toast";
import TableToolbar from "@/components/TableToolbar";
import ColumnConfigModal from "@/components/ColumnConfigModal";
import ExportFieldsModal from "@/components/ExportFieldsModal";
import { type ColumnDef, useColumnVisibility } from "@/lib/table-columns";

const PAGE_SIZES = [20, 50, 100, 200, 500];
const STORAGE_KEY = "category-semantic-column-visibility";

/** 判定来源文案 */
const SOURCE_LABEL: Record<string, string> = {
  product_name_exclude: "品名排除词（灯笼捕光器）",
  product_name: "品名规则（含「灯笼」）",
  ai: "AI 标题语义",
};

// 列 key 必须与后端 export_sources.CATEGORY_SEMANTIC_FIELDS 一致，否则导出时该列会被丢弃
const COLUMNS: ColumnDef<CategorySemanticItem>[] = [
  { key: "asin", label: "ASIN", defaultVisible: true },
  { key: "product_name", label: "品名", defaultVisible: true },
  { key: "listing_title", label: "亚马逊标题", defaultVisible: true },
  { key: "level1_category", label: "一级分类", defaultVisible: true },
  { key: "product_category", label: "领星二级分类", defaultVisible: true },
  { key: "semantic_level2", label: "语义判定", defaultVisible: true },
  { key: "applied_sub_category", label: "生效二级分类", defaultVisible: true },
  { key: "verdict_source", label: "判定来源", defaultVisible: true },
  { key: "lead_time_days", label: "生效工期(天)", defaultVisible: true, align: "right" },
  { key: "updated_at", label: "更新时间", defaultVisible: false },
];

function fmtTime(iso?: string | null) {
  if (!iso) return "-";
  return iso.replace("T", " ").slice(0, 19);
}

function cell(item: CategorySemanticItem, key: string) {
  const isLantern = item.semantic_level2 === "纸灯笼";
  switch (key) {
    case "asin":
      return <span className="font-mono text-xs whitespace-nowrap">{item.asin}</span>;
    case "product_name":
      return <span className="truncate max-w-[220px] inline-block align-bottom">{item.product_name || "-"}</span>;
    case "listing_title":
      return <span className="truncate max-w-[280px] inline-block align-bottom">{item.listing_title || "-"}</span>;
    case "semantic_level2":
      return <span className="font-medium" style={{ color: isLantern ? "var(--accent-red)" : "var(--text-secondary)" }}>
        {item.semantic_level2 || "-"}</span>;
    case "applied_sub_category":
      return item.applied_sub_category || item.sub_category || "-";
    case "verdict_source":
      return <span className="text-xs" style={{
        color: item.verdict_source === "product_name_exclude" ? "var(--accent-orange)"
          : item.verdict_source === "product_name" ? "var(--accent-blue)" : "var(--text-secondary)",
      }}>{SOURCE_LABEL[item.verdict_source || ""] || "-"}</span>;
    case "lead_time_days":
      return <span className="font-mono">{item.lead_time_days ?? "-"}</span>;
    case "updated_at":
      return <span className="font-mono text-xs whitespace-nowrap">{fmtTime(item.updated_at)}</span>;
    default:
      return String((item as unknown as Record<string, unknown>)[key] ?? "-");
  }
}

export default function CategorySemanticsPage() {
  const [data, setData] = useState<CategorySemanticPage | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [page, setPage] = useState(0);
  const [pageSize, setPageSize] = useState(100);
  const [onlyLantern, setOnlyLantern] = useState(false);
  const [keyword, setKeyword] = useState("");
  const [appliedKeyword, setAppliedKeyword] = useState("");
  const [showColumnConfig, setShowColumnConfig] = useState(false);
  const [showExport, setShowExport] = useState(false);
  const { items: toasts, push: pushToast, close: closeToast } = useToasts();
  const { visibility, visibleColumns, toggleColumn, setAll, reset } =
    useColumnVisibility(STORAGE_KEY, COLUMNS);

  const load = useCallback(() => {
    setLoading(true);
    setError(null);
    api.categorySemantics
      .list({
        skip: page * pageSize,
        limit: pageSize,
        only_lantern: onlyLantern,
        keyword: appliedKeyword || undefined,
      })
      .then(setData)
      .catch((e: Error) => { setError(e.message); setData(null); })
      .finally(() => setLoading(false));
  }, [page, pageSize, onlyLantern, appliedKeyword]);

  useEffect(() => { load(); }, [load]);

  const items = data?.items ?? [];
  const total = data?.total ?? 0;
  const lanternCount = data?.lantern_count ?? 0;
  const totalPages = Math.max(1, Math.ceil(total / pageSize));

  // 分页超出当前结果范围时回退到最后一页
  useEffect(() => {
    if (!data) return;
    const tp = Math.max(1, Math.ceil(data.total / pageSize));
    if (page > tp - 1) setPage(tp - 1);
  }, [data, page, pageSize]);

  const selectStyle: React.CSSProperties = {
    backgroundColor: "var(--bg-secondary)",
    borderColor: "var(--border-color)",
    color: "var(--text-primary)",
  };
  const filterSummary = [
    onlyLantern ? "只看纸灯笼类" : null,
    appliedKeyword ? `关键词 ${appliedKeyword}` : null,
  ].filter(Boolean).join(" ｜ ") || "全部（一级分类=纸质印刷类）";

  return (
    <div>
      <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
        <h1 className="text-2xl font-bold">二级分类语义分析（纸质印刷类）</h1>
      </div>
      <p className="text-sm mb-3" style={{ color: "var(--text-tertiary)" }}>
        只针对<b>一级分类 = 纸质印刷类</b>的产品，判定「是否为纸灯笼类」，优先级：
        <b>① 品名排除词</b>（品名含「灯笼捕光器」→ 硬排除为非纸灯笼，优先级最高）；
        <b>② 品名规则</b>（品名含「灯笼」→ 直接判纸灯笼，不调 AI）；
        <b>③ AI 标题语义</b>（DeepSeek 分析亚马逊标题）。
        判为纸灯笼的产品会把二级分类（products.sub_category）写成 <b>纸灯笼</b>，
        后续所有分析（触发判断 / 建议量 / 评分 / 到货日）改用「纸质印刷类 → 纸灯笼」的工期。
        随「基础数据刷新」更新，本页仅展示。
      </p>

      <div className="flex flex-wrap items-center justify-between gap-3 mb-3">
        <div className="flex flex-wrap items-center gap-3 text-sm">
          <span>共 {total} 条</span>
          <span style={{ color: "var(--accent-red)" }}>其中纸灯笼类 {lanternCount} 个</span>
          <label className="inline-flex items-center gap-1">
            <input type="checkbox" checked={onlyLantern}
              onChange={e => { setPage(0); setOnlyLantern(e.target.checked); }} />
            只看纸灯笼类
          </label>
          <input className="px-2 py-1 rounded border text-xs" style={selectStyle}
            placeholder="搜索 ASIN / 标题 / 品名" value={keyword}
            onChange={e => setKeyword(e.target.value)}
            onKeyDown={e => { if (e.key === "Enter") { setPage(0); setAppliedKeyword(keyword.trim()); } }} />
          <button className="px-2 py-1 rounded text-xs font-medium"
            style={{ backgroundColor: "var(--bg-tertiary)", color: "var(--text-primary)" }}
            onClick={() => { setPage(0); setAppliedKeyword(keyword.trim()); }}>搜索</button>
        </div>
        <TableToolbar
          onRefresh={load}
          refreshing={loading}
          helpDocId="page-category-semantics"
          helpLabel="帮助：二级分类语义分析（开发指南）"
          onExport={() => setShowExport(true)}
          onOpenColumnConfig={() => setShowColumnConfig(true)}
          columnConfigOpen={showColumnConfig}
        />
      </div>

      {loading && <p>加载中...</p>}
      {error && <p className="text-sm" style={{ color: "var(--accent-red)" }}>{error}</p>}
      {!loading && !error && items.length === 0 && (
        <div className="card text-center py-12" style={{ color: "var(--text-tertiary)" }}>
          暂无数据：请先执行「基础数据刷新」（或同步日志页点「一键刷新数据」）生成二级分类语义分析。
        </div>
      )}
      {!loading && items.length > 0 && (
        <div className="data-table-wrap" style={{ maxHeight: "calc(100vh - 280px)" }}>
          <table className="data-table data-table-striped">
            <thead><tr>
              {visibleColumns.map(c => (
                <th key={c.key as string}
                    className={c.align === "right" ? "text-right" : "text-left"}>{c.label}</th>
              ))}
            </tr></thead>
            <tbody>{items.map(item => (
              <tr key={item.asin}>
                {visibleColumns.map(c => (
                  <td key={c.key as string}
                      className={`py-2 pr-3 ${c.align === "right" ? "text-right" : ""}`}>
                    {cell(item, c.key as string)}
                  </td>
                ))}
              </tr>
            ))}</tbody>
          </table>
        </div>
      )}

      {!loading && total > pageSize && (
        <div className="flex items-center justify-between mt-3 text-sm" style={{ color: "var(--text-secondary)" }}>
          <span>第 {page + 1} / {totalPages} 页</span>
          <div className="flex items-center gap-2">
            <button className="px-2 py-1 rounded text-xs" style={selectStyle}
              disabled={page === 0} onClick={() => setPage(p => Math.max(0, p - 1))}>上一页</button>
            <select className="px-2 py-1 rounded border text-xs" style={selectStyle}
              value={pageSize} onChange={e => { setPage(0); setPageSize(Number(e.target.value)); }}>
              {PAGE_SIZES.map(s => <option key={s} value={s}>{s} 条/页</option>)}
            </select>
            <button className="px-2 py-1 rounded text-xs" style={selectStyle}
              disabled={page >= totalPages - 1} onClick={() => setPage(p => Math.min(totalPages - 1, p + 1))}>下一页</button>
          </div>
        </div>
      )}

      {showColumnConfig && (
        <ColumnConfigModal
          columns={COLUMNS}
          visibility={visibility}
          onToggle={key => toggleColumn(key)}
          onSetAll={setAll}
          onReset={reset}
          onClose={() => setShowColumnConfig(false)}
          hint="勾选需要在表格中显示的字段，选择会记忆在本机"
        />
      )}
      {showExport && (
        <ExportFieldsModal
          columns={COLUMNS}
          visibility={visibility}
          total={total}
          exportSource="category_semantics"
          buildParams={() => ({
            only_lantern: onlyLantern || undefined,
            keyword: appliedKeyword || undefined,
          })}
          summary={filterSummary}
          sourcePath="/category-semantics"
          onClose={() => setShowExport(false)}
          pushToast={pushToast}
        />
      )}
      <ToastStack items={toasts} onClose={closeToast} />
    </div>
  );
}
