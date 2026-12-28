"use client";

import { useEffect } from "react";
import { usePathname } from "next/navigation";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";

/**
 * 页面访问审计：仅登录且通过页面权限检查后上报。
 * 按 pathname 记录，查询参数变化（筛选、翻页）不会重复计为一次页面访问。
 */
export default function AuditPageViewTracker() {
  const pathname = usePathname();
  const { user } = useAuth();
  const userId = user?.id;
  const accountId = user?.account_id;

  useEffect(() => {
    if (userId == null || accountId == null || !pathname) return;
    const path = pathname.startsWith("/") ? pathname : `/${pathname}`;
    const storageKey = `aiar:audit-page-view:${accountId}:${path}`;
    try {
      const lastSent = Number(window.sessionStorage.getItem(storageKey) || 0);
      if (Date.now() - lastSent < 2000) return;
      window.sessionStorage.setItem(storageKey, String(Date.now()));
    } catch {
      // 隐私模式禁用 sessionStorage 时仍允许上报。
    }
    void api.audit.pageView(path).catch(() => {
      // 审计上报失败不能阻塞业务页面。
    });
  }, [accountId, pathname, userId]);

  return null;
}
