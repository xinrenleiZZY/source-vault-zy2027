"use client";

import { useCallback, useEffect, useRef, useState, type CSSProperties } from "react";

interface Options {
  /** 期望宽度（放不下时自动收窄到视口内） */
  width?: number;
  /** 与触发元素的间距 */
  gap?: number;
  /** 距视口边缘的最小留白 */
  margin?: number;
  /** 下方空间不足多少像素时考虑向上翻 */
  minHeight?: number;
}

//
// 筛选浮层定位：面板贴在触发元素下方展开，并自动夹在视口内。
// 右侧放不下就向左收，下方放不下就向上翻并内部滚动，
// 避免像「计算日期」那样被窗口右边界裁掉、看不全。
//
export function useClampedPanel<T extends HTMLElement>({
  width = 220, gap = 4, margin = 8, minHeight = 200,
}: Options = {}) {
  const ref = useRef<T | null>(null);
  const [open, setOpen] = useState(false);
  const [style, setStyle] = useState<CSSProperties>({
    position: "fixed", left: -9999, top: 0, width,
  });

  const place = useCallback(() => {
    const el = ref.current;
    if (!el || typeof window === "undefined") return;
    const rect = el.getBoundingClientRect();
    const vw = window.innerWidth;
    const vh = window.innerHeight;
    const w = Math.min(width, vw - margin * 2);
    const left = Math.max(margin, Math.min(rect.left, vw - w - margin));

    const below = vh - rect.bottom - gap - margin;
    const above = rect.top - gap - margin;
    const flip = below < minHeight && above > below;
    const maxHeight = Math.max(minHeight, flip ? above : below);

    setStyle(flip
      ? { position: "fixed", left, bottom: vh - rect.top + gap, width: w, maxHeight, overflowY: "auto" }
      : { position: "fixed", left, top: rect.bottom + gap, width: w, maxHeight, overflowY: "auto" });
  }, [width, gap, margin, minHeight]);

  const openPanel = useCallback(() => {
    place();
    setOpen(true);
  }, [place]);

  const closePanel = useCallback(() => setOpen(false), []);

  const togglePanel = useCallback(() => {
    if (open) closePanel();
    else openPanel();
  }, [open, closePanel, openPanel]);

  useEffect(() => {
    if (!open) return;
    const onMove = () => place();
    window.addEventListener("resize", onMove);
    window.addEventListener("scroll", onMove, true);
    return () => {
      window.removeEventListener("resize", onMove);
      window.removeEventListener("scroll", onMove, true);
    };
  }, [open, place]);

  return { ref, open, setOpen, openPanel, closePanel, togglePanel, style };
}
