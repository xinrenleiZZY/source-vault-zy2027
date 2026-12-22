"use client";

import {
  useEffect,
  useId,
  useMemo,
  useRef,
  useState,
  type KeyboardEvent,
} from "react";
import { createPortal } from "react-dom";

interface CodeComboboxProps {
  value: string;
  options: string[];
  onChange: (value: string) => void;
  placeholder?: string;
  ariaLabel?: string;
  disabled?: boolean;
}

function ChevronIcon() {
  return (
    <svg viewBox="0 0 20 20" aria-hidden="true">
      <path d="m5.5 7.5 4.5 4.5 4.5-4.5" />
    </svg>
  );
}

export default function CodeCombobox({
  value,
  options,
  onChange,
  placeholder = "搜索或输入编码",
  ariaLabel = "编码",
  disabled = false,
}: CodeComboboxProps) {
  const listId = useId();
  const anchorRef = useRef<HTMLDivElement>(null);
  const panelRef = useRef<HTMLDivElement>(null);
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState(value);
  const [highlightedIndex, setHighlightedIndex] = useState(0);
  const [position, setPosition] = useState({
    top: 0,
    left: 0,
    width: 280,
  });

  useEffect(() => setQuery(value), [value]);

  const uniqueOptions = useMemo(
    () =>
      Array.from(new Set(options.filter(Boolean))).sort((left, right) =>
        left.localeCompare(right),
      ),
    [options],
  );
  const filteredOptions = useMemo(() => {
    const keyword = query.trim().toLowerCase();
    if (!keyword) return uniqueOptions;
    return uniqueOptions.filter((option) =>
      option.toLowerCase().includes(keyword),
    );
  }, [query, uniqueOptions]);

  useEffect(() => {
    if (!open) return;
    const updatePosition = () => {
      const rect = anchorRef.current?.getBoundingClientRect();
      if (!rect) return;
      const width = Math.max(240, rect.width);
      const left = Math.max(
        12,
        Math.min(rect.left, window.innerWidth - width - 12),
      );
      const estimatedHeight = Math.min(280, 56 + filteredOptions.length * 38);
      const below = rect.bottom + 6;
      const top =
        below + estimatedHeight > window.innerHeight - 12
          ? Math.max(12, rect.top - estimatedHeight - 6)
          : below;
      setPosition({ top, left, width });
    };
    updatePosition();

    const closeOutside = (event: PointerEvent) => {
      const target = event.target as Node;
      if (
        anchorRef.current?.contains(target) ||
        panelRef.current?.contains(target)
      ) {
        return;
      }
      setOpen(false);
    };
    window.addEventListener("resize", updatePosition);
    window.addEventListener("scroll", updatePosition, true);
    document.addEventListener("pointerdown", closeOutside);
    return () => {
      window.removeEventListener("resize", updatePosition);
      window.removeEventListener("scroll", updatePosition, true);
      document.removeEventListener("pointerdown", closeOutside);
    };
  }, [filteredOptions.length, open]);

  const choose = (next: string) => {
    onChange(next);
    setQuery(next);
    setHighlightedIndex(0);
    setOpen(false);
  };

  const handleKeyDown = (event: KeyboardEvent<HTMLInputElement>) => {
    if (event.key === "ArrowDown") {
      event.preventDefault();
      setOpen(true);
      setHighlightedIndex((current) =>
        filteredOptions.length
          ? (current + 1) % filteredOptions.length
          : 0,
      );
      return;
    }
    if (event.key === "ArrowUp") {
      event.preventDefault();
      setOpen(true);
      setHighlightedIndex((current) =>
        filteredOptions.length
          ? (current - 1 + filteredOptions.length) % filteredOptions.length
          : 0,
      );
      return;
    }
    if (event.key === "Enter" && open && filteredOptions.length) {
      event.preventDefault();
      choose(filteredOptions[highlightedIndex] || filteredOptions[0]);
      return;
    }
    if (event.key === "Escape") {
      setOpen(false);
    }
  };

  return (
    <>
      <div className="code-combobox" ref={anchorRef}>
        <input
          className="input mono code-combobox-input"
          value={query}
          role="combobox"
          aria-label={ariaLabel}
          aria-autocomplete="list"
          aria-expanded={open}
          aria-controls={listId}
          placeholder={placeholder}
          disabled={disabled}
          onFocus={() => setOpen(true)}
          onClick={() => setOpen(true)}
          onChange={(event) => {
            const next = event.target.value;
            setQuery(next);
            onChange(next);
            setHighlightedIndex(0);
            setOpen(true);
          }}
          onKeyDown={handleKeyDown}
        />
        <button
          type="button"
          className="code-combobox-trigger"
          aria-label={open ? "收起编码列表" : "展开编码列表"}
          aria-expanded={open}
          disabled={disabled}
          onMouseDown={(event) => event.preventDefault()}
          onClick={() => setOpen((current) => !current)}
        >
          <ChevronIcon />
        </button>
      </div>
      {open &&
        !disabled &&
        createPortal(
          <div
            ref={panelRef}
            id={listId}
            className="code-combobox-popover"
            style={{
              top: position.top,
              left: position.left,
              width: position.width,
            }}
            role="listbox"
          >
            <div className="code-combobox-head">
              <span>规则分组编码</span>
              <small>{filteredOptions.length} 项</small>
            </div>
            <div className="code-combobox-options">
              {filteredOptions.length ? (
                filteredOptions.map((option, index) => (
                  <button
                    type="button"
                    key={option}
                    role="option"
                    aria-selected={option === value}
                    className={[
                      "code-combobox-option",
                      option === value ? "is-selected" : "",
                      index === highlightedIndex ? "is-highlighted" : "",
                    ]
                      .filter(Boolean)
                      .join(" ")}
                    onMouseEnter={() => setHighlightedIndex(index)}
                    onClick={() => choose(option)}
                  >
                    <span className="mono">{option}</span>
                    <i>{option === value ? "✓" : "选择"}</i>
                  </button>
                ))
              ) : (
                <div className="code-combobox-empty">
                  <strong>{query.trim() ? "使用新编码" : "暂无已有编码"}</strong>
                  <span>
                    {query.trim()
                      ? `将保存为 ${query.trim()}`
                      : "可直接输入新的规则分组编码"}
                  </span>
                </div>
              )}
            </div>
            <div className="code-combobox-foot">
              支持输入新编码；已有编码可直接搜索选择
            </div>
          </div>,
          document.body,
        )}
    </>
  );
}
