import { useMemo, useState } from 'react';
import {
  Alert, Button, Card, Collapse, Col, Form, Input, InputNumber, Modal, Popconfirm,
  Radio, Row, Select, Space, Switch, Table, Tag, Typography, message
} from 'antd';
import {
  ApiOutlined, DeleteOutlined, EditOutlined, ExperimentOutlined, PlusOutlined,
  StarFilled
} from '@ant-design/icons';
import { useQuery, useQueryClient } from '@tanstack/react-query';

import { del, detailOf, get, post, put } from '../api/client';
import type { AiModel, AiProvider } from '../api/types';

type ProviderPreset = {
  provider_id: string;
  name: string;
  base_url: string;
  protocol: string;
  models: string[];
};

type AdminAIData = {
  providers: AiProvider[];
  models: AiModel[];
  routes: Record<string, number | null>;
  default_model: AiModel | null;
  presets: ProviderPreset[];
  route_labels: Record<string, string>;
};

const PROVIDER_COLORS = ['#3b6fe0', '#18a058', '#7a5af8', '#e6a23c', '#17a2b8', '#d84a8c'];

function providerColor(id: string) {
  let total = 0;
  for (const ch of id) total += ch.charCodeAt(0);
  return PROVIDER_COLORS[total % PROVIDER_COLORS.length];
}

