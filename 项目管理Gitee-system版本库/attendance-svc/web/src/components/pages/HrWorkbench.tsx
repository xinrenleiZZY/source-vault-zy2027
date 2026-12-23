"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { useCompanies } from "@/components/useCompanies";
import { api, type Connector, type ScheduleTask } from "@/lib/attendance-api";
import {
  navGroupLinks,
  type HrNavigation,
  type HrNavLink,
} from "@/lib/hr-navigation-runtime";

interface RecentVisit {
  label: string;
  href: string;
  visited_at: string;
}

const RECENT_KEY = "hr-system.recent-pages";

export default function HrWorkbench() {
  const { companies, companyId, setCompanyId, loading: companiesLoading } =
    useCompanies();
  const [connectors, setConnectors] = useState<Connector[]>([]);
  const [failedTasks, setFailedTasks] = useState<ScheduleTask[]>([]);
  const [navigation, setNavigation] = useState<HrNavigation>({
    direct_links: [],
    groups: [],
  });
  const [recent, setRecent] = useState<RecentVisit[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    try {
      const stored = JSON.parse(localStorage.getItem(RECENT_KEY) || "[]");
      setRecent(Array.isArray(stored) ? stored.slice(0, 6) : []);
    } catch {
      setRecent([]);
    }
  }, []);

  useEffect(() => {
    let cancelled = false;
    Promise.allSettled([
      fetch("/api/hr/v1/navigation", { cache: "no-store" }).then((response) =>
        response.json(),
      ),
      companyId ? api.connectors(companyId) : Promise.resolve([]),
      api.scheduleTasks("FAILED").catch(() => []),
    ]).then(([navResult, connectorResult, taskResult]) => {
      if (cancelled) return;
      if (navResult.status === "fulfilled") {
        setNavigation({
          direct_links: navResult.value?.direct_links || [],
          groups: navResult.value?.groups || [],
        });
      }
      setConnectors(
        connectorResult.status === "fulfilled" ? connectorResult.value || [] : [],
      );
      setFailedTasks(
        taskResult.status === "fulfilled" ? taskResult.value || [] : [],
      );
      setLoading(false);
    });
    return () => {
      cancelled = true;
    };
  }, [companyId]);

  const company = companies.find((item) => item.company_id === companyId);
  const connectorErrors = connectors.filter((item) => item.status === "ERROR");
  const todoItems = useMemo(
    () => [
      ...failedTasks.map((task) => ({
        title: "排班任务失败",
        detail: `${task.month_from}${task.month_to !== task.month_from ? ` 至 ${task.month_to}` : ""} · ${task.failed_items} 项失败`,
        href: "/hr/attendance/scheduling/submissions",
      })),
      ...(connectorErrors.length
        ? [
            {
              title: "飞书同步异常",
              detail: `${connectorErrors.length} 个连接器需要检查`,
              href: "/hr/integration/connectors",
            },
          ]
        : []),
    ],
    [connectorErrors.length, failedTasks],
  );
  const reminders = connectors
    .filter((item) => item.status !== "ACTIVE")
    .map((item) => ({
      title: `${item.connector_name}：${item.status}`,
      detail: item.last_error || "最近一次同步未成功，请检查机器人授权。",
      href: "/hr/integration/connectors",
    }));
  const quickLinks = useMemo(
    () =>
      navigation.groups
        .flatMap((group) => navGroupLinks(group))
        .filter((link) => !link.disabled)
        .slice(0, 8),
    [navigation.groups],
  );

  return (
    <div className="page hr-workbench-page">
      <section className="page-hero hr-workbench-hero">
        <div>
          <p className="eyebrow">HR SYSTEM / WORKBENCH</p>
          <h1>工作台</h1>
          <p>
            {companiesLoading
              ? "正在读取公司信息…"
              : company?.company_name || "请选择公司"}
          </p>
        </div>
        {companies.length > 1 ? (
          <select
            className="select"
            value={companyId}
            onChange={(event) => setCompanyId(event.target.value)}
            aria-label="当前公司"
          >
            {companies.map((item) => (
              <option key={item.company_id} value={item.company_id}>
                {item.company_name}
              </option>
            ))}
          </select>
        ) : null}
      </section>

      {loading ? <div className="card empty-state">正在汇总工作台数据…</div> : null}
      <div className="hr-workbench-grid">
        <section className="card hr-workbench-panel">
          <div className="card-head">
            <h2>待办事项</h2>
            <span className="badge">{todoItems.length}</span>
          </div>
          <div className="hr-workbench-list">
            {todoItems.length ? (
              todoItems.map((item) => (
                <Link key={`${item.title}-${item.detail}`} href={item.href}>
                  <strong>{item.title}</strong>
                  <span>{item.detail}</span>
                </Link>
              ))
            ) : (
              <div className="empty-state">当前没有待处理事项。</div>
            )}
          </div>
        </section>

        <section className="card hr-workbench-panel">
          <div className="card-head">
            <h2>数据提醒</h2>
            <span className="badge">{reminders.length}</span>
          </div>
          <div className="hr-workbench-list">
            {reminders.length ? (
              reminders.map((item) => (
                <Link key={item.title} href={item.href}>
                  <strong>{item.title}</strong>
                  <span>{item.detail}</span>
                </Link>
              ))
            ) : (
              <div className="empty-state">当前公司连接器状态正常。</div>
            )}
          </div>
        </section>

        <section className="card hr-workbench-panel">
          <div className="card-head">
            <h2>快捷入口</h2>
            <span className="badge">{quickLinks.length}</span>
          </div>
          <div className="hr-workbench-shortcuts">
            {quickLinks.map((link: HrNavLink) => (
              <Link key={link.key} href={link.href}>
                <strong>{link.label}</strong>
                <span>{link.href}</span>
              </Link>
            ))}
          </div>
        </section>

        <section className="card hr-workbench-panel">
          <div className="card-head">
            <h2>最近访问</h2>
            <span className="badge">{recent.length}</span>
          </div>
          <div className="hr-workbench-list">
            {recent.length ? (
              recent.map((item) => (
                <Link key={`${item.href}-${item.visited_at}`} href={item.href}>
                  <strong>{item.label}</strong>
                  <span>{new Date(item.visited_at).toLocaleString("zh-CN")}</span>
                </Link>
              ))
            ) : (
              <div className="empty-state">访问业务页面后会记录在这里。</div>
            )}
          </div>
        </section>
      </div>
    </div>
  );
}
