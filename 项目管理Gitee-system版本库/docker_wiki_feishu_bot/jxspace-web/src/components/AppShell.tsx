"use client";

import { usePathname } from "next/navigation";
import { useEffect, useRef, useState } from "react";

import LoadingCover from "@/components/LoadingCover";
import NavSidebar from "@/components/NavSidebar";
import PortalHeader from "@/components/PortalHeader";
import type { SessionUser } from "@/lib/portal-sso";

interface MaintenanceState {
  active: boolean;
  message: string;
  reason: string;
  started_at: string;
}

export default function AppShell({
  user,
  children,
}: {
  user: SessionUser | null;
  children: React.ReactNode;
}) {
  const pathname = usePathname();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [maintenance, setMaintenance] =
    useState<MaintenanceState | null>(null);
  const maintenanceWasActive = useRef(false);

  useEffect(() => {
    setMobileOpen(false);
  }, [pathname]);

  useEffect(() => {
    const originalFetch = window.fetch;
    let redirecting = false;

    window.fetch = async (...args) => {
      const response = await originalFetch(...args);
      const input = args[0];
      const rawUrl =
        typeof input === "string"
          ? input
          : input instanceof URL
            ? input.href
            : input.url;
      let sameOrigin = false;
      try {
        sameOrigin =
          new URL(rawUrl, window.location.origin).origin ===
          window.location.origin;
      } catch {
        sameOrigin = false;
      }
      if (
        !redirecting &&
        sameOrigin &&
        response.status === 401 &&
        response.headers.get("X-JXSpace-Reauth-Required") === "1"
      ) {
        redirecting = true;
        const current =
          window.location.pathname +
          window.location.search +
          window.location.hash;
        window.location.replace(
          `/api/auth/sso-redirect?path=${encodeURIComponent(current)}`,
        );
      }
      return response;
    };

    return () => {
      window.fetch = originalFetch;
    };
  }, []);

  useEffect(() => {
    let cancelled = false;
    let timer: number | undefined;

    async function checkMaintenance() {
      try {
        const response = await fetch("/api/system/maintenance", {
          cache: "no-store",
        });
        const data = response.ok
          ? ((await response.json()) as MaintenanceState)
          : { active: false, message: "", reason: "", started_at: "" };
        if (cancelled) return;
        if (maintenanceWasActive.current && !data.active) {
          window.location.reload();
          return;
        }
        maintenanceWasActive.current = data.active;
        setMaintenance(data);
        timer = window.setTimeout(
          () => void checkMaintenance(),
          data.active ? 2000 : 10_000,
        );
      } catch {
        if (!cancelled) {
          timer = window.setTimeout(
            () => void checkMaintenance(),
            3000,
          );
        }
      }
    }

    void checkMaintenance();
    return () => {
      cancelled = true;
      if (timer) window.clearTimeout(timer);
    };
  }, []);

  if (maintenance?.active) {
    return (
      <div
        className="flex min-h-screen items-center justify-center p-6"
        style={{ backgroundColor: "var(--bg-primary)" }}
      >
        <div
          className="w-full max-w-lg rounded-2xl p-8 text-center"
          style={{
            backgroundColor: "var(--bg-secondary)",
            border: "1px solid var(--border-color)",
            boxShadow: "var(--card-shadow)",
          }}
        >
          <div
            className="mx-auto mb-5 h-10 w-10 animate-spin rounded-full border-4 border-t-transparent"
            style={{ borderColor: "var(--accent-blue)", borderTopColor: "transparent" }}
          />
          <h1
            className="text-xl font-semibold"
            style={{ color: "var(--text-primary)" }}
          >
            正在重建 JXSpace 页面
          </h1>
          <p
            className="mt-3 text-sm leading-6"
            style={{ color: "var(--text-secondary)" }}
          >
            {maintenance.message || "平台正在部署新的应用页面，请稍候…"}
          </p>
          <p
            className="mt-2 text-xs"
            style={{ color: "var(--text-tertiary)" }}
          >
            完成后页面会自动刷新，无需手动操作。
          </p>
        </div>
      </div>
    );
  }

  if (pathname === "/login") {
    return <div className="portal-standalone">{children}</div>;
  }

  return (
    <div className="portal-shell">
      <LoadingCover
        displayName={user?.displayName}
        username={user?.username}
        roles={user?.roles}
      />
      <NavSidebar
        mobileOpen={mobileOpen}
        onClose={() => setMobileOpen(false)}
      />
      {mobileOpen ? (
        <button
          type="button"
          className="portal-mobile-backdrop lg:hidden"
          aria-label="关闭导航"
          onClick={() => setMobileOpen(false)}
        />
      ) : null}
      <main className="portal-main">
        <PortalHeader user={user} onOpenMobile={() => setMobileOpen(true)} />
        <div className="portal-content">{children}</div>
      </main>
    </div>
  );
}
