"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { ArrowUpRight, Star } from "lucide-react";

import { api } from "@/lib/api";
import type { AppInfo } from "@/lib/types";

interface Props {
  app: AppInfo;
  isFavorite?: boolean;
  onFavoriteChange?: (favorite: boolean) => void;
}

const HEALTH_META: Record<string, { label: string; tone: string }> = {
  healthy: { label: "正常", tone: "healthy" },
  degraded: { label: "响应慢", tone: "degraded" },
  down: { label: "不可用", tone: "down" },
  disabled: { label: "已停用", tone: "disabled" },
  unknown: { label: "未检测", tone: "unknown" },
};

export default function AppCard({
  app,
  isFavorite = false,
  onFavoriteChange,
}: Props) {
  const router = useRouter();
  const [iconFailed, setIconFailed] = useState(false);
  const health = HEALTH_META[app.health_status || "unknown"] || HEALTH_META.unknown;
  const iconIsUrl =
    Boolean(app.icon) &&
    (app.icon.startsWith("http://") ||
      app.icon.startsWith("https://") ||
      app.icon.startsWith("/"));
  const initial = Array.from(app.name.trim())[0]?.toUpperCase() || "A";
  const hue =
    Array.from(app.app_code || app.name).reduce(
      (total, char) => (total * 31 + char.charCodeAt(0)) % 360,
      0
    );

  const click = () => {
    if (!app.url) return;
    void api
      .post(
        "/api/analytics/app-access",
        { app_id: app.id, path: window.location.pathname },
        { keepalive: true }
      )
      .catch(() => undefined);
    if (app.open_mode === "embedded") {
      router.push(`/apps/${app.id}`);
    } else if (app.open_mode === "self") {
      window.location.href = app.url;
    } else {
      window.open(app.url, "_blank", "noopener,noreferrer");
    }
  };

  const toggleFavorite = async () => {
    try {
      const result = await api.post<{ favorite: boolean }>(
        `/api/favorites/app/${app.id}/toggle`
      );
      onFavoriteChange?.(result.favorite);
    } catch {
      // Keep the existing state; the next action retries naturally.
    }
  };

  const healthTitle = [
    health.label,
    app.health_latency_ms != null ? `${app.health_latency_ms}ms` : null,
    app.health_error,
  ]
    .filter(Boolean)
    .join(" · ");

  return (
    <article
      role="button"
      tabIndex={0}
      onClick={click}
      onKeyDown={(event) => {
        if (event.target !== event.currentTarget) return;
        if (event.key === "Enter" || event.key === " ") {
          event.preventDefault();
          click();
        }
      }}
      className="app-card app-launcher-card no-select"
      aria-label={`打开 ${app.name}`}
    >
      <div className="app-launcher-head">
        <div
          className="app-launcher-icon"
          style={{
            background: `linear-gradient(135deg, hsl(${hue} 72% 92%), hsl(${(hue + 36) % 360} 75% 96%))`,
            color: `hsl(${hue} 60% 32%)`,
          }}
        >
          {iconIsUrl && !iconFailed ? (
            <img
              src={app.icon}
              alt=""
              onError={() => setIconFailed(true)}
            />
          ) : (
            <span>{initial}</span>
          )}
        </div>
        <div className="app-launcher-title-block">
          <h3 title={app.name}>{app.name}</h3>
          <div className="app-launcher-meta">
            <span>{app.category || "未分类"}</span>
            {app.access_scope === "shared" && (
              <span
                title={`所属租户：${app.owner_tenant_name || "其他租户"}`}
                style={{ color: "var(--accent-primary)" }}
              >
                共享自 {app.owner_tenant_name || "其他租户"}
              </span>
            )}
            {app.open_mode === "new_tab" ? (
              <span className="app-launcher-external" title="在新标签页打开">
                <ArrowUpRight />
              </span>
            ) : null}
          </div>
        </div>
        <button
          type="button"
          className={`app-launcher-favorite ${isFavorite ? "is-active" : ""}`}
          aria-label={isFavorite ? "取消收藏" : "收藏应用"}
          title={isFavorite ? "取消收藏" : "收藏应用"}
          onClick={(event) => {
            event.stopPropagation();
            void toggleFavorite();
          }}
        >
          <Star fill={isFavorite ? "currentColor" : "none"} />
        </button>
      </div>

      <p className="app-launcher-description" title={app.description || undefined}>
        {app.description || "点击打开应用"}
      </p>

      <div className="app-launcher-footer">
        <span
          className={`app-health app-health-${health.tone}`}
          title={healthTitle}
        >
          <i />
          {health.label}
        </span>
        <span className="app-launcher-open">
          打开 <ArrowUpRight />
        </span>
      </div>
    </article>
  );
}
