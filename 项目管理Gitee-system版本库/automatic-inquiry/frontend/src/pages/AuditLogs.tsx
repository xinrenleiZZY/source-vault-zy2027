import { useMemo, useState } from 'react';
import {
  Alert, Button, Card, Checkbox, Col, DatePicker, Input, Row, Select, Space,
  Table, Tabs, Tag, Typography,
} from 'antd';
import {
  EyeOutlined, GlobalOutlined, HistoryOutlined, ReloadOutlined,
  SafetyCertificateOutlined, TeamOutlined, ThunderboltOutlined,
  UserOutlined, WarningOutlined, WifiOutlined,
} from '@ant-design/icons';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import dayjs, { type Dayjs } from 'dayjs';
import { useSearchParams } from 'react-router-dom';

import { get } from '../api/client';
import StatCard from '../components/StatCard';
import { useFixedText } from '../i18n/fixedText';

const { RangePicker } = DatePicker;

type DateRange = [Dayjs | null, Dayjs | null] | null;

interface VisitorRecord {
  id: number;
  at: number;
  username: string;
  display_name: string;
  ip: string;
  event_type: 'page_view' | 'click' | string;
  path: string;
  page_title: string;
  target: string;
  referrer: string;
  user_agent: string;
}

interface VisitorResponse {
  items: VisitorRecord[];
  total: number;
  page: number;
  page_size: number;
  summary: {
    total: number;
    unique_ips: number;
    page_views: number;
    clicks: number;
    online: number;
  };
}

interface OperationRecord {
  id: number;
  at: number;
  username: string;
  display_name: string;
  action: string;
  params: unknown;
  result: string;
  ip: string;
}

interface OperationResponse {
  items: OperationRecord[];
  total: number;
  page: number;
  page_size: number;
  summary: {
    total: number;
    actors: number;
    failed: number;
  };
}

interface AuditActor {
  username: string;
  display_name: string;
  record_count: number;
}

interface AuditActorResponse {
  items: AuditActor[];
  anonymous_count: number;
}

const ANONYMOUS_ACTOR = '__anonymous__';
const today = (): [Dayjs, Dayjs] => [dayjs().startOf('day'), dayjs().endOf('day')];

function dateParams(range: DateRange): { frm?: number; to?: number } {
  const result: { frm?: number; to?: number } = {};
  if (range?.[0]) result.frm = range[0].startOf('day').valueOf();
  if (range?.[1]) result.to = range[1].endOf('day').valueOf();
  return result;
}

function timeText(value: number): string {
  return value ? dayjs(value).format('YYYY-MM-DD HH:mm:ss') : '-';
}

