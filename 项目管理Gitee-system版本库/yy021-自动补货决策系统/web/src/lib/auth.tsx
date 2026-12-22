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
import { usePathname } from "next/navigation";
import {
  pagePermissionFor,
  portalLoginUrl,
  redirectToPortalLogin,
} from "./auth-client";
import type { PermissionLevel } from "./api";

export interface PortalUser {
  id: number;
  username: string;
  display_name: string | null;
  avatar_url: string | null;
  roles: string[];
  app_access: boolean;
  account_id: number;
  system_level: PermissionLevel;
  system_level_label: string;
  portal_is_admin: boolean;
  permissions: string[];
  permission_source: "local" | "portal_iam";
  portal_permission_codes: string[];
  first_seen_at: string | null;
  last_login_at: string | null;
  portal_home_url: string | null;
  startup_animation: {
    enabled: boolean;
    mode: "daily" | "session" | "always";
    style: "light" | "full";
    allow_skip: boolean;
  };
}

interface AuthContextValue {
  user: PortalUser | null;
  loading: boolean;
  error: string | null;
  loggedOut: boolean;
  can: (permission: string) => boolean;
  syncPortalAccount: () => void;
  logout: () => Promise<void>;
  logoutPortal: () => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

async function fetchMe(): Promise<PortalUser> {
  const response = await fetch("/api/auth/me", {
    cache: "no-store",
    credentials: "same-origin",
  });
  if (!response.ok) {
    const error = new Error(`HTTP ${response.status}`) as Error & { status?: number };
    error.status = response.status;
    throw error;
  }
  return response.json();
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<PortalUser | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [loggedOut, setLoggedOut] = useState(false);
  const loggedOutRef = useRef(false);

  useEffect(() => {
    let active = true;
    const refreshUser = async (showLoading: boolean) => {
      if (loggedOutRef.current) return;
      if (showLoading) setLoading(true);
      try {
        const nextUser = await fetchMe();
        if (!active) return;
        setUser(nextUser);
        setError(null);
        if (showLoading) setLoading(false);
      } catch (reason) {
        if (!active) return;
        const error = reason as Error & { status?: number };
        if (error.status === 401) {
          setUser(null);
          redirectToPortalLogin();
          return;
        }
        setError(error.message || "无法验证企业门户登录状态");
        if (showLoading) setLoading(false);
      }
    };

    const url = new URL(window.location.href);
    const checkedByPortal = url.searchParams.get("sso_checked") === "1";
    if (!checkedByPortal) {
      redirectToPortalLogin(`${url.pathname}${url.search}`);
      return () => {
        active = false;
      };
    }

    url.searchParams.delete("sso_checked");
    window.history.replaceState(null, "", `${url.pathname}${url.search}${url.hash}`);
    void refreshUser(true);

    const timer = window.setInterval(() => {
      if (document.hidden) return;
      void refreshUser(false);
    }, 300_000);

    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, []);

  const logout = useCallback(async () => {
    try {
      await fetch("/api/auth/logout", {
        method: "POST",
        credentials: "same-origin",
      });
    } finally {
      loggedOutRef.current = true;
      setUser(null);
      setLoggedOut(true);
    }
  }, []);

  const can = useCallback(
    (permission: string) => Boolean(user?.permissions.includes(permission)),
    [user],
  );
  const syncPortalAccount = useCallback(() => {
    const current = new URL(window.location.href);
    redirectToPortalLogin(`${current.pathname}${current.search}`);
  }, []);
  const logoutPortal = useCallback(() => {
    loggedOutRef.current = true;
    window.location.assign("/api/auth/logout/portal");
  }, []);

  const value = useMemo<AuthContextValue>(
    () => ({
      user,
      loading,
      error,
      loggedOut,
      can,
      syncPortalAccount,
      logout,
      logoutPortal,
    }),
    [can, error, loading, loggedOut, logout, logoutPortal, syncPortalAccount, user],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function AuthGate({ children }: { children: ReactNode }) {
  const { user, loading, error, loggedOut, can, logout, logoutPortal } = useAuth();
  const pathname = usePathname();

  if (loading) return null;

  if (loggedOut) {
    return (
      <div className="fixed inset-0 z-[100000] flex items-center justify-center p-6" style={{ backgroundColor: "#0f1419" }}>
        <div className="w-full max-w-sm rounded-xl border border-white/10 bg-white/5 p-7 text-center">
          <h1 className="text-lg font-semibold text-white">已退出本系统</h1>
          <p className="mt-2 text-sm text-white/60">
            本系统登录状态已清除，企业门户会话仍然保留。
          </p>
          <a
            href={portalLoginUrl(pathname || "/dashboard")}
            className="mt-6 inline-flex rounded-lg bg-blue-600 px-5 py-2.5 text-sm font-medium text-white hover:bg-blue-500"
          >
            重新登录本系统
          </a>
          <button
            type="button"
            onClick={logoutPortal}
            className="mt-3 block w-full rounded-lg border border-white/15 px-5 py-2.5 text-sm text-white/70 hover:bg-white/5"
          >
            同时退出门户
          </button>
        </div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="fixed inset-0 z-[100000] flex items-center justify-center p-6" style={{ backgroundColor: "#0f1419" }}>
        <div className="w-full max-w-md rounded-xl border border-red-400/20 bg-white/5 p-7 text-center">
          <h1 className="text-lg font-semibold text-white">企业门户认证暂不可用</h1>
          <p className="mt-2 text-sm text-white/60">{error}</p>
          <button
            type="button"
            onClick={() => window.location.reload()}
            className="mt-6 rounded-lg bg-blue-600 px-5 py-2.5 text-sm font-medium text-white hover:bg-blue-500"
          >
            重新验证
          </button>
        </div>
      </div>
    );
  }

  if (user && !user.app_access) {
    return (
      <div className="fixed inset-0 z-[100000] flex items-center justify-center p-6" style={{ backgroundColor: "#0f1419" }}>
        <div className="w-full max-w-md rounded-xl border border-amber-400/20 bg-white/5 p-7 text-center">
          <h1 className="text-5xl font-bold tracking-widest text-white">404</h1>
          <p className="mt-4 text-base font-semibold text-white">页面不存在或您无权访问</p>
          <p className="mt-2 text-sm text-white/60">请联系管理员授权</p>
          <p className="mt-3 text-xs text-white/35">当前账号：{user.username}</p>
          <button
            type="button"
            onClick={() => void logout()}
            className="mt-6 rounded-lg bg-slate-600 px-5 py-2.5 text-sm font-medium text-white hover:bg-slate-500"
          >
            退出本系统
          </button>
        </div>
      </div>
    );
  }

  const pagePermission = pagePermissionFor(pathname);
  if (user && pagePermission && !can(pagePermission)) {
    return (
      <div className="fixed inset-0 z-[100000] flex items-center justify-center p-6" style={{ backgroundColor: "#0f1419" }}>
        <div className="w-full max-w-md rounded-xl border border-amber-400/20 bg-white/5 p-7 text-center">
          <h1 className="text-5xl font-bold tracking-widest text-white">404</h1>
          <p className="mt-4 text-base font-semibold text-white">页面不存在或您无权访问</p>
          <p className="mt-2 text-sm text-white/60">请联系管理员授权</p>
          <p className="mt-3 text-xs text-white/35">
            当前身份：{user.system_level_label} · {user.username}
          </p>
        </div>
      </div>
    );
  }

  return user ? <>{children}</> : null;
}

export function useAuth(): AuthContextValue {
  const value = useContext(AuthContext);
  if (!value) throw new Error("useAuth 必须在 AuthProvider 内使用");
  return value;
}
