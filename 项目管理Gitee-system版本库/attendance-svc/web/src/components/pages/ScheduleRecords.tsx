"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import AutoScheduleTasks from "@/components/pages/AutoScheduleTasks";
import ScheduleSubmissions from "@/components/pages/ScheduleSubmissions";

export default function ScheduleRecords() {
  const pathname = usePathname();
  const router = useRouter();
  const searchParams = useSearchParams();
  const active = searchParams.get("tab") === "submissions" ? "submissions" : "tasks";

  const selectTab = (tab: "tasks" | "submissions") => {
    router.replace(`${pathname}?tab=${tab}`, { scroll: false });
  };

  return (
    <div className="page schedule-records-page">
      <section className="page-hero">
        <p className="eyebrow">SCHEDULE TASK & SUBMISSION</p>
        <h1>任务提交记录</h1>
        <p>排班任务结果记录本地生成过程；排班提交记录记录提交飞书的检查与结果。</p>
      </section>
      <div className="tabs schedule-record-tabs" role="tablist">
        <button
          type="button"
          role="tab"
          aria-selected={active === "tasks"}
          className={`tab ${active === "tasks" ? "active" : ""}`}
          onClick={() => selectTab("tasks")}
        >
          排班任务结果
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={active === "submissions"}
          className={`tab ${active === "submissions" ? "active" : ""}`}
          onClick={() => selectTab("submissions")}
        >
          排班提交记录
        </button>
      </div>
      {active === "tasks" ? (
        <AutoScheduleTasks recordsOnly />
      ) : (
        <ScheduleSubmissions embedded />
      )}
    </div>
  );
}
