"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useMemo, useState } from "react";
import {
  AlertTriangle,
  ArrowRight,
  Bell,
  Blocks,
  Building2,
  CheckCircle2,
  Clock3,
  FileClock,
  FileText,
  Inbox,
  LayoutDashboard,
  ListChecks,
  Loader2,
  Megaphone,
  Monitor,
  Settings,
  Share2,
  ShieldCheck,
  UserCheck,
} from "lucide-react";

import { usePortalAuth } from "@/components/PortalAuthProvider";
import AppIcon from "@/components/AppIcon";
import { api } from "@/lib/api";
import { hasPermission } from "@/lib/auth";
import { getPortalHour } from "@/lib/types";
import type {
  AppInfo,
  PortalNotification,
  PortalWorkbenchResponse,
  WorkbenchRecentAccess,
} from "@/lib/types";

type NoticeFilter = "all" | "info" | "warning" | "urgent";
type NoticeTone = "info" | "warning" | "urgent" | "success";

const EMPTY_WORKBENCH: PortalWorkbenchResponse = {
  stats: {
    todos: 0,
    unread_announcements: 0,
    common_apps: 0,
    recent_accesses: 0,
  },
  announcements: [],
  common_apps: [],
  todos: [],
  recent_accesses: [],
};

const NOTICE_META: Record<
  NoticeTone,
  { label: string; className: string }
> = {
  info: { label: "信息", className: "is-info" },
  success: { label: "成功通知", className: "is-success" },
  warning: { label: "警告", className: "is-warning" },
  urgent: { label: "紧急", className: "is-urgent" },
};

function noticeTone(type: string): NoticeTone {
  if (type === "warning") return "warning";
  if (type === "error" || type === "urgent") return "urgent";
  if (type === "success") return "success";
  return "info";
}

function relativeTime(value: string | number): string {
  const date = new Date(value);
  const timestamp = date.getTime();
  if (!Number.isFinite(timestamp)) return "—";
  const now = new Date();
  const diffSeconds = Math.max(0, Math.floor((now.getTime() - timestamp) / 1000));
  if (diffSeconds < 60) return "刚刚";
  if (diffSeconds < 3600) return `${Math.floor(diffSeconds / 60)} 分钟前`;
  if (diffSeconds < 86400) return `${Math.floor(diffSeconds / 3600)} 小时前`;

  const yesterday = new Date(now);
  yesterday.setDate(now.getDate() - 1);
  const clock = date.toLocaleTimeString("zh-CN", {
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  });
  if (date.toDateString() === yesterday.toDateString()) {
    return `昨天 ${clock}`;
  }
  return `${String(date.getMonth() + 1).padStart(2, "0")}-${String(
    date.getDate()
  ).padStart(2, "0")} ${clock}`;
}

function noticeTime(value: number): string {
  const date = new Date(value);
  const now = new Date();
  const clock = date.toLocaleTimeString("zh-CN", {
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  });
  if (date.toDateString() === now.toDateString()) return clock;
  const yesterday = new Date(now);
  yesterday.setDate(now.getDate() - 1);
  if (date.toDateString() === yesterday.toDateString()) {
    return `昨天 ${clock}`;
  }
  return `${String(date.getMonth() + 1).padStart(2, "0")}-${String(
    date.getDate()
  ).padStart(2, "0")}`;
}

