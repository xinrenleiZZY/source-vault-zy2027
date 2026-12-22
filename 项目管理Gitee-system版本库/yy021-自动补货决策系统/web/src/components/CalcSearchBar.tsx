"use client";

import { useEffect, useMemo, useRef, useState, type CSSProperties } from "react";

import { parseAsins } from "@/lib/asins";
import { useClampedPanel } from "@/lib/anchored-panel";

interface Props {
  /** 模糊搜索框内容（草稿） */
  keyword: string;
  onKeywordChange: (v: string) => void;
  /** 多项精确搜索框内容（草稿，一行一项） */
  asinText: string;
  onAsinTextChange: (v: string) => void;
  /** 已应用的精确 ASIN 个数（>0 时展示可清除的标签） */
  appliedAsinCount: number;
  /** 点搜索：应用全部草稿条件 */
  onSearch: () => void;
  /** 清除已应用的精确列表（保留其它筛选） */
  onClearPrecise: () => void;
  /** 是否有未应用的改动（高亮搜索按钮） */
  pending?: boolean;
  /** 一次最多支持的 ASIN 个数（与后端 ASIN_FILTER_LIMIT 一致） */
  maxAsins?: number;
  disabled?: boolean;
}

const FIELD_STYLE: CSSProperties = {
  backgroundColor: "var(--bg-secondary)",
  borderColor: "var(--border-color)",
  color: "var(--text-primary)",
};

function MagnifierIcon() {
  return (
    <svg width="12" height="12" viewBox="0 0 16 16" fill="none" aria-hidden="true">
      <circle cx="7" cy="7" r="4.5" stroke="currentColor" strokeWidth="1.5" />
      <path d="M10.5 10.5L14 14" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
    </svg>
  );
}

/** 「多项精确搜索」图标：三行列表（对齐参考图搜索框内的那个按钮） */
function ListIcon() {
  return (
    <svg width="13" height="13" viewBox="0 0 16 16" fill="none" aria-hidden="true">
      <path d="M2.5 4h11M2.5 8h11M2.5 12h11" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
    </svg>
  );
}

/**
 * 计算结果页搜索框：
 * - 左侧模糊搜索（ASIN / 品名 / 分类），【多项精确搜索】入口贴在输入框内部右侧；
 * - 输入框右侧另有【搜索】按钮；
 * - 两种搜索互斥：在一边输入即清空另一边，避免"两个搜索叠加"的歧义；
 * - 面板底部：清空 / 关闭 / 搜索（搜索 = 应用全部草稿条件并查询）。
 */
