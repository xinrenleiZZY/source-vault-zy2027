"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { AlertTriangle, CircleX, Info, X } from "lucide-react";

import { usePortalAuth } from "@/components/PortalAuthProvider";

const SEVERITY_ICON = {
  info: Info,
  warning: AlertTriangle,
  error: CircleX,
} as const;

export default function PortalSecurityBanner() {
  const { securityNotices } = usePortalAuth();
  const [dismissedKey, setDismissedKey] = useState<string | null>(null);

  const visible = useMemo(() => {
    const sorted = [...securityNotices].sort((left, right) => {
      const rank = { error: 0, warning: 1, info: 2 };
      return rank[left.severity] - rank[right.severity];
    });
    return (
      sorted.find((notice) => {
        if (!notice.dismissible || notice.repeatRule === "always") {
          return true;
        }
        const key = notice.repeatKey || notice.code;
        try {
          return (
            key !== dismissedKey &&
            localStorage.getItem(`portal-security-notice:${key}`) !== "1"
          );
        } catch {
          return true;
        }
      }) || null
    );
  }, [dismissedKey, securityNotices]);

  useEffect(() => {
    if (!visible?.repeatKey || !visible.dismissible) return;
    setDismissedKey(null);
  }, [visible?.repeatKey, visible?.dismissible]);

  if (!visible) return null;

  const Icon = SEVERITY_ICON[visible.severity] || Info;
  const dismiss = () => {
    if (!visible.dismissible) return;
    const key = visible.repeatKey || visible.code;
    try {
      localStorage.setItem(`portal-security-notice:${key}`, "1");
    } catch {
      /* ignore storage errors */
    }
    setDismissedKey(key);
  };

  return (
    <div className="portal-security-banner-wrap" role="alert" aria-live="assertive">
      <div className={`portal-security-banner is-${visible.severity}`}>
        <span className="portal-security-banner-icon">
          <Icon aria-hidden className="h-5 w-5" />
        </span>
        <div className="portal-security-banner-copy">
          <strong>{visible.title}</strong>
          <p>{visible.message}</p>
        </div>
        {visible.actionHref ? (
          visible.actionHref.startsWith("http") ? (
            <a
              href={visible.actionHref}
              className="portal-security-banner-action"
              target="_blank"
              rel="noopener noreferrer"
            >
              {visible.actionText || "查看"}
            </a>
          ) : (
            <Link
              href={visible.actionHref}
              className="portal-security-banner-action"
            >
              {visible.actionText || "查看"}
            </Link>
          )
        ) : null}
        {visible.dismissible ? (
          <button
            type="button"
            className="portal-security-banner-close"
            aria-label="关闭安全提醒"
            onClick={dismiss}
          >
            <X className="h-4 w-4" />
          </button>
        ) : null}
      </div>
    </div>
  );
}
