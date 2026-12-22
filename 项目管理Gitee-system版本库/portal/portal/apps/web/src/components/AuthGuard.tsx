"use client";

/**
 * Client route gate. Access is memory-only, so every fresh page load asks the
 * backend to rotate/read the HttpOnly refresh cookie and load the current
 * database-backed role/permission certificate before rendering content.
 */
import { useEffect } from "react";
import { usePathname } from "next/navigation";
import { ShieldCheck } from "lucide-react";
import { hasPermission } from "@/lib/auth";
import type { MeResponse } from "@/lib/types";
import BrandLogo from "@/components/BrandLogo";
import { useBrand } from "@/components/BrandProvider";
import { usePortalAuth } from "@/components/PortalAuthProvider";

type AccessStage = "session" | "identity" | "entitlements" | "ready" | "error";

const STAGE_META: Record<
  AccessStage,
  { title: string; eyebrow: string; note: string; progress: number }
> = {
  session: {
    title: "正在恢复安全会话",
    eyebrow: "RESTORING PORTAL SESSION",
    note: "验证当前浏览器的加密会话与访问凭据",
    progress: 18,
  },
  identity: {
    title: "正在核验身份",
    eyebrow: "IDENTITY VERIFICATION",
    note: "匹配账号、租户与数据库中的身份记录",
    progress: 46,
  },
  entitlements: {
    title: "正在读取权限权证",
    eyebrow: "LOADING ACCESS CERTIFICATE",
    note: "从权限中心装载角色、权限点与资源范围",
    progress: 78,
  },
  ready: {
    title: "读取完毕 · 核验通过",
    eyebrow: "ACCESS CERTIFICATE VERIFIED",
    note: "权限权证已装载，正在进入统一门户",
    progress: 100,
  },
  error: {
    title: "权证核验未完成",
    eyebrow: "VERIFICATION INTERRUPTED",
    note: "安全会话已失效或权限服务暂时不可用",
    progress: 100,
  },
};

const STAGE_RANK: Record<AccessStage, number> = {
  session: 0,
  identity: 1,
  entitlements: 2,
  ready: 3,
  error: -1,
};

const ACCESS_STEPS = [
  { code: "01", label: "安全会话恢复" },
  { code: "02", label: "身份与角色核验" },
  { code: "03", label: "权限权证装载" },
] as const;

function requiredPermission(pathname: string): string | null {
  if (pathname === "/dashboard") return "portal:analytics:read";
  if (pathname === "/app-center/search") return "portal:search:read";
  if (pathname === "/agent" || pathname.startsWith("/agent/")) {
    return "portal:search:read";
  }
  if (pathname === "/app-center/apps" || /^\/apps\/\d+$/.test(pathname)) {
    return "portal:app:read";
  }
  if (pathname === "/app-center/manage-apps") return "portal:app:manage";
  if (pathname === "/app-center/vms") return "portal:vm:read";
  if (pathname === "/app-center/manage-vms") return "portal:vm:manage";
  if (pathname === "/permissions/users") {
    return "iam:user:read";
  }
  if (pathname === "/organization/employees") return "iam:employee:read";
  if (pathname === "/permissions/roles") return "iam:role:read";
  if (pathname === "/permissions/security-policy") {
    return "iam:security:read";
  }
  if (pathname === "/permissions/security-events") {
    return "iam:security:event:view";
  }
  if (pathname === "/permissions/import-exemptions") {
    return "iam:permission-import-exemption:read";
  }
  if (pathname === "/organization/group") return "portal:group-profile:read";
  if (pathname === "/organization/tenants") return "iam:tenant:read";
  if (pathname === "/organization/structure") return "iam:org:read";
  if (pathname === "/organization/join") return "iam:org:join:read";
  if (pathname === "/organization/my-tenants") return "iam:tenant:join:read";
  if (pathname.startsWith("/approval/") || pathname === "/approval-center") {
    return "portal:approval:read";
  }
  if (pathname === "/system/announcements") return "portal:notification:send";
  if (pathname === "/system/audit") return "iam:audit:read";
  if (pathname === "/system/api-docs") return "portal:api-docs:read";
  if (pathname === "/notifications" || pathname.startsWith("/notifications/")) {
    return "portal:notification:read";
  }
  if (pathname === "/app-center/skill-center/dashboard") {
    return "hzx_skill:overview:read";
  }
  if (pathname === "/app-center/skill-center/features") {
    return "hzx_skill:skill:read";
  }
  if (pathname === "/app-center/skill-center/launch") {
    return "hzx_skill:skill:execute";
  }
  return null;
}

