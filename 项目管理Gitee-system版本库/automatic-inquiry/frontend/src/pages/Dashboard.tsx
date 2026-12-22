import { useEffect, useMemo } from 'react';
import { Button, Card, Col, Empty, List, Row, Space, Tag, Tooltip, Typography } from 'antd';
import {
  ApiOutlined,
  CloudServerOutlined,
  CommentOutlined,
  ClockCircleOutlined,
  DollarOutlined,
  FileSearchOutlined,
  HistoryOutlined,
  LineChartOutlined,
  MessageOutlined,
  PlayCircleOutlined,
  ProfileOutlined,
  QuestionCircleOutlined,
  ReloadOutlined,
  ShopOutlined,
  TeamOutlined,
  ThunderboltFilled
} from '@ant-design/icons';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import type { EChartsOption } from 'echarts';
import { Link } from 'react-router-dom';

import Chart from '../components/Chart';
import StatCard from '../components/StatCard';
import { get } from '../api/client';
import type { Counts, Flows } from '../api/types';
import { useNotifications } from '../notifications/NotificationContext';
import { useThemeMode } from '../themeContext';
import { fmtTime } from '../utils/format';
import { useI18n } from '../i18n/I18nContext';

interface StatusResp {
  counts: Counts;
  stats: { per_day?: Array<{ d: string; inbound: number; outbound: number }>; last_heartbeat?: Record<string, unknown> | null };
  jobs: { queued: number; running: number; total: number };
  at: number;
}

interface HealthResp {
  ok: boolean;
  components: Record<string, Record<string, unknown>>;
}

/** 一条「新闻」事件：某客户回复让比价表新增了字段（不是聊天记录）。 */
interface NewsItem {
  id: number;
  epoch: number;
  type: string;
  conv?: string;
  conv_key?: string;
  text?: string;
  descr?: string;
  raw?: string;
}

type MetricTone = 'blue' | 'purple' | 'cyan' | 'amber' | 'green';

function DashboardMetric({
  icon,
  label,
  value,
  hint,
  tone
}: {
  icon: React.ReactNode;
  label: string;
  value: React.ReactNode;
  hint: string;
  tone: MetricTone;
}) {
  return (
    <div className={`dashboard-metric dashboard-metric-${tone}`}>
      <div className="dashboard-metric-icon">{icon}</div>
      <div className="dashboard-metric-copy">
        <strong className="dashboard-metric-value">{value ?? '-'}</strong>
        <span className="dashboard-metric-label">{label}</span>
        <span className="dashboard-metric-hint">{hint}</span>
      </div>
    </div>
  );
}

function DashboardCardTitle({
  icon,
  title,
  subtitle
}: {
  icon: React.ReactNode;
  title: string;
  subtitle?: string;
}) {
  return (
    <div className="dashboard-card-title">
      <span className="dashboard-card-title-icon">{icon}</span>
      <span>
        <b>{title}</b>
        {subtitle ? <small>{subtitle}</small> : null}
      </span>
    </div>
  );
}

