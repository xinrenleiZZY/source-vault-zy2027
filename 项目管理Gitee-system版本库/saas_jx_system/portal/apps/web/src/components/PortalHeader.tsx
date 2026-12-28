"use client";

import {
  Building2,
  Check,
  ChevronsUpDown,
  FileText,
  HelpCircle,
  Home,
  LogOut,
  RefreshCw,
  Settings,
  Loader2,
  UserRound,
} from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";

import NotificationCenter from "@/components/NotificationCenter";
import ThemeToggle from "@/components/ThemeToggle";
import { useBrand } from "@/components/BrandProvider";
import { api } from "@/lib/api";
import { clearCachedMe, setToken } from "@/lib/auth";
import { performLogout } from "@/lib/logout";
import { usePortalAuth } from "@/components/PortalAuthProvider";

const ROLE_LABELS: Record<string, string> = {
  admin: "管理员",
  gm: "管理员",
  employee: "普通员工",
  position_manager: "岗位负责人",
  department_manager: "部门主管",
  user: "普通员工",
};

export default function PortalHeader() {
  const brand = useBrand();
  const router = useRouter();
  const menuRef = useRef<HTMLDivElement>(null);
  const { me, tenants } = usePortalAuth();
  const [menuOpen, setMenuOpen] = useState(false);
  const [tenantOpen, setTenantOpen] = useState(false);
  const [switchingTenant, setSwitchingTenant] = useState<number | null>(null);

  useEffect(() => {
    if (!menuOpen) return;
    const close = (event: PointerEvent) => {
      if (!menuRef.current?.contains(event.target as Node)) setMenuOpen(false);
    };
    window.addEventListener("pointerdown", close);
    return () => window.removeEventListener("pointerdown", close);
  }, [menuOpen]);

  useEffect(() => {
    if (!menuOpen) setTenantOpen(false);
  }, [menuOpen]);

  const roles = me?.roles || [];
  const roleText =
    roles.map((role) => ROLE_LABELS[role] || role).join(" · ") || "门户用户";
  const displayName = me?.display_name || me?.username || "账户";
  const initial = Array.from(displayName)[0]?.toUpperCase() || "?";

  const logout = () => {
    setMenuOpen(false);
    void performLogout().finally(() => router.replace("/login"));
  };

  const switchTenant = async (tenantId: number) => {
    if (tenantId === me?.tenant_id || switchingTenant !== null) return;
    setSwitchingTenant(tenantId);
    try {
      const result = await api.post<{
        access_token: string;
        expires_in: number;
        tenant_id: number;
      }>("/api/v1/iam/auth/switch-tenant", { tenant_id: tenantId });
      setToken(result.access_token, result.expires_in);
      clearCachedMe();
      window.location.reload();
    } catch {
      // Keep the current tenant context when switching fails.
    } finally {
      setSwitchingTenant(null);
    }
  };

  const currentTenant = tenants.find((item) => item.is_current);

  return (
    <header className="portal-topbar">
      <div className="portal-topbar-title">
        <span>{brand.portal.productName}</span>
        <small>统一入口 · 安全访问</small>
      </div>

      <div className="portal-topbar-actions">
        <NotificationCenter />
        <button
          type="button"
          className="portal-header-icon"
          title="刷新当前页面"
          aria-label="刷新当前页面"
          onClick={() => window.location.reload()}
        >
          <RefreshCw className="w-[18px] h-[18px]" />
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
            {me?.avatar_url ? (
              <img src={me.avatar_url} alt="" className="portal-account-avatar" />
            ) : (
              <span className="portal-account-avatar is-fallback">
                {me ? initial : <UserRound className="w-4 h-4" />}
              </span>
            )}
            <span className="portal-account-copy">
              <strong>{displayName}</strong>
              <small>
                <i />
                {roleText}
              </small>
            </span>
          </button>

          {roles.includes("admin") ? (
            <span className="portal-admin-tag">ADMIN</span>
          ) : null}

          {menuOpen ? (
            <div className="portal-account-menu" role="menu">
              <div className="portal-account-menu-label">已通过企业门户登录</div>
              <div className="px-3 pb-2 text-xs" style={{ color: "var(--text-muted)" }}>
                当前租户：{currentTenant?.tenant_name || me?.tenant_code || "—"}
                {me?.membership_type ? ` · ${membershipLabel(me.membership_type)}` : ""}
              </div>
              {tenants.length > 1 ? (
                <>
                  <button
                    type="button"
                    role="menuitem"
                    onClick={() => setTenantOpen((value) => !value)}
                  >
                    <Building2 className="w-[18px] h-[18px]" />
                    切换租户
                    <ChevronsUpDown className="w-4 h-4 ml-auto opacity-60" />
                  </button>
                  {tenantOpen ? (
                    <div className="px-3 py-2 space-y-1">
                      {tenants.map((tenant) => (
                        <button
                          key={tenant.tenant_id}
                          type="button"
                          className="w-full flex items-center gap-2 rounded-md px-2 py-2 text-sm text-left hover:bg-black/5 dark:hover:bg-white/10"
                          disabled={tenant.is_current || switchingTenant !== null}
                          onClick={() => void switchTenant(tenant.tenant_id)}
                        >
                          <Building2 className="w-4 h-4" />
                          <span className="flex-1">
                            {tenant.tenant_name || tenant.tenant_code}
                            <small className="block opacity-60">
                              {membershipLabel(tenant.membership_type)}
                            </small>
                          </span>
                          {switchingTenant === tenant.tenant_id ? (
                            <Loader2 className="w-4 h-4 animate-spin" />
                          ) : tenant.is_current ? (
                            <Check className="w-4 h-4" />
                          ) : null}
                        </button>
                      ))}
                    </div>
                  ) : null}
                </>
              ) : null}
              <div className="portal-account-menu-divider" />
              <button
                type="button"
                role="menuitem"
                onClick={() => {
                  setMenuOpen(false);
                  router.push("/dashboard/home");
                }}
              >
                <Home className="w-[18px] h-[18px]" />
                首页
              </button>
              <button
                type="button"
                role="menuitem"
                onClick={() => {
                  setMenuOpen(false);
                  router.push("/system/settings");
                }}
              >
                <Settings className="w-[18px] h-[18px]" />
                个人设置
              </button>
              <div className="portal-account-menu-divider" />
              <button
                type="button"
                role="menuitem"
                onClick={() => {
                  setMenuOpen(false);
                  router.push("/developer");
                }}
              >
                <HelpCircle className="w-[18px] h-[18px]" />
                帮助
              </button>
              <button
                type="button"
                role="menuitem"
                onClick={() => {
                  setMenuOpen(false);
                  window.open("/system/api-docs", "_blank", "noopener,noreferrer");
                }}
              >
                <FileText className="w-[18px] h-[18px]" />
                API 文档
              </button>
              <div className="portal-account-menu-divider" />
              <button
                type="button"
                role="menuitem"
                className="is-logout"
                onClick={logout}
              >
                <LogOut className="w-[18px] h-[18px]" />
                退出登录
              </button>
            </div>
          ) : null}
        </div>
      </div>
    </header>
  );
}

function membershipLabel(value: string): string {
  const labels: Record<string, string> = {
    guest: "访客",
    employee: "员工",
    supplier: "供应商",
    service: "系统账号",
  };
  return labels[value] || value;
}
