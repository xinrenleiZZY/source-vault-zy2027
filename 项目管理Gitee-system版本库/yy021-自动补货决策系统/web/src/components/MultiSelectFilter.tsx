"use client";

import { useEffect, useMemo, useRef, useState, type CSSProperties } from "react";

import { useClampedPanel } from "@/lib/anchored-panel";

export interface MultiSelectOption {
  value: string;
  label: string;
  /** 选项右侧的浅色说明（如部门），可选 */
  hint?: string;
}

interface Props {
  /** 按钮上的名称，如「级别」 */
  label: string;
  /** 无筛选时的文案，如「全部级别」 */
  allLabel: string;
  options: MultiSelectOption[];
  /** 当前草稿值（受控：改草稿不查询，点搜索才生效） */
  value: string[];
  onChange: (next: string[]) => void;
  /** 面板里点「搜索」：应用整份草稿并查询 */
  onSearch: () => void;
  /** 「(空)」选项（未定级/未分配/未知）；不传则不显示 */
  emptyOption?: { label: string; value: string };
  /** 选项多于该数量时显示面板顶部搜索框（默认 8） */
  searchFrom?: number;
  /** 按钮固定宽度，保证整排筛选框对齐 */
  width?: string;
  panelWidth?: number;
  disabled?: boolean;
}

/** 工具栏筛选框统一样式（与参考图一致：有值时蓝框蓝字） */
export const FILTER_BTN_CLS =
  "text-xs px-2 py-1 rounded-md border flex items-center justify-between gap-1 whitespace-nowrap";

const PANEL_STYLE: CSSProperties = {
  backgroundColor: "var(--bg-secondary)",
  border: "1px solid var(--border-color)",
  borderRadius: "0.5rem",
  boxShadow: "0 8px 24px rgba(15, 23, 42, 0.14)",
  padding: "0.5rem",
  // 必须高于表格粘性表头/行，否则面板会被表格盖住（曾出现"操作"表头浮在面板上）
  zIndex: 60,
};
const HOVER_BG = "rgba(59, 130, 246, 0.08)";

function Magnifier() {
  return (
    <svg width="12" height="12" viewBox="0 0 16 16" fill="none" aria-hidden="true">
      <circle cx="7" cy="7" r="4.5" stroke="currentColor" strokeWidth="1.5" />
      <path d="M10.5 10.5L14 14" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
    </svg>
  );
}

/**
 * 多选筛选控件（样式对齐领星「更多筛选」参考图）：
 * 按钮固定宽度、有选中时蓝框蓝字；面板为白底圆角浮层，顶部「放大镜 + 下划线」搜索行，
 * 选项行悬停浅蓝高亮，底部左侧灰色提示 + 清空，右侧 取消 / 搜索（蓝色描边）。
 * 浮层用 useClampedPanel 自动夹在视口内，不会被右边界裁掉。
 */
