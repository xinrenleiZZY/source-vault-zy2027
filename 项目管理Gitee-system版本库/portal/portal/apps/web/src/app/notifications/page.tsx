"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import {
  AlertTriangle,
  ArrowLeft,
  Bell,
  Check,
  CheckCircle2,
  CircleX,
  Inbox,
  Info,
  Loader2,
} from "lucide-react";

import { api } from "@/lib/api";
import { formatDateTime, type PortalNotification } from "@/lib/types";

const TYPE_META = {
  info: { label: "信息", icon: Info, className: "primary" },
  success: { label: "成功", icon: CheckCircle2, className: "success" },
  warning: { label: "警告", icon: AlertTriangle, className: "warn" },
  error: { label: "错误", icon: CircleX, className: "danger" },
} as const;

export default function NotificationsPage() {
  const router = useRouter();
  const [items, setItems] = useState<PortalNotification[]>([]);
  const [loading, setLoading] = useState(true);
  const [filter, setFilter] = useState<"all" | "unread">("all");
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const result = await api.get<{ items: PortalNotification[] }>(
        "/api/notifications?limit=200"
      );
      setItems(result.items || []);
      setError(null);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "通知加载失败");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const unread = items.filter((item) => !item.read).length;
  const visible = useMemo(
    () => (filter === "unread" ? items.filter((item) => !item.read) : items),
    [filter, items]
  );

  const markAllRead = async () => {
    await api.post("/api/notifications/read-all", {});
    setItems((current) => current.map((item) => ({ ...item, read: true })));
  };

  const openDetail = async (item: PortalNotification) => {
    if (!item.read) {
      try {
        await api.post(`/api/notifications/${encodeURIComponent(item.id)}/read`, {
          read: true,
        });
      } catch {
        // Detail page will retry marking it read.
      }
    }
    router.push(`/notifications/${encodeURIComponent(item.id)}`);
  };

  return (
    <div className="skill-center-page">
      <div className="skill-center-heading">
        <div>
          <button
            type="button"
            className="mb-3 inline-flex items-center gap-1.5 text-xs font-semibold text-[color:var(--text-muted)] hover:text-[color:var(--accent-primary)]"
            onClick={() => router.back()}
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            返回
          </button>
          <div className="skill-center-eyebrow">Notification Center</div>
          <h1>通知中心</h1>
          <p>查看 Skill 运行异常、系统公告和账号相关通知。</p>
        </div>
        <button
          type="button"
          className="btn-ghost"
          onClick={() => void markAllRead()}
          disabled={unread === 0}
        >
          <Check className="h-4 w-4" />
          全部已读
        </button>
      </div>

      {error ? <div className="skill-center-alert">{error}</div> : null}

      <div className="skill-center-toolbar">
        <div className="skill-center-tabs" role="tablist">
          <button
            type="button"
            className={`skill-center-tab ${filter === "all" ? "active" : ""}`}
            onClick={() => setFilter("all")}
          >
            全部 {items.length}
          </button>
          <button
            type="button"
            className={`skill-center-tab ${filter === "unread" ? "active" : ""}`}
            onClick={() => setFilter("unread")}
          >
            未读 {unread}
          </button>
        </div>
        <span className="ml-auto inline-flex items-center gap-2 text-xs text-[color:var(--text-muted)]">
          <Bell className="h-4 w-4" />
          每 30 秒刷新
        </span>
      </div>

      <div className="skill-center-card">
        {loading ? (
          <div className="skill-center-empty">
            <span className="inline-flex items-center gap-2">
              <Loader2 className="h-4 w-4 animate-spin" />
              正在加载通知…
            </span>
          </div>
        ) : visible.length === 0 ? (
          <div className="skill-center-empty">
            <Inbox className="mx-auto mb-2 h-8 w-8 opacity-50" />
            {filter === "unread" ? "没有未读通知" : "暂无通知"}
          </div>
        ) : (
          <div className="divide-y divide-[color:var(--border-color)]">
            {visible.map((item) => {
              const meta = TYPE_META[item.type] || TYPE_META.info;
              const Icon = meta.icon;
              return (
                <button
                  type="button"
                  key={item.id}
                  className="grid w-full grid-cols-[38px_minmax(0,1fr)_auto] items-start gap-3 px-5 py-4 text-left transition hover:bg-[color:var(--bg-surface-2)]"
                  onClick={() => void openDetail(item)}
                >
                  <span className={`badge ${meta.className} h-8 w-8 justify-center !p-0`}>
                    <Icon className="h-4 w-4" />
                  </span>
                  <span className="min-w-0">
                    <span className="flex flex-wrap items-center gap-2">
                      <strong
                        className={`text-sm ${item.read ? "font-semibold" : "font-bold"} text-[color:var(--text-primary)]`}
                      >
                        {item.title}
                      </strong>
                      {!item.read ? (
                        <span className="h-1.5 w-1.5 rounded-full bg-[color:var(--accent-primary)]" />
                      ) : null}
                    </span>
                    {item.description ? (
                      <span className="mt-1 line-clamp-2 block text-xs leading-5 text-[color:var(--text-muted)]">
                        {item.description}
                      </span>
                    ) : null}
                  </span>
                  <time className="whitespace-nowrap text-[11px] text-[color:var(--text-muted)]">
                    {formatDateTime(new Date(item.createdAt), { seconds: true })}
                  </time>
                </button>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
}
