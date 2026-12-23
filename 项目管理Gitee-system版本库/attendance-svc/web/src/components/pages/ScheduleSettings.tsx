"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";
import Bindings from "@/components/pages/Bindings";
import Rules from "@/components/pages/Rules";
import Adjustments from "@/components/pages/Adjustments";
import { useCompanies } from "@/components/useCompanies";

export default function ScheduleSettings() {
  const { companies, companyId, setCompanyId, loading } = useCompanies();
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const requested = searchParams.get("tab") || "rules";
  const active = ["rules", "bindings", "adjustments"].includes(requested)
    ? requested
    : "rules";
  const [ruleSignal, setRuleSignal] = useState(0);
  const [bindingSignal, setBindingSignal] = useState(0);
  const [adjustmentSignal, setAdjustmentSignal] = useState(0);

  const switchTab = (tab: "rules" | "bindings" | "adjustments") => {
    router.replace(`${pathname}?tab=${tab}`, { scroll: false });
  };
  const description =
    active === "rules"
      ? "排班规则定义哪一天上班或休息，通过循环周期或固定休息日配置。"
      : active === "bindings"
        ? "规则绑定把考勤组、班次、规则分组与排班规则关联起来。"
        : "排班人工调整用于指定员工在一定日期范围内的临时班次或休息安排。";

  return (
    <div className="page schedule-settings-page">
      <section className="page-hero">
        <p className="eyebrow">SCHEDULE SETTINGS</p>
        <h1>排班设置</h1>
        <p>{description}</p>
      </section>
      <div className="toolbar schedule-settings-toolbar">
        <select className="select" value={companyId} onChange={(event) => setCompanyId(event.target.value)} disabled={loading}>
          {companies.map((company) => <option key={company.company_id} value={company.company_id}>{company.company_name}</option>)}
        </select>
        {active === "rules" ? <button type="button" className="btn" onClick={() => setRuleSignal((value) => value + 1)} disabled={!companyId}>＋ 新建规则</button> : null}
        {active === "bindings" ? <button type="button" className="btn" onClick={() => setBindingSignal((value) => value + 1)} disabled={!companyId}>＋ 新增绑定</button> : null}
        {active === "adjustments" ? <button type="button" className="btn" onClick={() => setAdjustmentSignal((value) => value + 1)} disabled={!companyId}>＋ 发起临时调整</button> : null}
      </div>
      <div className="tabs" role="tablist">
        <button type="button" className={`tab ${active === "rules" ? "active" : ""}`} onClick={() => switchTab("rules")}>排班规则</button>
        <button type="button" className={`tab ${active === "bindings" ? "active" : ""}`} onClick={() => switchTab("bindings")}>规则绑定</button>
        <button type="button" className={`tab ${active === "adjustments" ? "active" : ""}`} onClick={() => switchTab("adjustments")}>排班人工调整</button>
      </div>
      {active === "rules" ? (
        <Rules embedded sharedCompanyId={companyId} onSharedCompanyChange={setCompanyId} createSignal={ruleSignal} />
      ) : active === "bindings" ? (
        <Bindings embedded sharedCompanyId={companyId} onSharedCompanyChange={setCompanyId} createSignal={bindingSignal} />
      ) : (
        <Adjustments embedded sharedCompanyId={companyId} onSharedCompanyChange={setCompanyId} createSignal={adjustmentSignal} />
      )}
    </div>
  );
}
