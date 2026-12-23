"use client";

import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";

import LoadingCover from "@/components/LoadingCover";
import NavSidebar from "@/components/NavSidebar";
import PortalHeader from "@/components/PortalHeader";
import type { SessionUser } from "@/lib/portal-sso";

export default function AppShell({
  user,
  children,
}: {
  user: SessionUser | null;
  children: React.ReactNode;
}) {
  const pathname = usePathname();
  const [mobileOpen, setMobileOpen] = useState(false);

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
