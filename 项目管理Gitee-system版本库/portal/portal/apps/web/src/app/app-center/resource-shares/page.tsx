"use client";

import { Suspense, useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { Blocks, Loader2, Monitor, Share2 } from "lucide-react";

import { api } from "@/lib/api";
import { hasPermission } from "@/lib/auth";
import { usePortalAuth } from "@/components/PortalAuthProvider";
import ResourceSharingPanel from "@/components/ResourceSharingPanel";
import type { AppInfo, Role, VMInfo } from "@/lib/types";

type ShareTab = "apps" | "vms";

function normalizeTab(
  value: string | null,
  canApps: boolean,
  canVms: boolean,
): ShareTab {
  if (value === "vms" && canVms) return "vms";
  if (value === "apps" && canApps) return "apps";
  return canApps ? "apps" : "vms";
}

export default function ResourceSharesPage() {
  return (
    <Suspense
      fallback={
        <div
          className="panel hud p-10 text-center"
          style={{ color: "var(--text-muted)" }}
        >
          <Loader2 className="w-5 h-5 inline mr-2 animate-spin" />
          正在加载共享管理…
        </div>
      }
    >
      <ResourceSharesContent />
    </Suspense>
  );
}

function ResourceSharesContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const { me } = usePortalAuth();
  const permissions = me?.permissions || [];

  const canAppManage = hasPermission(permissions, "portal:app:manage");
  const canVMManage = hasPermission(permissions, "portal:vm:manage");
  const canAppShare =
    canAppManage && hasPermission(permissions, "portal:app:share");
  const canVMShare =
    canVMManage && hasPermission(permissions, "portal:vm:share");
  const canAppGrant = hasPermission(permissions, "portal:app:grant");
  const canVMGrant = hasPermission(permissions, "portal:vm:grant");
  const canApps = canAppShare || canAppGrant;
  const canVms = canVMShare || canVMGrant;
  const [tab, setTab] = useState<ShareTab>(
    normalizeTab(searchParams.get("tab"), canApps, canVms),
  );
  const [apps, setApps] = useState<AppInfo[]>([]);
  const [vms, setVms] = useState<VMInfo[]>([]);
  const [appRoles, setAppRoles] = useState<Role[]>([]);
  const [vmRoles, setVMRoles] = useState<Role[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    setTab(normalizeTab(searchParams.get("tab"), canApps, canVms));
  }, [searchParams, canApps, canVms]);

  const load = async () => {
    try {
      const [
        ownedApps,
        ownedVMs,
        currentAppRoles,
        currentVMRoles,
      ] = await Promise.all([
        canAppManage
          ? api.get<AppInfo[]>("/api/apps/all")
          : Promise.resolve([]),
        canVMManage
          ? api.get<VMInfo[]>("/api/vms/all")
          : Promise.resolve([]),
        canAppManage || canAppGrant
          ? api.get<Role[]>("/api/resource-shares/local-roles?resource_type=app")
          : Promise.resolve([]),
        canVMManage || canVMGrant
          ? api.get<Role[]>("/api/resource-shares/local-roles?resource_type=vm")
          : Promise.resolve([]),
      ]);
      setApps(ownedApps);
      setVms(ownedVMs);
      setAppRoles(currentAppRoles);
      setVMRoles(currentVMRoles);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void load();
    // Permissions are established by AuthGuard before this page renders.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [canAppManage, canVMManage, canAppGrant, canVMGrant]);

  const switchTab = (next: ShareTab) => {
    setTab(next);
    router.replace(`/app-center/resource-shares?tab=${next}`, { scroll: false });
  };

  return (
    <div className="space-y-5 animate-fade-in">
      <div>
        <h1 className="page-title">共享管理</h1>
        <div className="page-subtitle">
          统一查看应用和虚拟机的共享记录，处理接收请求并配置本租户角色范围。
        </div>
      </div>

      <div className="panel hud p-1.5">
        <div
          className="flex flex-wrap gap-1.5"
          role="tablist"
          aria-label="共享资源类型"
        >
          {canApps && (
            <button
              type="button"
              role="tab"
              aria-selected={tab === "apps"}
              className={`btn-ghost !px-4 !py-2 text-sm ${tab === "apps" ? "!text-white" : ""}`}
              style={
                tab === "apps"
                  ? { background: "var(--accent-gradient)", borderColor: "transparent" }
                  : undefined
              }
              onClick={() => switchTab("apps")}
            >
              <Blocks className="w-4 h-4" />
              应用共享
            </button>
          )}
          {canVms && (
            <button
              type="button"
              role="tab"
              aria-selected={tab === "vms"}
              className={`btn-ghost !px-4 !py-2 text-sm ${tab === "vms" ? "!text-white" : ""}`}
              style={
                tab === "vms"
                  ? { background: "var(--accent-gradient)", borderColor: "transparent" }
                  : undefined
              }
              onClick={() => switchTab("vms")}
            >
              <Monitor className="w-4 h-4" />
              虚拟机共享
            </button>
          )}
        </div>
      </div>

      <div role="tabpanel">
        {loading ? (
          <div
            className="panel hud p-10 text-center"
            style={{ color: "var(--text-muted)" }}
          >
            <Loader2 className="w-5 h-5 inline mr-2 animate-spin" />
            正在加载共享记录…
          </div>
        ) : tab === "apps" && canApps ? (
          <ResourceSharingPanel
            resourceType="app"
            resourceLabel="应用"
            ownedResources={apps.map((item) => ({ id: item.id, name: item.name }))}
            roles={appRoles}
            canShare={canAppShare}
            canGrant={canAppGrant}
            onChanged={load}
          />
        ) : canVms ? (
          <ResourceSharingPanel
            resourceType="vm"
            resourceLabel="虚拟机"
            ownedResources={vms.map((item) => ({ id: item.id, name: item.name }))}
            roles={vmRoles}
            canShare={canVMShare}
            canGrant={canVMGrant}
            onChanged={load}
          />
        ) : (
          <div className="panel hud p-10 text-center" style={{ color: "var(--text-muted)" }}>
            <Share2 className="w-8 h-8 mx-auto mb-2 opacity-50" />
            当前账号没有共享管理权限
          </div>
        )}
      </div>
    </div>
  );
}
