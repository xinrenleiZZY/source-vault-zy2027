"use client";

import { useCallback, useEffect, useState } from "react";
import { api, type SemanticClassification, type SemanticClassificationPage } from "@/lib/api";
import { ToastStack, useToasts } from "@/components/Toast";
import TableToolbar from "@/components/TableToolbar";
import ColumnConfigModal from "@/components/ColumnConfigModal";
import ExportFieldsModal from "@/components/ExportFieldsModal";
import { type ColumnDef, useColumnVisibility } from "@/lib/table-columns";

const PAGE_SIZES = [20, 50, 100, 200, 500];
const STORAGE_KEY = "semantic-column-visibility";

const COLUMNS: ColumnDef<SemanticClassification>[] = [
  { key: "asin", label: "ASIN", defaultVisible: true },
  { key: "listing_title", label: "亚马逊标题", defaultVisible: true },
  { key: "semantic_classification", label: "语义分类", defaultVisible: true },
  { key: "updated_at", label: "更新时间", defaultVisible: true },
];

function fmtTime(iso?: string | null) {
  if (!iso) return "-";
  return iso.replace("T", " ").slice(0, 19);
}

function cell(item: SemanticClassification, key: string) {
  if (key === "asin") return <span className="font-mono text-xs whitespace-nowrap">{item.asin}</span>;
  if (key === "listing_title") return <span className="truncate max-w-md inline-block align-bottom">{item.listing_title || "-"}</span>;
  if (key === "semantic_classification") return item.semantic_classification || "-";
  if (key === "updated_at") return <span className="font-mono text-xs whitespace-nowrap">{fmtTime(item.updated_at)}</span>;
  return "-";
}

export default function SemanticClassificationsPage() {
  const [data, setData] = useState<SemanticClassificationPage | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [page, setPage] = useState(0);
  const [pageSize, setPageSize] = useState(50);
  const [showColumnConfig, setShowColumnConfig] = useState(false);
  const [showExport, setShowExport] = useState(false);
  const { items: toasts, push: pushToast, close: closeToast } = useToasts();
  const { visibility, visibleColumns, toggleColumn, setAll, reset } =
    useColumnVisibility(STORAGE_KEY, COLUMNS);

  const load = useCallback(() => {
    setLoading(true);
    setError(null);
    api.semanticClassifications
      .list({ skip: page * pageSize, limit: pageSize })
      .then(setData)
      .catch((e: Error) => { setError(e.message); setData(null); })
      .finally(() => setLoading(false));
  }, [page, pageSize]);

  useEffect(() => { load(); }, [load]);

  const selectStyle: React.CSSProperties = {
    backgroundColor: "var(--bg-secondary)",
    borderColor: "var(--border-color)",
    color: "var(--text-primary)",
  };

  const items = data?.items ?? [];
  const total = data?.total ?? 0;
  const totalPages = Math.max(1, Math.ceil(total / pageSize));

  // 分页超出当前结果范围时回退到最后一页
  useEffect(() => {
    if (!data) return;
    const tp = Math.max(1, Math.ceil(data.total / pageSize));
    if (page > tp - 1) setPage(tp - 1);
  }, [data, page, pageSize]);

  return (
    <div>
      <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
        <h1 className="text-2xl font-bold">缓存天数语义分类</h1>
      </div>
      <p className="text-sm mb-3" style={{ color: "var(--text-tertiary)" }}>
        由 AI 分析亚马逊标题（listing_title）判定「装饰品 / 非装饰品」，用于缓存天数判定（装饰品 14 天、非装饰品 3 天）。随「基础数据刷新」更新，本页仅展示。
      </p>

      <div className="flex flex-wrap items-center justify-between gap-3 mb-3">
        <p className="text-sm" style={{ color: "var(--text-tertiary)" }}>共 {total} 条</p>
        <TableToolbar
          onRefresh={load}
          refreshing={loading}
          helpDocId="page-semantic-classifications"
          helpLabel="帮助：缓存天数语义分类（开发指南）"
          onExport={() => setShowExport(true)}
          onOpenColumnConfig={() => setShowColumnConfig(true)}
          columnConfigOpen={showColumnConfig}
        />
      </div>

      {loading && <p>加载中...</p>}
      {error && <p className="text-sm" style={{ color: "var(--accent-red)" }}>{error}</p>}
      {!loading && !error && items.length === 0 && (
        <div className="card text-center py-12" style={{ color: "var(--text-tertiary)" }}>
          暂无数据：请先执行「基础数据刷新」生成语义分类。
        </div>
      )}
      {!loading && items.length > 0 && (
        <div className="data-table-wrap" style={{ maxHeight: "calc(100vh - 260px)" }}>
          <table className="data-table data-table-striped">
            <thead><tr>
              {visibleColumns.map(c => (
                <th key={c.key as string} className="text-left">{c.label}</th>
              ))}
            </tr></thead>
            <tbody>{items.map(item => (
              <tr key={item.asin}>
                {visibleColumns.map(c => (
                  <td key={c.key as string} className="py-2 pr-3">{cell(item, c.key as string)}</td>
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
        />
      )}
      {showExport && (
        <ExportFieldsModal
          columns={COLUMNS}
          visibility={visibility}
          total={total}
          exportSource="semantic_classifications"
          buildParams={() => ({})}
          summary="全部语义分类记录"
          sourcePath="/semantic-classifications"
          onClose={() => setShowExport(false)}
          pushToast={pushToast}
        />
      )}
      <ToastStack items={toasts} onClose={closeToast} />
    </div>
  );
}
