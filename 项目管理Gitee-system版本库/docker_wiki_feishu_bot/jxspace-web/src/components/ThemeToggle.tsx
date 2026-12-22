"use client";

import { useEffect, useState } from "react";

import { Icon } from "@/components/Icons";

export function ThemeToggle() {
  const [dark, setDark] = useState(false);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    const isDark = document.documentElement.classList.contains("dark");
    setDark(isDark);
    setReady(true);
  }, []);

  function toggle() {
    const next = !dark;
    setDark(next);
    document.documentElement.classList.toggle("dark", next);
    document.documentElement.style.colorScheme = next ? "dark" : "light";
    try {
      localStorage.setItem("portal-theme", next ? "dark" : "light");
    } catch {
      // 隐私模式下仍允许当前页面切换。
    }
    document.cookie = `theme=${next ? "dark" : "light"};path=/;max-age=${365 * 24 * 60 * 60};samesite=lax`;
  }

  return (
    <button
      type="button"
      onClick={toggle}
      className="portal-header-icon"
      aria-label={dark ? "切换到亮色主题" : "切换到暗色主题"}
      title={dark ? "切换到亮色主题" : "切换到暗色主题"}
      disabled={!ready}
    >
      <Icon name={dark ? "sun" : "moon"} />
    </button>
  );
}

export default ThemeToggle;
