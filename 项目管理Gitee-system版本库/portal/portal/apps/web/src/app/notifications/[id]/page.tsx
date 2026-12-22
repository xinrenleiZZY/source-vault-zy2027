"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import {
  AlertTriangle,
  ArrowLeft,
  ArrowUpRight,
  Check,
  CheckCircle2,
  CircleX,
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

export default function NotificationDetailPage() {
  const params = useParams<{ id: string }>();
  const router = useRouter();
  const [item, setItem] = useState<PortalNotification | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let alive = true;
    void (async () => {
      try {
        const result = await api.get<{ item: PortalNotification }>(
          `/api/notifications/${encodeURIComponent(params.id)}`
        );
        if (!alive) return;
        setItem({ ...result.item, read: true });
        if (!result.item.read) {
          await api.post(
            `/api/notifications/${encodeURIComponent(params.id)}/read`,
            { read: true }
          );
        }
      } catch (reason) {
        if (alive) {
          setError(reason instanceof Error ? reason.message : "通知详情加载失败");
        }
      } finally {
        if (alive) setLoading(false);
      }
    })();
    return () => {
      alive = false;
    };
  }, [params.id]);

  const acknowledge = async () => {
    if (!item) return;
    await api.post(
      `/api/notifications/${encodeURIComponent(item.id)}/acknowledge`,
      {}
    );
    setItem({ ...item, read: true, acknowledged: true });
  };

  if (loading) {
    return (
      <div className="skill-center-card">
        <div className="skill-center-empty">
          <span className="inline-flex items-center gap-2">
            <Loader2 className="h-4 w-4 animate-spin" />
            正在加载通知详情…
          </span>
        </div>
      </div>
    );
  }

  if (error || !item) {
    return (
      <div className="skill-center-card">
        <div className="skill-center-empty">
          <div>
            <p>{error || "通知不存在"}</p>
            <button
              type="button"
              className="btn-ghost mt-4"
              onClick={() => router.push("/notifications")}
            >
              返回通知中心
            </button>
          </div>
        </div>
      </div>
    );
  }

  const meta = TYPE_META[item.type] || TYPE_META.info;
  const Icon = meta.icon;
  return (
    <div className="skill-center-page">
      <div>
        <button
          type="button"
          className="mb-3 inline-flex items-center gap-1.5 text-xs font-semibold text-[color:var(--text-muted)] hover:text-[color:var(--accent-primary)]"
          onClick={() => router.push("/notifications")}
        >
          <ArrowLeft className="h-3.5 w-3.5" />
          通知中心
        </button>
        <div className="skill-center-eyebrow">Notification Detail</div>
        <h1 className="mt-1 text-2xl font-bold text-[color:var(--text-primary)]">
          {item.title}
        </h1>
      </div>

      <article className="skill-center-card">
        <div className="skill-center-card-head">
          <div className="flex items-center gap-3">
            <span className={`badge ${meta.className} h-9 w-9 justify-center !p-0`}>
              <Icon className="h-4 w-4" />
            </span>
            <div>
              <h2>{meta.label}通知</h2>
              <p>{formatDateTime(new Date(item.createdAt), { seconds: true })}</p>
            </div>
          </div>
          <span
            className={`badge ${item.acknowledged ? "success" : "primary"}`}
          >
            {item.acknowledged ? "已确认" : "未确认"}
          </span>
        </div>
        <div className="p-5">
          <p className="whitespace-pre-wrap text-sm leading-7 text-[color:var(--text-secondary)]">
            {item.description || "该通知没有更多说明。"}
          </p>
          <div className="mt-6 flex flex-wrap justify-end gap-2 border-t border-[color:var(--border-color)] pt-4">
            {!item.acknowledged ? (
              <button
                type="button"
                className="btn-ghost"
                onClick={() => void acknowledge()}
              >
                <Check className="h-4 w-4" />
                确认通知
              </button>
            ) : null}
            {item.href ? (
              /^https?:\/\//i.test(item.href) ? (
                <a
                  href={item.href}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="btn-primary"
                >
                  查看关联内容
                  <ArrowUpRight className="h-4 w-4" />
                </a>
              ) : (
                <Link href={item.href} className="btn-primary">
                  查看关联日志
                  <ArrowUpRight className="h-4 w-4" />
                </Link>
              )
            ) : null}
          </div>
        </div>
      </article>
    </div>
  );
}
