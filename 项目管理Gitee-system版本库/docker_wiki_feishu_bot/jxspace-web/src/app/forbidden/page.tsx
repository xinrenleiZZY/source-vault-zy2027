import Link from "next/link";

import { Icon } from "@/components/Icons";
import { firstAllowedPath, safeInternalPath } from "@/lib/permissions";
import { getServerSession } from "@/lib/session.server";

export const dynamic = "force-dynamic";

export default async function ForbiddenPage({
  searchParams,
}: {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const params = await searchParams;
  const rawPath = Array.isArray(params.path) ? params.path[0] : params.path;
  const blockedPath = rawPath ? safeInternalPath(rawPath) : null;
  const session = await getServerSession();
  const home = firstAllowedPath(session?.user.permissions || []) || "/forbidden";

  return (
    <div className="portal-forbidden">
      <div className="portal-forbidden-icon">
        <Icon name="shield" className="h-8 w-8" />
      </div>
      <p className="portal-forbidden-kicker">ACCESS RESTRICTED</p>
      <h1>当前账号暂无该页面的查看权限</h1>
      <p>
        {blockedPath && blockedPath !== "/"
          ? `页面 ${blockedPath} 未包含在您的门户权限中。`
          : "您的门户账号尚未被分配 JXSpace 管理中心的页面查看权限。"}
        请在企业应用门户申请角色授权后再试。
      </p>
      {home !== "/forbidden" ? (
        <Link href={home} className="portal-login-button">
          <Icon name="dashboard" />
          <span>返回已授权首页</span>
        </Link>
      ) : null}
    </div>
  );
}
