"use client";

import Link from "next/link";
import { usePathname, useSearchParams } from "next/navigation";
import { useEffect, useMemo, useState } from "react";

import { Icon, type IconName } from "@/components/Icons";
import type { ModulesResponse } from "@/lib/module-api";
import { canAccessPath, hasPermission } from "@/lib/permissions";

interface NavLink {
  type: "link";
  key: string;
  href: string;
  label: string;
  icon: string;
  quiet?: boolean;
}

interface NavGroup {
  type: "group";
  key: string;
  label: string;
  icon: string;
  children: NavNode[];
  permission?: string;
  keepEmpty?: boolean;
}

type NavNode = NavLink | NavGroup;

interface ActiveNavigation {
  linkKey: string | null;
  ancestors: Set<string>;
}

const DEPARTMENT_ICONS: Record<string, string> = {
  采购部: "building",
  产品部: "functions",
  开发部: "logs",
  运营部: "dashboard",
  人事部: "user",
};
const TOP_LEVEL_GROUP_KEYS = new Set([
  "workbench",
  "functions",
  "operations",
  "system",
]);

const BASE_NAV: NavNode[] = [
  {
    type: "group",
    key: "workbench",
    label: "工作台",
    icon: "dashboard",
    children: [
      {
        type: "link",
        key: "dashboard",
        href: "/dashboard",
        label: "仪表盘",
        icon: "dashboard",
      },
      {
        type: "link",
        key: "search",
        href: "/dashboard/search",
        label: "搜索中心",
        icon: "search",
      },
    ],
  },
  {
    type: "group",
    key: "functions",
    label: "应用中心",
    icon: "functions",
    children: [],
    permission: "jxspace:functions:view",
    keepEmpty: true,
  },
  {
    type: "group",
    key: "operations",
    label: "运维中心",
    icon: "logs",
    children: [
      { type: "link", key: "system-logs", href: "/logs", label: "系统日志", icon: "logs" },
      { type: "link", key: "monitor-logs", href: "/logs/files", label: "群监控日志", icon: "logs" },
    ],
  },
  {
    type: "group",
    key: "system",
    label: "系统管理",
    icon: "settings",
    children: [
      { type: "link", key: "settings", href: "/settings", label: "系统设置", icon: "settings" },
      {
        type: "link",
        key: "modules",
        href: "/settings/modules",
        label: "应用·插件",
        icon: "modules",
      },
    ],
  },
];

function linkMatchScore(
  pathname: string,
  search: URLSearchParams,
  href: string,
): number {
  const target = new URL(href, "http://jxspace.local");
  const targetPath = normalizeRoutePath(target.pathname);
  const currentPath = normalizeRoutePath(pathname);
  const requiredQuery = [...target.searchParams.entries()];

  for (const [key, value] of requiredQuery) {
    if (search.get(key) !== value) return -1;
  }

  let score = -1;
  if (currentPath === targetPath) {
    score = 10_000 + targetPath.length * 10;
  } else if (
    targetPath !== "/" &&
    currentPath.startsWith(`${targetPath}/`)
  ) {
    score = targetPath.length * 10;
  }
  if (score < 0) return -1;
  if (requiredQuery.length) score += 500;
  return score;
}

function findActiveNavigation(
  nodes: NavNode[],
  pathname: string,
  searchKey: string,
): ActiveNavigation {
  const search = new URLSearchParams(searchKey);
  const matches: Array<{
    linkKey: string;
    score: number;
    ancestors: string[];
  }> = [];

  const walk = (items: NavNode[], ancestors: string[]) => {
    for (const node of items) {
      if (node.type === "group") {
        walk(node.children, [...ancestors, node.key]);
        continue;
      }
      const score = linkMatchScore(pathname, search, node.href);
      if (score >= 0) {
        matches.push({ linkKey: node.key, score, ancestors });
      }
    }
  };

  walk(nodes, []);
  const best = matches.sort((left, right) => right.score - left.score)[0];
  return {
    linkKey: best?.linkKey ?? null,
    ancestors: new Set(best?.ancestors ?? []),
  };
}

