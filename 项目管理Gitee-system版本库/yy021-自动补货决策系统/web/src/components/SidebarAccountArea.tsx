"use client";

import { useEffect, useRef, useState, type CSSProperties, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { useRouter } from "next/navigation";
import { useAuth, type PortalUser } from "@/lib/auth";
import { useNotifications } from "@/lib/notifications";
import { useTheme } from "@/lib/theme";
import type { AppNotification, NotificationType } from "@/lib/api";

type PanelKind = "account" | "notifications" | null;
type NotificationFilter = "all" | "unread";

const TYPE_LABELS: Record<NotificationType, string> = {
  info: "通知",
  success: "已完成",
  warning: "警告",
  error: "失败",
};

function formatNotificationTime(value: number): string {
  if (!value) return "-";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "-";
  const pad = (part: number) => String(part).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())} ${pad(date.getHours())}:${pad(date.getMinutes())}:${pad(date.getSeconds())}`;
}

export default function SidebarAccountArea() {
  const router = useRouter();
  const { user, can, logout, logoutPortal, syncPortalAccount } = useAuth();
  const { theme, toggleTheme } = useTheme();
  const {
    notifications, unreadCount, loading, error, refresh,
    acknowledge, setRead, markAllRead, clearRead,
  } = useNotifications();
  const [panel, setPanel] = useState<PanelKind>(null);
  const [filter, setFilter] = useState<NotificationFilter>("all");
  const [mounted, setMounted] = useState(false);
  const [panelStyle, setPanelStyle] = useState<CSSProperties>({
    position: "fixed",
    left: -9999,
    bottom: 16,
  });
  const accountTriggerRef = useRef<HTMLButtonElement | null>(null);
  const notificationTriggerRef = useRef<HTMLButtonElement | null>(null);
  const panelRef = useRef<HTMLDivElement | null>(null);

  const visibleNotifications = filter === "unread"
    ? notifications.filter((item) => !item.read)
    : notifications;
  const readCount = notifications.filter((item) => item.read).length;
  const isAdmin = Boolean(
    user?.portal_is_admin
    || user?.system_level === "admin"
    || user?.roles?.includes("admin"),
  );
  const portalHomeUrl = user?.portal_home_url || "";

  useEffect(() => setMounted(true), []);

  useEffect(() => {
    if (!panel) return;
    const placePanel = () => {
      const trigger = panel === "notifications"
        ? notificationTriggerRef.current
        : accountTriggerRef.current;
      if (!trigger) return;
      const rect = trigger.getBoundingClientRect();
      const width = Math.min(panel === "notifications" ? 440 : 300, window.innerWidth - 24);
      const left = Math.max(12, Math.min(rect.left, window.innerWidth - width - 12));
      const gap = 10;
      const bottom = Math.max(12, window.innerHeight - rect.top + gap);
      const maxHeight = Math.max(
        220,
        Math.min(panel === "notifications" ? 560 : 430, window.innerHeight - bottom - 12),
      );
      setPanelStyle({
        position: "fixed",
        left,
        bottom,
        width,
        maxHeight,
      });
    };

    placePanel();
    window.addEventListener("resize", placePanel);
    window.addEventListener("scroll", placePanel, true);
    return () => {
      window.removeEventListener("resize", placePanel);
      window.removeEventListener("scroll", placePanel, true);
    };
  }, [panel]);

  useEffect(() => {
    if (!panel) return;
    const onPointerDown = (event: PointerEvent) => {
      const target = event.target;
      if (!(target instanceof Node)) return;
      if (
        panelRef.current?.contains(target)
        || accountTriggerRef.current?.contains(target)
        || notificationTriggerRef.current?.contains(target)
      ) {
        return;
      }
      setPanel(null);
    };
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") setPanel(null);
    };
    document.addEventListener("pointerdown", onPointerDown);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("pointerdown", onPointerDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [panel]);

  const togglePanel = (next: Exclude<PanelKind, null>) => {
    setPanel((current) => current === next ? null : next);
    if (next === "notifications") void refresh();
  };

  const openNotification = (item: AppNotification) => {
    if (!item.href) return;
    void setRead(item.id, true).catch(() => undefined);
    setPanel(null);
    if (/^https?:\/\//i.test(item.href)) {
      window.open(item.href, "_blank", "noopener,noreferrer");
      return;
    }
    router.push(item.href);
  };

  const closeAndLogout = () => {
    setPanel(null);
    void logout();
  };

  const accountPanel = (
    <div
      ref={panelRef}
      role="dialog"
      aria-label="账号菜单"
      className="sidebar-account-popover"
      style={panelStyle}
    >
      <div className="sidebar-account-summary">
        <UserAvatar user={user} size={42} showStatus />
        <div className="sidebar-account-summary-copy">
          <strong>{user?.display_name || user?.username || "-"}</strong>
          <span><i />{user?.system_level_label || "运营"}</span>
        </div>
        {isAdmin && <span className="sidebar-admin-tag">ADMIN</span>}
      </div>
      <div className="sidebar-menu-note">已通过企业门户登录</div>
      <div className="sidebar-menu-divider" />
      <div className="sidebar-account-links">
        {can("page.docs") && (
          <>
            <MenuButton
              icon={<HelpIcon />}
              label="帮助"
              onClick={() => {
                setPanel(null);
                router.push("/docs");
              }}
            />
            <MenuButton
              icon={<DocumentIcon />}
              label="API 文档"
              onClick={() => {
                setPanel(null);
                router.push("/docs");
              }}
            />
          </>
        )}
        {can("page.developer") && (
          <MenuButton
            icon={<PersonIcon />}
            label="个人中心"
            onClick={() => {
              setPanel(null);
              router.push("/developer");
            }}
          />
        )}
        {portalHomeUrl && (
          <MenuButton
            icon={<GlobeIcon />}
            label="前往门户官网"
            onClick={() => {
              setPanel(null);
              window.open(portalHomeUrl, "_blank", "noopener,noreferrer");
            }}
          />
        )}
      </div>
      <div className="sidebar-menu-divider" />
      <div className="sidebar-account-links">
        <MenuButton
          icon={<GlobeIcon />}
          label="同步门户账号"
          onClick={() => {
            setPanel(null);
            syncPortalAccount();
          }}
        />
        <MenuButton icon={<LogoutIcon />} label="退出本系统" onClick={closeAndLogout} />
        <MenuButton
          icon={<LogoutIcon />}
          label="同时退出门户"
          onClick={() => {
            setPanel(null);
            logoutPortal();
          }}
        />
      </div>
    </div>
  );

  const notificationsPanel = (
    <div
      ref={panelRef}
      role="dialog"
      aria-label="通知"
      className="sidebar-notification-popover"
      style={panelStyle}
    >
      <header className="sidebar-notification-head">
        <div>
          <h2>通知</h2>
          <p>{unreadCount ? `${unreadCount} 条未读` : "暂无未读通知"}</p>
        </div>
        <div className="sidebar-notification-head-actions">
          <button
            type="button"
            className="sidebar-text-action"
            disabled={!unreadCount}
            onClick={() => void markAllRead().catch(() => undefined)}
          >
            全部已读
          </button>
          <button
            type="button"
            className="sidebar-text-action is-danger"
            disabled={!readCount}
            title="清除全部已读通知，未读通知会保留"
            onClick={() => {
              if (!window.confirm(`清除 ${readCount} 条已读通知？未读通知会保留。`)) return;
              void clearRead().catch(() => undefined);
            }}
          >
            清除已读
          </button>
        </div>
      </header>

      <div className="sidebar-notification-tabs" role="tablist" aria-label="通知筛选">
        <button
          type="button"
          role="tab"
          aria-selected={filter === "all"}
          className={filter === "all" ? "is-active" : ""}
          onClick={() => setFilter("all")}
        >
          全部 {notifications.length}
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={filter === "unread"}
          className={filter === "unread" ? "is-active" : ""}
          onClick={() => setFilter("unread")}
        >
          未读 {unreadCount}
        </button>
      </div>

      <div className="sidebar-notification-list">
        {loading && !notifications.length ? (
          <div className="sidebar-panel-state">正在加载通知...</div>
        ) : error && !notifications.length ? (
          <div className="sidebar-panel-state is-error">
            <span>{error}</span>
            <button type="button" onClick={() => void refresh()}>重新加载</button>
          </div>
        ) : visibleNotifications.length ? (
          visibleNotifications.map((item) => (
            <NotificationItem
              key={item.id}
              item={item}
              onAcknowledge={() => void acknowledge(item.id).catch(() => undefined)}
              onToggleRead={() => void setRead(item.id, !item.read).catch(() => undefined)}
              onOpen={() => openNotification(item)}
            />
          ))
        ) : (
          <div className="sidebar-panel-state">
            <span className="sidebar-empty-mark">✓</span>
            <strong>{filter === "unread" ? "没有未读通知" : "暂无通知"}</strong>
          </div>
        )}
      </div>
    </div>
  );

  return (
    <>
      <div className="sidebar-account-row">
        <button
          ref={accountTriggerRef}
          type="button"
          className={`sidebar-account-trigger${panel === "account" ? " is-open" : ""}`}
          aria-label="打开账号菜单"
          aria-expanded={panel === "account"}
          onClick={() => togglePanel("account")}
        >
          <UserAvatar user={user} size={36} />
          <span className="sidebar-account-text">
            <strong>{user?.display_name || user?.username || "-"}</strong>
            <span>
              <i />
              {user?.system_level_label || "运营"}
            </span>
          </span>
        </button>

        <button
          type="button"
          className="sidebar-theme-trigger"
          aria-label={theme === "dark" ? "切换为亮色主题" : "切换为暗色主题"}
          aria-pressed={theme === "dark"}
          title={theme === "dark" ? "切换为亮色主题" : "切换为暗色主题"}
          onClick={toggleTheme}
        >
          {theme === "dark" ? <SunIcon /> : <MoonIcon />}
        </button>

        <button
          ref={notificationTriggerRef}
          type="button"
          className={`sidebar-notification-trigger${panel === "notifications" ? " is-open" : ""}`}
          aria-label={unreadCount ? `通知，${unreadCount} 条未读` : "通知"}
          aria-expanded={panel === "notifications"}
          title={unreadCount ? `${unreadCount} 条未读通知` : "通知"}
          onClick={() => togglePanel("notifications")}
        >
          <BellIcon />
          {unreadCount > 0 && (
            <span className="sidebar-unread-badge">{unreadCount > 99 ? "99+" : unreadCount}</span>
          )}
        </button>
      </div>

      {mounted && panel === "account" && createPortal(accountPanel, document.body)}
      {mounted && panel === "notifications" && createPortal(notificationsPanel, document.body)}
    </>
  );
}

function NotificationItem({
  item,
  onAcknowledge,
  onToggleRead,
  onOpen,
}: {
  item: AppNotification;
  onAcknowledge: () => void;
  onToggleRead: () => void;
  onOpen: () => void;
}) {
  return (
    <article className={`sidebar-notification-item${item.read ? "" : " is-unread"}`}>
      <span className={`sidebar-notification-type is-${item.type}`} title={TYPE_LABELS[item.type]}>
        <NotificationTypeIcon type={item.type} />
      </span>
      <div className="sidebar-notification-content">
        <div className="sidebar-notification-title-row">
          <strong title={item.title}>{item.title}</strong>
          <time>{formatNotificationTime(item.createdAt)}</time>
        </div>
        {item.description && <p title={item.description}>{item.description}</p>}
        <div className="sidebar-notification-actions">
          {item.acknowledged ? (
            <span className="sidebar-confirmed-chip">已确认</span>
          ) : (
            <button type="button" className="sidebar-confirm-button" onClick={onAcknowledge}>
              确认
            </button>
          )}
          <button type="button" className="sidebar-link-action" onClick={onToggleRead}>
            {item.read ? "标为未读" : "标为已读"}
          </button>
          {item.href && (
            <button type="button" className="sidebar-link-action" onClick={onOpen}>
              查看详情
            </button>
          )}
        </div>
      </div>
    </article>
  );
}

function UserAvatar({
  user,
  size,
  showStatus = false,
}: {
  user: PortalUser | null;
  size: number;
  showStatus?: boolean;
}) {
  const [loadFailed, setLoadFailed] = useState(false);
  const username = user?.username?.trim() || "U";
  const avatarUrl = user?.avatar_url?.trim() || "";

  useEffect(() => setLoadFailed(false), [avatarUrl]);

  return (
    <span className="sidebar-avatar-wrap" style={{ width: size, height: size }}>
      {!avatarUrl || loadFailed ? (
        <span
          className="sidebar-avatar-fallback"
          style={{ fontSize: Math.max(12, Math.round(size * 0.38)) }}
          aria-label={`${username} 的头像`}
        >
          {username.slice(0, 1).toUpperCase()}
        </span>
      ) : (
        // 门户头像来自跨域静态资源，使用原生 img 避免 Next Image 域名限制。
        // eslint-disable-next-line @next/next/no-img-element
        <img
          src={avatarUrl}
          alt={`${username} 的头像`}
          referrerPolicy="no-referrer"
          onError={() => setLoadFailed(true)}
        />
      )}
      {showStatus && <i className="sidebar-avatar-status" aria-label="在线" />}
    </span>
  );
}

function MenuButton({
  icon,
  label,
  onClick,
}: {
  icon: ReactNode;
  label: string;
  onClick: () => void;
}) {
  return (
    <button type="button" className="sidebar-menu-button" onClick={onClick}>
      <span>{icon}</span>
      <strong>{label}</strong>
    </button>
  );
}

function NotificationTypeIcon({ type }: { type: NotificationType }) {
  if (type === "success") {
    return (
      <svg viewBox="0 0 24 24" aria-hidden="true">
        <circle cx="12" cy="12" r="9" />
        <path d="m8 12 2.5 2.5L16 9" />
      </svg>
    );
  }
  if (type === "warning") {
    return (
      <svg viewBox="0 0 24 24" aria-hidden="true">
        <path d="M12 3 2.8 20h18.4L12 3Z" />
        <path d="M12 9v5M12 17.2v.2" />
      </svg>
    );
  }
  if (type === "error") {
    return (
      <svg viewBox="0 0 24 24" aria-hidden="true">
        <circle cx="12" cy="12" r="9" />
        <path d="m9 9 6 6M15 9l-6 6" />
      </svg>
    );
  }
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true">
      <circle cx="12" cy="12" r="9" />
      <path d="M12 11v6M12 7.5v.2" />
    </svg>
  );
}

function BellIcon() {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true">
      <path d="M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9" />
      <path d="M10 21h4" />
    </svg>
  );
}

function SunIcon() {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true">
      <circle cx="12" cy="12" r="4" />
      <path d="M12 2.5v2M12 19.5v2M2.5 12h2M19.5 12h2M5.3 5.3l1.4 1.4M17.3 17.3l1.4 1.4M18.7 5.3l-1.4 1.4M6.7 17.3l-1.4 1.4" />
    </svg>
  );
}

function MoonIcon() {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true">
      <path d="M20 15.3A8.5 8.5 0 0 1 8.7 4a8.5 8.5 0 1 0 11.3 11.3Z" />
    </svg>
  );
}

function HelpIcon() {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" aria-hidden="true">
      <circle cx="12" cy="12" r="9" />
      <path d="M9.8 9a2.4 2.4 0 1 1 3.6 2.1c-.9.5-1.4 1-1.4 2" />
      <path d="M12 16.8v.1" />
    </svg>
  );
}

function DocumentIcon() {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" aria-hidden="true">
      <path d="M6 3h8l4 4v14H6V3Z" />
      <path d="M14 3v5h5M9 12h6M9 16h6" />
    </svg>
  );
}

function PersonIcon() {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" aria-hidden="true">
      <circle cx="12" cy="8" r="3.5" />
      <path d="M5 20c.8-3.3 3.2-5 7-5s6.2 1.7 7 5" />
    </svg>
  );
}

function GlobeIcon() {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" aria-hidden="true">
      <circle cx="12" cy="12" r="9" />
      <path d="M3 12h18M12 3c2.3 2.5 3.5 5.5 3.5 9s-1.2 6.5-3.5 9c-2.3-2.5-3.5-5.5-3.5-9S9.7 5.5 12 3Z" />
    </svg>
  );
}

function LogoutIcon() {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true">
      <path d="M10 5H5v14h5M14 8l4 4-4 4M8 12h10" />
    </svg>
  );
}
