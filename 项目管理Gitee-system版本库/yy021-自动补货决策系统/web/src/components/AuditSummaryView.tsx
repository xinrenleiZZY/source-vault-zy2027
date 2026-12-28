"use client";

import type { AuditSummary } from "@/lib/api";
import styles from "./AuditSummaryView.module.css";

interface Props {
  summary: AuditSummary | null;
  loading: boolean;
}

function fmtNumber(value: number | null | undefined): string {
  return Number(value || 0).toLocaleString();
}

function fmtTime(value: string | null | undefined): string {
  if (!value) return "-";
  return value.replace("T", " ").slice(0, 19);
}

function Kpi({
  label,
  value,
  tone = "blue",
}: {
  label: string;
  value: string | number;
  tone?: "blue" | "green" | "orange" | "red" | "violet";
}) {
  return (
    <div className={styles.kpi}>
      <span className={styles.kpiLabel}>{label}</span>
      <strong className={`${styles.kpiValue} ${styles[tone]}`}>{value}</strong>
    </div>
  );
}

function BarList({
  title,
  items,
  emptyText,
}: {
  title: string;
  items: Array<{ label: string; sublabel?: string | null; count: number }>;
  emptyText: string;
}) {
  const max = Math.max(...items.map((item) => item.count), 1);
  return (
    <div className={styles.listBlock}>
      <div className={styles.blockTitle}>{title}</div>
      {items.length === 0 ? (
        <div className={styles.emptySmall}>{emptyText}</div>
      ) : (
        <div className={styles.barList}>
          {items.slice(0, 8).map((item, index) => (
            <div className={styles.barRow} key={`${item.label}-${index}`}>
              <div className={styles.barHead}>
                <span className={styles.barLabel}>
                  {item.label}
                  {item.sublabel ? <small>{item.sublabel}</small> : null}
                </span>
                <strong>{fmtNumber(item.count)}</strong>
              </div>
              <div className={styles.barTrack}>
                <span
                  className={styles.barFill}
                  style={{ width: `${Math.max(4, item.count / max * 100)}%` }}
                />
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

export default function AuditSummaryView({ summary, loading }: Props) {
  if (!summary) {
    return (
      <div className={styles.loadingCard}>
        {loading ? "正在汇总审计数据..." : "暂无汇总数据"}
      </div>
    );
  }

  const visitorEventTotal = Object.values(summary.visitors.events || {})
    .reduce((sum, value) => sum + Number(value || 0), 0);
  const visitorSuccess = Number(summary.visitors.results?.success || 0);
  const operationSuccess = Number(summary.operations.results?.success || 0);
  const operationSubmitted = Number(summary.operations.results?.submitted || 0);
  const operationIssues =
    Number(summary.operations.results?.failed || 0)
    + Number(summary.operations.results?.denied || 0);
  const robot = summary.robot;

  return (
    <div className={`${styles.grid} ${loading ? styles.loading : ""}`}>
      <section className={styles.card}>
        <div className={styles.cardHeader}>
          <div>
            <h2>访客数据汇总</h2>
            <p>页面访问、接口调用及用户活跃情况</p>
          </div>
          <span className={styles.rangeTag}>
            {summary.range.start_date} ~ {summary.range.end_date}
          </span>
        </div>
        <div className={styles.kpiGrid}>
          <Kpi label="访问总量" value={fmtNumber(summary.visitors.total)} />
          <Kpi label="独立用户" value={fmtNumber(summary.visitors.unique_users)} tone="violet" />
          <Kpi label="独立IP" value={fmtNumber(summary.visitors.unique_ips)} tone="orange" />
          <Kpi label="页面访问" value={fmtNumber(summary.visitors.events?.page_view)} tone="green" />
          <Kpi label="接口调用" value={fmtNumber(summary.visitors.events?.api_call)} />
          <Kpi
            label="成功占比"
            value={`${visitorEventTotal ? Math.round(visitorSuccess * 100 / visitorEventTotal) : 0}%`}
            tone="green"
          />
        </div>
        <div className={styles.twoColumns}>
          <BarList
            title="应用访问分布"
            items={(summary.visitors.top_apps || []).map((item) => ({
              label: item.app_name || item.app_code,
              sublabel: item.app_code,
              count: item.count,
            }))}
            emptyText="所选区间暂无访问记录"
          />
          <BarList
            title="访问活跃人员"
            items={(summary.visitors.top_users || []).map((item) => ({
              label: item.display_name || item.username,
              sublabel: item.username,
              count: item.count,
            }))}
            emptyText="所选区间暂无人员访问"
          />
        </div>
      </section>

      <section className={styles.card}>
        <div className={styles.cardHeader}>
          <div>
            <h2>操作汇总</h2>
            <p>业务操作数量、执行结果及模块分布</p>
          </div>
          <span className={styles.rangeTag}>共 {fmtNumber(summary.operations.total)} 次</span>
        </div>
        <div className={styles.kpiGrid}>
          <Kpi label="操作总量" value={fmtNumber(summary.operations.total)} />
          <Kpi label="操作人员" value={fmtNumber(summary.operations.unique_users)} tone="violet" />
          <Kpi label="成功" value={fmtNumber(operationSuccess)} tone="green" />
          <Kpi label="已提交" value={fmtNumber(operationSubmitted)} />
          <Kpi label="失败/无权限" value={fmtNumber(operationIssues)} tone="red" />
          <Kpi
            label="取消/中断"
            value={fmtNumber(
              Number(summary.operations.results?.cancelled || 0)
              + Number(summary.operations.results?.interrupted || 0),
            )}
            tone="orange"
          />
        </div>
        <div className={styles.twoColumns}>
          <BarList
            title="模块操作分布"
            items={(summary.operations.top_modules || []).map((item) => ({
              label: item.module_name || item.module_code,
              sublabel: item.module_code,
              count: item.count,
            }))}
            emptyText="所选区间暂无操作记录"
          />
          <BarList
            title="操作活跃人员"
            items={(summary.operations.top_users || []).map((item) => ({
              label: item.display_name || item.username,
              sublabel: item.username,
              count: item.count,
            }))}
            emptyText="所选区间暂无人员操作"
          />
        </div>
      </section>

      <section className={`${styles.card} ${styles.wide}`}>
        <div className={styles.cardHeader}>
          <div>
            <h2>机器人使用人员汇总</h2>
            <p>按主系统提供的门户账号聚合小汇调用次数、成功率与耗时</p>
          </div>
          <span className={styles.rangeTag}>主系统数据</span>
        </div>
        {!robot.available ? (
          <div className={styles.unavailable}>
            {robot.error || "主系统机器人调用审计暂不可用"}
          </div>
        ) : (
          <>
            <div className={styles.kpiGrid}>
              <Kpi label="调用总量" value={fmtNumber(robot.total)} />
              <Kpi label="使用人数" value={fmtNumber(robot.unique_users)} tone="violet" />
              <Kpi label="成功" value={fmtNumber(robot.success)} tone="green" />
              <Kpi label="失败" value={fmtNumber(robot.failed)} tone="red" />
              <Kpi
                label="成功率"
                value={`${robot.total ? Math.round(robot.success * 100 / robot.total) : 0}%`}
                tone="green"
              />
              <Kpi label="平均耗时" value={`${fmtNumber(robot.avg_duration_ms)}ms`} tone="orange" />
            </div>

            <div className={styles.robotMeta}>
              <div className={styles.chipGroup}>
                <span className={styles.chipTitle}>来源</span>
                {(robot.sources || []).map((item) => (
                  <span className={styles.chip} key={item.source}>
                    {item.source} · {fmtNumber(item.count)}
                  </span>
                ))}
              </div>
              <div className={styles.chipGroup}>
                <span className={styles.chipTitle}>常用工具</span>
                {(robot.top_tools || []).slice(0, 12).map((item) => (
                  <span className={styles.chip} key={item.tool}>
                    {item.tool} · {fmtNumber(item.count)}
                  </span>
                ))}
              </div>
            </div>

            <div className={styles.tableWrap}>
              <table className={styles.summaryTable}>
                <thead>
                  <tr>
                    <th>使用人员</th>
                    <th>门户账号</th>
                    <th className={styles.number}>调用次数</th>
                    <th className={styles.number}>成功</th>
                    <th className={styles.number}>失败</th>
                    <th className={styles.number}>平均耗时</th>
                    <th>最近调用</th>
                  </tr>
                </thead>
                <tbody>
                  {robot.users.length === 0 ? (
                    <tr><td colSpan={7} className={styles.emptyCell}>所选区间暂无机器人调用</td></tr>
                  ) : robot.users.map((user) => (
                    <tr key={user.key}>
                      <td>
                        <strong>{user.display_name}</strong>
                      </td>
                      <td>
                        {user.account_matched && user.portal_username
                          ? user.portal_username
                          : <span className={styles.unmatched}>未匹配</span>}
                      </td>
                      <td className={styles.number}>{fmtNumber(user.calls)}</td>
                      <td className={`${styles.number} ${styles.greenText}`}>{fmtNumber(user.success)}</td>
                      <td className={`${styles.number} ${user.failed ? styles.redText : ""}`}>{fmtNumber(user.failed)}</td>
                      <td className={styles.number}>{fmtNumber(user.avg_duration_ms)}ms</td>
                      <td>{fmtTime(user.last_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        )}
      </section>

      <section className={`${styles.card} ${styles.wide}`}>
        <div className={styles.cardHeader}>
          <div>
            <h2>人员汇总</h2>
            <p>按门户账号合并本系统访客、业务操作与小汇机器人调用活跃情况</p>
          </div>
          <span className={styles.rangeTag}>
            共 {fmtNumber(summary.personnel.length)} 人
          </span>
        </div>
        <div className={styles.tableWrap}>
          <table className={styles.summaryTable}>
            <thead>
              <tr>
                <th>人员</th>
                <th>门户账号</th>
                <th className={styles.number}>访客访问</th>
                <th className={styles.number}>业务操作</th>
                <th className={styles.number}>小汇调用</th>
                <th className={styles.number}>合计活跃</th>
                <th>最近活跃</th>
              </tr>
            </thead>
            <tbody>
              {summary.personnel.length === 0 ? (
                <tr><td colSpan={7} className={styles.emptyCell}>所选区间暂无人员活动</td></tr>
              ) : summary.personnel.map((person) => (
                <tr key={person.key}>
                  <td><strong>{person.display_name || person.username || "未匹配账号"}</strong></td>
                  <td>{person.username || <span className={styles.unmatched}>未匹配</span>}</td>
                  <td className={styles.number}>{fmtNumber(person.visitor_count)}</td>
                  <td className={styles.number}>{fmtNumber(person.operation_count)}</td>
                  <td className={styles.number}>{fmtNumber(person.robot_count)}</td>
                  <td className={`${styles.number} ${styles.violetText}`}>{fmtNumber(person.total_count)}</td>
                  <td>{fmtTime(person.last_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
