import { useMemo, useState } from 'react';
import {
  Alert, Button, Card, Col, Descriptions, Empty, Form, Input, InputNumber,
  Modal, Popconfirm, Radio, Row, Select, Space, Table, Tabs, Tag, Typography, message,
} from 'antd';
import {
  BookOutlined, CloudUploadOutlined, EditOutlined, ExperimentOutlined,
  HistoryOutlined, PlusOutlined, SafetyCertificateOutlined, SearchOutlined, StopOutlined,
} from '@ant-design/icons';
import { useQuery, useQueryClient } from '@tanstack/react-query';

import StatCard from '../components/StatCard';
import { useAuth } from '../auth/AuthContext';
import { detailOf, get, post, put } from '../api/client';
import { fmtTime } from '../utils/format';
import { useFixedText } from '../i18n/fixedText';

interface KbRule {
  id: string;
  kind: 'faq' | 'redline';
  intent?: string;
  match_any?: string[];
  action: string;
  risk_level?: string;
  required_slots?: string[];
  template?: string;
  reason?: string;
  max_auto_replies?: number;
  on_missing?: string;
  on_repeat?: string;
  exact_template_only?: boolean;
  enabled?: boolean;
  archived?: boolean;
  priority?: number;
  sort_order?: number;
  hit_count?: number;
  updated_at?: string;
  updated_by?: string;
}

interface SectionItem {
  section: string;
  item_key: string;
  value: unknown;
  sort_order: number;
  updated_at?: string;
  updated_by?: string;
}

interface PublishRequest {
  id: string;
  safe_scope: 'job' | 'flow';
  status: string;
  source_revision: number;
  requested_by: string;
  note: string;
  error?: string;
  created_at: string;
  applied_at?: string;
}

interface VersionItem {
  id: number;
  revision_no: number;
  version: string;
  source_revision?: number;
  created_by: string;
  note: string;
  created_at: string;
}

interface RecentHit {
  epoch: number;
  shop: string;
  inbound: string;
  action: string;
  risk: string;
  rule_id: string;
  kb_version?: string;
  sop_version?: string;
  reply: string;
}

interface KnowledgeData {
  version: string;
  draft?: Record<string, unknown>;
  rules: KbRule[];
  sections: SectionItem[];
  principles: string[];
  parsing_rules: string[];
  field_mappings: Record<string, unknown>;
  guards: Record<string, unknown>;
  state: {
    draft_revision: number;
    active_revision_id?: number;
    active_version?: string;
    last_published_draft_revision?: number;
    has_unpublished_changes: boolean;
    active_published_at?: string;
  };
  pending: PublishRequest[];
  versions: VersionItem[];
  stats: { faq_rules: number; redlines: number; principles: number; hits: number };
  recent_hits: RecentHit[];
  safe_window: {
    job_safe: boolean;
    flow_safe: boolean;
    flow_running: boolean;
    queue: { current?: { id?: string; type?: string } | null; depth?: number };
  };
  publisher: { worker_running: boolean; last_error?: string };
  file: string;
}

interface RuleForm {
  id: string;
  kind: 'faq' | 'redline';
  intent?: string;
  match_any: string[];
  action: string;
  risk_level: 'low' | 'medium' | 'high';
  required_slots?: string[];
  template?: string;
  reason?: string;
  max_auto_replies?: number | null;
  on_missing?: string;
  on_repeat?: string;
  exact_template_only?: boolean;
  priority?: number;
  sort_order?: number;
}

interface PreviewResult {
  ruleId?: string;
  action: string;
  replyText?: string;
  riskLevel?: string;
  reason?: string;
  kbVersion?: string;
}

const actionCN: Record<string, string> = {
  auto_reply: '固定模板回复',
  human: '转人工',
  block: '硬拦截',
  ignore: '忽略',
  drop: '放弃客户',
  no_match: '未命中',
};

const sectionCN: Record<string, string> = {
  principle: '业务原则',
  parsing_rule: '报价解析规则',
  field_mapping: '字段映射',
  guard: '对话护栏',
  sop_required_field: 'SOP 必采字段',
  sop_judgment_rule: 'SOP 判断规则',
  sop_exception: 'SOP 异常场景',
  sop_evidence_rule: 'SOP 证据要求',
};