function hasPathPermission(pathname: string, permissions: string[]): boolean {
  if (pathname === "/app-center/resource-shares") {
    return (
      hasPermission(permissions, "portal:app:share") ||
      hasPermission(permissions, "portal:app:grant") ||
      hasPermission(permissions, "portal:vm:share") ||
      hasPermission(permissions, "portal:vm:grant")
    );
  }
  const required = requiredPermission(pathname);
  return !required || hasPermission(permissions, required);
}

function fallbackRoute(permissions: string[]): string {
  if (hasPermission(permissions, "portal:analytics:read")) return "/dashboard";
  if (hasPermission(permissions, "portal:app:read")) return "/app-center/apps";
  if (hasPermission(permissions, "portal:vm:read")) return "/app-center/vms";
  if (hasPermission(permissions, "portal:search:read")) return "/app-center/search";
  return "/system/settings";
}

type Profile = Pick<
  MeResponse,
  "display_name" | "username" | "roles" | "permissions" | "tenant_code"
>;

export default function AuthGuard({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const { me, ready, error, unauthorized } = usePortalAuth();
  const passwordRoute =
    pathname === "/system/settings" ||
    pathname === "/logout" ||
    pathname.startsWith("/logout/");

  useEffect(() => {
    if (!unauthorized) return;
    const back = `${pathname}${window.location.search}`;
    window.location.replace(`/login?redirect=${encodeURIComponent(back)}`);
  }, [pathname, unauthorized]);

  useEffect(() => {
    if (!ready || !me) return;
    if (me.must_change_password && pathname !== "/system/settings") {
      window.location.replace("/system/settings?force_password=1");
    }
  }, [me, pathname, ready]);

  useEffect(() => {
    if (!ready || !me) return;
    const permissions = me.permissions || [];
    if (!hasPathPermission(pathname, permissions)) {
      const fallback = fallbackRoute(permissions);
      if (fallback !== pathname) {
        window.location.replace(fallback);
      }
    }
  }, [pathname, me, ready]);

  if (!ready) {
    return (
      <AuthLoadingScreen
        stage={unauthorized || error ? "error" : "entitlements"}
        profile={
          me
            ? {
                display_name: me.display_name,
                username: me.username,
                roles: me.roles || [],
                permissions: me.permissions || [],
                tenant_code: me.tenant_code,
              }
            : null
        }
      />
    );
  }
  if (me?.must_change_password && !passwordRoute) {
    return (
      <AuthLoadingScreen
        stage="identity"
        profile={{
          display_name: me.display_name,
          username: me.username,
          roles: me.roles || [],
          permissions: [],
          tenant_code: me.tenant_code,
        }}
      />
    );
  }
  return <>{children}</>;
}

function AuthLoadingScreen({
  stage,
  profile,
}: {
  stage: AccessStage;
  profile: Profile | null;
}) {
  const brand = useBrand();
  const meta = STAGE_META[stage];
  const rank = STAGE_RANK[stage];
  const roleCount = profile?.roles.length ?? 0;
  const permissionCount = profile?.permissions?.length ?? 0;
  const progressLength = (meta.progress / 100) * 1266;
  const identityLabel =
    profile?.display_name || profile?.username || "等待身份返回";

  return (
    <main className={`portal-auth-gate ${stage === "ready" ? "is-ready" : ""} ${stage === "error" ? "is-error" : ""}`}>
      <div aria-hidden className="portal-auth-grid" />
      <div aria-hidden className="portal-auth-vignette" />

      <header className="portal-auth-gate-header">
        <div className="portal-auth-brand">
          <BrandLogo className="portal-auth-brand-mark" />
          <span className="portal-auth-brand-copy">
            <strong>{brand.portal.shellName}</strong>
            <small>{brand.portal.englishName}</small>
          </span>
        </div>
        <div className="portal-auth-secure">
          <i />
          {stage === "error" ? "CHANNEL INTERRUPTED" : "ENCRYPTED SESSION"}
        </div>
      </header>

      <section className="portal-auth-gate-stage" aria-live="polite" aria-busy={stage !== "ready" && stage !== "error"}>
        <div aria-hidden className="portal-auth-rings">
          <span className="portal-auth-orbit is-outer" />
          <span className="portal-auth-orbit is-inner" />
          <span className="portal-auth-dot is-a" />
          <span className="portal-auth-dot is-b" />
          <span className="portal-auth-dot is-c" />
          <svg viewBox="0 0 460 460" role="presentation">
            <circle
              cx="230"
              cy="230"
              r="201.5"
              fill="none"
              stroke="rgba(63, 82, 140, 0.15)"
              strokeWidth="1"
            />
            <circle
              className="portal-auth-ring-progress"
              cx="230"
              cy="230"
              r="201.5"
              fill="none"
              stroke="currentColor"
              strokeWidth="4"
              strokeLinecap="round"
              strokeDasharray={`${progressLength} 1266`}
              transform="rotate(-118 230 230)"
            />
          </svg>
        </div>

        <div className="portal-auth-gate-copy">
          <div className="portal-auth-gate-kicker">{meta.eyebrow}</div>
          <h1>{meta.title}</h1>
          <div className="portal-auth-gate-rule">
            <i />
            <span>ACCESS / IDENTITY / PERMISSION</span>
            <i />
          </div>
          <p>
            {stage === "ready"
              ? `权限权证已装载，正在进入${brand.portal.productName}`
              : meta.note}
          </p>
          <div className="portal-auth-gate-metrics">
            <span><strong>{identityLabel}</strong> 身份</span>
            <span><strong>{profile ? roleCount : "—"}</strong> 角色</span>
            <span><strong>{profile ? permissionCount : "—"}</strong> 权限项</span>
            {profile?.tenant_code && <span><strong>{profile.tenant_code}</strong> 租户</span>}
          </div>
        </div>
      </section>

      <section className="portal-auth-gate-progress" aria-label="权限权证读取进度">
        <div className="portal-auth-progress-line">
          <i style={{ width: `${meta.progress}%` }} />
          {[0, 18, 46, 78, 100].map((mark) => (
            <span key={mark} style={{ left: `${mark}%` }} />
          ))}
        </div>
        <div className="portal-auth-progress-meta">
          <span>VERIFYING AUTHORIZATION CERTIFICATE</span>
          <strong>{String(meta.progress).padStart(3, "0")}%</strong>
        </div>
      </section>

      <aside className="portal-auth-gate-steps">
        {ACCESS_STEPS.map((step, index) => {
          const done = rank > index;
          const active = rank === index;
          return (
            <div
              key={step.code}
              className={`portal-auth-gate-step ${done ? "is-done" : ""} ${active ? "is-active" : ""}`}
            >
              <i />
              <span>{step.code}</span>
              <strong>{step.label}</strong>
              <small>{done ? "VERIFIED" : active ? "PROCESSING" : "QUEUED"}</small>
            </div>
          );
        })}
      </aside>

      <footer className="portal-auth-gate-footer">
        <span><ShieldCheck aria-hidden /> IDENTITY AUTHORITY · PORTAL DATABASE</span>
        <span>{stage === "ready" ? "PERMISSION AUTHORIZED" : "AUTHORIZATION IN PROGRESS"}</span>
      </footer>

      <span aria-hidden className="portal-auth-corner is-top-left" />
      <span aria-hidden className="portal-auth-corner is-top-right" />
      <span aria-hidden className="portal-auth-corner is-bottom-left" />
      <span aria-hidden className="portal-auth-corner is-bottom-right" />
    </main>
  );
}
