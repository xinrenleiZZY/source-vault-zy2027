"use client";

import {
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
  type RefObject,
} from "react";
import { createPortal } from "react-dom";

const WEEK_LABELS = ["日", "一", "二", "三", "四", "五", "六"];

export interface DateRangeValue {
  start: string;
  end: string;
}

export interface MonthRangeValue {
  start: string;
  end: string;
}

interface CalendarPickerProps {
  value: string;
  onChange: (value: string) => void;
  placeholder?: string;
  ariaLabel?: string;
  className?: string;
  disabled?: boolean;
}

interface DateRangePickerProps {
  value: DateRangeValue;
  onChange: (value: DateRangeValue) => void;
  ariaLabel?: string;
  className?: string;
  disabled?: boolean;
  combined?: boolean;
}

interface MonthPickerProps {
  value: string;
  onChange: (value: string) => void;
  ariaLabel?: string;
  className?: string;
  disabled?: boolean;
}

interface MonthRangePickerProps {
  value: MonthRangeValue;
  onChange: (value: MonthRangeValue) => void;
  ariaLabel?: string;
  className?: string;
  disabled?: boolean;
  maxMonths?: number;
}

function pad(value: number) {
  return String(value).padStart(2, "0");
}

function isoDate(value: Date) {
  return `${value.getFullYear()}-${pad(value.getMonth() + 1)}-${pad(
    value.getDate(),
  )}`;
}

function todayIso() {
  return isoDate(new Date());
}

function parseIsoDate(value: string) {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value)) return null;
  const [year, month, day] = value.split("-").map(Number);
  const date = new Date(year, month - 1, day);
  if (
    date.getFullYear() !== year ||
    date.getMonth() !== month - 1 ||
    date.getDate() !== day
  ) {
    return null;
  }
  return date;
}

function parseMonth(value: string) {
  if (!/^\d{4}-\d{2}$/.test(value)) return null;
  const [year, month] = value.split("-").map(Number);
  if (year < 1900 || year > 2200 || month < 1 || month > 12) return null;
  return new Date(year, month - 1, 1);
}

function monthKey(value: Date) {
  return `${value.getFullYear()}-${pad(value.getMonth() + 1)}`;
}

function monthSerial(value: string) {
  const parsed = parseMonth(value);
  return parsed
    ? parsed.getFullYear() * 12 + parsed.getMonth()
    : Number.NaN;
}

function shiftMonthKey(value: string, offset: number) {
  const parsed = parseMonth(value) || new Date();
  const date = new Date(parsed.getFullYear(), parsed.getMonth() + offset, 1);
  return monthKey(date);
}

function monthStart(value?: string) {
  const parsed = value ? parseIsoDate(value) : null;
  const date = parsed || new Date();
  return new Date(date.getFullYear(), date.getMonth(), 1);
}

function shiftMonth(value: Date, offset: number) {
  return new Date(value.getFullYear(), value.getMonth() + offset, 1);
}

function monthLabel(value: Date) {
  return `${value.getFullYear()} 年 ${value.getMonth() + 1} 月`;
}

function calendarDays(month: Date) {
  const first = new Date(month.getFullYear(), month.getMonth(), 1);
  const start = new Date(first);
  start.setDate(first.getDate() - first.getDay());
  return Array.from({ length: 42 }, (_, index) => {
    const date = new Date(start);
    date.setDate(start.getDate() + index);
    return {
      date,
      iso: isoDate(date),
      day: date.getDate(),
      outside: date.getMonth() !== month.getMonth(),
    };
  });
}

function CalendarIcon() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true">
      <rect x="3.5" y="5" width="17" height="15.5" rx="2.5" />
      <path d="M7.5 3.5v3M16.5 3.5v3M3.5 9h17M8 13h.01M12 13h.01M16 13h.01M8 16.5h.01M12 16.5h.01" />
    </svg>
  );
}

