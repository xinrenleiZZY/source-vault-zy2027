import { getAppInfo, getSettings } from "@/lib/api";
import { Icon } from "@/components/Icons";
import { getServerSession } from "@/lib/session.server";

export default async function ProfileCard() {
  const [info, settings] = await Promise.all([
    getAppInfo().catch(() => null),
    getSettings().catch(() => null),
  ]);
  const session = await getServerSession();
  const user = session?.user;

  if (!info) return null;
  const displayName = user?.displayName || user?.username || "门户用户";
  const initial = Array.from(displayName)[0]?.toUpperCase() || "?";
  const roleText = (user?.roles || []).join(" · ") || "门户用户";

  return (
    <div className="jxspace-card">
      <div className="flex flex-col items-center sm:items-start">
        {user?.avatarUrl ? (
          <img
            src={user.avatarUrl}
            alt=""
            className="mb-3 h-16 w-16 rounded-full object-cover"
            style={{ boxShadow: "0 0 0 3px var(--bg-tertiary)" }}
          />
        ) : (
          <div
            className="mb-3 flex h-16 w-16 items-center justify-center rounded-full text-2xl font-bold text-white"
            style={{ background: "var(--accent-gradient)" }}
          >
            {initial}
          </div>
        )}

        <h2
          className="text-lg font-semibold"
          style={{ color: "var(--text-primary)" }}
        >
          {displayName}
        </h2>
        <p className="text-sm" style={{ color: "var(--text-secondary)" }}>
          {user?.username || `V${info.version}`}
        </p>
        <p className="mt-1 text-xs" style={{ color: "var(--text-tertiary)" }}>
          {roleText}
        </p>
      </div>

      <div className="mt-4 space-y-2 text-xs" style={{ color: "var(--text-secondary)" }}>
        <div className="flex items-center gap-2">
          <Icon name="shield" className="h-4 w-4" />
          <span>已授权 {user?.permissions.length || 0} 个页面</span>
        </div>
      </div>

      {/* Divider */}
      <div className="my-4" style={{ borderTop: "1px solid var(--border-color)" }} />

      {/* Settings summary */}
      <div className="space-y-3">
        <div className="flex items-center justify-between">
          <span className="text-xs" style={{ color: "var(--text-secondary)" }}>
            错误上报
          </span>
          <span
            className="text-xs font-medium"
            style={{
              color: settings?.err_report ? "var(--accent-green)" : "var(--text-tertiary)",
            }}
          >
            {settings?.err_report ? "已开启" : "已关闭"}
          </span>
        </div>
        <div className="flex items-center justify-between">
          <span className="text-xs" style={{ color: "var(--text-secondary)" }}>
            收件邮箱
          </span>
          <span className="text-xs" style={{ color: "var(--text-tertiary)" }}>
            {settings?.err_email || "-"}
          </span>
        </div>
        <div className="flex items-center justify-between">
          <span className="text-xs" style={{ color: "var(--text-secondary)" }}>
            主题
          </span>
          <span className="text-xs" style={{ color: "var(--text-tertiary)" }}>
            右上角切换
          </span>
        </div>
      </div>
    </div>
  );
}
