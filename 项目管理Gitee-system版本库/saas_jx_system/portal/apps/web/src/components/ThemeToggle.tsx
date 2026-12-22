"use client";

/**
 * 主题切换按钮（太阳 / 月亮图标）。
 * 点击切换 html.dark class，并把偏好记到 localStorage。
 * SSR 初始值由 layout.tsx 中的注入脚本处理，避免首屏闪白。
 */
import { useEffect, useState } from "react";
import { Moon, Sun } from "lucide-react";
import { getThemePref, saveThemePref, type ThemePref } from "@/lib/auth";

export default function ThemeToggle() {
  const [theme, setTheme] = useState<ThemePref>("light");
  // 挂载后：读偏好，确保服务端渲染和客户端 hydration 一致
  useEffect(() => {
    const p = getThemePref();
    apply(p, false);
  }, []);

  const apply = (p: ThemePref, persist: boolean) => {
    setTheme(p);
    const root = document.documentElement;
    root.classList.toggle("dark", p === "dark");
    if (persist) saveThemePref(p);
  };

  const toggle = () => apply(theme === "dark" ? "light" : "dark", true);

  // 轻量的圆形按钮，右上角浮动
  return (
    <button
      type="button"
      onClick={toggle}
      aria-label={theme === "dark" ? "切换到亮色主题" : "切换到暗色主题"}
      title={theme === "dark" ? "切换到亮色主题" : "切换到暗色主题"}
      className="w-9 h-9 rounded-full flex items-center justify-center transition-all no-select"
      style={{
        background: "var(--bg-surface)",
        border: "1px solid var(--border-color)",
        color: "var(--text-secondary)",
        boxShadow: "0 4px 14px -6px rgba(0,0,0,0.18)",
      }}
    >
      {theme === "dark" ? (
        <Sun className="w-4 h-4" style={{ color: "var(--accent-warn)" }} />
      ) : (
        <Moon className="w-4 h-4" style={{ color: "var(--accent-secondary)" }} />
      )}
    </button>
  );
}
