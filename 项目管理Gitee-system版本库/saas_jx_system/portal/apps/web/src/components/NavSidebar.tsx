"use client";

/**
 * 动态侧边栏导航：
 *   - Logo / 版本
 *   - 仪表盘 / 设置 / 登出
 *   - 外部应用列表（window.open）
 *   - 管理员菜单：用户/角色/应用管理
 *
 *   数据来源：
 *     - /api/auth/me → 判断 admin 角色
 *     - /api/apps → 可访问的应用列表
 */
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useMemo, useState } from "react";
import {
  LayoutDashboard,
  Users,
  Shield,
  ShieldAlert,
  Blocks,
  Settings,
  LogOut,
  ExternalLink,
  ChevronRight,
  Loader2,
  Monitor,
  Search,
  FileClock,
  BadgeCheck,
  Megaphone,
  Building2,
  Network,
  Code2,
  Sparkles,
  ContactRound,
  Home,
  Inbox,
  Share2,
  CheckCircle2,
  Send,
  ListChecks,
} from "lucide-react";

import BrandLogo from "@/components/BrandLogo";
import { useBrand } from "@/components/BrandProvider";
import { hasPermission } from "@/lib/auth";
import { performLogout } from "@/lib/logout";
import { usePortalAuth } from "@/components/PortalAuthProvider";
import type { AppInfo } from "@/lib/types";

interface NavItem {
  label: string;
  icon: React.ReactNode;
  id?: string;
  href?: string;
  externalUrl?: string;
  children?: NavItem[];
}

