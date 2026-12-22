import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import { useAuth } from '../auth/AuthContext';
import { del, get, post } from '../api/client';
import { useAccountPreferences } from '../account/AccountPreferencesContext';

export type NotificationType = 'info' | 'success' | 'warning' | 'error';

export interface NotificationInput {
  id: string;
  title: string;
  description?: string;
  type?: NotificationType;
  category?: 'general' | 'task_progress' | 'recent_event';
  createdAt?: number;
  href?: string;
}

export interface AppNotification extends Required<Pick<NotificationInput, 'id' | 'title'>> {
  description?: string;
  type: NotificationType;
  category: 'general' | 'task_progress' | 'recent_event';
  createdAt: number;
  href?: string;
  read: boolean;
  acknowledged: boolean;
}

interface NotificationContextValue {
  notifications: AppNotification[];
  unreadCount: number;
  dismissedIds: Set<string>;
  isDismissed: (id: string) => boolean;
  notify: (notification: NotificationInput) => void;
  acknowledge: (id: string) => void;
  markRead: (id: string, read?: boolean) => void;
  markAllRead: () => void;
  clearRead: () => Promise<number>;
  syncNews: () => Promise<number>;
}

const STORAGE_KEY_PREFIX = 'ais:notifications:';
const MAX_NOTIFICATIONS = 100;

const NotificationContext = createContext<NotificationContextValue | null>(null);

function readStoredNotifications(storageKey: string): AppNotification[] {
  try {
    const raw = JSON.parse(localStorage.getItem(storageKey) || '[]');
    if (!Array.isArray(raw)) return [];
    return raw
      .filter((item): item is AppNotification => Boolean(item?.id && item?.title))
      .map((item) => ({
        ...item,
        type: item.type || 'info',
        category: item.category || 'general',
        createdAt: Number(item.createdAt || Date.now()),
        read: Boolean(item.read),
        acknowledged: Boolean(item.acknowledged)
      }))
      .sort((a, b) => b.createdAt - a.createdAt)
      .slice(0, MAX_NOTIFICATIONS);
  } catch {
    return [];
  }
}

