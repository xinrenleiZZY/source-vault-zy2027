import { useEffect, useMemo, useState, type ReactNode } from 'react';
import { Button, Card, DatePicker, Dropdown, Input, Segmented, Select, Space, Switch, Table, Tag, Tooltip, Typography } from 'antd';
import {
  ArrowDownOutlined,
  ArrowUpOutlined,
  CalculatorOutlined,
  CheckCircleOutlined,
  CommentOutlined,
  DownloadOutlined,
  ReloadOutlined
} from '@ant-design/icons';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import dayjs, { type Dayjs } from 'dayjs';

import { get } from '../api/client';
import type { Campaign, CompareRow } from '../api/types';
import { useAuth } from '../auth/AuthContext';
import { basisLabel, fmtMoney, fmtTime, verdictColor } from '../utils/format';
import { useFixedText } from '../i18n/fixedText';
import { campaignMatchesSearch, portalOperatorName, taskShortCode } from '../utils/taskCode';

interface CompareResp {
  items: CompareRow[];
  summary: {
    total: number;
    quoted: number;
    not_matching: number;
    need_human: number;
    priced: number;
    min_price: number | null;
    max_price: number | null;
    avg_price: number | null;
    meets_target: number;
    expected_price: number | null;
  };
  limit: number;
  offset: number;
}

type CompareMetricTone = 'blue' | 'purple' | 'green' | 'red' | 'cyan';

function CompareMetricCard({
  media,
  label,
  value,
  hint,
  tone
}: {
  media: ReactNode;
  label: string;
  value: ReactNode;
  hint: string;
  tone: CompareMetricTone;
}) {
  return (
    <article className={`compare-metric compare-metric-${tone}`}>
      <div className="compare-metric-main">
        <div className="compare-metric-media">{media}</div>
        <div className="compare-metric-copy">
          <strong className="compare-metric-value">{value ?? '-'}</strong>
          <span className="compare-metric-label">{label}</span>
        </div>
      </div>
      <p className="compare-metric-hint" title={hint}>{hint}</p>
    </article>
  );
}

