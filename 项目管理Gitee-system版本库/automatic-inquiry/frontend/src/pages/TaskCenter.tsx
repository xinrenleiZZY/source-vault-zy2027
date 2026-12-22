import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  Button, Card, Col, Descriptions, Drawer, Empty, Popconfirm, Progress, Row, Select, Space, Steps, Table, Tag,
  Tooltip, Typography, message
} from 'antd';
import {
  ApartmentOutlined, ClockCircleOutlined, PauseCircleOutlined, PlayCircleOutlined, ReloadOutlined,
  StopOutlined
} from '@ant-design/icons';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useNavigate, useSearchParams } from 'react-router-dom';

import StatCard from '../components/StatCard';
import JobResultView from '../components/JobResultView';
import { detailOf, get, post, put } from '../api/client';
import type { Campaign, FlowRun, FlowStep, Job } from '../api/types';
import { useAuth } from '../auth/AuthContext';
import { fmtTime, stageLabel, statusLabel } from '../utils/format';
import { jobCN } from '../utils/jobLabel';
import { portalOperatorName, taskShortCode } from '../utils/taskCode';

const STEP_CN: Record<string, string> = {
  advance: '推进 / 联系',
  search: '搜图',
  screen: '标题审核',
  contact: '联系商家',
  collect: '采集解析',
  audit: '补分析 / 推送',
  report: '报表'
};

const STATUS: Record<string, { cn: string; color: string; step: 'wait' | 'process' | 'finish' | 'error' }> = {
  pending: { cn: '待执行', color: 'default', step: 'wait' },
  queued: { cn: '已入队', color: 'gold', step: 'wait' },
  running: { cn: '执行中', color: 'processing', step: 'process' },
  done: { cn: '已完成', color: 'success', step: 'finish' },
  failed: { cn: '失败', color: 'error', step: 'error' },
  canceled: { cn: '已取消', color: 'default', step: 'error' }
};

const statusOf = (s?: string) => STATUS[String(s || '')] || { cn: String(s || '-'), color: 'default', step: 'wait' as const };

function dur(a?: number | null, b?: number | null): string {
  if (!a) return '-';
  const end = b || Date.now();
  const ms = Math.max(0, end - a);
  if (ms < 1000) return `${ms}ms`;
  if (ms < 60_000) return `${(ms / 1000).toFixed(1)}s`;
  return `${Math.floor(ms / 60_000)}分${Math.round((ms % 60_000) / 1000)}秒`;
}

function Json({ value }: { value: unknown }) {
  if (value === null || value === undefined || value === '') return <Typography.Text type="secondary">-</Typography.Text>;
  return (
    <pre style={{ background: 'var(--surface-subtle)', borderRadius: 8, padding: 10, fontSize: 12, maxHeight: 280, overflow: 'auto', margin: 0 }}>
      {typeof value === 'string' ? value : JSON.stringify(value, null, 2)}
    </pre>
  );
}

interface RunResp {
  run: FlowRun;
  steps: FlowStep[];
}

interface JobDetail {
  job: Job;
  logs: { at?: number; level?: string; message?: string; source?: string }[];
}

