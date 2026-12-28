"use client";

import { usePathname } from "next/navigation";
import { useEffect } from "react";

import { api } from "@/lib/api";

const SESSION_KEY = "portal_presence_session";
const HEARTBEAT_INTERVAL_MS = 10 * 60_000;

function getSessionId(): string {
  if (typeof window === "undefined") return "";
  const existing = window.sessionStorage.getItem(SESSION_KEY);
  if (existing) return existing;
  const next =
    typeof crypto !== "undefined" && "randomUUID" in crypto
      ? crypto.randomUUID()
      : `web-${Date.now()}-${Math.random().toString(36).slice(2)}`;
  window.sessionStorage.setItem(SESSION_KEY, next);
  return next;
}

export default function PortalTelemetry() {
  const pathname = usePathname();

  useEffect(() => {
    const sessionId = getSessionId();
    if (!sessionId) return;
    let alive = true;

    const beat = (recordVisit: boolean) => {
      if (!alive) return;
      if (document.visibilityState !== "visible") return;
      void api
        .post("/api/analytics/presence", {
          session_id: sessionId,
          path: pathname || "/dashboard/home",
          record_visit: recordVisit,
        })
        .catch(() => undefined);
    };

    beat(true);
    const timer = window.setInterval(() => beat(false), HEARTBEAT_INTERVAL_MS);
    const onVisibility = () => {
      if (document.visibilityState === "visible") beat(false);
    };
    document.addEventListener("visibilitychange", onVisibility);
    return () => {
      alive = false;
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", onVisibility);
    };
  }, [pathname]);

  return null;
}