export default function Compare() {
  const tf = useFixedText();
  const qc = useQueryClient();
  const { user } = useAuth();
  const [creatorFilter, setCreatorFilter] = useState<string | undefined>();
  const [campaignId, setCampaignId] = useState<number | undefined>();
  const [product, setProduct] = useState('');
  const [range, setRange] = useState<[Dayjs, Dayjs] | null>(null);
  const [onlyPriced, setOnlyPriced] = useState(false);
  /* 页面默认保留"不做此款"的行（标注结论，能看到对方原话/原因）；
     导出 CSV 时后端会默认把这些行隐藏掉，见 repo.csv_rows。 */
  const [includeDropped, setIncludeDropped] = useState(true);
  const [viewMode, setViewMode] = useState<'detail' | 'concise'>('detail');
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(20);

  const campaigns = useQuery({
    queryKey: ['campaigns'],
    queryFn: () => get<{ items: Campaign[] }>('/api/campaigns', {
      include_archived: true,
      limit: 1000
    })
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

  const params = useMemo(() => {
    const p: Record<string, unknown> = {
      limit: pageSize,
      offset: (page - 1) * pageSize
    };
    if (creatorFilter) p.created_by = creatorFilter;
    if (campaignId) p.campaign_id = campaignId;
    if (product.trim()) p.product = product.trim();
    if (range) {
      p.from = range[0].format('YYYY-MM-DD');
      p.to = range[1].format('YYYY-MM-DD 23:59:59');
    }
    if (onlyPriced) p.only_priced = true;
    if (includeDropped) p.include_dropped = true;
    return p;
  }, [campaignId, creatorFilter, page, pageSize, product, range, onlyPriced, includeDropped]);

  const data = useQuery({
    queryKey: ['compare', params],
    queryFn: () => get<CompareResp>('/api/data/compare', params)
  });

  useEffect(() => {
    const h = () => void qc.invalidateQueries();
    window.addEventListener('ais:refresh', h);
    return () => window.removeEventListener('ais:refresh', h);
  }, [qc]);

  useEffect(() => {
    if (user?.username) setCreatorFilter(user.username);
  }, [user?.username]);

  useEffect(() => {
    if (!campaignId || !creatorFilter) return;
    const selected = campaigns.data?.items.find((campaign) => campaign.id === campaignId);
    if (selected && selected.created_by !== creatorFilter) setCampaignId(undefined);
  }, [campaignId, campaigns.data, creatorFilter]);

  useEffect(() => {
    setPage(1);
  }, [campaignId, creatorFilter, product, range, onlyPriced, includeDropped, viewMode]);

  useEffect(() => {
    const total = data.data?.summary?.total || 0;
    const lastPage = Math.max(1, Math.ceil(total / pageSize));
    if (page > lastPage) setPage(lastPage);
  }, [data.data?.summary?.total, page, pageSize]);

  const exportQuery = useMemo(() => {
    const qs = new URLSearchParams();
    if (creatorFilter) qs.set('created_by', creatorFilter);
    if (campaignId) qs.set('campaign_id', String(campaignId));
    if (product.trim()) qs.set('product', product.trim());
    if (range) {
      qs.set('from', range[0].format('YYYY-MM-DD'));
      qs.set('to', range[1].format('YYYY-MM-DD 23:59:59'));
    }
    if (onlyPriced) qs.set('only_priced', 'true');
    qs.set('include_dropped', includeDropped ? 'true' : 'false');
    return qs;
  }, [campaignId, creatorFilter, product, range, onlyPriced, includeDropped]);

  const xlsxUrl = `/api/data/export/compare.xlsx?${exportQuery.toString()}`;
  const detailCsvUrl = useMemo(() => {
    const query = new URLSearchParams(exportQuery);
    query.set('mode', 'detail');
    return `/api/data/export/compare.csv?${query.toString()}`;
  }, [exportQuery]);
  const conciseCsvUrl = useMemo(() => {
    const query = new URLSearchParams(exportQuery);
    query.set('mode', 'concise');
    return `/api/data/export/compare.csv?${query.toString()}`;
  }, [exportQuery]);

  const s = data.data?.summary;

  const columns = [
    {
      title: tf('供应商 / 会话'),
      width: 210,
      fixed: 'left' as const,
      render: (_: unknown, r: CompareRow) => (
        <Space direction="vertical" size={2}>
          <Typography.Text strong ellipsis style={{ maxWidth: 190 }}>
            {r.supplier_wangwang || '-'}
          </Typography.Text>
          <Typography.Text style={{ fontSize: 11, color: 'var(--ink-muted)' }} ellipsis>
            {r.conv_key || '-'}
          </Typography.Text>
        </Space>
      )
    },
    {
      title: tf('所属任务'),
      dataIndex: 'campaign_name',
      width: 150,
      render: (v: string, r: CompareRow) => (v ? <Tag color="geekblue">{v}</Tag> : r.campaign_id ? `#${r.campaign_id}` : '-')
    },
    {
      title: tf('创建人（门户账户）'),
      width: 130,
      render: (_: unknown, r: CompareRow) => (
        r.created_by
          ? portalOperatorName(r.created_by_name, r.created_by)
          : '-'
      )
    },
    { title: tf('页面价'), dataIndex: 'page_price_num', width: 90, render: (v: number) => (v == null ? '-' : fmtMoney(v, 4)) },
    {
      title: tf('商家回复原文'),
      dataIndex: 'raw_text',
      width: 220,
      render: (v: string) => (
        <Typography.Text style={{ fontSize: 12.5 }} ellipsis={{ tooltip: v }}>
          {v || '-'}
        </Typography.Text>
      )
    },
    { title: tf('报价口径'), dataIndex: 'price_basis', width: 116, render: (v: string) => <Tag>{basisLabel(v)}</Tag> },
    {
      title: tf('可比单价'),
      dataIndex: 'unit_price_final',
      width: 104,
      sorter: (a: CompareRow, b: CompareRow) => (a.unit_price_final || 1e9) - (b.unit_price_final || 1e9),
      render: (v: number, r: CompareRow) => (
        <b style={{ color: r.verdict === '高于页面价' ? '#e5534b' : r.verdict === '低于页面价' ? '#18a058' : '#3b6fe0' }}>
          {v == null ? '-' : fmtMoney(v, 4)}
        </b>
      )
    },
    {
      title: tf('差价'),
      dataIndex: 'diff',
      width: 96,
      render: (v: number, r: CompareRow) =>
        v == null ? (
          '-'
        ) : (
              <span style={{ color: v > 0 ? '#e5534b' : v < 0 ? '#18a058' : 'var(--ink-muted)' }}>
            {v > 0 ? '+' : ''}
            {fmtMoney(v, 4)}
            {r.diff_pct != null ? ` (${v > 0 ? '+' : ''}${r.diff_pct}%)` : ''}
          </span>
        )
    },
    {
      title: tf('结论'),
      dataIndex: 'verdict',
      width: 148,
      filters: [
        { text: '已报价', value: '已报价' },
        { text: '低于页面价', value: '低于页面价' },
        { text: '与页面价持平', value: '与页面价持平' },
        { text: '高于页面价', value: '高于页面价' },
        { text: '不做此款', value: '不做此款' },
        { text: '需人工联系', value: '需人工联系' },
        { text: '信息不全', value: '信息不全' },
        { text: '无法比价', value: '无法比价' }
      ],
      onFilter: (v: unknown, r: CompareRow) => r.verdict === v,
      render: (v: string, r: CompareRow) => (
        <Space size={4}>
          <Tooltip
            title={
              r.verdict === '不做此款'
                ? `不做此款：${r.not_doing_reason || '对方表示做不了本品类'}`
                : r.verdict === '需人工联系'
                  ? `需人工联系：${r.handoff_contact || '对方只让找对接人'}`
                  : v
            }
          >
            <Tag color={verdictColor(v)}>{v}</Tag>
          </Tooltip>
          {r.meets_target === false ? <Tag color="red">超标</Tag> : r.meets_target === true ? <Tag color="green">达标</Tag> : null}
        </Space>
      )
    },
    { title: tf('起订量'), dataIndex: 'moq', width: 96, render: (v: string) => v || '-' },
    { title: tf('运费'), dataIndex: 'freight', width: 96, render: (v: string) => v || '-' },
    { title: tf('打样工期'), dataIndex: 'sample_lead_time', width: 100, render: (v: string) => v || '-' },
    { title: tf('大货工期'), dataIndex: 'bulk_lead_time', width: 100, render: (v: string) => v || '-' },
    {
      title: tf('打样费可退'),
      dataIndex: 'sample_fee_refundable',
      width: 126,
      render: (v: string, r: CompareRow) => r.summary_fields?.sample_fee_refundable || v || '-'
    },
    { title: tf('大货不退含样费价'), dataIndex: 'price_incl_sample_fee', width: 130, render: (v: string) => v || '-' },
    { title: tf('次品率'), dataIndex: 'defect_rate', width: 92, render: (v: string) => v || '-' },
    { title: tf('保密协议'), dataIndex: 'nda', width: 96, render: (v: string) => v || '-' },
    {
      title: tf('备注'),
      dataIndex: 'remark',
      width: 160,
      render: (v: string) => (
        <Typography.Text style={{ fontSize: 12 }} ellipsis={{ tooltip: v }}>
          {v || '-'}
        </Typography.Text>
      )
    },
    { title: tf('更新时间'), dataIndex: 'updated_at', width: 150, render: (v: number) => fmtTime(v, false) },
    {
      title: tf('次品条款确认'),
      dataIndex: 'defect_terms_confirmation',
      width: 230,
      render: (v: string, r: CompareRow) => (
        <Space direction="vertical" size={2}>
          {r.defect_terms_risk ? <Tag color="red">风险</Tag> : null}
          <Typography.Text
            style={{ fontSize: 12, color: r.defect_terms_risk ? '#b42318' : undefined }}
            ellipsis={{ tooltip: v || '' }}
          >
            {v || '-'}
          </Typography.Text>
        </Space>
      )
    }
  ];

  const summaryColumns = [
    {
      title: tf('供应商'),
      width: 190,
      fixed: 'left' as const,
      render: (_: unknown, r: CompareRow) => (
        <Typography.Text strong ellipsis style={{ maxWidth: 170 }} title={r.supplier_wangwang || ''}>
          {r.supplier_wangwang || '-'}
        </Typography.Text>
      )
    },
    {
      title: tf('所属任务'),
      dataIndex: 'campaign_name',
      width: 140,
      render: (v: string, r: CompareRow) => (v ? <Tag color="geekblue">{v}</Tag> : r.campaign_id ? `#${r.campaign_id}` : '-')
    },
    {
      title: tf('创建人（门户账户）'),
      width: 130,
      render: (_: unknown, r: CompareRow) => (
        r.created_by
          ? portalOperatorName(r.created_by_name, r.created_by)
          : '-'
      )
    },
    {
      title: tf('可比单价'),
      dataIndex: 'unit_price_final',
      width: 100,
      sorter: (a: CompareRow, b: CompareRow) => (a.unit_price_final || 1e9) - (b.unit_price_final || 1e9),
      render: (v: number) => v == null ? '-' : fmtMoney(v, 4)
    },
    {
      title: tf('结论'),
      dataIndex: 'verdict',
      width: 130,
      render: (v: string) => <Tag color={verdictColor(v)}>{v || '-'}</Tag>
    },
    ...[
      ['起订量', 'moq'],
      ['运费', 'freight'],
      ['打样工期', 'sample_lead_time'],
      ['大货工期', 'bulk_lead_time'],
      ['打样费可退', 'sample_fee_refundable'],
      ['大货不退含样费价', 'price_incl_sample_fee'],
      ['次品率', 'defect_rate'],
      ['保密协议', 'nda']
    ].map(([title, key]) => ({
      title,
      width: ['大货不退含样费价', '打样费可退', '打样工期', '大货工期'].includes(title) ? 130 : 105,
      render: (_: unknown, row: CompareRow) => (
        <Typography.Text style={{ fontSize: 12 }} ellipsis={{ tooltip: String(row.summary_fields?.[key as keyof NonNullable<CompareRow['summary_fields']>] || '') }}>
          {String(row.summary_fields?.[key as keyof NonNullable<CompareRow['summary_fields']>] || '—')}
        </Typography.Text>
      )
    })),
    {
      title: tf('次品条款确认'),
      width: 220,
      render: (_: unknown, row: CompareRow) => {
        const value = row.summary_fields?.defect_terms_confirmation;
        return (
          <Space size={4}>
            {row.defect_terms_risk ? <Tag color="red">风险</Tag> : null}
            <Typography.Text
              style={{ fontSize: 12, color: row.defect_terms_risk ? '#b42318' : undefined }}
              ellipsis={{ tooltip: value || '' }}
            >
              {value || '—'}
            </Typography.Text>
          </Space>
        );
      }
    }
  ];

  return (
    <Space direction="vertical" size={16} style={{ width: '100%' }}>
      <section className="compare-summary-grid" aria-label="比价概览">
        <CompareMetricCard
          media={<CommentOutlined />}
          label={tf('已询价')}
          value={s?.quoted ?? '-'}
          hint={`含需人工联系 ${s?.need_human ?? 0} 家 ｜ 不做此款 ${s?.not_matching ?? 0} 家（不参与比价）｜ 不含名单占位行`}
          tone="blue"
        />
        <CompareMetricCard
          media={<CalculatorOutlined />}
          label={tf('可算出单价')}
          value={s?.priced ?? '-'}
          hint="已生成有效可比单价的分析记录"
          tone="purple"
        />
        <CompareMetricCard
          media={<ArrowDownOutlined />}
          label={tf('最低可比单价')}
          value={s?.min_price != null ? fmtMoney(s.min_price) : '-'}
          hint="当前筛选结果中的最低报价"
          tone="green"
        />
        <CompareMetricCard
          media={<ArrowUpOutlined />}
          label={tf('最高可比单价')}
          value={s?.max_price != null ? fmtMoney(s.max_price) : '-'}
          hint="当前筛选结果中的最高报价"
          tone="red"
        />
        <CompareMetricCard
          media={<CheckCircleOutlined />}
          label={tf('达标条数')}
          value={s?.meets_target ?? 0}
          hint={s?.expected_price != null ? `预期价格 ≤ ${fmtMoney(s.expected_price)}` : '未设置预期价格（可在参数设置里配置）'}
          tone="cyan"
        />
      </section>

      <Card
        title={
          <Space>
            <span>{tf('比价表')}</span>
            <Segmented
              size="small"
              value={viewMode}
              onChange={(value) => setViewMode(value as 'detail' | 'concise')}
              options={[
                { label: tf('详细'), value: 'detail' },
                { label: tf('简洁'), value: 'concise' }
              ]}
            />
          </Space>
        }
        extra={
          <Space wrap>
            <Select
              allowClear
              showSearch
              placeholder={tf('全部创建人')}
              style={{ width: 190 }}
              value={creatorFilter}
              optionFilterProp="label"
              onChange={(value?: string) => setCreatorFilter(value)}
              options={creatorOptions}
            />
            <Select
              allowClear
              showSearch
              placeholder={tf('按任务筛选')}
              style={{ width: 200 }}
              value={campaignId}
              onChange={setCampaignId}
              filterOption={(input, option) => {
                const campaign = visibleCampaigns.find((item) => item.id === option?.value);
                return campaignMatchesSearch(campaign, input);
              }}
              options={visibleCampaigns.map((c) => ({
                value: c.id,
                label: `${taskShortCode(c)} ${c.name}`
              }))}
            />
            <Input.Search placeholder={tf('商品 / 供应商关键词')} allowClear style={{ width: 210 }} onSearch={setProduct} />
            <DatePicker.RangePicker value={range} onChange={(v) => setRange(v as [Dayjs, Dayjs] | null)} />
            <Tooltip title="只显示能算出可比单价的记录">
              <Space size={6}>
                <span style={{ fontSize: 12, color: 'var(--ink-soft)' }}>{tf('仅有价')}</span>
                <Switch size="small" checked={onlyPriced} onChange={setOnlyPriced} />
              </Space>
            </Tooltip>
            <Tooltip title="显示真实商家明确『不做此款』的记录（含补分析结果）；黑名单/名单占位行不会显示。导出 CSV 时默认隐藏这些行。">
              <Space size={6}>
                <span style={{ fontSize: 12, color: 'var(--ink-soft)' }}>{tf('显示不做此款')}</span>
                <Switch size="small" checked={includeDropped} onChange={setIncludeDropped} />
              </Space>
            </Tooltip>
            <Button icon={<ReloadOutlined />} onClick={() => void qc.invalidateQueries({ queryKey: ['compare'] })}>
              {tf('刷新')}
            </Button>
            <Tooltip title="Excel 文件包含「详细」「简洁」两个工作表；CSV 可按当前模式单独导出">
              <Dropdown
                menu={{
                  items: [
                    {
                      key: 'xlsx',
                      label: <a href={xlsxUrl}>Excel · 详细 + 简洁两个工作表</a>
                    },
                    { type: 'divider' },
                    {
                      key: 'csv-detail',
                      label: <a href={detailCsvUrl}>CSV · 详细</a>
                    },
                    {
                      key: 'csv-concise',
                      label: <a href={conciseCsvUrl}>CSV · 简洁</a>
                    }
                  ]
                }}
                trigger={['click']}
              >
                <Button type="primary" icon={<DownloadOutlined />}>
                  {tf('导出')}
                </Button>
              </Dropdown>
            </Tooltip>
          </Space>
        }
        styles={{ body: { padding: 12 } }}
      >
        <Typography.Text type="secondary" style={{ display: 'block', marginBottom: 8, fontSize: 12 }}>
          比价表只显示已产生回复/报价分析的商家；客户台账显示全部已联系客户。黑名单占位行不会出现在这里。
        </Typography.Text>
        <Table
          rowKey="id"
          size="middle"
          loading={data.isLoading}
          dataSource={data.data?.items || []}
          columns={viewMode === 'detail' ? columns : summaryColumns}
          scroll={{ x: viewMode === 'detail' ? 2460 : 1540, y: 560 }}
          tableLayout="fixed"
          pagination={{
            current: page,
            pageSize,
            total: data.data?.summary?.total || 0,
            pageSizeOptions: [10, 20, 50, 100],
            showSizeChanger: true,
            showTotal: (total, rangeValue) => `第 ${rangeValue[0]}-${rangeValue[1]} 条 / 共 ${total} 条`,
            onChange: (nextPage, nextPageSize) => {
              if (nextPageSize !== pageSize) {
                setPageSize(nextPageSize);
                setPage(1);
              } else {
                setPage(nextPage);
              }
            }
          }}
        />
      </Card>
    </Space>
  );
}
