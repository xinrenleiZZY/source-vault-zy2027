import { useEffect, useMemo, useRef, useState } from 'react';
import {
  Alert,
  AutoComplete,
  Button,
  Card,
  Collapse,
  Col,
  Descriptions,
  Divider,
  Dropdown,
  Form,
  Grid,
  InputNumber,
  Image,
  Input,
  Modal,
  Pagination,
  Popconfirm,
  Progress,
  Switch,
  Row,
  Select,
  Space,
  Table,
  Tag,
  Tooltip,
  Typography,
  message
} from 'antd';
import {
  ApartmentOutlined,
  CopyOutlined,
  DownloadOutlined,
  EditOutlined,
  EyeOutlined,
  InboxOutlined,
  MoreOutlined,
  PauseCircleOutlined,
  PlayCircleOutlined,
  PlusOutlined,
  ReloadOutlined,
  RocketOutlined,
  SearchOutlined,
  SendOutlined,
  StopOutlined,
} from '@ant-design/icons';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useNavigate } from 'react-router-dom';

import { del, detailOf, get, post, put } from '../api/client';
import type { Campaign, Job, LibraryImage, Phrase, PricingTemplate, Settings } from '../api/types';
import { useAuth } from '../auth/AuthContext';
import { fmtTime, stageLabel, statusLabel } from '../utils/format';
import { useJobRunner } from '../components/JobRunner';
import TableHorizontalScrollbar from '../components/TableHorizontalScrollbar';
import { useNotifications } from '../notifications/NotificationContext';
import { portalOperatorName, taskFullCode, taskShortCode } from '../utils/taskCode';
import { useFixedText } from '../i18n/fixedText';

const imgUrl = (p?: string | null) => (p ? `/api/library/file?path=${encodeURIComponent(p)}` : '');
const SEND_NOTICE_ID = 'campaign-real-send-warning';
const SEND_NOTICE_DESCRIPTION = '当前统一使用「全自动比价」：按任务选择的搜索方式获取客户、AI 审核、联系并真实发送询价文字与图片，随后自动采集回复、解析报价和追问。任务列表只保留「全自动比价 / 查看 / 终止」三个主操作；暂停、编辑、复制和归档位于「更多」。终止会取消任务中心当前流程并暂停任务。';

type AutoJobResponse = {
  job: Job;
  already_queued?: boolean;
  queue?: { account_id?: string; depth?: number; position?: number | null };
};
const PAGE_SIZE_OPTIONS = [5, 10, 20, 50];
const ACTIVE_CAMPAIGN_STATUSES = new Set(['running', 'collecting']);
const ACTIVE_CAMPAIGN_POLL_MS = 15_000;
const IDLE_CAMPAIGN_POLL_MS = 2 * 60_000;
const STATUS_OPTIONS = [
  { value: 'running', label: '任务已启用' },
  { value: 'paused', label: '已暂停' },
  { value: 'draft', label: '草稿' },
  { value: 'stopped', label: '已停止' },
  { value: 'done', label: '已完成' },
  { value: 'archived', label: '已归档' }
];
const CAMPAIGN_PARAM_KEYS = [
  'send_mode',
  'inquiry_count',
  'slice_per_round',
  'expected_price',
  'expected_price_note',
  'max_followups',
  'duration_sec',
  'reply_timeout_sec',
] as const;
const FEISHU_STATUS_TEXT: Record<string, string> = {
  queued: '等待发送',
  sending: '发送中',
  retry: '失败，等待自动重试',
  success: '发送成功',
  partial: '部分发送成功',
  failed: '发送失败',
};

