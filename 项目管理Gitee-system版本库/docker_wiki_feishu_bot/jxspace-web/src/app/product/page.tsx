import { getReminderOverview } from "@/lib/product-api";
import Link from "next/link";
import TriggerButtons from "./TriggerButtons";

export default async function ProductPage() {
  const overview = await getReminderOverview().catch(() => null);

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-semibold" style={{ color: "var(--text-primary)" }}>
            📦 产品部 — 设计跟进提醒
          </h1>
          <p className="text-sm mt-1" style={{ color: "var(--text-secondary)" }}>
            多维表格任务分析与飞书卡片推送
          </p>
        </div>
      </div>

      {/* 概览卡片 */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="jxspace-card">
          <p className="text-xs font-medium uppercase tracking-wider" style={{ color: "var(--text-tertiary)" }}>执行次数</p>
          <p className="text-3xl font-bold mt-2" style={{ color: "var(--accent-blue)" }}>{overview?.total_logs ?? "-"}</p>
          <p className="text-xs mt-1" style={{ color: "var(--text-secondary)" }}>累计</p>
        </div>
        <div className="jxspace-card">
          <p className="text-xs font-medium uppercase tracking-wider" style={{ color: "var(--text-tertiary)" }}>今日运行</p>
          <p className="text-3xl font-bold mt-2" style={{ color: "var(--accent-orange)" }}>{overview?.today_logs ?? "-"}</p>
          <p className="text-xs mt-1" style={{ color: "var(--text-secondary)" }}>次</p>
        </div>
        <div className="jxspace-card">
          <p className="text-xs font-medium uppercase tracking-wider" style={{ color: "var(--text-tertiary)" }}>发送次数</p>
          <p className="text-3xl font-bold mt-2" style={{ color: "var(--accent-green)" }}>{overview?.total_sent ?? "-"}</p>
          <p className="text-xs mt-1" style={{ color: "var(--text-secondary)" }}>累计消息</p>
        </div>
        <div className="jxspace-card">
          <p className="text-xs font-medium uppercase tracking-wider" style={{ color: "var(--text-tertiary)" }}>更新时间</p>
          <p className="text-3xl font-bold mt-2" style={{ color: "var(--accent-red)" }}>{overview?.total_updated ?? "-"}</p>
          <p className="text-xs mt-1" style={{ color: "var(--text-secondary)" }}>条记录</p>
        </div>
      </div>

      {/* 快捷入口 */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <Link href="/product/schedules" className="jxspace-card hover:no-underline">
          <p className="text-lg mb-2">⏰</p>
          <p className="font-semibold" style={{ color: "var(--text-primary)" }}>定时设置</p>
          <p className="text-xs mt-1" style={{ color: "var(--text-secondary)" }}>配置 09:00 / 16:00 / 17:00 自动提醒</p>
        </Link>
        <Link href="/product/persons" className="jxspace-card hover:no-underline">
          <p className="text-lg mb-2">👥</p>
          <p className="font-semibold" style={{ color: "var(--text-primary)" }}>人员管理</p>
          <p className="text-xs mt-1" style={{ color: "var(--text-secondary)" }}>管理提醒开关和接收人</p>
        </Link>
        <Link href="/product/abnormal" className="jxspace-card hover:no-underline">
          <p className="text-lg mb-2">📋</p>
          <p className="font-semibold" style={{ color: "var(--text-primary)" }}>异常任务清单</p>
          <p className="text-xs mt-1" style={{ color: "var(--text-secondary)" }}>每周四 08:00 自动汇总异常任务</p>
        </Link>
        <Link href="/product/data" className="jxspace-card hover:no-underline">
          <p className="text-lg mb-2">📈</p>
          <p className="font-semibold" style={{ color: "var(--text-primary)" }}>数据中心</p>
          <p className="text-xs mt-1" style={{ color: "var(--text-secondary)" }}>查看日志和统计数据</p>
        </Link>
      </div>

      {/* 手动触发 */}
      <div className="jxspace-card">
        <h3 className="text-sm font-semibold mb-3" style={{ color: "var(--text-primary)" }}>🚀 手动触发提醒</h3>
        <TriggerButtons />
      </div>
    </div>
  );
}
