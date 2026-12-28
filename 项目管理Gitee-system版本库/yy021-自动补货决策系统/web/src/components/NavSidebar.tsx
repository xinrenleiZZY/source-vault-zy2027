"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState } from "react";
import { useAppInfo } from "@/lib/app-info";
import { useAuth } from "@/lib/auth";
import SidebarAccountArea from "./SidebarAccountArea";

interface NavItem { href: string; label: string; icon: string; permission: string; }

type NavEntry = { type: "link"; href: string; label: string; icon: string; permission: string }
  | { type: "group"; label: string; icon: string; children: NavItem[] };

const navStructure: NavEntry[] = [
  { type: "link", href: "/dashboard", label: "仪表盘", icon: "📊", permission: "page.dashboard" },
  {
    type: "group", label: "补货工作台", icon: "🎯",
    children: [
      { href: "/board", label: "数据大屏", icon: "🖥️", permission: "page.board" },
      { href: "/calculation", label: "计算结果", icon: "📊", permission: "page.calculation" },
      { href: "/inventory", label: "库存健康", icon: "📦", permission: "page.inventory" },
      { href: "/daily-report", label: "采购日报", icon: "📋", permission: "page.daily_report" },
      { href: "/analysis", label: "分析报告", icon: "🔬", permission: "page.analysis" },
      { href: "/plans", label: "方案大厅", icon: "🧩", permission: "page.plan_hall" },
      { href: "/task-hall", label: "任务大厅", icon: "🎯", permission: "page.task_hall" },
    ],
  },
  {
    type: "group", label: "商品管理", icon: "📦",
    children: [
      { href: "/products", label: "产品列表", icon: "📋", permission: "page.products" },
      { href: "/asin-list", label: "ASIN列表", icon: "📑", permission: "page.asin_list" },
      { href: "/product-costs", label: "产品成本管理", icon: "💰", permission: "page.product_costs" },
      { href: "/advance-add", label: "老品提前加订", icon: "📈", permission: "page.advance_add" },
      { href: "/advance-add/manage", label: "提前加订管理", icon: "🚫", permission: "page.advance_add_manage" },
      { href: "/lifecycle", label: "生命周期", icon: "🔄", permission: "page.lifecycle" },
    ],
  },
  {
    type: "group", label: "规则与日历", icon: "📅",
    children: [
      { href: "/festival-calendar", label: "节日日历", icon: "🗓️", permission: "page.festival_calendar" },
      { href: "/time-axis", label: "销售时间轴", icon: "⏳", permission: "page.time_axis" },
      { href: "/category-leadtimes", label: "分类工期", icon: "⏱️", permission: "page.category_leadtimes" },
      { href: "/semantic-classifications", label: "缓存天数语义分类", icon: "🏷️", permission: "page.semantic_classifications" },
      { href: "/category-semantics", label: "二级分类语义分析", icon: "🏮", permission: "page.category_semantics" },
    ],
  },
  {
    type: "group", label: "数据与导出", icon: "📥",
    children: [
      { href: "/sync-data", label: "今日同步数据", icon: "📥", permission: "page.sync_data" },
      { href: "/sync-logs", label: "同步日志", icon: "📜", permission: "page.sync_logs" },
      { href: "/data-source", label: "数据来源核验", icon: "🔍", permission: "page.data_source" },
      { href: "/export-center", label: "导出中心", icon: "📤", permission: "page.export_center" },
    ],
  },
  {
    type: "group", label: "系统管理", icon: "⚙️",
    children: [
      { href: "/operators", label: "运营人员", icon: "👥", permission: "page.operators" },
      { href: "/parameters", label: "参数设置", icon: "🎛️", permission: "page.parameters" },
      { href: "/permissions", label: "权限管理", icon: "🔐", permission: "page.permissions" },
      { href: "/audit", label: "审计日志", icon: "🛡️", permission: "page.audit" },
      { href: "/settings", label: "设置", icon: "⚙️", permission: "page.settings" },
    ],
  },
];

