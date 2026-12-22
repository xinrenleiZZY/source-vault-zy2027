import { Suspense } from "react";
import ProfileCard from "@/components/ProfileCard";
import DashboardStats from "@/components/DashboardStats";
import GroupSendRecord from "@/components/GroupSendRecord";
import SenderRecord from "@/components/SenderRecord";
import RunLogFeed from "@/components/RunLogFeed";
import MonitorSummaryCard from "@/components/MonitorSummaryCard";
import WatermarkBanner from "@/components/WatermarkBanner";
import { canAccessPath } from "@/lib/permissions";
import { getServerSession } from "@/lib/session.server";

function CardFallback() {
  return (
    <div className="jxspace-card animate-pulse">
      <div className="h-4 bg-gray-300 dark:bg-gray-700 rounded w-2/3 mb-4" />
      <div className="h-8 bg-gray-300 dark:bg-gray-700 rounded w-1/2" />
    </div>
  );
}

export default async function DashboardPage() {
  const session = await getServerSession();
  const quickLinks = [
    { href: "/dashboard/search", label: "搜索中心", icon: "🔎" },
    { href: "/functions", label: "应用中心", icon: "🧩" },
    { href: "/tasks", label: "任务管理", icon: "📋" },
    { href: "/monitor", label: "群监控", icon: "📡" },
    { href: "/settings", label: "系统设置", icon: "⚙️" },
    { href: "/settings/email", label: "邮箱反馈", icon: "✉️" },
  ].filter((item) =>
    canAccessPath(item.href, session?.user.permissions || []),
  );

  return (
    <div className="space-y-6">
      <WatermarkBanner title="仪表盘" />

      {/* 群监控快捷卡片 */}
      <Suspense fallback={<CardFallback />}>
        <MonitorSummaryCard />
      </Suspense>

      {/* Two-column layout (GitHub Profile style) */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Left column - Profile + Settings */}
        <div className="space-y-6">
          <Suspense fallback={<CardFallback />}>
            <ProfileCard />
          </Suspense>

          {/* Quick links card */}
          <div className="jxspace-card">
            <h3 className="text-sm font-semibold mb-3" style={{ color: "var(--text-primary)" }}>
              📎 快捷入口
            </h3>
            <div className="space-y-2">
              {quickLinks.map((item) => (
                <a
                  key={item.href}
                  href={item.href}
                  className="flex items-center gap-2 px-3 py-2 rounded-md text-sm transition-colors hover:bg-[var(--hover-bg)]"
                  style={{ color: "var(--accent-blue)" }}
                >
                  <span>{item.icon}</span>
                  {item.label}
                </a>
              ))}
            </div>
          </div>
        </div>

        {/* Right column - Stats + Records + Logs */}
        <div className="lg:col-span-2 space-y-6">
          <Suspense fallback={<CardFallback />}>
            <DashboardStats />
          </Suspense>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-6">
            <Suspense fallback={<CardFallback />}>
              <GroupSendRecord />
            </Suspense>
            <Suspense fallback={<CardFallback />}>
              <SenderRecord />
            </Suspense>
          </div>

          <Suspense fallback={<CardFallback />}>
            <RunLogFeed />
          </Suspense>
        </div>
      </div>
    </div>
  );
}
