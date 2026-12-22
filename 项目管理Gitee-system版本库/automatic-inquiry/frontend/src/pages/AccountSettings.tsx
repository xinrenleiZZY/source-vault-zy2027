import { useMemo, useState } from 'react';
import {
  Avatar, Card, DatePicker, Descriptions, Empty, Form, Grid, Layout, Menu,
  Row, Col, Select, Space, Statistic, Switch, Table, Tag, Typography, message
} from 'antd';
import {
  BarChartOutlined, SettingOutlined, TeamOutlined, UserOutlined
} from '@ant-design/icons';
import { useQuery } from '@tanstack/react-query';
import { type Dayjs } from 'dayjs';

import { get } from '../api/client';
import { useAuth } from '../auth/AuthContext';
import { useAccountPreferences } from '../account/AccountPreferencesContext';
import { useI18n, type LanguagePreference } from '../i18n/I18nContext';
import type { AiCallTrace, AiModel, AiUsage } from '../api/types';
import { useThemeMode, type ThemePreference } from '../themeContext';
import { TIME_ZONE_OPTIONS, dayjsInTimeZone, fmtTime } from '../utils/format';

const { Sider, Content } = Layout;
const { RangePicker } = DatePicker;

type AccountTab = 'account' | 'usage' | 'general' | 'models';

const ROLE_KEYS: Record<string, string> = {
  admin: 'roleAdmin',
  gm: 'roleGm',
  user: 'roleUser',
};

const SOURCE_LABELS: Record<string, string> = {
  product_screen: '商品审核',
  quote_stage1: '报价解析 1',
  quote_stage1_evidence_repair: '报价证据修复',
  quote_stage2: '报价字段提取',
  quote_stage2_evidence_repair: '字段证据修复',
  compose_reply: '追问话术',
  session_compact: '会话压缩',
  connectivity_test: '连通性测试',
};

function fmtTokens(value?: number | null) {
  return Number(value || 0).toLocaleString();
}

function UserUsagePanel() {
  const { t } = useI18n();
  const [range, setRange] = useState<[Dayjs, Dayjs]>(() => {
    const now = dayjsInTimeZone();
    return [now.subtract(29, 'day').startOf('day'), now.endOf('day')];
  });
  const usage = useQuery({
    queryKey: ['account-usage', range[0].valueOf(), range[1].valueOf()],
    queryFn: () => get<AiUsage>('/api/account/usage', {
      frm: range[0].valueOf(),
      to: range[1].valueOf(),
      limit: 500,
    }),
  });
  const summary = usage.data?.summary;

  return (
    <Space direction="vertical" size={16} style={{ width: '100%' }}>
      <Space wrap>
        <Typography.Text strong>{t('selectRange')}</Typography.Text>
        <RangePicker
          value={range}
          allowClear={false}
          onChange={(value) => {
            if (value?.[0] && value?.[1]) setRange([value[0], value[1]]);
          }}
        />
      </Space>
      <Row gutter={[12, 12]}>
        {[
          [t('calls'), fmtTokens(summary?.calls)],
          [t('tokens'), fmtTokens(summary?.total_tokens)],
          [t('cost'), `¥ ${Number(summary?.estimated_cost || 0).toFixed(4)}`],
          [t('avgLatency'), `${fmtTokens(summary?.avg_elapsed_ms)} ms`],
        ].map(([label, value]) => (
          <Col xs={12} lg={6} key={label}>
            <Card size="small"><Statistic title={label} value={value} /></Card>
          </Col>
        ))}
      </Row>
      <Table<AiCallTrace>
        rowKey="id"
        size="small"
        loading={usage.isLoading}
        dataSource={usage.data?.items || []}
        locale={{ emptyText: <Empty description={t('noData')} /> }}
        scroll={{ x: 900 }}
        columns={[
          {
            title: t('time'),
            dataIndex: 'epoch',
            width: 165,
            render: (value: number) => fmtTime(value),
          },
          {
            title: t('provider'),
            dataIndex: 'provider_name',
            width: 130,
            render: (value: string, row: AiCallTrace) => value || String(row.provider_id || '-'),
          },
          { title: t('model'), dataIndex: 'model', width: 170 },
          {
            title: t('task'),
            width: 180,
            render: (_: unknown, row: AiCallTrace) => (
              <span>
                {SOURCE_LABELS[String(row.source)] || String(row.source || '-')}
                {row.campaign_id ? ` · #${row.campaign_id}` : ''}
              </span>
            ),
          },
          {
            title: t('tokens'),
            width: 150,
            render: (_: unknown, row: AiCallTrace) => (
              `${fmtTokens(Number(row.prompt_tokens || 0))} / ${fmtTokens(Number(row.completion_tokens || 0))}`
            ),
          },
          {
            title: t('cost'),
            dataIndex: 'estimated_cost',
            width: 110,
            render: (value: number | null) => value == null ? '-' : `¥ ${Number(value).toFixed(6)}`,
          },
          {
            title: t('status'),
            dataIndex: 'status',
            width: 90,
            render: (value: string) => (
              <Tag color={value === 'success' ? 'success' : 'error'}>{value}</Tag>
            ),
          },
        ]}
      />
    </Space>
  );
}