export function NotificationProvider({ children }: { children: ReactNode }) {
  const { user } = useAuth();
  const {
    preferences: accountPreferences,
    loading: preferencesLoading,
  } = useAccountPreferences();
  const storageKey = `${STORAGE_KEY_PREFIX}${user?.username || 'guest'}`;
  const initialNotifications = useRef<AppNotification[] | null>(null);
  if (initialNotifications.current === null) {
    initialNotifications.current = readStoredNotifications(storageKey);
  }
  const [notifications, setNotifications] = useState<AppNotification[]>(
    () => initialNotifications.current || []
  );
  const dismissedRef = useRef<Set<string>>(
    new Set(
      (initialNotifications.current || [])
        .filter((item) => item.acknowledged)
        .map((item) => item.id)
    )
  );
  const [dismissedIds, setDismissedIds] = useState<Set<string>>(
    () => new Set(dismissedRef.current)
  );

  useEffect(() => {
    let alive = true;
    void get<{ items: AppNotification[]; dismissed_ids?: string[] }>('/api/notifications')
      .then((response) => {
        if (!alive) return;
        const dismissed = new Set([
          ...dismissedRef.current,
          ...(response.dismissed_ids || []),
        ]);
        dismissedRef.current = dismissed;
        setDismissedIds(new Set(dismissed));
        setNotifications((current) => {
          const byId = new Map((response.items || []).map((item) => [
            item.id,
            dismissed.has(item.id)
              ? { ...item, read: true, acknowledged: true }
              : item,
          ]));
          const localOnly = current.filter(
            (item) => !byId.has(item.id) && !dismissed.has(item.id)
          );
          return [...byId.values(), ...localOnly]
            .sort((a, b) => b.createdAt - a.createdAt)
            .slice(0, MAX_NOTIFICATIONS);
        });
      })
      .catch(() => {
        /* API 暂时不可用时继续使用账号级本地缓存。 */
      });
    return () => {
      alive = false;
    };
  }, [storageKey]);

  useEffect(() => {
    const next = notifications.slice(0, MAX_NOTIFICATIONS);
    try {
      localStorage.setItem(storageKey, JSON.stringify(next));
    } catch {
      /* 隐私模式下无法持久化时，当前会话仍可正常使用。 */
    }
  }, [notifications, storageKey]);

  useEffect(() => {
    const syncFromStorage = (event: StorageEvent) => {
      if (event.key === storageKey) setNotifications(readStoredNotifications(storageKey));
    };
    window.addEventListener('storage', syncFromStorage);
    return () => window.removeEventListener('storage', syncFromStorage);
  }, [storageKey]);

  const notify = useCallback((input: NotificationInput) => {
    const category = input.category || 'general';
    if (dismissedRef.current.has(input.id)) return;
    if (
      !preferencesLoading
      && (
        (category === 'task_progress' && !accountPreferences.task_notifications)
        || (category === 'recent_event' && !accountPreferences.recent_event_notifications)
      )
    ) {
      return;
    }
    setNotifications((current) => {
      const existing = current.find((item) => item.id === input.id);
      if (existing) {
        return current.map((item) => item.id === input.id ? {
          ...item,
          title: input.title,
          description: input.description,
          type: input.type || item.type,
          category,
          href: input.href || item.href
        } : item);
      }
      return [{
        id: input.id,
        title: input.title,
        description: input.description,
        type: input.type || 'info',
        category,
        createdAt: input.createdAt || Date.now(),
        href: input.href,
        read: false,
        acknowledged: false
      }, ...current].slice(0, MAX_NOTIFICATIONS);
    });
    void post('/api/notifications/upsert', { ...input, category }).catch(() => undefined);
  }, [
    accountPreferences.recent_event_notifications,
    accountPreferences.task_notifications,
    preferencesLoading,
  ]);

  const acknowledge = useCallback((id: string) => {
    dismissedRef.current = new Set(dismissedRef.current).add(id);
    setDismissedIds(new Set(dismissedRef.current));
    setNotifications((current) => current.map((item) => (
      item.id === id ? { ...item, read: true, acknowledged: true } : item
    )));
    const source = notifications.find((item) => item.id === id);
    const ensureStored = source
      ? post('/api/notifications/upsert', {
        id: source.id,
        title: source.title,
        description: source.description,
        type: source.type,
        category: source.category,
        createdAt: source.createdAt,
        href: source.href,
      })
      : Promise.resolve();
    // 先确保通知已落库再确认，避免“首屏 upsert 尚未完成时点确认”的竞态。
    void ensureStored
      .then(() => post(`/api/notifications/${encodeURIComponent(id)}/acknowledge`, {}))
      .catch(() => undefined);
  }, [notifications]);

  const markRead = useCallback((id: string, read = true) => {
    setNotifications((current) => current.map((item) => (
      item.id === id ? { ...item, read } : item
    )));
    void post(`/api/notifications/${encodeURIComponent(id)}/read`, { read }).catch(() => undefined);
  }, []);

  const markAllRead = useCallback(() => {
    setNotifications((current) => current.map((item) => item.read ? item : { ...item, read: true }));
    void post('/api/notifications/read-all', {}).catch(() => undefined);
  }, []);

  const clearRead = useCallback(async () => {
    const response = await del<{ deleted: number; dismissed_ids?: string[] }>('/api/notifications/read');
    if (response.dismissed_ids) {
      dismissedRef.current = new Set([
        ...dismissedRef.current,
        ...response.dismissed_ids,
      ]);
      setDismissedIds(new Set(dismissedRef.current));
    }
    setNotifications((current) => current.filter((item) => !item.read));
    return Number(response.deleted || 0);
  }, []);

  const syncNews = useCallback(async () => {
    if (!preferencesLoading && !accountPreferences.recent_event_notifications) {
      return 0;
    }
    const response = await post<{ synced: number; items: AppNotification[] }>(
      '/api/notifications/sync-news',
      {}
    );
    setNotifications((current) => {
      const byId = new Map((response.items || []).map((item) => [item.id, item]));
      /* 服务端已是通知主数据；只保留尚未成功写库的本地未读项。 */
      current
        .filter((item) => !item.read && !byId.has(item.id))
        .forEach((item) => byId.set(item.id, item));
      return Array.from(byId.values())
        .sort((a, b) => b.createdAt - a.createdAt)
        .slice(0, MAX_NOTIFICATIONS);
    });
    return Number(response.synced || 0);
  }, [accountPreferences.recent_event_notifications, preferencesLoading]);

  const unreadCount = useMemo(
    () => notifications.reduce((count, item) => count + (item.read ? 0 : 1), 0),
    [notifications]
  );

  const isDismissed = useCallback((id: string) => dismissedIds.has(id), [dismissedIds]);

  const value = useMemo<NotificationContextValue>(() => ({
    notifications,
    unreadCount,
    dismissedIds,
    isDismissed,
    notify,
    acknowledge,
    markRead,
    markAllRead,
    clearRead,
    syncNews
  }), [
    notifications, unreadCount, dismissedIds, isDismissed, notify, acknowledge, markRead, markAllRead,
    clearRead, syncNews
  ]);

  return <NotificationContext.Provider value={value}>{children}</NotificationContext.Provider>;
}

export function useNotifications() {
  const value = useContext(NotificationContext);
  if (!value) throw new Error('useNotifications must be used inside NotificationProvider');
  return value;
}
