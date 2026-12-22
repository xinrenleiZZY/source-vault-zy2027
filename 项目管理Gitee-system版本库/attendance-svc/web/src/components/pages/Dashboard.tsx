"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { useCompanies } from "@/components/useCompanies";
import { api } from "@/lib/attendance-api";

export default function Dashboard() {
  const { companies, companyId, setCompanyId, loading, error, setError } =
    useCompanies();
  const [summary, setSummary] = useState<Record<string, unknown> | null>(null);

  useEffect(() => {
    if (!companyId) return;
    setError("");
    api
      .overview(companyId)
      .then(setSummary)
      .catch((exc) =>
        setError(exc instanceof Error ? exc.message : "仪表盘加载失败"),
      );
  }, [companyId, setError]);

  const latest = summary?.latest_run as
    | { status?: string; anomaly_count?: number }
    | null;

  return (
    <div className="page dashboard-page">
      <section className="page-hero dashboard-hero">
        <div>
          <p className="eyebrow">OVERVIEW / DASHBOARD</p>
          <h1>考勤运营仪表盘</h1>
          <p>
            汇总企业排班规模、规则完备度与最近运行状态，并为搜索、排班和日常维护提供统一入口。
          </p>
        </div>
        <div className="dashboard-hero-actions">
          <Link className="btn" href="/schedules/generate">
            生成未来排班
          </Link>
          <Link className="btn-secondary" href="/overview/search">
            全局搜索
          </Link>
        </div>
      </section>

      <div className="toolbar">
        <select
          className="select"
          value={companyId}
          onChange={(event) => setCompanyId(event.target.value)}
          disabled={loading || !companies.length}
        >
          {!companies.length && <option value="">暂无公司</option>}
          {companies.map((company) => (
            <option key={company.company_id} value={company.company_id}>
              {company.company_name}
            </option>
          ))}
        </select>
        <span className="toolbar-caption">数据域隔离 · 飞书写入关闭</span>
      </div>

      {error && <div className="card error">{error}</div>}

      <div className="metrics">
        <article className="metric">
          <span>参与排班人员</span>
          <strong>{String(summary?.employee_count ?? "—")}</strong>
          <small>公司台账 {String(summary?.roster_count ?? "—")} 人</small>
        </article>
        <article className="metric">
          <span>排班规则</span>
          <strong>{String(summary?.rule_count ?? "—")}</strong>
          <small>版本化规则</small>
        </article>
        <article className="metric">
          <span>有效绑定</span>
          <strong>{String(summary?.binding_count ?? "—")}</strong>
          <small>考勤组 + 班次 + 规则分组</small>
        </article>
        <article className="metric">
          <span>最近异常</span>
          <strong>{latest?.anomaly_count ?? 0}</strong>
          <small>{latest?.status || "尚未生成"}</small>
        </article>
      </div>

      <div className="dashboard-grid">
        <section className="card dashboard-workbench">
          <div className="card-head">
            <div>
              <p className="eyebrow">WORKBENCH</p>
              <h2>常用工作台</h2>
            </div>
            <span className="badge ok">一键进入</span>
          </div>
          <div className="dashboard-actions">
            <Link href="/schedules" className="dashboard-action">
              <span className="dashboard-action-icon">月</span>
              <span>
                <strong>查看月度排班</strong>
                <small>按人员和日期检查未来班次矩阵</small>
              </span>
            </Link>
            <Link href="/rules" className="dashboard-action">
              <span className="dashboard-action-icon">规</span>
              <span>
                <strong>维护排班规则</strong>
                <small>创建大小周、单休与 N 天循环</small>
              </span>
            </Link>
            <Link href="/rules/calendar" className="dashboard-action">
              <span className="dashboard-action-icon">历</span>
              <span>
                <strong>节假日与特殊日期</strong>
                <small>中国通用节假日已自动建档</small>
              </span>
            </Link>
            <Link href="/organization/connectors" className="dashboard-action">
              <span className="dashboard-action-icon">联</span>
              <span>
                <strong>同步飞书来源</strong>
                <small>刷新考勤组、人员和班次快照</small>
              </span>
            </Link>
          </div>
        </section>

        <section className="card">
          <div className="card-head">
            <div>
              <p className="eyebrow">STATUS</p>
              <h2>运行状态</h2>
            </div>
            <span
              className={`badge ${
                Number(latest?.anomaly_count || 0) > 0 ? "warn" : "ok"
              }`}
            >
              {latest?.status || "待生成"}
            </span>
          </div>
          <div className="dashboard-status">
            <div>
              <span className="status-orb is-good" />
              <div>
                <strong>企业门户</strong>
                <small>身份与权限链已连接</small>
              </div>
            </div>
            <div>
              <span className="status-orb is-good" />
              <div>
                <strong>飞书数据</strong>
                <small>只读快照同步模式</small>
              </div>
            </div>
            <div>
              <span
                className={`status-orb ${
                  Number(latest?.anomaly_count || 0) > 0 ? "is-warn" : "is-good"
                }`}
              />
              <div>
                <strong>排班计算</strong>
                <small>{latest?.anomaly_count ?? 0} 条待处理异常</small>
              </div>
            </div>
          </div>
        </section>
      </div>
    </div>
  );
}
