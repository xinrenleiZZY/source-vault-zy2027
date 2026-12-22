import { Alert, Collapse, Descriptions, Empty, Space, Table, Tag, Typography } from 'antd';

import { fmtTime } from '../utils/format';

type Row = Record<string, unknown>;

const ACTION_LABEL: Record<string, string> = {
  ask: '继续追问',
  done: '信息已齐',
  drop: '不做此款',
  ignore: '忽略',
  need_human: '转人工',
  give_up: '信息不全',
  acknowledge: '自动确认',
  ack: '自动确认',
  nudge: '超时追问',
  nudge_failed: '追问失败'
};

const STATE_LABEL: Record<string, string> = {
  waiting: '等待回复',
  silent_wait: '静默等待',
  done: '已结束',
  dropped: '已放弃',
  quoted: '已报价',
  need_human: '需人工联系',
  needs_human: '需人工联系',
  give_up: '信息不全'
};

const STAGE_LABEL: Record<string, string> = {
  searched: '已搜图',
  contacted: '已联系',
  collected: '已采集',
  collecting: '采集中',
  pending: '待开始'
};

const SUMMARY_LABEL: Record<string, string> = {
  campaign: '任务 ID',
  mode: '发送模式',
  stage: '任务阶段',
  detail: '执行说明',
  processed: '处理会话',
  matched: '匹配会话',
  total: '已联系商家',
  unmatched: '未匹配',
  opened: '已打开会话',
  asked: '已追问',
  dropped: '不做此款',
  needHuman: '转人工',
  giveUp: '信息不全',
  sent: '已发送',
  drafted: '已填草稿',
  locked: '会话占用',
  acknowledged: '自动确认',
  targets: '目标客户',
  followups: '累计追问',
  followup_limit: '追问上限',
  reply_timeout_sec: '客户超时秒数',
  elapsed_sec: '步骤耗时（秒）',
  rounds_done: '已完成轮次',
  stopped: '停止原因',
  all_done: '全部客户完成',
  table_rows: '会话表行数',
  sent_table: '会话表已发送',
  contacted: '累计联系商家',
  reply_detail_error: '回复明细读取错误'
};

const HIDDEN_SUMMARY_KEYS = new Set([
  'customers', 'steps', 'reply_details', 'processed_customers',
  'next', 'completeness', 'resend', 'audit', 'feishu', 'table', 'event_context',
  'error', 'step', 'kind', 'result'
]);

const recordOf = (value: unknown): Row =>
  value !== null && typeof value === 'object' && !Array.isArray(value) ? value as Row : {};

const rowsOf = (value: unknown): Row[] =>
  Array.isArray(value) ? value.map(recordOf).filter((row) => Object.keys(row).length > 0) : [];

const textOf = (value: unknown): string =>
  value === null || value === undefined || value === '' ? '' : String(value);

function Json({ value }: { value: unknown }) {
  return (
    <pre
      style={{
        background: 'var(--surface-subtle)',
        borderRadius: 8,
        padding: 10,
        fontSize: 12,
        maxHeight: 320,
        overflow: 'auto',
        margin: 0,
        whiteSpace: 'pre-wrap',
        wordBreak: 'break-all'
      }}
    >
      {typeof value === 'string' ? value : JSON.stringify(value, null, 2)}
    </pre>
  );
}

function valueTag(key: string, value: unknown) {
  if (key === 'stage') return <Tag color="blue">{STAGE_LABEL[textOf(value)] || textOf(value)}</Tag>;
  if (key === 'stopped') return <Tag color="orange">{textOf(value) || '-'}</Tag>;
  if (typeof value === 'boolean') return <Tag color={value ? 'green' : 'default'}>{value ? '是' : '否'}</Tag>;
  return textOf(value) || '-';
}