function GeneralPanel() {
  const { t } = useI18n();
  const { preferences, update } = useAccountPreferences();
  const { preference: themePreference, setPreference: setTheme } = useThemeMode();
  const { preference: languagePreference, setPreference: setLanguage } = useI18n();
  const [saving, setSaving] = useState(false);

  const save = async (patch: Partial<typeof preferences>) => {
    setSaving(true);
    try {
      await update(patch);
      message.success(t('saved'));
    } catch (error) {
      message.error(String((error as Error)?.message || error));
    } finally {
      setSaving(false);
    }
  };

  return (
    <Card title={t('general')} loading={saving}>
      <Form layout="horizontal" labelCol={{ flex: '180px' }} wrapperCol={{ flex: 1 }}>
        <Form.Item label={t('theme')}>
          <Select
            value={themePreference}
            options={[
              { value: 'system', label: t('themeSystem') },
              { value: 'light', label: t('themeLight') },
              { value: 'dark', label: t('themeDark') },
            ]}
            onChange={(value: ThemePreference) => {
              setTheme(value);
              void save({ theme: value });
            }}
          />
        </Form.Item>
        <Form.Item label={t('language')}>
          <Select
            value={languagePreference}
            options={[
              { value: 'system', label: t('languageSystem') },
              { value: 'zh-CN', label: '简体中文' },
              { value: 'en-US', label: 'English' },
              { value: 'ja-JP', label: '日本語' },
            ]}
            onChange={(value: LanguagePreference) => {
              setLanguage(value);
              void save({ language: value });
            }}
          />
        </Form.Item>
        <Form.Item
          label={t('timezone', '时区')}
          extra={t('timezoneHint', '项目中的日期和时间统一按此时区显示，默认北京时间。')}
        >
          <Select
            value={preferences.timezone}
            options={TIME_ZONE_OPTIONS.map((item) => ({
              value: item.value,
              label: item.value === 'Asia/Shanghai' ? t('timezoneBeijing', item.label) : item.label,
            }))}
            onChange={(value: string) => void save({ timezone: value })}
          />
        </Form.Item>
        <Form.Item
          label={t('taskNotifications')}
          extra={t('notificationHint')}
        >
          <Switch
            checked={preferences.task_notifications}
            onChange={(checked) => void save({ task_notifications: checked })}
          />
        </Form.Item>
        <Form.Item label={t('recentEventNotifications')}>
          <Switch
            checked={preferences.recent_event_notifications}
            onChange={(checked) => void save({ recent_event_notifications: checked })}
          />
        </Form.Item>
      </Form>
    </Card>
  );
}