export default function Dashboard() {
  const qc = useQueryClient();
  const { syncNews } = useNotifications();
  const { mode } = useThemeMode();
  const { t } = useI18n();
  const status = useQuery({
    queryKey: ['system-status'],
    queryFn: () => get<StatusResp>('/api/system/status'),
    refetchInterval: 15_000
  });
  const health = useQuery({
    queryKey: ['system-health'],
    queryFn: () => get<HealthResp>('/api/system/health'),
    refetchInterval: 30_000
  });
  const flows = useQuery({
    queryKey: ['flows'],
    queryFn: () => get<Flows>('/api/flows'),
    refetchInterval: 15_000
  });
  const events = useQuery({
    queryKey: ['events'],
    queryFn: () => get<{ items: NewsItem[] }>('/api/system/news', { limit: 50 }),
    refetchInterval: 30_000
  });

  useEffect(() => {
    const h = () => void qc.invalidateQueries();
    window.addEventListener('ais:refresh', h);
    return () => window.removeEventListener('ais:refresh', h);
  }, [qc]);

  const newestNewsId = events.data?.items?.[0]?.id;
  useEffect(() => {
    if (!newestNewsId) return;
    void syncNews().catch(() => undefined);
  }, [newestNewsId, syncNews]);

  const counts = status.data?.counts;
  const perDay = status.data?.stats?.per_day || [];

  const chartOption = useMemo<EChartsOption>(
    () => {
      const dark = mode === 'dark';
      const axis = dark ? '#7f8da5' : '#8b98ad';
      const split = dark ? '#263249' : '#f0f3f8';
      return {
      grid: { left: 44, right: 18, top: 34, bottom: 30 },
      tooltip: {
        trigger: 'axis',
        backgroundColor: dark ? '#1a263a' : '#ffffff',
        borderColor: dark ? '#34435b' : '#e8ecf3',
        textStyle: { color: dark ? '#e8edf7' : '#1b2437' }
      },
      legend: {
        data: [t('inboundMessages'), t('outboundMessages')],
        right: 6,
        top: 2,
        itemWidth: 12,
        itemHeight: 8,
        textStyle: { fontSize: 12, color: dark ? '#b7c3d6' : '#5a6b85' }
      },
      xAxis: {
        type: 'category',
        data: perDay.map((d) => d.d),
        axisLine: { lineStyle: { color: dark ? '#39475e' : '#dfe5ee' } },
        axisLabel: { color: axis, fontSize: 11 }
      },
      yAxis: {
        type: 'value',
        splitLine: { lineStyle: { color: split } },
        axisLabel: { color: axis, fontSize: 11 }
      },
      series: [
        {
          name: t('inboundMessages'),
          type: 'bar',
          stack: 'x',
          barMaxWidth: 22,
          itemStyle: { color: '#3b6fe0', borderRadius: [0, 0, 4, 4] },
          data: perDay.map((d) => d.inbound || 0)
        },
        {
          name: t('outboundMessages'),
          type: 'bar',
          stack: 'x',
          barMaxWidth: 22,
          itemStyle: { color: '#7a5af8', borderRadius: [4, 4, 0, 0] },
          data: perDay.map((d) => d.outbound || 0)
        }
      ]
      };
    },
    [mode, perDay, t]
  );

  const COMPONENTS: Array<[string, string]> = [
    ['im_db', t('dbBusiness')],
    ['api_db', t('dbSystem')],
    ['knowledge_db', t('dbKnowledge')],
    ['cdp', t('chromeDebugPort')],
    ['browser_login', t('loginState1688')],
    ['bridge', t('nodeBridgeProcess')],
    ['queue', t('serialQueue')],
    ['monitor', t('residentMonitor')]
  ];

  const comp = health.data?.components || {};
  const compOk = (k: string): boolean => {
    const c = comp[k] as { ok?: boolean; reachable?: boolean } | undefined;
    if (!c) return false;
    return Boolean(c.ok ?? c.reachable);
  };

  return (
    <div className="dashboard-page">
      <section className="dashboard-hero">
        <div className="dashboard-hero-mark"><ThunderboltFilled /></div>
        <div className="dashboard-hero-copy">
          <h1>{t('dashHeroTitle')}</h1>
          <p>{t('dashHeroSubtitle')}</p>
        </div>
        <span className="dashboard-hero-orbit" aria-hidden="true" />
      </section>

      <section className="dashboard-metrics" aria-label={t('dashSystemSubtitle')}>
        <DashboardMetric icon={<TeamOutlined />} label={t('dashCustomers')} value={counts?.conversations} hint={t('dashCustomersHint')} tone="blue" />
        <DashboardMetric icon={<MessageOutlined />} label={t('dashMessages')} value={counts?.messages} hint={t('dashMessagesHint')} tone="purple" />
        <DashboardMetric icon={<ProfileOutlined />} label={t('dashCampaigns')} value={counts?.campaigns} hint={t('dashCampaignsHint')} tone="cyan" />
        <DashboardMetric icon={<ShopOutlined />} label={t('dashContacts')} value={counts?.image_contacts} hint={t('dashContactsHint')} tone="amber" />
        <DashboardMetric icon={<DollarOutlined />} label={t('dashQuotes')} value={counts?.supplier_quotes} hint={t('dashQuotesHint')} tone="green" />
      </section>

      <Row gutter={[14, 14]}>
        <Col xs={24} lg={15}>
          <Card
            className="dashboard-card dashboard-chart-card"
            title={<DashboardCardTitle icon={<LineChartOutlined />} title={t('dashTrendTitle')} subtitle={t('dashTrendSubtitle')} />}
            extra={
              <Tooltip title={t('refreshHint')}>
                <Button
                  type="text"
                  shape="circle"
                  size="small"
                  icon={<ReloadOutlined />}
                  onClick={() => void qc.invalidateQueries()}
                  aria-label={t('refreshDashboard')}
                />
              </Tooltip>
            }
            styles={{ body: { paddingTop: 4 } }}
          >
            {perDay.length
              ? <Chart option={chartOption} height={286} />
              : <Empty description={t('noMessageData')} style={{ padding: 40 }} />}
          </Card>
        </Col>
        <Col xs={24} lg={9}>
          <Card
            className="dashboard-card dashboard-system-card"
            title={<DashboardCardTitle icon={<CloudServerOutlined />} title={t('dashSystemTitle')} subtitle={t('dashSystemSubtitle')} />}
            styles={{ body: { paddingTop: 8 } }}
          >
            {COMPONENTS.map(([key, label]) => {
              const ok = compOk(key);
              const c = (comp[key] || {}) as Record<string, unknown>;
              return (
                <div className="ais-health-row" key={key}>
                  <span>
                    <span className={ok ? 'ais-dot ok' : 'ais-dot bad'} />
                    {label}
                  </span>
                  <span style={{ color: 'var(--ink-muted)', fontSize: 12 }}>
                    {key === 'bridge' && c.pid ? `PID ${c.pid}` : null}
                    {key === 'monitor' && c.pid ? `PID ${c.pid}` : null}
                    {key === 'queue' && flows.data ? `${t('depth')} ${flows.data.queue.depth}` : null}
                    {key === 'cdp' && c.browser ? String(c.browser).split(' ')[0] : null}
                    {key === 'browser_login' ? (c.logged_in ? String(c.account || t('signedIn')) : t('notLoggedIn')) : null}
                    {!ok ? t('abnormal') : ''}
                  </span>
                </div>
              );
            })}
            <div className="dashboard-system-foot">
              <span>
                {t('messageMonitor')} {flows.data?.monitor.alive ? t('monitorRunning') : t('monitorStopped')} · {t('polling')} {flows.data?.monitor.interval_sec ?? '-'}s
                {' · '}{t('refresh')} {flows.data?.monitor.refresh_min ?? 0} {t('minutes')}
              </span>
              <Link to="/monitor">{t('statusMonitor')}</Link>
            </div>
          </Card>
        </Col>
      </Row>

      <Row gutter={[14, 14]}>
        <Col xs={24} lg={12}>
          <Card
            className="dashboard-card dashboard-events-card"
            title={<DashboardCardTitle icon={<FileSearchOutlined />} title={t('recentEvents')} subtitle={t('recentEventsSubtitle')} />}
            extra={
              <Tooltip title={t('recentEventsHelp')}>
                <Button type="text" shape="circle" size="small" icon={<QuestionCircleOutlined />} aria-label={t('recentEventsHelpAria')} />
              </Tooltip>
            }
            styles={{ body: { padding: events.data?.items?.length ? 0 : 24 } }}
          >
            {events.data?.items?.length ? (
              <div className="ais-news">
                <List
                  size="small"
                  dataSource={events.data.items}
                  renderItem={(e) => (
                    <List.Item className="ais-news-item">
                      <div className="ais-news-line">
                        <Tag color="blue" style={{ marginInlineEnd: 0 }}>{t('comparisonUpdate')}</Tag>
                        <Typography.Text strong style={{ fontSize: 13 }} ellipsis>
                          {e.conv || e.descr || '-'}
                        </Typography.Text>
                        <span className="ais-news-time">{fmtTime(e.epoch, false)}</span>
                      </div>
                      <Typography.Text className="ais-news-detail" ellipsis={{ tooltip: e.text }}>
                        {t('newFields')}：{e.text || '-'}
                      </Typography.Text>
                    </List.Item>
                  )}
                />
              </div>
            ) : (
              <Empty description={t('noEvents')} image={Empty.PRESENTED_IMAGE_SIMPLE} />
            )}
          </Card>
        </Col>
        <Col xs={24} lg={12}>
          <Card
            className="dashboard-card dashboard-queue-card"
            title={<DashboardCardTitle icon={<ApiOutlined />} title={t('queueAndJobs')} subtitle={t('queueAndJobsSubtitle')} />}
            styles={{ body: { paddingTop: 12 } }}
          >
            <Row gutter={[10, 10]}>
              <Col span={8}>
                <StatCard compact icon={<ClockCircleOutlined />} label={t('queued')} value={status.data?.jobs.queued ?? 0} color="#e6a23c" />
              </Col>
              <Col span={8}>
                <StatCard compact icon={<PlayCircleOutlined />} label={t('running')} value={status.data?.jobs.running ?? 0} color="#3b6fe0" />
              </Col>
              <Col span={8}>
                <StatCard compact icon={<HistoryOutlined />} label={t('historicalJobs')} value={status.data?.jobs.total ?? 0} color="#18a058" />
              </Col>
            </Row>
            <div style={{ marginTop: 16 }}>
              <div className="ais-health-row">
                <span>{t('queueStatus')}</span>
                <Tag color={flows.data?.queue.running ? 'success' : 'default'}>
                  {flows.data?.queue.running ? t('monitorRunning') : t('stopped')}
                  {flows.data?.queue.paused ? t('paused') : ''}
                </Tag>
              </div>
              <div className="ais-health-row">
                <span>{t('currentJob')}</span>
                <span style={{ color: 'var(--ink-muted)', fontSize: 12 }}>{flows.data?.queue.current?.type || t('idle')}</span>
              </div>
              <div className="ais-health-row">
                <span>{t('doneFailed')}</span>
                <span style={{ fontSize: 12 }}>
                  {(flows.data?.queue.processed ?? 0) + ' / '}
                  <span style={{ color: (flows.data?.queue.failed ?? 0) > 0 ? '#e5534b' : '#18a058' }}>
                    {flows.data?.queue.failed ?? 0}
                  </span>
                </span>
              </div>
              <div className="ais-health-row">
                <span>{t('bridgeCalls')}</span>
                <span style={{ color: 'var(--ink-muted)', fontSize: 12 }}>
                  {flows.data?.bridge.calls ?? 0} {t('times')} · {t('restarts')} {flows.data?.bridge.restarts ?? 0} {t('times')}
                </span>
              </div>
            </div>
          </Card>
        </Col>
      </Row>
    </div>
  );
}