export default function JobResultView({ result }: { result: unknown }) {
  if (result === null || result === undefined || result === '') {
    return <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="这一步还没有执行结果" />;
  }

  const outer = recordOf(result);
  const nested = recordOf(outer.result);
  const data = Object.keys(nested).length ? nested : outer;
  const kind = textOf(outer.kind);
  const rawReplies = rowsOf(data.reply_details);
  const eventRows = rowsOf(data.steps);
  const replies = rawReplies.length
    ? rawReplies
    : eventRows.filter((row) => textOf(row.event) === 'reply');
  const customers = rowsOf(data.customers);
  const eventContext = recordOf(data.event_context || outer.event_context);
  const next = recordOf(outer.next);
  const error = textOf(data.error || outer.error);

  const summary = Object.entries(data)
    .filter(([key, value]) =>
      !HIDDEN_SUMMARY_KEYS.has(key)
      && (typeof value === 'string' || typeof value === 'number' || typeof value === 'boolean' || value === null)
    )
    .filter(([, value]) => value !== null && value !== undefined && value !== '');
  if (outer.contacted !== undefined && !summary.some(([key]) => key === 'contacted')) {
    summary.unshift(['contacted', outer.contacted]);
  }

  const replyColumns = [
    {
      title: '时间',
      width: 138,
      render: (_: unknown, row: Row) => fmtTime(Number(row.at || row.epoch || 0), false)
    },
    {
      title: '供应商 / 会话',
      width: 170,
      render: (_: unknown, row: Row) => (
        <Space direction="vertical" size={0}>
          <Typography.Text strong>{textOf(row.customer || row.conv_name || row.shop) || '-'}</Typography.Text>
          <Typography.Text type="secondary" style={{ fontSize: 11 }} ellipsis>
            {textOf(row.conv_key) || '-'}
          </Typography.Text>
        </Space>
      )
    },
    {
      title: '供应商回复原文',
      render: (_: unknown, row: Row) => (
        <Typography.Text style={{ whiteSpace: 'pre-wrap' }}>
          {textOf(row.inbound || row.inbound_text) || '（无文本；可能为图片或旧记录未保存原文）'}
        </Typography.Text>
      )
    },
    {
      title: '解析 / 动作',
      width: 112,
      render: (_: unknown, row: Row) => {
        const action = textOf(row.action || row.ai_action);
        return <Tag color={action === 'ask' ? 'blue' : action === 'done' ? 'green' : action === 'drop' ? 'default' : 'orange'}>
          {ACTION_LABEL[action] || action || '-'}
        </Tag>;
      }
    },
    {
      title: '系统拟回复',
      width: 260,
      render: (_: unknown, row: Row) => (
        <Typography.Text style={{ whiteSpace: 'pre-wrap' }}>
          {textOf(row.reply || row.ai_reply) || '-'}
        </Typography.Text>
      )
    },
    {
      title: '发送',
      width: 72,
      render: (_: unknown, row: Row) =>
        row.sent === undefined || row.sent === null
          ? '-'
          : <Tag color={row.sent ? 'green' : 'default'}>{row.sent ? '已发送' : '未发送'}</Tag>
    }
  ];

  const customerColumns = [
    {
      title: '客户',
      render: (_: unknown, row: Row) => (
        <Space direction="vertical" size={0}>
          <Typography.Text strong>{textOf(row.name || row.customer) || '-'}</Typography.Text>
          <Typography.Text type="secondary" style={{ fontSize: 11 }} ellipsis>
            {textOf(row.conv_key) || '-'}
          </Typography.Text>
        </Space>
      )
    },
    {
      title: '状态',
      width: 110,
      render: (_: unknown, row: Row) => {
        const state = textOf(row.state || row.status);
        return <Tag>{STATE_LABEL[state] || state || '-'}</Tag>;
      }
    },
    { title: '完成轮次', dataIndex: 'rounds_done', width: 86, render: (value: unknown) => textOf(value) || '0' },
    {
      title: '追问',
      width: 78,
      render: (_: unknown, row: Row) =>
        `${textOf(row.followups) || '0'}/${textOf(row.followup_limit) || '-'}`
    },
    { title: '当前原因 / 最后动作', render: (_: unknown, row: Row) => textOf(row.reason || row.lastAction) || '-' },
    {
      title: '下次处理',
      width: 145,
      render: (_: unknown, row: Row) => Number(row.next_action_at || 0) > 0
        ? fmtTime(Number(row.next_action_at), false)
        : '-'
    }
  ];

  return (
    <Space direction="vertical" size={14} style={{ width: '100%' }}>
      {error ? <Alert type="error" showIcon message="执行结果包含错误" description={error} /> : null}

      {summary.length ? (
        <Descriptions title="执行摘要" size="small" bordered column={{ xs: 1, md: 2 }}>
          {summary.map(([key, value]) => (
            <Descriptions.Item key={key} label={SUMMARY_LABEL[key] || key}>
              {valueTag(key, value)}
            </Descriptions.Item>
          ))}
        </Descriptions>
      ) : null}

      {Object.keys(next).length ? (
        <Descriptions title="下一步安排" size="small" bordered column={2}>
          <Descriptions.Item label="步骤类型">{textOf(next.kind) || '-'}</Descriptions.Item>
          <Descriptions.Item label="计划时间">
            {Number(next.run_after || 0) > 0 ? fmtTime(Number(next.run_after), true) : '立即'}
          </Descriptions.Item>
          <Descriptions.Item label="下一步步骤 ID" span={2}>
            <Typography.Text copyable>{textOf(next.id) || '-'}</Typography.Text>
          </Descriptions.Item>
        </Descriptions>
      ) : null}

      {Object.keys(eventContext).length ? (
        <Descriptions title="触发本次采集的消息" size="small" bordered column={{ xs: 1, md: 2 }}>
          <Descriptions.Item label="供应商 / 会话">
            <Space direction="vertical" size={0}>
              <Typography.Text strong>{textOf(eventContext.customer) || '-'}</Typography.Text>
              <Typography.Text type="secondary" style={{ fontSize: 11 }} copyable>
                {textOf(eventContext.conv_key) || '-'}
              </Typography.Text>
            </Space>
          </Descriptions.Item>
          <Descriptions.Item label="事件时间">
            {Number(eventContext.at || 0) > 0 ? fmtTime(Number(eventContext.at), true) : '-'}
          </Descriptions.Item>
          <Descriptions.Item label="收到的原始消息" span={2}>
            <Typography.Text style={{ whiteSpace: 'pre-wrap' }}>
              {textOf(eventContext.inbound) || '（无文本，可能是图片或事件正文本已过期）'}
            </Typography.Text>
          </Descriptions.Item>
          <Descriptions.Item label="事件 ID">{textOf(eventContext.event_id) || '-'}</Descriptions.Item>
          <Descriptions.Item label="事件状态">{textOf(eventContext.status) || '-'}</Descriptions.Item>
        </Descriptions>
      ) : null}

      {replies.length ? (
        <Table
          rowKey={(row, index) => `${row.at || row.epoch || index}-${row.conv_key || row.customer || index}`}
          size="small"
          title={() => <Typography.Text strong>供应商回复与 AI 处理明细</Typography.Text>}
          dataSource={replies}
          columns={replyColumns}
          pagination={replies.length > 10 ? { pageSize: 10, showSizeChanger: false } : false}
          scroll={{ x: 1120 }}
          expandable={{
            rowExpandable: (row) => !!row.detail || !!row.missing,
            expandedRowRender: (row) => (
              <Space direction="vertical" size={6} style={{ width: '100%' }}>
                {row.missing ? <Typography.Text>缺失字段：{textOf(row.missing)}</Typography.Text> : null}
                {row.detail ? <Json value={row.detail} /> : null}
              </Space>
            )
          }}
        />
      ) : null}

      {customers.length ? (
        <Table
          rowKey={(row, index) => `${row.conv_key || row.name || index}`}
          size="small"
          title={() => <Typography.Text strong>客户处理状态</Typography.Text>}
          dataSource={customers}
          columns={customerColumns}
          pagination={customers.length > 10 ? { pageSize: 10, showSizeChanger: false } : false}
          scroll={{ x: 900 }}
        />
      ) : null}

      {!summary.length && !replies.length && !customers.length && !error ? (
        <Alert type="info" showIcon message="该作业没有可识别的业务明细，可在下方查看完整原始结果。" />
      ) : null}

      <Collapse
        size="small"
        items={[
          {
            key: 'raw',
            label: `完整原始结果${kind ? `（${kind}）` : ''}`,
            children: <Json value={result} />
          }
        ]}
      />
    </Space>
  );
}
