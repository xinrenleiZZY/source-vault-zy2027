"use client";

import { useState, useEffect } from "react";

/**
 * WatermarkBanner - 顶部水印滚动横幅
 * 在页面顶部显示带水印滚动文字的装饰性横幅
 */
export default function WatermarkBanner({ title = "仪表盘" }: { title?: string }) {
  const [mounted, setMounted] = useState(false);

  useEffect(() => {
    setMounted(true);
  }, []);

  if (!mounted) return null;

  return (
    <div className="relative mb-6 overflow-hidden rounded-xl border" style={{ borderColor: "var(--border-color)" }}>
      {/* Background watermark scrolling text */}
      <div
        className="pointer-events-none absolute inset-0 flex items-center overflow-hidden opacity-[0.06]"
        style={{ fontFamily: "'JetBrains Mono', 'Consolas', monospace" }}
      >
        <div className="animate-marquee whitespace-nowrap">
          <span className="select-none text-[6rem] font-black leading-none" style={{ color: "var(--text-primary)" }}>
            JXSPACE_SYSTEM<span className="mx-[4vw]" style={{ color: "var(--text-tertiary)" }}>◆</span>
            JXSPACE_SYSTEM<span className="mx-[4vw]" style={{ color: "var(--text-tertiary)" }}>◆</span>
            JXSPACE_SYSTEM<span className="mx-[4vw]" style={{ color: "var(--text-tertiary)" }}>◆</span>
            JXSPACE_SYSTEM<span className="mx-[4vw]" style={{ color: "var(--text-tertiary)" }}>◆</span>
            JXSPACE_SYSTEM<span className="mx-[4vw]" style={{ color: "var(--text-tertiary)" }}>◆</span>
          </span>
        </div>
      </div>

      {/* Content */}
      <div className="relative z-10 px-6 py-8">
        <h1 className="text-2xl font-bold" style={{ color: "var(--text-primary)" }}>
          {title}
        </h1>
        <div className="mt-2 h-0.5 w-16" style={{ background: "var(--endspace-accent)" }} />
      </div>

      <style jsx>{`
        @keyframes marquee {
          0% { transform: translateX(0); }
          100% { transform: translateX(-50%); }
        }
        .animate-marquee {
          animation: marquee 20s linear infinite;
        }
      `}</style>
    </div>
  );
}
