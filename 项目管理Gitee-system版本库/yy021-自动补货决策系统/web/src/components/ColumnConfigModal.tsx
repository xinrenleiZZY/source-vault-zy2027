"use client";

import { useEffect } from "react";

import type { ColumnDef } from "@/lib/table-columns";

type Props<T> = {
  columns: ColumnDef<T>[];
  visibility: Record<string, boolean>;
  onToggle: (key: string) => void;
  onSetAll: (value: boolean) => void;
  onReset: () => void;
  onClose: () => void;
  /** 弹窗说明文案（默认给出通用提示） */
  hint?: string;
  /** 可选：同时配置哪些字段在列表上方显示筛选控件 */
  filterColumns?: ColumnDef<T>[];
  filterVisibility?: Record<string, boolean>;
  onToggleFilter?: (key: string) => void;
  onFilterSetAll?: (value: boolean) => void;
  onFilterReset?: () => void;
};

/**
 * 列配置弹窗（勾选字段显隐 + 全选/清空/恢复默认），与「计算结果」页同一交互。
 * 显隐记忆由 useColumnVisibility 负责（本机 localStorage）。
 */
export default function ColumnConfigModal<T>({
  columns, visibility, onToggle, onSetAll, onReset, onClose, hint,
  filterColumns, filterVisibility, onToggleFilter, onFilterSetAll, onFilterReset,
}: Props<T>) {
  const shown = columns.filter(c => visibility[c.key as string]).length;
  const filtersShown = (filterColumns ?? []).filter(
    c => filterVisibility?.[c.key as string],
  ).length;

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.preventDefault();
        onClose();
      }
    };
    document.addEventListener("keydown", onKeyDown);
    return () => document.removeEventListener("keydown", onKeyDown);
  }, [onClose]);

  return (
    <div
      className="fixed inset-0 z-[80] flex items-center justify-center p-3"
      style={{ backgroundColor: "rgba(15,23,42,0.5)" }}
      onClick={onClose}
    >
      <div
        className="card w-full max-w-3xl max-h-[90vh] flex flex-col overflow-hidden"
        style={{ backgroundColor: "var(--bg-secondary)" }}
        onClick={e => e.stopPropagation()}
      >
        <div className="flex items-start justify-between gap-3 pb-3 border-b" style={{ borderColor: "var(--border-color)" }}>
          <div>
            <h3 className="text-lg font-semibold mb-1">列配置</h3>
            <p className="text-sm" style={{ color: "var(--text-tertiary)" }}>
              {hint || "勾选需要在表格中显示的字段，选择会记忆在本机"}
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="shrink-0 w-8 h-8 rounded-md text-lg leading-none"
            style={{ backgroundColor: "var(--bg-tertiary)", color: "var(--text-secondary)" }}
            aria-label="关闭列配置"
            title="关闭列配置（Esc）"
          >
            ×
          </button>
        </div>

        <div className="overflow-y-auto min-h-0 py-4 pr-1">
          <div className="flex flex-wrap items-center gap-2 mb-3">
            <button type="button" onClick={() => onSetAll(true)}
              className="px-2 py-1 rounded text-xs font-medium" style={{ backgroundColor: "var(--bg-tertiary)" }}>全选</button>
            <button type="button" onClick={() => onSetAll(false)}
              className="px-2 py-1 rounded text-xs font-medium" style={{ backgroundColor: "var(--bg-tertiary)" }}>清空</button>
            <button type="button" onClick={onReset}
              className="px-2 py-1 rounded text-xs font-medium" style={{ backgroundColor: "var(--bg-tertiary)" }}>恢复默认</button>
            <span className="text-xs self-center" style={{ color: "var(--text-tertiary)" }}>
              已显示 {shown} / {columns.length} 个字段
            </span>
          </div>
          <div className="flex flex-wrap gap-x-5 gap-y-3">
            {columns.map(c => (
              <label key={c.key as string} className="flex items-center gap-2 text-sm cursor-pointer">
                <input
                  type="checkbox"
                  checked={!!visibility[c.key as string]}
                  onChange={() => onToggle(c.key as string)}
                />
                {c.label}
              </label>
            ))}
          </div>
          {filterColumns && filterVisibility && onToggleFilter && onFilterSetAll && onFilterReset && (
            <div className="mt-5 pt-4 border-t" style={{ borderColor: "var(--border-color)" }}>
              <h4 className="text-sm font-semibold mb-1">筛选控件</h4>
              <p className="text-xs mb-3" style={{ color: "var(--text-tertiary)" }}>
                勾选后，该字段会在列表上方显示区间、文本或多选筛选控件。
              </p>
              <div className="flex flex-wrap items-center gap-2 mb-3">
                <button type="button" onClick={() => onFilterSetAll(true)}
                  className="px-2 py-1 rounded text-xs font-medium" style={{ backgroundColor: "var(--bg-tertiary)" }}>全选</button>
                <button type="button" onClick={() => onFilterSetAll(false)}
                  className="px-2 py-1 rounded text-xs font-medium" style={{ backgroundColor: "var(--bg-tertiary)" }}>清空</button>
                <button type="button" onClick={onFilterReset}
                  className="px-2 py-1 rounded text-xs font-medium" style={{ backgroundColor: "var(--bg-tertiary)" }}>恢复默认</button>
                <span className="text-xs self-center" style={{ color: "var(--text-tertiary)" }}>
                  已开启 {filtersShown} / {filterColumns.length} 个筛选字段
                </span>
              </div>
              <div className="flex flex-wrap gap-x-5 gap-y-3">
                {filterColumns.map(c => (
                  <label key={c.key as string} className="flex items-center gap-2 text-sm cursor-pointer">
                    <input
                      type="checkbox"
                      checked={!!filterVisibility[c.key as string]}
                      onChange={() => onToggleFilter(c.key as string)}
                    />
                    {c.label}
                  </label>
                ))}
              </div>
            </div>
          )}
        </div>

        <div className="flex items-center justify-between gap-3 pt-3 border-t" style={{ borderColor: "var(--border-color)" }}>
          <span className="text-xs" style={{ color: "var(--text-tertiary)" }}>
            点击右上角 ×、弹窗外区域，或按 Esc 均可关闭
          </span>
          <button type="button" onClick={onClose}
            className="px-4 py-1.5 rounded-md text-sm font-medium text-white"
            style={{ backgroundColor: "var(--accent-blue)" }}>完成</button>
        </div>
      </div>
    </div>
  );
}