function normalizeRoutePath(pathname: string): string {
  if (!pathname || pathname === "/") return "/";
  return pathname.replace(/\/+$/, "");
}

function filterByPermission(
  nodes: NavNode[],
  permissions: string[],
): NavNode[] {
  return nodes.reduce<NavNode[]>((visible, node) => {
    if (node.type === "link") {
      if (canAccessPath(node.href, permissions)) visible.push(node);
      return visible;
    }
    const children = filterByPermission(node.children, permissions);
    if (
      children.length ||
      (node.keepEmpty && hasPermission(permissions, node.permission))
    ) {
      visible.push({ ...node, children });
    }
    return visible;
  }, []);
}

export default function NavSidebar({
  permissions,
  mobileOpen,
  onClose,
}: {
  permissions: string[];
  mobileOpen: boolean;
  onClose: () => void;
}) {
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const searchKey = searchParams.toString();
  const [dynamicFunctionCenter, setDynamicFunctionCenter] =
    useState<NavGroup | null>(null);
  const [openGroups, setOpenGroups] = useState<Set<string>>(() => new Set());

  useEffect(() => {
    let cancelled = false;
    fetch("/api/modules", { cache: "no-store" })
      .then((response) => {
        if (!response.ok) throw new Error(`HTTP ${response.status}`);
        return response.json() as Promise<ModulesResponse>;
      })
      .then((data) => {
        if (cancelled) return;
        const departments = new Map<string, typeof data.modules>();
        for (const module of data.modules) {
          if (
            module.external &&
            module.permission &&
            !hasPermission(permissions, module.permission)
          ) {
            continue;
          }
          if (!module.menu.length) continue;
          departments.set(module.department, [
            ...(departments.get(module.department) || []),
            module,
          ]);
        }

        const departmentGroups: NavGroup[] = [...departments.entries()].map(
          ([department, modules]) => {
            const warning = modules.some(
              (module) =>
                module.status === "down" || module.status === "degraded",
            );
            return {
              type: "group",
              key: `department:${department}`,
              label: `${warning ? "！" : ""}${department}`,
              icon: DEPARTMENT_ICONS[department] || "building",
              children: modules.map((module) => {
                const pages = module.pages?.length
                  ? module.pages
                  : module.menu;
                const pageHref = (page: (typeof pages)[number]) =>
                  module.external && module.ui?.mode === "iframe"
                    ? `/functions/${module.id}?page=${encodeURIComponent(page.id || "")}`
                    : page.path;

                if (pages.length <= 1) {
                  return {
                    type: "link",
                    key: `module:${module.id}`,
                    href: pageHref(pages[0]),
                    label: module.name,
                    icon: pages[0].icon || "functions",
                  } satisfies NavLink;
                }
                return {
                  type: "group",
                  key: `module:${module.id}`,
                  label: module.name,
                  icon: pages[0].icon || "functions",
                  children: pages.map((page) => ({
                    type: "link",
                    key: `module:${module.id}:${page.id || page.path}`,
                    href: pageHref(page),
                    label: page.label,
                    icon: page.icon || "logs",
                  })),
                } satisfies NavGroup;
              }),
            };
          },
        );

        setDynamicFunctionCenter({
          type: "group",
          key: "functions",
          label: "应用中心",
          icon: "functions",
          children: [
            {
              type: "link",
              key: "functions-overview",
              href: "/functions",
              label: "应用总览",
              icon: "functions",
            },
            ...departmentGroups,
          ],
          permission: "jxspace:functions:view",
          keepEmpty: true,
        });
      })
      .catch(() => {
        // 注册表不可用时保留静态导航。
      });
    return () => {
      cancelled = true;
    };
  }, [permissions]);

  const navigation = useMemo(() => {
    const source = BASE_NAV.map((node) =>
      node.type === "group" && node.key === "functions" && dynamicFunctionCenter
        ? dynamicFunctionCenter
        : node,
    );
    return filterByPermission(source, permissions);
  }, [dynamicFunctionCenter, permissions]);

  const activeNavigation = useMemo(
    () => findActiveNavigation(navigation, pathname, searchKey),
    [navigation, pathname, searchKey],
  );
  const activeAncestorKeys = useMemo(
    () => [...activeNavigation.ancestors].sort().join("|"),
    [activeNavigation],
  );

  useEffect(() => {
    setOpenGroups(
      new Set(activeAncestorKeys ? activeAncestorKeys.split("|") : []),
    );
  }, [activeAncestorKeys, pathname]);

  function toggle(group: NavGroup) {
    setOpenGroups((current) => {
      const next = new Set(current);
      if (next.has(group.key)) {
        next.delete(group.key);
        return next;
      }

      if (TOP_LEVEL_GROUP_KEYS.has(group.key)) {
        next.clear();
        next.add(group.key);
        return next;
      }

      if (group.key.startsWith("department:")) {
        for (const key of [...next]) {
          if (key.startsWith("department:") || key.startsWith("module:")) {
            next.delete(key);
          }
        }
        next.add(group.key);
        return next;
      }

      if (group.key.startsWith("module:")) {
        for (const key of [...next]) {
          if (key.startsWith("module:")) next.delete(key);
        }
        next.add(group.key);
        return next;
      }

      next.add(group.key);
      return next;
    });
  }

  function renderNode(node: NavNode, depth = 0): React.ReactNode {
    if (node.type === "link") {
      const active = activeNavigation.linkKey === node.key;
      return (
        <li key={node.key}>
          <Link
            href={node.href}
            onClick={onClose}
            aria-current={active ? "page" : undefined}
            className={`portal-nav-item ${active ? "is-active" : ""} ${
              depth ? "is-child" : ""
            } ${node.quiet ? "is-quiet" : ""}`}
          >
            <span className="portal-nav-icon">
              <NavIcon value={node.icon} />
            </span>
            <span>{node.label}</span>
          </Link>
        </li>
      );
    }

    const hasActiveChild = activeNavigation.ancestors.has(node.key);
    const isOpen = openGroups.has(node.key);
    return (
      <li key={node.key}>
        <button
          type="button"
          className={`portal-nav-group ${hasActiveChild ? "has-active" : ""} ${
            depth ? "is-child" : ""
          }`}
          onClick={() => toggle(node)}
          aria-expanded={isOpen}
        >
          <span className="portal-nav-icon">
            <NavIcon value={node.icon} />
          </span>
          <span className="portal-nav-label">{node.label}</span>
          <Icon
            name="chevron"
            className={`portal-nav-chevron h-3.5 w-3.5 ${isOpen ? "is-open" : ""}`}
          />
        </button>
        {isOpen ? (
          <ul className="portal-nav-children">
            {node.children.map((child) => renderNode(child, depth + 1))}
            {node.children.length === 0 ? (
              <li className="portal-nav-empty">暂无已授权功能模块</li>
            ) : null}
          </ul>
        ) : null}
      </li>
    );
  }

  return (
    <aside
      className={`portal-sidebar ${mobileOpen ? "is-open" : ""}`}
      aria-label="主导航"
    >
      <div className="portal-sidebar-brand-block">
        <Link href="/" className="portal-sidebar-brand" onClick={onClose}>
          <span className="portal-brand-mark">H</span>
          <span>
            <b>JXSpace 管理中心</b>
            <small>运营协作平台</small>
          </span>
        </Link>
      </div>

      <nav className="portal-sidebar-nav">
        <p className="portal-nav-section">业务导航</p>
        <ul className="portal-nav-list">
          {navigation.map((node) => renderNode(node))}
        </ul>
      </nav>

      <div className="portal-sidebar-footer">
        <span>JXSpace · V5.2.0</span>
        <small>业务自动化与协同中心</small>
      </div>

      <button
        type="button"
        className="portal-sidebar-close"
        onClick={onClose}
        aria-label="关闭导航"
      >
        <Icon name="close" />
      </button>
    </aside>
  );
}

function NavIcon({ value }: { value: string }) {
  const known: IconName[] = [
    "dashboard",
    "search",
    "functions",
    "logs",
    "settings",
    "modules",
    "building",
    "user",
  ];
  if (known.includes(value as IconName)) {
    return <Icon name={value as IconName} />;
  }
  return <span className="portal-nav-emoji">{value || "•"}</span>;
}
