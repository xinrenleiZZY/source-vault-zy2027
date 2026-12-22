"use client";

/**
 * 路由分支外壳（Client Component）：
 *   - 用 usePathname() 拿真实路径（Server Component 的 headers() 拿不到）
 *   - /login、/register、/forgot-password、/logout → LoginShell（全屏身份门禁，无侧边栏，无 AuthGuard）
 *   - 其他                       → AuthGuard + MainShell（侧边栏 + 主内容，AuthGuard 做客户端 token 兜底）
 *
 * 注：NavSidebar 只在 MainShell 内渲染，登录页完全不引入 NavSidebar。
 *     即便 NavSidebar 本身也做了「无 token → return null」的二次防御，
 *     这里从布局层面直接切断渲染链路，更彻底。
 */
import { usePathname } from "next/navigation";
import AuthGuard from "@/components/AuthGuard";
import NavSidebar from "@/components/NavSidebar";
import PortalHeader from "@/components/PortalHeader";
import ThemeToggle from "@/components/ThemeToggle";
import PortalTelemetry from "@/components/PortalTelemetry";
import BrandLogo from "@/components/BrandLogo";
import { PortalAuthProvider } from "@/components/PortalAuthProvider";
import { usePortalAuth } from "@/components/PortalAuthProvider";
import { useBrand } from "@/components/BrandProvider";
import PortalSecurityBanner from "@/components/PortalSecurityBanner";

export default function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();

  // 登录页 / 注册页 / 登出页：单独全屏布局
  //   /logout 也走这个分支：登出过程中 token 已被清掉，若套 MainShell
  //   会闪一下侧边栏（NavSidebar 只在有 me 时才渲染，看起来像掉登录态）。
  const isStandalonePage =
    pathname === "/login" || pathname.startsWith("/login/") ||
    pathname === "/register" || pathname.startsWith("/register/") ||
    pathname === "/forgot-password" || pathname.startsWith("/forgot-password/") ||
    pathname === "/logout" || pathname.startsWith("/logout/");

  // 应用内嵌查看页：/apps/数字 → 全屏无侧边栏
  const isEmbeddedApp = /^\/apps\/\d+$/.test(pathname);
  // 独立智能体问答：/agent → 全屏无侧边栏、无门户页头
  const isAgentPage = pathname === "/agent" || pathname.startsWith("/agent/");

  if (isStandalonePage) {
    return (
      <LoginShell>
        {children}
      </LoginShell>
    );
  }

  if (isEmbeddedApp) {
    return (
      <PortalAuthProvider>
        <AuthGuard>
          <EmbeddedShell>{children}</EmbeddedShell>
        </AuthGuard>
      </PortalAuthProvider>
    );
  }

  if (isAgentPage) {
    return (
      <PortalAuthProvider>
        <AuthGuard>
          <AgentShell>{children}</AgentShell>
        </AuthGuard>
      </PortalAuthProvider>
    );
  }

  // 其他路由：AuthGuard（token 兜底） + MainShell
  return (
    <PortalAuthProvider>
      <AuthGuard>
        <MainShell>{children}</MainShell>
      </AuthGuard>
    </PortalAuthProvider>
  );
}

// ---------------------------------------------------------------------------
// 独立访问页外壳：蓝紫渐变 + 细网格 + 居中内容
// ---------------------------------------------------------------------------
function LoginShell({ children }: { children: React.ReactNode }) {
  const brand = useBrand();
  return (
    <div className="portal-auth-page">
      <div aria-hidden className="portal-auth-grid" />
      <div aria-hidden className="portal-auth-scan" />
      <div aria-hidden className="portal-auth-vignette" />

      <header className="portal-auth-header">
        <div className="portal-auth-brand">
          <BrandLogo className="portal-auth-brand-mark" />
          <span className="portal-auth-brand-copy">
            <strong>{brand.portal.shellName}</strong>
            <small>{brand.portal.englishName}</small>
          </span>
        </div>
        <div className="portal-auth-secure">
          <i />
          SECURE CHANNEL
        </div>
      </header>

      <div className="portal-auth-center">
        {children}
      </div>

      <footer className="portal-auth-footer">
        <span><i /> SYSTEM ONLINE / INTERNAL ACCESS</span>
        <span>{brand.portal.buildLabel}</span>
      </footer>

      <span aria-hidden className="portal-auth-corner is-top-left" />
      <span aria-hidden className="portal-auth-corner is-top-right" />
      <span aria-hidden className="portal-auth-corner is-bottom-left" />
      <span aria-hidden className="portal-auth-corner is-bottom-right" />
    </div>
  );
}

// ---------------------------------------------------------------------------
// 应用内嵌外壳：全屏无侧边栏，用于 iframe 承载第三方应用
// ---------------------------------------------------------------------------
function EmbeddedShell({ children }: { children: React.ReactNode }) {
  return (
    <div className="min-h-screen w-full" style={{ background: "var(--bg-page)" }}>
      {children}
      <div className="fixed z-50 top-4 right-4">
        <ThemeToggle />
      </div>
    </div>
  );
}

function AgentShell({ children }: { children: React.ReactNode }) {
  return (
    <div className="min-h-screen w-full overflow-hidden" style={{ background: "#101114" }}>
      {children}
    </div>
  );
}

// ---------------------------------------------------------------------------
// 主外壳：左侧固定侧边栏 + 右侧主内容
// ---------------------------------------------------------------------------
function MainShell({ children }: { children: React.ReactNode }) {
  const { me } = usePortalAuth();
  const passwordChangeOnly = Boolean(me?.must_change_password);
  return (
    <div className="min-h-screen w-full flex">
      <PortalTelemetry />
      {passwordChangeOnly ? null : <NavSidebar />}
      <main
        className={`flex-1 min-w-0 transition-all ${
          passwordChangeOnly ? "" : "ml-[236px]"
        }`}
        style={{ minHeight: "100vh" }}
      >
        <PortalHeader />
        <PortalSecurityBanner />
        <div className="p-6 lg:p-8 max-w-[1600px] mx-auto">{children}</div>
      </main>
    </div>
  );
}