function CalendarPopover({
  open,
  anchorRef,
  width = 690,
  onClose,
  children,
}: {
  open: boolean;
  anchorRef: RefObject<HTMLElement | null>;
  width?: number;
  onClose: () => void;
  children: ReactNode;
}) {
  const panelRef = useRef<HTMLDivElement>(null);
  const [position, setPosition] = useState({ top: 0, left: 0, width });

  useEffect(() => {
    if (!open) return;
    const update = () => {
      const rect = anchorRef.current?.getBoundingClientRect();
      if (!rect) return;
      const available = Math.max(280, window.innerWidth - 24);
      const nextWidth = Math.min(width, available);
      const left = Math.max(
        12,
        Math.min(rect.left, window.innerWidth - nextWidth - 12),
      );
      const estimatedHeight = width > 500 ? 470 : 390;
      let top = rect.bottom + 8;
      if (top + estimatedHeight > window.innerHeight - 12) {
        top = Math.max(12, rect.top - estimatedHeight - 8);
      }
      setPosition({ top, left, width: nextWidth });
    };
    update();

    const closeOutside = (event: PointerEvent) => {
      const target = event.target as Node;
      if (
        anchorRef.current?.contains(target) ||
        panelRef.current?.contains(target)
      ) {
        return;
      }
      onClose();
    };
    const closeEscape = (event: KeyboardEvent) => {
      if (event.key === "Escape") onClose();
    };
    document.addEventListener("pointerdown", closeOutside);
    document.addEventListener("keydown", closeEscape);
    window.addEventListener("resize", update);
    window.addEventListener("scroll", update, true);
    return () => {
      document.removeEventListener("pointerdown", closeOutside);
      document.removeEventListener("keydown", closeEscape);
      window.removeEventListener("resize", update);
      window.removeEventListener("scroll", update, true);
    };
  }, [anchorRef, onClose, open, width]);

  if (!open) return null;
  return createPortal(
    <div
      ref={panelRef}
      className="calendar-popover"
      style={{
        top: position.top,
        left: position.left,
        width: position.width,
      }}
      role="dialog"
      aria-label="日期选择"
    >
      {children}
    </div>,
    document.body,
  );
}

function MonthCalendar({
  month,
  selected,
  rangeStart,
  rangeEnd,
  onPick,
  onShift,
}: {
  month: Date;
  selected?: string;
  rangeStart?: string;
  rangeEnd?: string;
  onPick: (value: string) => void;
  onShift: (offset: number) => void;
}) {
  const days = useMemo(() => calendarDays(month), [month]);
  const today = todayIso();
  return (
    <section className="calendar-month">
      <div className="calendar-month-head">
        <button type="button" aria-label="上一个月" onClick={() => onShift(-1)}>
          ‹
        </button>
        <strong>{monthLabel(month)}</strong>
        <button type="button" aria-label="下一个月" onClick={() => onShift(1)}>
          ›
        </button>
      </div>
      <div className="calendar-weekdays">
        {WEEK_LABELS.map((label) => (
          <span key={label}>{label}</span>
        ))}
      </div>
      <div className="calendar-days">
        {days.map((item) => {
          const isSelected = item.iso === selected;
          const isStart = item.iso === rangeStart;
          const isEnd = item.iso === rangeEnd;
          const inRange =
            Boolean(rangeStart && rangeEnd) &&
            item.iso > rangeStart! &&
            item.iso < rangeEnd!;
          return (
            <button
              type="button"
              key={item.iso}
              className={[
                "calendar-day",
                item.outside ? "is-outside" : "",
                item.iso === today ? "is-today" : "",
                isSelected || isStart || isEnd ? "is-selected" : "",
                inRange ? "is-in-range" : "",
                isStart ? "is-range-start" : "",
                isEnd ? "is-range-end" : "",
              ]
                .filter(Boolean)
                .join(" ")}
              aria-label={`${item.iso}${item.iso === today ? " 今天" : ""}`}
              aria-pressed={isSelected || isStart || isEnd}
              onClick={() => onPick(item.iso)}
            >
              <span>{item.day}</span>
            </button>
          );
        })}
      </div>
    </section>
  );
}