export default function WorkbenchHomePage() {
  const router = useRouter();
  const { me } = usePortalAuth();
  const [data, setData] = useState<PortalWorkbenchResponse>(EMPTY_WORKBENCH);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [noticeFilter, setNoticeFilter] = useState<NoticeFilter>("all");
  const [greeting, setGreeting] = useState("你好");

  useEffect(() => {
    const hour = getPortalHour();
    if (hour < 6) setGreeting("夜深了");
    else if (hour < 12) setGreeting("上午好");
    else if (hour < 14) setGreeting("中午好");
    else if (hour < 18) setGreeting("下午好");
    else setGreeting("晚上好");
  }, []);

  useEffect(() => {
    let alive = true;
    void (async () => {
      try {
        const result = await api.get<PortalWorkbenchResponse>(
          "/api/portal/workbench"
        );
        if (alive) setData(result);
      } catch (reason) {
        if (alive) {
          setError(reason instanceof Error ? reason.message : "工作台加载失败");
        }
      } finally {
        if (alive) setLoading(false);
      }
    })();
    return () => {
      alive = false;
    };
  }, []);

  const filteredNotices = useMemo(() => {
    return data.announcements.filter((item) => {
      if (noticeFilter === "all") return true;
      const tone = noticeTone(item.type);
      if (noticeFilter === "info") {
        return tone === "info" || tone === "success";
      }
      return tone === noticeFilter;
    });
  }, [data.announcements, noticeFilter]);

  const urgentNotice = useMemo(() => {
    if (noticeFilter !== "all") return null;
    return data.announcements.find((item) => noticeTone(item.type) === "urgent") || null;
  }, [data.announcements, noticeFilter]);

  const noticeList = urgentNotice
    ? filteredNotices.filter((item) => item.id !== urgentNotice.id)
    : filteredNotices;

  const openApp = (app: Pick<AppInfo, "id" | "url" | "open_mode">) => {
    if (!app.url) return;
    void api
      .post(
        "/api/analytics/app-access",
        { app_id: app.id, path: "/dashboard/home" },
        { keepalive: true }
      )
      .catch(() => undefined);
    if (app.open_mode === "embedded") {
      router.push(`/apps/${app.id}`);
    } else if (app.open_mode === "self") {
      window.location.assign(app.url);
    } else {
      window.open(app.url, "_blank", "noopener,noreferrer");
    }
  };

  const openRecent = (item: WorkbenchRecentAccess) => {
    if (item.kind === "app" && item.app_id) {
      openApp({
        id: item.app_id,
        url: item.href,
        open_mode: item.open_mode,
      });
      return;
    }
    if (item.href.startsWith("/")) router.push(item.href);
  };

  const openNotice = async (item: PortalNotification) => {
    if (!item.read) {
      try {
        await api.post(`/api/notifications/${encodeURIComponent(item.id)}/read`, {
          read: true,
        });
        setData((current) => ({
          ...current,
          stats: {
            ...current.stats,
            unread_announcements: Math.max(
              0,
              current.stats.unread_announcements - 1
            ),
          },
          announcements: current.announcements.map((notice) =>
            notice.id === item.id ? { ...notice, read: true } : notice
          ),
        }));
      } catch {
        // Navigation should still work if the read receipt cannot be saved.
      }
    }
    const href = item.href?.trim();
    if (!href) return;
    if (href.startsWith("http://") || href.startsWith("https://")) {
      window.location.assign(href);
    } else if (href.startsWith("/")) {
      router.push(href);
    }
  };

  const allTodoHref = hasPermission(me?.permissions, "portal:approval:read")
    ? "/approval/pending"
    : "/approval/initiated";

  const statCards = [
    {
      label: "待办事项",
      value: data.stats.todos,
      icon: <ListChecks />,
      tone: "blue",
      href: allTodoHref,
    },
    {
      label: "未读公告",
      value: data.stats.unread_announcements,
      icon: <Bell />,
      tone: "orange",
      href: "/notifications",
    },
    {
      label: "常用应用",
      value: data.stats.common_apps,
      icon: <Blocks />,
      tone: "green",
      href: "/app-center/apps",
    },
    {
      label: "最近访问",
      value: data.stats.recent_accesses,
      icon: <Clock3 />,
      tone: "purple",
      href: "#recent-access",
    },
  ];

  return (
    <div className="workbench-page animate-fade-in">
      <section className="workbench-welcome">
        <div>
          <h1>
            {greeting}，{me?.display_name || me?.username || "用户"} 👋
          </h1>
          <p>今日待办、公告和常用入口集中呈现。</p>
        </div>
        {me && me.roles.length > 0 ? (
          <div className="workbench-role-tags">
            {me.roles.map((role) => (
              <span key={role}>
                <ShieldCheck />
                {role}
              </span>
            ))}
          </div>
        ) : null}
      </section>

      {error ? (
        <div className="workbench-error" role="alert">
          {error}
        </div>
      ) : null}

      <section className="workbench-stats" aria-label="工作台概览">
        {statCards.map((item) => (
          <Link
            key={item.label}
            href={item.href}
            className={`workbench-stat-card tone-${item.tone}`}
          >
            <span className="workbench-stat-icon">{item.icon}</span>
            <span className="workbench-stat-copy">
              <strong>
                {loading ? <span className="opacity-40">—</span> : item.value}
              </strong>
              <small>{item.label}</small>
            </span>
          </Link>
        ))}
      </section>

      <div className="workbench-grid">
        <div className="workbench-column">
          <section className="workbench-card">
            <header className="workbench-card-head">
              <h2 className="workbench-card-title">
                <i className="workbench-title-dot" />
                通知公告
              </h2>
              <Link href="/notifications" className="workbench-more">
                查看全部 <ArrowRight />
              </Link>
            </header>

            <div className="workbench-notice-tabs" role="tablist" aria-label="公告类型">
              {(
                [
                  ["all", "全部"],
                  ["info", "信息"],
                  ["warning", "警告"],
                  ["urgent", "紧急"],
                ] as Array<[NoticeFilter, string]>
              ).map(([value, label]) => (
                <button
                  key={value}
                  type="button"
                  role="tab"
                  aria-selected={noticeFilter === value}
                  className={noticeFilter === value ? "is-active" : ""}
                  onClick={() => setNoticeFilter(value)}
                >
                  {label}
                </button>
              ))}
            </div>

            {urgentNotice ? (
              <button
                type="button"
                className="workbench-notice-banner"
                onClick={() => void openNotice(urgentNotice)}
              >
                <AlertTriangle />
                <span>
                  <strong>{urgentNotice.title}</strong>
                  <small>{urgentNotice.description || "请及时查看公告内容"}</small>
                </span>
              </button>
            ) : null}

            <div className="workbench-notice-list">
              {loading ? (
                <WorkbenchLoading label="正在加载通知公告…" />
              ) : noticeList.length === 0 ? (
                <WorkbenchEmpty
                  icon={<Megaphone />}
                  label={
                    data.announcements.length === 0
                      ? "暂无通知公告"
                      : "当前分类暂无公告"
                  }
                />
              ) : (
                noticeList.slice(0, 6).map((item) => {
                  const tone = noticeTone(item.type);
                  const meta = NOTICE_META[tone];
                  return (
                    <button
                      key={item.id}
                      type="button"
                      className={`workbench-notice-item ${item.read ? "" : "is-unread"}`}
                      onClick={() => void openNotice(item)}
                    >
                      <span className={`workbench-notice-tag ${meta.className}`}>
                        {meta.label}
                      </span>
                      <span className="workbench-notice-main">
                        <strong>{item.title}</strong>
                        <small>{item.description || "点击查看详情"}</small>
                      </span>
                      <time>{noticeTime(item.createdAt)}</time>
                    </button>
                  );
                })
              )}
            </div>
          </section>

          <section className="workbench-card">
            <header className="workbench-card-head">
              <h2 className="workbench-card-title">
                <i className="workbench-title-dot" />
                常用应用
              </h2>
              <Link href="/app-center/apps" className="workbench-more">
                全部应用 <ArrowRight />
              </Link>
            </header>
            {loading ? (
              <WorkbenchLoading label="正在加载常用应用…" />
            ) : data.common_apps.length === 0 ? (
              <WorkbenchEmpty
                icon={<Blocks />}
                label="还没有收藏常用应用"
                action={
                  <Link href="/app-center/apps">
                    去应用中心收藏 <ArrowRight />
                  </Link>
                }
              />
            ) : (
              <div className="workbench-app-grid">
                {data.common_apps.slice(0, 8).map((app, index) => (
                  <button
                    key={app.id}
                    type="button"
                    className="workbench-app-item"
                    onClick={() => openApp(app)}
                    title={app.description || app.name}
                  >
                    <AppIcon
                      icon={app.icon}
                      name={app.name}
                      className={`workbench-app-icon tone-${index % 4}`}
                    />
                    <span>{app.name}</span>
                  </button>
                ))}
              </div>
            )}
          </section>
        </div>

        <div className="workbench-column">
          <section className="workbench-card">
            <header className="workbench-card-head">
              <h2 className="workbench-card-title">
                <i className="workbench-title-dot" />
                待办事项
              </h2>
              <Link href={allTodoHref} className="workbench-more">
                全部待办 <ArrowRight />
              </Link>
            </header>
            <div className="workbench-todo-list">
              {loading ? (
                <WorkbenchLoading label="正在加载待办事项…" />
              ) : data.todos.length === 0 ? (
                <WorkbenchEmpty
                  icon={<CheckCircle2 />}
                  label="当前没有待办事项"
                />
              ) : (
                data.todos.map((item) => (
                  <Link
                    key={item.key}
                    href={item.href}
                    className="workbench-todo-item"
                  >
                    <span
                      className={`workbench-todo-status ${
                        item.action_required ? "is-action" : "is-waiting"
                      }`}
                    >
                      {item.action_required ? <CheckCircle2 /> : <Clock3 />}
                    </span>
                    <span className="workbench-todo-body">
                      <strong>{item.title}</strong>
                      <small>
                        <em>{item.tag}</em>
                        <span>{item.summary}</span>
                        {item.requested_at ? (
                          <time>{relativeTime(item.requested_at)}</time>
                        ) : null}
                      </small>
                    </span>
                    <ArrowRight className="workbench-row-arrow" />
                  </Link>
                ))
              )}
            </div>
          </section>

          <section className="workbench-card" id="recent-access">
            <header className="workbench-card-head">
              <h2 className="workbench-card-title">
                <i className="workbench-title-dot" />
                最近访问
              </h2>
            </header>
            <div className="workbench-recent-list">
              {loading ? (
                <WorkbenchLoading label="正在加载最近访问…" />
              ) : data.recent_accesses.length === 0 ? (
                <WorkbenchEmpty
                  icon={<FileClock />}
                  label="暂无最近访问记录"
                />
              ) : (
                data.recent_accesses.map((item) => (
                  <button
                    key={item.key}
                    type="button"
                    className="workbench-recent-item"
                    onClick={() => openRecent(item)}
                  >
                    <RecentIcon item={item} />
                    <span className="workbench-recent-body">
                      <strong>{item.name}</strong>
                      <small>{relativeTime(item.last_accessed_at)}</small>
                    </span>
                    <ArrowRight className="workbench-row-arrow" />
                  </button>
                ))
              )}
            </div>
          </section>
        </div>
      </div>
    </div>
  );
}

