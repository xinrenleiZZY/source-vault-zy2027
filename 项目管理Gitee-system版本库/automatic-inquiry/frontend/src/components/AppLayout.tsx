import { Suspense, useEffect, useMemo, useState } from 'react';
import { Alert, Avatar, Badge, Button, Dropdown, Layout, Menu, Space, Tag, Tooltip, Typography } from 'antd';
import type { MenuProps } from 'antd';
import {
  FileTextOutlined,
  GlobalOutlined,
  LogoutOutlined,
  MenuFoldOutlined,
  MenuUnfoldOutlined,
  QuestionCircleOutlined,
  ReloadOutlined,
  SettingOutlined,
  UserOutlined
} from '@ant-design/icons';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { Link, Outlet, useLocation, useNavigate } from 'react-router-dom';

import { useAuth } from '../auth/AuthContext';
import { NAV, NAV_GROUPS } from '../nav';
import { get } from '../api/client';
import type { Job } from '../api/types';
import { useNotifications } from '../notifications/NotificationContext';
import { fmtTime } from '../utils/format';
import { jobCN } from '../utils/jobLabel';
import NotificationCenter from './NotificationCenter';
import VisitorAuditTracker from '../audit/VisitorAuditTracker';
import ThemeToggle from './ThemeToggle';
import { PageLoading } from './AppLoading';
import { useI18n } from '../i18n/I18nContext';
import { useThemeMode } from '../themeContext';

const { Sider, Header, Content } = Layout;

/* 只看 24 小时内的失败，避免历史失败一直挂在顶上 */
const ALERT_WINDOW_MS = 24 * 60 * 60 * 1000;

const ROLE_LABEL: Record<string, { text: string; color: string }> = {
  admin: { text: '管理员', color: 'red' },
  department_manager: { text: '主管', color: 'purple' },
  gm: { text: '管理经理', color: 'gold' },
  employee: { text: '员工', color: 'default' },
  super_admin: { text: '超级管理员', color: 'red' },
  position_it_information: { text: 'IT 信息化岗位', color: 'geekblue' },
  position_procurement: { text: '采购岗位', color: 'cyan' },
  user: { text: '普通用户', color: 'blue' }
};

const ROLE_I18N: Record<string, string> = {
  admin: 'roleAdmin',
  department_manager: 'roleDepartmentManager',
  gm: 'roleGm',
  position_procurement: 'roleProcurement',
  user: 'roleUser',
};

const NAV_TEXT: Record<string, { label: string; desc: string }> = {
  '/': { label: '首页仪表盘', desc: '系统健康与业务总览' },
  '/live-flow': { label: '实时流程大屏', desc: '多账户流程、队列和步骤实时可视化' },
  '/monitor': { label: '状态监控', desc: '浏览器 / 1688 登录态体检与一键启停' },
  '/campaigns': { label: '任务列表', desc: '比价任务的创建与推进' },
  '/pricing-templates': { label: '比价配置方案', desc: '可复用的业务参数模板' },
  '/task-center': { label: '任务监控中心', desc: '全自动大流程与小步骤状态' },
  '/logs': { label: '日志中心', desc: '排队中 / 执行中 / 历史任务与运行日志' },
  '/compare': { label: '比价表', desc: '页面价与真实报价对照' },
  '/message-center': { label: '消息中心', desc: '多账户实时会话与人工回复' },
  '/customers': { label: '客户中心', desc: '客户台账与往来记录' },
  '/customer-admin': { label: '客户管理', desc: '白名单 / 黑名单 / 终止追踪' },
  '/images': { label: '图片库', desc: '产品图片与短语绑定' },
  '/phrases': { label: '快捷短语', desc: '文字 + 图片 + 产品关键词的询价话术' },
  '/knowledge': { label: '知识库', desc: '固定回答 / 风险红线 / 报价解析规则' },
  '/settings': { label: '参数设置', desc: '询价数量 / 预期价格 / 护栏' },
  '/it-config': { label: 'IT 配置中心', desc: '飞书、AI 模型、路由与全局用量' },
  '/audit': { label: '审计日志', desc: '访客访问与操作行为统一留痕' },
  '/account/settings': { label: '账户设置', desc: '门户账户级偏好与用量' },
  '/help': { label: '帮助中心', desc: '系统使用教程与常见问题' },
  '/developer': { label: '开发者中心', desc: '开发者与系统信息' },
};