export function DatePicker({
  value,
  onChange,
  placeholder = "YYYY-MM-DD",
  ariaLabel = "选择日期",
  className = "",
  disabled,
}: CalendarPickerProps) {
  const anchorRef = useRef<HTMLDivElement>(null);
  const [open, setOpen] = useState(false);
  const [draft, setDraft] = useState(value);
  const [view, setView] = useState(() => monthStart(value));

  useEffect(() => setDraft(value), [value]);

  const commit = (close = false) => {
    const next = parseIsoDate(draft.trim());
    if (next) {
      const normalized = isoDate(next);
      onChange(normalized);
      setDraft(normalized);
      if (close) setOpen(false);
      return true;
    }
    setDraft(value);
    return false;
  };

  const choose = (next: string) => {
    onChange(next);
    setDraft(next);
    setView(monthStart(next));
    setOpen(false);
  };

  return (
    <div className={`date-control ${className}`} ref={anchorRef}>
      <div className="date-control-input">
        <input
          className="input"
          value={draft}
          aria-label={ariaLabel}
          placeholder={placeholder}
          disabled={disabled}
          onFocus={() => {
            setView(monthStart(value));
            setOpen(true);
          }}
          onPointerDown={() => setOpen(true)}
          onChange={(event) => setDraft(event.target.value)}
          onBlur={() => commit(false)}
          onKeyDown={(event) => {
            if (event.key === "Enter") {
              event.preventDefault();
              commit(true);
            }
            if (event.key === "Escape") setOpen(false);
          }}
        />
        <button
          type="button"
          className="date-control-trigger"
          aria-label="打开日历"
          disabled={disabled}
          onClick={() => {
            setView(monthStart(value));
            setOpen((current) => !current);
          }}
        >
          <CalendarIcon />
        </button>
      </div>
      <CalendarPopover
        open={open && !disabled}
        anchorRef={anchorRef}
        onClose={() => setOpen(false)}
        width={560}
      >
        <div className="calendar-topbar">
          <span>选择日期</span>
          <button type="button" onClick={() => choose(todayIso())}>
            今天
          </button>
        </div>
        <div className="calendar-panels">
          <MonthCalendar
            month={view}
            selected={value}
            onPick={choose}
            onShift={(offset) => setView((current) => shiftMonth(current, offset))}
          />
          <MonthCalendar
            month={shiftMonth(view, 1)}
            selected={value}
            onPick={choose}
            onShift={(offset) => setView((current) => shiftMonth(current, offset))}
          />
        </div>
      </CalendarPopover>
    </div>
  );
}

function rangeShortcuts() {
  const now = new Date();
  const today = new Date(now.getFullYear(), now.getMonth(), now.getDate());
  const day = (offset: number) => {
    const next = new Date(today);
    next.setDate(today.getDate() + offset);
    return next;
  };
  const thisMonthStart = new Date(now.getFullYear(), now.getMonth(), 1);
  const lastMonthStart = new Date(now.getFullYear(), now.getMonth() - 1, 1);
  const lastMonthEnd = new Date(now.getFullYear(), now.getMonth(), 0);
  return [
    ["今天", today, today],
    ["昨天", day(-1), day(-1)],
    ["最近 3 天", day(-2), today],
    ["最近 7 天", day(-6), today],
    ["最近 30 天", day(-29), today],
    ["本月", thisMonthStart, today],
    ["上月", lastMonthStart, lastMonthEnd],
    ["本年", new Date(now.getFullYear(), 0, 1), today],
    ["去年", new Date(now.getFullYear() - 1, 0, 1), new Date(now.getFullYear() - 1, 11, 31)],
  ].map(([label, start, end]) => ({
    label: String(label),
    start: isoDate(start as Date),
    end: isoDate(end as Date),
  }));
}