function RecentIcon({ item }: { item: WorkbenchRecentAccess }) {
  if (item.kind === "app") {
    return (
      <AppIcon
        icon={item.icon}
        name={item.name}
        className="workbench-recent-icon"
      />
    );
  }
  const icon = (() => {
    switch (item.icon) {
      case "bell":
        return <Bell />;
      case "inbox":
        return <Inbox />;
      case "organization":
        return <Building2 />;
      case "app":
        return <Blocks />;
      case "vm":
        return <Monitor />;
      case "share":
        return <Share2 />;
      case "announcement":
        return <Megaphone />;
      case "audit":
        return <FileClock />;
      case "settings":
        return <Settings />;
      case "screen":
        return <LayoutDashboard />;
      default:
        return <FileText />;
    }
  })();
  return <span className="workbench-recent-icon">{icon}</span>;
}

function WorkbenchLoading({ label }: { label: string }) {
  return (
    <div className="workbench-loading">
      <Loader2 className="animate-spin" />
      {label}
    </div>
  );
}

function WorkbenchEmpty({
  icon,
  label,
  action,
}: {
  icon: React.ReactNode;
  label: string;
  action?: React.ReactNode;
}) {
  return (
    <div className="workbench-empty">
      <span>{icon}</span>
      <p>{label}</p>
      {action ? <div>{action}</div> : null}
    </div>
  );
}