const ACTION_LABELS: Record<string, string> = {
  'api.request': 'API 请求',
  'auth.login': '账户登录',
  'auth.logout': '账户退出',
  'auth.sso.login': '门户单点登录',
  'account.preferences.update': '更新账户偏好',
  'settings.update': '更新系统参数',
  'list.add': '添加客户名单',
  'list.remove': '移除客户名单',
  'customer.drop': '终止客户追踪',
  'customer.restore': '恢复客户追踪',
  'campaign.create': '创建比价任务',
  'campaign.update': '修改比价任务',
  'campaign.archive': '归档比价任务',
  'campaign.unarchive': '恢复比价任务',
  'campaign.launch': '启动比价任务',
  'campaign.preflight': '执行任务需求预检',
  'campaign.params': '修改任务业务参数',
  'campaign.collect': '采集任务结果',
  'campaign.advance': '推进任务执行',
  'campaign.resend': '补发任务消息',
  'campaign.audit_replies': '分析任务回复',
  'campaign.autocollect': '执行自动采集',
  'campaign.fullauto': '启动全自动任务',
  'campaign.fullauto.flow': '启动全自动流程',
  'campaign.feishu': '调整任务飞书路由',
  'browser.start': '启动浏览器',
  'browser.stop': '停止浏览器',
  'browser.open': '打开业务页面',
  'browser.login': '执行 1688 登录',
  'browser.login_credentials': '修改 1688 登录凭证',
  'browser.chrome.start': '启动 Chrome',
  'browser.chrome.stop': '停止 Chrome',
  'browser.chrome_path': '修改 Chrome 路径',
  'browser.account.start': '启动浏览器账户',
  'browser.account.stop': '停止浏览器账户',
  'browser.account.oneclick.start': '一键启动浏览器账户',
  'browser.account.oneclick.stop': '一键停止浏览器账户',
  'browser.account.monitor.start': '启用账户监听',
  'browser.account.monitor.stop': '停用账户监听',
  'browser.verification_code.submit': '提交登录验证码',
  'flow.queue.start': '启动任务队列',
  'flow.queue.stop': '停止任务队列',
  'flow.queue.tick': '推进任务队列',
  'flow.monitor.start': '启动后台监听',
  'flow.monitor.stop': '停止后台监听',
  'flow.terminate': '终止全自动流程',
  'flow.sweep': '执行流程巡检',
  'job.cancel': '取消作业',
  'job.resume': '恢复作业',
  'send.text': '发送文字消息',
  'send.phrase': '发送快捷短语',
  'send.image': '发送图片消息',
  'autoreply.run': '执行自动回复',
  'outreach.contact': '联系供应商',
  'search.image': '执行图片搜索',
  'pricing_template.create': '新建比价方案',
  'pricing_template.update': '修改比价方案',
  'pricing_template.delete': '删除比价方案',
  'ai.model.create': '新增 AI 模型',
  'ai.model.update': '修改 AI 模型',
  'ai.model.delete': '删除 AI 模型',
  'ai.model.default': '设置默认 AI 模型',
  'ai.routes.update': '调整 AI 路由',
  'feishu.app.create': '新增飞书机器人',
  'feishu.app.update': '修改飞书机器人',
  'feishu.app.delete': '删除飞书机器人',
  'feishu.group.create': '新增飞书群',
  'feishu.group.save': '保存飞书群',
  'feishu.group.delete': '删除飞书群',
  'feishu.config.update': '更新飞书默认路由',
  'knowledge.rule.create': '新增知识库规则',
  'knowledge.rule.update': '修改知识库规则',
  'knowledge.rule.archive': '归档知识库规则',
  'knowledge.rule.restore': '恢复知识库规则',
  'knowledge.rule.purge': '彻底删除知识库规则',
  'knowledge.section.update': '修改知识库章节',
  'knowledge.publish.request': '提交知识库发布',
  'knowledge.publish.cancel': '取消知识库发布',
  'knowledge.publish.rollback': '回滚知识库版本',
};

function isFailedResult(value: unknown): boolean {
  const text = String(value || '').trim().toLowerCase();
  return text.startsWith('error') || ['failed', 'fail', 'false'].includes(text);
}

function isCompletedResult(value: unknown): boolean {
  const text = String(value || '').trim().toLowerCase();
  return text === 'ok' || text.startsWith('ok:') || text === 'queued'
    || text === 'done' || text === 'success';
}

function paramSummary(value: unknown): string {
  if (value == null || value === '') return '-';
  if (typeof value === 'string' || typeof value === 'number' || typeof value === 'boolean') {
    return String(value);
  }
  if (typeof value === 'object') {
    const entries = Object.entries(value as Record<string, unknown>).slice(0, 3);
    if (entries.length) {
      return entries.map(([key, item]) => (
        `${key}: ${typeof item === 'object' ? JSON.stringify(item) : String(item)}`
      )).join(' · ');
    }
  }
  return JSON.stringify(value);
}

function apiRequestSummary(value: unknown): string | null {
  if (!value || typeof value !== 'object') return null;
  const data = value as Record<string, unknown>;
  if (!data.method || !data.path) return null;
  const status = data.status ? ` · HTTP ${data.status}` : '';
  const elapsed = data.elapsed_ms != null ? ` · ${data.elapsed_ms}ms` : '';
  return `${String(data.method)} ${String(data.path)}${status}${elapsed}`;
}

