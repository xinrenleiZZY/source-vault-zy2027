"use client";

import { useEffect, useState } from "react";

export function useAuthPermissions() {
  const [permissions, setPermissions] = useState<string[] | null>(null);

  useEffect(() => {
    let cancelled = false;
    fetch("/api/auth/me", { cache: "no-store" })
      .then(async (response) => {
        if (!response.ok) return null;
        return (await response.json().catch(() => null)) as {
          permissions?: unknown;
        } | null;
      })
      .then((payload) => {
        if (cancelled) return;
        setPermissions(
          Array.isArray(payload?.permissions)
            ? payload.permissions.map(String)
            : [],
        );
      })
      .catch(() => {
        if (!cancelled) setPermissions([]);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const can = (code: string) =>
    Boolean(
      permissions &&
        (permissions.includes("*") || permissions.includes(code)),
    );

  return {
    ready: permissions !== null,
    can,
  };
}
