"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import Anomalies from "@/components/pages/Anomalies";
import AutoScheduleTasks from "@/components/pages/AutoScheduleTasks";
import ScheduleSubmissions from "@/components/pages/ScheduleSubmissions";
import WorktimeSchedulerLogs from "@/components/pages/WorktimeSchedulerLogs";

const tabs = [
  { key: "tasks", label: "排班任务结果", description: "查看一键生成排班的任务进度、结果与异常统计。" },
  { key: "submissions", label: "排班提交记录", description: "查看向飞书提交排班的预检、结果与失败原因。" },
  { key: "anomalies", label: "排班异常", description: "查看排班生成时出现的绑定缺失、冲突或规则失效等异常。" },
  { key: "scheduler", label: "工时计算日志", description: "查看手动触发和定时触发的工时计算记录、操作人、同步时间及人员数量变化。" },
] as const;

export default function AttendanceLogs() {
  const pathname = usePathname();
  const router = useRouter();
  const searchParams = useSearchParams();
  const requested = searchParams.get("tab") || "tasks";
  const active = tabs.some((item) => item.key === requested)
    ? requested
    : "tasks";
  const current = tabs.find((item) => item.key === active) || tabs[0];

  return (
    <div className="page attendance-logs-page">
      <section className="page-hero">
        <p className="eyebrow">ATTENDANCE LOGS</p>
        <h1>考勤日志</h1>
        <p>{current.description}</p>
      </section>
      <div className="tabs attendance-log-tabs" role="tablist">
        {tabs.map((tab) => (
          <button
            key={tab.key}
            type="button"
            className={`tab ${active === tab.key ? "active" : ""}`}
            onClick={() => router.replace(`${pathname}?tab=${tab.key}`, { scroll: false })}
          >
            {tab.label}
          </button>
        ))}
      </div>
      {active === "tasks" ? <AutoScheduleTasks recordsOnly /> : null}
      {active === "submissions" ? <ScheduleSubmissions embedded /> : null}
      {active === "anomalies" ? <Anomalies embedded /> : null}
      {active === "scheduler" ? <WorktimeSchedulerLogs /> : null}
    </div>
  );
}
