/**
 * Tailwind CSS v4 配置：
 *   - darkMode: 'class'（与 globals.css 中的 .dark 切换联动）
 *   - content: 扫描 src/ 下所有 ts/tsx
 *   - 主题 token 主要在 globals.css 中通过 CSS 变量 / @theme 块定义
 *     这里仅扩展少量 Tailwind 需要的配置
 */
import type { Config } from "tailwindcss";

const config: Config = {
  darkMode: "class",
  content: [
    "./src/app/**/*.{ts,tsx,mdx}",
    "./src/components/**/*.{ts,tsx,mdx}",
    "./src/lib/**/*.{ts,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        // 语义色（值由 globals.css CSS 变量注入，便于亮/暗切换）
        surface: "var(--bg-surface)",
        "surface-2": "var(--bg-surface-2)",
        border: "var(--border-color)",
        primary: "var(--accent-primary)",
        "primary-2": "var(--accent-secondary)",
        success: "var(--accent-success)",
        danger: "var(--accent-danger)",
      },
      fontFamily: {
        sans: [
          "Inter",
          "PingFang SC",
          "Microsoft YaHei",
          "system-ui",
          "sans-serif",
        ],
        mono: ["JetBrains Mono", "Consolas", "monospace"],
      },
      boxShadow: {
        glow: "0 0 24px 0 var(--glow-color)",
        "glow-sm": "0 0 12px 0 var(--glow-color)",
      },
      keyframes: {
        "fade-in": {
          "0%": { opacity: "0", transform: "translateY(4px)" },
          "100%": { opacity: "1", transform: "translateY(0)" },
        },
        "pulse-glow": {
          "0%,100%": { boxShadow: "0 0 8px var(--glow-color)" },
          "50%":     { boxShadow: "0 0 20px var(--glow-color)" },
        },
      },
      animation: {
        "fade-in": "fade-in 300ms ease-out both",
        "pulse-glow": "pulse-glow 2.4s ease-in-out infinite",
      },
    },
  },
  plugins: [],
};

export default config;
