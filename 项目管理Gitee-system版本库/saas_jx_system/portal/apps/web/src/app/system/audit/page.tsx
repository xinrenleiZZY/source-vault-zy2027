"use client";

import { Suspense, useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { Bot, FileClock, Globe2, Loader2 } from "lucide-react";

import BotAuditPanel from "@/components/audit/BotAuditPanel";
import OperationsPanel from "@/components/audit/OperationsPanel";
import VisitorsPanel from "@/components/audit/VisitorsPanel";

type AuditTab = "visitors" | "operations" | "bot";

function normalizeAuditTab(value: string | null): AuditTab {
  if (value === "operations" || value === "bot") return value;
  return "visitors";
}

export default function AuditPage() {
  return (
    <Suspense
      fallback={
        <div className="panel hud p-10 text-center" style={{ color: "var(--text-muted)" }}>
          <Loader2 className="w-5 h-5 inline mr-2 animate-spin" />
          正在加载审计日志…
        </div>
      }
    >
      <AuditTabs />
    </Suspense>
  );
}

function AuditTabs() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const requestedTab = searchParams.get("tab");
  const [tab, setTab] = useState<AuditTab>(
    normalizeAuditTab(requestedTab)
  );

  useEffect(() => {
    setTab(normalizeAuditTab(requestedTab));
  }, [requestedTab]);

  const switchTab = (next: AuditTab) => {
    setTab(next);
    router.replace(`/system/audit?tab=${next}`, { scroll: false });
  };

  return (
    <div className="space-y-5 animate-fade-in">
      <div>
        <h1 className="page-title">审计日志</h1>
        <div className="page-subtitle">
          统一查看门户访客访问、IAM 敏感操作与小汇 Bot 调用记录。
        </div>
      </div>

      <div className="panel hud p-1.5">
        <div className="flex flex-wrap gap-1.5" role="tablist" aria-label="审计日志类型">
          <button
            type="button"
            role="tab"
            aria-selected={tab === "visitors"}
            className={`btn-ghost !px-4 !py-2 text-sm ${tab === "visitors" ? "!text-white" : ""}`}
            style={tab === "visitors" ? { background: "var(--accent-gradient)", borderColor: "transparent" } : undefined}
            onClick={() => switchTab("visitors")}
          >
            <Globe2 className="w-4 h-4" />
            访客审计
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={tab === "operations"}
            className={`btn-ghost !px-4 !py-2 text-sm ${tab === "operations" ? "!text-white" : ""}`}
            style={tab === "operations" ? { background: "var(--accent-gradient)", borderColor: "transparent" } : undefined}
            onClick={() => switchTab("operations")}
          >
            <FileClock className="w-4 h-4" />
            操作审计
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={tab === "bot"}
            className={`btn-ghost !px-4 !py-2 text-sm ${tab === "bot" ? "!text-white" : ""}`}
            style={tab === "bot" ? { background: "var(--accent-gradient)", borderColor: "transparent" } : undefined}
            onClick={() => switchTab("bot")}
          >
            <Bot className="w-4 h-4" />
            Bot审计
          </button>
        </div>
      </div>

      <div role="tabpanel">
        {tab === "visitors" && <VisitorsPanel embedded />}
        {tab === "operations" && <OperationsPanel embedded />}
        {tab === "bot" && <BotAuditPanel embedded />}
      </div>
    </div>
  );
}
