import { useEffect, useMemo, useState } from 'react';
import { Alert, Button, Card, Form, Image, Input, Modal, Popconfirm, Select, Space, Table, Tag, Typography, message } from 'antd';
import { DeleteOutlined, EditOutlined, PlusOutlined } from '@ant-design/icons';
import { useQuery, useQueryClient } from '@tanstack/react-query';

import { del, detailOf, get, post, put } from '../api/client';
import type { LibraryImage, Phrase } from '../api/types';
import { useAuth } from '../auth/AuthContext';
import { useNotifications } from '../notifications/NotificationContext';
import { useFixedText } from '../i18n/fixedText';
import { portalOperatorName } from '../utils/taskCode';

const imgUrl = (p?: string) => (p ? `/api/library/file?path=${encodeURIComponent(p)}` : '');

export default function Phrases() {
  const tf = useFixedText();
  const qc = useQueryClient();
  const { user, can } = useAuth();
  const { notifications, notify, acknowledge } = useNotifications();
  const [form] = Form.useForm();
  const [open, setOpen] = useState(false);
  const [editing, setEditing] = useState<Phrase | null>(null);
  const [creatorFilter, setCreatorFilter] = useState<string | undefined>();
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(5);

  const phrases = useQuery({ queryKey: ['phrases'], queryFn: () => get<{ items: Phrase[]; total: number }>('/api/phrases') });
  const images = useQuery({
    queryKey: ['library-images'],
    queryFn: () => get<{ items: LibraryImage[] }>('/api/library/images')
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
    for (const phrase of phrases.data?.items || []) {
      remember(phrase.created_by, phrase.created_by_name);
    }
    return Array.from(names, ([value, label]) => ({
      value,
      label: value === user?.username ? `${label}（我）` : label
    })).sort((a, b) => a.label.localeCompare(b.label, 'zh-CN'));
  }, [phrases.data, user?.display_name, user?.username]);
  const filteredPhrases = useMemo(
    () => (phrases.data?.items || []).filter(
      (phrase) => !creatorFilter || phrase.created_by === creatorFilter
    ),
    [creatorFilter, phrases.data]
  );
  const currentPage = Math.min(
    page,
    Math.max(1, Math.ceil(filteredPhrases.length / pageSize))
  );
  const hasFilters = Boolean(creatorFilter);

  useEffect(() => {
    const h = () => void qc.invalidateQueries();
    window.addEventListener('ais:refresh', h);
    return () => window.removeEventListener('ais:refresh', h);
  }, [qc]);

  useEffect(() => {
    if (user?.username) setCreatorFilter(user.username);
  }, [user?.username]);

  useEffect(() => {
    setPage(1);
  }, [creatorFilter]);

  useEffect(() => {
    if (page !== currentPage) setPage(currentPage);
  }, [currentPage, page]);

  useEffect(() => {
    notify({
      id: 'page-help:phrases',
      type: 'info',
      title: '一条短语 = 一段文字 + 一张图 + 可选产品关键词',
      description: '产品关键词（如纸杯、鼠标垫）会在任务搜图后自动填入 1688 的「结果中搜索」；联系前还会用 AI 按商品名称审核是否同品类，不符合的自动跳过。留空关键词则只按图片搜索。聊天框的贴图是「点了就发」，所以图文短语会作为两条消息发出（默认先文字后图片）。',
      href: '/phrases'
    });
  }, [notify]);
  const showHelpNotice = !notifications.some(
    (item) => item.id === 'page-help:phrases' && item.acknowledged
  );

  const refresh = () => {
    void qc.invalidateQueries({ queryKey: ['phrases'] });
  };

  const openNew = () => {
    setEditing(null);
    form.resetFields();
    setOpen(true);
  };

  const openEdit = (p: Phrase) => {
    setEditing(p);
    form.setFieldsValue({ ...p, tags: p.tags || [] });
    setOpen(true);
  };

  const submit = async (values: {
    id?: string;
    name: string;
    text: string;
    image?: string;
    keyword?: string;
    tags?: string[];
  }) => {
    try {
      if (editing) {
        await put(`/api/phrases/${encodeURIComponent(editing.id)}`, {
          name: values.name,
          text: values.text,
          image: values.image || '',
          keyword: (values.keyword || '').trim(),
          tags: values.tags || []
        });
        message.success('已保存');
      } else {
        await post('/api/phrases', {
          ...values,
          keyword: (values.keyword || '').trim(),
          tags: values.tags || []
        });
        message.success('已新增');
      }
      setOpen(false);
      refresh();
    } catch (e) {
      message.error(detailOf(e));
    }
  };

  const remove = async (id: string) => {
    try {
      await del(`/api/phrases/${encodeURIComponent(id)}`);
      message.success('已删除');
      refresh();
    } catch (e) {
      message.error(detailOf(e));
    }
  };

  const columns = [
    {
      title: tf('图片'),
      dataIndex: 'image',
      width: 92,
      render: (v: string) =>
        v ? (
          <Image src={imgUrl(v)} width={52} height={52} style={{ objectFit: 'cover', borderRadius: 8 }} />
        ) : (
          <div style={{ width: 52, height: 52, borderRadius: 8, background: 'var(--surface-subtle)', display: 'grid', placeItems: 'center', color: 'var(--ink-subtle)', fontSize: 11 }}>
            纯文字
          </div>
        )
    },
    {
      title: tf('名称 / ID'),
      width: 200,
      render: (_: unknown, r: Phrase) => (
        <Space direction="vertical" size={2}>
          <Typography.Text strong>{r.name}</Typography.Text>
          <Typography.Text style={{ fontSize: 11, color: 'var(--ink-muted)' }}>{r.id}</Typography.Text>
        </Space>
      )
    },
    {
      title: tf('产品关键词'),
      dataIndex: 'keyword',
      width: 140,
      render: (v: string) =>
        v ? (
          <Tag color="blue" style={{ maxWidth: 132, overflow: 'hidden', textOverflow: 'ellipsis' }}>
            {v}
          </Tag>
        ) : (
          '-'
        )
    },
    {
      title: tf('话术内容'),
      dataIndex: 'text',
      width: 280,
      render: (v: string) => (
        <Typography.Text style={{ fontSize: 13 }} ellipsis={{ tooltip: v }}>
          {v || '-'}
        </Typography.Text>
      )
    },
    {
      title: tf('标签'),
      dataIndex: 'tags',
      width: 140,
      render: (v: string[]) => (v?.length ? v.map((t) => <Tag key={t}>{t}</Tag>) : '-')
    },
    {
      title: tf('创建人（门户账户）'),
      width: 140,
      render: (_: unknown, r: Phrase) => (
        r.created_by ? (
          <Typography.Text ellipsis style={{ maxWidth: 124 }}>
            {portalOperatorName(r.created_by_name, r.created_by)}
          </Typography.Text>
        ) : '-'
      )
    },
    {
      title: tf('状态'),
      dataIndex: 'enabled',
      width: 80,
      render: (v: boolean) => <Tag color={v === false ? 'default' : 'green'}>{v === false ? '停用' : '启用'}</Tag>
    },
    {
      title: tf('操作'),
      width: 120,
      render: (_: unknown, r: Phrase) => (
        <Space>
          <Button size="small" icon={<EditOutlined />} disabled={!can('ais:phrase:update')} onClick={() => openEdit(r)}>
            编辑
          </Button>
          <Popconfirm title="确认删除该短语？" onConfirm={() => remove(r.id)}>
            <Button size="small" danger disabled={!can('ais:phrase:delete')} icon={<DeleteOutlined />} />
          </Popconfirm>
        </Space>
      )
    }
  ];

  return (
    <Space direction="vertical" size={16} style={{ width: '100%' }}>
      {showHelpNotice ? (
        <Alert
          type="info"
          showIcon
          message={tf('一条短语 = 一段文字 + 一张图 + 可选产品关键词')}
          description={tf('产品关键词（如纸杯、鼠标垫）会在任务搜图后自动填入 1688 的「结果中搜索」；联系前还会用 AI 按商品名称审核是否同品类，不符合的自动跳过。留空关键词则只按图片搜索。聊天框的贴图是「点了就发」，所以图文短语会作为两条消息发出（默认先文字后图片）。')}
          action={(
            <Button size="small" onClick={() => acknowledge('page-help:phrases')}>
              {tf('我知道了')}
            </Button>
          )}
        />
      ) : null}
      <Card
        title={`${tf('快捷短语库')} (${phrases.data?.total ?? 0})`}
        extra={
          <Button type="primary" icon={<PlusOutlined />} disabled={!can('ais:phrase:create')} onClick={openNew}>
            {tf('新增短语')}
          </Button>
        }
        styles={{ body: { padding: 12 } }}
      >
        <div className="library-filter-bar">
          <Select
            allowClear
            showSearch
            className="library-creator-filter"
            placeholder={tf('全部创建人')}
            value={creatorFilter}
            optionFilterProp="label"
            onChange={(value?: string) => setCreatorFilter(value)}
            options={creatorOptions}
          />
          <Typography.Text type="secondary" className="library-filter-summary">
            筛选结果 {filteredPhrases.length} / 全部 {phrases.data?.total ?? 0}
          </Typography.Text>
        </div>
        <Table
          rowKey="id"
          size="middle"
          loading={phrases.isLoading}
          dataSource={filteredPhrases}
          columns={columns}
          pagination={{
            current: currentPage,
            pageSize,
            showSizeChanger: true,
            pageSizeOptions: [5, 10, 20, 50, 100],
            showTotal: (total, range) => `第 ${range[0]}-${range[1]} 条 / 共 ${total} 条`,
            onChange: (nextPage, nextPageSize) => {
              if (nextPageSize !== pageSize) {
                setPageSize(nextPageSize);
                setPage(1);
              } else {
                setPage(nextPage);
              }
            }
          }}
          scroll={{ x: 1200 }}
          tableLayout="fixed"
          locale={{ emptyText: hasFilters ? '没有符合创建人筛选条件的短语' : '暂无短语，点右上角新增' }}
        />
      </Card>

      <Modal
        open={open}
        title={editing ? `编辑短语 · ${editing.name}` : '新增快捷短语'}
        onCancel={() => setOpen(false)}
        onOk={() => form.submit()}
        okText="保存"
        width={560}
      >
        <Form form={form} layout="vertical" onFinish={submit} requiredMark={false}>
          {!editing ? (
            <Form.Item name="id" label="短语 ID" tooltip="留空会自动生成，例如 ask-custom-price">
              <Input placeholder="留空自动生成" />
            </Form.Item>
          ) : null}
          <Form.Item name="name" label="名称" rules={[{ required: true, message: '请输入名称' }]}>
            <Input placeholder="例如：询价：定制价格" />
          </Form.Item>
          <Form.Item name="text" label="话术内容">
            <Input.TextArea rows={3} placeholder="例如：这个定制什么价格？麻烦报含税单价和起订量，谢谢" />
          </Form.Item>
          <Form.Item
            name="keyword"
            label="产品关键词"
            tooltip="搜图进入结果页后，会自动填入 1688「结果中搜索」并再搜索一次；填纸杯、鼠标垫这类词可以让客户更精准"
          >
            <Input placeholder="例如：纸杯 / 鼠标垫（留空则只按图片搜索）" />
          </Form.Item>
          <Form.Item name="image" label="配图" tooltip="留空表示纯文字短语">
            <Select
              allowClear
              placeholder="从图片库选择"
              showSearch
              options={(images.data?.items || []).map((i) => ({ value: i.path, label: i.fileName }))}
            />
          </Form.Item>
          <Form.Item name="tags" label="标签">
            <Select mode="tags" placeholder="输入后回车，例如：询价 / 羽毛笔" />
          </Form.Item>
        </Form>
      </Modal>
    </Space>
  );
}