function VisitorPanel() {
  const tf = useFixedText();
  const qc = useQueryClient();
  const [range, setRange] = useState<DateRange>(() => today());
  const [eventType, setEventType] = useState('');
  const [dedupeIp, setDedupeIp] = useState(false);
  const [keyword, setKeyword] = useState('');
  const [appliedKeyword, setAppliedKeyword] = useState('');
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(20);
  const bounds = useMemo(() => dateParams(range), [range]);

  const query = useQuery({
    queryKey: [
      'audit-visitors', bounds.frm, bounds.to, eventType, dedupeIp,
      appliedKeyword, page, pageSize,
    ],
    queryFn: () => get<VisitorResponse>('/api/system/audit/visitors', {
      page,
      page_size: pageSize,
      ...bounds,
      q: appliedKeyword || undefined,
      event_type: eventType || undefined,
      dedupe_ip: dedupeIp,
    }),
    refetchInterval: 15000,
  });
  const summary = query.data?.summary;

  return (
    <Space direction="vertical" size={16} style={{ width: '100%' }}>
      <div className="ais-audit-toolbar">
        <Space wrap size={10}>
          <RangePicker
            allowClear
            value={range}
            onChange={(value) => {
              setRange(value ? [value[0], value[1]] : null);
              setPage(1);
            }}
          />
          <Select
            value={eventType}
            onChange={(value) => {
              setEventType(value);
              setPage(1);
            }}
            style={{ width: 142 }}
            options={[
              { value: '', label: tf('全部记录') },
              { value: 'page_view', label: tf('页面访问') },
              { value: 'click', label: tf('点击操作') },
            ]}
          />
          <Checkbox
            checked={dedupeIp}
            onChange={(event) => {
              setDedupeIp(event.target.checked);
              setPage(1);
            }}
          >
            {tf('按 IP 去重')}
          </Checkbox>
          <Input.Search
            allowClear
            value={keyword}
            onChange={(event) => setKeyword(event.target.value)}
            onSearch={(value) => {
              setAppliedKeyword(value.trim());
              setPage(1);
            }}
            placeholder={tf('搜索 IP / 用户 / 路径 / 页面')}
            style={{ width: 270 }}
          />
          <Button
            icon={<ReloadOutlined />}
            onClick={() => void qc.invalidateQueries({ queryKey: ['audit-visitors'] })}
          >
            {tf('刷新')}
          </Button>
        </Space>
      </div>

      <Row gutter={[14, 14]}>
        <Col xs={12} lg={6}>
          <StatCard
            icon={<TeamOutlined />}
            label={tf('独立 IP')}
            value={summary?.unique_ips ?? 0}
            color="#3b6fe0"
            compact
          />
        </Col>
        <Col xs={12} lg={6}>
          <StatCard
            icon={<EyeOutlined />}
            label={tf('页面访问')}
            value={summary?.page_views ?? 0}
            color="#7a5af8"
            compact
          />
        </Col>
        <Col xs={12} lg={6}>
          <StatCard
            icon={<ThunderboltOutlined />}
            label={tf('点击操作')}
            value={summary?.clicks ?? 0}
            color="#e6a23c"
            compact
          />
        </Col>
        <Col xs={12} lg={6}>
          <StatCard
            icon={<WifiOutlined />}
            label={tf('当前在线')}
            value={summary?.online ?? 0}
            hint={tf('近 15 分钟活跃 IP')}
            color="#18a058"
            compact
          />
        </Col>
      </Row>

      <Table<VisitorRecord>
        rowKey="id"
        size="small"
        loading={query.isLoading || query.isFetching}
        dataSource={query.data?.items || []}
        scroll={{ x: 1220 }}
        pagination={{
          current: page,
          pageSize,
          total: query.data?.total || 0,
          showSizeChanger: true,
          pageSizeOptions: [20, 50, 100],
          showTotal: (total) => `共 ${total} 条`,
        }}
        onChange={(pagination) => {
          setPage(pagination.current || 1);
          setPageSize(pagination.pageSize || 20);
        }}
        columns={[
          {
            title: tf('访问时间'),
            dataIndex: 'at',
            width: 172,
            render: (value: number) => timeText(value),
          },
          {
            title: tf('客户端 IP'),
            dataIndex: 'ip',
            width: 145,
            render: (value: string) => value
              ? <Tag color="geekblue" style={{ margin: 0 }}>{value}</Tag>
              : '-',
          },
          {
            title: tf('用户'),
            width: 145,
            render: (_: unknown, item) => (
              <div>
                <div>{item.display_name || item.username || '-'}</div>
                {item.username ? (
                  <Typography.Text type="secondary" style={{ fontSize: 11 }}>
                    {item.username}
                  </Typography.Text>
                ) : null}
              </div>
            ),
          },
          {
            title: tf('类型'),
            dataIndex: 'event_type',
            width: 105,
            render: (value: string) => (
              <Tag color={value === 'click' ? 'gold' : 'blue'}>
                {value === 'click' ? tf('点击操作') : tf('页面访问')}
              </Tag>
            ),
          },
          {
            title: tf('访问路径 / 操作'),
            width: 320,
            render: (_: unknown, item) => (
              <div>
                <Typography.Text code copyable={!!item.path}>{item.path || '-'}</Typography.Text>
                {item.target ? (
                  <div style={{ marginTop: 3 }}>
                    <Typography.Text type="secondary">{item.target}</Typography.Text>
                  </div>
                ) : null}
              </div>
            ),
          },
          {
            title: tf('页面标题'),
            dataIndex: 'page_title',
            width: 170,
            ellipsis: true,
          },
          {
            title: 'User-Agent',
            dataIndex: 'user_agent',
            width: 280,
            ellipsis: { showTitle: true },
          },
        ]}
      />
    </Space>
  );
}

