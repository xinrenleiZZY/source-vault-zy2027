"use client";

import { useEffect } from "react";

/**
 * 应用级错误边界（2026-10-15 新增）
 *
 * 背景：前端某个页面在客户端抛异常时，Next.js 会整页替换成白屏错误页
 * （"Application error: a client-side exception has occurred"）。日报大屏图是
 * 用 headless Chromium 截 /board 生成的，之前只要"截到图"就算成功，于是这张
 * 白屏错误页被当成大屏图发到了飞书（用户实际收到过）。
 *
 * 有了这个边界：页面出错时渲染的是可读的兜底文案（页面骨架还在），
 * 同时后端截图前的正文校验会因缺少大屏标志而判失败 → 回退 matplotlib 绘图，
 * 保证发出去的永远是有效图片，且用户能看到出错原因。
 */
export default function GlobalError({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  useEffect(() => {
    // 控制台留痕，便于运维/取证（后端截图时会收集 console error）
    console.error("[页面异常]", error);
  }, [error]);

  return (
    <div className="p-8">
      <h1 className="text-xl font-bold mb-2">页面渲染出错</h1>
      <p className="text-sm mb-4" style={{ color: "var(--text-secondary)" }}>
        该页面在客户端抛出异常，已阻止整页白屏。可点击下方重试；若持续出现请把下面这行信息反馈给IT。
      </p>
      <pre className="text-xs p-3 rounded mb-4 overflow-auto" style={{ backgroundColor: "var(--bg-tertiary)" }}>
        {error?.message || String(error)}
        {error?.digest ? `\n(digest: ${error.digest})` : ""}
      </pre>
      <button
        onClick={() => reset()}
        className="px-3 py-1.5 rounded-md text-sm font-medium text-white"
        style={{ backgroundColor: "var(--accent-blue)" }}
      >
        重试
      </button>
    </div>
  );
}
