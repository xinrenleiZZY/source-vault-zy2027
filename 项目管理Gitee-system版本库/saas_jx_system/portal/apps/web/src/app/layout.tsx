/**
 * 根布局（Server Component）：
 *   - html 注入主题 class + inline themeInitSnippet（SSR 防闪白）
 *   - 右上角固定 ThemeToggle
 *   - 路由 / 布局判断交给客户端 AppShell（用 usePathname 拿真实路径）
 *     ↳ /login   → LoginShell（全屏无侧边栏）
 *     ↳ 其他     → AuthGuard + MainShell（侧边栏 + 主内容）
 *
 * Bug 根因（2026-08-30）：
 *   之前用 Server Component 的 async Shell + headers() 读 pathname，
 *   但 Next.js 15 Server Component 里 headers() 拿不到 middleware 设置的
 *   x-invoke-path / x-matched-path（Edge middleware 的自定义 header
 *   不会透传到 Server Component），导致 pathname 恒为 "" → isLoginPage
 *   恒为 false → 所有路由（含 /login）都进 MainShell 分支，
 *   登录页被塞进侧边栏双栏布局 → 「布局错乱 + 未登录也看到导航」。
 *   修复：把路由判断下沉到 Client Component AppShell，用 usePathname()。
 */
import "./globals.css";
import type { Metadata, Viewport } from "next";
import { Suspense } from "react";
import AppShell from "@/components/AppShell";
import { BrandProvider } from "@/components/BrandProvider";
import { DEFAULT_BRAND } from "@/lib/brand";

export const metadata: Metadata = {
  title: DEFAULT_BRAND.portal.browserTitle,
  description: DEFAULT_BRAND.portal.description,
  icons: {
    icon: "/api/branding/logo",
    apple: "/api/branding/logo",
  },
};

export const viewport: Viewport = {
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#f4f7ff" },
    { media: "(prefers-color-scheme: dark)",  color: "#070c1e" },
  ],
  width: "device-width",
  initialScale: 1,
};

// 避免首次渲染闪白：在 html 上先应用主题
const themeInitSnippet = `
(function(){
  try{
    var k='portal-theme';
    var p = localStorage.getItem(k);
    if(!p){
      p = window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
    }
    document.documentElement.classList.toggle('dark', p==='dark');
  }catch(e){}
})();
`;

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="zh-CN" suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: themeInitSnippet }} />
      </head>
      <body>
        <Suspense fallback={<ShellSkeleton />}>
          <BrandProvider>
            <AppShell>{children}</AppShell>
          </BrandProvider>
        </Suspense>
      </body>
    </html>
  );
}

function ShellSkeleton() {
  return (
    <div className="min-h-screen w-full animate-pulse"
         style={{ background: "var(--bg-page)" }}>
      <div className="flex items-center justify-center h-[60vh] text-[color:var(--text-muted)]">
        加载中…
      </div>
    </div>
  );
}
