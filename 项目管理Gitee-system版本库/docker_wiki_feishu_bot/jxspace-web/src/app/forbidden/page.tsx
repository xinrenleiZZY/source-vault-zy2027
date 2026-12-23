import Link from "next/link";

import { Icon } from "@/components/Icons";
import { safeInternalPath } from "@/lib/paths";

export const dynamic = "force-dynamic";

export default async function ForbiddenPage({
  searchParams,
}: {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const params = await searchParams;
  const rawPath = Array.isArray(params.path) ? params.path[0] : params.path;
  const blockedPath = rawPath ? safeInternalPath(rawPath) : null;

  return (
    <div className="portal-forbidden">
      <div className="portal-forbidden-icon">
        <Icon name="shield" className="h-8 w-8" />
      </div>
      <p className="portal-forbidden-kicker">ROUTE UNAVAILABLE</p>
      <h1>当前页面无法访问</h1>
      <p>
        {blockedPath && blockedPath !== "/"
          ? `页面 ${blockedPath} 不存在，或已被维护窗口临时下线。`
          : "目标页面不存在，或当前正在维护。"}
      </p>
      <Link href="/dashboard" className="portal-login-button">
        <Icon name="dashboard" />
        <span>返回仪表盘</span>
      </Link>
    </div>
  );
}