export function DateRangePicker({
  value,
  onChange,
  ariaLabel = "选择日期区间",
  className = "",
  disabled,
  combined = true,
}: DateRangePickerProps) {
  const anchorRef = useRef<HTMLDivElement>(null);
  const [open, setOpen] = useState(false);
  const [startDraft, setStartDraft] = useState(value.start);
  const [endDraft, setEndDraft] = useState(value.end);
  const [view, setView] = useState(() => monthStart(value.start));
  const [pendingStart, setPendingStart] = useState<string | null>(null);

  useEffect(() => {
    setStartDraft(value.start);
    setEndDraft(value.end);
  }, [value.start, value.end]);

  const normalized = useMemo(() => {
    if (value.start && value.end && value.start > value.end) {
      return { start: value.end, end: value.start };
    }
    return value;
  }, [value]);

  const commit = () => {
    const start = parseIsoDate(startDraft.trim());
    const end = parseIsoDate(endDraft.trim());
    if (start && end) {
      const startValue = isoDate(start);
      const endValue = isoDate(end);
      onChange(
        startValue <= endValue
          ? { start: startValue, end: endValue }
          : { start: endValue, end: startValue },
      );
    }
  };

  const pick = (next: string) => {
    if (!pendingStart) {
      setPendingStart(next);
      onChange({ start: next, end: "" });
      setView(monthStart(next));
      return;
    }
    const start = next < pendingStart ? next : pendingStart;
    const end = next < pendingStart ? pendingStart : next;
    onChange({ start, end });
    setPendingStart(null);
    setOpen(false);
  };

  const applyShortcut = (start: string, end: string) => {
    onChange({ start, end });
    setPendingStart(null);
    setOpen(false);
  };

  return (
    <div
      className={`date-control date-range-control ${
        combined ? "is-combined" : ""
      } ${className}`}
      ref={anchorRef}
    >
      {combined ? (
        <div className="range-combined-input">
          <button
            type="button"
            className="date-range-combined-trigger"
            aria-label={ariaLabel}
            disabled={disabled}
            onClick={() => {
              setView(monthStart(normalized.start));
              setPendingStart(
                normalized.start && !normalized.end
                  ? normalized.start
                  : null,
              );
              setOpen((current) => !current);
            }}
          >
            <span className="range-combined-text">
              {normalized.start || "开始日期"}
              {"~"}
              {normalized.end || "结束日期"}
            </span>
            <span className="range-combined-icon">
              <CalendarIcon />
            </span>
          </button>
        </div>
      ) : (
      <div className="date-control-input date-range-inputs">
        <input
          className="input"
          value={startDraft}
          aria-label={`${ariaLabel}开始日期`}
          placeholder="开始日期"
          disabled={disabled}
          onFocus={() => setOpen(true)}
          onPointerDown={() => setOpen(true)}
          onChange={(event) => setStartDraft(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === "Enter") {
              event.preventDefault();
              commit();
              setOpen(false);
            }
            if (event.key === "Escape") setOpen(false);
          }}
        />
        <span className="date-range-separator">至</span>
        <input
          className="input"
          value={endDraft}
          aria-label={`${ariaLabel}结束日期`}
          placeholder="结束日期"
          disabled={disabled}
          onFocus={() => setOpen(true)}
          onPointerDown={() => setOpen(true)}
          onChange={(event) => setEndDraft(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === "Enter") {
              event.preventDefault();
              commit();
              setOpen(false);
            }
            if (event.key === "Escape") setOpen(false);
          }}
        />
        <button
          type="button"
          className="date-control-trigger"
          aria-label="打开区间日历"
          disabled={disabled}
          onClick={() => {
            setView(monthStart(value.start));
            setPendingStart(normalized.start && !normalized.end ? normalized.start : null);
            setOpen((current) => !current);
          }}
        >
          <CalendarIcon />
        </button>
      </div>
      )}
      <CalendarPopover
        open={open && !disabled}
        anchorRef={anchorRef}
        onClose={() => setOpen(false)}
      >
        <div className="calendar-topbar">
          <span>
            {normalized.start || "选择开始日期"}
            {" → "}
            {normalized.end || "选择结束日期"}
          </span>
          <button type="button" onClick={() => applyShortcut(todayIso(), todayIso())}>
            今天
          </button>
        </div>
        <div className="calendar-panels has-shortcuts">
          <aside className="calendar-shortcuts" aria-label="常用日期区间">
            {rangeShortcuts().map((item) => (
              <button
                type="button"
                key={item.label}
                className={
                  normalized.start === item.start && normalized.end === item.end
                    ? "is-active"
                    : ""
                }
                onClick={() => applyShortcut(item.start, item.end)}
              >
                {item.label}
              </button>
            ))}
          </aside>
          <MonthCalendar
            month={view}
            rangeStart={pendingStart || normalized.start}
            rangeEnd={pendingStart ? "" : normalized.end}
            onPick={pick}
            onShift={(offset) => setView((current) => shiftMonth(current, offset))}
          />
          <MonthCalendar
            month={shiftMonth(view, 1)}
            rangeStart={pendingStart || normalized.start}
            rangeEnd={pendingStart ? "" : normalized.end}
            onPick={pick}
            onShift={(offset) => setView((current) => shiftMonth(current, offset))}
          />
        </div>
      </CalendarPopover>
    </div>
  );
}

