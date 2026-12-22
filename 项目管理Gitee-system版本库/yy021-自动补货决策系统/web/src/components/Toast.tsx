"use client";

import { useCallback, useRef, useState } from "react";

export type ToastKind = "info" | "success" | "error";

export interface ToastItem {
  id: number;
  kind: ToastKind;
  text: string;
}

const KIND_STYLE: Record<ToastKind, { border: string; icon: string }> = {
  info: { border: "var(--accent-blue)", icon: "ℹ️" },
  success: { border: "var(--accent-green)", icon: "✅" },
  error: { border: "var(--accent-red)", icon: "⚠️" },
};

/** 页面顶部提示通知（居中、自动消失，层级高于弹窗） */
export function ToastStack({ items, onClose }: { items: ToastItem[]; onClose: (id: number) => void }) {
  if (items.length === 0) return null;
  return (
    <div
      className="fixed left-1/2 -translate-x-1/2 flex flex-col items-center gap-2"
      style={{ top: 16, zIndex: 9000, pointerEvents: "none" }}
      role="status"
      aria-live="polite"
    >
      {items.map(t => {
        const st = KIND_STYLE[t.kind];
        return (
          <div
            key={t.id}
            className="flex items-start gap-2 px-3 py-2 rounded-lg text-sm shadow-lg max-w-[560px]"
            style={{
              backgroundColor: "var(--bg-secondary)",
              border: `1px solid ${st.border}`,
              borderLeftWidth: 4,
              color: "var(--text-primary)",
              boxShadow: "0 6px 20px rgba(15,23,42,0.18)",
              pointerEvents: "auto",
            }}
          >
            <span aria-hidden="true">{st.icon}</span>
            <span className="flex-1">{t.text}</span>
            <button
              onClick={() => onClose(t.id)}
              aria-label="关闭提示"
              className="px-1 leading-none"
              style={{ color: "var(--text-tertiary)" }}
            >
              ×
            </button>
          </div>
        );
      })}
    </div>
  );
}

/** 顶部通知管理：push(文本, 类型) 后 ttl 毫秒自动消失 */
export function useToasts(ttlMs = 5000) {
  const [items, setItems] = useState<ToastItem[]>([]);
  const seq = useRef(0);

  const close = useCallback((id: number) => {
    setItems(prev => prev.filter(t => t.id !== id));
  }, []);

  const push = useCallback((text: string, kind: ToastKind = "info", ttl = ttlMs) => {
    const id = ++seq.current;
    setItems(prev => [...prev, { id, kind, text }]);
    if (ttl > 0) {
      setTimeout(() => setItems(prev => prev.filter(t => t.id !== id)), ttl);
    }
    return id;
  }, [ttlMs]);

  return { items, push, close };
}