export default function CalcSearchBar({
  keyword, onKeywordChange, asinText, onAsinTextChange,
  appliedAsinCount, onSearch, onClearPrecise, pending, maxAsins = 500, disabled,
}: Props) {
  const [open, setOpen] = useState(false);
  const boxRef = useRef<HTMLDivElement>(null);
  const panel = useClampedPanel<HTMLElement>({ width: 384, minHeight: 240 });
  const { style: panelStyle } = panel;
  const anchorRef = useRef<HTMLButtonElement | null>(null);

  const parsed = useMemo(() => parseAsins(asinText), [asinText]);
  const over = parsed.length > maxAsins;

  useEffect(() => {
    if (!open) return;
    const onDocDown = (e: MouseEvent) => {
      if (boxRef.current && !boxRef.current.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("mousedown", onDocDown);
    return () => document.removeEventListener("mousedown", onDocDown);
  }, [open]);

  return (
    <div className="relative flex items-center gap-1" ref={boxRef}>
      {/* 模糊搜索 */}
      <span
        className="relative flex items-center gap-1 text-xs py-1 pl-2 pr-9 rounded-md border"
        style={{
          ...FIELD_STYLE,
          width: "15rem",
          // 有输入或有精确列表时描边变蓝，和参考图的「已激活」状态一致
          borderColor: keyword || appliedAsinCount || open ? "var(--accent-blue)" : FIELD_STYLE.borderColor,
        }}
      >
        <span style={{ color: "var(--text-tertiary)" }}><MagnifierIcon /></span>
        <input
          value={keyword}
          disabled={disabled}
          onChange={e => {
            onKeywordChange(e.target.value);
            if (asinText) onAsinTextChange(""); // 互斥：用模糊搜索即清空精确列表
          }}
          onKeyDown={e => { if (e.key === "Enter") onSearch(); }}
          placeholder={appliedAsinCount ? "精确搜索中（点标签清除）" : "搜索 ASIN / 品名 / 分类..."}
          className="min-w-0 flex-1 bg-transparent outline-none text-xs"
          style={{ color: "var(--text-primary)" }}
        />
        <button
          type="button"
          disabled={disabled}
          ref={anchorRef}
          onClick={() => {
            if (open) setOpen(false);
            else {
              // 以输入框内部右侧的 ☰ 为锚点定位，浮层由 useClampedPanel 夹在视口内
              panel.ref.current = anchorRef.current;
              panel.openPanel();
              setOpen(true);
            }
          }}
          className="absolute right-1 top-1/2 flex h-6 w-6 -translate-y-1/2 items-center justify-center rounded"
          style={{
            backgroundColor: open ? "rgba(59,130,246,0.10)" : "transparent",
            color: open ? "var(--accent-blue)" : "var(--text-tertiary)",
          }}
          title="多项精确搜索"
          aria-label="多项精确搜索"
          aria-expanded={open}
        >
          <ListIcon />
        </button>
      </span>

      <button
        type="button"
        disabled={disabled || over}
        onClick={onSearch}
        className="text-xs px-2.5 py-1 rounded-md font-medium"
        style={{
          backgroundColor: disabled || over
            ? "#94a3b8"
            : pending ? "var(--accent-orange, #f59e0b)" : "var(--accent-blue)",
          color: "#fff",
        }}
        title={over
          ? `精确 ASIN 超过 ${maxAsins} 个，请分批查询`
          : pending ? "有未应用的筛选改动，点此查询" : "按当前已选条件查询"}
      >
        搜索{pending ? " •" : ""}
      </button>

      {appliedAsinCount > 0 && (
        <span
          className="text-xs px-2 py-1 rounded-md flex items-center gap-1"
          style={{ backgroundColor: "var(--bg-tertiary)", color: "var(--accent-blue)" }}
          title="精确搜索已生效"
        >
          精确 {appliedAsinCount} 个
          <button type="button" onClick={onClearPrecise} title="清除精确搜索" style={{ color: "var(--text-tertiary)" }}>×</button>
        </span>
      )}

      {open && (
        <div
          className="p-2 text-xs"
          style={{
            ...panelStyle,
            backgroundColor: "var(--bg-secondary)",
            border: "1px solid var(--border-color)",
            borderRadius: "0.5rem",
            boxShadow: "0 8px 24px rgba(15, 23, 42, 0.14)",
            zIndex: 60,
          }}
          onClick={e => e.stopPropagation()}
        >
          <textarea
            autoFocus
            value={asinText}
            onChange={e => {
              onAsinTextChange(e.target.value);
              if (keyword) onKeywordChange(""); // 互斥：用精确搜索即清空模糊框
            }}
            rows={10}
            placeholder={`精确搜索，一行一项，最多支持${maxAsins}行`}
            className="w-full px-2 py-1 rounded border text-xs font-mono outline-none focus:border-[var(--accent-blue)]"
            style={FIELD_STYLE}
          />
          <div className="flex items-center justify-between gap-2 mt-1">
            <span className="text-[11px]" style={{ color: over ? "var(--accent-red)" : "var(--text-tertiary)" }}>
              已识别 {parsed.length} 个 ASIN{over ? `（超过 ${maxAsins} 个上限，请分批查询）` : ""}
            </span>
          </div>
          <div className="flex items-center justify-between gap-2 mt-2 pt-2 border-t" style={{ borderColor: "var(--border-color)" }}>
            <div className="flex items-center gap-3 min-w-0">
              <button
                type="button"
                className="text-[11px] underline shrink-0"
                style={{ color: "var(--text-tertiary)" }}
                onClick={() => onAsinTextChange("")}
              >
                清空
              </button>
              <span className="text-[11px] truncate" style={{ color: "var(--text-tertiary)" }}>
                支持逗号/换行/空格分隔
              </span>
            </div>
            <div className="flex items-center gap-2 shrink-0">
              <button
                type="button"
                className="px-2.5 py-1 rounded-md text-xs border"
                style={{ borderColor: "var(--border-color)", backgroundColor: "var(--bg-secondary)", color: "var(--text-primary)" }}
                onClick={() => setOpen(false)}
              >
                关闭
              </button>
              <button
                type="button"
                disabled={over}
                className="px-2.5 py-1 rounded-md text-xs border font-medium"
                style={{
                  borderColor: over ? "var(--border-color)" : "var(--accent-blue)",
                  backgroundColor: "var(--bg-secondary)",
                  color: over ? "var(--text-tertiary)" : "var(--accent-blue)",
                }}
                onClick={() => { setOpen(false); onSearch(); }}
              >
                搜索
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
