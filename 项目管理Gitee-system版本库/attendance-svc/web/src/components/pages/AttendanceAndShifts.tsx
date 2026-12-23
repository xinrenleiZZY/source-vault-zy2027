"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import AttendanceGroups from "@/components/pages/AttendanceGroups";
import Employees from "@/components/pages/Employees";
import Shifts from "@/components/pages/Shifts";
import { useCompanies } from "@/components/useCompanies";

export default function AttendanceAndShifts() {
  const { companyId, setCompanyId } = useCompanies();
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const requested = searchParams.get("tab") || "groups";
  const active = ["groups", "shifts", "assignments"].includes(requested)
    ? requested
    : "groups";
  const description =
    active === "groups"
      ? "查看当前公司有哪些飞书考勤组，以及各考勤组的成员归属。"
      : active === "shifts"
        ? "查看飞书同步的班次时间、午休和规则摘要。"
        : "核对员工当前考勤组、班次和规则分组，并维护本地人员分配。";

  return (
    <div className="page attendance-shifts-page">
      <section className="page-hero">
        <p className="eyebrow">ATTENDANCE & SHIFTS</p>
        <h1>考勤与班次</h1>
        <p>{description}</p>
      </section>
      <div className="tabs" role="tablist">
        <button type="button" className={`tab ${active === "groups" ? "active" : ""}`} onClick={() => router.replace(`${pathname}?tab=groups`, { scroll: false })}>考勤组</button>
        <button type="button" className={`tab ${active === "shifts" ? "active" : ""}`} onClick={() => router.replace(`${pathname}?tab=shifts`, { scroll: false })}>班次信息</button>
        <button type="button" className={`tab ${active === "assignments" ? "active" : ""}`} onClick={() => router.replace(`${pathname}?tab=assignments`, { scroll: false })}>人员分配</button>
      </div>
      {active === "groups" ? (
        <AttendanceGroups embedded sharedCompanyId={companyId} onSharedCompanyChange={setCompanyId} />
      ) : active === "shifts" ? (
        <Shifts embedded sharedCompanyId={companyId} onSharedCompanyChange={setCompanyId} />
      ) : (
        <Employees embedded sharedCompanyId={companyId} onSharedCompanyChange={setCompanyId} />
      )}
    </div>
  );
}
