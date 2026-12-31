import {
  ApartmentOutlined,
  AppstoreOutlined,
  AuditOutlined,
  BarChartOutlined,
  BookOutlined,
  ChromeOutlined,
  DashboardOutlined,
  DeploymentUnitOutlined,
  FileSearchOutlined,
  MessageOutlined,
  PictureOutlined,
  ProfileOutlined,
  SlidersOutlined,
  SettingOutlined,
  SafetyCertificateOutlined,
  TeamOutlined
} from '@ant-design/icons';
import type { ReactNode } from 'react';

export interface NavItem {
  key: string;
  path: string;
  label: string;
  icon: ReactNode;
  permission?: string;
  desc?: string;
}

export interface NavGroup {
  key: string;
  label: string;
  icon: ReactNode;
  paths: string[];
}

export const NAV: NavItem[] = [
  { key: 'dashboard', path: '/', label: '首页仪表盘', icon: <DashboardOutlined />, permission: 'ais:dashboard:read', desc: '系统健康与业务总览' },
  { key: 'live-flow', path: '/live-flow', label: '实时流程大屏', icon: <DeploymentUnitOutlined />, permission: 'ais:flow:read', desc: '多账户流程、队列和步骤实时可视化' },
  { key: 'monitor', path: '/monitor', label: '状态监控', icon: <ChromeOutlined />, permission: 'ais:monitor:read', desc: '浏览器 / 1688 登录态体检与一键启停' },
  { key: 'campaigns', path: '/campaigns', label: '任务列表', icon: <ProfileOutlined />, permission: 'ais:task:read', desc: '比价任务的创建与推进' },
  { key: 'pricing-templates', path: '/pricing-templates', label: '比价配置方案', icon: <SlidersOutlined />, permission: 'ais:pricing_plan:read', desc: '可复用的业务参数模板' },
  { key: 'task-center', path: '/task-center', label: '任务监控中心', icon: <ApartmentOutlined />, permission: 'ais:task:read', desc: '全自动大流程与小步骤状态' },
  { key: 'logs', path: '/logs', label: '日志中心', icon: <FileSearchOutlined />, permission: 'ais:logs:read', desc: '排队中 / 执行中 / 历史任务与运行日志' },
  { key: 'compare', path: '/compare', label: '比价表', icon: <BarChartOutlined />, permission: 'ais:compare:read', desc: '页面价与真实报价对照' },
  { key: 'message-center', path: '/message-center', label: '消息中心', icon: <MessageOutlined />, permission: 'ais:customer:read', desc: '多账户实时会话与人工回复' },
  { key: 'customers', path: '/customers', label: '客户中心', icon: <MessageOutlined />, permission: 'ais:customer:read', desc: '客户台账与往来记录' },
  { key: 'customer-admin', path: '/customer-admin', label: '客户管理', icon: <TeamOutlined />, permission: 'ais:customer:manage', desc: '白名单 / 黑名单 / 终止追踪' },
  { key: 'images', path: '/images', label: '图片库', icon: <PictureOutlined />, permission: 'ais:image:read', desc: '产品图片与短语绑定' },
  { key: 'phrases', path: '/phrases', label: '快捷短语', icon: <AppstoreOutlined />, permission: 'ais:phrase:read', desc: '文字 + 图片 + 产品关键词的询价话术' },
  { key: 'knowledge', path: '/knowledge', label: '知识库', icon: <BookOutlined />, permission: 'ais:knowledge:read', desc: '固定回答 / 风险红线 / 报价解析规则' },
  { key: 'settings', path: '/settings', label: '参数设置', icon: <SettingOutlined />, permission: 'ais:settings:update', desc: '询价数量 / 预期价格 / 护栏' },
  { key: 'it-config', path: '/it-config', label: 'IT 配置中心', icon: <SafetyCertificateOutlined />, permission: 'ais:it_config:update', desc: '飞书机器人与群路由' },
  { key: 'audit', path: '/audit', label: '审计日志', icon: <AuditOutlined />, permission: 'ais:logs:read', desc: '访客访问与操作行为留痕' }
];

export const NAV_GROUPS: NavGroup[] = [
  {
    key: 'overview',
    label: '总览看板',
    icon: <DashboardOutlined />,
    paths: ['/', '/live-flow', '/monitor'],
  },
  {
    key: 'task',
    label: '任务管理',
    icon: <DeploymentUnitOutlined />,
    paths: ['/campaigns', '/task-center', '/logs'],
  },
  {
    key: 'business',
    label: '业务配置与数据',
    icon: <SlidersOutlined />,
    paths: ['/pricing-templates', '/compare'],
  },
  {
    key: 'customer',
    label: '客户与供应商',
    icon: <TeamOutlined />,
    paths: ['/message-center', '/customer-admin', '/customers'],
  },
  {
    key: 'assets',
    label: '素材资源',
    icon: <AppstoreOutlined />,
    paths: ['/images', '/phrases', '/knowledge'],
  },
  {
    key: 'system',
    label: '系统配置',
    icon: <SettingOutlined />,
    paths: ['/settings', '/it-config', '/audit'],
  },
];
