"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import {
  api,
  type PlanAsinCandidate,
  type PlanAsinFilterPayload,
  type PlanSelectionMode,
} from "@/lib/api";

const PAGE_SIZE = 50;

interface Props {
  open: boolean;
  mode: PlanSelectionMode;
  filter: PlanAsinFilterPayload;
  initialSelected: string[];
  onClose: () => void;
  onApply: (asins: string[]) => void;
}

export default function AsinCandidateModal({
  open,
  mode,
  filter,
  initialSelected,
  onClose,
  onApply,
}: Props) {
  const [keywordInput, setKeywordInput] = useState("");
  const [keyword, setKeyword] = useState("");
  const [page, setPage] = useState(0);
  const [items, setItems] = useState<PlanAsinCandidate[]>([]);
  const [total, setTotal] = useState(0);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const filterKey = JSON.stringify(filter);
  const excludedKey = initialSelected.join(",");
  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));

  useEffect(() => {
    if (!open) return;
    setKeywordInput("");
    setKeyword("");
    setPage(0);
    setSelected(new Set());
    setError(null);
  }, [open, filterKey]);

  const load = useCallback(async () => {
    if (!open) return;
    setLoading(true);
    setError(null);
    try {
      const result = await api.plans.asinCandidates({
        ...filter,
        keyword: keyword || undefined,
        exclude_asins: initialSelected,
        skip: page * PAGE_SIZE,
        limit: PAGE_SIZE,
      });
      setItems(result.items);
      setTotal(result.total);
    } catch (reason) {
      setItems([]);
      setTotal(0);
      setError(reason instanceof Error ? reason.message : "加载 ASIN 可选列表失败");
    } finally {
      setLoading(false);
    }
  }, [excludedKey, filterKey, keyword, open, page]);

  useEffect(() => { void load(); }, [load]);

  const toggle = (asin: string) => {
    setSelected(previous => {
      if (mode === "single") return new Set([asin]);
      const next = new Set(previous);
      if (next.has(asin)) next.delete(asin);
      else next.add(asin);
      return next;
    });
  };

  const apply = () => {
    if (mode === "single") {
      const chosen = Array.from(selected);
      onApply(chosen.length ? [chosen[chosen.length - 1]] : initialSelected);
    } else {
      onApply(Array.from(new Set([...initialSelected, ...selected])));
    }
    onClose();
  };

  const pageStart = total === 0 ? 0 : page * PAGE_SIZE + 1;
  const pageEnd = Math.min(total, (page + 1) * PAGE_SIZE);
  const selectedCount = useMemo(
    () => mode === "single" ? selected.size : initialSelected.length + selected.size,
    [initialSelected.length, mode, selected.size],
  );

  if (!open) return null;
  return (
    <div className="fixed inset-0 z-[80] flex items-center justify-center p-4"
      style={{ backgroundColor: "rgba(15,23,42,.62)", backdropFilter: "blur(5px)" }}
      onClick={onClose}>
      <div className="w-full max-w-6xl max-h-[92vh] rounded-2xl overflow-hidden flex flex-col"
        style={{ backgroundColor: "var(--bg-secondary)", border: "1px solid var(--border-color)", boxShadow: "0 28px 90px rgba(2,6,23,.38)" }}
        onClick={event => event.stopPropagation()}>
        <div className="px-5 py-4 flex flex-wrap items-start justify-between gap-3 border-b"
          style={{ borderColor: "var(--border-color)" }}>
          <div>
            <p className="text-[10px] font-semibold tracking-[.2em] uppercase" style={{ color: "var(--accent-blue)" }}>
              ASIN Quick Picker
            </p>
            <h2 className="text-xl font-bold mt-0.5">ASIN 可选列表</h2>
            <p className="text-xs mt-1" style={{ color: "var(--text-tertiary)" }}>
              已根据产品等级、生命周期、负责人和分类过滤候选范围；当前表单已选 ASIN 不重复展示。
            </p>
          </div>
          <button type="button" onClick={onClose}
            className="w-8 h-8 rounded-lg text-lg"
            style={{ backgroundColor: "var(--bg-tertiary)", color: "var(--text-secondary)" }}>×</button>
        </div>

        <div className="px-5 py-3 flex flex-wrap items-center gap-2 border-b"
          style={{ borderColor: "var(--border-color)", backgroundColor: "var(--bg-primary)" }}>
          <input value={keywordInput}
            onChange={event => setKeywordInput(event.target.value)}
            onKeyDown={event => {
              if (event.key === "Enter") {
                event.preventDefault();
                setPage(0);
                setKeyword(keywordInput.trim());
              }
            }}
            placeholder="在候选范围内搜索 ASIN / 品名 / 分类"
            className="flex-1 min-w-[260px] px-3 py-2 rounded-lg text-sm"
            style={{ backgroundColor: "var(--bg-secondary)", border: "1px solid var(--border-color)", color: "var(--text-primary)" }} />
          <button type="button"
            onClick={() => { setPage(0); setKeyword(keywordInput.trim()); }}
            className="px-4 py-2 rounded-lg text-sm font-medium text-white"
            style={{ backgroundColor: "var(--accent-blue)" }}>
            搜索
          </button>
          <button type="button"
            onClick={() => { setKeywordInput(""); setKeyword(""); setPage(0); }}
            className="px-3 py-2 rounded-lg text-sm"
            style={{ backgroundColor: "var(--bg-tertiary)", color: "var(--text-secondary)" }}>
            清空
          </button>
          <span className="text-xs ml-auto" style={{ color: "var(--text-tertiary)" }}>
            剩余候选 <strong style={{ color: "var(--text-primary)" }}>{total}</strong> 个
          </span>
        </div>

        <div className="px-5 py-2 text-xs flex flex-wrap items-center gap-2"
          style={{ color: "var(--text-tertiary)", borderBottom: "1px solid var(--border-color)" }}>
          <span className="px-2 py-0.5 rounded-md" style={{ backgroundColor: "rgba(37,99,235,.10)", color: "var(--accent-blue)" }}>
            {mode === "single" ? "单选模式" : "多选模式"}
          </span>
          <span>{mode === "single" ? "新选择会替换原 ASIN；不选择则保留原值" : "本次勾选会追加到原已选列表"}</span>
          <span className="ml-auto">当前累计已选 {selectedCount} 个</span>
        </div>

        <div className="flex-1 overflow-auto min-h-[260px]">
          {loading && (
            <div className="text-center py-16 text-sm" style={{ color: "var(--text-tertiary)" }}>加载 ASIN 候选...</div>
          )}
          {!loading && error && (
            <div className="m-5 rounded-lg px-4 py-3 text-sm" style={{ backgroundColor: "rgba(239,68,68,.08)", color: "var(--accent-red)" }}>
              {error}
            </div>
          )}
          {!loading && !error && items.length === 0 && (
            <div className="text-center py-16">
              <p className="text-4xl mb-2">🗂️</p>
              <p className="text-sm" style={{ color: "var(--text-tertiary)" }}>当前条件下没有剩余 ASIN</p>
            </div>
          )}
          {!loading && !error && items.length > 0 && (
            <table className="data-table data-table-striped">
              <thead className="sticky top-0 z-10" style={{ backgroundColor: "var(--bg-secondary)" }}>
                <tr>
                  <th className="w-12 text-center">
                    {mode === "multiple" ? (
                      <input type="checkbox"
                        aria-label="选择当前页全部 ASIN"
                        checked={items.every(item => selected.has(item.asin))}
                        onChange={event => {
                          setSelected(previous => {
                            const next = new Set(previous);
                            for (const item of items) {
                              if (event.target.checked) next.add(item.asin);
                              else next.delete(item.asin);
                            }
                            return next;
                          });
                        }} />
                    ) : <span className="text-[10px]" style={{ color: "var(--text-tertiary)" }}>选</span>}
                  </th>
                  <th className="text-left">ASIN</th>
                  <th className="text-left">产品名称</th>
                  <th className="text-center">产品等级</th>
                  <th className="text-center">生命周期</th>
                  <th className="text-left">负责人</th>
                  <th className="text-left">分类</th>
                </tr>
              </thead>
              <tbody>
                {items.map(item => {
                  const checked = selected.has(item.asin);
                  return (
                    <tr key={item.asin} onClick={() => toggle(item.asin)} className="cursor-pointer"
                      style={{ backgroundColor: checked ? "rgba(16,185,129,.06)" : undefined }}>
                      <td className="text-center" onClick={event => event.stopPropagation()}>
                        <input type="checkbox" checked={checked} onChange={() => toggle(item.asin)}
                          aria-label={`选择 ${item.asin}`} />
                      </td>
                      <td className="font-mono text-xs whitespace-nowrap">{item.asin}</td>
                      <td className="text-xs max-w-[310px] truncate" title={item.product_name}>{item.product_name || "-"}</td>
                      <td className="text-center text-xs">{item.product_level || "-"}</td>
                      <td className="text-center text-xs">{item.life_cycle || "未知"}</td>
                      <td className="text-xs whitespace-nowrap">{item.primary_operator || "-"}</td>
                      <td className="text-xs max-w-[180px] truncate" title={item.category || ""}>{item.category || "-"}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          )}
        </div>

        <div className="px-5 py-4 flex flex-wrap items-center justify-between gap-3 border-t"
          style={{ borderColor: "var(--border-color)" }}>
          <span className="text-xs" style={{ color: "var(--text-tertiary)" }}>
            显示 {pageStart}-{pageEnd} / {total}，本次新选 {selected.size} 个
          </span>
          <div className="flex items-center gap-2">
            <button type="button" onClick={() => setPage(previous => Math.max(0, previous - 1))}
              disabled={page === 0 || loading}
              className="px-3 py-1.5 rounded-lg text-xs disabled:opacity-40"
              style={{ backgroundColor: "var(--bg-tertiary)", color: "var(--text-secondary)" }}>
              上一页
            </button>
            <span className="text-xs font-mono" style={{ color: "var(--text-tertiary)" }}>
              {page + 1} / {totalPages}
            </span>
            <button type="button" onClick={() => setPage(previous => Math.min(totalPages - 1, previous + 1))}
              disabled={page + 1 >= totalPages || loading}
              className="px-3 py-1.5 rounded-lg text-xs disabled:opacity-40"
              style={{ backgroundColor: "var(--bg-tertiary)", color: "var(--text-secondary)" }}>
              下一页
            </button>
            <button type="button" onClick={onClose}
              className="px-4 py-1.5 rounded-lg text-sm"
              style={{ backgroundColor: "var(--bg-tertiary)", color: "var(--text-secondary)" }}>
              取消
            </button>
            <button type="button" onClick={apply}
              className="px-4 py-1.5 rounded-lg text-sm font-semibold text-white"
              style={{ backgroundColor: "var(--accent-green)" }}>
              应用选择
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