function ModelsPanel() {
  const { t } = useI18n();
  const models = useQuery({
    queryKey: ['account-models'],
    queryFn: () => get<{ items: AiModel[] }>('/api/account/models'),
  });
  return (
    <Card title={t('models')}>
      <Typography.Paragraph type="secondary">{t('modelReadonly')}</Typography.Paragraph>
      <Table
        rowKey="id"
        size="small"
        loading={models.isLoading}
        pagination={false}
        dataSource={models.data?.items || []}
        scroll={{ x: 920 }}
        columns={[
          { title: t('model'), dataIndex: 'display_name', width: 180 },
          { title: t('provider'), dataIndex: 'provider_name', width: 150 },
          { title: 'Model ID', dataIndex: 'model_key', width: 210 },
          {
            title: t('default'),
            dataIndex: 'is_default',
            width: 90,
            render: (value: boolean) => value ? <Tag color="blue">{t('default')}</Tag> : '-',
          },
          {
            title: 'Capabilities',
            width: 150,
            render: (_: unknown, row: AiModel) => (
              <Space size={4}>
                {row.supports_vision ? <Tag color="cyan">{t('vision')}</Tag> : null}
                {row.supports_json ? <Tag color="purple">{t('json')}</Tag> : null}
              </Space>
            ),
          },
          {
            title: 'Context',
            dataIndex: 'context_window',
            width: 110,
            render: (value?: number | null) => value ? fmtTokens(value) : '-',
          },
          {
            title: t('price'),
            width: 190,
            render: (_: unknown, row: AiModel) => (
              row.input_price == null && row.output_price == null
                ? '-'
                : `${row.currency} ${row.input_price ?? '-'} / ${row.output_price ?? '-'}`
            ),
          },
        ]}
      />
    </Card>
  );
}

export default function AccountSettings() {
  const { t } = useI18n();
  const { user } = useAuth();
  const screens = Grid.useBreakpoint();
  const [tab, setTab] = useState<AccountTab>('account');
  const items = useMemo(() => [
    { key: 'account', icon: <UserOutlined />, label: t('account') },
    { key: 'usage', icon: <BarChartOutlined />, label: t('usage') },
    { key: 'general', icon: <SettingOutlined />, label: t('general') },
    { key: 'models', icon: <TeamOutlined />, label: t('models') },
  ], [t]);

  const accountPanel = (
    <Card title={t('profile')}>
      <Space direction="vertical" size={18} style={{ width: '100%' }}>
        <Space size={16}>
          <Avatar size={64} src={user?.avatar_url || undefined} icon={<UserOutlined />} />
          <div>
            <Typography.Title level={4} style={{ margin: 0 }}>
              {user?.display_name || user?.username}
            </Typography.Title>
            <Typography.Text type="secondary">{t('settingsAccountHint')}</Typography.Text>
          </div>
        </Space>
        <Descriptions bordered size="small" column={1}>
          <Descriptions.Item label={t('displayName')}>{user?.display_name || '-'}</Descriptions.Item>
          <Descriptions.Item label={t('username')}>{user?.username || '-'}</Descriptions.Item>
          <Descriptions.Item label={t('role')}>
            <Space wrap>
              {(user?.roles || []).map((role) => (
                <Tag key={role} color={role === 'admin' ? 'red' : role === 'gm' ? 'gold' : 'blue'}>
                  {t(ROLE_KEYS[role] || role, role)}
                </Tag>
              ))}
            </Space>
          </Descriptions.Item>
        </Descriptions>
      </Space>
    </Card>
  );

  const content = tab === 'account'
    ? accountPanel
    : tab === 'usage'
      ? <UserUsagePanel />
      : tab === 'general'
        ? <GeneralPanel />
        : <ModelsPanel />;

  return (
    <Card
      className="ais-card"
      title={t('accountSettings')}
      extra={<Typography.Text type="secondary">{t('accountSettingsDesc')}</Typography.Text>}
      styles={{ body: { padding: 0 } }}
    >
      <Layout style={{ background: 'transparent', minHeight: 560 }}>
        {screens.md !== false ? (
          <Sider width={210} style={{ background: 'transparent' }}>
            <Menu
              mode="inline"
              selectedKeys={[tab]}
              items={items}
              onClick={({ key }) => setTab(key as AccountTab)}
              style={{ background: 'transparent', borderInlineEnd: 0 }}
            />
          </Sider>
        ) : (
          <div style={{ padding: 12, overflowX: 'auto' }}>
            <Menu
              mode="horizontal"
              selectedKeys={[tab]}
              items={items}
              onClick={({ key }) => setTab(key as AccountTab)}
              style={{ minWidth: 480 }}
            />
          </div>
        )}
        <Content style={{ padding: 18 }}>{content}</Content>
      </Layout>
    </Card>
  );
}
