"use client";

import { useEffect, useRef, type ReactNode } from "react";

import { useClampedPanel } from "@/lib/anchored-panel";
import { FILTER_BTN_CLS } from "@/components/MultiSelectFilter";

interface Props {
  label: string;
  summary: string;
  active?: boolean;
  pending?: boolean;
  onSearch: () => void;
  onCancel: () => void;
  children: ReactNode;
  width?: string;
  panelWidth?: number;
}

/**
 * 产品列表通用列筛选浮层。
 *
 * 与计算结果页的多选筛选保持一致：按钮显示当前条件，点击后编辑草稿，
 * 面板内统一通过【取消】回滚或【搜索】应用页面全部条件。
 */
export default function ColumnFilterPopover({
  label, summary, active, pending, onSearch, onCancel, children,
  width = "8.5rem", panelWidth = 288,
}: Props) {
  const panel = useClampedPanel<HTMLDivElement>({ width: panelWidth, minHeight: 150 });
  const { open, closePanel, openPanel, style: panelStyle } = panel;
  const boxRef = useRef<HTMLDivElement | null>(null);

  const setRefs = (el: HTMLDivElement | null) => {
    boxRef.current = el;
    panel.ref.current = el;
  };

  useEffect(() => {
    if (!open) return;
    const onDocDown = (e: MouseEvent) => {
      if (boxRef.current && !boxRef.current.contains(e.target as Node)) closePanel();
    };
    document.addEventListener("mousedown", onDocDown);
    return () => document.removeEventListener("mousedown", onDocDown);
  }, [open, closePanel]);

  const apply = () => {
    closePanel();
    onSearch();
  };
  const cancel = () => {
    closePanel();
    onCancel();
  };

  return (
    <div className="relative" ref={setRefs}>
      <button
        type="button"
        onClick={() => (open ? closePanel() : openPanel())}
        className={FILTER_BTN_CLS}
        style={{
          width,
          backgroundColor: "var(--bg-secondary)",
          borderColor: pending
            ? "var(--accent-orange, #f59e0b)"
            : active || open ? "var(--accent-blue)" : "var(--border-color)",
          color: active ? "var(--accent-blue)" : "var(--text-primary)",
        }}
        title={active ? `已筛选：${summary}` : label}
      >
        <span className="truncate">{summary}</span>
        <span style={{ color: "var(--text-tertiary)" }}>▾</span>
      </button>

      {open && (
        <div
          className="text-xs p-2"
          style={{
            ...panelStyle,
            backgroundColor: "var(--bg-secondary)",
            border: "1px solid var(--border-color)",
            borderRadius: "0.5rem",
            boxShadow: "0 8px 24px rgba(15, 23, 42, 0.14)",
            zIndex: 60,
          }}
          onClick={e => e.stopPropagation()}
          onKeyDown={e => {
            if (e.key === "Enter") {
              e.preventDefault();
              apply();
            } else if (e.key === "Escape") {
              e.preventDefault();
              cancel();
            }
          }}
        >
          <div>{children}</div>
          <div className="flex items-center justify-end gap-2 mt-2 pt-2 border-t" style={{ borderColor: "var(--border-color)" }}>
            <button
              type="button"
              onClick={cancel}
              className="px-2.5 py-1 rounded-md text-xs border"
              style={{ borderColor: "var(--border-color)", backgroundColor: "var(--bg-secondary)", color: "var(--text-primary)" }}
            >
              取消
            </button>
            <button
              type="button"
              onClick={apply}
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
      )}
    </div>
  );
}