export default function NavSidebar() {
  const pathname = usePathname();
  const [mobileOpen, setMobileOpen] = useState(false);
  const appInfo = useAppInfo();
  const { can } = useAuth();
  const [openGroups, setOpenGroups] = useState<Record<string, boolean>>(() => {
    const groups: Record<string, boolean> = {};
    for (const entry of navStructure) {
      if (entry.type === "group" && entry.children.some((child) => pathname === child.href || pathname.startsWith(`${child.href}/`))) {
        groups[entry.label] = true;
      }
    }
    return groups;
  });

  const toggleGroup = (label: string) => {
    setOpenGroups(p => ({ ...p, [label]: !p[label] }));
  };

  const isActive = (href: string) => {
    if (href === "/advance-add" && pathname.startsWith("/advance-add/manage")) {
      return false;
    }
    return pathname === href || pathname.startsWith(`${href}/`);
  };
  const isGroupActive = (entry: Extract<NavEntry, { type: "group" }>) =>
    entry.children.some((child) => isActive(child.href));

  return (
    <>
      <button onClick={() => setMobileOpen(!mobileOpen)}
        className="app-sidebar-toggle fixed top-3 left-3 z-50 lg:hidden flex items-center justify-center w-9 h-9 rounded-md"
        style={{ backgroundColor: "var(--bg-tertiary)", color: "var(--text-primary)" }}>
        <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
          {mobileOpen ? (
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
          ) : (
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M4 6h16M4 12h16M4 18h16" />
          )}
        </svg>
      </button>
      {mobileOpen && <div className="fixed inset-0 bg-black/50 z-30 lg:hidden" onClick={() => setMobileOpen(false)} />}

      <aside className={`app-sidebar fixed top-0 left-0 z-40 flex h-full w-60 transform flex-col overflow-hidden transition-transform duration-200 ease-in-out ${mobileOpen ? "translate-x-0" : "-translate-x-full"} lg:translate-x-0`}
        style={{ backgroundColor: "var(--bg-secondary)", borderRight: "1px solid var(--border-color)" }}
      >
        <div className="app-sidebar-brand shrink-0 border-b p-5" style={{ borderColor: "var(--border-color)" }}>
          <div className="flex items-center gap-3">
            <div className="app-sidebar-mark flex items-center justify-center text-sm font-bold text-white">A</div>
            <div>
              <h1 className="text-sm font-semibold" style={{ color: "var(--text-primary)" }}>自动补货决策</h1>
              <p className="text-xs" style={{ color: "var(--text-tertiary)" }}>v{appInfo?.version ?? "2.12.09"}</p>
            </div>
          </div>
        </div>

        <nav className="app-sidebar-nav min-h-0 flex-1 overflow-y-auto overscroll-contain pb-6">
          <ul className="app-nav-list">
            {navStructure.map((entry) => {
              if (entry.type === "link") {
                if (!can(entry.permission)) return null;
                const active = isActive(entry.href);
                return (
                  <li key={entry.href}>
                    <Link href={entry.href} onClick={() => setMobileOpen(false)}
                      className={`app-nav-item ${active ? "is-active" : ""}`}
                    >
                      <span className="app-nav-icon">{entry.icon}</span>
                      <span className="app-nav-label">{entry.label}</span>
                    </Link>
                  </li>
                );
              }
              const visibleChildren = entry.children.filter((child) => can(child.permission));
              if (!visibleChildren.length) return null;
              const gActive = isGroupActive(entry);
              const expanded = openGroups[entry.label] || gActive;
              return (
                <li key={entry.label}>
                  <button onClick={() => toggleGroup(entry.label)}
                    className={`app-nav-item ${gActive ? "is-group-active" : ""}`}>
                    <span className="app-nav-icon">{entry.icon}</span>
                    <span className="app-nav-label">{entry.label}</span>
                    <svg className={`app-nav-chevron transition-transform duration-200 ${expanded ? "rotate-90" : ""}`} fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 5l7 7-7 7" />
                    </svg>
                  </button>
                  <div className={`overflow-hidden transition-all duration-200 ${expanded ? "max-h-96 opacity-100 mt-1" : "max-h-0 opacity-0"}`}>
                    <ul className="app-nav-children">
                      {visibleChildren.map(child => {
                        const childActive = isActive(child.href);
                        return (
                          <li key={child.href}>
                            <Link href={child.href} onClick={() => setMobileOpen(false)}
                              className={`app-nav-item app-nav-child ${childActive ? "is-active" : ""}`}>
                              <span className="app-nav-icon">{child.icon}</span>
                              <span className="app-nav-label">{child.label}</span>
                            </Link>
                          </li>
                        );
                      })}
                    </ul>
                  </div>
                </li>
              );
            })}
          </ul>
        </nav>

        <div className="sidebar-account-footer">
          <SidebarAccountArea />
        </div>
      </aside>
    </>
  );
}