export default function NavSidebar() {
  const brand = useBrand();
  const pathname = usePathname();
  const router = useRouter();
  const { me, apps } = usePortalAuth();

  const [currentSearch, setCurrentSearch] = useState("");
  const [expandedGroups, setExpandedGroups] = useState<Set<string>>(
    () => new Set()
  );

  useEffect(() => {
    const syncSearch = () => setCurrentSearch(window.location.search);
    syncSearch();
    window.addEventListener("popstate", syncSearch);
    window.addEventListener("portal:navigation", syncSearch);
    return () => {
      window.removeEventListener("popstate", syncSearch);
      window.removeEventListener("portal:navigation", syncSearch);
    };
  }, [pathname]);

  const permissions = me?.permissions || [];
  const canAudit = hasPermission(me?.permissions, "iam:audit:read");
  const canApproval = hasPermission(
    me?.permissions,
    "portal:approval:read"
  );
  const canConfigureApproval = Boolean(me?.roles?.includes("admin"));
  const canSendAnnouncement = hasPermission(
    me?.permissions,
    "portal:notification:send"
  );

  // 角色中文名映射
  const roleLabel = (name: string): string => {
    const map: Record<string, string> = {
      admin: "系统管理员",
      gm: "管理员",
      employee: "普通员工",
      position_manager: "岗位负责人",
      department_manager: "部门主管",
      user: "普通员工",
    };
    return map[name] ?? name;
  };

  // 分类导航
  const navigation = useMemo(() => {
    const appMap = new Map(
      apps.filter((app) => app.app_code).map((app) => [app.app_code, app])
    );
    const top: NavItem[] = [];
    const dashboard: NavItem[] = [
      {
        label: "工作台首页",
        icon: <Home className="w-4 h-4" />,
        href: "/dashboard/home",
      },
    ];
    if (hasPermission(permissions, "portal:analytics:read")) {
      dashboard.push({
        label: "可视化大屏",
        icon: <LayoutDashboard className="w-4 h-4" />,
        href: "/dashboard/screen",
      });
    }

    const appCenter: NavItem[] = [];
    if (hasPermission(permissions, "portal:search:read")) {
      appCenter.push({ label: "小汇搜索", icon: <Search className="w-4 h-4" />, href: "/app-center/search" });
    }
    if (hasPermission(permissions, "portal:app:read")) {
      appCenter.push({ label: "应用列表", icon: <Blocks className="w-4 h-4" />, href: "/app-center/apps" });
    }
    if (hasPermission(permissions, "portal:vm:read")) {
      appCenter.push({ label: "虚拟机列表", icon: <Monitor className="w-4 h-4" />, href: "/app-center/vms" });
    }
    if (hasPermission(permissions, "portal:app:manage")) {
      appCenter.push({
        label: "应用管理",
        icon: <Blocks className="w-4 h-4" />,
        href: "/app-center/manage-apps",
      });
    }
    if (hasPermission(permissions, "portal:vm:manage")) {
      appCenter.push({
        label: "虚拟机管理",
        icon: <Monitor className="w-4 h-4" />,
        href: "/app-center/manage-vms",
      });
    }
    if (
      hasPermission(permissions, "portal:app:share") ||
      hasPermission(permissions, "portal:app:grant") ||
      hasPermission(permissions, "portal:vm:share") ||
      hasPermission(permissions, "portal:vm:grant")
    ) {
      appCenter.push({
        label: "共享管理",
        icon: <Share2 className="w-4 h-4" />,
        href: "/app-center/resource-shares",
      });
    }

    const organization: NavItem[] = [];
    if (hasPermission(permissions, "portal:group-profile:read")) {
      organization.push({
        label: "集团信息",
        icon: <Building2 className="w-4 h-4" />,
        href: "/organization/group",
      });
    }
    if (hasPermission(permissions, "iam:org:read")) {
      organization.push({
        label: "组织架构",
        icon: <Network className="w-4 h-4" />,
        href: "/organization/structure",
      });
    }
    if (hasPermission(permissions, "iam:org:join:read")) {
      organization.push({
        label: "加入组织",
        icon: <Building2 className="w-4 h-4" />,
        href: "/organization/join",
      });
    }
    if (hasPermission(permissions, "iam:tenant:join:read")) {
      organization.push({
        label: "租户列表",
        icon: <Building2 className="w-4 h-4" />,
        href: "/organization/my-tenants",
      });
    }
    if (hasPermission(permissions, "iam:tenant:read")) {
      organization.push({
        label: "租户管理",
        icon: <Building2 className="w-4 h-4" />,
        href: "/organization/tenants",
      });
    }
    if (hasPermission(permissions, "iam:employee:read")) {
      organization.push({
        label: "员工列表",
        icon: <ContactRound className="w-4 h-4" />,
        href: "/organization/employees",
      });
    }

    const access: NavItem[] = [];
    if (hasPermission(permissions, "iam:user:read")) {
      access.push({
        label: "用户管理",
        icon: <Users className="w-4 h-4" />,
        href: "/permissions/users",
      });
    }
    if (hasPermission(permissions, "iam:role:read")) {
      access.push({
        label: "角色管理",
        icon: <Shield className="w-4 h-4" />,
        href: "/permissions/roles",
      });
    }
    if (hasPermission(permissions, "iam:security:read")) {
      access.push({
        label: "安全策略",
        icon: <Shield className="w-4 h-4" />,
        href: "/permissions/security-policy",
      });
    }
    if (hasPermission(permissions, "iam:security:event:view")) {
      access.push({
        label: "安全事件中心",
        icon: <ShieldAlert className="w-4 h-4" />,
        href: "/permissions/security-events",
      });
    }
    if (
      hasPermission(
        permissions,
        "iam:permission-import-exemption:read"
      )
    ) {
      access.push({
        label: "免审授权",
        icon: <Shield className="w-4 h-4" />,
        href: "/permissions/import-exemptions",
      });
    }

    const approval: NavItem[] = [];
    if (canApproval) {
      approval.push(
        {
          label: "待我审批",
          icon: <Inbox className="w-4 h-4" />,
          href: "/approval/pending",
        },
        {
          label: "我发起的",
          icon: <Send className="w-4 h-4" />,
          href: "/approval/initiated",
        },
        {
          label: "已办事项",
          icon: <CheckCircle2 className="w-4 h-4" />,
          href: "/approval/completed",
        },
        {
          label: "抄送我的",
          icon: <FileClock className="w-4 h-4" />,
          href: "/approval/cc",
        }
      );
      if (canConfigureApproval) {
        approval.push({
          label: "流程配置",
          icon: <ListChecks className="w-4 h-4" />,
          href: "/approval/config",
        });
      }
    }

    const system: NavItem[] = [];
    if (canSendAnnouncement) {
      system.push({
        label: "通知公告",
        icon: <Megaphone className="w-4 h-4" />,
        href: "/system/announcements",
      });
    }
    if (canAudit) {
      system.push({
        label: "审计日志",
        icon: <FileClock className="w-4 h-4" />,
        href: "/system/audit",
      });
    }
    if (hasPermission(permissions, "portal:api-docs:read")) {
      system.push({
        label: "API 文档",
        icon: <Code2 className="w-4 h-4" />,
        href: "/system/api-docs",
      });
    }
    system.push({
      label: "个人设置",
      icon: <Settings className="w-4 h-4" />,
      href: "/system/settings",
    });

    const skillApp = appMap.get("hzx_skill");
    const skillCenterItems: NavItem[] = [];
    if (hasPermission(permissions, "hzx_skill:overview:read")) {
      skillCenterItems.push({
        label: "仪表盘",
        icon: <LayoutDashboard className="w-3.5 h-3.5" />,
        href: "/app-center/skill-center/dashboard",
      });
    }
    if (
      hasPermission(permissions, "hzx_skill:run_history:read") ||
      hasPermission(permissions, "hzx_skill:change_history:read")
    ) {
      skillCenterItems.push({
        label: "日志",
        icon: <FileClock className="w-3.5 h-3.5" />,
        href: "/app-center/skill-center/logs",
      });
    }
    if (hasPermission(permissions, "hzx_skill:skill:read")) {
      skillCenterItems.push({
        label: "功能列表",
        icon: <Blocks className="w-3.5 h-3.5" />,
        href: "/app-center/skill-center/features",
      });
    }
    if (hasPermission(permissions, "hzx_skill:skill:execute")) {
      skillCenterItems.push({
        label: "快捷启动",
        icon: <Monitor className="w-3.5 h-3.5" />,
        href: "/app-center/skill-center/launch",
      });
    }
    if (skillApp?.url) {
      skillCenterItems.push({
        label: "前往主页",
        icon: <Home className="w-3.5 h-3.5" />,
        externalUrl: skillApp.url,
      });
    }

    const sections: NavItem[] = [];
    sections.push({
      id: "dashboard",
      label: "仪表盘",
      icon: <LayoutDashboard className="w-[18px] h-[18px]" />,
      children: dashboard,
    });
    if (skillCenterItems.length) {
      appCenter.push({
        id: "skill-center",
        label: "Skill 管理中心",
        icon: <Sparkles className="w-4 h-4" />,
        children: skillCenterItems,
      });
    }
    const appCenterOrder = [
      "小汇搜索",
      "应用列表",
      "Skill 管理中心",
      "虚拟机列表",
      "应用管理",
      "虚拟机管理",
      "共享管理",
    ];
    appCenter.sort(
      (left, right) =>
        appCenterOrder.indexOf(left.label) - appCenterOrder.indexOf(right.label)
    );
    if (appCenter.length) {
      sections.push({ id: "app-center", label: "应用中心", icon: <Blocks className="w-[18px] h-[18px]" />, children: appCenter });
    }
    if (organization.length) {
      sections.push({ id: "organization", label: "组织管理", icon: <Building2 className="w-[18px] h-[18px]" />, children: organization });
    }
    if (approval.length) {
      sections.push({
        id: "approval-center",
        label: "审批中心",
        icon: <Inbox className="w-[18px] h-[18px]" />,
        children: approval,
      });
    }
    if (access.length) {
      sections.push({ id: "permissions", label: "权限管理", icon: <Shield className="w-[18px] h-[18px]" />, children: access });
    }
    if (system.length) {
      sections.push({ id: "system", label: "系统管理", icon: <Settings className="w-[18px] h-[18px]" />, children: system });
    }
    return { top, sections };
  }, [
    apps,
    permissions,
    canAudit,
    canApproval,
    canConfigureApproval,
    canSendAnnouncement,
  ]);

  const isActive = (href: string) => {
    const [targetPath, targetQuery] = href.split("?");
    if (pathname !== targetPath && !pathname.startsWith(targetPath + "/")) {
      return false;
    }
    if (!targetQuery) return pathname === targetPath;
    const expected = new URLSearchParams(targetQuery);
    const current = new URLSearchParams(currentSearch);
    return Array.from(expected.entries()).every(
      ([key, value]) => current.get(key) === value
    );
  };

  useEffect(() => {
    const activeGroups = activeGroupIds(navigation.sections, pathname);
    if (activeGroups.length) {
      // Accordion navigation: the active path owns the open branch and
      // automatically collapses every unrelated top-level group.
      setExpandedGroups(new Set(activeGroups));
    }
  }, [navigation.sections, pathname]);

  const toggleGroup = (id: string, depth: number) => {
    setExpandedGroups((current) => {
      if (depth === 0) {
        // Top-level sections are mutually exclusive. Clicking the open
        // section again closes the entire accordion branch.
        return current.has(id) ? new Set<string>() : new Set<string>([id]);
      }
      const next = new Set(current);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  const logout = () => {
    // 与 /logout 页面共用同一份登出逻辑：清后端 cookie（尽力）→ 清本地 token → 回登录页
    void performLogout().finally(() => router.replace("/login"));
  };

  // === 第二道防御 ===：
  //   SSR 与客户端首次渲染都走这个 early return（因为两边 me 初始都是 null），
  //   hydration 后 useEffect 会 fetch /api/auth/me 填充 me，有数据才渲染侧边栏。
  //   这样两边首屏 DOM 完全一致 → 无 hydration mismatch。
  //   不要在 render 阶段调 getToken()：SSR 读不到 document.cookie，
  //   已登录客户端读得到 → 两边分支不同直接炸 hydration。
  if (!me) {
    return null;
  }

  return (
    <aside
      className="portal-compact-sidebar fixed left-0 top-0 h-screen w-[236px] text-[color:var(--text-on-dark)] z-40 flex flex-col shadow-2xl"
      style={{ background: "var(--bg-sidebar)" }}
    >
      {/* 顶部 Logo 区 */}
      <div className="portal-sidebar-brand-block">
        <div className="portal-sidebar-brand">
          <BrandLogo className="portal-brand-avatar shrink-0" />
          <div>
            <div className="portal-sidebar-brand-title">
              {brand.portal.displayName}
            </div>
            <div className="portal-sidebar-brand-subtitle">{brand.portal.editionLabel}</div>
          </div>
        </div>

        {/* 用户信息 */}
        <div className="portal-sidebar-user">
          {me ? (
            <div className="flex items-center gap-2 min-w-0">
              {me.avatar_url ? (
                <img
                  src={me.avatar_url}
                  alt="头像"
                  className="w-8 h-8 rounded-full object-cover shrink-0"
                  style={{ boxShadow: "0 0 0 2px rgba(255,255,255,0.2)" }}
                />
              ) : (
                <div
                  className="w-8 h-8 rounded-full flex items-center justify-center shrink-0"
                  style={{
                    background: "var(--accent-gradient)",
                    color: "#fff",
                    fontWeight: 700,
                    fontSize: 13,
                  }}
                >
                  {((me.display_name || me.username) ?? "?").slice(0, 1).toUpperCase()}
                </div>
              )}
              <div className="min-w-0">
                <div className="text-sm font-medium truncate">
                  {me.display_name || me.username}
                </div>
                <div className="text-[11px] opacity-60 truncate">
                  {(me.roles || []).map(roleLabel).join(" · ")}
                </div>
              </div>
            </div>
          ) : (
            <div className="flex items-center gap-2 text-sm opacity-60">
              <Loader2 className="w-4 h-4 animate-spin" /> 加载账户信息…
            </div>
          )}
        </div>
      </div>

      {/* 滚动区 */}
      <nav className="portal-sidebar-nav flex-1 overflow-y-auto">
        {/* 分类导航 */}
        <ul className="portal-nav-list">
          {navigation.top.map((item) => (
            <li key={item.href || item.label}>
              <InternalNavLink
                icon={item.icon}
                label={item.label}
                href={item.href!}
                active={!!item.href && isActive(item.href)}
              />
            </li>
          ))}
          {navigation.sections.map((section) => (
            <NavTreeItem
              key={section.id || section.label}
              item={section}
              depth={0}
              pathname={pathname}
              expandedGroups={expandedGroups}
              onToggle={toggleGroup}
            />
          ))}
        </ul>
      </nav>

      {/* 底部：登出 */}
      <div className="portal-sidebar-footer">
        <button
          type="button"
          onClick={logout}
          className="portal-nav-item w-full flex items-center gap-2 rounded-lg text-sm transition-colors"
        >
          <LogOut className="w-4 h-4" />
          <span className="flex-1 text-left">登出</span>
        </button>
        <Link
          href="/developer"
          className="portal-sidebar-credit"
        >
          {brand.portal.developerCredit}
        </Link>
        <div className="portal-sidebar-copyright">
          {brand.portal.copyright}
        </div>
      </div>
    </aside>
  );
}

// ---------------------------------------------------------------------------
// 分类导航：递归渲染多级菜单
// ---------------------------------------------------------------------------
function hasActiveNavItem(item: NavItem, pathname: string): boolean {
  if (item.href && (pathname === item.href || pathname.startsWith(item.href + "/"))) {
    return true;
  }
  return Boolean(item.children?.some((child) => hasActiveNavItem(child, pathname)));
}

function activeGroupIds(items: NavItem[], pathname: string): string[] {
  const ids: string[] = [];
  for (const item of items) {
    if (!hasActiveNavItem(item, pathname)) continue;
    if (item.id && item.children?.length) ids.push(item.id);
    if (item.children?.length) {
      ids.push(...activeGroupIds(item.children, pathname));
    }
  }
  return ids;
}

function NavTreeItem({
  item,
  depth,
  pathname,
  expandedGroups,
  onToggle,
}: {
  item: NavItem;
  depth: number;
  pathname: string;
  expandedGroups: Set<string>;
  onToggle: (id: string, depth: number) => void;
}) {
  const active = hasActiveNavItem(item, pathname);

  if (item.children?.length) {
    const isOpen = Boolean(item.id && expandedGroups.has(item.id));
    return (
      <li>
        <button
          type="button"
          aria-expanded={isOpen}
          onClick={() => item.id && onToggle(item.id, depth)}
          className={[
            "portal-nav-group w-full flex items-center gap-2 rounded-lg text-sm transition-all",
            active
              ? "is-active text-white"
              : "text-white/75 hover:text-white hover:bg-white/10",
          ].join(" ")}
          style={{ paddingRight: 10, paddingLeft: 12 + depth * 15 }}
        >
          {item.icon}
          <span className="flex-1 text-left">{item.label}</span>
          <ChevronRight
            className={`w-3.5 h-3.5 opacity-70 transition-transform ${isOpen ? "rotate-90" : ""}`}
          />
        </button>
        {isOpen ? (
          <ul
            className="portal-nav-children"
            style={{ marginLeft: 19 + depth * 15 }}
          >
            {item.children.map((child) => (
              <NavTreeItem
                key={child.id || child.href || child.externalUrl || child.label}
                item={child}
                depth={depth + 1}
                pathname={pathname}
                expandedGroups={expandedGroups}
                onToggle={onToggle}
              />
            ))}
          </ul>
        ) : null}
      </li>
    );
  }

  return (
    <li>
      {item.href ? (
        <InternalNavLink
          icon={item.icon}
          label={item.label}
          href={item.href}
          active={active}
          depth={depth}
        />
      ) : item.externalUrl ? (
        <ExternalNavLink
          icon={item.icon}
          label={item.label}
          url={item.externalUrl}
          depth={depth}
        />
      ) : null}
    </li>
  );
}

function InternalNavLink({
  icon,
  label,
  href,
  active,
  depth = 0,
}: {
  icon: React.ReactNode;
  label: string;
  href: string;
  active: boolean;
  depth?: number;
}) {
  return (
    <Link
      href={href}
      onClick={() => {
        window.setTimeout(() => {
          window.dispatchEvent(new Event("portal:navigation"));
        }, 0);
      }}
      className={[
        "portal-nav-item flex items-center gap-2 rounded-lg text-sm transition-all",
        active
          ? "is-active text-white"
          : "text-white/75 hover:text-white hover:bg-white/10",
      ].join(" ")}
      style={{
        paddingRight: 10,
        paddingLeft: 12 + depth * 15,
      }}
    >
      {icon}
      <span className="flex-1">{label}</span>
      {active && <ChevronRight className="w-3.5 h-3.5 opacity-80" />}
    </Link>
  );
}

// ---------------------------------------------------------------------------
// 外部管理端链接
// ---------------------------------------------------------------------------
function ExternalNavLink({
  icon,
  label,
  url,
  depth = 0,
}: {
  icon: React.ReactNode;
  label: string;
  url: string;
  depth?: number;
}) {
  const go = () => window.open(url, "_blank", "noopener,noreferrer");
  return (
    <button
      type="button"
      onClick={go}
      className="portal-nav-item w-full flex items-center gap-2 rounded-lg text-sm text-white/75 hover:text-white hover:bg-white/10 transition-colors"
      title={`打开 ${label}（${url}）`}
      style={{ paddingRight: 10, paddingLeft: 12 + depth * 15 }}
    >
      {icon}
      <span className="flex-1 min-w-0 text-left truncate">{label}</span>
      <ExternalLink className="w-3 h-3 opacity-45" />
    </button>
  );
}