export default function ModelManagement() {
  const qc = useQueryClient();
  const [form] = Form.useForm();
  const [open, setOpen] = useState(false);
  const [editing, setEditing] = useState<AiModel | null>(null);
  const [saving, setSaving] = useState(false);
  const [testing, setTesting] = useState<number | null>(null);
  const data = useQuery({
    queryKey: ['it-ai-config'],
    queryFn: () => get<AdminAIData>('/api/it/ai'),
  });
  const [routeDraft, setRouteDraft] = useState<Record<string, number | null>>({});

  const presets = data.data?.presets || [];
  const models = data.data?.models || [];
  const providerOptions = useMemo(() => presets.map((item) => ({
    value: item.provider_id,
    label: item.name,
  })), [presets]);
  const modelOptions = useMemo(() => models.map((item) => ({
    value: item.id,
    label: `${item.display_name} · ${item.provider_name}`,
  })), [models]);
  const routes = { ...(data.data?.routes || {}), ...routeDraft };

  const resetModal = () => {
    form.resetFields();
    form.setFieldsValue({
      provider_id: 'deepseek',
      provider_name: 'DeepSeek',
      base_url: 'https://api.deepseek.com',
      model_key: [],
      max_output_tokens: 4096,
      supports_vision: true,
      supports_json: true,
      enabled: true,
      currency: 'CNY',
    });
  };

  const openCreate = () => {
    setEditing(null);
    resetModal();
    setOpen(true);
  };

  const openEdit = (item: AiModel) => {
    setEditing(item);
    form.resetFields();
    form.setFieldsValue({
      ...item,
      api_key: '',
      model_key: [item.model_key],
      provider_name: item.provider_name,
      config: item.config || {},
    });
    setOpen(true);
  };

  const applyProvider = (providerId: string) => {
    const preset = presets.find((item) => item.provider_id === providerId);
    if (!preset) return;
    form.setFieldsValue({
      provider_name: preset.name,
      base_url: preset.base_url,
      model_key: preset.models[0] ? [preset.models[0]] : [],
    });
  };

  const save = async () => {
    const values = await form.validateFields();
    const payload = {
      ...values,
      model_key: Array.isArray(values.model_key)
        ? String(values.model_key[0] || '')
        : String(values.model_key || ''),
    };
    setSaving(true);
    try {
      if (editing) {
        await put(`/api/it/ai/models/${editing.id}`, payload);
      } else {
        await post('/api/it/ai/models', payload);
      }
      message.success('模型配置已保存');
      setOpen(false);
      await qc.invalidateQueries({ queryKey: ['it-ai-config'] });
      await qc.invalidateQueries({ queryKey: ['account-models'] });
      await qc.invalidateQueries({ queryKey: ['ai-calls'] });
    } catch (error) {
      message.error(detailOf(error));
    } finally {
      setSaving(false);
    }
  };

  const testModel = async (modelId: number) => {
    setTesting(modelId);
    try {
      const result = await post<{ content: string; provider_name: string; model: string }>(
        '/api/it/ai/models/test',
        { model_id: modelId },
      );
      message.success(`连通成功：${result.provider_name} / ${result.model} / ${result.content}`);
      await qc.invalidateQueries({ queryKey: ['it-ai-usage'] });
    } catch (error) {
      message.error(detailOf(error));
    } finally {
      setTesting(null);
    }
  };

  const setDefault = async (modelId: number) => {
    try {
      await post(`/api/it/ai/models/${modelId}/default`, {});
      message.success('默认模型已切换');
      await qc.invalidateQueries({ queryKey: ['it-ai-config'] });
      await qc.invalidateQueries({ queryKey: ['account-models'] });
    } catch (error) {
      message.error(detailOf(error));
    }
  };

  const remove = async (modelId: number) => {
    try {
      await del(`/api/it/ai/models/${modelId}`);
      message.success('模型已删除');
      await qc.invalidateQueries({ queryKey: ['it-ai-config'] });
    } catch (error) {
      message.error(detailOf(error));
    }
  };

  const saveRoutes = async () => {
    try {
      await put('/api/it/ai/routes', { routes });
      message.success('场景模型路由已保存');
      setRouteDraft({});
      await qc.invalidateQueries({ queryKey: ['it-ai-config'] });
    } catch (error) {
      message.error(detailOf(error));
    }
  };

  const selectedProvider = Form.useWatch('provider_id', form);
  const presetModels = presets.find((item) => item.provider_id === selectedProvider)?.models || [];

  return (
    <Space direction="vertical" size={16} style={{ width: '100%' }}>
      <Alert
        type="info"
        showIcon
        message="模型管理"
        description="厂商与模型配置保存在 PostgreSQL。API Key 加密保存，接口只返回“已配置”；Node Bridge 通过内网 AI Gateway 调用模型。"
      />
      <Card
        title="模型列表"
        extra={<Button type="primary" icon={<PlusOutlined />} onClick={openCreate}>添加模型</Button>}
      >
        <Table
          rowKey="id"
          loading={data.isLoading}
          dataSource={models}
          pagination={false}
          scroll={{ x: 1120 }}
          columns={[
            {
              title: '模型',
              width: 260,
              render: (_: unknown, item: AiModel) => (
                <Space>
                  <span
                    style={{
                      width: 28, height: 28, borderRadius: 8, color: '#fff',
                      display: 'inline-grid', placeItems: 'center',
                      background: providerColor(item.provider_id), fontWeight: 700,
                    }}
                  >
                    {(item.provider_name || item.model_key).slice(0, 1).toUpperCase()}
                  </span>
                  <span>
                    <Typography.Text strong>{item.display_name}</Typography.Text>
                    <div><Typography.Text type="secondary">{item.model_key}</Typography.Text></div>
                  </span>
                  {item.is_default ? <StarFilled style={{ color: '#f3b61f' }} /> : null}
                </Space>
              ),
            },
            { title: '服务商', dataIndex: 'provider_name', width: 150 },
            {
              title: '能力',
              width: 180,
              render: (_: unknown, item: AiModel) => (
                <Space size={4} wrap>
                  {item.supports_vision ? <Tag color="cyan">图片</Tag> : null}
                  {item.supports_json ? <Tag color="purple">JSON</Tag> : null}
                  {item.context_window ? <Tag>{Math.round(item.context_window / 1000)}K</Tag> : null}
                </Space>
              ),
            },
            {
              title: '价格 / 百万 tokens',
              width: 190,
              render: (_: unknown, item: AiModel) => (
                item.input_price == null && item.output_price == null
                  ? '-'
                  : `输入 ${item.input_price ?? '-'} / 输出 ${item.output_price ?? '-'} ${item.currency}`
              ),
            },
            {
              title: '状态',
              width: 100,
              render: (_: unknown, item: AiModel) => (
                <Tag color={item.enabled ? 'success' : 'default'}>
                  {item.enabled ? '启用' : '停用'}
                </Tag>
              ),
            },
            {
              title: '操作',
              width: 275,
              fixed: 'right',
              render: (_: unknown, item: AiModel) => (
                <Space size={2} wrap>
                  <Button
                    size="small"
                    icon={<ExperimentOutlined />}
                    loading={testing === item.id}
                    onClick={() => void testModel(item.id)}
                  >
                    测试
                  </Button>
                  <Button size="small" icon={<EditOutlined />} onClick={() => openEdit(item)}>
                    编辑
                  </Button>
                  {!item.is_default ? (
                    <Button size="small" onClick={() => void setDefault(item.id)}>设为默认</Button>
                  ) : null}
                  <Popconfirm
                    title="删除这个模型？"
                    description="已有历史调用或仍被路由使用时会拒绝删除，可改为停用。"
                    onConfirm={() => void remove(item.id)}
                  >
                    <Button size="small" danger icon={<DeleteOutlined />} />
                  </Popconfirm>
                </Space>
              ),
            },
          ]}
        />
      </Card>

      <Card title="场景模型路由" extra={<Button icon={<ApiOutlined />} onClick={() => void saveRoutes()}>保存路由</Button>}>
        <Row gutter={[16, 16]}>
          {Object.entries(data.data?.route_labels || {}).map(([key, label]) => (
            <Col xs={24} md={12} xl={8} key={key}>
              <Card size="small">
                <Typography.Text strong>{label}</Typography.Text>
                <Select
                  style={{ width: '100%', marginTop: 10 }}
                  allowClear
                  placeholder="使用默认模型"
                  value={routes[key] ?? undefined}
                  options={modelOptions}
                  onChange={(value?: number) => setRouteDraft((current) => ({
                    ...current,
                    [key]: value ?? null,
                  }))}
                />
              </Card>
            </Col>
          ))}
        </Row>
      </Card>

      <Modal
        open={open}
        width={760}
        title={editing ? '编辑模型' : '添加模型'}
        onCancel={() => setOpen(false)}
        onOk={() => void save()}
        okText={editing ? '保存' : '添加模型'}
        confirmLoading={saving}
      >
        <Form form={form} layout="vertical">
          <Form.Item label="服务商" name="provider_id" rules={[{ required: true }]}>
            <Select
              options={providerOptions}
              onChange={(value) => applyProvider(value)}
              disabled={!!editing}
            />
          </Form.Item>
          <div style={{ maxHeight: 220, overflow: 'auto', marginBottom: 16 }}>
            <Radio.Group
              value={selectedProvider}
              onChange={(event) => {
                form.setFieldValue('provider_id', event.target.value);
                applyProvider(event.target.value);
              }}
              style={{ width: '100%' }}
            >
              <Row gutter={[8, 8]}>
                {presets.map((item) => (
                  <Col xs={24} sm={12} key={item.provider_id}>
                    <Radio.Button
                      value={item.provider_id}
                      style={{ width: '100%', height: 44, display: 'flex', alignItems: 'center' }}
                    >
                      <Space>
                        <span
                          style={{
                            width: 24, height: 24, borderRadius: 7, color: '#fff',
                            display: 'inline-grid', placeItems: 'center',
                            background: providerColor(item.provider_id), fontWeight: 700,
                          }}
                        >
                          {item.name.slice(0, 1)}
                        </span>
                        {item.name}
                      </Space>
                    </Radio.Button>
                  </Col>
                ))}
              </Row>
            </Radio.Group>
          </div>
          <Form.Item label="模型 ID" name="model_key" rules={[{ required: true }]}>
            <Select
              mode="tags"
              maxCount={1}
              options={presetModels.map((value) => ({ value, label: value }))}
              placeholder="选择或输入厂商模型 ID"
            />
          </Form.Item>
          <Form.Item label="显示名称" name="display_name" rules={[{ required: true }]}>
            <Input placeholder="例如：GPT-4.1 Mini" />
          </Form.Item>
          <Form.Item
            label="API Key"
            name="api_key"
            rules={editing ? [] : [{ required: true, message: '首次配置厂商必须填写 API Key' }]}
            extra={editing ? '留空表示不修改原 API Key' : '加密保存，保存后不会回显'}
          >
            <Input.Password autoComplete="new-password" placeholder="请输入 API Key" />
          </Form.Item>
          <Collapse
            ghost
            items={[{
              key: 'advanced',
              label: '高级配置',
              children: (
                <>
                  <Form.Item label="服务地址" name="base_url" rules={[{ required: true }]}>
                    <Input placeholder="https://api.example.com/v1" />
                  </Form.Item>
                  <Row gutter={12}>
                    <Col span={8}>
                      <Form.Item label="上下文窗口" name="context_window">
                        <InputNumber min={1} style={{ width: '100%' }} />
                      </Form.Item>
                    </Col>
                    <Col span={8}>
                      <Form.Item label="最大输出" name="max_output_tokens">
                        <InputNumber min={1} max={128000} style={{ width: '100%' }} />
                      </Form.Item>
                    </Col>
                    <Col span={8}>
                      <Form.Item label="币种" name="currency">
                        <Select options={['CNY', 'USD'].map((value) => ({ value, label: value }))} />
                      </Form.Item>
                    </Col>
                  </Row>
                  <Row gutter={12}>
                    <Col span={8}>
                      <Form.Item label="输入价格 / 百万 token" name="input_price">
                        <InputNumber min={0} style={{ width: '100%' }} />
                      </Form.Item>
                    </Col>
                    <Col span={8}>
                      <Form.Item label="输出价格 / 百万 token" name="output_price">
                        <InputNumber min={0} style={{ width: '100%' }} />
                      </Form.Item>
                    </Col>
                    <Col span={8}>
                      <Form.Item label="默认模型" name="is_default" valuePropName="checked">
                        <Switch />
                      </Form.Item>
                    </Col>
                  </Row>
                  <Row gutter={12}>
                    <Col span={8}>
                      <Form.Item label="支持图片" name="supports_vision" valuePropName="checked">
                        <Switch />
                      </Form.Item>
                    </Col>
                    <Col span={8}>
                      <Form.Item label="支持 JSON" name="supports_json" valuePropName="checked">
                        <Switch />
                      </Form.Item>
                    </Col>
                    <Col span={8}>
                      <Form.Item label="启用" name="enabled" valuePropName="checked">
                        <Switch />
                      </Form.Item>
                    </Col>
                  </Row>
                </>
              ),
            }]}
          />
        </Form>
      </Modal>
    </Space>
  );
}
