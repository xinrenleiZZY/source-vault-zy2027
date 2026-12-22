"use client";

import { useEffect, useMemo, useRef, useState, type CSSProperties } from "react";

import { useClampedPanel } from "@/lib/anchored-panel";

/** 日期区间草稿（空串表示未选） */
export interface DateRangeDraft {
  from: string;
  to: string;
}

interface Props {
  value: DateRangeDraft;
  onChange: (v: DateRangeDraft) => void;
  /** 面板里点「搜索」：把当前草稿应用到页面（等同全局搜索） */
  onSearch: () => void;
  disabled?: boolean;
}

const BTN_STYLE: CSSProperties = {
  backgroundColor: "var(--bg-secondary)",
  borderColor: "var(--border-color)",
  color: "var(--text-primary)",
};
const WEEKDAYS = ["日", "一", "二", "三", "四", "五", "六"];

/** Date → "YYYY-MM-DD"（本地时区） */
function fmt(d: Date): string {
  const m = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${d.getFullYear()}-${m}-${day}`;
}

function shiftDays(days: number): Date {
  const d = new Date();
  d.setDate(d.getDate() + days);
  return d;
}

function CalendarIcon() {
  return (
    <svg width="12" height="12" viewBox="0 0 16 16" fill="none" aria-hidden="true">
      <rect x="2" y="3.5" width="12" height="10.5" rx="1.5" stroke="currentColor" strokeWidth="1.3" />
      <path d="M2 6.5h12M5.5 2v2.5M10.5 2v2.5" stroke="currentColor" strokeWidth="1.3" strokeLinecap="round" />
    </svg>
  );
}

/**
 * 多格式日期文本 → 区间。
 *
 * 支持：2026-10-16、2026.10.16、2026/10/16、2026年10月16日、20261016；
 * 区间分隔符随意（- ~ ～ 至 到 空格），例如 "2026.10.16-2026.10.23"、"2026/10/16 至 2026/10/23"。
 * 只写一个日期 → 起止同一天；识别不出 → 返回空区间。
 */
export function parseDateInput(text: string): DateRangeDraft {
  const found: string[] = [];
  const re = /(\d{4})\s*[.\-/年]\s*(\d{1,2})\s*[.\-/月]\s*(\d{1,2})\s*日?|(\d{8})/g;
  let m: RegExpExecArray | null;
  while ((m = re.exec(text)) !== null) {
    if (m[4]) {
      found.push(`${m[4].slice(0, 4)}-${m[4].slice(4, 6)}-${m[4].slice(6, 8)}`);
    } else {
      found.push(`${m[1]}-${String(Number(m[2])).padStart(2, "0")}-${String(Number(m[3])).padStart(2, "0")}`);
    }
  }
  const valid = found.filter(s => {
    const d = new Date(`${s}T00:00:00`);
    return !Number.isNaN(d.getTime()) && fmt(d) === s;
  });
  if (!valid.length) return { from: "", to: "" };
  if (valid.length === 1) return { from: valid[0], to: valid[0] };
  const [a, b] = [valid[0], valid[1]];
  return a <= b ? { from: a, to: b } : { from: b, to: a };
}

/** 区间文本（输入框回显，保持 YYYY-MM-DD 格式） */
function toInputText(v: DateRangeDraft): string {
  if (!v.from && !v.to) return "";
  if (v.from && v.to && v.from !== v.to) return `${v.from} - ${v.to}`;
  return v.from || v.to || "";
}

interface Preset { label: string; range: () => DateRangeDraft }

/** 快捷区间：当天/近期用「至今」，已过去的周期用整段 */
const PRESETS: Preset[] = [
  { label: "今天", range: () => ({ from: fmt(new Date()), to: fmt(new Date()) }) },
  { label: "昨天", range: () => ({ from: fmt(shiftDays(-1)), to: fmt(shiftDays(-1)) }) },
  { label: "最近7天", range: () => ({ from: fmt(shiftDays(-6)), to: fmt(new Date()) }) },
  { label: "最近30天", range: () => ({ from: fmt(shiftDays(-29)), to: fmt(new Date()) }) },
  {
    label: "本月",
    range: () => {
      const now = new Date();
      return { from: fmt(new Date(now.getFullYear(), now.getMonth(), 1)), to: fmt(now) };
    },
  },
  {
    label: "上月",
    range: () => {
      const now = new Date();
      return {
        from: fmt(new Date(now.getFullYear(), now.getMonth() - 1, 1)),
        to: fmt(new Date(now.getFullYear(), now.getMonth(), 0)),
      };
    },
  },
  {
    label: "本年",
    range: () => {
      const now = new Date();
      return { from: fmt(new Date(now.getFullYear(), 0, 1)), to: fmt(now) };
    },
  },
  {
    label: "去年",
    range: () => {
      const now = new Date();
      const y = now.getFullYear() - 1;
      return { from: fmt(new Date(y, 0, 1)), to: fmt(new Date(y, 11, 31)) };
    },
  },
];

/** 某月日历格子（含相邻月补齐，便于像图一那样显示灰色日期） */
function monthCells(year: number, month: number): Date[] {
  const first = new Date(year, month, 1);
  const start = new Date(first);
  start.setDate(1 - first.getDay());
  return Array.from({ length: 42 }, (_, i) => {
    const d = new Date(start);
    d.setDate(start.getDate() + i);
    return d;
  });
}

export default function CalcDateRangePicker({ value, onChange, onSearch, disabled }: Props) {
  // 日期面板较宽：交给 useClampedPanel 自动夹在视口内（右侧放不下就向左收、下方不足就上翻）
  const panel = useClampedPanel<HTMLDivElement>({ width: 560, minHeight: 300 });
  const { open, closePanel, openPanel: revealPanel, style: panelStyle } = panel;
  const [text, setText] = useState(() => toInputText(value));
  const [hover, setHover] = useState<string | null>(null);
  const [viewMonth, setViewMonth] = useState<Date>(() => {
    const base = value.from || value.to;
    const d = base ? new Date(`${base}T00:00:00`) : new Date();
    return new Date(d.getFullYear(), d.getMonth(), 1);
  });
  const snapshot = useRef<DateRangeDraft>(value);
  const boxRef = useRef<HTMLDivElement>(null);

  // 触发元素同时给到定位 hook（面板靠它计算夹取位置）
  const setRefs = (el: HTMLDivElement | null) => {
    boxRef.current = el;
    panel.ref.current = el;
  };

  // 外部值变化（如重置、恢复会话状态）时同步输入框
  useEffect(() => { setText(toInputText(value)); }, [value.from, value.to]);

  useEffect(() => {
    if (!open) return;
    const onDocDown = (e: MouseEvent) => {
      if (boxRef.current && !boxRef.current.contains(e.target as Node)) closePanel();
    };
    document.addEventListener("mousedown", onDocDown);
    return () => document.removeEventListener("mousedown", onDocDown);
  }, [open, closePanel]);

  const openPanel = () => {
    snapshot.current = value;
    const base = value.from || value.to;
    const d = base ? new Date(`${base}T00:00:00`) : new Date();
    setViewMonth(new Date(d.getFullYear(), d.getMonth(), 1));
    revealPanel();
  };

  const commitText = () => {
    const parsed = parseDateInput(text);
    if (parsed.from !== value.from || parsed.to !== value.to) onChange(parsed);
    return parsed;
  };

  const pickDay = (day: string) => {
    if (!value.from || (value.from && value.to)) {
      onChange({ from: day, to: "" });
      setHover(null);
      return;
    }
    onChange(day < value.from ? { from: day, to: value.from } : { from: value.from, to: day });
  };

  const [lo, hi] = useMemo(() => {
    const s = value.from || "";
    const e = value.to || (value.from ? (hover || "") : "");
    if (s && e) return s <= e ? [s, e] : [e, s];
    return [s, e];
  }, [value.from, value.to, hover]);

  const months = [viewMonth, new Date(viewMonth.getFullYear(), viewMonth.getMonth() + 1, 1)];
  const shiftMonth = (n: number) => setViewMonth(new Date(viewMonth.getFullYear(), viewMonth.getMonth() + n, 1));

  const unparsed = text.trim() !== "" && !parseDateInput(text).from;

  return (
    <div className="relative" ref={setRefs}>
      <span className="relative inline-flex items-center">
      <input
        value={text}
        disabled={disabled}
        onChange={e => setText(e.target.value)}
        onFocus={openPanel}
        onClick={openPanel}
        onBlur={commitText}
        onKeyDown={e => {
          if (e.key === "Enter") { commitText(); onSearch(); closePanel(); }
        }}
        placeholder="开始日期 - 结束日期"
        title="计算日期区间：可直接输入（2026-10-16 - 2026-10-23、2026.10.16-2026.10.23 等），或点开日历选择"
        className="text-xs px-2 py-1 pr-6 rounded-md border outline-none"
        style={{
          ...BTN_STYLE,
          width: "12.5rem",
          borderColor: unparsed ? "var(--accent-red)" : open ? "var(--accent-blue)" : BTN_STYLE.borderColor,
        }}
      />
      <span className="absolute right-1.5 pointer-events-none" style={{ color: "var(--text-tertiary)" }}>
        <CalendarIcon />
      </span>
      </span>

      {open && (
        <div
          className="text-xs flex p-2"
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
          {/* 左侧快捷区间（对齐图一） */}
          <div className="flex flex-col gap-0.5 pr-2 mr-2 border-r" style={{ borderColor: "var(--border-color)", minWidth: "4.5rem" }}>
            {PRESETS.map(p => (
              <button
                key={p.label}
                type="button"
                className="text-left px-2 py-1 rounded hover:bg-[rgba(59,130,246,0.08)]"
                style={{ color: "var(--text-primary)" }}
                onClick={() => onChange(p.range())}
              >
                {p.label}
              </button>
            ))}
          </div>

          <div>
            <div className="flex items-center justify-between mb-1">
              <button type="button" className="icon-btn" title="上一年" onClick={() => shiftMonth(-12)}>«</button>
              <button type="button" className="icon-btn" title="上一月" onClick={() => shiftMonth(-1)}>‹</button>
              <span className="flex-1" />
              <button type="button" className="icon-btn" title="下一月" onClick={() => shiftMonth(1)}>›</button>
              <button type="button" className="icon-btn" title="下一年" onClick={() => shiftMonth(12)}>»</button>
            </div>

            <div className="flex gap-4 overflow-x-auto">
              {months.map(m => (
                <div key={`${m.getFullYear()}-${m.getMonth()}`} className="w-[13.5rem] shrink-0">
                  <p className="text-center font-semibold mb-1">
                    {m.getFullYear()} 年 {m.getMonth() + 1} 月
                  </p>
                  <div className="grid grid-cols-7 gap-0.5 text-center">
                    {WEEKDAYS.map(w => (
                      <span key={w} className="py-0.5" style={{ color: "var(--text-tertiary)" }}>{w}</span>
                    ))}
                    {monthCells(m.getFullYear(), m.getMonth()).map(d => {
                      const ds = fmt(d);
                      const inMonth = d.getMonth() === m.getMonth();
                      const isEdge = ds === lo || ds === hi;
                      const inRange = lo && hi && ds > lo && ds < hi;
                      const isToday = ds === fmt(new Date());
                      return (
                        <button
                          key={ds}
                          type="button"
                          onMouseEnter={() => setHover(ds)}
                          onMouseLeave={() => setHover(null)}
                          onClick={() => pickDay(ds)}
                          className="h-7 rounded leading-7 hover:bg-[rgba(59,130,246,0.12)]"
                          style={{
                            color: isEdge ? "#fff" : !inMonth ? "var(--text-tertiary)" : "var(--text-primary)",
                            backgroundColor: isEdge
                              ? "var(--accent-blue)"
                              : hover === ds ? "rgba(59, 130, 246, 0.12)"
                                : inRange ? "var(--bg-tertiary)" : "transparent",
                            border: isToday && !isEdge ? "1px solid var(--accent-blue)" : "1px solid transparent",
                          }}
                        >
                          {d.getDate()}
                        </button>
                      );
                    })}
                  </div>
                </div>
              ))}
            </div>

            <p className="mt-1 text-[11px]" style={{ color: "var(--text-tertiary)" }}>
              留空 = 每个 ASIN 取最近一次计算；只选一天 = 只统计当天有计算的 ASIN
            </p>
            <div className="flex items-center justify-between gap-2 mt-2 pt-2 border-t" style={{ borderColor: "var(--border-color)" }}>
              <div className="flex items-center gap-2 min-w-0">
                <button
                  type="button"
                  className="text-[11px] underline shrink-0"
                  style={{ color: "var(--text-tertiary)" }}
                  onClick={() => { onChange({ from: "", to: "" }); setText(""); }}
                >
                  清空
                </button>
                <span className="text-[11px] truncate" style={{ color: "var(--text-tertiary)" }}>
                  也可直接输入：2026.10.16-2026.10.23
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
                  onClick={() => { commitText(); closePanel(); onSearch(); }}
                >
                  搜索
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
