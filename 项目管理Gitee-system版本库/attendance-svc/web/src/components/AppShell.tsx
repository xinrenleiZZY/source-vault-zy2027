"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useMemo, useRef, useState } from "react";
import {
  DEFAULT_BOOT_CONFIG,
  type BootConfig,
} from "@/lib/boot-config";
import { api, type Company } from "@/lib/attendance-api";
import {
  clearCompanyPreference,
  loadCompanyPreference,
  saveCompanyPreference,
} from "@/lib/company-preference";
import { redirectToPortalLogin } from "@/lib/session-navigation";
import {
  EMPTY_NAVIGATION,
  activeGroupId,
  navIcon,
  navGroupLinks,
  navigationPageTitle,
  type HrNavigation,
  type HrNavGroup,
  type HrNavLink,
} from "@/lib/hr-navigation-runtime";
import BootScreen, { type BootIdentity } from "./BootScreen";
import GlobalToastBridge from "./GlobalToastBridge";
import Modal from "./Modal";

const utilityLinks: HrNavLink[] = [];
const DEFAULT_PORTAL_HOME = "http://192.168.40.194:6690";

interface Me extends BootIdentity {
  tenant_id?: string;
  dev_mode?: boolean;
  portal_home_url?: string;
  expires_at?: number | null;
  session_id?: string | null;
  permission_version?: number | null;
  must_change_password?: boolean;
}

type Theme = "light" | "dark";
type OpenPanel = "account" | "notice" | null;

function isActive(pathname: string, href: string) {
  if (href === "/") return pathname === "/";
  if (pathname === href) return true;
  return href !== "/schedules" && pathname.startsWith(`${href}/`);
}

function isAdminUser(user: Me | null) {
  return Boolean(
    user?.permissions?.includes("*") ||
      user?.roles?.some((role) => role.toLowerCase().includes("admin")),
  );
}

function AccountAvatar({
  src,
  name,
  className,
  showPresence = false,
}: {
  src?: string | null;
  name: string;
  className: string;
  showPresence?: boolean;
}) {
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    setFailed(false);
  }, [src]);
  const imageSrc = src && !failed ? src : "";
  return (
    <span className={`${className}${imageSrc ? " has-image" : ""}`}>
      {imageSrc ? (
        // eslint-disable-next-line @next/next/no-img-element
        <img
          src={imageSrc}
          alt=""
          aria-hidden="true"
          referrerPolicy="no-referrer"
          onError={() => setFailed(true)}
        />
      ) : (
        (name || "?").slice(0, 1).toUpperCase()
      )}
      {showPresence ? <i /> : null}
    </span>
  );
}

function Icon({
  name,
  className = "",
}: {
  name:
    | "moon"
    | "sun"
    | "bell"
    | "chevron"
    | "help"
    | "docs"
    | "user"
    | "globe"
    | "sync"
    | "logout";
  className?: string;
}) {
  const common = {
    viewBox: "0 0 24 24",
    fill: "none",
    stroke: "currentColor",
    strokeWidth: 1.7,
    strokeLinecap: "round" as const,
    strokeLinejoin: "round" as const,
    "aria-hidden": true,
    className,
  };
  if (name === "moon") {
    return (
      <svg {...common}>
        <path d="M20 15.3A8.5 8.5 0 0 1 8.7 4a8.5 8.5 0 1 0 11.3 11.3Z" />
      </svg>
    );
  }
  if (name === "sun") {
    return (
      <svg {...common}>
        <circle cx="12" cy="12" r="4" />
        <path d="M12 2.5v2M12 19.5v2M2.5 12h2M19.5 12h2M5.3 5.3l1.4 1.4M17.3 17.3l1.4 1.4M18.7 5.3l-1.4 1.4M6.7 17.3l-1.4 1.4" />
      </svg>
    );
  }
  if (name === "bell") {
    return (
      <svg {...common}>
        <path d="M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9" />
        <path d="M10 21h4" />
      </svg>
    );
  }
  if (name === "chevron") {
    return (
      <svg {...common}>
        <path d="m9 5 7 7-7 7" />
      </svg>
    );
  }
  if (name === "help") {
    return (
      <svg {...common}>
        <circle cx="12" cy="12" r="9" />
        <path d="M9.8 9a2.4 2.4 0 1 1 3.6 2.1c-.9.5-1.4 1-1.4 2" />
        <path d="M12 16.8v.1" />
      </svg>
    );
  }
  if (name === "docs") {
    return (
      <svg {...common}>
        <path d="M6 3h8l4 4v14H6V3Z" />
        <path d="M14 3v5h5M9 12h6M9 16h6" />
      </svg>
    );
  }
  if (name === "user") {
    return (
      <svg {...common}>
        <circle cx="12" cy="8" r="3.5" />
        <path d="M5 20c.8-3.3 3.2-5 7-5s6.2 1.7 7 5" />
      </svg>
    );
  }
  if (name === "globe") {
    return (
      <svg {...common}>
        <circle cx="12" cy="12" r="9" />
        <path d="M3 12h18M12 3c2.3 2.5 3.5 5.5 3.5 9s-1.2 6.5-3.5 9c-2.3-2.5-3.5-5.5-3.5-9S9.7 5.5 12 3Z" />
      </svg>
    );
  }
  if (name === "sync") {
    return (
      <svg {...common}>
        <path d="M20 7h-6M14 3l-4 4 4 4" />
        <path d="M4 17h6M10 21l4-4-4-4" />
      </svg>
    );
  }
  return (
    <svg {...common}>
      <path d="M10 5H5v14h5M14 8l4 4-4 4M8 12h10" />
    </svg>
  );
}

