"use client";

/**
 * 登出页（/logout）。
 *
 * 背景（2026-10-10）：此前 Next.js App Router 下没有 logout/page.tsx，
 *   直接访问 /logout 会命中框架内置的英文 404 页（且因 AppShell 只特判
 *   /login、/register，侧边栏还会挂在 404 页旁边，看起来像页面坏了）。
 *   侧边栏「登出」按钮走的是纯客户端 router.replace("/login")，不产生 URL，
 *   但外部系统（SSO 回跳、书签、第三方应用、非 JS 客户端）需要一个可访问的
 *   登出地址 —— 这里补上。
 *
 * 行为：清后端 cookie（尽力）→ 清本地 token → replace 到 /login。
 *   用 replace 而非 push，避免用户按「返回」回到已登出的页面。
 */
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { Loader2, LogOut } from "lucide-react";
import { performLogout } from "@/lib/logout";

export default function LogoutPage() {
  const router = useRouter();
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let alive = true;
    (async () => {
      await performLogout();
      if (!alive) return;
      router.replace("/login");
    })().catch((e: unknown) => {
      if (alive) setError(e instanceof Error ? e.message : String(e));
    });
    return () => {
      alive = false;
    };
  }, [router]);

  return (
    <div className="w-full max-w-[380px]">
      <div
        className="panel hud p-8 text-center animate-fade-in"
        style={{
          backdropFilter: "blur(12px)",
          background: "color-mix(in srgb, var(--bg-surface) 80%, transparent)",
        }}
      >
        <div
          className="inline-flex items-center justify-center w-12 h-12 rounded-2xl mb-3"
          style={{
            background: "var(--accent-gradient)",
            boxShadow: "0 10px 30px -6px var(--glow-color)",
          }}
        >
          <LogOut className="w-6 h-6" style={{ color: "#fff" }} />
        </div>

        <h1 className="text-lg font-semibold" style={{ color: "var(--text-primary)" }}>
          {error ? "登出未完成" : "正在退出登录…"}
        </h1>
        <p className="text-sm mt-2" style={{ color: "var(--text-muted)" }}>
          {error ? error : "正在清理登录状态，即将返回登录页"}
        </p>

        {!error && (
          <div
            className="mt-5 flex items-center justify-center gap-2 text-sm"
            style={{ color: "var(--text-muted)" }}
          >
            <Loader2 className="w-4 h-4 animate-spin" />
            请稍候
          </div>
        )}

        {/* 兜底入口：即使跳转失败，也能手动回到登录页 */}
        <button
          type="button"
          onClick={() => router.replace("/login")}
          className="mt-5 w-full py-2 rounded-lg text-sm font-medium transition-opacity hover:opacity-90"
          style={{ background: "var(--accent-gradient)", color: "#fff" }}
        >
          返回登录页
        </button>
      </div>
    </div>
  );
}
