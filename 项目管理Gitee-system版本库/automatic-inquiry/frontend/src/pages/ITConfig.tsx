import { useMemo, useState } from 'react';
import {
  Alert, Button, Card, Form, Input, Modal, Popconfirm, Select, Space, Switch,
  Table, Tabs, Tag, Typography, message
} from 'antd';
import { DeleteOutlined, EditOutlined, PlusOutlined, SaveOutlined } from '@ant-design/icons';
import { useQuery, useQueryClient } from '@tanstack/react-query';

import { del, detailOf, get, post, put } from '../api/client';
import ModelManagement from '../components/ModelManagement';
import UsageManagement from '../components/UsageManagement';
import { useFixedText } from '../i18n/fixedText';

type FeishuApp = {
  app_id: string;
  name: string;
  enabled: number | boolean;
  has_secret?: boolean;
};

type FeishuGroup = {
  chat_id: string;
  name: string;
  description?: string;
  enabled: number | boolean;
};

type FeishuConfig = {
  default_chat_id: string;
  alert_chat_ids: string[];
  group_whitelist: string[];
  receive_id_type: string;
};

type FeishuData = {
  apps: FeishuApp[];
  groups: FeishuGroup[];
  config: FeishuConfig;
};

export default function ITConfig() {
  const tf = useFixedText();
  const qc = useQueryClient();
  const [appForm] = Form.useForm();
  const [groupForm] = Form.useForm();
  const [configForm] = Form.useForm();
  const [appOpen, setAppOpen] = useState(false);
  const [groupOpen, setGroupOpen] = useState(false);
  const [editingApp, setEditingApp] = useState<FeishuApp | null>(null);
  const [editingGroup, setEditingGroup] = useState<FeishuGroup | null>(null);

  const data = useQuery({
    queryKey: ['it-feishu-config'],
    queryFn: () => get<FeishuData>('/api/it/feishu'),
  });
  const groups = data.data?.groups || [];
  const chatOptions = useMemo(
    () => groups.map((item) => ({
      value: item.chat_id,
      label: `${item.name} · ${item.chat_id}`,
    })),
    [groups],
  );

  const refresh = () => void qc.invalidateQueries({ queryKey: ['it-feishu-config'] });

  const openApp = (item?: FeishuApp) => {
    setEditingApp(item || null);
    appForm.resetFields();
    appForm.setFieldsValue(item ? {
      app_id: item.app_id,
      name: item.name,
      enabled: Boolean(item.enabled),
      secret: '',
    } : { enabled: true, secret: '' });
    setAppOpen(true);
  };

  const saveApp = async () => {
    const values = await appForm.validateFields();
    try {
      if (editingApp) {
        await put(`/api/it/feishu/apps/${encodeURIComponent(editingApp.app_id)}`, values);
      } else {
        await post('/api/it/feishu/apps', values);
      }
      message.success('飞书应用已保存');
      setAppOpen(false);
      refresh();
    } catch (error) {
      message.error(detailOf(error));
    }
  };

  const openGroup = (item?: FeishuGroup) => {
    setEditingGroup(item || null);
    groupForm.resetFields();
    groupForm.setFieldsValue(item ? {
      chat_id: item.chat_id,
      name: item.name,
      description: item.description || '',
      enabled: Boolean(item.enabled),
    } : { enabled: true, description: '' });
    setGroupOpen(true);
  };

  const saveGroup = async () => {
    const values = await groupForm.validateFields();
    try {
      await post('/api/it/feishu/groups', values);
      message.success('飞书群已保存');
      setGroupOpen(false);
      refresh();
    } catch (error) {
      message.error(detailOf(error));
    }
  };

  const saveConfig = async () => {
    try {
      await put('/api/it/feishu/config', await configForm.validateFields());
      message.success('飞书默认路由已保存');
      refresh();
    } catch (error) {
      message.error(detailOf(error));
    }
  };

  const removeApp = async (appId: string) => {
    try {
      await del(`/api/it/feishu/apps/${encodeURIComponent(appId)}`);
      message.success('飞书应用已删除');
      refresh();
    } catch (error) {
      message.error(detailOf(error));
    }
  };

  const removeGroup = async (chatId: string) => {
    try {
      await del(`/api/it/feishu/groups/${encodeURIComponent(chatId)}`);
      message.success('飞书群已删除');
      refresh();
    } catch (error) {
      message.error(detailOf(error));
    }
  };

  const cfg = data.data?.config;

  return (
    <Space direction="vertical" size={16} style={{ width: '100%' }}>
      <Alert
        type="info"
        showIcon
        message={tf('IT 配置中心')}
        description={tf('飞书应用、群、AI 厂商、模型路由和账户偏好均保存在 PostgreSQL。API Key 与 Secret 加密存储，接口只显示“已配置”。')}
      />
      <Card className="ais-card" loading={data.isLoading}>
        <Tabs
          items={[
            {
              key: 'apps',
              label: tf('应用机器人'),
              children: (
                <>
                  <Space style={{ marginBottom: 12 }}>
                    <Button type="primary" icon={<PlusOutlined />} onClick={() => openApp()}>
                      {tf('添加应用机器人')}
                    </Button>
                  </Space>
                  <Table
                    rowKey="app_id"
                    size="small"
                    pagination={false}
                    dataSource={data.data?.apps || []}
                    columns={[
                      { title: tf('名称'), dataIndex: 'name' },
                      { title: tf('应用 ID'), dataIndex: 'app_id' },
                      {
                        title: 'Secret',
                        render: () => <Tag color="green">已加密配置</Tag>,
                      },
                      {
                        title: tf('状态'),
                        width: 100,
                        render: (_: unknown, item: FeishuApp) => (
                          <Tag color={item.enabled ? 'success' : 'default'}>
                            {item.enabled ? '启用' : '停用'}
                          </Tag>
                        ),
                      },
                      {
                        title: tf('操作'),
                        width: 160,
                        render: (_: unknown, item: FeishuApp) => (
                          <Space>
                            <Button size="small" icon={<EditOutlined />} onClick={() => openApp(item)}>编辑</Button>
                            <Popconfirm title="删除该应用机器人？" onConfirm={() => removeApp(item.app_id)}>
                              <Button size="small" danger icon={<DeleteOutlined />} />
                            </Popconfirm>
                          </Space>
                        ),
                      },
                    ]}
                  />
                </>
              ),
            },
            {
              key: 'groups',
              label: tf('飞书群'),
              children: (
                <>
                  <Button type="primary" icon={<PlusOutlined />} onClick={() => openGroup()} style={{ marginBottom: 12 }}>
                    添加飞书群
                  </Button>
                  <Table
                    rowKey="chat_id"
                    size="small"
                    pagination={false}
                    dataSource={groups}
                    columns={[
                      { title: '群名称', dataIndex: 'name' },
                      { title: '群 ID', dataIndex: 'chat_id' },
                      { title: '说明', dataIndex: 'description' },
                      {
                        title: '状态',
                        width: 100,
                        render: (_: unknown, item: FeishuGroup) => (
                          <Tag color={item.enabled ? 'success' : 'default'}>
                            {item.enabled ? '启用' : '停用'}
                          </Tag>
                        ),
                      },
                      {
                        title: '操作',
                        width: 160,
                        render: (_: unknown, item: FeishuGroup) => (
                          <Space>
                            <Button size="small" icon={<EditOutlined />} onClick={() => openGroup(item)}>编辑</Button>
                            <Popconfirm title="删除该飞书群？" onConfirm={() => removeGroup(item.chat_id)}>
                              <Button size="small" danger icon={<DeleteOutlined />} />
                            </Popconfirm>
                          </Space>
                        ),
                      },
                    ]}
                  />
                </>
              ),
            },
            {
              key: 'routing',
              label: tf('默认路由'),
              children: cfg ? (
                <Form
                  form={configForm}
                  layout="vertical"
                  initialValues={cfg}
                  key={`${cfg.default_chat_id}-${cfg.alert_chat_ids.join(',')}`}
                >
                  <Form.Item name="default_chat_id" label="默认飞书群">
                    <Select allowClear showSearch options={chatOptions} placeholder="请选择默认群" />
                  </Form.Item>
                  <Form.Item name="alert_chat_ids" label="失败告警群列表">
                    <Select mode="multiple" options={chatOptions} placeholder="可多选" />
                  </Form.Item>
                  <Form.Item name="group_whitelist" label="群白名单">
                    <Select mode="multiple" options={chatOptions} placeholder="留空则使用默认群" />
                  </Form.Item>
                  <Form.Item name="receive_id_type" label="接收 ID 类型">
                    <Select options={['chat_id', 'open_id', 'user_id', 'union_id'].map((value) => ({ value, label: value }))} />
                  </Form.Item>
                  <Button type="primary" icon={<SaveOutlined />} onClick={saveConfig}>
                    保存默认路由
                  </Button>
                </Form>
              ) : null,
            },
            {
              key: 'models',
              label: tf('模型管理'),
              children: <ModelManagement />,
            },
            {
              key: 'usage',
              label: tf('用量管理'),
              children: <UsageManagement />,
            },
          ]}
        />
      </Card>

      <Modal open={appOpen} title={editingApp ? '编辑应用机器人' : '添加应用机器人'} onOk={saveApp} onCancel={() => setAppOpen(false)}>
        <Form form={appForm} layout="vertical">
          <Form.Item name="app_id" label="飞书应用 ID" rules={[{ required: true }]}>
            <Input disabled={!!editingApp} placeholder="cli_..." />
          </Form.Item>
          <Form.Item name="name" label="显示名称" rules={[{ required: true }]}>
            <Input placeholder="例如：采购机器人 2" />
          </Form.Item>
          <Form.Item
            name="secret"
            label="应用 Secret"
            rules={editingApp ? [] : [{ required: true }]}
            extra={editingApp ? '留空表示不修改原 Secret' : '保存后不会回显'}
          >
            <Input.Password autoComplete="new-password" />
          </Form.Item>
          <Form.Item name="enabled" label="启用" valuePropName="checked">
            <Switch />
          </Form.Item>
        </Form>
      </Modal>

      <Modal open={groupOpen} title={editingGroup ? '编辑飞书群' : '添加飞书群'} onOk={saveGroup} onCancel={() => setGroupOpen(false)}>
        <Form form={groupForm} layout="vertical">
          <Form.Item name="chat_id" label="群 ID" rules={[{ required: true }]}>
            <Input disabled={!!editingGroup} placeholder="oc_..." />
          </Form.Item>
          <Form.Item name="name" label="群名称" rules={[{ required: true }]}>
            <Input />
          </Form.Item>
          <Form.Item name="description" label="说明">
            <Input.TextArea rows={2} />
          </Form.Item>
          <Form.Item name="enabled" label="启用" valuePropName="checked">
            <Switch />
          </Form.Item>
        </Form>
      </Modal>
    </Space>
  );
}
