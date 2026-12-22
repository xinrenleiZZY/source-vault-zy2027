/**
 * Portal authentication state.
 *
 * Access tokens live only in this tab's memory. Refresh tokens and the
 * non-sensitive portal_session marker are HttpOnly cookies written by the API.
 * No authorization decision is made from a readable cookie.
 */
import type { MeResponse } from "./types";

export const TOKEN_COOKIE_KEY = "jwt_token"; // legacy name retained for imports
export const SESSION_COOKIE_KEY = "portal_session";
export const THEME_STORAGE_KEY = "portal-theme";
export const ME_CACHE_KEY = "portal-me";
export const AUTH_SPLASH_AT_KEY = "portal-auth-splash-at";
export const AUTH_PROFILE_KEY = "portal-auth-profile";
export const AUTH_SPLASH_INTERVAL_MS = 60 * 60 * 1000;

const rawBase = process.env.NEXT_PUBLIC_API_BASE_URL;
const API_BASE_URL =
  typeof rawBase === "string" && rawBase.trim() !== "" ? rawBase : "";

let accessToken: string | null = null;
let accessTokenExpiresAt = 0;
let refreshPromise: Promise<string | null> | null = null;
let broadcastChannel: BroadcastChannel | null = null;

if (typeof window !== "undefined" && "BroadcastChannel" in window) {
  try {
    broadcastChannel = new BroadcastChannel("portal-auth");
    broadcastChannel.onmessage = (event: MessageEvent) => {
      const data = event.data as { type?: string; token?: string; expiresIn?: number };
      if (data?.type === "access" && data.token) {
        applyToken(data.token, Number(data.expiresIn) || 30 * 60, false);
      } else if (data?.type === "logout") {
        accessToken = null;
        accessTokenExpiresAt = 0;
        try {
          localStorage.removeItem(ME_CACHE_KEY);
        } catch {
          /* ignore */
        }
      } else if (data?.type === "context") {
        try {
          localStorage.removeItem(ME_CACHE_KEY);
        } catch {
          /* ignore */
        }
      }
    };
  } catch {
    broadcastChannel = null;
  }
}

function applyToken(token: string, expiresInSeconds: number, broadcast: boolean): void {
  accessToken = token;
  accessTokenExpiresAt = Date.now() + Math.max(1, expiresInSeconds) * 1000;
  if (broadcast && broadcastChannel) {
    broadcastChannel.postMessage({
      type: "access",
      token,
      expiresIn: expiresInSeconds,
    });
  }
}

export function setToken(token: string, expiresInSeconds: number = 30 * 60): void {
  applyToken(token, expiresInSeconds, true);
}

export function getToken(): string | null {
  if (!accessToken) return null;
  if (Date.now() + 2_000 >= accessTokenExpiresAt) {
    accessToken = null;
    accessTokenExpiresAt = 0;
    return null;
  }
  return accessToken;
}

export function removeToken(): void {
  accessToken = null;
  accessTokenExpiresAt = 0;
  clearAuthProfile();
  try {
    localStorage.removeItem(ME_CACHE_KEY);
  } catch {
    /* ignore */
  }
  broadcastChannel?.postMessage({ type: "logout" });
}

export function clearCachedMe(broadcast: boolean = true): void {
  try {
    localStorage.removeItem(ME_CACHE_KEY);
  } catch {
    /* ignore */
  }
  if (broadcast) broadcastChannel?.postMessage({ type: "context" });
}

async function doRefresh(attempt = 0): Promise<string | null> {
  try {
    const response = await fetch(`${API_BASE_URL}/api/v1/iam/auth/refresh`, {
      method: "POST",
      credentials: "include",
      cache: "no-store",
      headers: { Accept: "application/json" },
    });
    if (response.status === 409) {
      if (attempt >= 8) return null;
      const retryAfter = Number(response.headers.get("Retry-After") || "0");
      await new Promise((resolve) =>
        setTimeout(resolve, Math.max(100, Math.min(retryAfter * 1000, 1000)))
      );
      const shared = getToken();
      if (shared) return shared;
      return doRefresh(attempt + 1);
    }
    if (!response.ok) {
      removeToken();
      return null;
    }
    const data = (await response.json()) as {
      access_token?: string;
      expires_in?: number;
    };
    if (!data.access_token) {
      removeToken();
      return null;
    }
    setToken(data.access_token, Number(data.expires_in) || 30 * 60);
    return data.access_token;
  } catch {
    removeToken();
    return null;
  }
}

/**
 * Refresh with a per-tab promise and, where supported, a cross-tab Web Lock.
 * The backend's short grace window handles a tab that arrives just after
 * another tab has rotated the refresh cookie.
 */
export async function refreshAccessToken(force = false): Promise<string | null> {
  if (!force) {
    const current = getToken();
    if (current) return current;
  }
  if (refreshPromise) return refreshPromise;

  const locks = (navigator as Navigator & {
    locks?: { request: <T>(name: string, callback: () => Promise<T>) => Promise<T> };
  }).locks;
  const lockedRefresh = async (): Promise<string | null> => getToken() || doRefresh();
  const refreshOperation: Promise<string | null> = locks
    ? locks.request<string | null>("portal-iam-refresh", lockedRefresh)
    : doRefresh();
  refreshPromise = refreshOperation.finally(() => {
    refreshPromise = null;
  });
  return refreshPromise;
}