export default function Campaigns() {
  const tf = useFixedText();
  const qc = useQueryClient();
  const navigate = useNavigate();
  const { user } = useAuth();
  const { notifications, notify, acknowledge, isDismissed } = useNotifications();
  const [form] = Form.useForm();
  const [open, setOpen] = useState(false);
  const [copySource, setCopySource] = useState<Campaign | null>(null);
  const [editOpen, setEditOpen] = useState(false);
  const [editingCampaign, setEditingCampaign] = useState<Campaign | null>(null);
  const [editForm] = Form.useForm<{ name: string; note?: string }>();
  const [detail, setDetail] = useState<Campaign | null>(null);
  const [autoOpen, setAutoOpen] = useState(false);
  const [autoCampaign, setAutoCampaign] = useState<Campaign | null>(null);
  const [autoMode, setAutoMode] = useState<'auto' | 'full'>('auto');
  const [autoSubmitting, setAutoSubmitting] = useState(false);
  const [feishuPushing, setFeishuPushing] = useState<number | null>(null);
  const [refreshingList, setRefreshingList] = useState(false);
  const [tabsEnforcing, setTabsEnforcing] = useState(false);
  const [autoForm] = Form.useForm();
  /* 任务列表默认隐藏已归档（归档 = 任务结束，只读留档）；勾上才显示 */
  const [showArchived, setShowArchived] = useState(false);
  const [keyword, setKeyword] = useState('');
  const [statusFilter, setStatusFilter] = useState<string | undefined>();
  const [sortBy, setSortBy] = useState('id_desc');
  const [accountFilter, setAccountFilter] = useState<string | undefined>();
  const [creatorFilter, setCreatorFilter] = useState<string | undefined>();
  const [pageSize, setPageSize] = useState(10);
  const [page, setPage] = useState(1);
  const listScrollRef = useRef<HTMLDivElement>(null);
  const feishuPushLock = useRef(false);
  const runner = useJobRunner();
  const screens = Grid.useBreakpoint();
  const isMobile = screens.md === false;

  useEffect(() => {
    notify({
      id: SEND_NOTICE_ID,
      type: 'warning',
      title: '启动任务会真实对外发送',
      description: SEND_NOTICE_DESCRIPTION,
      href: '/settings'
    });
  }, [notify]);
  const showSendNotice = !isDismissed(SEND_NOTICE_ID) && !notifications.some(
    (item) => item.id === SEND_NOTICE_ID && item.acknowledged
  );

  const campaigns = useQuery({
    queryKey: [
      'campaigns', 'admin-list', showArchived, sortBy, keyword,
      statusFilter, accountFilter, creatorFilter, page, pageSize
    ],
    queryFn: () => get<{ items: Campaign[]; total: number }>('/api/campaigns', {
      include_archived: showArchived,
      sort: sortBy,
      page,
      page_size: pageSize,
      keyword: keyword.trim() || undefined,
      status: statusFilter,
      account_id: accountFilter,
      created_by: creatorFilter,
    }),
    refetchInterval: (query) => {
      const rows = (query.state.data as { items: Campaign[] } | undefined)?.items || [];
      return rows.some((item) => ACTIVE_CAMPAIGN_STATUSES.has(String(item.status || '')))
        ? ACTIVE_CAMPAIGN_POLL_MS
        : IDLE_CAMPAIGN_POLL_MS;
    }
  });
  const latestFeishuDelivery = useQuery({
    queryKey: ['campaign-feishu-delivery', detail?.id],
    queryFn: () => get<{ latest: {
      status?: string;
      attempts?: number;
      card_sent?: boolean;
      file_sent?: boolean | null;
      last_error?: string;
    } | null }>(`/api/campaigns/${detail?.id}/feishu-deliveries`),
    enabled: !!detail?.id,
    refetchInterval: (query) => {
      const status = query.state.data?.latest?.status;
      return status === 'queued' || status === 'sending' || status === 'retry' ? 3000 : false;
    },
  });
  const phrases = useQuery({ queryKey: ['phrases'], queryFn: () => get<{ items: Phrase[] }>('/api/phrases') });
  const pricingTemplates = useQuery({
    queryKey: ['pricing-templates'],
    queryFn: () => get<{ items: PricingTemplate[]; total: number; max: number }>('/api/pricing-templates')
  });
  const feishuData = useQuery({
    queryKey: ['it-feishu-config'],
    queryFn: () => get<{
      apps: Array<{ app_id: string; name: string; enabled: boolean }>;
      groups: Array<{ chat_id: string; name: string; enabled: boolean }>;
      config: { default_chat_id: string };
    }>('/api/it/feishu'),
    staleTime: 30_000
  });
  const feishuAppOptions = (feishuData.data?.apps || [])
    .filter((item) => item.enabled)
    .map((item) => ({ value: item.app_id, label: `${item.name} · ${item.app_id}` }));
  const feishuChatOptions = (feishuData.data?.groups || [])
    .filter((item) => item.enabled)
    .map((item) => ({ value: item.chat_id, label: `${item.name} · ${item.chat_id}` }));
  const images = useQuery({
    queryKey: ['library-images'],
    queryFn: () => get<{ items: LibraryImage[] }>('/api/library/images')
  });
  const settings = useQuery({ queryKey: ['settings'], queryFn: () => get<{ settings: Settings }>('/api/settings') });
  const browserAccounts = useQuery({
    queryKey: ['browser-accounts-basic'],
    queryFn: () => get<{
      items: Array<{
        id: string;
        name: string;
        cdp_port: number;
        username: string;
        using_fallback_credentials: boolean;
      }>;
    }>('/api/browser/accounts/basic'),
    staleTime: 5 * 60_000
  });
  const formImage = Form.useWatch('image', form);
  const formSearchMode = Form.useWatch('search_mode', form) || 'image_keyword';
  const selectedTemplateId = Form.useWatch('template_id', form);
  const selectedTemplate = (pricingTemplates.data?.items || []).find(
    (item) => item.id === selectedTemplateId
  );
  const autoTemplateId = Form.useWatch('template_id', autoForm);
  const autoTemplate = (pricingTemplates.data?.items || []).find(
    (item) => item.id === autoTemplateId
  );
  const phraseMap = useMemo(
    () => new Map((phrases.data?.items || []).map((phrase) => [phrase.id, phrase])),
    [phrases.data]
  );
  const historyNameOptions = useMemo(() => {
    const names = new Set(
      (campaigns.data?.items || [])
        .map((item) => item.name.trim())
        .filter(Boolean)
    );
    return Array.from(names)
      .sort((a, b) => a.localeCompare(b, 'zh-CN'))
      .map((value) => ({ value }));
  }, [campaigns.data]);
  const campaignPhraseLabel = (campaign: Campaign) => {
    const phrase = campaign.phrase_id ? phraseMap.get(campaign.phrase_id) : undefined;
    return campaign.phrase_text || phrase?.text || phrase?.name || campaign.phrase_id || '';
  };
  const campaignAccountLabel = (campaign: Campaign) =>
    `${campaign.account_name || campaign.account_id || '账户 NO1'} · ${campaign.account_port || 6901}`;
  const accountOptions = useMemo(() => {
    const names = new Map<string, string>();
    for (const item of browserAccounts.data?.items || []) {
      names.set(item.id, `${item.name} · ${item.cdp_port}`);
    }
    for (const campaign of campaigns.data?.items || []) {
      if (campaign.account_id && !names.has(campaign.account_id)) {
        names.set(
          campaign.account_id,
          `${campaign.account_name || campaign.account_id} · ${campaign.account_port || '-'}`
        );
      }
    }
    return Array.from(names, ([value, label]) => ({ value, label }));
  }, [browserAccounts.data, campaigns.data]);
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
  const phraseTooltip = (campaign: Campaign) => (
    <div className="campaign-phrase-tooltip-content">
      <b>{campaign.phrase_id ? '询价短语' : '未绑定短语'}</b>
      <span>{campaign.phrase_id ? campaignPhraseLabel(campaign) : '该任务没有绑定询价短语'}</span>
      <small>
        {campaign.search_mode === 'keyword'
          ? `关键词搜索：${campaign.search_keyword || '-'}`
          : `imageId：${campaign.image_id || '未搜图'}`}
      </small>
    </div>
  );
  const filteredTotal = campaigns.data?.total || 0;
  const currentPage = Math.min(page, Math.max(1, Math.ceil(filteredTotal / pageSize)));
  const pagedCampaigns = campaigns.data?.items || [];
  const hasFilters = Boolean(keyword.trim() || statusFilter || accountFilter || creatorFilter);

  useEffect(() => {
    setPage(1);
  }, [accountFilter, creatorFilter, keyword, sortBy, statusFilter, showArchived]);

  useEffect(() => {
    if (user?.username) setCreatorFilter(user.username);
  }, [user?.username]);

  useEffect(() => {
    if (page !== currentPage) setPage(currentPage);
  }, [currentPage, page]);

  useEffect(() => {
    if (!showArchived && statusFilter === 'archived') setStatusFilter(undefined);
  }, [showArchived, statusFilter]);

  const applyTemplate = (templateId?: number) => {
    const template = (pricingTemplates.data?.items || []).find((item) => item.id === templateId);
    form.setFieldValue('search_mode', template?.search_mode || 'image_keyword');
    form.setFieldValue('params', template ? {
      send_mode: template.send_mode,
      inquiry_count: template.inquiry_count,
      slice_per_round: template.slice_per_round,
      expected_price: template.expected_price,
      expected_price_note: template.expected_price_note || '',
      max_followups: template.max_followups,
      duration_sec: template.duration_sec,
      reply_timeout_sec: template.reply_timeout_sec
    } : undefined);
    form.setFieldValue('feishu_app_id', template?.feishu_app_id || undefined);
    form.setFieldValue(
      'feishu_chat_id',
      template?.feishu_chat_id ? [template.feishu_chat_id] : undefined
    );
  };
  /* 选中带配图的快捷短语时，产品图片直接用它的配图；也可手动选图覆盖 */
  const onPhraseChange = (phraseId?: string) => {
    const phrase = (phrases.data?.items || []).find((p) => p.id === phraseId);
    if (phrase?.keyword && !form.getFieldValue('search_keyword')) {
      form.setFieldValue('search_keyword', phrase.keyword);
    }
    if (phrase?.image) {
      const norm = (v: string) => v.replace(/\\/g, '/').toLowerCase();
      const phraseImage = norm(phrase.image);
      const file = phraseImage.split('/').pop();
      /* 短语库里可能存相对路径，统一映射成图片库里同名的绝对路径，下拉框才能正常回显 */
      const libImage = (images.data?.items || []).find((i) => {
        const p = norm(i.path);
        return p === phraseImage || p.endsWith('/' + phraseImage) || norm(i.fileName) === file;
      });
      form.setFieldValue('image', libImage?.path || phrase.image);
      void form.validateFields(['image']).catch(() => undefined);
    }
  };

  useEffect(() => {
    const h = () => void qc.invalidateQueries();
    window.addEventListener('ais:refresh', h);
    return () => window.removeEventListener('ais:refresh', h);
  }, [qc]);

  const doJob = async (fn: () => Promise<{ job: Job }>, label: string) => {
    try {
      const { job } = await fn();
      message.info(`${label}已进入队列`);
      runner.start(job.id);
    } catch (e) {
      message.error(detailOf(e));
    }
  };

  const launch = (c: Campaign) =>
    Modal.confirm({
      title: `启动任务《${c.name}》`,
      content: (
        <div style={{ fontSize: 13, lineHeight: 1.9 }}>
          将按参数设置里的「询价客户数量」= <b>{settings.data?.settings.inquiry_count ?? 10}</b> 家执行：
          <br />
          ① <b>AI 统一理解任务需求，核对产品图、询价短语、关键词和任务信息，不通过则阻止启动</b>
          <br />
          ② {c.search_mode === 'keyword'
            ? `1688 首页关键词搜索「${c.search_keyword || '-'}」`
            : '以图搜图（带产品关键词）'}
          → ③ <b>AI 按商品名称审核是否同品类，不符合跳过</b>
          → ④ 逐个打开符合项会话并 <b style={{ color: '#e5534b' }}>真实发送询价短语 + 图片</b>
          <br />
          <span style={{ color: 'var(--ink-muted)' }}>这是真实对外发送，商家会收到消息。</span>
        </div>
      ),
      okText: '确认执行',
      okButtonProps: { danger: true },
      cancelText: '取消',
      onOk: () => doJob(() => post<{ job: Job }>(`/api/campaigns/${c.id}/launch`, { yes: true }), '启动')
    });

  const collect = (c: Campaign) =>
    doJob(() => post<{ job: Job }>(`/api/campaigns/${c.id}/collect`, {}), '采集');
  const advance = (c: Campaign) => doJob(() => post<{ job: Job }>(`/api/campaigns/${c.id}/advance`, {}), '推进');
  /* 补分析：拿库里的入站文本补调一次 DeepSeek，判「做不了」就落放弃、停止追问 */
  const audit = (c: Campaign) =>
    doJob(() => post<{ job: Job }>(`/api/campaigns/${c.id}/audit-replies`, { limit: 200 }), '补分析');
  const resend = (c: Campaign) =>
    doJob(() => post<{ job: Job }>(`/api/campaigns/${c.id}/resend`, {}), '补发询价短语');
  const confirmResend = (c: Campaign) =>
    Modal.confirm({
      title: `补发任务《${c.name}》的询价短语？`,
      content: '只补发给「已联系但短语未发全」的商家，会真实发送文字和图片。',
      okText: '确认补发',
      okButtonProps: { danger: true },
      cancelText: '取消',
      onOk: () => resend(c)
    });

  const openAuto = (c: Campaign, mode: 'auto' | 'full' = 'auto') => {
    const effective = c.params_effective || {};
    const storedTemplateId = Number(c.template_id || 0) || undefined;
    const matchedTemplateId = (pricingTemplates.data?.items || []).find((template) => (
      template.send_mode === effective.send_mode
      && Number(template.inquiry_count) === Number(effective.inquiry_count)
      && Number(template.slice_per_round) === Number(effective.slice_per_round)
      && Number(template.expected_price ?? 0) === Number(effective.expected_price ?? 0)
      && Number(template.max_followups) === Number(effective.max_followups)
      && Number(template.duration_sec) === Number(effective.duration_sec)
      && Number(template.reply_timeout_sec) === Number(effective.reply_timeout_sec)
    ))?.id;
    setAutoMode(mode);
    setAutoCampaign(c);
    autoForm.setFieldsValue({
      template_id: storedTemplateId ?? matchedTemplateId,
      mode: undefined,
      duration_min: Math.round((Number(effective.duration_sec || 0) / 60) * 100) / 100,
      timeout_sec: Number(effective.reply_timeout_sec || 60),
      max_followups: Number(effective.max_followups ?? 5),
      followup_text: '',
      ensure_sent: true,
      stop_when_complete: true,
      send_table: false,
      table_target: '',
      // 全自动比价专用
      limit: mode === 'full' ? Number(effective.inquiry_count ?? settings.data?.settings.inquiry_count ?? 10) : undefined,
      send_feishu: true,
      feishu_file: true,
      feishu_app_id: c.feishu_app_id || '',
      feishu_chat_id: c.feishu_chat_id ? [c.feishu_chat_id] : []
    });
    setAutoOpen(true);
  };

  const applyAutoTemplate = (templateId?: number) => {
    const template = (pricingTemplates.data?.items || []).find((item) => item.id === templateId);
    if (!template) {
      autoForm.setFieldsValue({ template_id: undefined });
      return;
    }
    autoForm.setFieldsValue({
      limit: template.inquiry_count,
      mode: template.send_mode,
      max_followups: template.max_followups,
      duration_min: Math.round((Number(template.duration_sec || 0) / 60) * 100) / 100,
      timeout_sec: template.reply_timeout_sec,
      feishu_app_id: template.feishu_app_id || undefined,
      feishu_chat_id: template.feishu_chat_id ? [template.feishu_chat_id] : []
    });
  };

  const submitAuto = async (values: Record<string, unknown>) => {
    if (!autoCampaign) return;
    const common = {
      template_id: values.template_id ?? null,
      mode: values.mode || null,
      duration_sec: Math.round(Number(values.duration_min || 0) * 60),
      wait_sec: 0,
      reply_timeout_sec: values.timeout_sec ?? 60,
      max_followups: Math.min(5, Number(values.max_followups ?? 5)),
      slice: null,
      followup_text: values.followup_text || '',
      ensure_sent: !!values.ensure_sent,
      stop_when_complete: true,
      send_table: !!values.send_table,
      table_target: values.table_target || '',
      feishu_app_id: values.feishu_app_id || '',
      feishu_chat_id: Array.isArray(values.feishu_chat_id)
        ? String(values.feishu_chat_id[0] || '')
        : String(values.feishu_chat_id || '')
    };
    setAutoSubmitting(true);
    try {
      const response =
        autoMode === 'full'
          ? await post<AutoJobResponse>(`/api/campaigns/${autoCampaign.id}/fullauto`, {
              ...common,
              limit: values.limit ?? null,
              yes: true,
              send_feishu: !!values.send_feishu,
              feishu_file: !!values.feishu_file,
              feishu_app_id: common.feishu_app_id,
              feishu_chat_id: common.feishu_chat_id
            })
          : await post<AutoJobResponse>(`/api/campaigns/${autoCampaign.id}/autocollect`, common);
      const job = response.job;
      if (autoMode === 'full') {
        const queue = response.queue;
        const account = queue?.account_id || autoCampaign.account_name || autoCampaign.account_id || '';
        const depth = Number(queue?.depth || 0);
        const position = Number(queue?.position || depth || 0);
        message.info(
          response.already_queued
            ? `该任务已在 ${account} 队列中，前方还有 ${Math.max(0, depth - 1)} 个作业`
            : `已进入 ${account} 队列，当前排在第 ${Math.max(1, position)} 位`
        );
      } else {
        message.info('自动采集已进入队列');
      }
      setAutoOpen(false);
      runner.start(job.id);
      void qc.invalidateQueries({ queryKey: ['campaigns'] });
    } catch (e) {
      message.error(detailOf(e));
    } finally {
      setAutoSubmitting(false);
    }
  };

  const pushFeishu = async (c: Campaign) => {
    if (feishuPushLock.current || feishuPushing === c.id) return;
    feishuPushLock.current = true;
    setFeishuPushing(c.id);
    try {
      const r = await post<{
        ok?: boolean;
        card_sent?: boolean;
        file_sent?: boolean | null;
        error?: string;
        delivery_status?: string;
        delivery?: { status?: string };
      }>(
        `/api/campaigns/${c.id}/feishu`,
        { send_file: true, only_failed: true }
      );
      if (r.ok) message.success('已补发飞书：比价表总结 + 比价表文件');
      else if ((r.delivery_status || r.delivery?.status) === 'retry') {
        message.warning(`首次发送未完成，已自动安排重试：${r.error || '临时网络或飞书服务异常'}`);
      } else if ((r.delivery_status || r.delivery?.status) === 'partial') {
        message.warning(`飞书仅部分发送成功，可再次补发失败部分：${r.error || '请查看投递状态'}`);
      } else message.error(`飞书补发失败：${r.error || '请检查机器人权限和群配置'}`);
    } catch (e) {
      message.error(detailOf(e));
    } finally {
      feishuPushLock.current = false;
      setFeishuPushing(null);
      void qc.invalidateQueries({ queryKey: ['campaign-feishu-delivery', c.id] });
    }
  };

  const toggle = async (c: Campaign) => {
    const next = c.status === 'running' ? 'paused' : 'running';
    try {
      await put(`/api/campaigns/${c.id}`, { status: next });
      message.success(next === 'running' ? '已恢复' : '已暂停');
      void qc.invalidateQueries({ queryKey: ['campaigns'] });
    } catch (e) {
      message.error(detailOf(e));
    }
  };

  const terminateActiveFlow = async (c: Campaign) => {
    if (!c.active_flow_id) {
      message.warning('当前没有正在运行的全自动流程');
      return;
    }
    try {
      const r = await post<{
        note?: string;
        canceled_steps?: number;
        campaign_error?: string;
      }>(`/api/flows/runs/${c.active_flow_id}/terminate`, {});
      if (r.campaign_error) {
        message.warning(`流程已终止，但任务暂停失败：${r.campaign_error}`);
      } else {
        message.success(
          r.note || `当前流程已终止，取消 ${r.canceled_steps || 0} 个待执行步骤，任务已暂停`,
        );
      }
      void qc.invalidateQueries({ queryKey: ['campaigns'] });
      void qc.invalidateQueries({ queryKey: ['flow-runs'] });
    } catch (e) {
      message.error(detailOf(e));
    }
  };

  const archive = async (c: Campaign) => {
    try {
      const r = await del<{ csv_name?: string; csv_error?: string }>(`/api/campaigns/${c.id}`);
      message.success(
        r?.csv_name ? `已归档，最终比价表已导出：${r.csv_name}` : '已归档（比价表导出失败，可在比价表页手动导出）'
      );
      void qc.invalidateQueries({ queryKey: ['campaigns'] });
    } catch (e) {
      message.error(detailOf(e));
    }
  };

  /* 取消归档：回到「已暂停」，不会自动开跑 */
  const unarchive = async (c: Campaign) => {
    try {
      await post(`/api/campaigns/${c.id}/unarchive`, {});
      message.success('已取消归档（状态：已暂停）');
      void qc.invalidateQueries({ queryKey: ['campaigns'] });
    } catch (e) {
      message.error(detailOf(e));
    }
  };

  const openDetail = async (c: Campaign) => {
    try {
      setDetail(await get<Campaign>(`/api/campaigns/${c.id}`));
    } catch (e) {
      message.error(detailOf(e));
    }
  };

  const openNewTask = () => {
    setCopySource(null);
    form.resetFields();
    form.setFieldsValue({ search_mode: 'image_keyword' });
    setOpen(true);
  };

  const openCopyTask = (campaign: Campaign) => {
    const effective = campaign.params_effective || {};
    const params = Object.fromEntries(
      CAMPAIGN_PARAM_KEYS
        .filter((key) => effective[key] !== undefined)
        .map((key) => [key, effective[key]]),
    );
    setCopySource(campaign);
    form.resetFields();
    form.setFieldsValue({
      name: `${campaign.name}（副本）`,
      account_id: campaign.account_id,
      template_id: campaign.template_id ?? undefined,
      search_mode: campaign.search_mode || 'image_keyword',
      search_keyword: campaign.search_keyword || '',
      phrase_id: campaign.phrase_id || undefined,
      image: campaign.image_file || undefined,
      note: campaign.note || '',
      params,
      feishu_app_id: campaign.feishu_app_id || undefined,
      feishu_chat_id: campaign.feishu_chat_id ? [campaign.feishu_chat_id] : undefined,
    });
    setOpen(true);
  };

  const openEditCampaign = (campaign: Campaign) => {
    setEditingCampaign(campaign);
    editForm.setFieldsValue({ name: campaign.name, note: campaign.note || '' });
    setEditOpen(true);
  };

  const saveCampaignMeta = async (values: { name: string; note?: string }) => {
    if (!editingCampaign) return;
    try {
      await put(`/api/campaigns/${editingCampaign.id}`, {
        name: values.name.trim(),
        note: values.note || '',
      });
      message.success('任务名称和备注已更新');
      setEditOpen(false);
      setEditingCampaign(null);
      editForm.resetFields();
      void qc.invalidateQueries({ queryKey: ['campaigns'] });
    } catch (e) {
      message.error(detailOf(e));
    }
  };

  const create = async (values: Record<string, unknown>) => {
    // 只把"真的填了"的业务参数发给后端；留空的字段不提交 = 用全局默认
    const rawParams = (values.params || {}) as Record<string, unknown>;
    const params: Record<string, unknown> = {};
    for (const [k, v] of Object.entries(rawParams)) {
      if (v !== undefined && v !== null && v !== '') params[k] = v;
    }
    try {
      await post('/api/campaigns', {
        name: values.name,
        account_id: values.account_id,
        image: values.image,
        phrase_id: values.phrase_id ?? undefined,
        search_mode: values.search_mode || 'image_keyword',
        search_keyword: values.search_keyword || '',
        note: values.note ?? '',
        params,
        template_id: values.template_id ?? undefined,
        feishu_app_id: values.feishu_app_id || '',
        feishu_chat_id: Array.isArray(values.feishu_chat_id)
          ? String(values.feishu_chat_id[0] || '')
          : String(values.feishu_chat_id || '')
      });
      const n = Object.keys(params).length;
      message.success(copySource ? '已复制为新任务，可在新任务中继续调整' : (
        values.template_id
          ? `任务已创建，已套用「${selectedTemplate?.name || `方案 ${values.template_id}`}」`
          : n
            ? `任务已创建（自定义了 ${n} 项业务参数）`
            : '任务已创建（业务参数沿用全局默认）'
      ));
      setOpen(false);
      setCopySource(null);
      form.resetFields();
      void qc.invalidateQueries({ queryKey: ['campaigns'] });
    } catch (e) {
      message.error(detailOf(e));
    }
  };

  const refreshTabs = async () => {
    setTabsEnforcing(true);
    try {
      const r = await post<{
        jobs?: Array<{ account_id: string; account_name: string; job: Job }>;
        count?: number;
      }>('/api/flows/tabs/enforce', {});
      const names = (r.jobs || []).map((item) => item.account_name || item.account_id).join('、');
      message.success(
        `已提交 ${r.count ?? r.jobs?.length ?? 0} 个账户的标签收敛任务${names ? `（${names}）` : ''}，完成后可在日志中心查看关闭数量`
      );
      void qc.invalidateQueries({ queryKey: ['job-alerts'] });
    } catch (e) {
      message.error(detailOf(e));
    } finally {
      setTabsEnforcing(false);
    }
  };

  const refreshPages = () =>
    doJob(() => post<{ job: Job }>('/api/flows/refresh', {}), '聊天页刷新');

  const refreshCampaignList = async () => {
    setRefreshingList(true);
    try {
      const result = await campaigns.refetch();
      if (result.isError) {
        message.error(detailOf(result.error) || '任务列表刷新失败');
      } else {
        message.success('任务列表已刷新');
      }
    } finally {
      setRefreshingList(false);
    }
  };

  const renderCampaignActions = (r: Campaign, compact = false) => {
    /* 归档后是只读留档：只保留查看、复制和取消归档。 */
    const frozen = r.status === 'archived';
    const frozenTip = '任务已归档（只读）。要继续操作请先点「取消归档」。';
    const paused = r.status === 'paused';
    const activeFlowId = String(r.active_flow_id || '');
    const pauseTip = paused
      ? '恢复任务状态（不会自动重启已终止的流程）'
      : '暂停任务：停止后续调度，不立即打断当前流程';
    const fullAutoTip = activeFlowId
      ? `当前已有全自动流程 ${activeFlowId} 在运行，请先终止`
      : '启动、采集、AI 分析、飞书推送全流程';
    const terminateTip = activeFlowId
      ? `终止任务中心当前流程 ${activeFlowId}，并暂停任务；已产生的数据和报价会保留`
      : '当前没有正在运行的全自动流程';
    const moreItems = [
      {
        key: 'preflight',
        icon: <SearchOutlined />,
        label: '需求预检',
        disabled: frozen,
      },
      {
        key: 'result-detail',
        icon: <ApartmentOutlined />,
        label: '任务结果详情',
      },
      {
        key: 'feishu-resend',
        icon: <SendOutlined />,
        label: feishuPushing === r.id ? '飞书补发中…' : '补发比价结果到飞书',
        disabled: feishuPushing === r.id,
      },
      {
        key: 'pause',
        icon: paused ? <PlayCircleOutlined /> : <PauseCircleOutlined />,
        label: paused ? '恢复任务' : '暂停任务',
        disabled: frozen,
      },
      {
        key: 'copy',
        icon: <CopyOutlined />,
        label: '复制为新任务',
      },
      {
        key: 'edit',
        icon: <EditOutlined />,
        label: '编辑名称/备注',
        disabled: frozen,
      },
      { type: 'divider' as const },
      {
        key: frozen ? 'unarchive' : 'archive',
        icon: frozen ? <PlayCircleOutlined /> : <InboxOutlined />,
        label: frozen ? '取消归档' : '归档任务',
        danger: !frozen,
      },
    ];

    const confirmArchive = () => {
      Modal.confirm({
        title: '确认归档该任务？',
        content: '归档后任务冻结（不能再启动、发送或追问），并自动导出最终比价表 CSV 留档；数据不会被删除。',
        okText: '归档',
        cancelText: '取消',
        okButtonProps: { danger: true },
        onOk: () => archive(r),
      });
    };

    const confirmUnarchive = () => {
      Modal.confirm({
        title: '取消归档？',
        content: '任务会回到「已暂停」状态，不会自动开跑。',
        okText: '取消归档',
        cancelText: '算了',
        onOk: () => unarchive(r),
      });
    };

    return (
      <Space size={2} wrap={compact}>
        <Tooltip title={frozen ? frozenTip : fullAutoTip}>
          <Button
            size="small"
            type="primary"
            icon={<RocketOutlined />}
            disabled={frozen || !!activeFlowId}
            onClick={() => openAuto(r, 'full')}
          >
            {compact ? '全自动' : '全自动比价'}
          </Button>
        </Tooltip>
        <Button size="small" icon={<EyeOutlined />} onClick={() => openDetail(r)}>
          查看
        </Button>
        <Tooltip title={terminateTip}>
          <Popconfirm
            title="终止当前流程并暂停任务？"
            description="未执行的步骤会取消；当前浏览器动作会在安全检查点退出，已产生的数据和报价保留。"
            okText="终止"
            cancelText="取消"
            okButtonProps={{ danger: true }}
            disabled={!activeFlowId}
            onConfirm={() => terminateActiveFlow(r)}
          >
            <Button
              size="small"
              danger={!!activeFlowId}
              icon={<StopOutlined />}
              disabled={frozen || !activeFlowId}
            >
              终止
            </Button>
          </Popconfirm>
        </Tooltip>
        <Dropdown
          trigger={['click']}
          menu={{
            items: moreItems,
            onClick: ({ key }) => {
              if (key === 'result-detail') {
                navigate(`/task-center?campaign_id=${r.id}`);
                return;
              }
              if (key === 'feishu-resend') {
                void pushFeishu(r);
                return;
              }
              if (key === 'preflight') {
                doJob(
                  () => post<{ job: Job }>(`/api/campaigns/${r.id}/preflight`, {}),
                  '需求预检',
                );
                return;
              }
              if (key === 'pause') {
                if (frozen) {
                  message.warning(frozenTip);
                  return;
                }
                void toggle(r);
              }
              if (key === 'copy') openCopyTask(r);
              if (key === 'edit') {
                if (frozen) {
                  message.warning(frozenTip);
                  return;
                }
                openEditCampaign(r);
              }
              if (key === 'archive') confirmArchive();
              if (key === 'unarchive') confirmUnarchive();
            },
          }}
        >
          <Button
            size="small"
            icon={<MoreOutlined />}
            title={frozen ? '复制为新任务或取消归档' : pauseTip}
          >
            更多
          </Button>
        </Dropdown>
      </Space>
    );
  };

  const columns = [
    {
      title: tf('任务编号'),
      width: 118,
      render: (_: unknown, r: Campaign) => (
        <Typography.Text code copyable={{ text: taskShortCode(r) }}>
          {taskShortCode(r)}
        </Typography.Text>
      )
    },
    {
      title: tf('产品图'),
      dataIndex: 'image_file',
      width: 74,
      render: (v: string) => (v ? <Image src={imgUrl(v)} width={44} height={44} style={{ objectFit: 'cover', borderRadius: 8 }} /> : '-')
    },
    {
      title: tf('任务 / 短语'),
      width: 360,
      render: (_: unknown, r: Campaign) => (
        <div className="campaign-task-cell">
          <div className="campaign-task-title-line">
            <Typography.Text strong ellipsis={{ tooltip: r.name }}>{r.name}</Typography.Text>
            {r.params_customized ? (
              <Tooltip title="该任务自定义了业务参数，未覆盖的项仍用全局默认">
                <Tag color="purple" style={{ marginInlineEnd: 0 }}>
                  自定义参数
                </Tag>
              </Tooltip>
            ) : null}
          </div>
          <Tooltip
            title={phraseTooltip(r)}
            placement="topLeft"
            mouseEnterDelay={0.2}
            overlayClassName="campaign-phrase-tooltip"
          >
            <Typography.Text className="campaign-phrase-line" ellipsis>
              {r.phrase_id ? `短语：${campaignPhraseLabel(r)}` : '未绑定短语'} · imageId {r.image_id || '未搜图'}
            </Typography.Text>
          </Tooltip>
        </div>
      )
    },
    {
      title: tf('所属账户'),
      width: 135,
      render: (_: unknown, r: Campaign) => (
        <Tag color="geekblue" style={{ marginInlineEnd: 0 }}>
          {campaignAccountLabel(r)}
        </Tag>
      )
    },
    {
      title: tf('创建人'),
      width: 130,
      render: (_: unknown, r: Campaign) => (
        <Tooltip title={r.created_by ? `门户账户：${r.created_by}` : '历史任务未记录创建人'}>
          <Typography.Text ellipsis style={{ maxWidth: 118 }}>
            {portalOperatorName(r.created_by_name, r.created_by)}
          </Typography.Text>
        </Tooltip>
      )
    },
    {
      title: tf('发起人'),
      width: 130,
      render: (_: unknown, r: Campaign) => (
        <Tooltip title={r.launched_by ? `门户账户：${r.launched_by}` : '尚未启动'}>
          <Typography.Text ellipsis style={{ maxWidth: 118 }}>
            {portalOperatorName(r.launched_by_name, r.launched_by)}
          </Typography.Text>
        </Tooltip>
      )
    },
    {
      title: tf('状态'),
      dataIndex: 'status',
      width: 92,
      render: (v: string) => (
        <Tag color={v === 'running' ? 'processing' : v === 'paused' ? 'warning' : v === 'archived' ? 'default' : 'blue'}>
          {statusLabel(v)}
        </Tag>
      )
    },
    { title: tf('阶段'), dataIndex: 'stage', width: 90, render: (v: string) => <Tag>{stageLabel(v)}</Tag> },
    {
      title: tf('进度'),
      width: 160,
      render: (_: unknown, r: Campaign) => {
        const total = settings.data?.settings.inquiry_count || 10;
        const done = Number(r.contact_count || 0);
        return (
          <Tooltip title={`已联系 ${done} 家 / 目标 ${total} 家 · 页面价 ${r.offer_count ?? 0} 条 · 报价 ${r.quote_count ?? 0} 条`}>
            <div>
              <Progress percent={Math.min(100, Math.round((done / total) * 100))} size="small" />
              <div style={{ fontSize: 11, color: 'var(--ink-muted)' }}>
                联系 {done} · 报价 {r.quote_count ?? 0}
              </div>
            </div>
          </Tooltip>
        );
      }
    },
    { title: tf('创建时间'), dataIndex: 'created_at', width: 150, render: (v: number) => fmtTime(v, false) },
    {
      title: tf('操作'),
      width: 330,
      fixed: 'right' as const,
      render: (_: unknown, r: Campaign) => renderCampaignActions(r)
    }
  ];

  return (
    <Space direction="vertical" size={16} style={{ width: '100%' }}>
      {showSendNotice ? (
        <Alert
          type="warning"
          showIcon
          message={tf('启动任务会真实对外发送')}
          description={tf(SEND_NOTICE_DESCRIPTION)}
          action={(
            <Button size="small" onClick={() => acknowledge(SEND_NOTICE_ID)}>
              {tf('我知道了')}
            </Button>
          )}
        />
      ) : null}
      <Card
        title={tf('比价任务')}
        className="campaign-list-card"
        extra={
          <Space wrap size={[8, 8]} className="campaign-toolbar">
            <Tooltip title={tf('已归档的任务默认不显示（只读留档）。想看/恢复就打开这个开关')}>
              <Space size={6}>
                <span style={{ fontSize: 12, color: 'var(--ink-soft)' }}>{tf('显示已归档')}</span>
                <Switch size="small" checked={showArchived} onChange={setShowArchived} />
              </Space>
            </Tooltip>
            <Popconfirm
              title={tf('确认收敛标签页？')}
              description={tf('将对全部启用账户分别提交标签治理任务：聊天、搜索、结果、工作台、订单和首页各保留一个，其它页面不处理。')}
              okText={tf('确认收敛')}
              cancelText={tf('取消')}
              okButtonProps={{ loading: tabsEnforcing }}
              onConfirm={refreshTabs}
            >
              <Button icon={<ReloadOutlined />} loading={tabsEnforcing}>
                {tf('收敛标签页')}
              </Button>
            </Popconfirm>
            <Popconfirm
              title={tf('确认刷新聊天页？')}
              description={tf('聊天页会重新加载，页面上尚未保留的内容可能丢失，请确认是否继续。')}
              okText={tf('确认刷新')}
              cancelText={tf('取消')}
              onConfirm={refreshPages}
            >
              <Button icon={<ReloadOutlined />}>
                {tf('刷新聊天页')}
              </Button>
            </Popconfirm>
            <Button icon={<ReloadOutlined />} loading={refreshingList} onClick={refreshCampaignList}>
              {tf('刷新列表')}
            </Button>
            <Button type="primary" icon={<PlusOutlined />} onClick={openNewTask}>
              {tf('新建任务')}
            </Button>
          </Space>
        }
        styles={{ body: { padding: 12 } }}
      >
        <div className="campaign-filter-bar">
          <Input
            allowClear
            className="campaign-search-input"
            prefix={<SearchOutlined style={{ color: 'var(--ink-muted)' }} />}
            placeholder={tf('搜索任务名称、短语文本或 imageId')}
            value={keyword}
            onChange={(event) => setKeyword(event.target.value)}
          />
          <Select
            allowClear
            className="campaign-status-filter"
            placeholder={tf('全部状态')}
            value={statusFilter}
            onChange={(value?: string) => setStatusFilter(value)}
            options={STATUS_OPTIONS.filter((option) => option.value !== 'archived' || showArchived)}
          />
          <Select
            className="campaign-sort-filter"
            value={sortBy}
            onChange={setSortBy}
            options={[
              { value: 'id_desc', label: '任务 ID：新→旧' },
              { value: 'created_desc', label: '创建时间：新→旧' },
              { value: 'updated_desc', label: '最近更新优先' },
              { value: 'progress_desc', label: '联系进度：高→低' },
              { value: 'name_asc', label: '任务名称：A→Z' },
            ]}
          />
          <Select
            allowClear
            className="campaign-account-filter"
            placeholder={tf('全部账户')}
            value={accountFilter}
            onChange={(value?: string) => setAccountFilter(value)}
            options={accountOptions}
          />
          <Select
            allowClear
            showSearch
            className="campaign-creator-filter"
            placeholder={tf('全部创建人')}
            value={creatorFilter}
            optionFilterProp="label"
            onChange={(value?: string) => setCreatorFilter(value)}
            options={creatorOptions}
          />
          <Typography.Text type="secondary" className="campaign-filter-summary">
            筛选结果 {filteredTotal} / 全部 {(campaigns.data?.items || []).length}
          </Typography.Text>
        </div>

        <div className="campaign-list-scroll" ref={listScrollRef}>
        {isMobile ? (
          <div className="campaign-mobile-list">
            {campaigns.isLoading ? (
              <div className="campaign-mobile-empty">加载中…</div>
            ) : pagedCampaigns.length ? (
              pagedCampaigns.map((r) => {
                const total = settings.data?.settings.inquiry_count || 10;
                const done = Number(r.contact_count || 0);
                return (
                  <article className="campaign-mobile-item" key={r.id}>
                    <div className="campaign-mobile-head">
                      {r.image_file ? (
                        <Image
                          src={imgUrl(r.image_file)}
                          width={52}
                          height={52}
                          preview={false}
                          style={{ objectFit: 'cover', borderRadius: 10, flex: '0 0 auto' }}
                        />
                      ) : (
                        <div className="campaign-mobile-thumb">{taskShortCode(r)}</div>
                      )}
                      <div className="campaign-mobile-title-wrap">
                        <div className="campaign-mobile-title">
                          <Typography.Text strong ellipsis>{r.name}</Typography.Text>
                          {r.params_customized ? <Tag color="purple">自定义参数</Tag> : null}
                        </div>
                        <div className="campaign-mobile-meta">
                          {taskShortCode(r)} · {fmtTime(r.created_at, false)}
                        </div>
                        <div className="campaign-mobile-meta">
                          创建 {portalOperatorName(r.created_by_name, r.created_by)}
                          {' · '}
                          发起 {portalOperatorName(r.launched_by_name, r.launched_by)}
                        </div>
                        <Space size={[4, 4]} wrap>
                          <Tag color="geekblue">{campaignAccountLabel(r)}</Tag>
                          <Tag color={r.status === 'running' ? 'processing' : r.status === 'paused' ? 'warning' : r.status === 'archived' ? 'default' : 'blue'}>
                            {statusLabel(r.status)}
                          </Tag>
                          <Tag>{stageLabel(r.stage)}</Tag>
                        </Space>
                      </div>
                    </div>
                    <div className="campaign-mobile-progress">
                      <span>联系 {done} / {total} 家</span>
                      <span>报价 {r.quote_count ?? 0} 条</span>
                      <span>页面价 {r.offer_count ?? 0} 条</span>
                    </div>
                    <Progress
                      percent={Math.min(100, Math.round((done / total) * 100))}
                      size="small"
                      showInfo={false}
                    />
                    <Tooltip
                      title={phraseTooltip(r)}
                      placement="topLeft"
                      mouseEnterDelay={0.2}
                      overlayClassName="campaign-phrase-tooltip"
                    >
                      <div className="campaign-mobile-phrase">
                        {r.phrase_id ? `短语：${campaignPhraseLabel(r)}` : '未绑定短语'}
                      </div>
                    </Tooltip>
                    <div className="campaign-mobile-actions">{renderCampaignActions(r, true)}</div>
                  </article>
                );
              })
            ) : (
              <div className="campaign-mobile-empty">
                {hasFilters ? '没有符合筛选条件的任务' : '暂无任务'}
              </div>
            )}
          </div>
        ) : (
          <Table
            rowKey="id"
            size="middle"
            loading={campaigns.isLoading}
            dataSource={pagedCampaigns}
            columns={columns}
            scroll={{ x: 1780 }}
            tableLayout="fixed"
            pagination={false}
            locale={{ emptyText: hasFilters ? '没有符合筛选条件的任务' : '暂无任务' }}
          />
        )}
        </div>
        <TableHorizontalScrollbar containerRef={listScrollRef} label="任务列表横向滚动" />

        <div className="campaign-list-pagination">
          <Pagination
            size="small"
            current={currentPage}
            pageSize={pageSize}
            total={filteredTotal}
            pageSizeOptions={PAGE_SIZE_OPTIONS}
            showSizeChanger
            showTotal={(total) => `共 ${total} 个任务`}
            onChange={(nextPage, nextPageSize) => {
              if (nextPageSize !== pageSize) {
                setPageSize(nextPageSize);
                setPage(1);
              } else {
                setPage(nextPage);
              }
            }}
          />
        </div>
      </Card>

      <Modal
        open={editOpen}
        title={editingCampaign ? `编辑任务：${editingCampaign.name}` : '编辑任务'}
        okText="保存"
        cancelText="取消"
        onOk={() => editForm.submit()}
        onCancel={() => {
          setEditOpen(false);
          setEditingCampaign(null);
          editForm.resetFields();
        }}
        destroyOnClose
      >
        <Alert
          type="info"
          showIcon
          style={{ marginBottom: 14 }}
          message="这里只修改任务名称和备注"
          description="产品图、快捷短语、搜索方式和账户属于任务历史口径，需纠正时请使用“复制为新任务”。"
        />
        <Form form={editForm} layout="vertical" onFinish={saveCampaignMeta} requiredMark={false}>
          <Form.Item
            name="name"
            label="任务名称"
            rules={[{ required: true, whitespace: true, message: '请输入任务名称' }]}
          >
            <Input maxLength={120} showCount />
          </Form.Item>
          <Form.Item name="note" label="备注">
            <Input.TextArea rows={3} maxLength={500} showCount />
          </Form.Item>
        </Form>
      </Modal>

      <Modal
        open={open}
        title={copySource ? `复制任务《${copySource.name}》为新任务` : '新建比价任务'}
        onCancel={() => {
          setOpen(false);
          setCopySource(null);
          form.resetFields();
        }}
        onOk={() => form.submit()}
        okText="创建"
        width={640}
        maskClosable={false}
      >
        {copySource ? (
          <Alert
            type="info"
            showIcon
            style={{ marginBottom: 14 }}
            message="已继承原任务设置"
            description="图片、快捷短语、账户、搜索方式和业务参数已带入新任务。请修改需要纠正的内容后创建；原任务及其历史记录不会被改动。"
          />
        ) : null}
        <Form
          form={form}
          layout="vertical"
          onFinish={create}
          requiredMark={false}
          initialValues={{ search_mode: 'image_keyword' }}
        >
          <Form.Item name="name" label="任务名称" rules={[{ required: true, message: '请输入任务名称' }]}>
            <AutoComplete
              options={historyNameOptions}
              filterOption={(input, option) =>
                String(option?.value || '').toLowerCase().includes(input.trim().toLowerCase())
              }
            >
              <Input placeholder="输入新名称，或从历史任务名称中选择" />
            </AutoComplete>
          </Form.Item>
          <Form.Item
            name="account_id"
            label="运行账户 / 浏览器通道"
            rules={[{ required: true, message: '请选择任务运行的浏览器账户' }]}
            extra="任务创建后固定在该账户的 Chrome profile 和端口执行；不同账户通道可以并行。"
          >
            <Select
              loading={browserAccounts.isLoading}
              placeholder="选择账户与调试端口"
              options={(browserAccounts.data?.items || []).map((item) => ({
                value: item.id,
                label:
                  `${item.name} · ${item.cdp_port} · ${item.username || '未配置'}` +
                  `${item.using_fallback_credentials ? ' · 暂用 NO1 凭证' : ''}`
              }))}
            />
          </Form.Item>
          <Form.Item
            name="template_id"
            label="业务参数模版"
            extra="选择后立即套用方案中的发送模式、询价客户数、并发会话数和预期价格要求；下方参数仍可手动调整。"
          >
            <Select
              allowClear
              loading={pricingTemplates.isLoading}
              placeholder="不使用方案，沿用全局或手动填写"
              onChange={(value?: number) => applyTemplate(value)}
              options={(pricingTemplates.data?.items || []).map((item) => ({
                value: item.id,
                label: `${item.name}（${item.inquiry_count} 家 / 并发 ${item.slice_per_round}）`
              }))}
            />
          </Form.Item>
          <Form.Item
            name="search_mode"
            label="商品搜索方式"
            rules={[{ required: true }]}
            extra="关键词模式从 1688 首页直接搜索；产品图片仍会随询价快捷短语发送。"
          >
            <Select
              options={[
                { value: 'image_keyword', label: '以图搜图 + 关键词（关键词可空）' },
                { value: 'keyword', label: '关键词搜索（关键词必填）' },
              ]}
              onChange={(mode: string) => {
                if (mode !== 'keyword' || form.getFieldValue('search_keyword')) return;
                const phraseId = form.getFieldValue('phrase_id');
                const phrase = (phrases.data?.items || []).find((item) => item.id === phraseId);
                if (phrase?.keyword) form.setFieldValue('search_keyword', phrase.keyword);
              }}
            />
          </Form.Item>
          {formSearchMode === 'keyword' ? (
            <Form.Item
              name="search_keyword"
              label="搜索关键词"
              rules={[
                { required: true, whitespace: true, message: '关键词搜索模式下关键词不能为空' },
              ]}
              extra="关键词会保存为本任务快照；后续修改快捷短语不会改变本任务的搜索条件。"
            >
              <Input placeholder="例如：鳄鱼毛毡" />
            </Form.Item>
          ) : null}
          {selectedTemplate ? (
            <Alert
              type="success"
              showIcon
              style={{ marginTop: -8, marginBottom: 14 }}
              message={`已套用方案：${selectedTemplate.name}`}
              description={
                `${selectedTemplate.send_mode} · 询价 ${selectedTemplate.inquiry_count} 家 · 并发 ${selectedTemplate.slice_per_round} 个 · ` +
                `预期单价 ${selectedTemplate.expected_price == null ? '未设置' : `¥${selectedTemplate.expected_price}`}` +
                `${selectedTemplate.expected_price_note ? `（${selectedTemplate.expected_price_note}）` : ''} · ` +
                `超时追问 ${selectedTemplate.max_followups} 次 · 最长运行 ${selectedTemplate.duration_sec ? `${selectedTemplate.duration_sec} 秒` : '不限时'} · ` +
                `客户超时 ${selectedTemplate.reply_timeout_sec} 秒`
              }
            />
          ) : null}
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
              <Form.Item name="feishu_chat_id" label="飞书群 ID">
                <Select
                  mode="tags"
                  maxCount={1}
                  placeholder="选择已有群，或输入群 ID 添加"
                  options={feishuChatOptions}
                />
              </Form.Item>
            </Col>
          </Row>
          <Form.Item name="phrase_id" label="询价快捷短语">
            <Select
              allowClear
              showSearch
              optionFilterProp="label"
              placeholder="输入名称、关键词或短语内容模糊搜索"
              options={(phrases.data?.items || []).map((p) => ({
                value: p.id,
                label: `${p.name}${p.image ? '（含配图）' : ''}（${p.keyword ? `关键词：${p.keyword} · ` : ''}${p.text.slice(0, 18)}…）`
              }))}
              onChange={onPhraseChange}
            />
          </Form.Item>
          <Form.Item
            name="image"
            label="产品图片"
            dependencies={['phrase_id']}
            extra={
              formSearchMode === 'keyword'
                ? '关键词模式中图片不参与搜索，只作为询价快捷短语的发送配图。'
                : '选择带配图的询价快捷短语会自动带入配图；也可以手动选图覆盖。'
            }
            rules={[
              ({ getFieldValue }) => ({
                validator(_, value?: string) {
                  const phrase = (phrases.data?.items || []).find(
                    (p) => p.id === getFieldValue('phrase_id')
                  );
                  if (value || phrase?.image) return Promise.resolve();
                  return Promise.reject(new Error('请选择产品图片，或选择一条带配图的询价快捷短语'));
                }
              })
            ]}
          >
            <Select
              placeholder="从图片库选择"
              options={(images.data?.items || []).map((i) => ({ value: i.path, label: i.fileName }))}
              showSearch
            />
          </Form.Item>
          {formImage ? (
            <Space align="start" style={{ marginTop: -10, marginBottom: 14 }}>
              <Image
                src={imgUrl(formImage)}
                width={56}
                height={56}
                style={{ objectFit: 'cover', borderRadius: 8, border: '1px solid #eef1f6' }}
              />
              <Typography.Text style={{ fontSize: 12, color: 'var(--ink-muted)' }}>
                当前产品图
                <br />
                {formSearchMode === 'keyword'
                  ? '仅随询价短语发给商家，不用于搜索'
                  : '用于搜图，也会随询价短语发给商家'}
              </Typography.Text>
            </Space>
          ) : null}
          <Form.Item name="note" label="备注">
            <Input.TextArea rows={2} placeholder="选填" />
          </Form.Item>

          <Collapse
            ghost
            items={[
              {
                key: 'params',
                label: (
                  <span style={{ fontSize: 13 }}>
                    业务参数（选填，留空 = 用「参数设置」里的全局默认）
                  </span>
                ),
                children: (
                  <>
                    <Divider style={{ margin: '2px 0 14px' }} />
                    <Row gutter={16}>
                      <Col span={12}>
                        <Form.Item
                          name={['params', 'send_mode']}
                          label="发送模式"
                          extra={`留空 = 全局：${settings.data?.settings.send_mode ?? '-'}`}
                        >
                          <Select
                            allowClear
                            placeholder="用全局默认"
                            options={[
                              { value: 'send', label: 'send · 真实发送' },
                              { value: 'draft', label: 'draft · 只填草稿' },
                              { value: 'dry', label: 'dry · 只解析不发送' }
                            ]}
                          />
                        </Form.Item>
                      </Col>
                      <Col span={12}>
                        <Form.Item
                          name={['params', 'inquiry_count']}
                          label="询价客户数量（本任务联系几家）"
                          extra={`留空 = 全局：${settings.data?.settings.inquiry_count ?? '-'} 家`}
                        >
                          <InputNumber min={0} max={500} style={{ width: '100%' }} placeholder="用全局默认" addonAfter="家" />
                        </Form.Item>
                      </Col>
                      <Col span={12}>
                        <Form.Item
                          name={['params', 'slice_per_round']}
                          label="同时处理会话数（队列轮转粒度）"
                          extra={`队列轮转粒度；留空 = 全局：${settings.data?.settings.slice_per_round ?? '-'} 个会话（客户）`}
                        >
                          <InputNumber min={1} max={50} style={{ width: '100%' }} placeholder="用全局默认" addonAfter="个" />
                        </Form.Item>
                      </Col>
                      <Col span={12}>
                        <Form.Item
                          name={['params', 'expected_price']}
                          label="预期单价上限"
                          extra={
                            settings.data?.settings.expected_price != null
                              ? `留空 = 全局：¥${settings.data.settings.expected_price}`
                              : '留空 = 全局未设置'
                          }
                        >
                          <InputNumber
                            min={0}
                            step={0.01}
                            style={{ width: '100%' }}
                            placeholder="用全局默认"
                            addonBefore="¥"
                          />
                        </Form.Item>
                      </Col>
                      <Col span={24}>
                        <Form.Item name={['params', 'expected_price_note']} label="预期价格说明">
                          <Input placeholder="留空 = 用全局默认，例如：含税含运，400 支起订" />
                        </Form.Item>
                      </Col>
                      <Col span={8}>
                        <Form.Item
                          name={['params', 'max_followups']}
                          label="超时后最多主动追问"
                          extra="留空 = 默认 5 次"
                        >
                          <InputNumber min={0} max={5} style={{ width: '100%' }} placeholder="默认 5" addonAfter="次" />
                        </Form.Item>
                      </Col>
                      <Col span={8}>
                        <Form.Item
                          name={['params', 'duration_sec']}
                          label="任务最长运行时长"
                          extra="留空 = 不限时；单位秒"
                        >
                          <InputNumber min={0} max={86400} style={{ width: '100%' }} placeholder="不限时" addonAfter="秒" />
                        </Form.Item>
                      </Col>
                      <Col span={8}>
                        <Form.Item
                          name={['params', 'reply_timeout_sec']}
                          label="每客户超时判定"
                          extra="留空 = 默认 60 秒"
                        >
                          <InputNumber min={1} max={86400} style={{ width: '100%' }} placeholder="默认" addonAfter="秒" />
                        </Form.Item>
                      </Col>
                    </Row>
                    <Typography.Text style={{ fontSize: 12, color: 'var(--ink-muted)' }}>
                      「最多询价客户数量」是跨任务的安全上限，仍在「参数设置」里统一控制。
                    </Typography.Text>
                  </>
                )
              }
            ]}
            style={{ background: 'var(--surface-subtle)', borderRadius: 8, padding: '0 12px', marginBottom: 8 }}
          />
        </Form>
      </Modal>

      <Modal
        open={autoOpen}
        title={
          autoCampaign
            ? `${autoMode === 'full' ? '全自动比价' : '自动采集'}《${autoCampaign.name}》`
            : autoMode === 'full'
              ? '全自动比价'
              : '自动采集'
        }
        onCancel={() => setAutoOpen(false)}
        onOk={() => autoForm.submit()}
        okText={autoMode === 'full' ? '开始全自动比价' : '开始'}
        confirmLoading={autoSubmitting}
        width={700}
        maskClosable={false}
      >
        <Form form={autoForm} layout="vertical" onFinish={submitAuto} requiredMark={false}>
          <Form.Item
            name="template_id"
            label="业务参数模板"
            extra="选择后自动带入本任务需要的发送、询价、并发、预期价格和超时参数，并保存到任务；下方仍可临时调整。"
          >
            <Select
              allowClear
              loading={pricingTemplates.isLoading}
              placeholder="不套用模板，使用当前任务参数"
              onChange={(value?: number) => applyAutoTemplate(value)}
              options={(pricingTemplates.data?.items || []).map((item) => ({
                value: item.id,
                label: `${item.name}（${item.send_mode} / ${item.inquiry_count} 家 / 超时 ${item.reply_timeout_sec}s）`
              }))}
            />
          </Form.Item>
          {autoTemplate ? (
            <Alert
              type="success"
              showIcon
              style={{ marginBottom: 14 }}
              message={`已选择配置方案：${autoTemplate.name}`}
              description={
                `发送 ${autoTemplate.send_mode} · 询价 ${autoTemplate.inquiry_count} 家 · 并发 ${autoTemplate.slice_per_round} · ` +
                `追问 ${autoTemplate.max_followups} 次 · 最长 ${autoTemplate.duration_sec ? `${autoTemplate.duration_sec} 秒` : '不限时'} · ` +
                `客户超时 ${autoTemplate.reply_timeout_sec} 秒`
              }
            />
          ) : null}
          {autoMode === 'full' ? (
            <Alert
              type="warning"
              showIcon
              style={{ marginBottom: 14 }}
              message="全自动比价 = 启动 → 自动采集 → 飞书推送（会真实对外发送）"
              description="① 启动前：AI 联合核对产品图、询价短语、关键词和任务信息，图文冲突或需求不明确会阻止启动；② 启动：以图搜图 → 联系商家 → 真实发送询价短语与图片；③ 自动采集：每家单独计时，回复后立即 AI 解析并正常问答；④ 到任务运行时长或手动停止后推送飞书。"
            />
          ) : (
            <Alert
              type="info"
              showIcon
              style={{ marginBottom: 14 }}
              message="每个客户独立计时 → 回复即入队 → 超时最多主动问 5 次"
              description="首次联系后开始计时；客户任何回复都立即进入队列，AI 先回答问题，再提取信息并追问缺失项。超时未回复最多主动追问 5 次，之后静默等待；客户再次回复会重新获得五次超时追问机会。任务到设定时长或手动停止时结束。"
            />
          )}
          {autoMode === 'full' ? (
            <Form.Item
              name="limit"
              label="启动时联系几家商家"
              extra={`留空 = 用本任务生效的「询价客户数量」（当前 ${
                settings.data?.settings.inquiry_count ?? 10
              } 家）`}
            >
              <InputNumber min={1} max={500} style={{ width: '240px' }} addonAfter="家" placeholder="用任务默认" />
            </Form.Item>
          ) : null}
          <Form.Item name="mode" label="发送模式" extra="留空 = 用本任务生效的设置">
            <Select
              allowClear
              placeholder="用任务默认"
              options={[
                { value: 'send', label: 'send · 真实发送' },
                { value: 'draft', label: 'draft · 只填草稿' },
                { value: 'dry', label: 'dry · 只解析不发送' }
              ]}
            />
          </Form.Item>
          <Row gutter={16}>
            <Col span={12}>
              <Form.Item name="max_followups" label="超时后最多主动追问" extra="最多 5 次，之后静默等待客户回复">
                <InputNumber min={0} max={5} style={{ width: '100%' }} addonAfter="次" />
              </Form.Item>
            </Col>
            <Col span={12}>
              <Form.Item name="duration_min" label="任务最长运行时长" extra="到时结束；0 = 由人工停止">
                <InputNumber min={0} max={1440} style={{ width: '100%' }} addonAfter="分钟" />
              </Form.Item>
            </Col>
          </Row>
          <Row gutter={16}>
            <Col span={12}>
              <Form.Item name="timeout_sec" label="每客户超时判定" extra="首次联系或追问发出后，多久没回复就再次追问">
                <InputNumber min={1} max={86400} style={{ width: '100%' }} addonAfter="秒" />
              </Form.Item>
            </Col>
          </Row>
          <Form.Item name="followup_text" label="催问话术" extra="留空 = 自动用「产品名 + 单价/起订量/运费/工期」模板">
            <Input.TextArea rows={2} placeholder="选填" />
          </Form.Item>
          <Form.Item name="ensure_sent" label="开跑前补发询价短语" valuePropName="checked" extra="把上次没发成功的询价补上">
            <Switch />
          </Form.Item>
          <Row gutter={16}>
            <Col span={12}>
              <Form.Item name="send_table" label="结束后发送会话表" valuePropName="checked">
                <Switch />
              </Form.Item>
            </Col>
          </Row>
          <Form.Item noStyle shouldUpdate={(p, c) => p.send_table !== c.send_table}>
            {({ getFieldValue }) =>
              getFieldValue('send_table') ? (
                <Form.Item
                  name="table_target"
                  label="会话表发送到"
                  rules={[{ required: true, message: '请填接收会话（店铺名或旺旺号）' }]}
                  extra="采集结束后把本次会话表作为一条消息发给这个会话"
                >
                  <Input placeholder="例如：文件传输助手 / 某个旺旺号" />
                </Form.Item>
              ) : null
            }
          </Form.Item>
          {autoMode === 'full' ? (
            <>
              <Divider style={{ margin: '6px 0 14px' }} />
              <Row gutter={16}>
                <Col span={12}>
                  <Form.Item
                    name="send_feishu"
                    label="结束后推送飞书"
                    valuePropName="checked"
                    extra="发比价表总结 + 比价表文件"
                  >
                    <Switch />
                  </Form.Item>
                </Col>
                <Col span={12}>
                  <Form.Item
                    name="feishu_file"
                    label="同时发送比价表文件"
                    valuePropName="checked"
                    extra="需要应用机器人模式，Webhook 只能发总结"
                  >
                    <Switch />
                  </Form.Item>
                </Col>
              </Row>
              <Row gutter={16}>
                <Col span={12}>
                  <Form.Item
                    name="feishu_app_id"
                    label="飞书应用机器人"
                    extra="仅可选择 IT 配置中心已登记的应用"
                  >
                    <Select
                      allowClear
                      loading={feishuData.isLoading}
                      placeholder="选择应用机器人"
                      options={feishuAppOptions}
                    />
                  </Form.Item>
                </Col>
                <Col span={12}>
                  <Form.Item
                    name="feishu_chat_id"
                    label="飞书群 ID"
                    extra="可选择已有群，也可直接输入群 ID 添加"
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
            </>
          ) : null}
        </Form>
      </Modal>

      <Modal
        open={!!detail}
        title={detail
          ? `任务详情 · ${taskFullCode(detail)} · ${detail.name} · 创建人 ${portalOperatorName(detail.created_by_name, detail.created_by)}`
          : ''}
        onCancel={() => setDetail(null)}
        footer={null}
        width={780}
      >
        {detail ? (
          <Space direction="vertical" size={12} style={{ width: '100%' }}>
            <Descriptions size="small" bordered column={2}>
              <Descriptions.Item label="完整任务 ID">
                <Typography.Text code copyable>
                  {taskFullCode(detail)}
                </Typography.Text>
              </Descriptions.Item>
              <Descriptions.Item label="运行账户">
                {campaignAccountLabel(detail)}
              </Descriptions.Item>
              <Descriptions.Item label="创建人">
                <Tooltip title={detail.created_by ? `用户名：${detail.created_by}` : undefined}>
                  {portalOperatorName(detail.created_by_name, detail.created_by)}
                </Tooltip>
              </Descriptions.Item>
              <Descriptions.Item label="发起人">
                <Tooltip title={detail.launched_by ? `用户名：${detail.launched_by}` : '尚未启动'}>
                  {portalOperatorName(detail.launched_by_name, detail.launched_by)}
                </Tooltip>
              </Descriptions.Item>
            </Descriptions>
            <Space wrap>
              <Tag color="blue">状态：{statusLabel(detail.status)}</Tag>
              <Tag>阶段：{stageLabel(detail.stage)}</Tag>
              <Tag>imageId：{detail.image_id || '-'}</Tag>
              <Tag>短语：{detail.phrase_id || '-'}</Tag>
            </Space>
            {detail.preflight?.analysis ? (
              <Alert
                type={detail.preflight.status === 'ready' ? 'success' : 'error'}
                showIcon
                message={
                  detail.preflight.status === 'ready'
                    ? '启动前需求预检已通过'
                    : '启动前需求预检未通过'
                }
                description={
                  <Space direction="vertical" size={4} style={{ width: '100%' }}>
                    <span>{detail.preflight.analysis.summary || detail.preflight.summary || '-'}</span>
                    <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                      模型：{detail.preflight.model || '-'} · 更新时间：{fmtTime(detail.preflight.updated_at)}
                    </Typography.Text>
                    {detail.preflight.analysis.conflicts?.length ? (
                      <div>
                        {detail.preflight.analysis.conflicts.map((item, index) => (
                          <div key={`${item.field || 'conflict'}-${index}`}>
                            <Tag color={item.severity === 'high' ? 'red' : 'orange'}>
                              {item.severity || 'review'}
                            </Tag>
                            {item.message}
                            {item.fix ? `；修正：${item.fix}` : ''}
                          </div>
                        ))}
                      </div>
                    ) : null}
                  </Space>
                }
              />
            ) : (
              <Alert
                type="info"
                showIcon
                message="尚未执行启动前需求预检"
                description="可在「更多 → 需求预检」单独检查，正式启动时也会自动执行并通过后才开始搜索和发送。"
              />
            )}
            <Space wrap>
              {latestFeishuDelivery.data?.latest ? (
                <Typography.Text type={latestFeishuDelivery.data.latest.status === 'success' ? 'success' : 'secondary'}>
                  最近飞书投递：{FEISHU_STATUS_TEXT[latestFeishuDelivery.data.latest.status || ''] || latestFeishuDelivery.data.latest.status}
                  {latestFeishuDelivery.data.latest.attempts ? `（第 ${latestFeishuDelivery.data.latest.attempts} 次）` : ''}
                  {latestFeishuDelivery.data.latest.last_error ? ` · ${latestFeishuDelivery.data.latest.last_error}` : ''}
                </Typography.Text>
              ) : null}
              <Button
                size="small"
                icon={<SendOutlined />}
                loading={feishuPushing === detail.id}
                onClick={() => void pushFeishu(detail)}
              >
                推送比价表到飞书
              </Button>
              <Button
                size="small"
                icon={<DownloadOutlined />}
                href={`/api/campaigns/${detail.id}/price-report.csv`}
                target="_blank"
              >
                下载比价表 CSV
              </Button>
            </Space>
            <div>
              <Space size={8}>
                <Typography.Text strong>业务参数（生效值）</Typography.Text>
                {detail.params_customized ? <Tag color="purple">本任务已自定义</Tag> : <Tag>全部沿用全局默认</Tag>}
              </Space>
              <div style={{ marginTop: 6, fontSize: 13, color: 'var(--ink-soft)' }}>
                发送模式 <b>{String(detail.params_effective?.send_mode ?? '-')}</b> · 询价客户数量{' '}
                <b>{String(detail.params_effective?.inquiry_count ?? '-')}</b> 家 · 同时处理会话{' '}
                <b>{String(detail.params_effective?.slice_per_round ?? '-')}</b> 个（客户） · 预期单价{' '}
                <b>
                  {detail.params_effective?.expected_price != null
                    ? `¥${detail.params_effective.expected_price}`
                    : '未设置'}
                </b>
              </div>
            </div>
            <div>
              <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 12 }}>
                <Typography.Text strong>
                  已联系商家（{detail.contacts?.length || 0}）
                </Typography.Text>
                <Button
                  size="small"
                  onClick={() => {
                    setDetail(null);
                    navigate(`/customers?campaign_id=${detail.id}`);
                  }}
                >
                  去查看
                </Button>
              </div>
              <Table
                size="small"
                rowKey={(r: Record<string, unknown>) => String(r.id)}
                style={{ marginTop: 6 }}
                pagination={{ pageSize: 5, showSizeChanger: false }}
                scroll={{ x: 670 }}
                tableLayout="fixed"
                dataSource={(detail.contacts || []) as Array<Record<string, unknown>>}
                columns={[
                  { title: '排名', dataIndex: 'rank', width: 60 },
                  { title: '店铺', dataIndex: 'shop_name', width: 220, ellipsis: true },
                  { title: '旺旺', dataIndex: 'seller_nick', width: 160, ellipsis: true },
                  { title: 'offerId', dataIndex: 'offer_id', width: 140 },
                  { title: '状态', dataIndex: 'status', width: 90 }
                ]}
              />
            </div>
          </Space>
        ) : null}
      </Modal>

      {runner.node}
    </Space>
  );
}