function currentMonthKey() {
  const now = new Date();
  return `${now.getFullYear()}-${pad(now.getMonth() + 1)}`;
}

function singleMonthShortcuts() {
  const current = currentMonthKey();
  return [
    { label: "本月", value: current },
    { label: "上月", value: shiftMonthKey(current, -1) },
    { label: "今年 1 月", value: `${current.slice(0, 4)}-01` },
    { label: "去年 1 月", value: `${Number(current.slice(0, 4)) - 1}-01` },
    { label: "半年前", value: shiftMonthKey(current, -5) },
    { label: "一年前", value: shiftMonthKey(current, -11) },
  ];
}

function rangeMonthShortcuts() {
  const current = currentMonthKey();
  const year = Number(current.slice(0, 4));
  return [
    { label: "本月", start: current, end: current },
    {
      label: "上月",
      start: shiftMonthKey(current, -1),
      end: shiftMonthKey(current, -1),
    },
    { label: "今年", start: `${year}-01`, end: current },
    { label: "去年", start: `${year - 1}-01`, end: `${year - 1}-12` },
    {
      label: "近半年",
      start: shiftMonthKey(current, -5),
      end: current,
    },
    {
      label: "近一年",
      start: shiftMonthKey(current, -11),
      end: current,
    },
  ];
}

function MonthGrid({
  year,
  start,
  end,
  onPick,
}: {
  year: number;
  start: string;
  end: string;
  onPick: (value: string) => void;
}) {
  const current = currentMonthKey();
  return (
    <div className="month-picker-grid">
      {Array.from({ length: 12 }, (_, index) => {
        const month = index + 1;
        const key = `${year}-${pad(month)}`;
        const isStart = key === start;
        const isEnd = key === end;
        const inRange = Boolean(start && end) && key > start && key < end;
        return (
          <button
            type="button"
            key={key}
            className={[
              isStart || isEnd ? "is-selected" : "",
              inRange ? "is-in-range" : "",
              isStart ? "is-range-start" : "",
              isEnd ? "is-range-end" : "",
              key === current ? "is-today" : "",
            ]
              .filter(Boolean)
              .join(" ")}
            aria-pressed={isStart || isEnd}
            onClick={() => onPick(key)}
          >
            <span>{month} 月</span>
          </button>
        );
      })}
    </div>
  );
}

