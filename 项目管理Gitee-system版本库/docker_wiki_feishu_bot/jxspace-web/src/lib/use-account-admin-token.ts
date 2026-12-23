"use client";

import { useCallback, useEffect, useRef, useState } from "react";

const STORAGE_PREFIX = "jxspace:plugin-admin-token:v1:";

interface AccountUser {
  portalUid?: number | string | null;
  username?: string;
  tenantId?: number | string | null;
  tenantCode?: string | null;
}

function accountKey(user: AccountUser) {
  const uid = String(user.portalUid ?? "").trim();
  const username = String(user.username ?? "").trim();
  const tenantId = String(user.tenantId ?? "").trim();
  const tenantCode = String(user.tenantCode ?? "").trim();
  const account = uid || username;
  const tenant = tenantId || tenantCode;
  if (!account) return "";
  return `${STORAGE_PREFIX}${encodeURIComponent(tenant || "default")}:${encodeURIComponent(account)}`;
}

function readStoredToken(key: string) {
  try {
    return window.localStorage.getItem(key)?.trim() || "";
  } catch {
    return "";
  }
}

function writeStoredToken(key: string, token: string) {
  try {
    if (token) {
      window.localStorage.setItem(key, token);
    } else {
      window.localStorage.removeItem(key);
    }
  } catch {
    // 浏览器禁用本地存储时仍允许当前页面使用 Token。
  }
}

export function useAccountAdminToken(): [
  string,
  (value: string) => void,
] {
  const [token, setTokenState] = useState("");
  const accountKeyRef = useRef("");
  const tokenRef = useRef("");

  const setToken = useCallback((value: string) => {
    const clean = value.trim();
    tokenRef.current = clean;
    setTokenState(clean);
    if (accountKeyRef.current) {
      writeStoredToken(accountKeyRef.current, clean);
    }
  }, []);

  useEffect(() => {
    let cancelled = false;
    async function hydrate() {
      const response = await fetch("/api/auth/me", {
        cache: "no-store",
      });
      if (!response.ok) return;
      const payload = (await response.json()) as { user?: AccountUser };
      const key = accountKey(payload.user || {});
      if (!key || cancelled) return;

      accountKeyRef.current = key;
      const stored = readStoredToken(key);
      const current = tokenRef.current || stored;
      tokenRef.current = current;
      setTokenState(current);
      if (current && current !== stored) {
        writeStoredToken(key, current);
      }
    }

    void hydrate().catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, []);

  return [token, setToken];
}
