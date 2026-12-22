import { useEffect, useMemo, useRef, useState } from 'react';
import {
  Alert,
  Button,
  Card,
  Col,
  DatePicker,
  Form,
  Input,
  InputNumber,
  Modal,
  Pagination,
  Popconfirm,
  Row,
  Select,
  Space,
  Table,
  Tag,
  Typography,
  message
} from 'antd';
import {
  CopyOutlined,
  DeleteOutlined,
  EditOutlined,
  PlusOutlined,
  SearchOutlined,
} from '@ant-design/icons';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { type Dayjs } from 'dayjs';

import { del, detailOf, get, post, put } from '../api/client';
import type { PricingTemplate } from '../api/types';
import { useAuth } from '../auth/AuthContext';
import { useNotifications } from '../notifications/NotificationContext';
import TableHorizontalScrollbar from '../components/TableHorizontalScrollbar';
import { dayjsInTimeZone, fmtTime } from '../utils/format';
import { useFixedText } from '../i18n/fixedText';

const MODE: Record<string, { label: string; color: string }> = {
  send: { label: '真实发送', color: 'red' },
  draft: { label: '只填草稿', color: 'blue' },
  dry: { label: '只解析不发送', color: 'default' }
};

const PAGE_SIZE_OPTIONS = [5, 10, 20, 50];

type TemplateForm = {
  name: string;
  description?: string;
  search_mode: 'image_keyword' | 'keyword';
  send_mode: 'send' | 'draft' | 'dry';
  inquiry_count: number;
  slice_per_round: number;
  expected_price?: number | null;
  expected_price_note?: string;
  max_followups: number;
  duration_min: number;
  reply_timeout_sec: number;
  feishu_app_id?: string;
  feishu_chat_id?: string[];
};

const durationLabel = (seconds?: number) => {
  const value = Number(seconds || 0);
  if (!value) return '不限时';
  if (value % 60 === 0) return `${value / 60} 分钟`;
  return `${value} 秒`;
};