export function MonthPicker({
  value,
  onChange,
  ariaLabel = "选择月份",
  className = "",
  disabled,
}: MonthPickerProps) {
  const anchorRef = useRef<HTMLDivElement>(null);
  const [open, setOpen] = useState(false);
  const [draft, setDraft] = useState(value);
  const [year, setYear] = useState(
    () => parseMonth(value)?.getFullYear() || new Date().getFullYear(),
  );

  useEffect(() => setDraft(value), [value]);

  const commit = () => {
    const parsed = parseMonth(draft.trim());
    if (parsed) {
      const next = monthKey(parsed);
      onChange(next);
      setDraft(next);
      return true;
    }
    setDraft(value);
    return false;
  };

  const choose = (next: string) => {
    onChange(next);
    setDraft(next);
    setYear(Number(next.slice(0, 4)));
    setOpen(false);
  };

  return (
    <div className={`date-control month-control ${className}`} ref={anchorRef}>
      <div className="date-control-input">
        <input
          className="input"
          value={draft}
          aria-label={ariaLabel}
          placeholder="YYYY-MM"
          disabled={disabled}
          onFocus={() => {
            setYear(
              parseMonth(value)?.getFullYear() || new Date().getFullYear(),
            );
            setOpen(true);
          }}
          onPointerDown={() => setOpen(true)}
          onChange={(event) => setDraft(event.target.value)}
          onBlur={() => void commit()}
          onKeyDown={(event) => {
            if (event.key === "Enter") {
              event.preventDefault();
              if (commit()) setOpen(false);
            }
            if (event.key === "Escape") setOpen(false);
          }}
        />
        <button
          type="button"
          className="date-control-trigger"
          aria-label="打开月份选择"
          disabled={disabled}
          onClick={() => setOpen((current) => !current)}
        >
          <CalendarIcon />
        </button>
      </div>
      <CalendarPopover
        open={open && !disabled}
        anchorRef={anchorRef}
        width={500}
        onClose={() => setOpen(false)}
      >
        <div className="month-picker-panel month-picker-layout">
          <aside className="calendar-shortcuts month-picker-shortcuts">
            {singleMonthShortcuts().map((item) => (
              <button
                type="button"
                key={item.label}
                className={item.value === value ? "is-active" : ""}
                onClick={() => choose(item.value)}
              >
                {item.label}
              </button>
            ))}
          </aside>
          <div className="month-picker-main">
            <div className="month-picker-head">
              <button
                type="button"
                aria-label="上一年"
                onClick={() => setYear((current) => current - 1)}
              >
                ‹
              </button>
              <strong>{year} 年</strong>
              <button
                type="button"
                aria-label="下一年"
                onClick={() => setYear((current) => current + 1)}
              >
                ›
              </button>
            </div>
            <MonthGrid
              year={year}
              start={value}
              end={value}
              onPick={choose}
            />
            <button
              type="button"
              className="month-picker-today"
              onClick={() => choose(currentMonthKey())}
            >
              回到本月
            </button>
          </div>
        </div>
      </CalendarPopover>
    </div>
  );
}

