"use client";

/**
 * 应用内嵌查看页：
 *   - 路由 /apps/[id] → 全屏无侧边栏（AppShell 自动识别）
 *   - 顶部工具栏：返回按钮 + 应用名称 + 新标签页打开
 *   - iframe 加载目标应用 URL
 *   - 如果 iframe 被阻止（X-Frame-Options），降级为错误提示 + 新标签页入口
 */
import { useCallback, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import { ArrowLeft, ExternalLink, Loader2 } from "lucide-react";

import { usePortalAuth } from "@/components/PortalAuthProvider";

export default function AppEmbedPage() {
  const params = useParams();
  const router = useRouter();
  const { apps } = usePortalAuth();
  const appId = Number(params.id);
  const app = apps.find((item) => item.id === appId) || null;
  const loading = false;
  const error: string | null = app ? null : "应用不存在或无权访问";
  const [blocked, setBlocked] = useState(false);

  const handleIframeError = useCallback(() => {
    // 延迟检测：部分浏览器 onerror 可能不触发，结合 sandbox 限制
    setBlocked(true);
  }, []);

  // ---- loading ----
  if (loading) {
    return (
      <div
        className="flex items-center justify-center h-screen gap-2"
        style={{ color: "var(--text-muted)" }}
      >
        <Loader2 className="w-5 h-5 animate-spin" />
        正在加载…
      </div>
    );
  }

  // ---- error / not found ----
  if (error || !app) {
    return (
      <div className="flex flex-col items-center justify-center h-screen gap-4">
        <div style={{ color: "var(--accent-danger)" }}>
          {error || "应用不存在"}
        </div>
        <button className="btn-primary" onClick={() => router.push("/dashboard/home")}>
          <ArrowLeft className="w-4 h-4" /> 返回仪表盘
        </button>
      </div>
    );
  }

  // ---- embedded view ----
  return (
    <div className="fixed inset-0 flex flex-col" style={{ background: "var(--bg-page)" }}>
      {/* 顶部工具栏（pr-14 为右侧固定 ThemeToggle 留空间） */}
      <div
        className="flex items-center gap-3 px-4 py-2 border-b shrink-0"
        style={{
          borderColor: "var(--border-color)",
          background: "var(--bg-surface)",
          paddingRight: "56px",
        }}
      >
        <button
          type="button"
          className="btn-ghost !px-2.5 !py-1.5 text-sm flex items-center gap-1"
          onClick={() => router.push("/dashboard/home")}
        >
          <ArrowLeft className="w-4 h-4" />
          返回仪表盘
        </button>

        <div className="flex-1 min-w-0 flex items-center justify-center gap-2">
          <span className="text-lg">{app.icon || "📦"}</span>
          <span
            className="font-semibold truncate"
            style={{ color: "var(--text-primary)" }}
          >
            {app.name}
          </span>
          {app.category && (
            <span className="badge text-xs">{app.category}</span>
          )}
        </div>

        <a
          href={app.url}
          target="_blank"
          rel="noreferrer noopener"
          className="btn-ghost !px-2.5 !py-1.5 text-sm flex items-center gap-1"
          title="在新标签页打开"
        >
          <ExternalLink className="w-4 h-4" />
          新窗口
        </a>
      </div>

      {/* iframe 区域 */}
      {blocked ? (
        <div className="flex-1 flex flex-col items-center justify-center gap-4 p-8">
          <div
            className="text-lg font-semibold"
            style={{ color: "var(--text-primary)" }}
          >
            该应用不支持内嵌显示
          </div>
          <div style={{ color: "var(--text-muted)" }}>
            目标页面可能设置了 X-Frame-Options 或 Content-Security-Policy 限制
          </div>
          <a
            href={app.url}
            target="_blank"
            rel="noreferrer noopener"
            className="btn-primary flex items-center gap-2"
          >
            <ExternalLink className="w-4 h-4" />
            在新标签页打开
          </a>
        </div>
      ) : (
        <iframe
          src={app.url}
          className="flex-1 w-full border-0"
          title={app.name}
          sandbox="allow-scripts allow-same-origin allow-forms allow-popups"
          onError={handleIframeError}
        />
      )}
    </div>
  );
}
