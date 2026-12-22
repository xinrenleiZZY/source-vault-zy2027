import { Fragment, useMemo, useState } from 'react';
import {
  ArrowLeftOutlined,
  ApartmentOutlined,
  ClockCircleOutlined,
  CloudServerOutlined,
  DeploymentUnitOutlined,
  ReloadOutlined,
  SafetyCertificateOutlined,
  ThunderboltOutlined
} from '@ant-design/icons';
import { Button, Select, Space, Tooltip } from 'antd';
import { keepPreviousData, useQuery } from '@tanstack/react-query';
import dayjs from 'dayjs';
import { useNavigate } from 'react-router-dom';

import { get } from '../api/client';
import { fmtClock, fmtTime } from '../utils/format';
import { useI18n } from '../i18n/I18nContext';

interface LiveStep {
  id: string;
  step_no: number;
  kind: string;
  status: string;
  queued_at: number;
  run_after: number;
  started_at: number;
  finished_at: number;
  duration_ms: number;
  attempts: number;
  error?: string;
  job_id?: string;
  job_status?: string;
  progress?: { text?: string };
}

interface LiveFlow {
  id: string;
  campaign_id: number;
  campaign_name: string;
  campaign_status: string;
  account_id: string;
  account_name: string;
  account_port: number;
  status: string;
  created_at: number;
  updated_at: number;
  steps: LiveStep[];
}

interface LiveAccount {
  id: string;
  name: string;
  username: string;
  cdp_port: number;
  profile_dir: string;
  flow_count: number;
  running_flows: number;
  activity_status: 'idle' | 'busy' | 'starting' | 'offline';
  idle_since: number;
  browser: {
    online: boolean;
    cdp: { reachable?: boolean; browser?: string; error?: string };
  };
  session: {
    job_id: string;
    status: string;
    started_at: number;
    finished_at: number;
    login_reused: boolean;
    chat_ok: boolean;
    monitor_ok: boolean;
  };
  queue: {
    running?: boolean;
    depth?: number;
    current?: { id?: string; type?: string; account_id?: string } | null;
  };
}

interface LiveDashboardData {
  server_time: number;
  window: { minutes: number; from: number; to: number };
  metrics: {
    active_accounts: number;
    active_flows: number;
    completed_flows: number;
    failed_flows: number;
    running_workers: number;
    queue_depth: number;
    work_minutes: number;
    success_rate: number;
  };
  queue: { concurrency?: number; depth?: number };
  accounts: LiveAccount[];
  flows: LiveFlow[];
}

const KIND: Record<string, { label: string; short: string; color: string }> = {
  advance: { label: '启动 / 联系', short: '→', color: '#3b8cff' },
  collect: { label: '自动采集', short: '↓', color: '#22c55e' },
  audit: { label: '补分析 / 推送', short: '✓', color: '#f59e0b' }
};

const KIND_LABEL_KEY: Record<string, string> = {
  advance: 'actionStart',
  collect: 'actionCollect',
  audit: 'auditPush',
};

const STATUS_CN: Record<string, string> = {
  running: '运行中',
  pending: '待执行',
  queued: '已排队',
  done: '已完成',
  failed: '失败',
  canceled: '已取消'
};

const STATUS_KEY: Record<string, string> = {
  running: 'running',
  pending: 'waiting',
  queued: 'queued',
  done: 'done',
  failed: 'failed',
  canceled: 'canceled',
};

const ACTIVITY_CN: Record<string, string> = {
  idle: '空闲',
  busy: '运行中',
  starting: '启动中',
  offline: '离线'
};

const ACTIVITY_KEY: Record<string, string> = {
  idle: 'idle',
  busy: 'running',
  starting: 'starting',
  offline: 'offline',
};

const durationText = (ms: number, waitingText = '等待') => {
  if (!ms) return waitingText;
  if (ms < 1000) return `${ms}ms`;
  if (ms < 60000) return `${(ms / 1000).toFixed(1)}s`;
  return `${(ms / 60000).toFixed(1)}m`;
};