const NAV_KEYS: Record<string, string> = {
  '/': 'navDashboard',
  '/live-flow': 'navLiveFlow',
  '/monitor': 'navMonitor',
  '/campaigns': 'navCampaigns',
  '/pricing-templates': 'navPricing',
  '/task-center': 'navTaskCenter',
  '/logs': 'navLogs',
  '/compare': 'navCompare',
  '/message-center': '/message-center',
  '/customers': 'navCustomers',
  '/customer-admin': 'navCustomerAdmin',
  '/images': 'navImages',
  '/phrases': 'navPhrases',
  '/knowledge': 'navKnowledge',
  '/settings': 'navSettings',
  '/it-config': 'navITConfig',
  '/help': 'navHelp',
  '/developer': 'navDeveloper',
};

const NAV_DESC_KEYS: Record<string, string> = {
  '/': 'navDashboardDesc',
  '/live-flow': 'navLiveFlowDesc',
  '/monitor': 'navMonitorDesc',
  '/campaigns': 'navCampaignsDesc',
  '/pricing-templates': 'navPricingDesc',
  '/task-center': 'navTaskCenterDesc',
  '/logs': 'navLogsDesc',
  '/compare': 'navCompareDesc',
  '/message-center': '/message-center',
  '/customers': 'navCustomersDesc',
  '/customer-admin': 'navCustomerAdminDesc',
  '/images': 'navImagesDesc',
  '/phrases': 'navPhrasesDesc',
  '/knowledge': 'navKnowledgeDesc',
  '/settings': 'navSettingsDesc',
  '/it-config': 'navITConfigDesc',
};

function openGroupForPath(pathname: string): string[] {
  const activeGroup = NAV_GROUPS.find((group) =>
    group.paths.some((path) =>
      path === '/' ? pathname === '/' : pathname.startsWith(path)
    )
  );
  return activeGroup ? [`group:${activeGroup.key}`] : [];
}

interface NavConfig {
  version_label?: string;
  version_updated_at?: string;
  developer_url: string;
  developer_name: string;
  copyright: string;
}

