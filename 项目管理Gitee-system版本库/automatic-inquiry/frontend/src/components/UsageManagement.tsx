import { useMemo, useState } from 'react';
import {
  Button, Card, Col, DatePicker, Empty, Row, Select, Space, Statistic, Table, Tag,
  Typography, message
} from 'antd';
import { DownloadOutlined, ReloadOutlined } from '@ant-design/icons';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { type Dayjs } from 'dayjs';

import { get } from '../api/client';
import type { AiModel, AiUsage } from '../api/types';
import { dayjsInTimeZone, fmtFileStamp, fmtTime } from '../utils/format';

const { RangePicker } = DatePicker;

const SOURCE_OPTIONS = [
  'product_screen',
  'quote_stage1',
  'quote_stage1_evidence_repair',
  'quote_stage2',
  'quote_stage2_evidence_repair',
  'compose_reply',
  'session_compact',
  'connectivity_test',
].map((value) => ({ value, label: value }));

function n(value?: number | null) {
  return Number(value || 0).toLocaleString();
}

function csvEscape(value: unknown) {
  const text = String(value ?? '');
  return `"${text.replace(/"/g, '""')}"`;
}

export default function UsageManagement() {
  const qc = useQueryClient();
  const [range, setRange] = useState<[Dayjs, Dayjs]>(() => {
    const now = dayjsInTimeZone();
    return [now.subtract(29, 'day').startOf('day'), now.endOf('day')];
  });
  const [providerId, setProviderId] = useState<string>();
  const [modelId, setModelId] = useState<number>();
  const [accountId, setAccountId] = useState<string>();
  const [status, setStatus] = useState<string>();
  const [source, setSource] = useState<string>();

  const models = useQuery({
    queryKey: ['it-ai-config'],
    queryFn: () => get<{ models: AiModel[]; providers: Array<{ provider_id: string; name: string }> }>('/api/it/ai'),
  });
  const params = useMemo(() => ({
    frm: range[0].valueOf(),
    to: range[1].valueOf(),
    provider_id: providerId || '',
    model_config_id: modelId,
    account_id: accountId || '',
    status: status || '',
    source: source || '',
    limit: 1000,
  }), [range, providerId, modelId, accountId, status, source]);
  const usage = useQuery({
    queryKey: ['it-ai-usage', params],
    queryFn: () => get<AiUsage>('/api/it/ai/usage', params),
  });
  const summary = usage.data?.summary;

  const exportCsv = () => {
    const rows = usage.data?.items || [];
    if (!rows.length) {
      message.warning('当前筛选范围没有调用记录');
      return;
    }
    const headers = [
      'time', 'provider', 'model', 'source', 'account_id', 'portal_username',
      'campaign_id', 'prompt_tokens', 'completion_tokens', 'total_tokens',
      'estimated_cost', 'currency', 'status', 'elapsed_ms',
    ];
    const body = rows.map((row) => [
      fmtTime(row.epoch),
      row.provider_name || row.provider_id,
      row.model,
      row.source,
      row.account_id,
      row.portal_username,
      row.campaign_id,
      row.prompt_tokens,
      row.completion_tokens,
      row.total_tokens,
      row.estimated_cost,
      row.currency,
      row.status,
      row.elapsed_ms,
    ].map(csvEscape).join(','));
    const blob = new Blob([`\uFEFF${headers.join(',')}\n${body.join('\n')}`], {
      type: 'text/csv;charset=utf-8',
    });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = `ai-usage-${fmtFileStamp(Date.now())}.csv`;
    link.click();
    URL.revokeObjectURL(url);
  };

  return (
    <Space direction="vertical" size={16} style={{ width: '100%' }}>
      <Card>
        <Space wrap size={10}>
          <RangePicker
            value={range}
            allowClear={false}
            onChange={(value) => {
              if (value?.[0] && value?.[1]) setRange([value[0], value[1]]);
            }}
          />
          <Select
            allowClear
            placeholder="全部厂商"
            style={{ width: 160 }}
            value={providerId}
            onChange={setProviderId}
            options={(models.data?.providers || []).map((item) => ({
              value: item.provider_id,
              label: item.name,
            }))}
          />
          <Select
            allowClear
            placeholder="全部模型"
            style={{ width: 210 }}
            value={modelId}
            onChange={setModelId}
            options={(models.data?.models || [])
              .filter((item) => !providerId || item.provider_id === providerId)
              .map((item) => ({
                value: item.id,
                label: `${item.display_name} · ${item.provider_name}`,
              }))}
          />
          <Select
            allowClear
            placeholder="全部账户"
            style={{ width: 130 }}
            value={accountId}
            onChange={setAccountId}
            options={['no1', 'no2', 'no3', 'system'].map((value) => ({ value, label: value }))}
          />
          <Select
            allowClear
            placeholder="全部状态"
            style={{ width: 130 }}
            value={status}
            onChange={setStatus}
            options={['success', 'error'].map((value) => ({ value, label: value }))}
          />
          <Select
            allowClear
            placeholder="全部调用类型"
            style={{ width: 210 }}
            value={source}
            onChange={setSource}
            options={SOURCE_OPTIONS}
          />
          <Button icon={<ReloadOutlined />} onClick={() => void qc.invalidateQueries({ queryKey: ['it-ai-usage'] })}>
            刷新
          </Button>
          <Button icon={<DownloadOutlined />} onClick={exportCsv}>导出 CSV</Button>
        </Space>
      </Card>

      <Row gutter={[12, 12]}>
        {[
          ['调用次数', n(summary?.calls)],
          ['成功率', `${summary?.calls ? ((summary.success_calls / summary.calls) * 100).toFixed(1) : '0.0'}%`],
          ['总 Tokens', n(summary?.total_tokens)],
          ['预估费用', `¥ ${Number(summary?.estimated_cost || 0).toFixed(4)}`],
          ['平均耗时', `${n(summary?.avg_elapsed_ms)} ms`],
        ].map(([label, value]) => (
          <Col xs={12} lg={4} key={label}>
            <Card size="small"><Statistic title={label} value={value} /></Card>
          </Col>
        ))}
      </Row>

      <Row gutter={[16, 16]}>
        <Col xs={24} xl={8}>
          <Card title="按厂商" size="small">
            <Table
              rowKey="provider_id"
              size="small"
              pagination={false}
              dataSource={usage.data?.by_provider || []}
              columns={[
                { title: '厂商', dataIndex: 'provider_name' },
                { title: '调用', dataIndex: 'calls', width: 75 },
                { title: 'Tokens', dataIndex: 'total_tokens', width: 90, render: (v: number) => n(v) },
              ]}
            />
          </Card>
        </Col>
        <Col xs={24} xl={8}>
          <Card title="按账户" size="small">
            <Table
              rowKey="account_id"
              size="small"
              pagination={false}
              dataSource={usage.data?.by_account || []}
              columns={[
                { title: '账户', dataIndex: 'account_id' },
                { title: '调用', dataIndex: 'calls', width: 75 },
                { title: 'Tokens', dataIndex: 'total_tokens', width: 90, render: (v: number) => n(v) },
              ]}
            />
          </Card>
        </Col>
        <Col xs={24} xl={8}>
          <Card title="按调用类型" size="small">
            <Table
              rowKey="source"
              size="small"
              pagination={false}
              dataSource={usage.data?.by_source || []}
              columns={[
                { title: '类型', dataIndex: 'source' },
                { title: '调用', dataIndex: 'calls', width: 75 },
                { title: 'Tokens', dataIndex: 'total_tokens', width: 90, render: (v: number) => n(v) },
              ]}
            />
          </Card>
        </Col>
      </Row>

      <Card title="调用明细">
        <Table
          rowKey={(row) => `${row.account_id}:${row.id}`}
          loading={usage.isLoading}
          dataSource={usage.data?.items || []}
          scroll={{ x: 1200 }}
          locale={{ emptyText: <Empty description="暂无调用记录" /> }}
          columns={[
            {
              title: '时间',
              dataIndex: 'epoch',
              width: 165,
              fixed: 'left',
              render: (value: number) => fmtTime(value),
            },
            {
              title: '厂商 / 模型',
              width: 230,
              render: (_: unknown, row) => (
                <span>
                  <Typography.Text strong>{row.provider_name || row.provider_id || '-'}</Typography.Text>
                  <div><Typography.Text type="secondary">{row.model}</Typography.Text></div>
                </span>
              ),
            },
            { title: '类型', dataIndex: 'source', width: 200 },
            { title: '账户', dataIndex: 'account_id', width: 90 },
            { title: '门户账户', dataIndex: 'portal_username', width: 130, render: (v) => v || '-' },
            { title: '任务', dataIndex: 'campaign_id', width: 90, render: (v) => v ? `#${v}` : '-' },
            {
              title: 'Tokens',
              width: 155,
              render: (_: unknown, row) => `${n(row.prompt_tokens)} / ${n(row.completion_tokens)}`,
            },
            {
              title: '费用',
              dataIndex: 'estimated_cost',
              width: 110,
              render: (v: number | null, row) => v == null ? '-' : `${row.currency || ''} ${Number(v).toFixed(6)}`,
            },
            {
              title: '耗时',
              dataIndex: 'elapsed_ms',
              width: 100,
              render: (v: number) => `${n(v)} ms`,
            },
            {
              title: '状态',
              dataIndex: 'status',
              width: 90,
              render: (v: string) => <Tag color={v === 'success' ? 'success' : 'error'}>{v}</Tag>,
            },
          ]}
        />
      </Card>
    </Space>
  );
}