const riskColor = (risk?: string) =>
  risk === 'high' ? 'red' : risk === 'medium' ? 'orange' : 'green';

const prettyValue = (value: unknown) =>
  typeof value === 'string' ? value : JSON.stringify(value, null, 2);

export default function KnowledgeBase() {
  const { can } = useAuth();
  const tf = useFixedText();
  const qc = useQueryClient();
  const [ruleForm] = Form.useForm<RuleForm>();
  const [previewForm] = Form.useForm();
  const [sectionForm] = Form.useForm();
  const [keyword, setKeyword] = useState('');
  const [ruleKind, setRuleKind] = useState<'faq' | 'redline'>('faq');
  const [ruleOpen, setRuleOpen] = useState(false);
  const [editing, setEditing] = useState<KbRule | null>(null);
  const [previewOpen, setPreviewOpen] = useState(false);
  const [previewResult, setPreviewResult] = useState<PreviewResult | null>(null);
  const [publishOpen, setPublishOpen] = useState(false);
  const [publishScope, setPublishScope] = useState<'job' | 'flow'>('job');
  const [publishNote, setPublishNote] = useState('');
  const [rollbackRevision, setRollbackRevision] = useState<VersionItem | null>(null);
  const [sectionEditing, setSectionEditing] = useState<SectionItem | null>(null);

  const q = useQuery({
    queryKey: ['inquiry-knowledge'],
    queryFn: () => get<KnowledgeData>('/api/knowledge', { include_archived: true }),
    refetchInterval: 4000,
  });
  const data = q.data;

  const refresh = () => {
    void qc.invalidateQueries({ queryKey: ['inquiry-knowledge'] });
  };

  const rules = useMemo(() => {
    const k = keyword.trim().toLowerCase();
    return (data?.rules || []).filter((rule) => {
      if (rule.kind !== ruleKind) return false;
      if (!k) return true;
      return [
        rule.id, rule.intent, rule.action, rule.template || '', rule.reason || '',
        ...(rule.match_any || []),
      ].join(' ').toLowerCase().includes(k);
    });
  }, [data?.rules, keyword, ruleKind]);

  const sections = useMemo(() => {
    const out: Record<string, SectionItem[]> = {};
    for (const item of data?.sections || []) {
      out[item.section] = [...(out[item.section] || []), item];
    }
    return out;
  }, [data?.sections]);

  const openCreate = (kind: 'faq' | 'redline') => {
    setEditing(null);
    setRuleKind(kind);
    ruleForm.resetFields();
    ruleForm.setFieldsValue({
      kind,
      match_any: [],
      required_slots: [],
      action: kind === 'redline' ? 'human' : 'auto_reply',
      risk_level: kind === 'redline' ? 'high' : 'low',
      priority: 100,
      sort_order: 100,
      exact_template_only: false,
    });
    setRuleOpen(true);
  };

  const openEdit = (rule: KbRule) => {
    setEditing(rule);
    setRuleKind(rule.kind);
    ruleForm.setFieldsValue({
      ...rule,
      match_any: rule.match_any || [],
      required_slots: rule.required_slots || [],
      risk_level: (rule.risk_level || 'low') as RuleForm['risk_level'],
      priority: rule.priority ?? 100,
      sort_order: rule.sort_order ?? 100,
    });
    setRuleOpen(true);
  };

  const submitRule = async (values: RuleForm) => {
    try {
      const payload = {
        ...values,
        match_any: values.match_any || [],
        required_slots: values.required_slots || [],
        template: values.template || '',
        reason: values.reason || '',
        priority: values.priority ?? 100,
        sort_order: values.sort_order ?? 100,
        expected_revision: data?.state.draft_revision,
      };
      if (editing) {
        await put(`/api/knowledge/rules/${encodeURIComponent(editing.id)}`, payload);
        message.success('草稿已更新；运行中的任务不受影响');
      } else {
        await post('/api/knowledge/rules', payload);
        message.success('规则已加入草稿');
      }
      setRuleOpen(false);
      refresh();
    } catch (err) {
      message.error(detailOf(err));
    }
  };

  const archive = async (rule: KbRule) => {
    try {
      await post(`/api/knowledge/rules/${encodeURIComponent(rule.id)}/archive`, {
        reason: '页面归档',
        expected_revision: data?.state.draft_revision,
      });
      message.success('已归档；发布后不再参与运行');
      refresh();
    } catch (err) {
      message.error(detailOf(err));
    }
  };

  const restore = async (rule: KbRule) => {
    try {
      await post(`/api/knowledge/rules/${encodeURIComponent(rule.id)}/restore`, {
        reason: '页面恢复',
        expected_revision: data?.state.draft_revision,
      });
      message.success('已恢复到草稿');
      refresh();
    } catch (err) {
      message.error(detailOf(err));
    }
  };

  const openPreview = (rule?: KbRule) => {
    setPreviewResult(null);
    previewForm.resetFields();
    previewForm.setFieldsValue({
      text: rule?.match_any?.[0] || '',
      quantity: '',
      size: '',
      packaging: '',
      material: '',
      process: '',
      product: '',
      repeat_count: 0,
    });
    setPreviewOpen(true);
  };

  const runPreview = async (values: Record<string, unknown>) => {
    try {
      const slots = {
        quantity: String(values.quantity || ''),
        size: String(values.size || ''),
        packaging: String(values.packaging || ''),
        material: String(values.material || ''),
        process: String(values.process || ''),
        product: String(values.product || ''),
      };
      const result = await post<PreviewResult>('/api/knowledge/preview', {
        text: String(values.text || ''),
        slots,
        repeat_count: Number(values.repeat_count || 0),
      });
      setPreviewResult(result);
    } catch (err) {
      message.error(detailOf(err));
    }
  };

  const openPublish = (revision?: VersionItem) => {
    setRollbackRevision(revision || null);
    setPublishScope('job');
    setPublishNote(revision ? `回滚到 ${revision.version}` : '');
    setPublishOpen(true);
  };

  const submitPublish = async () => {
    try {
      if (rollbackRevision) {
        await post(`/api/knowledge/versions/${rollbackRevision.id}/rollback`, {
          safe_scope: publishScope,
          note: publishNote,
        });
        message.success('回滚申请已提交，将在安全点自动生效');
      } else {
        await post('/api/knowledge/publish', {
          safe_scope: publishScope,
          note: publishNote,
        });
        message.success('发布申请已提交；队列到达安全点后自动生效');
      }
      setPublishOpen(false);
      refresh();
    } catch (err) {
      message.error(detailOf(err));
    }
  };

  const cancelPublish = async (request: PublishRequest) => {
    try {
      await post(`/api/knowledge/publish-requests/${request.id}/cancel`, {
        reason: '页面取消',
      });
      message.success('待发布申请已取消');
      refresh();
    } catch (err) {
      message.error(detailOf(err));
    }
  };

  const saveSection = async (values: { value: string; sort_order?: number }) => {
    if (!sectionEditing) return;
    let value: unknown = values.value;
    const original = sectionEditing.value;
    if (typeof original !== 'string') {
      try {
        value = JSON.parse(values.value);
      } catch {
        message.error('当前内容需要是合法 JSON');
        return;
      }
    }
    try {
      await put(
        `/api/knowledge/sections/${sectionEditing.section}/${encodeURIComponent(sectionEditing.item_key)}`,
        {
          value,
          sort_order: values.sort_order ?? sectionEditing.sort_order,
          expected_revision: data?.state.draft_revision,
        },
      );
      message.success('说明项已写入草稿');
      setSectionEditing(null);
      refresh();
    } catch (err) {
      message.error(detailOf(err));
    }
  };

  const openSection = (item: SectionItem) => {
    setSectionEditing(item);
    sectionForm.setFieldsValue({
      value: prettyValue(item.value),
      sort_order: item.sort_order,
    });
  };

  const ruleColumns = [
    {
      title: '规则',
      width: 190,
      render: (_: unknown, r: KbRule) => (
        <Space direction="vertical" size={1}>
          <Space size={4}>
            <Typography.Text strong>{r.id}</Typography.Text>
            {r.archived ? <Tag>已归档</Tag> : null}
          </Space>
          <Typography.Text type="secondary" style={{ fontSize: 11 }}>
            {r.intent || '-'} · 优先级 {r.priority ?? 100}
          </Typography.Text>
        </Space>
      ),
    },
    {
      title: '触发内容',
      render: (_: unknown, r: KbRule) => (
        <Space size={[4, 4]} wrap>
          {(r.match_any || []).map((x) => <Tag key={x}>{x}</Tag>)}
        </Space>
      ),
    },
    {
      title: '动作',
      width: 120,
      render: (_: unknown, r: KbRule) => (
        <Tag color={r.action === 'auto_reply' ? 'blue' : 'orange'}>
          {actionCN[r.action] || r.action}
        </Tag>
      ),
    },
    {
      title: '风险',
      width: 80,
      render: (_: unknown, r: KbRule) => (
        <Tag color={riskColor(r.risk_level)}>{r.risk_level || '-'}</Tag>
      ),
    },
    {
      title: '固定回答 / 处理',
      render: (_: unknown, r: KbRule) => (
        <Typography.Text style={{ fontSize: 12 }}>
          {r.template || r.reason || '-'}
          {r.required_slots?.length ? (
            <Typography.Text type="secondary" style={{ display: 'block', fontSize: 11 }}>
              必需参数：{r.required_slots.join('、')}
            </Typography.Text>
          ) : null}
        </Typography.Text>
      ),
    },
    {
      title: '命中',
      width: 70,
      render: (_: unknown, r: KbRule) => r.hit_count || 0,
    },
    {
      title: '操作',
      width: 210,
      render: (_: unknown, r: KbRule) => (
        <Space wrap>
          <Button size="small" icon={<EditOutlined />} disabled={!can('ais:knowledge:update')} onClick={() => openEdit(r)}>编辑</Button>
          <Button size="small" icon={<ExperimentOutlined />} disabled={!can('ais:knowledge:publish')} onClick={() => openPreview(r)}>试跑</Button>
          {r.archived ? (
            <Button size="small" disabled={!can('ais:knowledge:publish')} onClick={() => restore(r)}>恢复</Button>
          ) : (
            <Popconfirm title="归档后需发布才影响运行，确认归档？" onConfirm={() => archive(r)}>
              <Button size="small" danger disabled={!can('ais:knowledge:delete')}>归档</Button>
            </Popconfirm>
          )}
        </Space>
      ),
    },
  ];

  const versionColumns = [
    { title: '版本', dataIndex: 'version', width: 180 },
    {
      title: '来源草稿',
      dataIndex: 'source_revision',
      width: 100,
      render: (v: number) => `r${v}`,
    },
    { title: '发布人', dataIndex: 'created_by', width: 120 },
    { title: '说明', dataIndex: 'note', ellipsis: true },
    {
      title: '发布时间',
      dataIndex: 'created_at',
      width: 180,
      render: (v: string) => fmtTime(v),
    },
    {
      title: '操作',
      width: 120,
      render: (_: unknown, r: VersionItem) => (
        <Button size="small" icon={<HistoryOutlined />} disabled={!can('ais:knowledge:publish')} onClick={() => openPublish(r)}>
          回滚
        </Button>
      ),
    },
  ];

  const hitColumns = [
    { title: '时间', dataIndex: 'epoch', width: 155, render: (v: number) => fmtTime(v) },
    { title: '商家', dataIndex: 'shop', width: 150 },
    { title: '客户原话', dataIndex: 'inbound', ellipsis: true },
    { title: '规则', dataIndex: 'rule_id', width: 160 },
    {
      title: '动作',
      dataIndex: 'action',
      width: 100,
      render: (v: string) => <Tag>{actionCN[v] || v || '-'}</Tag>,
    },
    { title: '知识版本', dataIndex: 'kb_version', width: 150 },
    { title: 'SOP 版本', dataIndex: 'sop_version', width: 150 },
  ];

  const sectionTable = (section: string) => {
    const rows = sections[section] || [];
    return (
      <Table
        rowKey="item_key"
        size="small"
        dataSource={rows}
        pagination={false}
        columns={[
          { title: '键', dataIndex: 'item_key', width: 220 },
          {
            title: '内容',
            render: (_: unknown, r: SectionItem) => (
              <Typography.Text style={{ whiteSpace: 'pre-wrap' }}>
                {prettyValue(r.value)}
              </Typography.Text>
            ),
          },
          {
            title: '操作',
            width: 88,
            render: (_: unknown, r: SectionItem) => (
              <Button size="small" icon={<EditOutlined />} disabled={!can('ais:knowledge:update')} onClick={() => openSection(r)}>
                编辑
              </Button>
            ),
          },
        ]}
      />
    );
  };

  return (
    <Space direction="vertical" size={16} style={{ width: '100%' }}>
      <Card
        loading={q.isLoading}
        title={<Space><BookOutlined /><span>{tf('1688 询价业务知识库')}</span></Space>}
        extra={
          data ? (
            <Space wrap>
              <Tag color="blue">生效 {data.state.active_version || data.version || '迁移初始版'}</Tag>
              <Tag color={data.state.has_unpublished_changes ? 'orange' : 'green'}>
                草稿 r{data.state.draft_revision}
                {data.state.has_unpublished_changes ? ' · 未发布' : ' · 已发布'}
              </Tag>
              <Button
                type="primary"
                icon={<CloudUploadOutlined />}
                disabled={!data.state.has_unpublished_changes || !can('ais:knowledge:publish')}
                onClick={() => openPublish()}
              >
                {tf('安全发布')}
              </Button>
            </Space>
          ) : null
        }
      >
        <Row gutter={[14, 14]} style={{ marginBottom: 16 }}>
          <Col xs={12} md={6}>
            <StatCard icon={<BookOutlined />} label={tf('固定规则')} value={data?.stats.faq_rules || 0} color="#3b6fe0" hint={tf('PostgreSQL 草稿')} />
          </Col>
          <Col xs={12} md={6}>
            <StatCard icon={<SafetyCertificateOutlined />} label={tf('风险红线')} value={data?.stats.redlines || 0} color="#e5534b" hint={tf('优先于固定规则')} />
          </Col>
          <Col xs={12} md={6}>
            <StatCard icon={<span>✓</span>} label={tf('知识库命中')} value={data?.stats.hits || 0} color="#18a058" hint={tf('最近 500 条留痕')} />
          </Col>
          <Col xs={12} md={6}>
            <StatCard
              icon={<CloudUploadOutlined />}
              label={tf('待发布')}
              value={data?.pending.length || 0}
              color={data?.pending.length ? '#e98615' : '#7a5af8'}
              hint={data?.pending.length ? '等待安全点' : tf('没有待发布版本')}
            />
          </Col>
        </Row>

        {data?.pending.length ? (
          <Alert
            type="warning"
            showIcon
            style={{ marginBottom: 14 }}
            message={`有 ${data.pending.length} 个发布申请等待安全点`}
            description={
              <Space direction="vertical" size={6}>
                {data.pending.map((request) => (
                  <Space key={request.id} wrap>
                    <Tag color={request.safe_scope === 'job' ? 'blue' : 'purple'}>
                      {request.safe_scope === 'job' ? '作业安全点' : '整个流程安全点'}
                    </Tag>
                    <Typography.Text>
                      草稿 r{request.source_revision} · {request.requested_by || '-'} ·
                      创建于 {fmtTime(request.created_at)}
                    </Typography.Text>
                    <Button size="small" icon={<StopOutlined />} disabled={!can('ais:knowledge:publish')} onClick={() => cancelPublish(request)}>
                      取消
                    </Button>
                  </Space>
                ))}
              </Space>
            }
          />
        ) : null}

        {data?.publisher.last_error ? (
          <Alert type="error" showIcon message={`安全发布协调器：${data.publisher.last_error}`} />
        ) : null}

        <Descriptions size="small" column={3} style={{ marginTop: 12 }}>
          <Descriptions.Item label="当前作业">
            {data?.safe_window.queue.current
              ? `${data.safe_window.queue.current.type || ''} ${data.safe_window.queue.current.id || ''}`
              : '空闲'}
          </Descriptions.Item>
          <Descriptions.Item label="作业安全点">
            <Tag color={data?.safe_window.job_safe ? 'green' : 'orange'}>
              {data?.safe_window.job_safe ? '可立即发布' : '等待当前作业结束'}
            </Tag>
          </Descriptions.Item>
          <Descriptions.Item label="流程安全点">
            <Tag color={data?.safe_window.flow_safe ? 'green' : 'red'}>
              {data?.safe_window.flow_safe ? '没有运行中的全自动流程' : '等待流程结束'}
            </Tag>
          </Descriptions.Item>
        </Descriptions>
      </Card>

      <Card>
        <Tabs
          items={[
            {
              key: 'templates',
              label: `${tf('固定模板')} ${data?.stats.faq_rules || 0}`,
              children: (
                <Space direction="vertical" size={12} style={{ width: '100%' }}>
                  <Space wrap>
                    <Radio.Group value={ruleKind} onChange={(e) => setRuleKind(e.target.value)}>
                      <Radio.Button value="faq">{tf('固定模板')}</Radio.Button>
                      <Radio.Button value="redline">{tf('风险红线')}</Radio.Button>
                    </Radio.Group>
                    <Input
                      allowClear
                      prefix={<SearchOutlined />}
                      placeholder={tf('搜索 ID、触发词、动作或回答')}
                      value={keyword}
                      onChange={(e) => setKeyword(e.target.value)}
                      style={{ width: 360 }}
                    />
                    <Button type="primary" icon={<PlusOutlined />} disabled={!can('ais:knowledge:create')} onClick={() => openCreate(ruleKind)}>
                      {ruleKind === 'faq' ? tf('新增固定模板') : '新增红线'}
                    </Button>
                  </Space>
                  <Alert
                    type="info"
                    showIcon
                    message={tf('编辑只写入 PostgreSQL 草稿')}
                    description={tf('运行中任务继续使用当前生效版本；点击“安全发布”并到达所选安全点后，下一条消息才使用新版本。归档同样需要发布才影响运行。')}
                  />
                  <Table
                    rowKey="id"
                    size="small"
                    dataSource={rules}
                    columns={ruleColumns}
                    pagination={false}
                    scroll={{ x: 1220 }}
                    expandable={{
                      expandedRowRender: (r) => (
                        <Descriptions size="small" column={2}>
                          <Descriptions.Item label="重复处理">{r.on_repeat || '按最大次数转人工'}</Descriptions.Item>
                          <Descriptions.Item label="缺失槽位">{r.on_missing || '转人工'}</Descriptions.Item>
                          <Descriptions.Item label="精确模板">{r.exact_template_only ? '是，禁止改写' : '否'}</Descriptions.Item>
                          <Descriptions.Item label="更新时间">{r.updated_at || '-'}</Descriptions.Item>
                          <Descriptions.Item label="更新人">{r.updated_by || '-'}</Descriptions.Item>
                        </Descriptions>
                      ),
                    }}
                  />
                </Space>
              ),
            },
            {
              key: 'parsing',
              label: tf('解析与护栏'),
              children: (
                <Space direction="vertical" size={16} style={{ width: '100%' }}>
                  <Card size="small" title={sectionCN.principle}>{sectionTable('principle')}</Card>
                  <Card size="small" title={sectionCN.parsing_rule}>{sectionTable('parsing_rule')}</Card>
                  <Card size="small" title={sectionCN.field_mapping}>{sectionTable('field_mapping')}</Card>
                  <Card size="small" title={sectionCN.guard}>{sectionTable('guard')}</Card>
                </Space>
              ),
            },
            {
              key: 'sop',
              label: 'AI 报价 SOP',
              children: (
                <Space direction="vertical" size={16} style={{ width: '100%' }}>
                  <Alert
                    type="info"
                    showIcon
                    message="此页修改的是 AI 实际读取的 SOP 草稿"
                    description="发布后生成 sop-requirements.json 新快照；正在处理的单条消息仍使用开始时的版本。"
                  />
                  <Card size="small" title={sectionCN.sop_required_field}>{sectionTable('sop_required_field')}</Card>
                  <Card size="small" title={sectionCN.sop_judgment_rule}>{sectionTable('sop_judgment_rule')}</Card>
                  <Card size="small" title={sectionCN.sop_exception}>{sectionTable('sop_exception')}</Card>
                  <Card size="small" title={sectionCN.sop_evidence_rule}>{sectionTable('sop_evidence_rule')}</Card>
                </Space>
              ),
            },
            {
              key: 'versions',
              label: `${tf('发布版本')} ${data?.versions.length || 0}`,
              children: (
                <Table
                  rowKey="id"
                  size="small"
                  dataSource={data?.versions || []}
                  columns={versionColumns}
                  pagination={false}
                  locale={{ emptyText: '完成首次发布后会在这里生成不可变版本' }}
                />
              ),
            },
            {
              key: 'hits',
              label: `${tf('最近命中')} ${data?.recent_hits.length || 0}`,
              children: (
                <Table
                  rowKey={(r) => `${r.epoch}-${r.rule_id}`}
                  size="small"
                  dataSource={data?.recent_hits || []}
                  columns={hitColumns}
                  pagination={false}
                  scroll={{ x: 900 }}
                  locale={{ emptyText: '暂无知识库命中' }}
                />
              ),
            },
          ]}
        />
      </Card>

      <Modal
        open={ruleOpen}
        title={editing ? `编辑规则 · ${editing.id}` : `新增${ruleKind === 'faq' ? '固定模板' : '风险红线'}`}
        onCancel={() => setRuleOpen(false)}
        onOk={() => ruleForm.submit()}
        okText="写入草稿"
        width={760}
        destroyOnClose
      >
        <Form form={ruleForm} layout="vertical" onFinish={submitRule} requiredMark={false}>
          <Row gutter={12}>
            <Col span={8}>
              <Form.Item name="id" label="规则 ID" rules={[{ required: true, message: '请输入规则 ID' }]}>
                <Input disabled={!!editing} placeholder="例如 FAQ_DELIVERY" />
              </Form.Item>
            </Col>
            <Col span={8}>
              <Form.Item name="kind" label="类型" rules={[{ required: true }]}>
                <Select disabled options={[
                  { value: 'faq', label: '固定模板' },
                  { value: 'redline', label: '风险红线' },
                ]} />
              </Form.Item>
            </Col>
            <Col span={8}>
              <Form.Item name="intent" label="意图">
                <Input placeholder="例如 ask_freight" />
              </Form.Item>
            </Col>
          </Row>
          <Form.Item name="match_any" label="触发词" rules={[{ required: true, message: '至少一个触发词' }]}>
            <Select mode="tags" tokenSeparators={[',', '，']} placeholder="输入后回车" />
          </Form.Item>
          <Row gutter={12}>
            <Col span={8}>
              <Form.Item name="action" label="动作" rules={[{ required: true }]}>
                <Select options={
                  ruleForm.getFieldValue('kind') === 'redline'
                    ? [
                        { value: 'human', label: '转人工' },
                        { value: 'block', label: '硬拦截' },
                      ]
                    : [
                        { value: 'auto_reply', label: '固定模板回复' },
                        { value: 'human', label: '转人工' },
                        { value: 'block', label: '硬拦截' },
                        { value: 'ignore', label: '忽略' },
                        { value: 'drop', label: '放弃客户' },
                      ]
                } />
              </Form.Item>
            </Col>
            <Col span={8}>
              <Form.Item name="risk_level" label="风险等级">
                <Select options={[
                  { value: 'low', label: '低' },
                  { value: 'medium', label: '中' },
                  { value: 'high', label: '高' },
                ]} />
              </Form.Item>
            </Col>
            <Col span={8}>
              <Form.Item name="priority" label="优先级">
                <InputNumber min={0} max={10000} style={{ width: '100%' }} />
              </Form.Item>
            </Col>
          </Row>
          <Form.Item name="required_slots" label="模板必需参数">
            <Select mode="tags" tokenSeparators={[',', '，']} placeholder="quantity / size / packaging..." />
          </Form.Item>
          <Form.Item name="template" label="固定回答模板">
            <Input.TextArea
              rows={4}
              placeholder="我们这次采购数量是{quantity}，麻烦按这个数量报单价、起订量、运费和工期。"
            />
          </Form.Item>
          <Form.Item name="reason" label="转人工 / 忽略 / 拦截原因">
            <Input.TextArea rows={2} />
          </Form.Item>
          <Row gutter={12}>
            <Col span={8}>
              <Form.Item name="max_auto_replies" label="最多自动回复次数">
                <InputNumber min={0} max={20} style={{ width: '100%' }} />
              </Form.Item>
            </Col>
            <Col span={8}>
              <Form.Item name="on_missing" label="缺槽时">
                <Select allowClear options={[
                  { value: 'human', label: '转人工' },
                  { value: 'block', label: '拦截' },
                ]} />
              </Form.Item>
            </Col>
            <Col span={8}>
              <Form.Item name="on_repeat" label="超次数时">
                <Select allowClear options={[
                  { value: 'human', label: '转人工' },
                  { value: 'block', label: '拦截' },
                ]} />
              </Form.Item>
            </Col>
          </Row>
        </Form>
      </Modal>

      <Modal
        open={previewOpen}
        title="草稿试运行（不发送、不记命中）"
        onCancel={() => setPreviewOpen(false)}
        footer={null}
        width={720}
        destroyOnClose
      >
        <Form form={previewForm} layout="vertical" onFinish={runPreview} requiredMark={false}>
          <Form.Item name="text" label="商家原话" rules={[{ required: true, message: '请输入要测试的话' }]}>
            <Input.TextArea rows={3} />
          </Form.Item>
          <Row gutter={12}>
            <Col span={8}><Form.Item name="quantity" label="数量"><Input /></Form.Item></Col>
            <Col span={8}><Form.Item name="size" label="尺寸"><Input /></Form.Item></Col>
            <Col span={8}><Form.Item name="packaging" label="包装"><Input /></Form.Item></Col>
            <Col span={8}><Form.Item name="material" label="材质"><Input /></Form.Item></Col>
            <Col span={8}><Form.Item name="process" label="工艺"><Input /></Form.Item></Col>
            <Col span={8}><Form.Item name="product" label="产品"><Input /></Form.Item></Col>
          </Row>
          <Form.Item name="repeat_count" label="已自动回复次数">
            <InputNumber min={0} max={20} />
          </Form.Item>
          <Button type="primary" htmlType="submit" icon={<ExperimentOutlined />}>
            试运行当前草稿
          </Button>
        </Form>
        {previewResult ? (
          <Alert
            style={{ marginTop: 16 }}
            type={previewResult.action === 'block' || previewResult.riskLevel === 'high' ? 'warning' : 'success'}
            showIcon
            message={
              <Space wrap>
                <Tag>{actionCN[previewResult.action] || previewResult.action}</Tag>
                <Tag>{previewResult.ruleId || '未命中'}</Tag>
                <Tag>版本 {previewResult.kbVersion || '-'}</Tag>
              </Space>
            }
            description={
              <Space direction="vertical">
                <Typography.Text>{previewResult.replyText || previewResult.reason || '-'}</Typography.Text>
                {previewResult.reason && previewResult.replyText ? (
                  <Typography.Text type="secondary">{previewResult.reason}</Typography.Text>
                ) : null}
              </Space>
            }
          />
        ) : null}
      </Modal>

      <Modal
        open={publishOpen}
        title={rollbackRevision ? `回滚到 ${rollbackRevision.version}` : '安全发布知识库'}
        onCancel={() => setPublishOpen(false)}
        onOk={submitPublish}
        okText="提交发布"
        destroyOnClose
      >
        <Alert
          type="info"
          showIcon
          message="申请会先保存，不会立即打断正在执行的任务"
          description="协调器取得队列安全点后才原子替换运行时快照；下一条消息使用新版本。"
          style={{ marginBottom: 16 }}
        />
        <Form layout="vertical">
          <Form.Item label="安全点">
            <Radio.Group value={publishScope} onChange={(e) => setPublishScope(e.target.value)}>
              <Space direction="vertical">
                <Radio value="job">
                  作业安全点：当前浏览器作业结束后发布
                </Radio>
                <Radio value="flow">
                  整个流程安全点：所有全自动流程结束后才发布
                </Radio>
              </Space>
            </Radio.Group>
          </Form.Item>
          <Form.Item label="发布说明">
            <Input.TextArea
              rows={3}
              value={publishNote}
              onChange={(e) => setPublishNote(e.target.value)}
            />
          </Form.Item>
        </Form>
      </Modal>

      <Modal
        open={!!sectionEditing}
        title={sectionEditing ? `编辑 ${sectionCN[sectionEditing.section] || sectionEditing.section} · ${sectionEditing.item_key}` : ''}
        onCancel={() => setSectionEditing(null)}
        onOk={() => sectionForm.submit()}
        okText="写入草稿"
        width={680}
        destroyOnClose
      >
        <Form form={sectionForm} layout="vertical" onFinish={saveSection}>
          <Form.Item name="value" label="内容" rules={[{ required: true, message: '请输入内容' }]}>
            <Input.TextArea rows={10} />
          </Form.Item>
          <Form.Item name="sort_order" label="排序">
            <InputNumber min={0} max={10000} />
          </Form.Item>
        </Form>
      </Modal>
    </Space>
  );
}