function todayKey() {
  const now = new Date();
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(
    2,
    "0",
  )}-${String(now.getDate()).padStart(2, "0")}`;
}

export default function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const standaloneDocs =
    pathname === "/docs" || pathname.startsWith("/docs/") ||
    pathname === "/help" || pathname.startsWith("/help/");
  const [me, setMe] = useState<Me | null>(null);
  const [navigation, setNavigation] = useState<HrNavigation>(EMPTY_NAVIGATION);
  const [authError, setAuthError] = useState("");
  const [accessDenied, setAccessDenied] = useState("");
  const [sessionEnded, setSessionEnded] = useState(false);
  const [bootVisible, setBootVisible] = useState(!standaloneDocs);
  const [bootPlaybackStarted, setBootPlaybackStarted] = useState(false);
  const [bootConfig, setBootConfig] =
    useState<BootConfig>(DEFAULT_BOOT_CONFIG);
  const [bootConfigReady, setBootConfigReady] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [theme, setTheme] = useState<Theme>("light");
  const [panel, setPanel] = useState<OpenPanel>(null);
  const [loggingOut, setLoggingOut] = useState(false);
  const [profileOpen, setProfileOpen] = useState(false);
  const [profileLoading, setProfileLoading] = useState(false);
  const [profileCompanies, setProfileCompanies] = useState<Company[]>([]);
  const [boundCompanyId, setBoundCompanyId] = useState<string | null>(null);
  const [bindingEditorOpen, setBindingEditorOpen] = useState(false);
  const [bindingCompanyId, setBindingCompanyId] = useState("");
  const [bindingSaving, setBindingSaving] = useState(false);
  const [profileMessage, setProfileMessage] = useState("");
  const [profileError, setProfileError] = useState("");
  const [openGroupId, setOpenGroupId] = useState<string | null>(null);
  const accountAnchor = useRef<HTMLDivElement>(null);
  const bootStarted = useRef(false);
  const bootForced = useRef(false);

  const pageTitle = useMemo(
    () => navigationPageTitle(navigation, pathname) || "人事系统",
    [navigation, pathname],
  );
  const visibleDirectLinks = navigation.direct_links;
  const visibleUtilityLinks = utilityLinks;
  const visibleGroups = navigation.groups;

  useEffect(() => {
    let stored = "light";
    try {
      stored = localStorage.getItem("attendance-theme") || "light";
    } catch {
      stored = "light";
    }
    const next: Theme = stored === "dark" ? "dark" : "light";
    setTheme(next);
    document.documentElement.dataset.theme = next;
  }, []);

  useEffect(() => {
    if (!me) return;
    let cancelled = false;
    fetch("/api/hr/v1/navigation", {
      cache: "no-store",
      signal: AbortSignal.timeout(10000),
    })
      .then(async (response) => {
        const payload = await response.json().catch(() => null);
        if (!response.ok) throw new Error(payload?.detail || "导航加载失败");
        return payload as HrNavigation;
      })
      .then((payload) => {
        if (!cancelled) {
          setNavigation({
            direct_links: payload.direct_links || [],
            groups: payload.groups || [],
          });
        }
      })
      .catch(() => {
        if (!cancelled) setNavigation(EMPTY_NAVIGATION);
      });
    return () => {
      cancelled = true;
    };
  }, [me]);

  useEffect(() => {
    if (!me || !pathname.startsWith("/hr") || pageTitle === "人事系统") return;
    try {
      const key = "hr-system.recent-pages";
      const stored = JSON.parse(localStorage.getItem(key) || "[]");
      const items = Array.isArray(stored) ? stored : [];
      const next = [
        { label: pageTitle, href: pathname, visited_at: new Date().toISOString() },
        ...items.filter(
          (item: { href?: string }) => item?.href !== pathname,
        ),
      ].slice(0, 6);
      localStorage.setItem(key, JSON.stringify(next));
    } catch {
      // 本地存储不可用时不影响业务页面。
    }
  }, [me, pathname, pageTitle]);

  useEffect(() => {
    let cancelled = false;
    fetch("/api/auth/me", {
      cache: "no-store",
      signal: AbortSignal.timeout(10000),
    })
      .then(async (response) => {
        if (response.status === 401) {
          redirectToPortalLogin({ reauth: true });
          return null;
        }
        const payload = await response.json().catch(() => null);
        if (response.status === 403) {
          setAccessDenied(
            payload?.detail || "当前账号没有人事考勤访问权限",
          );
          return null;
        }
        if (!response.ok) {
          throw new Error(payload?.detail || "门户身份校验失败");
        }
        return payload as Me;
      })
      .then((payload) => {
        if (!cancelled && payload) {
          setMe(payload);
          setAuthError("");
          setAccessDenied("");
        }
      })
      .catch((exc) => {
        if (!cancelled) {
          setAuthError(
            exc instanceof Error ? exc.message : "门户身份校验失败",
          );
        }
      });
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    const active = activeGroupId(visibleGroups, pathname);
    if (active) setOpenGroupId(active);
    setMobileOpen(false);
    setPanel(null);
  }, [pathname, visibleGroups]);

  useEffect(() => {
    if (!me) {
      setBootConfigReady(false);
      return;
    }
    let cancelled = false;
    fetch("/api/boot-config", {
      cache: "no-store",
      signal: AbortSignal.timeout(5000),
    })
      .then(async (response) => {
        const payload = await response.json().catch(() => null);
        if (!response.ok) throw new Error(payload?.detail || "读取启动配置失败");
        return payload?.config as BootConfig;
      })
      .then((config) => {
        if (!cancelled) setBootConfig(config || DEFAULT_BOOT_CONFIG);
      })
      .catch(() => {
        if (!cancelled) setBootConfig(DEFAULT_BOOT_CONFIG);
      })
      .finally(() => {
        if (!cancelled) setBootConfigReady(true);
      });
    return () => {
      cancelled = true;
    };
  }, [me]);

  useEffect(() => {
    if (
      !me ||
      !bootConfigReady ||
      standaloneDocs ||
      bootStarted.current
    ) {
      return;
    }
    bootStarted.current = true;
    let reauth = false;
    try {
      reauth = new URLSearchParams(window.location.search).get("_reauth") === "1";
    } catch {
      reauth = false;
    }
    if (reauth) {
      setBootPlaybackStarted(false);
      setBootVisible(false);
      const url = new URL(window.location.href);
      url.searchParams.delete("_reauth");
      window.history.replaceState(null, "", `${url.pathname}${url.search}${url.hash}`);
      return;
    }
    let force = false;
    try {
      force = new URLSearchParams(window.location.search).get("boot") === "1";
    } catch {
      force = false;
    }
    bootForced.current = force;
    if (!force && (!bootConfig.enabled || document.hidden)) {
      setBootVisible(false);
      return;
    }
    if (!force && bootConfig.mode === "session") {
      try {
        if (
          sessionStorage.getItem(`attendance.boot.session.${me.uid}`) === "1"
        ) {
          setBootVisible(false);
          return;
        }
      } catch {
        // 存储不可用时仍允许播放。
      }
    }
    if (!force && bootConfig.mode === "daily") {
      try {
        if (
          localStorage.getItem(`attendance.boot.day.${me.uid}`) === todayKey()
        ) {
          setBootVisible(false);
          return;
        }
      } catch {
        // 存储不可用时仍允许播放。
      }
    }
    setBootPlaybackStarted(true);
    setBootVisible(true);
  }, [bootConfig, bootConfigReady, me, standaloneDocs]);

  useEffect(() => {
    if (!panel) return;
    const close = (event: PointerEvent) => {
      if (
        accountAnchor.current &&
        !accountAnchor.current.contains(event.target as Node)
      ) {
        setPanel(null);
      }
    };
    const escape = (event: KeyboardEvent) => {
      if (event.key === "Escape") setPanel(null);
    };
    document.addEventListener("pointerdown", close);
    document.addEventListener("keydown", escape);
    return () => {
      document.removeEventListener("pointerdown", close);
      document.removeEventListener("keydown", escape);
    };
  }, [panel]);

  const changeTheme = (next: Theme) => {
    setTheme(next);
    document.documentElement.dataset.theme = next;
    try {
      localStorage.setItem("attendance-theme", next);
    } catch {
      // 主题仍会在当前页面立即生效。
    }
  };

  const finishBoot = () => {
    if (me && !bootForced.current) {
      try {
        if (bootConfig.mode === "daily") {
          localStorage.setItem(
            `attendance.boot.day.${me.uid}`,
            todayKey(),
          );
        }
        if (bootConfig.mode === "session") {
          sessionStorage.setItem(`attendance.boot.session.${me.uid}`, "1");
        }
      } catch {
        // 播放标记失败不影响进入系统。
      }
    }
    try {
      const url = new URL(window.location.href);
      if (url.searchParams.has("boot")) {
        url.searchParams.delete("boot");
        window.history.replaceState(null, "", url.pathname + url.search + url.hash);
      }
    } catch {
      // 地址清理失败不影响进入系统。
    }
    setBootVisible(false);
  };

  const syncPortalAccount = () => {
    window.location.href = `/api/auth/sso-redirect?path=${encodeURIComponent(
      `${window.location.pathname}${window.location.search}`,
    )}`;
  };

  const logout = async (portal: boolean) => {
    if (loggingOut) return;
    setLoggingOut(true);
    try {
      if (portal) {
        window.location.assign("/api/auth/logout/portal");
        return;
      }
      const response = await fetch("/api/auth/logout", { method: "POST" });
      await response.json().catch(() => ({}));
      setSessionEnded(true);
      setMe(null);
      setPanel(null);
      setProfileOpen(false);
    } finally {
      setLoggingOut(false);
    }
  };

  const openProfile = async () => {
    setPanel(null);
    setProfileOpen(true);
    setProfileLoading(true);
    setProfileError("");
    setProfileMessage("");
    setBindingEditorOpen(false);
    try {
      const [companies, preference] = await Promise.all([
        api.companies(),
        loadCompanyPreference(),
      ]);
      setProfileCompanies(companies);
      setBoundCompanyId(preference.company_id);
      setBindingCompanyId(
        preference.company_id || companies[0]?.company_id || "",
      );
    } catch (exc) {
      setProfileError(
        exc instanceof Error ? exc.message : "个人信息加载失败",
      );
    } finally {
      setProfileLoading(false);
    }
  };

  const beginCompanyBinding = () => {
    setBindingCompanyId(
      boundCompanyId || profileCompanies[0]?.company_id || "",
    );
    setProfileError("");
    setProfileMessage("");
    setBindingEditorOpen(true);
  };

  const saveCompanyBinding = async () => {
    if (!bindingCompanyId) return;
    setBindingSaving(true);
    setProfileError("");
    setProfileMessage("");
    try {
      await saveCompanyPreference(bindingCompanyId);
      const selected = profileCompanies.find(
        (item) => item.company_id === bindingCompanyId,
      );
      setBoundCompanyId(bindingCompanyId);
      setBindingEditorOpen(false);
      setProfileMessage(
        `已绑定${selected?.company_name || bindingCompanyId}，各页面将默认展示该公司。`,
      );
    } catch (exc) {
      setProfileError(
        exc instanceof Error ? exc.message : "公司绑定失败",
      );
    } finally {
      setBindingSaving(false);
    }
  };

  const unbindCompany = async () => {
    setBindingSaving(true);
    setProfileError("");
    setProfileMessage("");
    try {
      await clearCompanyPreference();
      setBoundCompanyId(null);
      setBindingCompanyId(profileCompanies[0]?.company_id || "");
      setBindingEditorOpen(false);
      setProfileMessage("已解除公司绑定，各页面恢复原有默认选择。");
    } catch (exc) {
      setProfileError(
        exc instanceof Error ? exc.message : "解除公司绑定失败",
      );
    } finally {
      setBindingSaving(false);
    }
  };

  if (accessDenied) {
    return (
      <div className="session-ended access-denied-page">
        <div className="session-ended-mark">404</div>
        <h1>页面不存在或您无权访问</h1>
        <p>{accessDenied}</p>
        <p>请联系管理员为当前账号配置人事考勤访问权限。</p>
        <div className="access-denied-actions">
          <a
            className="btn"
            href={`/api/auth/sso-redirect?path=${encodeURIComponent(pathname)}`}
          >
            重新验证权限
          </a>
          <a className="btn-secondary" href={DEFAULT_PORTAL_HOME}>
            返回企业门户
          </a>
        </div>
      </div>
    );
  }

  if (authError) {
    return (
      <div className="auth-state">
        <strong>无法进入人事考勤</strong>
        <span>{authError}</span>
        <a
          className="btn"
          href={`/api/auth/sso-redirect?path=${encodeURIComponent(pathname)}`}
        >
          重新验证门户身份
        </a>
      </div>
    );
  }

  if (sessionEnded) {
    return (
      <div className="session-ended">
        <div className="session-ended-mark">HR</div>
        <h1>已退出人事考勤</h1>
        <p>本系统登录状态已清除，企业门户会话仍然保留。</p>
        <a
          className="btn"
          href={`/api/auth/sso-redirect?path=${encodeURIComponent(pathname)}`}
        >
          重新登录本系统
        </a>
      </div>
    );
  }

  if (standaloneDocs) {
    return <>{me ? children : <div className="auth-state">正在核验门户身份与权限…</div>}</>;
  }

  const admin = isAdminUser(me);
  const displayName = me?.display_name || me?.username || "正在验证";
  const avatarUrl = me?.avatar_url || null;
  const roleLabel = admin ? "考勤管理员" : "企业门户用户";
  const portalHome = me?.portal_home_url || DEFAULT_PORTAL_HOME;
  const boundCompany = profileCompanies.find(
    (item) => item.company_id === boundCompanyId,
  );
  const renderNavLink = (link: HrNavLink, className: string) => {
    const content = (
      <>
        <span className="nav-icon">{navIcon(link.icon)}</span>
        <span className="nav-label">{link.label}</span>
        {link.disabled ? <span className="nav-reserved">预留</span> : null}
      </>
    );
    if (link.disabled) {
      return (
        <span
          className={`${className} is-disabled`}
          aria-disabled="true"
          title={`${link.label}（预留）`}
        >
          {content}
        </span>
      );
    }
    return (
      <Link
        href={link.href}
        className={`${className} ${isActive(pathname, link.href) ? "is-active" : ""}`}
        onClick={() => setMobileOpen(false)}
      >
        {content}
      </Link>
    );
  };

  return (
    <>
      <GlobalToastBridge />
      {bootVisible && (
        <BootScreen
          identity={me}
          style={bootConfig.style}
          allowSkip={bootConfig.allowSkip}
          started={bootPlaybackStarted}
          onComplete={finishBoot}
        />
      )}

      <div
        className="app-shell"
        aria-hidden={bootVisible ? "true" : undefined}
      >
        <aside
          className={`app-sidebar ${mobileOpen ? "mobile-open" : ""}`}
          aria-label="主导航"
        >
          <div className="sidebar-brand">
            <Link href="/hr/workbench" className="sidebar-brand-link">
              <span className="sidebar-brand-mark">A</span>
              <span>
                <strong>人事系统</strong>
                <small>V1.0.3</small>
              </span>
            </Link>
          </div>

          <nav className="sidebar-nav">
            <ul className="nav-list">
              {visibleDirectLinks.map((link) => (
                <li key={link.href}>
                  {renderNavLink(link, "nav-item")}
                </li>
              ))}

              {visibleGroups.map((group) => {
                const groupActive = navGroupLinks(group).some((link) =>
                  isActive(pathname, link.href),
                );
                const expanded = openGroupId === group.id;
                return (
                  <li key={group.id}>
                    <button
                      type="button"
                      className={`nav-item nav-group-trigger ${
                        groupActive ? "is-group-active" : ""
                      }`}
                      aria-expanded={expanded}
                      aria-controls={`nav-group-${group.id}`}
                      onClick={() =>
                        setOpenGroupId((current) =>
                          current === group.id ? null : group.id,
                        )
                      }
                    >
                      <span className="nav-icon">{navIcon(group.icon)}</span>
                      <span className="nav-label">{group.label}</span>
                      <Icon
                        name="chevron"
                        className={`nav-chevron ${expanded ? "is-open" : ""}`}
                      />
                    </button>
                    <div
                      id={`nav-group-${group.id}`}
                      className={`nav-children-wrap ${
                        expanded ? "is-open" : ""
                      }`}
                    >
                      <ul className="nav-children">
                        {(group.links || []).map((link) => (
                          <li key={link.href}>
                            {renderNavLink(link, "nav-item nav-child")}
                          </li>
                        ))}
                        {(group.sections || []).map((section) => (
                          <li key={section.id} className="nav-section-item">
                            <span className="nav-section-label">
                              {section.label}
                            </span>
                            <ul className="nav-grandchildren">
                              {section.links.map((link) => (
                                <li key={link.href}>
                                  {renderNavLink(
                                    link,
                                    "nav-item nav-grandchild",
                                  )}
                                </li>
                              ))}
                            </ul>
                          </li>
                        ))}
                      </ul>
                    </div>
                  </li>
                );
              })}
            </ul>
            {visibleUtilityLinks.length > 0 && (
              <ul className="nav-list utility-nav">
                {visibleUtilityLinks.map((link) => (
                  <li key={link.href}>
                    <Link
                      href={link.href}
                      className={`nav-item ${
                        isActive(pathname, link.href) ? "is-active" : ""
                      }`}
                      onClick={() => setMobileOpen(false)}
                    >
                      <span className="nav-icon">{link.icon}</span>
                      <span className="nav-label">{link.label}</span>
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </nav>

          <div className="sidebar-account-footer" ref={accountAnchor}>
            {panel === "account" && (
              <div className="account-popover" role="dialog" aria-label="账号菜单">
                <div className="account-summary">
                  <AccountAvatar
                    src={avatarUrl}
                    name={displayName}
                    className="account-avatar large"
                    showPresence
                  />
                  <div className="account-summary-copy">
                    <strong>{displayName}</strong>
                    <span>
                      <i />
                      {roleLabel}
                    </span>
                  </div>
                  {admin && <span className="account-admin-tag">ADMIN</span>}
                </div>
                <div className="account-note">已通过企业门户登录</div>
                <div className="account-divider" />
                <div className="account-links">
                  <button
                    type="button"
                    className="account-menu-button"
                    onClick={() => void openProfile()}
                  >
                    <Icon name="user" />
                    <strong>个人信息</strong>
                  </button>
                  <a
                    className="account-menu-button"
                    href="/help"
                  >
                    <Icon name="help" />
                    <strong>帮助</strong>
                  </a>
                  <a
                    className="account-menu-button"
                    href="/docs"
                  >
                    <Icon name="docs" />
                    <strong>API 文档</strong>
                  </a>
                  <a
                    className="account-menu-button"
                    href="http://192.168.40.194:6690/system/settings"
                    target="_blank"
                    rel="noreferrer"
                  >
                    <Icon name="user" />
                    <strong>个人中心</strong>
                  </a>
                  <a
                    className="account-menu-button"
                    href="http://192.168.40.194:6690/developer"
                    target="_blank"
                    rel="noreferrer"
                  >
                    <Icon name="docs" />
                    <strong>开发者中心</strong>
                  </a>
                  <a
                    className="account-menu-button"
                    href={portalHome}
                    target="_blank"
                    rel="noreferrer"
                  >
                    <Icon name="globe" />
                    <strong>前往企业门户</strong>
                  </a>
                </div>
                <div className="account-divider" />
                <div className="account-theme-row">
                  <span>界面主题</span>
                  <div className="theme-segment" role="group" aria-label="界面主题">
                    <button
                      type="button"
                      className={theme === "light" ? "is-active" : ""}
                      onClick={() => changeTheme("light")}
                      aria-pressed={theme === "light"}
                    >
                      <Icon name="sun" />
                      亮色
                    </button>
                    <button
                      type="button"
                      className={theme === "dark" ? "is-active" : ""}
                      onClick={() => changeTheme("dark")}
                      aria-pressed={theme === "dark"}
                    >
                      <Icon name="moon" />
                      暗色
                    </button>
                  </div>
                </div>
                <div className="account-divider" />
                <div className="account-links">
                  <button
                    type="button"
                    className="account-menu-button"
                    onClick={syncPortalAccount}
                  >
                    <Icon name="sync" />
                    <strong>同步门户账号</strong>
                  </button>
                  <button
                    type="button"
                    className="account-menu-button"
                    onClick={() => logout(false)}
                    disabled={loggingOut}
                  >
                    <Icon name="logout" />
                    <strong>退出本系统</strong>
                  </button>
                  <button
                    type="button"
                    className="account-menu-button is-danger"
                    onClick={() => logout(true)}
                    disabled={loggingOut}
                  >
                    <Icon name="logout" />
                    <strong>同时退出门户</strong>
                  </button>
                </div>
              </div>
            )}

            {panel === "notice" && (
              <div className="notice-popover" role="dialog" aria-label="通知">
                <div className="notice-head">
                  <div>
                    <strong>通知</strong>
                    <span>暂无待处理提醒</span>
                  </div>
                  <span className="notice-ok">已同步</span>
                </div>
                <div className="notice-empty">
                  <span>✓</span>
                  <b>没有新通知</b>
                  <small>排班异常与同步结果会显示在这里</small>
                </div>
              </div>
            )}

            <div className="account-row">
              <button
                type="button"
                className={`account-trigger ${panel === "account" ? "is-open" : ""}`}
                aria-expanded={panel === "account"}
                onClick={() =>
                  setPanel((current) =>
                    current === "account" ? null : "account",
                  )
                }
              >
                <AccountAvatar
                  src={avatarUrl}
                  name={displayName}
                  className="account-avatar"
                />
                <span className="account-text">
                  <strong>{displayName}</strong>
                  <span>
                    <i />
                    {roleLabel}
                  </span>
                </span>
              </button>
              <button
                type="button"
                className="sidebar-utility-trigger"
                aria-label={theme === "light" ? "切换为暗色主题" : "切换为亮色主题"}
                title={theme === "light" ? "切换为暗色主题" : "切换为亮色主题"}
                onClick={() =>
                  changeTheme(theme === "light" ? "dark" : "light")
                }
              >
                <Icon name={theme === "light" ? "moon" : "sun"} />
              </button>
              <button
                type="button"
                className={`sidebar-utility-trigger ${
                  panel === "notice" ? "is-open" : ""
                }`}
                aria-label="通知"
                title="通知"
                aria-expanded={panel === "notice"}
                onClick={() =>
                  setPanel((current) =>
                    current === "notice" ? null : "notice",
                  )
                }
              >
                <Icon name="bell" />
              </button>
            </div>
          </div>
        </aside>

        {mobileOpen && (
          <div className="mobile-mask" onClick={() => setMobileOpen(false)} />
        )}

        <main className="main">
          <header className="topbar">
            <button
              className="mobile-menu"
              onClick={() => setMobileOpen(true)}
              aria-label="打开导航"
            >
              ☰
            </button>
            <div className="topbar-title">
              <small>人事管理系统</small>
              <strong>{pageTitle}</strong>
            </div>
            <div className="topbar-state">
              <span className="status-dot" />
              企业门户已连接
            </div>
          </header>
          {me ? children : <div className="auth-state">正在核验门户身份与权限…</div>}
        </main>
      </div>

      <Modal
        open={profileOpen}
        title="个人信息"
        eyebrow="PERSONAL PROFILE"
        description="查看当前企业门户身份，并为本系统设置各页面默认展示的公司。"
        size="md"
        onClose={() => {
          setProfileOpen(false);
          setBindingEditorOpen(false);
        }}
      >
        <div className="personal-profile-body">
          {profileLoading ? (
            <div className="personal-profile-loading">正在读取个人信息…</div>
          ) : (
            <>
              <section className="personal-info-card">
                <span className="personal-card-corner top-left" />
                <span className="personal-card-corner bottom-right" />
                <div className="personal-info-head">
                  <AccountAvatar
                    src={avatarUrl}
                    name={displayName}
                    className="personal-avatar"
                    showPresence
                  />
                  <div className="personal-identity">
                    <strong>{displayName}</strong>
                    <small>
                      @{me?.username || me?.uid || "portal-user"}
                    </small>
                    <div className="personal-role-tags">
                      {(me?.roles || []).slice(0, 4).map((role) => (
                        <span key={role}>{role}</span>
                      ))}
                      {admin && <span className="is-admin">ADMIN</span>}
                    </div>
                  </div>
                </div>
                <dl className="personal-details">
                  <div>
                    <dt>用户名</dt>
                    <dd>{me?.username || "—"}</dd>
                  </div>
                  <div>
                    <dt>企业 UID</dt>
                    <dd className="mono">{me?.uid || "—"}</dd>
                  </div>
                  <div>
                    <dt>数据域</dt>
                    <dd>{me?.tenant_id || "—"}</dd>
                  </div>
                  <div>
                    <dt>登录方式</dt>
                    <dd>企业门户</dd>
                  </div>
                </dl>
              </section>

              <section className="personal-company-card">
                <div className="personal-company-head">
                  <div>
                    <span>默认公司</span>
                    <strong>
                      {boundCompany?.company_name ||
                        (boundCompanyId
                          ? `${boundCompanyId}（当前无权访问）`
                          : "未绑定")}
                    </strong>
                    <small>
                      绑定后，各页面公司选择器会优先使用该公司；未绑定时保持现有默认逻辑。
                    </small>
                  </div>
                  <span className={`badge ${boundCompanyId ? "ok" : ""}`}>
                    {boundCompanyId ? "已绑定" : "未绑定"}
                  </span>
                </div>

                {!bindingEditorOpen ? (
                  <button
                    type="button"
                    className="btn-secondary personal-bind-button"
                    onClick={beginCompanyBinding}
                    disabled={!profileCompanies.length}
                  >
                    绑定公司
                  </button>
                ) : (
                  <div className="company-binding-editor">
                    <div className="company-binding-title">
                      <strong>选择默认公司</strong>
                      <span>仅影响本系统的公司默认选项</span>
                    </div>
                    <div className="company-binding-list">
                      {profileCompanies.map((company) => (
                        <button
                          type="button"
                          key={company.company_id}
                          className={
                            bindingCompanyId === company.company_id
                              ? "is-selected"
                              : ""
                          }
                          aria-pressed={
                            bindingCompanyId === company.company_id
                          }
                          onClick={() =>
                            setBindingCompanyId(company.company_id)
                          }
                        >
                          <span className="company-choice-radio" />
                          <span>
                            <strong>{company.company_name}</strong>
                            <small className="mono">
                              {company.company_id}
                            </small>
                          </span>
                          {boundCompanyId === company.company_id && (
                            <i>当前绑定</i>
                          )}
                        </button>
                      ))}
                    </div>
                    <div className="company-binding-actions">
                      {boundCompanyId && (
                        <button
                          type="button"
                          className="text-button is-danger"
                          onClick={() => void unbindCompany()}
                          disabled={bindingSaving}
                        >
                          解除绑定
                        </button>
                      )}
                      <span />
                      <button
                        type="button"
                        className="btn-secondary"
                        onClick={() => setBindingEditorOpen(false)}
                        disabled={bindingSaving}
                      >
                        取消
                      </button>
                      <button
                        type="button"
                        className="btn"
                        onClick={() => void saveCompanyBinding()}
                        disabled={bindingSaving || !bindingCompanyId}
                      >
                        {bindingSaving ? "保存中…" : "保存绑定"}
                      </button>
                    </div>
                  </div>
                )}
              </section>

              {profileMessage && (
                <div className="personal-profile-message ok">
                  {profileMessage}
                </div>
              )}
              {profileError && (
                <div className="personal-profile-message error">
                  {profileError}
                </div>
              )}
            </>
          )}
        </div>
      </Modal>
    </>
  );
}