export default function AppLayout() {
  const { user, logout, can } = useAuth();
  const { t, language } = useI18n();
  const { mode } = useThemeMode();
  const qc = useQueryClient();
  const location = useLocation();
  const navigate = useNavigate();
  const [collapsed, setCollapsed] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const [openKeys, setOpenKeys] = useState<string[]>(() => {
    const activeGroup = openGroupForPath(location.pathname);
    if (activeGroup.length) return activeGroup;
    try {
      const saved = JSON.parse(localStorage.getItem('ais:nav-open-groups') || '[]');
      if (Array.isArray(saved) && saved.length) return [String(saved[saved.length - 1])];
    } catch {
      /* ignore invalid local storage */
    }
    return [];
  });
  const { notify, acknowledge, isDismissed } = useNotifications();

  /* 失败告警：队列里任何作业失败都会在 jobs 表留 status=failed + error，
   * 这里全站顶部提示（同一份数据飞书群里也会收到一条卡片）。 */
  const failAlerts = useQuery({
    queryKey: ['job-alerts'],
    queryFn: () => get<{ items: Job[] }>('/api/jobs', { limit: 10, status: 'failed' }),
    refetchInterval: false,
    refetchOnWindowFocus: true,
    staleTime: 0
  });

  const failedInWindow = useMemo(() => {
    const now = Date.now();
    return (failAlerts.data?.items || []).filter(
      (job) => job.status === 'failed' && now - (job.finished_at || job.created_at || 0) < ALERT_WINDOW_MS
    );
  }, [failAlerts.data]);

  useEffect(() => {
    failedInWindow.forEach((job) => {
      notify({
        id: `job-failed:${job.id}`,
        type: 'error',
        title: `${jobCN(job.type)}执行失败`,
        description: String(job.error || '（没有错误文本）').split('\n')[0],
        createdAt: job.finished_at || job.created_at,
        href: `/logs?job=${job.id}`
      });
    });
  }, [failedInWindow, notify]);

  const recentFailed = useMemo(() => {
    return failedInWindow.filter(
      (job) => !isDismissed(`job-failed:${job.id}`)
    );
  }, [failedInWindow, isDismissed]);
  const newest = recentFailed[0];

  const dismissAlert = (id: string) => {
    acknowledge(`job-failed:${id}`);
  };

  /* 底部开发者入口 / 版权文案走配置，避免写死在页面里 */
  const cfg = useQuery({
    queryKey: ['auth-config'],
    queryFn: () => get<NavConfig>('/api/auth/config'),
    staleTime: 10 * 60 * 1000
  });

  const items: MenuProps['items'] = useMemo(
    () =>
      NAV_GROUPS.map((group) => ({
        type: 'submenu' as const,
        key: `group:${group.key}`,
        label: group.label,
        icon: group.icon,
        children: group.paths
          .map((path) => NAV.find((item) => item.path === path))
          .filter((item): item is NonNullable<typeof item> => !!item)
          .filter((item) => !item.permission || can(item.permission))
          .map((item) => ({
            key: item.path,
            icon: item.icon,
            label: t(NAV_KEYS[item.path] || item.path, NAV_TEXT[item.path]?.label || item.label),
          })),
      })).filter((group) => group.children.length > 0),
    [can, language, t]
  );

  useEffect(() => {
    setOpenKeys(openGroupForPath(location.pathname));
  }, [location.pathname]);

  useEffect(() => {
    localStorage.setItem('ais:nav-open-groups', JSON.stringify(openKeys));
  }, [openKeys]);

  const current = useMemo(() => {
    // 开发者中心不在侧边栏菜单里（它是底部入口），单独给个标题
    if (location.pathname === '/developer') {
      return { key: 'developer', path: '/developer', label: t('navDeveloper'), icon: null, desc: NAV_TEXT['/developer'].desc };
    }
    if (location.pathname === '/help') {
      return { key: 'help', path: '/help', label: t('navHelp'), icon: null, desc: NAV_TEXT['/help'].desc };
    }
    if (location.pathname === '/account/settings') {
      return {
        key: 'account-settings',
        path: '/account/settings',
        label: t('accountSettings'),
        icon: null,
        desc: t('accountSettingsDesc'),
      };
    }
    const exact = NAV.find((n) => n.path === location.pathname);
    if (exact) {
      const text = NAV_TEXT[exact.path];
      return {
        ...exact,
        label: t(NAV_KEYS[exact.path] || exact.path, text?.label || exact.label),
        desc: t(NAV_DESC_KEYS[exact.path] || '', text?.desc || exact.desc || ''),
      };
    }
    return NAV.find((n) => n.path !== '/' && location.pathname.startsWith(n.path));
  }, [location.pathname, t]);

  const selectedKey = current?.path || '/';
  const roles = user?.roles || [];
  const identities = Array.from(new Set([...roles, ...(user?.positions || [])]));
  const identityText = identities
    .map((identity) => t(ROLE_I18N[identity] || identity, (ROLE_LABEL[identity] || { text: identity }).text))
    .join(' / ') || t('noRole');

  const refreshAll = async () => {
    if (refreshing) return;
    setRefreshing(true);
    try {
      // 显式等待所有当前活跃查询真正重新请求完成，而不是只把缓存标脏。
      await qc.invalidateQueries();
    } finally {
      setRefreshing(false);
    }
  };

  return (
    <Layout className="ais-layout">
      <VisitorAuditTracker pageTitle={current?.label || '自动询价系统'} />
      <Sider
        width={236}
        collapsedWidth={0}
        collapsible
        collapsed={collapsed}
        onCollapse={setCollapsed}
        breakpoint="lg"
        trigger={null}
        className="ais-sider"
        style={{ height: '100vh' }}
      >
        <div className="ais-brand">
          <div className="ais-brand-logo">询</div>
          <div className="ais-brand-text">
            <b>自动询价系统</b>
            <Tooltip
              title={cfg.data?.version_updated_at
                ? `版本更新时间：${cfg.data.version_updated_at}`
                : undefined}
            >
              <span>
                Automatic Inquiry {cfg.data?.version_label || 'V2.5.1'}
                {cfg.data?.version_updated_at ? ` · ${cfg.data.version_updated_at}` : ''}
              </span>
            </Tooltip>
          </div>
        </div>

        <div className="ais-menu-wrap">
          <Menu
            theme={mode === 'dark' ? 'dark' : 'light'}
            mode="inline"
            selectedKeys={[selectedKey]}
            openKeys={openKeys}
            onOpenChange={(keys) => {
              const next = Array.from(new Set(
                keys.map(String).filter((key) => key.startsWith('group:'))
              ));
              const newlyOpened = next.find((key) => !openKeys.includes(key));
              setOpenKeys(
                newlyOpened ? [newlyOpened] : next.length ? [next[next.length - 1]] : []
              );
            }}
            items={items}
            onClick={({ key }) => {
              const path = String(key);
              navigate(path);
              const clickedGroup = NAV_GROUPS.find((group) => group.paths.includes(path));
              setOpenKeys(clickedGroup ? [`group:${clickedGroup.key}`] : []);
            }}
            style={{ borderInlineEnd: 'none', background: 'transparent', marginTop: 8 }}
          />
        </div>

        <div className="ais-sider-foot">
          <a className="ais-dev-link" href="/api-docs.html" target="_blank" rel="noopener">
            <code>{'{ }'}</code> API 文档
          </a>
          <Link className="ais-dev-link" to="/developer">
            <code>{'</>'}</code> {cfg.data?.developer_name || 'IT · HZX-钟元'}
          </Link>
          <div className="ais-copy">{cfg.data?.copyright || '© IT · 汇挚鑫企业应用门户'}</div>
        </div>
      </Sider>

      {!collapsed ? (
        <button
          type="button"
          className="ais-sider-backdrop"
          aria-label="关闭菜单"
          onClick={() => setCollapsed(true)}
        />
      ) : null}

      <Layout className="ais-main" style={{ marginLeft: collapsed ? 0 : 236 }}>
        <Header className="ais-header">
          <Space size={12}>
            <span
              onClick={() => setCollapsed((v) => !v)}
              style={{ fontSize: 17, color: 'var(--ink-soft)', cursor: 'pointer', lineHeight: 1 }}
              title={collapsed ? t('expandMenu') : t('collapseMenu')}
            >
              {collapsed ? <MenuUnfoldOutlined /> : <MenuFoldOutlined />}
            </span>
            <div>
              <span className="ais-header-title">{current?.label || '自动询价系统'}</span>
              <span className="ais-header-sub">{current?.desc || ''}</span>
            </div>
          </Space>
          <div className="ais-header-actions" style={{ display: 'flex', alignItems: 'center', gap: 14 }}>
            <NotificationCenter />
            <Tooltip title={t('refresh')}>
              <Button
                type="text"
                shape="circle"
                loading={refreshing}
                icon={<ReloadOutlined />}
                onClick={() => void refreshAll()}
                style={{ color: 'var(--ink-soft)' }}
                aria-label={t('refresh')}
              />
            </Tooltip>
            <ThemeToggle />
            <Badge dot color="#18a058" offset={[-2, 26]} className="ais-account-badge">
              <Dropdown
                overlayClassName="ais-user-dropdown"
                overlayStyle={{ minWidth: 204, maxWidth: 236 }}
                menu={{
                  items: [
                    { key: 'who', label: <span style={{ color: 'var(--ink-muted)' }}>{t('loggedIn')}</span>, disabled: true },
                    { type: 'divider' },
                    {
                      key: 'account-settings',
                      icon: <SettingOutlined />,
                      label: t('settings'),
                      onClick: () => navigate('/account/settings')
                    },
                    {
                      key: 'help',
                      icon: <QuestionCircleOutlined />,
                      label: t('help'),
                      onClick: () => navigate('/help')
                    },
                    {
                      key: 'api-docs',
                      icon: <FileTextOutlined />,
                      label: t('apiDocs'),
                      onClick: () => window.open('/api-docs.html', '_blank', 'noopener')
                    },
                    {
                      key: 'portal-home',
                      icon: <GlobalOutlined />,
                      label: t('portalHome'),
                      onClick: () => window.open('http://192.168.40.194:6680/', '_blank', 'noopener')
                    },
                    { type: 'divider' },
                    { key: 'logout', icon: <LogoutOutlined />, label: t('logout'), onClick: () => void logout() }
                  ]
                }}
              >
                <div
                  className="ais-account-trigger"
                  title={`${user?.display_name || user?.username || ''} · ${identityText}`}
                  aria-label="账户菜单"
                >
                  <Avatar size={30} src={user?.avatar_url || undefined} icon={<UserOutlined />} style={{ background: '#3b6fe0' }} />
                  <div className="ais-account-meta">
                    <div className="ais-account-name">{user?.display_name || user?.username}</div>
                    <div className="ais-account-roles">{identityText}</div>
                  </div>
                </div>
              </Dropdown>
            </Badge>
            {roles.includes('admin') ? <Tag color="red">ADMIN</Tag> : null}
          </div>
        </Header>

        {newest ? (
          <Alert
            banner
            type="error"
            showIcon
            style={{ borderRadius: 0 }}
            message={
              <Space size={10} wrap>
                <b>{recentFailed.length} 个作业执行失败</b>
                <Typography.Text style={{ fontSize: 12.5 }}>
                  最新：{jobCN(newest.type)} · {fmtTime(newest.finished_at || newest.created_at)}
                  {newest.created_by ? ` · 发起人 ${newest.created_by}` : ''}
                </Typography.Text>
              </Space>
            }
            description={
              <Space direction="vertical" size={8} style={{ width: '100%' }}>
                <Typography.Text style={{ fontSize: 12.5 }} ellipsis={{ tooltip: newest.error || '' }}>
                  {String(newest.error || '（没有错误文本）').split('\n')[0]}
                </Typography.Text>
                <Space size={8} wrap>
                  <Button size="small" danger onClick={() => navigate(`/logs?job=${newest.id}`)}>
                    查看详情
                  </Button>
                  {recentFailed.length > 1 ? (
                    <Button size="small" onClick={() => navigate('/logs')}>
                      全部 {recentFailed.length} 条
                    </Button>
                  ) : null}
                  <Button size="small" onClick={() => dismissAlert(newest.id)}>
                    我知道了
                  </Button>
                  <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                    失败按配置同步推送到飞书群
                  </Typography.Text>
                </Space>
              </Space>
            }
          />
        ) : null}

        <Content className="ais-content">
          <Suspense fallback={<PageLoading />}>
            <Outlet />
          </Suspense>
          <Typography.Paragraph style={{ textAlign: 'center', color: 'var(--ink-subtle)', fontSize: 12, marginTop: 26, marginBottom: 0 }}>
            自动询价系统 · 接口层由 FastAPI 承载，浏览器动作经单队列串行下发给冻结的 Node 功能区块
          </Typography.Paragraph>
        </Content>
      </Layout>
    </Layout>
  );
}
