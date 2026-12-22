"use client";

import {
  AlertTriangle,
  Bell,
  Check,
  CheckCircle2,
  CircleX,
  Info,
  Inbox,
  Loader2,
} from "lucide-react";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { api } from "@/lib/api";
import { formatDateTime, type PortalNotification } from "@/lib/types";
import { usePortalAuth } from "@/components/PortalAuthProvider";

type Filter = "all" | "unread";

const TYPE_ICON = {
  info: Info,
  success: CheckCircle2,
  warning: AlertTriangle,
  error: CircleX,
} as const;

function formatTime(timestamp: number): string {
  return formatDateTime(new Date(timestamp), { seconds: true });
}

export default function NotificationCenter() {
  const router = useRouter();
  const { setUnreadNotifications } = usePortalAuth();
  const rootRef = useRef<HTMLDivElement>(null);
  const unreadRef = useRef(0);
  const [open, setOpen] = useState(false);
  const [loading, setLoading] = useState(true);
  const [items, setItems] = useState<PortalNotification[]>([]);
  const [filter, setFilter] = useState<Filter>("all");

  const load = useCallback(async () => {
    try {
      const response = await api.get<{ items: PortalNotification[] }>(
        "/api/notifications",
        { skipRedirect: true }
      );
      setItems(response.items || []);
      const nextUnread = (response.items || []).reduce(
        (count, item) => count + (item.read ? 0 : 1),
        0
      );
      unreadRef.current = nextUnread;
      setUnreadNotifications(nextUnread);
    } catch {
      // 顶部通知加载失败不能影响主页面使用；下一轮轮询会自动重试。
    } finally {
      setLoading(false);
    }
  }, [setUnreadNotifications]);

  useEffect(() => {
    void load();
    const pollUnread = async () => {
      if (document.visibilityState !== "visible") return;
      try {
        const result = await api.get<{ unread_count: number }>(
          "/api/notifications/unread-count",
          { skipRedirect: true }
        );
        const next = Number(result.unread_count) || 0;
        setUnreadNotifications(next);
        if (next !== unreadRef.current) {
          await load();
        }
      } catch {
        // Keep the last known count and retry on the next visible interval.
      }
    };
    const timer = window.setInterval(() => void pollUnread(), 60_000);
    const onFocus = () => void pollUnread();
    const onVisibility = () => {
      if (document.visibilityState === "visible") void pollUnread();
    };
    window.addEventListener("focus", onFocus);
    document.addEventListener("visibilitychange", onVisibility);
    return () => {
      window.clearInterval(timer);
      window.removeEventListener("focus", onFocus);
      document.removeEventListener("visibilitychange", onVisibility);
    };
  }, [load]);

  useEffect(() => {
    if (!open) return;
    void load();
    const onPointerDown = (event: PointerEvent) => {
      if (!rootRef.current?.contains(event.target as Node)) setOpen(false);
    };
    window.addEventListener("pointerdown", onPointerDown);
    return () => window.removeEventListener("pointerdown", onPointerDown);
  }, [load, open]);

  const unreadCount = useMemo(
    () => items.reduce((count, item) => count + (item.read ? 0 : 1), 0),
    [items]
  );
  const visible = useMemo(
    () => (filter === "unread" ? items.filter((item) => !item.read) : items),
    [filter, items]
  );

  const markRead = async (id: string, read: boolean) => {
    setItems((current) =>
      current.map((item) => (item.id === id ? { ...item, read } : item))
    );
    try {
      await api.post(`/api/notifications/${encodeURIComponent(id)}/read`, { read });
      void load();
    } catch {
      void load();
    }
  };

  const acknowledge = async (id: string) => {
    setItems((current) =>
      current.map((item) =>
        item.id === id ? { ...item, read: true, acknowledged: true } : item
      )
    );
    try {
      await api.post(
        `/api/notifications/${encodeURIComponent(id)}/acknowledge`,
        {}
      );
    } catch {
      void load();
    }
  };

  const markAllRead = async () => {
    setItems((current) =>
      current.map((item) => (item.read ? item : { ...item, read: true }))
    );
    unreadRef.current = 0;
    setUnreadNotifications(0);
    try {
      await api.post("/api/notifications/read-all", {});
    } catch {
      void load();
    }
  };

  const openDetail = (item: PortalNotification) => {
    void markRead(item.id, true);
    setOpen(false);
    router.push(`/notifications/${encodeURIComponent(item.id)}`);
  };

  const openAll = () => {
    setOpen(false);
    router.push("/notifications");
  };

  return (
    <>
      <div className="portal-notification" ref={rootRef}>
      <button
        type="button"
        className="portal-header-icon"
        aria-label={unreadCount ? `通知，${unreadCount} 条未读` : "通知"}
        aria-expanded={open}
        title={unreadCount ? `${unreadCount} 条未读通知` : "通知"}
        onClick={() => {
          setOpen((value) => !value);
        }}
      >
        <Bell className="w-[18px] h-[18px]" />
        {unreadCount > 0 ? (
          <span className="portal-notification-badge">
            {unreadCount > 99 ? "99+" : unreadCount}
          </span>
        ) : null}
      </button>

      {open ? (
        <section className="portal-notification-panel" aria-label="通知中心">
          <header className="portal-notification-head">
            <div>
              <h3>通知</h3>
              <p>{unreadCount ? `${unreadCount} 条未读` : "暂无未读通知"}</p>
            </div>
            <div className="flex items-center gap-3">
              <button
                type="button"
                className="portal-text-button"
                onClick={openAll}
              >
                查看全部
              </button>
              <button
                type="button"
                className="portal-text-button"
                disabled={unreadCount === 0}
                onClick={() => void markAllRead()}
              >
                全部已读
              </button>
            </div>
          </header>

          <div className="portal-notification-tabs" role="tablist">
            <button
              type="button"
              className={filter === "all" ? "is-active" : ""}
              onClick={() => setFilter("all")}
            >
              全部 {items.length}
            </button>
            <button
              type="button"
              className={filter === "unread" ? "is-active" : ""}
              onClick={() => setFilter("unread")}
            >
              未读 {unreadCount}
            </button>
          </div>

          <div className="portal-notification-list">
            {loading ? (
              <div className="portal-notification-empty">
                <Loader2 className="w-5 h-5 animate-spin" />
                正在加载通知…
              </div>
            ) : visible.length === 0 ? (
              <div className="portal-notification-empty">
                <Inbox className="w-7 h-7" />
                {filter === "unread" ? "没有未读通知" : "暂无通知"}
              </div>
            ) : (
              visible.map((item) => {
                const Icon = TYPE_ICON[item.type] || Info;
                return (
                  <article
                    key={item.id}
                    className={`portal-notification-item${item.read ? "" : " is-unread"}`}
                  >
                    <span className={`portal-notification-type is-${item.type}`}>
                      <Icon className="w-4 h-4" />
                    </span>
                    <div className="portal-notification-body">
                      <div className="portal-notification-title-row">
                        <strong>{item.title}</strong>
                        <time dateTime={new Date(item.createdAt).toISOString()}>
                          {formatTime(item.createdAt)}
                        </time>
                      </div>
                      {item.description ? (
                        <p title={item.description}>{item.description}</p>
                      ) : null}
                      <div className="portal-notification-actions">
                        {item.acknowledged ? (
                          <span className="portal-notification-ack">
                            <Check className="w-3.5 h-3.5" />
                            已确认
                          </span>
                        ) : (
                          <button
                            type="button"
                            className="portal-notification-ack is-button"
                            onClick={() => void acknowledge(item.id)}
                          >
                            已确认
                          </button>
                        )}
                        <button
                          type="button"
                          className="portal-text-button"
                          onClick={() => void markRead(item.id, !item.read)}
                        >
                          {item.read ? "标为未读" : "标为已读"}
                        </button>
                        <button
                          type="button"
                          className="portal-text-button is-link"
                          onClick={() => openDetail(item)}
                        >
                          查看详情
                        </button>
                      </div>
                    </div>
                  </article>
                );
              })
            )}
          </div>
        </section>
      ) : null}
      </div>
    </>
  );
}
