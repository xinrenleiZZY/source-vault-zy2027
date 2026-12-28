"use client";

import { useEffect, useRef, useState, type CSSProperties } from "react";

import { useClampedPanel } from "@/lib/anchored-panel";

/** 日期区间筛选值（与后端 filters 的 range 结构一致） */
export interface DateRangeValue {
  min?: string;
  max?: string;
}

export interface DateRangePreset {
  label: string;
  start: number;
  end: number;
}

interface DateRangeFilterProps {
  /** 当前草稿区间，形如 { min: "2026-08-04", max: "2026-09-17" } */
  value: DateRangeValue;
  /** 选择日期时只更新草稿，不直接查询 */
  onChange: (v: DateRangeValue) => void;
  /** 面板内点「搜索」：应用页面全部筛选草稿 */
  onSearch: () => void;
  /** 面板内点「取消」：回滚当前日期筛选 */
  onCancel: () => void;
  /** 当前日期草稿与已应用条件不同 */
  pending?: boolean;
  /** 与其它筛选控件保持一致的按钮样式 */
  style?: CSSProperties;
  disabled?: boolean;
  /** 可选快捷区间；默认沿用产品列表页配置 */
  presets?: DateRangePreset[];
}

const WEEKDAYS = ["日", "一", "二", "三", "四", "五", "六"];

/** 快捷区间：相对今天的起止偏移天数（0 为今天） */
const DEFAULT_PRESETS: DateRangePreset[] = [
  { label: "今日", start: 0, end: 0 },
  { label: "昨日", start: -1, end: -1 },
  { label: "最近3天", start: -2, end: 0 },
  { label: "最近7天", start: -6, end: 0 },
  { label: "最近45天", start: -44, end: 0 },
];