function OperationPanel() {
  const tf = useFixedText();
  const qc = useQueryClient();
  const [range, setRange] = useState<DateRange>(() => today());
  const [operationType, setOperationType] = useState<'all' | 'api' | 'business'>('all');
  const [selectedUser, setSelectedUser] = useState('');
  const [keyword, setKeyword] = useState('');
  const [appliedKeyword, setAppliedKeyword] = useState('');
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(20);
  const bounds = useMemo(() => dateParams(range), [range]);
  const actors = useQuery({
    queryKey: ['audit-operation-actors'],
    queryFn: () => get<AuditActorResponse>('/api/system/audit/actors'),
    refetchInterval: 60_000,
  });
  const actorOptions = useMemo(() => {
    const options = [
      { value: '', label: tf('全部用户') },
      ...(actors.data?.items || []).map((item) => ({
        value: item.username,
        label: `${item.display_name || item.username}`
          + `${item.display_name && item.display_name !== item.username ? ` · ${item.username}` : ''}`
          + `（${item.record_count}）`,
      })),
    ];
    if ((actors.data?.anonymous_count || 0) > 0) {
      options.push({
        value: ANONYMOUS_ACTOR,
        label: `${tf('匿名 / 系统调用')}（${actors.data?.anonymous_count || 0}）`,
      });
    }
    return options;
  }, [actors.data, tf]);

  const query = useQuery({
    queryKey: [
      'audit-operations', bounds.frm, bounds.to, operationType, selectedUser,
      appliedKeyword, page, pageSize,
    ],
    queryFn: () => get<OperationResponse>('/api/system/audit/operations', {
      page,
      page_size: pageSize,
      ...bounds,
      q: appliedKeyword || undefined,
      username: selectedUser && selectedUser !== ANONYMOUS_ACTOR
        ? selectedUser
        : undefined,
      anonymous: selectedUser === ANONYMOUS_ACTOR ? true : undefined,
      is_api: operationType === 'api'
        ? true
        : operationType === 'business' ? false : undefined,
    }),
  });
  const summary = query.data?.summary;

  return (
    <Space direction="vertical" size={16} style={{ width: '100%' }}>
      <div className="ais-audit-toolbar">
        <Space wrap size={10}>
          <RangePicker
            allowClear
            value={range}
            onChange={(value) => {
              setRange(value ? [value[0], value[1]] : null);
              setPage(1);
            }}
          />
          <Select
            value={operationType}
            onChange={(value) => {
              setOperationType(value);
              setPage(1);
            }}
            style={{ width: 150 }}
            options={[
              { value: 'all', label: tf('全部类型') },
              { value: 'api', label: tf('API 请求') },
              { value: 'business', label: tf('业务操作') },
            ]}
          />
          <Select
            allowClear
            showSearch
            value={selectedUser}
            onChange={(value) => {
              setSelectedUser(value || '');
              setPage(1);
            }}
            style={{ width: 230 }}
            placeholder={tf('用户筛选')}
            optionFilterProp="label"
            options={actorOptions}
          />
          <Input.Search
            allowClear
            value={keyword}
            onChange={(event) => setKeyword(event.target.value)}
            onSearch={(value) => {
              setAppliedKeyword(value.trim());
              setPage(1);
            }}
            placeholder={tf('搜索操作人 / 动作 / 参数 / 结果')}
            style={{ width: 310 }}
          />
          <Button
            icon={<ReloadOutlined />}
            onClick={() => {
              void qc.invalidateQueries({ queryKey: ['audit-operations'] });
              void qc.invalidateQueries({ queryKey: ['audit-operation-actors'] });
            }}
          >
            {tf('刷新')}
          </Button>
        </Space>
      </div>

      <Row gutter={[14, 14]}>
        <Col xs={24} md={8}>
          <StatCard
            icon={<HistoryOutlined />}
            label={tf('操作记录')}
            value={summary?.total ?? 0}
            color="#3b6fe0"
            compact
          />
        </Col>
        <Col xs={12} md={8}>
          <StatCard
            icon={<UserOutlined />}
            label={tf('操作人员')}
            value={summary?.actors ?? 0}
            color="#7a5af8"
            compact
          />
        </Col>
        <Col xs={12} md={8}>
          <StatCard
            icon={<WarningOutlined />}
            label={tf('异常记录')}
            value={summary?.failed ?? 0}
            color="#e5534b"
            compact
          />
        </Col>
      </Row>

      <Table<OperationRecord>
        rowKey="id"
        size="small"
        loading={query.isLoading || query.isFetching}
        dataSource={query.data?.items || []}
        scroll={{ x: 1180 }}
        pagination={{
          current: page,
          pageSize,
          total: query.data?.total || 0,
          showSizeChanger: true,
          pageSizeOptions: [20, 50, 100],
          showTotal: (total) => `共 ${total} 条`,
        }}
        onChange={(pagination) => {
          setPage(pagination.current || 1);
          setPageSize(pagination.pageSize || 20);
        }}
        expandable={{
          expandedRowRender: (item) => (
            <pre className="ais-audit-json">
              {JSON.stringify(item.params ?? {}, null, 2)}
            </pre>
          ),
        }}
        columns={[
          {
            title: tf('操作时间'),
            dataIndex: 'at',
            width: 172,
            render: (value: number) => timeText(value),
          },
          {
            title: tf('操作人'),
            width: 145,
            render: (_: unknown, item) => (
              <div>
                <div>{item.display_name || item.username || tf('匿名')}</div>
                {item.username ? (
                  <Typography.Text type="secondary" style={{ fontSize: 11 }}>
                    {item.username}
                  </Typography.Text>
                ) : null}
              </div>
            ),
          },
          {
            title: tf('客户端 IP'),
            dataIndex: 'ip',
            width: 140,
            render: (value: string) => value
              ? <Tag color="geekblue" style={{ margin: 0 }}>{value}</Tag>
              : '-',
          },
          {
            title: tf('操作动作'),
            dataIndex: 'action',
            width: 220,
            render: (value: string) => (
              <div>
                <div>{ACTION_LABELS[value] || value || '-'}</div>
                {ACTION_LABELS[value] ? (
                  <Typography.Text type="secondary" style={{ fontSize: 11 }}>
                    {value}
                  </Typography.Text>
                ) : null}
              </div>
            ),
          },
          {
            title: tf('操作对象 / 参数'),
            dataIndex: 'params',
            width: 310,
            ellipsis: { showTitle: true },
            render: (value: unknown, item) => (
              item.action === 'api.request'
                ? apiRequestSummary(value) || paramSummary(value)
                : paramSummary(value)
            ),
          },
          {
            title: tf('结果'),
            dataIndex: 'result',
            width: 170,
            render: (value: unknown) => {
              const text = String(value || '-');
              const color = isFailedResult(value)
                ? 'error'
                : isCompletedResult(value ? value : '') ? 'success' : 'processing';
              return <Tag color={color}>{text}</Tag>;
            },
          },
        ]}
      />
    </Space>
  );
}

export default function AuditLogs() {
  const tf = useFixedText();
  const [searchParams, setSearchParams] = useSearchParams();
  const activeKey = searchParams.get('tab') === 'operations' ? 'operations' : 'visitors';

  return (
    <Space direction="vertical" size={16} style={{ width: '100%' }}>
      <Alert
        type="info"
        showIcon
        icon={<SafetyCertificateOutlined />}
        message={tf('审计日志')}
        description={tf('访客审计记录页面访问与关键点击；操作审计记录全部 API 请求、登录、配置变更和任务操作。日志仅用于安全追踪和问题排查。')}
      />
      <Card className="ais-card">
        <Tabs
          activeKey={activeKey}
          onChange={(key) => setSearchParams({ tab: key }, { replace: true })}
          items={[
            {
              key: 'visitors',
              label: (
                <Space size={6}>
                  <GlobalOutlined />
                  {tf('访客审计')}
                </Space>
              ),
              children: <VisitorPanel />,
            },
            {
              key: 'operations',
              label: (
                <Space size={6}>
                  <SafetyCertificateOutlined />
                  {tf('操作审计')}
                </Space>
              ),
              children: <OperationPanel />,
            },
          ]}
        />
      </Card>
    </Space>
  );
}