export async function ensureAccessToken(): Promise<string | null> {
  return getToken() || refreshAccessToken();
}

export function parseJwt(token: string | null | undefined): JwtPayload | null {
  if (!token) return null;
  try {
    const base64Url = token.split(".")[1];
    if (!base64Url) return null;
    const base64 = base64Url.replace(/-/g, "+").replace(/_/g, "/");
    const padded = base64 + "=".repeat((4 - (base64.length % 4)) % 4);
    const jsonPayload =
      typeof atob === "function"
        ? atob(padded)
        : Buffer.from(padded, "base64").toString("utf-8");
    return JSON.parse(jsonPayload) as JwtPayload;
  } catch {
    return null;
  }
}

export interface JwtPayload {
  sub: string;
  user_id?: number | null;
  uid?: number;
  roles: string[];
  tid?: number;
  pv?: number;
  must_change_password?: boolean;
  sid?: string;
  exp: number;
}

export function isTokenExpired(payload: JwtPayload | null): boolean {
  if (!payload) return true;
  return Math.floor(Date.now() / 1000) + 30 >= (payload.exp || 0);
}

export function hasRole(roles: string[] | undefined, target: string): boolean {
  return Array.isArray(roles) && roles.includes(target);
}

export function isAdmin(roles?: string[] | null): boolean {
  return hasRole(roles ?? [], "admin");
}

export function isGm(roles?: string[] | null): boolean {
  return hasRole(roles ?? [], "gm");
}

export function isAdminOrGm(roles?: string[] | null): boolean {
  return isAdmin(roles) || isGm(roles);
}

export function hasPermission(permissions: string[] | undefined, target: string): boolean {
  if (!Array.isArray(permissions)) return false;
  return permissions.some((permission) => {
    if (permission === "*" || permission === target) return true;
    const left = permission.split(":");
    const right = target.split(":");
    return left.length === right.length && left.every((value, index) => value === "*" || value === right[index]);
  });
}

export function cacheMe(me: MeResponse, ttlMs: number = 60_000): void {
  try {
    localStorage.setItem(
      ME_CACHE_KEY,
      JSON.stringify({ me: { ...me, avatar_url: me.avatar_url ?? null }, ts: Date.now() + ttlMs })
    );
  } catch {
    /* ignore */
  }
}

export function getCachedMe(): MeResponse | null {
  try {
    const raw = localStorage.getItem(ME_CACHE_KEY);
    if (!raw) return null;
    const obj = JSON.parse(raw) as { me: MeResponse; ts: number };
    if (Date.now() > obj.ts) {
      localStorage.removeItem(ME_CACHE_KEY);
      return null;
    }
    return obj.me;
  } catch {
    return null;
  }
}

export function shouldShowAuthSplash(): boolean {
  if (typeof window === "undefined") return false;
  try {
    const lastShown = Number(localStorage.getItem(AUTH_SPLASH_AT_KEY) || 0);
    return (
      !Number.isFinite(lastShown) ||
      lastShown <= 0 ||
      Date.now() - lastShown >= AUTH_SPLASH_INTERVAL_MS
    );
  } catch {
    return true;
  }
}

export function markAuthSplashShown(): void {
  if (typeof window === "undefined") return;
  try {
    localStorage.setItem(AUTH_SPLASH_AT_KEY, String(Date.now()));
  } catch {
    /* ignore */
  }
}

export function cacheAuthProfile(me: MeResponse): void {
  if (typeof window === "undefined") return;
  try {
    localStorage.setItem(
      AUTH_PROFILE_KEY,
      JSON.stringify({ me, expiresAt: Date.now() + AUTH_SPLASH_INTERVAL_MS })
    );
  } catch {
    /* ignore */
  }
}

export function getCachedAuthProfile(): MeResponse | null {
  if (typeof window === "undefined") return null;
  try {
    const raw = localStorage.getItem(AUTH_PROFILE_KEY);
    if (!raw) return null;
    const stored = JSON.parse(raw) as { me: MeResponse; expiresAt: number };
    if (!stored.expiresAt || Date.now() >= stored.expiresAt) {
      localStorage.removeItem(AUTH_PROFILE_KEY);
      return null;
    }
    return stored.me;
  } catch {
    return null;
  }
}

export function clearAuthProfile(): void {
  if (typeof window === "undefined") return;
  try {
    localStorage.removeItem(AUTH_PROFILE_KEY);
  } catch {
    /* ignore */
  }
}

export type ThemePref = "light" | "dark";

export function getThemePref(): ThemePref {
  if (typeof window === "undefined") return "light";
  try {
    const saved = localStorage.getItem(THEME_STORAGE_KEY);
    if (saved === "light" || saved === "dark") return saved;
  } catch {
    /* ignore */
  }
  return window.matchMedia?.("(prefers-color-scheme: dark)").matches
    ? "dark"
    : "light";
}

export function saveThemePref(pref: ThemePref): void {
  if (typeof window === "undefined") return;
  try {
    localStorage.setItem(THEME_STORAGE_KEY, pref);
  } catch {
    /* ignore */
  }
}