export function MonthRangePicker({
  value,
  onChange,
  ariaLabel = "选择月份区间",
  className = "",
  disabled,
  maxMonths = 24,
}: MonthRangePickerProps) {
  const anchorRef = useRef<HTMLDivElement>(null);
  const [open, setOpen] = useState(false);
  const [startDraft, setStartDraft] = useState(value.start);
  const [endDraft, setEndDraft] = useState(value.end);
  const [year, setYear] = useState(
    () =>
      parseMonth(value.start)?.getFullYear() || new Date().getFullYear(),
  );
  const [pendingStart, setPendingStart] = useState<string | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    setStartDraft(value.start);
    setEndDraft(value.end);
  }, [value.start, value.end]);

  const normalized = useMemo(() => {
    if (value.start && value.end && value.start > value.end) {
      return { start: value.end, end: value.start };
    }
    return value;
  }, [value]);

  const validateRange = (start: string, end: string) => {
    if (!parseMonth(start) || !parseMonth(end)) {
      return "请输入有效的年月，例如 2026-12";
    }
    const count = Math.abs(monthSerial(end) - monthSerial(start)) + 1;
    if (count > maxMonths) {
      return `最多选择 ${maxMonths} 个月`;
    }
    return "";
  };

  const commit = () => {
    const start = parseMonth(startDraft.trim());
    const end = parseMonth(endDraft.trim());
    if (!start || !end) {
      setError("请输入有效的年月，例如 2026-12");
      return false;
    }
    const startValue = monthKey(start);
    const endValue = monthKey(end);
    const errorText = validateRange(startValue, endValue);
    if (errorText) {
      setError(errorText);
      return false;
    }
    const next =
      startValue <= endValue
        ? { start: startValue, end: endValue }
        : { start: endValue, end: startValue };
    onChange(next);
    setError("");
    setPendingStart(null);
    return true;
  };

  const pick = (next: string) => {
    setError("");
    const base =
      pendingStart ||
      (normalized.start && !normalized.end ? normalized.start : "");
    if (!base) {
      setPendingStart(next);
      setStartDraft(next);
      setEndDraft("");
      onChange({ start: next, end: "" });
      return;
    }
    const errorText = validateRange(base, next);
    if (errorText) {
      setError(errorText);
      return;
    }
    const range =
      base <= next
        ? { start: base, end: next }
        : { start: next, end: base };
    onChange(range);
    setStartDraft(range.start);
    setEndDraft(range.end);
    setPendingStart(null);
    setOpen(false);
  };

  const applyShortcut = (start: string, end: string) => {
    onChange({ start, end });
    setStartDraft(start);
    setEndDraft(end);
    setYear(Number(start.slice(0, 4)));
    setPendingStart(null);
    setError("");
    setOpen(false);
  };

  return (
    <div
      className={`date-control date-range-control month-range-control ${className}`}
      ref={anchorRef}
    >
      <div className="date-control-input date-range-inputs">
        <input
          className="input"
          value={startDraft}
          aria-label={`${ariaLabel}开始月份`}
          placeholder="开始月份"
          disabled={disabled}
          onFocus={() => setOpen(true)}
          onPointerDown={() => setOpen(true)}
          onChange={(event) => setStartDraft(event.target.value)}
          onBlur={() => void commit()}
          onKeyDown={(event) => {
            if (event.key === "Enter") {
              event.preventDefault();
              if (commit()) setOpen(false);
            }
            if (event.key === "Escape") setOpen(false);
          }}
        />
        <span className="date-range-separator">至</span>
        <input
          className="input"
          value={endDraft}
          aria-label={`${ariaLabel}结束月份`}
          placeholder="结束月份"
          disabled={disabled}
          onFocus={() => setOpen(true)}
          onPointerDown={() => setOpen(true)}
          onChange={(event) => setEndDraft(event.target.value)}
          onBlur={() => void commit()}
          onKeyDown={(event) => {
            if (event.key === "Enter") {
              event.preventDefault();
              if (commit()) setOpen(false);
            }
            if (event.key === "Escape") setOpen(false);
          }}
        />
        <button
          type="button"
          className="date-control-trigger"
          aria-label="打开月份区间选择"
          disabled={disabled}
          onClick={() => {
            setYear(
              parseMonth(value.start)?.getFullYear() ||
                new Date().getFullYear(),
            );
            setPendingStart(normalized.start && !normalized.end ? normalized.start : null);
            setOpen((current) => !current);
          }}
        >
          <CalendarIcon />
        </button>
      </div>
      <CalendarPopover
        open={open && !disabled}
        anchorRef={anchorRef}
        width={560}
        onClose={() => setOpen(false)}
      >
        <div className="calendar-topbar">
          <span>
            {normalized.start || "选择开始月份"}
            {" → "}
            {normalized.end || "选择结束月份"}
            {" · 最多 "}
            {maxMonths}
            {" 个月"}
          </span>
        </div>
        <div className="month-picker-panel month-picker-layout">
          <aside className="calendar-shortcuts month-picker-shortcuts">
            {rangeMonthShortcuts().map((item) => (
              <button
                type="button"
                key={item.label}
                className={
                  normalized.start === item.start &&
                  normalized.end === item.end
                    ? "is-active"
                    : ""
                }
                onClick={() => applyShortcut(item.start, item.end)}
              >
                {item.label}
              </button>
            ))}
          </aside>
          <div className="month-picker-main">
            <div className="month-picker-head">
              <button
                type="button"
                aria-label="上一年"
                onClick={() => setYear((current) => current - 1)}
              >
                ‹
              </button>
              <strong>{year} 年</strong>
              <button
                type="button"
                aria-label="下一年"
                onClick={() => setYear((current) => current + 1)}
              >
                ›
              </button>
            </div>
            <MonthGrid
              year={year}
              start={pendingStart || normalized.start}
              end={pendingStart ? "" : normalized.end}
              onPick={pick}
            />
            {error && <div className="month-picker-error">{error}</div>}
            <button
              type="button"
              className="month-picker-today"
              onClick={() =>
                applyShortcut(currentMonthKey(), currentMonthKey())
              }
            >
              回到本月
            </button>
          </div>
        </div>
      </CalendarPopover>
    </div>
  );
}
