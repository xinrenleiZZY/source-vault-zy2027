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

  if (pathname === "/login") {
    return <div className="portal-standalone">{children}</div>;
  }

  return (
    <div className="portal-shell">
      <LoadingCover
        displayName={user?.displayName}
        username={user?.username}
        roles={user?.roles}
        permissionCount={user?.permissions.length || 0}
      />
      <NavSidebar
        permissions={user?.permissions || []}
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