export default function TaskCenter() {
  const qc = useQueryClient();
  const navigate = useNavigate();
  const { user } = useAuth();
  const [searchParams] = useSearchParams();
  const queryCampaignId = Number(searchParams.get('campaign_id') || 0) || undefined;
  const queryFlowId = searchParams.get('flow_id') || undefined;
  const [campaignId, setCampaignId] = useState<number | undefined>(queryCampaignId);
  const [flowId, setFlowId] = useState<string | undefined>(queryFlowId);
  const [creatorFilter, setCreatorFilter] = useState<string | undefined>();
  const [openStep, setOpenStep] = useState<FlowStep | null>(null);
  const [selectedJobId, setSelectedJobId] = useState<string | undefined>();
  const [taskAction, setTaskAction] = useState<'pause' | 'resume' | 'terminate' | null>(null);
  const [refreshing, setRefreshing] = useState(false);
  const initialSelectionDone = useRef(false);

  const campaigns = useQuery({
    queryKey: ['campaigns', 'task-center'],
    queryFn: () => get<{ items: Campaign[] }>('/api/campaigns', { include_archived: true })
  });

  const runs = useQuery({
    queryKey: ['flow-runs', campaignId],
    queryFn: () => get<{ items: FlowRun[] }>('/api/flows/runs', {
      campaign_id: campaignId,
      limit: 50
    }),
    refetchInterval: 10_000
  });

  const allRuns = useQuery({
    queryKey: ['flow-runs', 'task-overview'],
    queryFn: () => get<{ items: FlowRun[] }>('/api/flows/runs', { limit: 100 }),
    refetchInterval: 10_000
  });

  const creatorOptions = useMemo(() => {
    const names = new Map<string, string>();
    const remember = (username?: string | null, displayName?: string | null) => {
      const key = String(username || '').trim();
      if (!key) return;
      const display = portalOperatorName(displayName, key);
      names.set(key, display === key ? key : `${display} · ${key}`);
    };
    remember(user?.username, user?.display_name);
    for (const campaign of campaigns.data?.items || []) {
      remember(campaign.created_by, campaign.created_by_name);
    }
    return Array.from(names, ([value, label]) => ({
      value,
      label: value === user?.username ? `${label}（我）` : label
    })).sort((a, b) => a.label.localeCompare(b.label, 'zh-CN'));
  }, [campaigns.data, user?.display_name, user?.username]);
  const visibleCampaigns = useMemo(
    () => (campaigns.data?.items || []).filter(
      (campaign) => !creatorFilter || campaign.created_by === creatorFilter
    ),
    [campaigns.data, creatorFilter]
  );
  const visibleCampaignIds = useMemo(
    () => new Set(visibleCampaigns.map((campaign) => Number(campaign.id))),
    [visibleCampaigns]
  );
  const visibleAllRuns = useMemo(
    () => (allRuns.data?.items || []).filter(
      (flow) => visibleCampaignIds.has(Number(flow.campaign_id || 0))
    ),
    [allRuns.data, visibleCampaignIds]
  );
  const latestFlowByCampaign = useMemo(() => {
    const result = new Map<number, FlowRun>();
    for (const flow of visibleAllRuns) {
      const campaign = Number(flow.campaign_id || 0);
      if (campaign && !result.has(campaign)) result.set(campaign, flow);
    }
    return result;
  }, [visibleAllRuns]);

  const runningCampaigns = useMemo(
    () => visibleCampaigns.filter((campaign) => campaign.status === 'running'),
    [visibleCampaigns]
  );
  const runningFlows = useMemo(
    () => visibleAllRuns.filter(
      (flow) => ['pending', 'queued', 'running'].includes(String(flow.status || ''))
    ),
    [visibleAllRuns]
  );

  const changeCreatorFilter = (value?: string) => {
    setCreatorFilter(value);
    initialSelectionDone.current = false;
    const selected = campaigns.data?.items.find((campaign) => campaign.id === campaignId);
    if (value && selected?.created_by !== value) {
      setCampaignId(undefined);
      setFlowId(undefined);
    }
  };

  const chooseCampaign = (id: number) => {
    setCampaignId(id);
    const latest = latestFlowByCampaign.get(id);
    setFlowId(latest?.id);
  };

  useEffect(() => {
    // 带 campaign_id 从任务列表直达结果详情时，必须保留目标任务的创建人范围，
    // 否则默认的“只看自己”会把别人的任务过滤掉。
    if (!queryCampaignId && user?.username) setCreatorFilter(user.username);
  }, [queryCampaignId, user?.username]);

  useEffect(() => {
    if (!queryCampaignId) return;
    setCampaignId(queryCampaignId);
    setFlowId(queryFlowId);
    setCreatorFilter(undefined);
    initialSelectionDone.current = true;
  }, [queryCampaignId, queryFlowId]);

  useEffect(() => {
    if (!campaignId) return;
    // 任务列表请求完成前 visibleCampaigns 还是空数组，不能据此清掉直达参数。
    if (!campaigns.isSuccess) return;
    if (visibleCampaigns.some((campaign) => Number(campaign.id) === campaignId)) return;
    initialSelectionDone.current = false;
    setCampaignId(undefined);
    setFlowId(undefined);
  }, [campaignId, campaigns.isSuccess, visibleCampaigns]);

  useEffect(() => {
    if (initialSelectionDone.current || campaignId) return;
    const items = visibleCampaigns;
    if (!items.length || allRuns.isLoading) return;
    initialSelectionDone.current = true;
    const activeCampaignId = Number(runningFlows[0]?.campaign_id || 0);
    const preferred = items.find((item) => Number(item.id) === activeCampaignId)
      || items.find((item) => item.status === 'running')
      || items[0];
    setCampaignId(preferred.id);
    const latest = latestFlowByCampaign.get(preferred.id);
    if (latest) setFlowId(latest.id);
  }, [allRuns.isLoading, campaignId, latestFlowByCampaign, runningFlows, visibleCampaigns]);

  useEffect(() => {
    const items = runs.data?.items || [];
    if (!items.length) {
      if (flowId) setFlowId(undefined);
      return;
    }
    if (!flowId || !items.some((x) => x.id === flowId)) setFlowId(items[0].id);
  }, [runs.data, flowId]);

  const detail = useQuery({
    queryKey: ['flow-run', flowId],
    queryFn: () => get<RunResp>(`/api/flows/runs/${flowId}`),
    enabled: !!flowId,
    refetchInterval: (q) => {
      const d = q.state.data as RunResp | undefined;
      return d?.run?.status === 'running' ? 3000 : 8000;
    }
  });

  useEffect(() => {
    setSelectedJobId(openStep?.jobs?.[openStep.jobs.length - 1]?.id);
  }, [openStep?.id]);

  const currentJob = (openStep?.jobs || []).find((job) => job.id === selectedJobId)
    || openStep?.jobs?.[openStep.jobs.length - 1];
  const stepResult = openStep?.result ?? currentJob?.result;
  const jobDetail = useQuery({
    queryKey: ['flow-step-job', currentJob?.id],
    queryFn: () => get<JobDetail>(`/api/jobs/${currentJob?.id}/detail`, { log_limit: 200 }),
    enabled: !!currentJob?.id
  });

  const listRun = runs.data?.items?.find((x) => x.id === flowId);
  const run = detail.data?.run ? { ...listRun, ...detail.data.run } : listRun;
  const selectedCampaign = visibleCampaigns.find((c) => c.id === campaignId);
  const steps = detail.data?.steps || [];
  const total = Math.max(1, Number(run?.total_steps || steps.length || 0));
  const done = Number(run?.done_steps ?? steps.filter((s) => s.status === 'done').length);
  const failed = Number(run?.failed_steps ?? steps.filter((s) => s.status === 'failed').length);
  const percent = Math.round((done / total) * 100);
  const runActive = !!run && ['pending', 'queued', 'running'].includes(String(run.status || ''));
  const runTerminal = !!run && ['done', 'failed', 'canceled'].includes(String(run.status || ''));

  const refreshTaskQueries = useCallback(async () => {
    await Promise.all([
      campaigns.refetch(),
      runs.refetch(),
      flowId ? detail.refetch() : Promise.resolve(null),
    ]);
  }, [campaigns.refetch, runs.refetch, detail.refetch, flowId]);

  useEffect(() => {
    const h = () => void refreshTaskQueries();
    window.addEventListener('ais:refresh', h);
    return () => window.removeEventListener('ais:refresh', h);
  }, [refreshTaskQueries]);

  const refreshTask = async () => {
    if (refreshing) return;
    setRefreshing(true);
    try {
      await refreshTaskQueries();
    } finally {
      setRefreshing(false);
    }
  };

  const toggleTask = async () => {
    if (!selectedCampaign) return;
    const next = selectedCampaign.status === 'running' ? 'paused' : 'running';
    setTaskAction(next === 'paused' ? 'pause' : 'resume');
    try {
      await put(`/api/campaigns/${selectedCampaign.id}`, { status: next });
      message.success(next === 'paused'
        ? '任务已暂停：不会继续创建后续步骤；如需立即收口请使用“终止当前流程”'
        : '任务已恢复运行');
      await refreshTaskQueries();
    } catch (e) {
      message.error(detailOf(e));
    } finally {
      setTaskAction(null);
    }
  };

  const terminateCurrentFlow = async () => {
    if (!flowId) return;
    setTaskAction('terminate');
    try {
      const r = await post<{ note?: string; canceled_steps?: number; canceled_jobs?: string[]; campaign_error?: string }>(
        `/api/flows/runs/${flowId}/terminate`,
        {},
      );
      if (r.campaign_error) {
        message.warning(`流程已终止，但任务暂停失败：${r.campaign_error}`);
      } else {
        message.success(r.note || `流程已终止，取消 ${r.canceled_steps || 0} 个步骤`);
      }
      setOpenStep(null);
      await refreshTaskQueries();
    } catch (e) {
      message.error(detailOf(e));
    } finally {
      setTaskAction(null);
    }
  };

  const stepItems = useMemo(() => steps.map((s) => {
    const info = statusOf(s.status);
    return {
      title: `第 ${s.step_no} 步 · ${STEP_CN[s.kind] || s.kind}`,
      status: info.step,
      description: (
        <Space direction="vertical" size={0}>
          <Typography.Text style={{ fontSize: 12 }}>
            <Tag color={info.color}>{info.cn}</Tag>
            {s.attempts ? `尝试 ${s.attempts} 次` : ''}
            {s.run_after ? ` · 计划 ${fmtTime(s.run_after, true)}` : ''}
          </Typography.Text>
          {s.error ? <Typography.Text type="danger" style={{ fontSize: 11 }}>{s.error}</Typography.Text> : null}
        </Space>
      )
    };
  }), [steps]);

  const columns = [
    { title: '步骤', dataIndex: 'step_no', width: 64, render: (v: number) => `#${v}` },
    { title: '类型', dataIndex: 'kind', width: 130, render: (v: string) => STEP_CN[v] || v },
    {
      title: '状态',
      dataIndex: 'status',
      width: 90,
      render: (v: string) => <Tag color={statusOf(v).color}>{statusOf(v).cn}</Tag>
    },
    { title: '尝试', dataIndex: 'attempts', width: 64, render: (v: number) => v || '-' },
    {
      title: '计划/更新',
      width: 170,
      render: (_: unknown, s: FlowStep) => (
        <Space direction="vertical" size={0}>
          <Typography.Text style={{ fontSize: 12 }}>{s.run_after ? fmtTime(s.run_after, false) : '-'}</Typography.Text>
          <Typography.Text type="secondary" style={{ fontSize: 11 }}>{fmtTime(s.updated_at, false)}</Typography.Text>
        </Space>
      )
    },
    {
      title: '子作业',
      width: 190,
      render: (_: unknown, s: FlowStep) => (
        (s.jobs || []).length ? (
          <Space direction="vertical" size={0}>
            {s.jobs?.slice(-2).map((j) => (
              <Typography.Text key={j.id} style={{ fontSize: 12 }}>
                {jobCN(j.type)} · {statusOf(j.status).cn}
              </Typography.Text>
            ))}
          </Space>
        ) : <Typography.Text type="secondary">-</Typography.Text>
      )
    },
    {
      title: '错误',
      dataIndex: 'error',
      render: (v: string) => <Typography.Text type={v ? 'danger' : 'secondary'} style={{ fontSize: 12 }} ellipsis={{ tooltip: v }}>{v || '-'}</Typography.Text>
    }
  ];

  return (
    <Space direction="vertical" size={16} style={{ width: '100%' }}>
      <Card
        className="task-center-running-card"
        title={<Space><PlayCircleOutlined /><span>运行中任务</span></Space>}
        extra={
          <Space size={6} wrap>
            <Tag color="blue">{runningCampaigns.length} 个运行中任务</Tag>
            <Tag color={runningFlows.length ? 'success' : 'default'}>
              {runningFlows.length} 个活跃流程
            </Tag>
              <Tag color={runningCampaigns.some((item) => !latestFlowByCampaign.has(Number(item.id))) ? 'warning' : 'default'}>
              {runningCampaigns.filter((item) => !latestFlowByCampaign.has(Number(item.id))).length} 个未启动流程
            </Tag>
          </Space>
        }
      >
        {runningCampaigns.length ? (
          <div
            className="task-center-running-list"
            tabIndex={0}
            aria-label="运行中任务列表，最多显示两行，可上下滚动"
          >
            {runningCampaigns.map((campaign) => {
              const latest = latestFlowByCampaign.get(Number(campaign.id));
              const flowState = latest ? statusOf(latest.status) : { cn: '流程未启动', color: 'default' };
              return (
                <button
                  type="button"
                  key={campaign.id}
                  className={`task-center-running-item${campaignId === campaign.id ? ' is-selected' : ''}`}
                  onClick={() => chooseCampaign(campaign.id)}
                >
                  <span className="task-center-running-title">
                    <b>{taskShortCode(campaign)} {campaign.name}</b>
                    <small>
                      {campaign.account_name || campaign.account_id || '账户 NO1'} · {campaign.account_port || 6901}
                      {' · '}创建人 {portalOperatorName(campaign.created_by_name, campaign.created_by)}
                    </small>
                  </span>
                  <Space size={5} wrap={false}>
                    <Tag color="processing">{statusLabel(campaign.status)}</Tag>
                    <Tag color={flowState.color}>{flowState.cn}</Tag>
                  </Space>
                </button>
              );
            })}
          </div>
        ) : (
          <Typography.Text type="secondary">当前没有状态为“运行中”的任务。</Typography.Text>
        )}
      </Card>

      <Card
        title={<Space><ApartmentOutlined /><span>任务中心</span></Space>}
        extra={
          <Space wrap>
            <Select
              allowClear
              showSearch
              placeholder="全部创建人"
              style={{ width: 190 }}
              value={creatorFilter}
              optionFilterProp="label"
              onChange={changeCreatorFilter}
              options={creatorOptions}
            />
            <Select
              allowClear
              showSearch
              placeholder="选择任务"
              style={{ width: 260 }}
              value={campaignId}
              optionFilterProp="label"
              onChange={(v) => {
                if (v) chooseCampaign(v);
                else {
                  setCampaignId(undefined);
                  setFlowId(undefined);
                }
              }}
              options={visibleCampaigns.map((c) => ({
                value: c.id,
                label:
                  `${taskShortCode(c)} ${c.name} · ${c.account_name || c.account_id || '账户 NO1'} · ` +
                  `${portalOperatorName(c.created_by_name, c.created_by)} · ${statusLabel(c.status)} · ${latestFlowByCampaign.get(Number(c.id))
                    ? statusOf(latestFlowByCampaign.get(Number(c.id))?.status).cn
                    : '流程未启动'}`
              }))}
            />
            <Select
              placeholder="选择一次流程"
              style={{ width: 300 }}
              value={flowId}
              onChange={setFlowId}
              options={(runs.data?.items || []).map((r) => ({
                value: r.id,
                label: `${r.id} · ${r.status} · ${fmtTime(r.created_at, false)}`
              }))}
            />
            <Button
              icon={<ReloadOutlined />}
              loading={refreshing}
              onClick={() => void refreshTask()}
            >
              刷新
            </Button>
            {selectedCampaign && selectedCampaign.status !== 'archived' ? (
              <Tooltip title={selectedCampaign.status === 'running'
                ? '只暂停后续调度，不立即打断当前浏览器动作'
                : '恢复任务状态；不会自动重启已终止的流程'}>
                <Button
                  icon={selectedCampaign.status === 'running' ? <PauseCircleOutlined /> : <PlayCircleOutlined />}
                  loading={taskAction === 'pause' || taskAction === 'resume'}
                  onClick={toggleTask}
                >
                  {selectedCampaign.status === 'running' ? '暂停任务' : '恢复任务'}
                </Button>
              </Tooltip>
            ) : null}
            {runActive ? (
              <Popconfirm
                title="终止当前流程并暂停任务？"
                description="未执行步骤会取消；当前浏览器动作会在安全检查点退出，已产生的数据和报价会保留。"
                okText="终止"
                cancelText="取消"
                okButtonProps={{ danger: true }}
                onConfirm={terminateCurrentFlow}
              >
                <Button danger icon={<StopOutlined />} loading={taskAction === 'terminate'}>
                  终止当前流程
                </Button>
              </Popconfirm>
            ) : null}
          </Space>
        }
      >
        {selectedCampaign ? (
          <Descriptions size="small" column={{ xs: 1, sm: 2, lg: 4 }}>
            <Descriptions.Item label="任务">
              <Space size={6}>
                <Tag color="blue">{taskShortCode(selectedCampaign)}</Tag>
                <Typography.Text strong>{selectedCampaign.name}</Typography.Text>
              </Space>
            </Descriptions.Item>
            <Descriptions.Item label="创建 / 发起">
              {portalOperatorName(selectedCampaign.created_by_name, selectedCampaign.created_by)}
              {' / '}
              {portalOperatorName(selectedCampaign.launched_by_name, selectedCampaign.launched_by)}
            </Descriptions.Item>
            <Descriptions.Item label="状态">
              <Tag color={selectedCampaign.status === 'running' ? 'success' : selectedCampaign.status === 'paused' ? 'gold' : 'default'}>
                {statusLabel(selectedCampaign.status)}
              </Tag>
            </Descriptions.Item>
            <Descriptions.Item label="阶段">
              {stageLabel(selectedCampaign.stage)}
            </Descriptions.Item>
            <Descriptions.Item label="客户 / 报价 / 可比价">
              {selectedCampaign.contact_count || 0} / {selectedCampaign.quote_count || 0} / {selectedCampaign.priced_count || 0} 家
            </Descriptions.Item>
            <Descriptions.Item label="当前流程">
              {run ? `${run.id} · ${statusOf(run.status).cn} · ${done}/${total} 步` : '暂无流程记录'}
            </Descriptions.Item>
            <Descriptions.Item label="最近更新">
              {fmtTime(selectedCampaign.updated_at)}
            </Descriptions.Item>
          </Descriptions>
        ) : (
          <Typography.Text type="secondary">
            请先选择任务。选择后可查看全自动整体流程、每一步的排队与执行状态、失败原因和子作业详情；
            旧版一条龙作业仍可在日志中心查看。
          </Typography.Text>
        )}
      </Card>

      {campaignId && !runs.isLoading && !(runs.data?.items || []).length ? (
        <Card>
          <Empty
            description={
              <>
                <b>{selectedCampaign?.name || `任务 ${taskShortCode(selectedCampaign || { id: campaignId })}`}</b> 当前状态是“运行中”，
                但还没有启动全自动流程，因此不会占用账户 Worker。
              </>
            }
          >
            <Button type="primary" onClick={() => navigate(`/campaigns?campaign=${campaignId}`)}>
              去任务列表启动全自动
            </Button>
          </Empty>
        </Card>
      ) : null}

      {run ? (
        <>
          <Row gutter={[16, 16]}>
            <Col xs={12} md={6}><StatCard icon={<ApartmentOutlined />} label="流程状态" value={statusOf(run.status).cn} color={run.status === 'failed' ? '#e5534b' : '#3b6fe0'} hint={run.id} /></Col>
            <Col xs={12} md={6}><StatCard icon={<ClockCircleOutlined />} label="当前步骤" value={run.current_step_no ? `#${run.current_step_no}` : '-'} color="#7a5af8" hint={run.current_kind ? (STEP_CN[run.current_kind] || run.current_kind) : '无待执行步骤'} /></Col>
            <Col xs={12} md={6}><StatCard icon={<span>✓</span>} label="已完成步骤" value={`${done}/${total}`} color="#18a058" hint={`失败 ${failed} 步`} /></Col>
            <Col xs={12} md={6}><StatCard icon={<span>⏱</span>} label="运行用时" value={dur(run.created_at, runTerminal ? run.updated_at : undefined)} color="#d48806" hint={`创建 ${fmtTime(run.created_at, true)}`} /></Col>
          </Row>

          <Card title="整体流程">
            <Row gutter={[20, 16]}>
              <Col xs={24} lg={8}>
                <Descriptions column={1} size="small">
                  <Descriptions.Item label="任务">
                    {run.task_short_no || selectedCampaign?.task_short_no || taskShortCode({ id: run.campaign_id })}
                    {' · '}
                    {run.campaign_name || selectedCampaign?.name || '-'}
                  </Descriptions.Item>
                  <Descriptions.Item label="运行账户">
                    {run.account_name || run.account_id || '账户 NO1'} · {run.account_port || 6901}
                  </Descriptions.Item>
                  <Descriptions.Item label="任务状态">{run.campaign_status || '-'}{run.campaign_stage ? ` / ${run.campaign_stage}` : ''}</Descriptions.Item>
                  <Descriptions.Item label="流程号"><Typography.Text copyable>{run.id}</Typography.Text></Descriptions.Item>
                  <Descriptions.Item label="进度"><Progress percent={percent} status={failed ? 'exception' : run.status === 'running' ? 'active' : undefined} size="small" /></Descriptions.Item>
                </Descriptions>
              </Col>
              <Col xs={24} lg={16}>
                {stepItems.length ? (
                  <div className="task-center-flow-scroll" tabIndex={0} aria-label="整体流程步骤">
                    <Steps direction="vertical" size="small" current={stepItems.findIndex((x) => x.status === 'process')} items={stepItems} />
                  </div>
                ) : <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="暂无步骤" />}
              </Col>
            </Row>
          </Card>

          <Card title="小步骤明细">
            <div className="task-center-step-scroll" tabIndex={0} aria-label="小步骤明细">
              <Table
                rowKey="id"
                size="small"
                dataSource={steps}
                columns={columns}
                pagination={{ pageSize: 20, showSizeChanger: true }}
                onRow={(s) => ({ onClick: () => setOpenStep(s) })}
                rowClassName={() => 'task-center-step-row'}
              />
            </div>
          </Card>
        </>
      ) : null}

      <Drawer
        width={720}
        open={!!openStep}
        onClose={() => setOpenStep(null)}
        title={openStep ? `第 ${openStep.step_no} 步 · ${STEP_CN[openStep.kind] || openStep.kind}` : '步骤详情'}
      >
        {openStep ? (
          <Space direction="vertical" size={14} style={{ width: '100%' }}>
            <Descriptions column={2} size="small" bordered>
              <Descriptions.Item label="步骤 ID">{openStep.id}</Descriptions.Item>
              <Descriptions.Item label="状态"><Tag color={statusOf(openStep.status).color}>{statusOf(openStep.status).cn}</Tag></Descriptions.Item>
              <Descriptions.Item label="尝试次数">{openStep.attempts || 0}</Descriptions.Item>
              <Descriptions.Item label="计划时间">{openStep.run_after ? fmtTime(openStep.run_after, true) : '-'}</Descriptions.Item>
              <Descriptions.Item label="创建时间">{fmtTime(openStep.created_at, true)}</Descriptions.Item>
              <Descriptions.Item label="更新时间">{fmtTime(openStep.updated_at, true)}</Descriptions.Item>
            </Descriptions>
            {openStep.error ? <Typography.Text type="danger">{openStep.error}</Typography.Text> : null}
            <Card size="small" title="执行结果 / 业务明细">
              <JobResultView result={stepResult} />
            </Card>
            <Card size="small" title="步骤参数">
              <Json value={openStep.payload} />
            </Card>
            <Card size="small" title="关联子作业">
              {(openStep.jobs || []).length ? (
                <Space direction="vertical" size={8} style={{ width: '100%' }}>
                  {(openStep.jobs || []).map((j) => (
                    <div key={j.id}>
                      <Space wrap>
                        <Tag>{jobCN(j.type)}</Tag>
                        <Tag color={statusOf(j.status).color}>{statusOf(j.status).cn}</Tag>
                        <Typography.Text copyable>{j.id}</Typography.Text>
                        <Button type="link" size="small" onClick={() => setSelectedJobId(j.id)}>
                          查看日志
                        </Button>
                      </Space>
                      {j.error ? <Typography.Text type="danger" style={{ display: 'block' }}>{j.error}</Typography.Text> : null}
                    </div>
                  ))}
                  {jobDetail.data ? (
                    <Card size="small" title={`子作业日志 · ${currentJob?.id || '-'}`}>
                      {(jobDetail.data.logs || []).slice(-30).map((l, i) => (
                        <div key={`${l.at}-${i}`} style={{ fontSize: 12, marginBottom: 4 }}>
                          <Typography.Text type="secondary">{fmtTime(l.at, false)} </Typography.Text>
                          <Typography.Text type={l.level === 'error' ? 'danger' : undefined}>{l.message}</Typography.Text>
                        </div>
                      ))}
                    </Card>
                  ) : null}
                </Space>
              ) : <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="这一步还没有子作业" />}
            </Card>
          </Space>
        ) : null}
      </Drawer>
    </Space>
  );
}
