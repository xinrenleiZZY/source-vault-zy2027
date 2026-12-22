"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useRef, useState } from "react";

import { Icon } from "@/components/Icons";
import ThemeToggle from "@/components/ThemeToggle";
import {
  ALL_PAGE_ROUTES,
  canAccessPath,
} from "@/lib/permissions";
import type { SessionUser } from "@/lib/portal-sso";

const PAGE_NAMES: Array<[string, string]> = [
  ["/dashboard/search", "搜索中心"],
  ["/dashboard", "仪表盘"],
  ["/functions", "应用中心"],
  ["/procurement", "采购管理"],
  ["/monitor", "采购群监控"],
  ["/product", "产品业务"],
  ["/purchase", "采购进度"],
  ["/development", "开发部"],
  ["/operations", "运营业务"],
  ["/newbie-track", "新人带教"],
  ["/logs", "运行日志"],
  ["/settings/modules", "应用运行状态"],
  ["/settings", "系统设置"],
  ["/developer", "系统信息"],
  ["/forbidden", "访问受限"],
];

export default function PortalHeader({
  user,
  onOpenMobile,
}: {
  user: SessionUser | null;
  onOpenMobile: () => void;
}) {
  const pathname = usePathname();
  const menuRef = useRef<HTMLDivElement>(null);
  const [menuOpen, setMenuOpen] = useState(false);

  useEffect(() => {
    if (!menuOpen) return;
    const close = (event: PointerEvent) => {
      if (!menuRef.current?.contains(event.target as Node)) setMenuOpen(false);
    };
    window.addEventListener("pointerdown", close);
    return () => window.removeEventListener("pointerdown", close);
  }, [menuOpen]);

  const displayName = user?.displayName || user?.username || "门户用户";
  const initial = Array.from(displayName)[0]?.toUpperCase() || "?";
  const roleText = (user?.roles || [])
    .map(roleLabel)
    .join(" · ") || "门户用户";
  const pageName =
    PAGE_NAMES.find(
      ([path]) => pathname === path || pathname.startsWith(`${path}/`),
    )?.[1] || "HZX 管理中心";
  const firstPage =
    ALL_PAGE_ROUTES.find((path) =>
      canAccessPath(path, user?.permissions || []),
    ) || "/forbidden";
  const canOpenDeveloper = canAccessPath(
    "/developer",
    user?.permissions || [],
  );

  async function logoutLocal() {
    setMenuOpen(false);
    try {
      await fetch("/api/auth/logout", { method: "POST" });
    } finally {
      window.location.replace("/login");
    }
  }

  return (
    <header className="portal-topbar">
      <div className="portal-topbar-title">
        <button
          type="button"
          className="portal-header-icon portal-mobile-menu"
          onClick={onOpenMobile}
          aria-label="打开导航"
        >
          <Icon name="menu" className="h-5 w-5" />
        </button>
        <span>{pageName}</span>
        <small>统一入口 · 安全访问</small>
      </div>

      <div className="portal-topbar-actions">
        <button
          type="button"
          className="portal-header-icon"
          title="刷新当前页面"
          aria-label="刷新当前页面"
          onClick={() => window.location.reload()}
        >
          <Icon name="refresh" />
        </button>
        <ThemeToggle />

        <div className="portal-account" ref={menuRef}>
          <button
            type="button"
            className="portal-account-trigger"
            aria-expanded={menuOpen}
            aria-haspopup="menu"
            onClick={() => setMenuOpen((value) => !value)}
          >
            {user?.avatarUrl ? (
              <img
                src={user.avatarUrl}
                alt=""
                className="portal-account-avatar"
              />
            ) : (
              <span className="portal-account-avatar is-fallback">{initial}</span>
            )}
            <span className="portal-account-copy">
              <strong>{displayName}</strong>
              <small>
                <i />
                {roleText}
              </small>
            </span>
            <Icon name="chevron" className="portal-account-chevron h-4 w-4" />
          </button>

          {menuOpen ? (
            <div className="portal-account-menu" role="menu">
              <div className="portal-account-menu-head">
                <span>已通过企业门户登录</span>
                <b>{displayName}</b>
                <small>
                  {user?.tenantCode ? `当前租户：${user.tenantCode} · ` : ""}
                  已授权 {user?.permissions.length || 0} 个页面
                </small>
              </div>
              <div className="portal-account-menu-divider" />
              <Link href={firstPage} onClick={() => setMenuOpen(false)}>
                <Icon name="dashboard" />
                <span>回到首页</span>
              </Link>
              {canOpenDeveloper ? (
                <Link href="/developer" onClick={() => setMenuOpen(false)}>
                  <Icon name="info" />
                  <span>系统信息</span>
                </Link>
              ) : null}
              <button type="button" onClick={() => void logoutLocal()}>
                <Icon name="logout" />
                <span>退出本系统</span>
              </button>
              <div className="portal-account-menu-divider" />
              <Link href="/logout/portal" className="is-logout">
                <Icon name="external" />
                <span>退出企业门户</span>
              </Link>
            </div>
          ) : null}
        </div>
      </div>
    </header>
  );
}

function roleLabel(role: string): string {
  const labels: Record<string, string> = {
    admin: "管理员",
    gm: "管理员",
    employee: "普通员工",
    user: "普通员工",
    guest: "访客",
  };
  return labels[role] || role;
}