export default function MultiSelectFilter({
  label, allLabel, options, value, onChange, onSearch,
  // 参考图里 6 个选项的筛选就带搜索行，这里同步为 6
  emptyOption, searchFrom = 6, width = "8.5rem", panelWidth = 288, disabled,
}: Props) {
  const panel = useClampedPanel<HTMLDivElement>({ width: panelWidth, minHeight: 180 });
  const { open, closePanel, openPanel, style: panelStyle } = panel;
  const [keyword, setKeyword] = useState("");
  const [anchor, setAnchor] = useState<number | null>(null);
  const snapshot = useRef<string[]>(value);
  const boxRef = useRef<HTMLDivElement | null>(null);
  const [hoverKey, setHoverKey] = useState<string | null>(null);

  const allOptions = useMemo<MultiSelectOption[]>(
    () => (emptyOption ? [emptyOption, ...options] : options),
    [emptyOption, options],
  );
  const visible = useMemo(() => {
    const kw = keyword.trim().toLowerCase();
    if (!kw) return allOptions;
    return allOptions.filter(o =>
      o.label.toLowerCase().includes(kw) || (o.hint || "").toLowerCase().includes(kw));
  }, [allOptions, keyword]);

  // 触发元素 ref 交回给 hook（面板定位用）
  const setRefs = (el: HTMLDivElement | null) => {
    boxRef.current = el;
    panel.ref.current = el;
  };

  const openEditor = () => {
    snapshot.current = value;
    setKeyword("");
    setAnchor(null);
    openPanel();
  };

  useEffect(() => {
    if (!open) return;
    const onDocDown = (e: MouseEvent) => {
      // 点面板外=保留草稿（勾选留在框里，仍需点搜索才查询）
      if (boxRef.current && !boxRef.current.contains(e.target as Node)) closePanel();
    };
    document.addEventListener("mousedown", onDocDown);
    return () => document.removeEventListener("mousedown", onDocDown);
  }, [open, closePanel]);

  const toggle = (opt: MultiSelectOption, index: number, shift: boolean) => {
    const has = value.includes(opt.value);
    if (shift && anchor !== null && anchor !== index) {
      const [lo, hi] = anchor < index ? [anchor, index] : [index, anchor];
      const slice = visible.slice(lo, hi + 1).map(o => o.value);
      onChange(has
        ? value.filter(v => !slice.includes(v))
        : Array.from(new Set([...value, ...slice])));
    } else {
      onChange(has ? value.filter(v => v !== opt.value) : [...value, opt.value]);
    }
    setAnchor(index);
  };

  const summary = value.length === 0
    ? allLabel
    : value.length === 1
      ? (allOptions.find(o => o.value === value[0])?.label ?? value[0])
      : `${label}：${value.length} 项`;
  const allChecked = visible.length > 0 && visible.every(o => value.includes(o.value));
  const active = value.length > 0 || open;

  const rowStyle = (key: string): CSSProperties => ({
    backgroundColor: hoverKey === key ? HOVER_BG : "transparent",
  });

  const rowCls = "flex items-center gap-2 px-2 py-1.5 rounded cursor-pointer";

  return (
    <div className="relative" ref={setRefs}>
      <button
        type="button"
        onClick={() => (open ? closePanel() : openEditor())}
        disabled={disabled}
        className={FILTER_BTN_CLS}
        style={{
          width,
          backgroundColor: "var(--bg-secondary)",
          borderColor: active ? "var(--accent-blue)" : "var(--border-color)",
          color: value.length ? "var(--accent-blue)" : "var(--text-primary)",
        }}
        title={value.length ? `已选：${value.map(v => allOptions.find(o => o.value === v)?.label ?? v).join(" / ")}` : label}
      >
        <span className="truncate">{summary}</span>
        <span style={{ color: "var(--text-tertiary)" }}>▾</span>
      </button>

      {open && (
        // text-xs：面板内文字与工具栏/表格同一字号（12px），避免继承页面默认 16px 显得偏大
        <div className="text-xs" style={{ ...PANEL_STYLE, ...panelStyle }} onClick={e => e.stopPropagation()}>
          {allOptions.length >= searchFrom && (
            <div className="flex items-center gap-1.5 px-1 pb-1.5 mb-1.5 border-b" style={{ borderColor: "var(--border-color)" }}>
              <span style={{ color: "var(--text-tertiary)" }}><Magnifier /></span>
              <input
                autoFocus
                value={keyword}
                onChange={e => setKeyword(e.target.value)}
                placeholder="搜索内容"
                className="flex-1 bg-transparent outline-none text-xs py-1"
                style={{ color: "var(--text-primary)" }}
              />
            </div>
          )}

          <div className="overflow-y-auto" style={{ maxHeight: "15rem" }}>
            <label
              className={rowCls}
              style={rowStyle("__all__")}
              onMouseEnter={() => setHoverKey("__all__")}
              onMouseLeave={() => setHoverKey(null)}
            >
              <input
                type="checkbox"
                checked={allChecked}
                onChange={e => onChange(e.target.checked ? visible.map(o => o.value) : [])}
                style={{ accentColor: "var(--accent-blue)" }}
              />
              <span>全选</span>
            </label>

            {emptyOption && !keyword && (
              <label
                className={rowCls}
                style={rowStyle("__empty__")}
                onMouseEnter={() => setHoverKey("__empty__")}
                onMouseLeave={() => setHoverKey(null)}
              >
                <input
                  type="checkbox"
                  checked={value.includes(emptyOption.value)}
                  onChange={e => onChange(e.target.checked
                    ? [...value, emptyOption.value]
                    : value.filter(v => v !== emptyOption.value))}
                  style={{ accentColor: "var(--accent-blue)" }}
                />
                <span style={{ color: "var(--text-tertiary)" }}>（{emptyOption.label}）</span>
              </label>
            )}

            {visible.length === 0 && (
              <p className="px-2 py-2" style={{ color: "var(--text-tertiary)" }}>无匹配项</p>
            )}
            {visible.map((o, i) => (
              <label
                key={o.value}
                className={rowCls}
                style={rowStyle(o.value)}
                onMouseEnter={() => setHoverKey(o.value)}
                onMouseLeave={() => setHoverKey(null)}
              >
                <input
                  type="checkbox"
                  checked={value.includes(o.value)}
                  onClick={e => { toggle(o, i, (e as unknown as MouseEvent).shiftKey); }}
                  readOnly
                  style={{ accentColor: "var(--accent-blue)" }}
                />
                <span className="flex-1 truncate">{o.label}</span>
                {o.hint && <span style={{ color: "var(--text-tertiary)" }}>{o.hint}</span>}
              </label>
            ))}
          </div>

          <div className="flex items-center justify-between gap-2 mt-2 pt-2 border-t" style={{ borderColor: "var(--border-color)" }}>
            <div className="flex items-center gap-2 min-w-0">
              <button
                type="button"
                className="text-[11px] underline shrink-0"
                style={{ color: "var(--text-tertiary)" }}
                onClick={() => onChange([])}
              >
                清空
              </button>
              <span className="text-[11px] whitespace-nowrap" style={{ color: "var(--text-tertiary)" }}>
                按住Shift可快速多选
              </span>
            </div>
            <div className="flex items-center gap-2 shrink-0">
              <button
                type="button"
                className="px-2.5 py-1 rounded-md text-xs border"
                style={{ borderColor: "var(--border-color)", backgroundColor: "var(--bg-secondary)", color: "var(--text-primary)" }}
                onClick={() => { onChange(snapshot.current); closePanel(); }}
              >
                取消
              </button>
              <button
                type="button"
                className="px-2.5 py-1 rounded-md text-xs border font-medium"
                style={{ borderColor: "var(--accent-blue)", backgroundColor: "var(--bg-secondary)", color: "var(--accent-blue)" }}
                onClick={() => { closePanel(); onSearch(); }}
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
