"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
} from "react";

import { API_BASE_URL } from "@/lib/api";
import {
  cacheAuthProfile,
  clearAuthProfile,
  ensureAccessToken,
} from "@/lib/auth";
import type {
  AppInfo,
  MeResponse,
  PortalSecurityNotice,
  TenantMembership,
} from "@/lib/types";

export interface PortalBootstrap {
  me: MeResponse;
  tenants: TenantMembership[];
  apps: AppInfo[];
  unread_notifications: number;
  security_notices?: PortalSecurityNotice[];
}

interface PortalAuthContextValue {
  me: MeResponse | null;
  tenants: TenantMembership[];
  apps: AppInfo[];
  unreadNotifications: number;
  securityNotices: PortalSecurityNotice[];
  ready: boolean;
  error: string | null;
  unauthorized: boolean;
  refresh: () => Promise<void>;
  setUnreadNotifications: (count: number) => void;
}

const PortalAuthContext = createContext<PortalAuthContextValue | null>(null);

export function PortalAuthProvider({ children }: { children: React.ReactNode }) {
  const [me, setMe] = useState<MeResponse | null>(null);
  const [tenants, setTenants] = useState<TenantMembership[]>([]);
  const [apps, setApps] = useState<AppInfo[]>([]);
  const [unreadNotifications, setUnreadNotifications] = useState(0);
  const [securityNotices, setSecurityNotices] = useState<PortalSecurityNotice[]>([]);
  const [ready, setReady] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [unauthorized, setUnauthorized] = useState(false);

  const refresh = useCallback(async () => {
    setError(null);
    setUnauthorized(false);
    try {
      const token = await ensureAccessToken();
      if (!token) {
        clearAuthProfile();
        setUnauthorized(true);
        setError("登录已失效，请重新登录");
        return;
      }
      const response = await fetch(`${API_BASE_URL}/api/portal/bootstrap`, {
        headers: {
          Accept: "application/json",
          Authorization: `Bearer ${token}`,
        },
        credentials: "include",
        cache: "no-store",
      });
      if (response.status === 428) {
        const contextResponse = await fetch(
          `${API_BASE_URL}/api/portal/password-change-context`,
          {
            headers: {
              Accept: "application/json",
              Authorization: `Bearer ${token}`,
            },
            credentials: "include",
            cache: "no-store",
          }
        );
        if (!contextResponse.ok) {
          throw new Error(
            `密码修改上下文读取失败（HTTP ${contextResponse.status}）`
          );
        }
        const context = (await contextResponse.json()) as {
          me: MeResponse;
          security_notices?: PortalSecurityNotice[];
        };
        setMe(context.me);
        setTenants([]);
        setApps([]);
        setUnreadNotifications(0);
        setSecurityNotices(context.security_notices || []);
        cacheAuthProfile(context.me);
        setReady(true);
        return;
      }
      if (response.status === 401 || response.status === 403) {
        clearAuthProfile();
        setUnauthorized(true);
        setError("登录已失效，请重新登录");
        return;
      }
      if (!response.ok) {
        throw new Error(`门户初始化失败（HTTP ${response.status}）`);
      }
      const data = (await response.json()) as PortalBootstrap;
      setMe(data.me);
      setTenants(data.tenants || []);
      setApps(data.apps || []);
      setUnreadNotifications(Number(data.unread_notifications) || 0);
      setSecurityNotices(data.security_notices || []);
      cacheAuthProfile(data.me);
      setReady(true);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "门户初始化失败");
    }
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  const value = useMemo<PortalAuthContextValue>(
    () => ({
      me,
      tenants,
      apps,
      unreadNotifications,
      securityNotices,
      ready,
      error,
      unauthorized,
      refresh,
      setUnreadNotifications,
    }),
    [
      me,
      tenants,
      apps,
      unreadNotifications,
      securityNotices,
      ready,
      error,
      unauthorized,
      refresh,
    ]
  );

  return (
    <PortalAuthContext.Provider value={value}>
      {children}
    </PortalAuthContext.Provider>
  );
}

export function usePortalAuth(): PortalAuthContextValue {
  const context = useContext(PortalAuthContext);
  if (!context) {
    throw new Error("usePortalAuth must be used within PortalAuthProvider");
  }
  return context;
}