export default function PricingTemplates() {
  const tf = useFixedText();
  const qc = useQueryClient();
  const { user, can, hasAllDataScope } = useAuth();
  const { notifications, notify, acknowledge } = useNotifications();
  const canCreate = can('ais:pricing_plan:create');
  const canEdit = (item: PricingTemplate) => can('ais:pricing_plan:update')
    && (hasAllDataScope || item.created_by === user?.username);
  const canDelete = (item: PricingTemplate) => can('ais:pricing_plan:delete')
    && (hasAllDataScope || item.created_by === user?.username);
  const [open, setOpen] = useState(false);
  const [editing, setEditing] = useState<PricingTemplate | null>(null);
  const [saving, setSaving] = useState(false);
  const [keyword, setKeyword] = useState('');
  const [updatedRange, setUpdatedRange] = useState<[Dayjs, Dayjs] | null>(null);
  const [creatorFilter, setCreatorFilter] = useState<string | undefined>();
  const [updaterFilter, setUpdaterFilter] = useState<string | undefined>();
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [copyingId, setCopyingId] = useState<number | null>(null);
  const templateScrollRef = useRef<HTMLDivElement>(null);
  const [form] = Form.useForm<TemplateForm>();

  const templates = useQuery({
    queryKey: ['pricing-templates'],
    queryFn: () => get<{ items: PricingTemplate[]; total: number; max: number }>('/api/pricing-templates')
  });
  const feishuData = useQuery({
    queryKey: ['it-feishu-config'],
    queryFn: () => get<{
      apps: Array<{ app_id: string; name: string; enabled: boolean }>;
      groups: Array<{ chat_id: string; name: string; enabled: boolean }>;
    }>('/api/it/feishu'),
    staleTime: 30_000
  });
  const feishuAppOptions = (feishuData.data?.apps || [])
    .filter((item) => item.enabled)
    .map((item) => ({ value: item.app_id, label: `${item.name} · ${item.app_id}` }));
  const feishuChatOptions = (feishuData.data?.groups || [])
    .filter((item) => item.enabled)
    .map((item) => ({ value: item.chat_id, label: `${item.name} · ${item.chat_id}` }));

  const refresh = () => void qc.invalidateQueries({ queryKey: ['pricing-templates'] });

  useEffect(() => {
    notify({
      id: 'page-help:pricing-templates',
      type: 'info',
      title: tf('比价配置方案用于一键套用到新建任务'),
      description: tf('每套方案包含商品搜索方式、发送模式、询价客户数量、同时处理会话数、预期价格要求，以及超时追问、任务最长运行和每客户超时判定。新建任务时选择方案即可自动填入，之后仍可手动调整。'),
      href: '/pricing-templates'
    });
  }, [notify]);
  const showHelpNotice = !notifications.some(
    (item) => item.id === 'page-help:pricing-templates' && item.acknowledged
  );
  const operatorOptions = useMemo(() => {
    const names = new Set<string>();
    if (user?.username) names.add(user.username);
    (templates.data?.items || []).forEach((item) => {
      if (item.created_by) names.add(item.created_by);
      if (item.updated_by || item.created_by) names.add(item.updated_by || item.created_by || '');
    });
    return Array.from(names)
      .filter(Boolean)
      .sort((a, b) => a.localeCompare(b, 'zh-CN'))
      .map((name) => ({ value: name, label: name === user?.username ? `${name}（我）` : name }));
  }, [templates.data, user?.username]);
  const filteredTemplates = useMemo(() => {
    const query = keyword.trim().toLowerCase();
    const from = updatedRange?.[0].startOf('day').valueOf();
    const to = updatedRange?.[1].endOf('day').valueOf();
    return (templates.data?.items || []).filter((item) => {
      if (query && !item.name.toLowerCase().includes(query)) return false;
      if (creatorFilter && item.created_by !== creatorFilter) return false;
      const updater = item.updated_by || item.created_by;
      if (updaterFilter && updater !== updaterFilter) return false;
      const updatedAt = Number(item.updated_at || item.created_at || 0);
      if (from !== undefined && updatedAt < from) return false;
      if (to !== undefined && updatedAt > to) return false;
      return true;
    });
  }, [creatorFilter, keyword, templates.data, updatedRange, updaterFilter]);
  const filteredTotal = filteredTemplates.length;
  const currentPage = Math.min(page, Math.max(1, Math.ceil(filteredTotal / pageSize)));
  const pagedTemplates = useMemo(
    () => filteredTemplates.slice((currentPage - 1) * pageSize, currentPage * pageSize),
    [currentPage, filteredTemplates, pageSize]
  );
  const hasFilters = Boolean(keyword.trim() || updatedRange || creatorFilter || updaterFilter);

  useEffect(() => {
    setPage(1);
  }, [keyword, updatedRange, creatorFilter, updaterFilter]);

  useEffect(() => {
    if (page !== currentPage) setPage(currentPage);
  }, [currentPage, page]);

  const openCreate = () => {
    setEditing(null);
    form.resetFields();
    form.setFieldsValue({
      search_mode: 'image_keyword',
      send_mode: 'send',
      inquiry_count: 10,
      slice_per_round: 2,
      expected_price: undefined,
      expected_price_note: '',
      max_followups: 5,
      duration_min: 0,
      reply_timeout_sec: 60,
      feishu_app_id: undefined,
      feishu_chat_id: undefined
    });
    setOpen(true);
  };

  const openEdit = (item: PricingTemplate) => {
    setEditing(item);
    form.setFieldsValue({
      name: item.name,
      description: item.description,
      search_mode: item.search_mode || 'image_keyword',
      send_mode: item.send_mode,
      inquiry_count: item.inquiry_count,
      slice_per_round: item.slice_per_round,
      expected_price: item.expected_price,
      expected_price_note: item.expected_price_note,
      max_followups: item.max_followups,
      duration_min: Math.round((item.duration_sec || 0) / 60),
      reply_timeout_sec: item.reply_timeout_sec,
      feishu_app_id: item.feishu_app_id || undefined,
      feishu_chat_id: item.feishu_chat_id ? [item.feishu_chat_id] : undefined
    });
    setOpen(true);
  };

  const save = async (values: TemplateForm) => {
    setSaving(true);
    try {
      const payload = {
        name: values.name,
        description: values.description,
        search_mode: values.search_mode,
        send_mode: values.send_mode,
        inquiry_count: values.inquiry_count,
        slice_per_round: values.slice_per_round,
        expected_price: values.expected_price,
        expected_price_note: values.expected_price_note,
        max_followups: values.max_followups,
        duration_sec: Math.round(Number(values.duration_min || 0) * 60),
        reply_timeout_sec: values.reply_timeout_sec,
        feishu_app_id: values.feishu_app_id || '',
        feishu_chat_id: values.feishu_chat_id?.[0] || ''
      };
      if (editing) {
        await put(`/api/pricing-templates/${editing.id}`, payload);
        message.success('配置方案已更新');
      } else {
        await post('/api/pricing-templates', payload);
        message.success('配置方案已创建');
      }
      setOpen(false);
      form.resetFields();
      refresh();
    } catch (e) {
      message.error(detailOf(e));
    } finally {
      setSaving(false);
    }
  };

  const remove = async (item: PricingTemplate) => {
    try {
      await del(`/api/pricing-templates/${item.id}`);
      message.success('配置方案已删除');
      refresh();
    } catch (e) {
      message.error(detailOf(e));
    }
  };

  const total = templates.data?.total || 0;
  const max = templates.data?.max || 100;
  const atLimit = total >= max;

  const copyName = (item: PricingTemplate) => {
    const existing = new Set(
      (templates.data?.items || []).map((template) => template.name.trim().toLowerCase())
    );
    const base = item.name.trim() || '配置方案';
    for (let index = 1; index <= max + 1; index += 1) {
      const suffix = index === 1 ? ' - 副本' : ` - 副本 ${index}`;
      const candidate = `${base.slice(0, Math.max(1, 80 - suffix.length)).trim()}${suffix}`;
      if (!existing.has(candidate.toLowerCase())) return candidate;
    }
    return `${base.slice(0, 63).trim()} - ${Date.now()}`.slice(0, 80);
  };

  const copy = async (item: PricingTemplate) => {
    if (atLimit) {
      message.warning(`配置方案最多 ${max} 套，请先删除不再使用的方案`);
      return;
    }
    const name = copyName(item);
    setCopyingId(item.id);
    try {
      await post('/api/pricing-templates', {
        name,
        description: item.description || '',
        search_mode: item.search_mode || 'image_keyword',
        send_mode: item.send_mode,
        inquiry_count: item.inquiry_count,
        slice_per_round: item.slice_per_round,
        expected_price: item.expected_price,
        expected_price_note: item.expected_price_note || '',
        max_followups: item.max_followups,
        duration_sec: item.duration_sec,
        reply_timeout_sec: item.reply_timeout_sec,
        feishu_app_id: item.feishu_app_id || '',
        feishu_chat_id: item.feishu_chat_id || '',
      });
      message.success(`已复制为《${name}》`);
      refresh();
    } catch (e) {
      message.error(detailOf(e));
    } finally {
      setCopyingId(null);
    }
  };

  const now = dayjsInTimeZone();

  return (
    <Space direction="vertical" size={16} style={{ width: '100%' }}>
      {showHelpNotice ? (
        <Alert
          type="info"
          showIcon
          message={tf('比价配置方案用于一键套用到新建任务')}
          description={tf('每套方案包含商品搜索方式、发送模式、询价客户数量、同时处理会话数、预期价格要求，以及超时追问、任务最长运行和每客户超时判定。新建任务时选择方案即可自动填入，之后仍可手动调整。')}
          action={(
            <Button size="small" onClick={() => acknowledge('page-help:pricing-templates')}>
              我知道了
            </Button>
          )}
        />
      ) : null}
      <Card
        title={`${tf('配置方案')} (${total} / ${max})`}
        extra={(
          <Button
            type="primary"
            icon={<PlusOutlined />}
            disabled={!canCreate || atLimit}
            onClick={openCreate}
          >
            {tf('新建方案')}
          </Button>
        )}
      >
        <div className="pricing-template-filter-bar">
          <Input
            allowClear
            className="pricing-template-search"
            prefix={<SearchOutlined style={{ color: 'var(--ink-muted)' }} />}
            placeholder="搜索方案名称"
            value={keyword}
            onChange={(event) => setKeyword(event.target.value)}
          />
          <DatePicker.RangePicker
            allowClear
            className="pricing-template-date-filter"
            value={updatedRange}
            placeholder={['更新开始日期', '更新结束日期']}
            format="YYYY-MM-DD"
            presets={[
              { label: '今天', value: [now.startOf('day'), now.endOf('day')] },
              { label: '近 7 天', value: [now.subtract(6, 'day').startOf('day'), now.endOf('day')] },
              { label: '近 30 天', value: [now.subtract(29, 'day').startOf('day'), now.endOf('day')] }
            ]}
            onChange={(values) => setUpdatedRange(
              values?.[0] && values[1] ? [values[0], values[1]] : null
            )}
          />
          <Select
            allowClear
            showSearch
            className="pricing-template-user-filter"
            placeholder="创建人"
            value={creatorFilter}
            optionFilterProp="label"
            onChange={(value?: string) => setCreatorFilter(value)}
            options={operatorOptions}
          />
          <Select
            allowClear
            showSearch
            className="pricing-template-user-filter"
            placeholder="最后更新人"
            value={updaterFilter}
            optionFilterProp="label"
            onChange={(value?: string) => setUpdaterFilter(value)}
            options={operatorOptions}
          />
          {hasFilters ? (
            <Button
              type="text"
              size="small"
              onClick={() => {
                setKeyword('');
                setUpdatedRange(null);
                setCreatorFilter(undefined);
                setUpdaterFilter(undefined);
              }}
            >
              重置
            </Button>
          ) : null}
          <Typography.Text type="secondary" className="pricing-template-filter-summary">
            筛选结果 {filteredTotal} / 全部 {total}
          </Typography.Text>
        </div>

        <div className="pricing-template-scroll" ref={templateScrollRef}>
          <Table
            rowKey="id"
            size="middle"
            loading={templates.isLoading}
            dataSource={pagedTemplates}
            pagination={false}
            scroll={{ x: 2150 }}
            locale={{ emptyText: hasFilters ? '没有符合筛选条件的配置方案' : '还没有配置方案。新建一套后，可在创建任务时一键套用。' }}
            columns={[
            {
              title: '方案名称',
              dataIndex: 'name',
              width: 220,
              render: (value: string, item: PricingTemplate) => (
                <Space direction="vertical" size={2}>
                  <Typography.Text strong>{value}</Typography.Text>
                  <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                    {item.description || '无说明'}
                  </Typography.Text>
                </Space>
              )
            },
            {
              title: '搜索方式',
              dataIndex: 'search_mode',
              width: 150,
              render: (value: string) => (
                <Tag color={value === 'keyword' ? 'purple' : 'blue'}>
                  {value === 'keyword' ? '关键词搜索' : '以图搜图+关键词'}
                </Tag>
              )
            },
            {
              title: '发送模式',
              dataIndex: 'send_mode',
              width: 130,
              render: (value: string) => (
                <Tag color={MODE[value]?.color}>{MODE[value]?.label || value}</Tag>
              )
            },
            {
              title: '询价客户',
              dataIndex: 'inquiry_count',
              width: 100,
              render: (value: number) => `${value} 家`
            },
            {
              title: '同时处理会话',
              dataIndex: 'slice_per_round',
              width: 130,
              render: (value: number) => `${value} 个`
            },
            {
              title: '预期单价上限',
              dataIndex: 'expected_price',
              width: 130,
              render: (value: number | null) => value == null ? '未设置' : `¥ ${value}`
            },
            {
              title: '预期价格说明',
              dataIndex: 'expected_price_note',
              width: 220,
              ellipsis: true,
              render: (value: string) => value || '-'
            },
            {
              title: '超时追问',
              dataIndex: 'max_followups',
              width: 100,
              render: (value: number) => `${value} 次`
            },
            {
              title: '最长运行',
              dataIndex: 'duration_sec',
              width: 110,
              render: (value: number) => durationLabel(value)
            },
            {
              title: '客户超时',
              dataIndex: 'reply_timeout_sec',
              width: 110,
              render: (value: number) => `${value} 秒`
            },
            {
              title: '创建人',
              dataIndex: 'created_by',
              width: 110,
              render: (value?: string) => value || '-'
            },
            {
              title: '创建时间',
              dataIndex: 'created_at',
              width: 150,
              render: (value: number) => fmtTime(value, false)
            },
            {
              title: '最后更新人',
              dataIndex: 'updated_by',
              width: 110,
              render: (value: string | undefined, item: PricingTemplate) => value || item.created_by || '-'
            },
            {
              title: '更新时间',
              dataIndex: 'updated_at',
              width: 150,
              render: (value: number) => fmtTime(value, false)
            },
            {
              title: '操作（其余操作在更多按钮）',
              width: 230,
              fixed: 'right',
              render: (_: unknown, item: PricingTemplate) => (
                <Space size={2}>
                  <Button
                    size="small"
                    type="link"
                    icon={<EditOutlined />}
                    disabled={!canEdit(item)}
                    onClick={() => openEdit(item)}
                  >
                    编辑
                  </Button>
                  <Button
                    size="small"
                    type="link"
                    icon={<CopyOutlined />}
                    disabled={!canCreate || atLimit}
                    loading={copyingId === item.id}
                    title={atLimit ? `配置方案最多 ${max} 套` : '复制全部参数为新方案'}
                    onClick={() => void copy(item)}
                  >
                    复制
                  </Button>
                  <Popconfirm
                    title="删除这套配置方案？"
                    description="只删除方案模板，不影响已经创建的任务。"
                    okText="删除"
                    cancelText="取消"
                    onConfirm={() => remove(item)}
                  >
                    <Button size="small" type="link" danger disabled={!canDelete(item)} icon={<DeleteOutlined />}>
                      删除
                    </Button>
                  </Popconfirm>
                </Space>
              )
            }
          ]}
          />
        </div>
        <TableHorizontalScrollbar containerRef={templateScrollRef} label="比价配置方案横向滚动" />

        <div className="pricing-template-pagination">
          <Pagination
            size="small"
            current={currentPage}
            pageSize={pageSize}
            total={filteredTotal}
            pageSizeOptions={PAGE_SIZE_OPTIONS}
            showSizeChanger
            showTotal={(value) => `共 ${value} 个方案`}
            onChange={(nextPage, nextPageSize) => {
              setPageSize(nextPageSize);
              setPage(nextPage);
            }}
          />
        </div>
      </Card>

      <Modal
        open={open}
        title={editing ? `编辑配置方案：${editing.name}` : '新建比价配置方案'}
        width={720}
        okText={editing ? '保存' : '创建'}
        cancelText="取消"
        confirmLoading={saving}
        onOk={() => form.submit()}
        onCancel={() => {
          setOpen(false);
          form.resetFields();
        }}
      >
        <Form form={form} layout="vertical" onFinish={save} requiredMark={false}>
          <Form.Item
            name="name"
            label="方案名称"
            rules={[{ required: true, whitespace: true, message: '请输入方案名称' }]}
          >
            <Input maxLength={80} showCount placeholder="例如：400 套定制鼠标垫报价" />
          </Form.Item>
          <Form.Item name="description" label="方案说明">
            <Input.TextArea rows={2} maxLength={500} showCount placeholder="说明适用产品、订单量或谈判策略" />
          </Form.Item>
          <Form.Item
            name="search_mode"
            label="商品搜索方式"
            rules={[{ required: true }]}
            extra="仅作为新建任务时的默认搜索模式；关键词仍由任务创建时填写。"
          >
            <Select
              options={[
                { value: 'image_keyword', label: '以图搜图 + 关键词（关键词可空）' },
                { value: 'keyword', label: '关键词搜索（关键词必填）' },
              ]}
            />
          </Form.Item>
          <Row gutter={16}>
            <Col span={8}>
              <Form.Item name="send_mode" label="发送模式" rules={[{ required: true }]}>
                <Select
                  options={[
                    { value: 'send', label: 'send · 真实发送' },
                    { value: 'draft', label: 'draft · 只填草稿' },
                    { value: 'dry', label: 'dry · 只解析不发送' }
                  ]}
                />
              </Form.Item>
            </Col>
            <Col span={8}>
              <Form.Item name="inquiry_count" label="询价客户数量" rules={[{ required: true }]}>
                <InputNumber min={0} max={500} precision={0} style={{ width: '100%' }} addonAfter="家" />
              </Form.Item>
            </Col>
            <Col span={8}>
              <Form.Item name="slice_per_round" label="同时处理会话数" rules={[{ required: true }]}>
                <InputNumber min={1} max={50} precision={0} style={{ width: '100%' }} addonAfter="个" />
              </Form.Item>
            </Col>
          </Row>
          <Row gutter={16}>
            <Col span={8}>
              <Form.Item
                name="expected_price"
                label="预期单价上限"
                extra="选填；留空时任务沿用全局预期单价"
              >
                <InputNumber min={0} precision={2} style={{ width: '100%' }} addonBefore="¥" />
              </Form.Item>
            </Col>
            <Col span={16}>
              <Form.Item name="expected_price_note" label="预期价格说明">
                <Input maxLength={500} placeholder="例如：含税含运，400 套起订，单价不得超过 8 元" />
              </Form.Item>
            </Col>
          </Row>
          <Row gutter={16}>
            <Col span={8}>
              <Form.Item
                name="max_followups"
                label="超时后最多主动追问"
                rules={[{ required: true }]}
              >
                <InputNumber min={0} max={5} precision={0} style={{ width: '100%' }} addonAfter="次" />
              </Form.Item>
            </Col>
            <Col span={8}>
              <Form.Item
                name="duration_min"
                label="任务最长运行时长"
                rules={[{ required: true }]}
                extra="0 表示不按时间自动结束"
              >
                <InputNumber min={0} max={1440} precision={0} style={{ width: '100%' }} addonAfter="分钟" />
              </Form.Item>
            </Col>
            <Col span={8}>
              <Form.Item
                name="reply_timeout_sec"
                label="每客户超时判定"
                rules={[{ required: true }]}
              >
                <InputNumber min={1} max={86400} precision={0} style={{ width: '100%' }} addonAfter="秒" />
              </Form.Item>
            </Col>
          </Row>
          <Row gutter={16}>
            <Col span={12}>
              <Form.Item name="feishu_app_id" label="飞书应用机器人">
                <Select
                  allowClear
                  loading={feishuData.isLoading}
                  placeholder="选择已有应用机器人"
                  options={feishuAppOptions}
                />
              </Form.Item>
            </Col>
            <Col span={12}>
              <Form.Item
                name="feishu_chat_id"
                label="飞书群 ID"
                extra="可选择已有群，也可输入群 ID"
              >
                <Select
                  mode="tags"
                  maxCount={1}
                  placeholder="选择或输入 oc_..."
                  options={feishuChatOptions}
                />
              </Form.Item>
            </Col>
          </Row>
        </Form>
      </Modal>
    </Space>
  );
}