const durationSince = (at: number, minuteUnit = '分钟', secondUnit = '秒') => {
  if (!at) return '-';
  return dayjs().diff(dayjs(at), 'minute') >= 1
    ? `${dayjs().diff(dayjs(at), 'minute')} ${minuteUnit}`
    : `${Math.max(1, dayjs().diff(dayjs(at), 'second'))} ${secondUnit}`;
};

export default function LiveFlowDashboard() {
  const navigate = useNavigate();
  const { t } = useI18n();
  const [accountId, setAccountId] = useState('');
  const [windowMinutes, setWindowMinutes] = useState(60);
  const dashboard = useQuery({
    queryKey: ['live-flow-dashboard', accountId, windowMinutes],
    queryFn: () => get<LiveDashboardData>('/api/flows/dashboard', {
      account_id: accountId || undefined,
      window_minutes: windowMinutes
    }),
    placeholderData: keepPreviousData,
    refetchInterval: 5000
  });

  const data = dashboard.data;
  const accounts = data?.accounts || [];
  const focusedAccount = accountId
    ? accounts.find((item) => item.id === accountId)
    : undefined;
  const visibleAccounts = accountId
    ? accounts.filter((item) => item.id === accountId)
    : accounts;
  const flows = data?.flows || [];
  const failedItems = flows.filter((flow) =>
    flow.status === 'failed' || flow.steps.some((step) => step.status === 'failed')
  ).slice(0, 5);

  const timeTicks = useMemo(() => {
    if (!data) return [];
    const from = data.window.from;
    const span = Math.max(1, data.window.to - from);
    return Array.from({ length: 8 }, (_, index) => {
      const at = from + span * index / 7;
      return { at, label: fmtClock(at) };
    });
  }, [data]);

  const percent = (value?: number) => {
    if (!data || !value) return 0;
    return Math.max(
      0,
      Math.min(100, (value - data.window.from) / Math.max(1, data.window.to - data.window.from) * 100)
    );
  };

  const openFlow = (flow: LiveFlow, step?: LiveStep) => {
    const params = new URLSearchParams({
      campaign_id: String(flow.campaign_id),
      flow_id: flow.id
    });
    if (step?.id) params.set('step_id', step.id);
    navigate(`/task-center?${params.toString()}`);
  };

  return (
    <div className={`live-flow-page${accountId ? ' is-account-focus' : ''}`}>
      <header className="live-flow-header">
        <div className="live-flow-brand">
          <span className="live-flow-mark"><DeploymentUnitOutlined /></span>
          <div>
            <h1>{t('liveTitle')}</h1>
            <p>{t('liveSubtitle')}</p>
          </div>
        </div>
        <div className="live-flow-header-actions">
          {accountId ? (
            <Button
              icon={<ArrowLeftOutlined />}
              onClick={() => setAccountId('')}
            >
              {t('allAccounts')}
            </Button>
          ) : null}
          <Select
            value={accountId || 'all'}
            onChange={(value) => setAccountId(value === 'all' ? '' : value)}
            options={[
              { value: 'all', label: t('allAccountChannels') },
              ...accounts.map((account) => ({
                value: account.id,
                label: `${account.name} · ${account.cdp_port}`
              }))
            ]}
          />
          <Select
            value={windowMinutes}
            onChange={setWindowMinutes}
            options={[
              { value: 30, label: t('recent30m') },
              { value: 60, label: t('recent1h') },
              { value: 180, label: t('recent3h') },
              { value: 480, label: t('recent8h') }
            ]}
          />
          <Button
            icon={<ReloadOutlined />}
            loading={dashboard.isFetching}
            onClick={() => void dashboard.refetch()}
          >
            {t('refresh')}
          </Button>
          <span className={`live-flow-pulse ${dashboard.isError ? 'is-error' : ''}`}>
            {dashboard.isError ? t('connectionError') : 'LIVE · 2s'}
          </span>
        </div>
      </header>

      <section className="live-flow-metrics">
        <Metric code="ON" label={t('activeAccounts')} value={data?.metrics.active_accounts ?? '-'} suffix={`/ ${accounts.length}`} accent="green" />
        <Metric code="FL" label={t('activeFlows')} value={data?.metrics.active_flows ?? '-'} suffix={t('countUnit')} accent="blue" />
        <Metric code="WK" label={t('runningWorkers')} value={data?.metrics.running_workers ?? '-'} suffix={t('workerUnit')} accent="cyan" />
        <Metric code="Q" label={t('queueJobs')} value={data?.metrics.queue_depth ?? '-'} suffix={t('itemUnit')} accent="amber" />
        <Metric code="OK" label={t('completedInWindow')} value={data?.metrics.completed_flows ?? '-'} suffix={t('countUnit')} accent="green" />
        <Metric code="%" label={t('successRate')} value={data?.metrics.success_rate ?? '-'} suffix="%" accent="purple" />
      </section>

      <div className="live-flow-concurrency-note">
        <DeploymentUnitOutlined />
        <span>
          {t('liveRule', '', { count: data?.metrics.active_flows ?? 0 })}
        </span>
      </div>

      <main className={`live-flow-layout${accountId ? ' is-account-focus' : ''}`}>
        <section className={`live-flow-board${accountId ? ' is-focused' : ' is-compact'}`}>
          <div className="live-flow-board-head">
            <div className="live-flow-zone">
              <span>SELECT ZONE</span>
              <strong>{focusedAccount?.name || t('allAccounts')}</strong>
              <small>{focusedAccount ? t('focusHelp') : t('clickAccountFocus')}</small>
            </div>
            <div className="live-flow-axis">
              {timeTicks.map((tick) => (
                <span key={tick.at} style={{ left: `${percent(tick.at)}%` }}>{tick.label}</span>
              ))}
            </div>
            <div className="live-flow-view-toggle">
              <span className="is-active">{t('realtime2d')}</span>
              <Tooltip title={t('mode3dDisabled')}>
                <span>3D</span>
              </Tooltip>
            </div>
          </div>

          <div className="live-flow-board-body">
            {dashboard.isLoading ? (
              <div className="live-flow-placeholder">{t('loadingLive')}</div>
            ) : !visibleAccounts.length ? (
              <div className="live-flow-placeholder">{t('noAccountChannels')}</div>
            ) : visibleAccounts.map((account, accountIndex) => {
              const accountFlows = flows.filter((flow) => flow.account_id === account.id);
              const shownFlows = accountId ? accountFlows : accountFlows.slice(0, 3);
              return (
                <section
                  className={`live-flow-lane${accountId === account.id ? ' is-focused' : ''}`}
                  key={account.id}
                >
                  <button
                    type="button"
                    className="live-flow-lane-rail"
                    onClick={() => setAccountId(account.id)}
                    aria-label={t('focusFlowAria', '', { account: account.name })}
                  >
                    <span>LINE {String(accountIndex + 1).padStart(2, '0')}</span>
                    <strong>{account.name}</strong>
                    <small>:{account.cdp_port}</small>
                    <i className={account.activity_status === 'offline' ? '' : 'is-online'} />
                    <em>{accountId === account.id ? 'FOCUSED' : t('clickFocus')}</em>
                  </button>
                  <div className="live-flow-lane-content">
                    <div className="live-flow-sequence">
                      <article className={`live-flow-node live-flow-session-node is-${account.activity_status}`}>
                        <span className="live-flow-node-kicker">LIVE SESSION</span>
                        <strong>{account.activity_status === 'offline' ? t('browserOffline') : t('browserOnline')}</strong>
                        <small>
                          {account.session.started_at
                            ? t('startedAt', '', { time: fmtTime(account.session.started_at, false) })
                            : t('startTimeUnknown')}
                        </small>
                        <div className="live-flow-node-flags">
                          <span>:{account.cdp_port}</span>
                          <span>{account.session.monitor_ok ? 'MONITOR' : 'NO MONITOR'}</span>
                          <span>{account.session.chat_ok ? 'CHAT' : 'NO CHAT'}</span>
                        </div>
                        <em>{t(ACTIVITY_KEY[account.activity_status] || account.activity_status, ACTIVITY_CN[account.activity_status] || account.activity_status)}</em>
                        <i />
                      </article>

                      {shownFlows.length ? shownFlows.map((flow) => (
                        <Fragment key={flow.id}>
                          <span className={`live-flow-link is-${flow.status}`}><i /></span>
                          <button
                            className={`live-flow-node live-flow-task-node is-${flow.status}`}
                            onClick={() => openFlow(flow)}
                          >
                            <span className="live-flow-node-kicker">TASK #{flow.campaign_id}</span>
                            <strong>{flow.campaign_name}</strong>
                            <small>{flow.id}</small>
                            <em>{t(STATUS_KEY[flow.status] || flow.status, STATUS_CN[flow.status] || flow.status)}</em>
                            <i />
                          </button>
                          {flow.steps.length ? flow.steps.map((step) => {
                            const kind = KIND[step.kind] || {
                              label: step.kind,
                              short: step.kind.slice(0, 1),
                              color: '#8b98ad'
                            };
                            return (
                              <Fragment key={step.id}>
                                <span className={`live-flow-link is-${step.status}`}><i /></span>
                                <Tooltip
                                  title={
                                    <div>
                                      <b>{t(KIND_LABEL_KEY[step.kind] || step.kind, kind.label)}</b>
                                      <div>{t('stepStatus', '', { status: t(STATUS_KEY[step.status] || step.status, STATUS_CN[step.status] || step.status) })}</div>
                                      <div>{step.progress?.text || step.error || t('noProgress')}</div>
                                    </div>
                                  }
                                >
                                  <button
                                    className={`live-flow-node live-flow-process-node is-${step.status}`}
                                    style={{ borderTopColor: kind.color }}
                                    onClick={() => openFlow(flow, step)}
                                  >
                                    <span className="live-flow-node-kicker">
                                      S{String(step.step_no).padStart(2, '0')}
                                    </span>
                                    <strong>
                                      <i style={{ background: kind.color }}>{kind.short}</i>
                                      {t(KIND_LABEL_KEY[step.kind] || step.kind, kind.label)}
                                    </strong>
                                    <small>{durationText(step.duration_ms, t('waiting'))}</small>
                                    <em>{t(STATUS_KEY[step.status] || step.status, STATUS_CN[step.status] || step.status)}</em>
                                    <span className="live-flow-node-dot" />
                                  </button>
                                </Tooltip>
                              </Fragment>
                            );
                          }) : (
                            <>
                              <span className="live-flow-link is-pending"><i /></span>
                              <div className="live-flow-node live-flow-waiting-node">
                                <span className="live-flow-node-kicker">PIPELINE</span>
                                <strong>{t('waitingSteps')}</strong>
                                <small>{t('flowCreated')}</small>
                              </div>
                            </>
                          )}
                        </Fragment>
                      )) : (
                        <>
                          <span className={`live-flow-link is-${account.activity_status}`}><i /></span>
                          <div className={`live-flow-node live-flow-idle-node is-${account.activity_status}`}>
                            <span className="live-flow-node-kicker">QUEUE</span>
                            <strong>
                              {account.activity_status === 'idle' ? `WAITING · ${t('waitingTask')}` : t('channelNotReady')}
                            </strong>
                            <small>
                              {t('queueDepthIdle', '', {
                                depth: account.queue.depth || 0,
                                duration: durationSince(
                                  account.idle_since || account.session.started_at,
                                  t('minuteUnit'),
                                  t('secondUnit'),
                                ),
                              })}
                            </small>
                            <em>{account.activity_status === 'idle' ? 'IDLE' : 'STANDBY'}</em>
                            <i />
                          </div>
                        </>
                      )}
                    </div>
                  </div>
                </section>
              );
            })}
          </div>
        </section>

        <aside className="live-flow-side">
          <section className="live-flow-side-card live-flow-overview">
            <h2><ThunderboltOutlined /> DATA OVERVIEW</h2>
            <div className="live-flow-overview-grid">
              <div><b>{data?.metrics.work_minutes ?? '-'}</b><span>{t('workMinutes')}</span></div>
              <div><b>{data?.metrics.active_flows ?? '-'}</b><span>{t('activeFlows')}</span></div>
              <div><b>{data?.metrics.failed_flows ?? '-'}</b><span>{t('failedFlows')}</span></div>
              <div><b>{data?.queue.depth ?? 0}</b><span>{t('globalQueue')}</span></div>
            </div>
            <p>{t('trendWindow', '', {
              minutes: data?.window.minutes || windowMinutes,
              time: fmtTime(data?.server_time, false),
            })}</p>
          </section>

          <section className="live-flow-side-card">
            <h2><CloudServerOutlined /> WORKER MAP</h2>
            <div className="live-flow-worker-grid">
              {accounts.map((account) => (
                <button
                  key={account.id}
                  className={
                    account.activity_status === 'busy'
                      ? 'is-busy'
                      : account.activity_status === 'idle'
                        ? 'is-ready'
                        : ''
                  }
                  onClick={() => setAccountId(account.id)}
                >
                  <span>{account.name}</span>
                  <b>
                    {account.activity_status === 'busy'
                      ? 'BUSY'
                      : account.activity_status === 'idle'
                        ? 'IDLE'
                        : account.activity_status === 'starting'
                          ? 'START'
                          : 'OFFLINE'}
                  </b>
                  <small>:{account.cdp_port} · {t('flowsSuffix', '', { count: account.running_flows })}</small>
                </button>
              ))}
            </div>
          </section>

          <section className="live-flow-side-card">
            <h2><SafetyCertificateOutlined /> ATTENTION</h2>
            {failedItems.length ? failedItems.map((flow) => (
              <button className="live-flow-alert-row" key={flow.id} onClick={() => openFlow(flow)}>
                <i />
                <span>
                  <b>{flow.campaign_name}</b>
                  <small>{flow.account_name} · {fmtTime(flow.updated_at, false)}</small>
                </span>
              </button>
            )) : (
              <div className="live-flow-clear">
                <span>✓</span>
                {t('noFailedFlows')}
              </div>
            )}
          </section>

          <section className="live-flow-side-card live-flow-legend">
            <h2><ClockCircleOutlined /> {t('stateLegend')}</h2>
            <Space wrap>
              <Legend color="#22c55e" text={t('done')} />
              <Legend color="#38bdf8" text={t('running')} />
              <Legend color="#eab308" text={t('waiting')} />
              <Legend color="#ef4444" text={t('failed')} />
              <Legend color="#64748b" text={t('canceledIdle')} />
            </Space>
          </section>
        </aside>
      </main>
    </div>
  );
}

function Metric({ code, label, value, suffix, accent }: {
  code: string;
  label: string;
  value: string | number;
  suffix: string;
  accent: string;
}) {
  return (
    <div className={`live-flow-metric accent-${accent}`}>
      <i>{code}</i>
      <div>
        <span>{label}</span>
        <b>{value}<small>{suffix}</small></b>
      </div>
    </div>
  );
}

function Legend({ color, text }: { color: string; text: string }) {
  return <span className="live-flow-legend-item"><i style={{ background: color }} />{text}</span>;
}

