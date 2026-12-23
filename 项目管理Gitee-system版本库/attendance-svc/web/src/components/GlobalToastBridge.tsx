"use client";

import { useEffect, useRef, useState } from "react";

export default function GlobalToastBridge() {
  const [notice, setNotice] = useState("");
  const timer = useRef<number | null>(null);
  const seen = useRef(new WeakMap<Element, string>());

  useEffect(() => {
    const show = (element: Element) => {
      const text = (element.textContent || "").trim();
      if (!text || seen.current.get(element) === text) return;
      seen.current.set(element, text);
      element.classList.add("inline-toast-source");
      if (timer.current) window.clearTimeout(timer.current);
      const duration = Math.min(10000, Math.max(5000, text.length * 100));
      setNotice(text);
      timer.current = window.setTimeout(() => {
        setNotice("");
        timer.current = null;
      }, duration);
    };
    const scan = () => {
      document.querySelectorAll(".success-note").forEach(show);
    };
    const observer = new MutationObserver(scan);
    observer.observe(document.body, {
      childList: true,
      subtree: true,
      characterData: true,
    });
    scan();
    return () => {
      observer.disconnect();
      if (timer.current) window.clearTimeout(timer.current);
    };
  }, []);

  if (!notice) return null;
  return (
    <div className="top-toast" role="status" aria-live="polite">
      <span className="top-toast-icon">✓</span>
      <span>{notice}</span>
      <button
        type="button"
        aria-label="关闭提示"
        onClick={() => {
          if (timer.current) window.clearTimeout(timer.current);
          timer.current = null;
          setNotice("");
        }}
      >
        ×
      </button>
    </div>
  );
}