/** Date → "YYYY-MM-DD"（本地时区） */
function fmt(d: Date): string {
  const m = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${d.getFullYear()}-${m}-${day}`;
}

/** "YYYY-MM-DD..." → Date（本地时区），无法解析返回 null */
function parse(s?: string): Date | null {
  const m = /^(\d{4})-(\d{1,2})-(\d{1,2})/.exec(String(s ?? ""));
  if (!m) return null;
  return new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3]));
}

/** 相对今天偏移若干天 */
function shiftToday(days: number): Date {
  const d = new Date();
  d.setDate(d.getDate() + days);
  return d;
}

/** 生成某个月的日历格子：首尾补 null 使其对齐整周 */
function monthCells(year: number, month: number): (Date | null)[] {
  const list: (Date | null)[] = [];
  for (let i = 0; i < new Date(year, month, 1).getDay(); i++) list.push(null);
  const last = new Date(year, month + 1, 0).getDate();
  for (let d = 1; d <= last; d++) list.push(new Date(year, month, d));
  while (list.length % 7 !== 0) list.push(null);
  return list;
}

/**
 * 产品列表通用日期区间筛选。
 *
 * 交互与计算结果页对齐：选日期/快捷项只写草稿，面板底部点【搜索】才查询，
 * 点【取消】回滚当前日期条件。浮层使用统一夹取定位，避免右侧/底部被裁切。
 */
export default function DateRangeFilter({
  value, onChange, onSearch, onCancel, pending, style, disabled,
  presets = DEFAULT_PRESETS,
}: DateRangeFilterProps) {
  const panel = useClampedPanel<HTMLDivElement>({ width: 620, minHeight: 320 });
  const { open, closePanel, openPanel, style: panelStyle } = panel;
  const [hover, setHover] = useState<string | null>(null);
  const [viewDate, setViewDate] = useState<Date>(() => parse(value.min) ?? parse(value.max) ?? new Date());
  const boxRef = useRef<HTMLDivElement | null>(null);

  const setRefs = (el: HTMLDivElement | null) => {
    boxRef.current = el;
    panel.ref.current = el;
  };

  // 展开面板时把视图定位到已选月份
  const toggle = () => {
    if (open) {
      closePanel();
      return;
    }
    setHover(null);
    setViewDate(parse(value.min) ?? parse(value.max) ?? new Date());
    openPanel();
  };

  // 点击面板外关闭；草稿保留，用户仍可点顶部搜索统一应用
  useEffect(() => {
    if (!open) return;
    const onDocDown = (e: MouseEvent) => {
      if (boxRef.current && !boxRef.current.contains(e.target as Node)) closePanel();
    };
    document.addEventListener("mousedown", onDocDown);
    return () => document.removeEventListener("mousedown", onDocDown);
  }, [open, closePanel]);

  // 当前待显示的区间（只选了起点时用悬停日做预览）
  const bounds = (): [string | null, string | null] => {
    const s = value.min ?? null;
    const e = value.max ?? (value.min ? hover : null);
    if (s && e) return s <= e ? [s, e] : [e, s];
    return [s, e];
  };

  const dayState = (d: Date): "start" | "end" | "mid" | null => {
    const [lo, hi] = bounds();
    const ds = fmt(d);
    if (lo && ds === lo) return "start";
    if (hi && ds === hi) return "end";
    if (lo && hi && ds > lo && ds < hi) return "mid";
    return null;
  };

  const pickDay = (d: Date) => {
    const ds = fmt(d);
    // 未选起点 / 区间已完整 → 重新开始选起点
    if (!value.min || value.max) {
      onChange({ min: ds });
      setHover(null);
      return;
    }
    onChange(ds < value.min ? { min: ds, max: value.min } : { min: value.min, max: ds });
  };

  const applyPreset = (p: { start: number; end: number }) => {
    const next: DateRangeValue = { min: fmt(shiftToday(p.start)), max: fmt(shiftToday(p.end)) };
    onChange(next);
    setViewDate(parse(next.min) as Date);
  };

  const text = value.min && value.max
    ? `${value.min} ~ ${value.max}`
    : value.min
      ? `${value.min} ~`
      : "选择日期";

  const mutedColor = "var(--text-tertiary)";
  const today = fmt(new Date());
  const [draftLo, draftHi] = bounds();

  // 渲染单个月份；nav 决定翻页按钮放在该月的左侧（prev）还是右侧（next）
  const renderMonth = (year: number, month: number, nav: "prev" | "next") => (
    <div className="shrink-0">
      <div className="flex items-center justify-between mb-2 text-xs font-semibold" style={{ color: "var(--text-primary)" }}>
        <div className="flex items-center gap-0.5">
          {nav === "prev" && (
            <>
              <button type="button" className="px-1.5 py-0.5 rounded"
                onClick={() => setViewDate(new Date(viewDate.getFullYear() - 1, viewDate.getMonth(), 1))}>«</button>
              <button type="button" className="px-1.5 py-0.5 rounded"
                onClick={() => setViewDate(new Date(viewDate.getFullYear(), viewDate.getMonth() - 1, 1))}>‹</button>
            </>
          )}
        </div>
        <span className="whitespace-nowrap">{year} 年 {month + 1} 月</span>
        <div className="flex items-center gap-0.5">
          {nav === "next" && (
            <>
              <button type="button" className="px-1.5 py-0.5 rounded"
                onClick={() => setViewDate(new Date(viewDate.getFullYear(), viewDate.getMonth() + 1, 1))}>›</button>
              <button type="button" className="px-1.5 py-0.5 rounded"
                onClick={() => setViewDate(new Date(viewDate.getFullYear() + 1, viewDate.getMonth(), 1))}>»</button>
            </>
          )}
        </div>
      </div>

      <div className="grid gap-y-1 mb-1" style={{ gridTemplateColumns: "repeat(7, 1.75rem)" }}>
        {WEEKDAYS.map(w => (
          <span key={w} className="text-center text-xs" style={{ color: mutedColor }}>{w}</span>
        ))}
      </div>

      <div className="grid gap-y-1" style={{ gridTemplateColumns: "repeat(7, 1.75rem)" }}>
        {monthCells(year, month).map((d, i) => {
          if (!d) return <span key={i} />;
          const ds = fmt(d);
          const st = dayState(d);
          const solid = st === "start" || st === "end";
          return (
            <button
              key={i}
              type="button"
              onClick={() => pickDay(d)}
              onMouseEnter={() => setHover(value.min && !value.max ? ds : null)}
              className="w-7 h-7 rounded text-xs flex items-center justify-center"
              style={{
                backgroundColor: solid
                  ? "var(--accent-blue)"
                  : st === "mid"
                    ? "rgba(59,130,246,0.16)"
                    : "transparent",
                color: solid ? "#fff" : "var(--text-primary)",
                border: ds === today && !solid ? `1px solid ${mutedColor}` : "1px solid transparent",
                fontWeight: ds === today ? 700 : 400,
              }}
            >
              {d.getDate()}
            </button>
          );
        })}
      </div>
    </div>
  );

  const rightMonth = new Date(viewDate.getFullYear(), viewDate.getMonth() + 1, 1);

  return (
    <div className="relative" ref={setRefs}>
      <button
        type="button"
        onClick={toggle}
        disabled={disabled}
        className="w-56 px-1.5 py-1 rounded border text-xs flex items-center justify-between gap-1"
        style={{
          ...style,
          borderColor: pending || open ? "var(--accent-blue)" : style?.borderColor,
        }}
      >
        <span className="truncate" style={{ color: value.min ? "var(--text-primary)" : mutedColor }}>{text}</span>
        <span style={{ color: mutedColor }}>▾</span>
      </button>

      {open && (
        <div
          className="text-xs"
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
          <div className="flex">
            {/* 快捷区间 */}
            <div className="flex flex-col gap-1 p-2 border-r shrink-0" style={{ borderColor: "var(--border-color)" }}>
              {presets.map(p => (
                <button
                  key={p.label}
                  type="button"
                  onClick={() => applyPreset(p)}
                  className="px-2 py-1 rounded text-xs text-left whitespace-nowrap"
                  style={{ color: "var(--text-secondary)" }}
                >
                  {p.label}
                </button>
              ))}
            </div>

            {/* 日历：左右两个月并列 */}
            <div className="p-3 shrink-0" onMouseLeave={() => setHover(null)}>
              <div className="flex gap-5">
                {renderMonth(viewDate.getFullYear(), viewDate.getMonth(), "prev")}
                {renderMonth(rightMonth.getFullYear(), rightMonth.getMonth(), "next")}
              </div>

              <p className="mt-2 text-xs" style={{ color: mutedColor }}>
                {draftLo && !draftHi ? "请选择结束日期" : `${draftLo ?? "-"} ~ ${draftHi ?? "-"}`}
              </p>

              <div className="flex items-center justify-between gap-2 mt-2 pt-2 border-t" style={{ borderColor: "var(--border-color)" }}>
                <button
                  type="button"
                  onClick={() => onChange({})}
                  className="text-[11px] underline"
                  style={{ color: "var(--text-tertiary)" }}
                >
                  清空
                </button>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => { closePanel(); onCancel(); }}
                    className="px-2.5 py-1 rounded-md text-xs border"
                    style={{ borderColor: "var(--border-color)", backgroundColor: "var(--bg-secondary)", color: "var(--text-primary)" }}
                  >
                    取消
                  </button>
                  <button
                    type="button"
                    onClick={() => { closePanel(); onSearch(); }}
                    className="px-2.5 py-1 rounded-md text-xs border font-medium"
                    style={{
                      borderColor: "var(--accent-blue)",
                      backgroundColor: pending ? "rgba(245,158,11,0.10)" : "var(--bg-secondary)",
                      color: pending ? "var(--accent-orange, #f59e0b)" : "var(--accent-blue)",
                    }}
                  >
                    搜索{pending ? " •" : ""}
                  </button>
                </div>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
