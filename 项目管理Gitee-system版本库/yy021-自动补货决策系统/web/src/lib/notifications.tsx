"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { api, type AppNotification } from "./api";
import { useAuth } from "./auth";

interface NotificationsContextValue {
  notifications: AppNotification[];
  unreadCount: number;
  loading: boolean;
  error: string | null;
  refresh: () => Promise<void>;
  acknowledge: (id: string) => Promise<void>;
  setRead: (id: string, read: boolean) => Promise<void>;
  markAllRead: () => Promise<void>;
  clearRead: () => Promise<number>;
}

const NotificationsContext = createContext<NotificationsContextValue | null>(null);

export function NotificationsProvider({ children }: { children: ReactNode }) {
  const { user } = useAuth();
  const username = user?.username ?? "";
  const [notifications, setNotifications] = useState<AppNotification[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const requestRef = useRef(0);

  const refresh = useCallback(async () => {
    if (!username) return;
    const request = ++requestRef.current;
    setLoading(true);
    try {
      const page = await api.notifications.list();
      if (request !== requestRef.current) return;
      setNotifications(page.items);
      setError(null);
    } catch (reason) {
      if (request !== requestRef.current) return;
      setError(reason instanceof Error ? reason.message : "通知加载失败");
    } finally {
      if (request === requestRef.current) setLoading(false);
    }
  }, [username]);

  useEffect(() => {
    setNotifications([]);
    setError(null);
    if (!username) return;
    void refresh();
  }, [refresh, username]);

  useEffect(() => {
    if (!username) return;
    const timer = window.setInterval(() => {
      if (document.visibilityState === "visible") void refresh();
    }, 30_000);
    const onVisibility = () => {
      if (document.visibilityState === "visible") void refresh();
    };
    document.addEventListener("visibilitychange", onVisibility);
    return () => {
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", onVisibility);
    };
  }, [refresh, username]);

  const acknowledge = useCallback(async (id: string) => {
    const previous = notifications;
    setNotifications((items) =>
      items.map((item) =>
        item.id === id ? { ...item, read: true, acknowledged: true } : item,
      ),
    );
    try {
      await api.notifications.acknowledge(id);
    } catch (reason) {
      setNotifications(previous);
      throw reason;
    }
  }, [notifications]);

  const setRead = useCallback(async (id: string, read: boolean) => {
    const previous = notifications;
    setNotifications((items) =>
      items.map((item) => (item.id === id ? { ...item, read } : item)),
    );
    try {
      await api.notifications.setRead(id, read);
    } catch (reason) {
      setNotifications(previous);
      throw reason;
    }
  }, [notifications]);

  const markAllRead = useCallback(async () => {
    const previous = notifications;
    setNotifications((items) =>
      items.map((item) => (item.read ? item : { ...item, read: true })),
    );
    try {
      await api.notifications.readAll();
    } catch (reason) {
      setNotifications(previous);
      throw reason;
    }
  }, [notifications]);

  const clearRead = useCallback(async () => {
    const previous = notifications;
    setNotifications((items) => items.filter((item) => !item.read));
    try {
      const result = await api.notifications.clearRead();
      return result.deleted;
    } catch (reason) {
      setNotifications(previous);
      throw reason;
    }
  }, [notifications]);

  const unreadCount = useMemo(
    () => notifications.reduce((count, item) => count + (item.read ? 0 : 1), 0),
    [notifications],
  );

  const value = useMemo<NotificationsContextValue>(
    () => ({
      notifications,
      unreadCount,
      loading,
      error,
      refresh,
      acknowledge,
      setRead,
      markAllRead,
      clearRead,
    }),
    [notifications, unreadCount, loading, error, refresh, acknowledge, setRead, markAllRead, clearRead],
  );

  return (
    <NotificationsContext.Provider value={value}>
      {children}
    </NotificationsContext.Provider>
  );
}

export function useNotifications(): NotificationsContextValue {
  const value = useContext(NotificationsContext);
  if (!value) throw new Error("useNotifications 必须在 NotificationsProvider 内使用");
  return value;
}
