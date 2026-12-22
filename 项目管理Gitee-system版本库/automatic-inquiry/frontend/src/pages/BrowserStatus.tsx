import { useEffect, useMemo, useRef, useState } from 'react';
import {
  Alert,
  Badge,
  Button,
  Card,
  Col,
  Descriptions,
  Divider,
  Empty,
  Input,
  Modal,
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
  ChromeOutlined,
  CloudUploadOutlined,
  LoginOutlined,
  KeyOutlined,
  PoweroffOutlined,
  ReloadOutlined,
  SafetyCertificateOutlined,
  ScanOutlined,
  SyncOutlined,
  ThunderboltOutlined
} from '@ant-design/icons';
import { useQuery, useQueryClient } from '@tanstack/react-query';

import { detailOf, get, post, put } from '../api/client';
import type {
  BrowserCheck,
  BrowserAccountStatus,
  BrowserChromePath,
  BrowserLoginInfo,
  BrowserLoginPageState,
  BrowserStatus,
  BrowserStep,
  BrowserTab,
  Job
} from '../api/types';
import { useAuth } from '../auth/AuthContext';
import { fmtTime } from '../utils/format';
import { useI18n } from '../i18n/I18nContext';
import { useFixedText } from '../i18n/fixedText';

const LEVEL_COLOR: Record<string, string> = { ok: '#18a058', warn: '#e6a23c', bad: '#e5534b', idle: '#b0b9c9' };

const CHECK_HINT: Record<string, string> = {
  chrome: '调试实例（独立 profile）的进程与端口状态',
  cdp: 'Chrome 远程调试端口，通不了就什么都做不了',
  login: '有没有 1688 会员 cookie（unb / aui / _nk_ 这类）',
  session: '带着当前 cookie 请求工作台的实际结果 + 聊天页可读性',
  chat_page: '旺旺聊天页（def_cbu_web_im）是否已经打开',
  pages: '浏览器里各类标签页的数量',
  monitor: '常驻监听进程，负责收客户回复',
  queue: '串行队列，所有浏览器动作的唯一出口'
};

const ACCOUNT_CHECK_ORDER = ['chrome', 'cdp', 'login', 'session', 'chat_page', 'pages', 'monitor', 'queue'];

const ACCOUNT_CHECK_LABEL: Record<string, string> = {
  chrome: 'Chrome',
  cdp: '调试端口',
  login: '账号登录',
  session: '登录态',
  chat_page: '聊天页',
  pages: '页面',
  monitor: '消息监听',
  queue: '串行队列'
};

export default function BrowserStatusPage() {
  const qc = useQueryClient();
  const { can } = useAuth();
  const canManage = can('ais:monitor:execute');
  const { t } = useI18n();
  const tf = useFixedText();
  const [busy, setBusy] = useState<string | null>(null);
  const [steps, setSteps] = useState<BrowserStep[] | null>(null);
  const [probeResult, setProbeResult] = useState<BrowserStatus | null>(null);
  /* null = 还没动过输入框，显示后端存的配置值 */
  const [pathInput, setPathInput] = useState<string | null>(null);
  const [selectedAccountId, setSelectedAccountId] = useState('');
  const [loginStage, setLoginStage] = useState<{ stage: string; detail: string } | null>(null);
  const [loginRunning, setLoginRunning] = useState(false);
  /* 登录成功后是否已经自动开过聊天页（防重复触发） */
  const autoOpenedChat = useRef(false);

  const accountsQ = useQuery({
    queryKey: ['browser-accounts'],
    queryFn: () => get<{ items: BrowserAccountStatus[] }>('/api/browser/accounts'),
    refetchInterval: 30_000
  });
  const accountItems = accountsQ.data?.items || [];
  const selectedAccount = accountItems.find((item) => item.account.id === selectedAccountId);
  const accountCheckLabels = Object.fromEntries(
    (accountItems[0]?.checks || []).map((item) => [item.key, item.label])
  );

  useEffect(() => {
    if (!selectedAccountId && accountItems.length) {
      setSelectedAccountId(accountItems[0].account.id);
    }
  }, [accountItems, selectedAccountId]);

  const loginInfo = useQuery({
    queryKey: ['browser-login-info', selectedAccountId],
    queryFn: () => get<BrowserLoginInfo>(`/api/browser/accounts/${selectedAccountId}/login-info`),
    enabled: !!selectedAccountId
  });

  const statusQ = useQuery({
    queryKey: ['browser-status', selectedAccountId],
    queryFn: () => get<BrowserStatus>(`/api/browser/accounts/${selectedAccountId}/status`),
    enabled: !!selectedAccountId,
    refetchInterval: 12_000
  });

  useEffect(() => {
    const h = () => void qc.invalidateQueries({ queryKey: ['browser-status'] });
    window.addEventListener('ais:refresh', h);
    return () => window.removeEventListener('ais:refresh', h);
  }, [qc]);

  /* 检测项永远跟实时轮询走；「体检原始结果」单独留档，不会被下一次轮询刷掉 */
  const data = statusQ.data;
  const checks = data?.checks || [];
  const overall = data?.overall;
  const login = data?.login || {};
  const chromePath = data?.chrome_path;
  const pathValue = pathInput ?? chromePath?.configured ?? '';
  const acctValue = loginInfo.data?.account ?? selectedAccount?.account.username ?? '';
  const probeLoginPage: BrowserLoginPageState | null | undefined = probeResult?.login_page;

  /** okText 传 null = 这次不弹统一的成功提示（调用方自己弹更具体的） */
  const run = async (key: string, fn: () => Promise<unknown>, okText: string | null) => {
    setBusy(key);
    setSteps(null);
    try {
      await fn();
      if (okText) message.success(okText);
      await qc.invalidateQueries({ queryKey: ['browser-status'] });
      await qc.invalidateQueries({ queryKey: ['browser-accounts'] });
      await qc.invalidateQueries({ queryKey: ['system-health'] });
      await qc.invalidateQueries({ queryKey: ['flows'] });
    } catch (e) {
      message.error(detailOf(e));
    } finally {
      setBusy(null);
    }
  };

  const oneClickStart = () =>
    run(
      'start',
      async () => {
        if (!selectedAccountId) throw new Error('请先选择账户');
        const r = await post<{ job: Job }>(`/api/browser/accounts/${selectedAccountId}/oneclick/start`, {
          monitor: true,
          queue: true
        });
        setSteps([{
          step: 'account-start',
          ok: true,
          detail: `后台启动作业 ${r.job.id}：复用登录态或自动登录，打开聊天页后启动监听`
        }]);
        return r.job;
      },
      `${selectedAccount?.account.name || selectedAccountId} 启动作业已提交`
    );

  const startAllAccounts = () =>
    run(
      'accounts-start',
      async () => {
        const result = await post<{
          count: number;
          jobs: Array<{ account_id: string; account_name: string; job: Job }>;
        }>(
          '/api/browser/accounts/start',
          { monitor: true, queue: true, login: true }
        );
        if (!result.jobs.length) {
          throw new Error('没有可启动的账户');
        }
        setSteps(result.jobs.map((item) => ({
          step: item.account_id,
          ok: true,
          detail: `${item.account_name} 后台作业 ${item.job.id} 已提交`
        })));
        message.info(
          `已提交 ${result.count} 个账户启动作业；遇到滑块、短信或扫码验证时会保持运行，完成后自动继续`
        );
        await qc.invalidateQueries({ queryKey: ['browser-accounts'] });
      },
      null
    );

  const accountAction = (
    accountId: string,
    action: 'start' | 'stop' | 'probe'
  ) =>
    run(
      `${action}-${accountId}`,
      async () => {
        if (action === 'start') {
          const result = await post<{ job: Job; account_id: string }>(
            `/api/browser/accounts/${accountId}/oneclick/start`,
            { monitor: true, queue: true, login: true }
          );
          setSteps([{
            step: 'account-start',
            ok: true,
            detail: `后台启动作业 ${result.job.id}：打开聊天页后启动监听`
          }]);
          return result.job;
        }
        await post(`/api/browser/accounts/${accountId}/${action}`);
        await qc.invalidateQueries({ queryKey: ['browser-accounts'] });
      },
      action === 'start'
        ? '该账户启动作业已提交，可到日志中心查看进度'
        : action === 'stop'
          ? '该账户浏览器已停止'
          : '该账户体检完成'
    );

  const stopAccount = (accountId: string, name: string) =>
    Modal.confirm({
      title: `停止 ${name}？`,
      content: '只关闭该账户对应的 Chrome profile；其他账户通道不受影响。',
      okText: '停止',
      okButtonProps: { danger: true },
      cancelText: '取消',
      onOk: () => accountAction(accountId, 'stop')
    });

  const loginAccount = async (accountId: string) => {
    setBusy(`login-${accountId}`);
    try {
      const { job } = await post<{ job: Job }>('/api/browser/login', {
        account_id: accountId,
        keepLogin: true,
        waitMs: 6000,
        autoSolveCaptcha: true,
        captchaAttempts: 1,
        mode: 'password'
      });
      let last = job;
      for (let i = 0; i < 60; i++) {
        await new Promise((resolve) => setTimeout(resolve, 2000));
        last = await get<Job>(`/api/jobs/${job.id}`);
        if (last.status !== 'queued' && last.status !== 'running') break;
      }
      const detail = (last.result || {}) as { stage?: string; detail?: string };
      if (last.status === 'failed') {
        message.error(last.error || detail.detail || '登录作业失败');
      } else if (
        detail.stage === 'captcha'
        || detail.stage === 'sms_code'
        || detail.stage === 'sms_code_sent'
        || detail.stage === 'identity_verification'
      ) {
        message.warning(detail.detail || '登录需要人工完成验证');
      } else if (detail.stage === 'need_credentials') {
        message.error(detail.detail || '该账户没有可用凭证');
      } else {
        message.success(detail.detail || '登录已完成');
      }
      await qc.invalidateQueries({ queryKey: ['browser-accounts'] });
    } catch (error) {
      message.error(detailOf(error));
    } finally {
      setBusy(null);
    }
  };

  const qrStartAccount = (accountId: string, name: string) =>
    run(
      `qr-start-${accountId}`,
      async () => {
        const result = await post<{ job: Job }>(
          `/api/browser/accounts/${accountId}/oneclick/start`,
          { monitor: true, queue: true, login: true, login_mode: 'qr' }
        );
        setSteps([{
          step: 'account-qr-start',
          ok: true,
          detail: `后台启动作业 ${result.job.id}：请扫码，完成后自动打开聊天页并启动监听`
        }]);
        return result.job;
      },
      `${name} 扫码启动已提交`
    );

  /** 强制重启当前选择账户对应的 Chrome。 */
  const forceRestartChrome = () =>
    Modal.confirm({
      title: '强制重启浏览器',
      content:
        `会重启 ${selectedAccount?.account.name || selectedAccountId}（端口 ${selectedAccount?.account.cdp_port || '-'}）对应的 Chrome。` +
        '当前浏览器里打开的标签页会丢失（登录态存在 profile 里，不受影响）。',
      okText: '强制重启',
      okButtonProps: { danger: true },
      cancelText: '取消',
      onOk: () =>
        run(
          'chrome-force',
          async () => {
            if (!selectedAccountId) throw new Error('请先选择账户');
            const r = await post<{ job: Job }>(
              `/api/browser/accounts/${selectedAccountId}/oneclick/restart`
            );
            setSteps([{
              step: 'account-restart',
              ok: true,
              detail: `后台重启作业 ${r.job.id}，完成后自动检查最新登录态`
            }]);
            return r.job;
          },
          '已强制重启当前账户浏览器'
        )
    });

  const oneClickStop = () =>
    Modal.confirm({
      title: '一键停止',
    content:
        `会停止 ${selectedAccount?.account.name || selectedAccountId} 的监听并关闭其独立 Chrome profile，其他账户不受影响。` +
        '有作业正在执行时会被拒绝。',
      okText: '停止',
      okButtonProps: { danger: true },
      cancelText: '取消',
      onOk: () =>
        run(
          'stop',
          async () => {
            if (!selectedAccountId) throw new Error('请先选择账户');
            const r = await post<{ steps: BrowserStep[]; snapshot: BrowserStatus }>(`/api/browser/accounts/${selectedAccountId}/oneclick/stop`, {
              monitor: true
            });
            setSteps(r.steps);
            return r.snapshot;
          },
          `${selectedAccount?.account.name || selectedAccountId} 一键停止完成`
        )
    });

  const probe = () =>
    run(
      'probe',
      async () => {
        if (!selectedAccountId) throw new Error('请先选择账户');
        const r = await post<BrowserStatus>(`/api/browser/accounts/${selectedAccountId}/probe`);
        setProbeResult(r);
        const v = r.verdict || {};
        message.info(`体检结论：${v.label || '未知'}${v.reason ? ` · ${v.reason}` : ''}`);
      },
      null
    );

  const openPage = (target: 'chat' | 'workbench') =>
    run(
      'open',
      async () => {
        if (!selectedAccountId) throw new Error('请先选择账户');
        const r = await post<{ job: { id: string } }>('/api/browser/open', {
          target,
          account_id: selectedAccountId
        });
        message.info(`已派发作业 ${r.job.id}（走队列执行，稍后刷新查看）`);
      },
      target === 'chat' ? '正在打开聊天页' : '正在打开工作台'
    );

  const flowToggle = (key: 'monitor' | 'queue', on: boolean) =>
    run(
      key + (on ? '-on' : '-off'),
      async () => {
        if (!selectedAccountId) throw new Error('请先选择账户');
        if (key === 'monitor') {
          await post(`/api/browser/accounts/${selectedAccountId}/monitor/${on ? 'start' : 'stop'}`);
        }
        else await post(on ? '/api/flows/queue/start' : '/api/flows/queue/stop');
      },
      `${key === 'monitor' ? '常驻监听' : '串行队列'}已${on ? '启动' : '停止'}`
    );

  const saveChromePath = (next: string) =>
    run(
      'chrome-path',
      async () => {
        const r = await put<{ chrome_path: BrowserChromePath }>('/api/browser/chrome-path', { path: next });
        setPathInput(r.chrome_path?.configured ?? next);
      },
      next ? 'Chrome 路径已保存' : '已恢复自动检测'
    );

  const detectChrome = () =>
    run(
      'chrome-detect',
      async () => {
        const r = await get<{ chrome_path: BrowserChromePath }>('/api/browser/chrome-path', { refresh: true });
        setPathInput(null);
        message.info(
          r.chrome_path?.candidates?.length
            ? `检测到 ${r.chrome_path.candidates.length} 个 Chrome`
            : '没在默认位置找到 Chrome，请手动填写完整路径'
        );
      },
      null
    );

  /** 一键登录：切页签 → 填表 → 点登录 → 自动拖一次滑块 → 处理保持登录 */
  const doLogin = async (mode: 'password' | 'qr' = 'password') => {
    if (!selectedAccountId) {
      message.warning('请先选择账户');
      return;
    }
    setLoginRunning(true);
    setLoginStage(null);
    setSteps(null);
    try {
      const { job } = await post<{ job: Job }>('/api/browser/login', {
        account_id: selectedAccountId,
        keepLogin: true,
        waitMs: 6000,
        autoSolveCaptcha: true,
        captchaAttempts: 1,
        mode
      });
      let last = job;
      for (let i = 0; i < 60; i++) {
        await new Promise((r) => setTimeout(r, 2000));
        last = await get<Job>(`/api/jobs/${job.id}`);
        if (last.status !== 'queued' && last.status !== 'running') break;
      }
      const res = (last.result || {}) as { stage?: string; detail?: string };
      const detail = res.detail || (last.error ? String(last.error) : '') || `作业状态：${last.status}`;
      setLoginStage({ stage: res.stage || last.status, detail });
      if (last.status === 'failed') message.error(detail);
    } catch (e) {
      setLoginStage({ stage: 'error', detail: detailOf(e) });
      message.error(detailOf(e));
    } finally {
      setLoginRunning(false);
      await qc.invalidateQueries({ queryKey: ['browser-status'] });
      await qc.invalidateQueries({ queryKey: ['browser-accounts'] });
      await qc.invalidateQueries({ queryKey: ['system-health'] });
    }
  };

  /* 看门狗：只等人工处理短信验证码或扫码；登录态一变绿就立刻收尾，
     不用人工再点「立即体检」。 */
  useEffect(() => {
    if (!loginStage) return;
    const waiting = [
      'captcha', 'sms_code', 'sms_code_sent', 'identity_verification',
      'keep_login', 'submitted', 'qr_wait'
    ];
    if (!waiting.includes(loginStage.stage)) return;
    if (!login?.logged_in) return;
    const chatOpen = Number(data?.counts?.chat || 0) > 0;
    setLoginStage({
      stage: 'logged_in',
      detail: chatOpen
        ? '登录态已生效，聊天页也开着，系统可以干活了。'
        : '登录态已生效，正在自动打开聊天页（监听接入后就能收客户回复）。'
    });
    message.success('1688 登录成功，登录态已生效');
    void qc.invalidateQueries({ queryKey: ['browser-status'] });
    /* 登录后如果聊天页没开，自动开一个 —— 否则监听一直在"没有可接入的聊天窗口"上空转 */
    if (!chatOpen && !autoOpenedChat.current) {
      autoOpenedChat.current = true;
      void post('/api/browser/open', { target: 'chat', account_id: selectedAccountId })
        .then(() => message.info('已自动打开聊天页；监听接入后日志里会出现「已接入窗口」'))
        .catch(() => {
          autoOpenedChat.current = false;
        });
    }
  }, [login?.logged_in, loginStage, qc, data?.counts?.chat, selectedAccountId]);

  const columns = useMemo(
    () => [
      {
        title: '类别',
        dataIndex: 'kind_cn',
        width: 110,
        render: (v: string, r: BrowserTab) => (
          <Space size={6}>
            <Tag color={r.kind === 'chat' ? 'blue' : r.kind === 'results' ? 'geekblue' : 'default'}>{v}</Tag>
          </Space>
        )
      },
      {
        title: '标题 / 备注',
        dataIndex: 'title',
        render: (v: string, r: BrowserTab) => (
          <Space direction="vertical" size={0}>
            <Typography.Text style={{ fontSize: 12.5 }} ellipsis>
              {r.is_login_page ? '登录页（会话已失效）' : v || '-'}
            </Typography.Text>
            {r.imageId ? <Typography.Text type="secondary" style={{ fontSize: 11 }}>imageId {r.imageId}</Typography.Text> : null}
          </Space>
        )
      },
      {
        title: '地址',
        dataIndex: 'url',
        render: (v: string) => (
          <Typography.Text type="secondary" style={{ fontSize: 11.5 }} ellipsis={{ tooltip: v }}>
            {v}
          </Typography.Text>
        )
      }
    ],
    []
  );

  const checkIcon = (c: BrowserCheck) => <span className={`ais-dot ${c.level}`} />;

  return (
    <Space direction="vertical" size={16} style={{ width: '100%' }}>
      <Card
        className="ais-card ais-account-monitor-card"
        title={
          <Space>
            <SafetyCertificateOutlined />
            {t('browserMonitorTitle')}
          </Space>
        }
        extra={
          <Space size={8} wrap>
            <Tag color="blue">{t('accountsUnit', '', { count: accountItems.length })}</Tag>
            <Typography.Text type="secondary" style={{ fontSize: 12 }}>
              {t('refresh6s')}
            </Typography.Text>
          </Space>
        }
      >
        <Typography.Paragraph className="ais-account-monitor-help">
          {t('browserMonitorHelp')}
        </Typography.Paragraph>
        {accountItems.length ? (
          <div className="ais-account-monitor-scroll" role="region" aria-label={t('browserMonitorTitle')}>
            <div className="ais-account-monitor-grid">
              <div className="ais-account-monitor-row ais-account-monitor-head" role="row">
                <div className="ais-account-monitor-account" role="columnheader">{t('accountChannel')}</div>
                {ACCOUNT_CHECK_ORDER.map((key) => (
                  <Tooltip key={key} title={CHECK_HINT[key] || ACCOUNT_CHECK_LABEL[key]}>
                    <div className="ais-account-monitor-check-head" role="columnheader">
                      {ACCOUNT_CHECK_LABEL[key]}
                    </div>
                  </Tooltip>
                ))}
              </div>
              {accountItems.map((item) => {
                const checkMap = new Map((item.checks || []).map((check) => [check.key, check]));
                return (
                  <div className="ais-account-monitor-row" key={item.account.id} role="row">
                    <button
                      type="button"
                      className="ais-account-monitor-account ais-account-monitor-account-button"
                      onClick={() => setSelectedAccountId(item.account.id)}
                      title={t('switchCurrent')}
                    >
                      <span className="ais-account-monitor-name">
                        <span className={`ais-dot ${item.overall?.ok ? 'ok' : 'bad'}`} />
                        <b>{item.account.name}</b>
                        {item.account.id === selectedAccountId ? <Tag color="blue">{t('current')}</Tag> : null}
                      </span>
                      <small>
                        {item.login?.account || item.account.username} · {t('port')} {item.account.cdp_port}
                      </small>
                    </button>
                    {ACCOUNT_CHECK_ORDER.map((key, index) => {
                      const check = checkMap.get(key);
                      const state = check?.level || 'idle';
                      const detail = check
                        ? `${check.label}：${check.detail || (check.ok ? t('normal') : t('abnormal'))}`
                        : `${accountCheckLabels[key] || ACCOUNT_CHECK_LABEL[key]}：${t('noData')}`;
                      return (
                        <div className="ais-account-monitor-light-cell" key={key} role="cell">
                          <Tooltip title={detail}>
                            <span
                              className="ais-account-monitor-light"
                              role="img"
                              tabIndex={0}
                              aria-label={detail}
                            >
                              <span
                                className={`ais-dot ${state}`}
                                style={{ animationDelay: `${index * 300}ms` }}
                              />
                            </span>
                          </Tooltip>
                        </div>
                      );
                    })}
                  </div>
                );
              })}
            </div>
          </div>
        ) : (
          <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description={t('noData')} />
        )}
        <div className="ais-account-monitor-legend" aria-label="状态图例">
          <span><i className="ais-dot ok" />{t('normal')}</span>
          <span><i className="ais-dot warn" />{t('attention')}</span>
          <span><i className="ais-dot bad" />{t('abnormal')}</span>
          <span><i className="ais-dot idle" />{t('noData')}</span>
        </div>
      </Card>

      <Card
        className="ais-card"
        title={
          <Space>
            <ChromeOutlined />
            {t('browserChannelsTitle')}
          </Space>
        }
        extra={
          <Button
            type="primary"
            size="small"
            disabled={!canManage}
            loading={busy === 'accounts-start'}
            onClick={startAllAccounts}
          >
            {t('startAllInstances')}
          </Button>
        }
      >
        <Typography.Paragraph className="ais-account-monitor-help" style={{ marginBottom: 12 }}>
          {t('browserChannelsHelp')}
        </Typography.Paragraph>
        <Row gutter={[12, 12]}>
          {(accountsQ.data?.items || []).map((item) => {
            const active = !!item.cdp?.reachable;
            const loggedIn = !!item.login?.logged_in;
            return (
              <Col xs={24} xl={8} key={item.account.id}>
                <Card
                  size="small"
                  title={
                    <Space>
                      <Badge status={active ? 'success' : 'default'} />
                      {item.account.name}
                      <Tag color={active ? 'success' : 'default'}>{active ? t('monitorRunning') : t('stopped')}</Tag>
                      {item.account.id === selectedAccountId ? <Tag color="blue">{t('currentManagement')}</Tag> : null}
                    </Space>
                  }
                  extra={<Tag color={loggedIn ? 'success' : 'error'}>{loggedIn ? t('signedIn') : t('notLoggedIn')}</Tag>}
                >
                  <Descriptions column={1} size="small">
                    <Descriptions.Item label={t('portLabel')}>{item.account.cdp_port}</Descriptions.Item>
                    <Descriptions.Item label={t('loginAccount')}>{item.login?.account || item.account.username || '-'}</Descriptions.Item>
                    <Descriptions.Item label="profile">
                      <Typography.Text ellipsis={{ tooltip: item.account.profile_dir }} style={{ maxWidth: 230 }}>
                        {item.account.profile_dir}
                      </Typography.Text>
                    </Descriptions.Item>
                    <Descriptions.Item label={t('queueLabel')}>
                      {t('depth')} {item.queue?.depth ?? 0}
                      {item.queue?.current ? ` · ${t('executing')} ${item.queue.current.type}` : ` · ${t('idle')}`}
                    </Descriptions.Item>
                    <Descriptions.Item label={t('messageMonitor')}>
                      {item.monitor?.shared_from
                        ? t('sharedMonitor', '', { account: item.monitor.shared_from.toUpperCase() })
                        : item.monitor?.alive
                          ? t('runningPid', '', { pid: item.monitor.pid ?? '-' })
                          : t('notRunning')}
                    </Descriptions.Item>
                    <Descriptions.Item label={t('pagesLabel')}>
                      {t('chatCount', '', { chat: item.counts?.chat || 0 })} · {t('resultCount', '', { results: item.counts?.results || 0 })} · {t('totalCount', '', { total: item.counts?.total || 0 })}
                    </Descriptions.Item>
                  </Descriptions>
                  <Typography.Text type={item.verdict?.ok ? 'success' : 'danger'} style={{ fontSize: 12 }}>
                    {item.verdict?.label || t('noData')}{item.verdict?.reason ? `：${item.verdict.reason}` : ''}
                  </Typography.Text>
                  <Space wrap size={6} style={{ marginTop: 10 }}>
                    <Button
                      size="small"
                      disabled={!canManage || active}
                      loading={busy === `start-${item.account.id}`}
                      onClick={() => accountAction(item.account.id, 'start')}
                    >
                      {t('actionStart')}
                    </Button>
                    <Button
                      size="small"
                      icon={<LoginOutlined />}
                      disabled={!canManage || !active}
                      loading={busy === `login-${item.account.id}`}
                      onClick={() => loginAccount(item.account.id)}
                    >
                      {t('actionLogin')}
                    </Button>
                    <Button
                      size="small"
                      icon={<ScanOutlined />}
                      disabled={!canManage || !active}
                      loading={busy === `qr-start-${item.account.id}`}
                      onClick={() => qrStartAccount(item.account.id, item.account.name)}
                    >
                      {t('qrStart')}
                    </Button>
                    <Button
                      size="small"
                      icon={<SafetyCertificateOutlined />}
                      disabled={!active}
                      loading={busy === `probe-${item.account.id}`}
                      onClick={() => accountAction(item.account.id, 'probe')}
                    >
                      {t('checkup')}
                    </Button>
                    <Button
                      size="small"
                      danger
                      disabled={!canManage || !active}
                      loading={busy === `stop-${item.account.id}`}
                      onClick={() => stopAccount(item.account.id, item.account.name)}
                    >
                      {t('actionStop')}
                    </Button>
                    <Button
                      size="small"
                      type={item.account.id === selectedAccountId ? 'primary' : 'default'}
                      onClick={() => setSelectedAccountId(item.account.id)}
                    >
                      {t('manage')}
                    </Button>
                  </Space>
                </Card>
              </Col>
            );
          })}
        </Row>
        {!accountsQ.data?.items?.length ? (
          <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description={t('noData')} />
        ) : null}
      </Card>

      <Card
        className="ais-card"
        title={
          <Space>
            <ThunderboltOutlined />
            {t('oneClickControl')}
            <Tag>{selectedAccount?.account.name || t('selectAccount')} · {selectedAccount?.account.cdp_port || '-'}</Tag>
          </Space>
        }
        extra={
          overall ? (
            <Tag color={overall.ok ? 'success' : 'error'} style={{ marginInlineEnd: 0 }}>
              {overall.label}
            </Tag>
          ) : null
        }
      >
        <Select
          value={selectedAccountId || undefined}
          onChange={setSelectedAccountId}
          placeholder={t('selectManagedAccount')}
          style={{ width: 300, marginBottom: 14 }}
          options={accountItems.map((item) => ({
            value: item.account.id,
            label: `${item.account.name} · ${item.account.cdp_port} · ${item.login?.logged_in ? t('signedIn') : t('notLoggedIn')}`
          }))}
        />
        <Space size={12} wrap>
          <Button
            type="primary"
            size="large"
            icon={<ThunderboltOutlined />}
            disabled={!canManage}
            loading={busy === 'start'}
            onClick={oneClickStart}
          >
            {t('oneClickStart')}
          </Button>
          <Button
            danger
            size="large"
            icon={<PoweroffOutlined />}
            disabled={!canManage}
            loading={busy === 'stop'}
            onClick={oneClickStop}
          >
            {t('oneClickStop')}
          </Button>
          <Tooltip title={t('forceRestartTooltip')}>
            <Button
              size="large"
              icon={<ReloadOutlined />}
              disabled={!canManage}
              loading={busy === 'chrome-force'}
              onClick={forceRestartChrome}
            >
              {t('forceRestartBrowser')}
            </Button>
          </Tooltip>
          <Divider type="vertical" style={{ height: 26 }} />
          <Button icon={<SafetyCertificateOutlined />} loading={busy === 'probe'} onClick={probe}>
            {t('checkNow')}
          </Button>
          <Button icon={<ChromeOutlined />} disabled={!canManage} loading={busy === 'open'} onClick={() => openPage('chat')}>
            {t('openChatPage')}
          </Button>
          <Button icon={<CloudUploadOutlined />} disabled={!canManage} loading={busy === 'open'} onClick={() => openPage('workbench')}>
            {t('openWorkbench')}
          </Button>
          <Button
            icon={<ReloadOutlined />}
            onClick={() => {
              setProbeResult(null);
              void qc.invalidateQueries({ queryKey: ['browser-status'] });
            }}
          >
            {t('refresh')}
          </Button>
        </Space>
        {!canManage ? (
          <Typography.Text type="secondary" style={{ fontSize: 12 }}>
            {t('browserPermissionHint')}
          </Typography.Text>
        ) : null}

        <div style={{ marginTop: 12, fontSize: 12, color: 'var(--ink-muted)' }}>
          <div style={{ marginBottom: 6 }}>
            {t('currentTarget', '', {
              account: selectedAccount?.account.name || '-',
              port: selectedAccount?.account.cdp_port || '-',
            })}
          </div>
          <Space size={18} wrap>
            <span>
              <Badge className="ais-monitor-badge" status={data?.monitor?.alive ? 'success' : 'default'} /> {t('residentMonitor')}
              {data?.monitor?.alive ? ` ${t('runningPid', '', { pid: data.monitor.pid ?? '-' })}` : ` ${t('notRunning')}`}
            </span>
            <span>
              <Badge className="ais-monitor-badge" status={data?.queue?.running ? 'success' : 'default'} /> {t('serialQueue')}
              {data?.queue?.running ? ` ${t('monitorRunning')} · ${t('depth')} ${data.queue.depth ?? 0}` : ` ${t('stopped')}`}
            </span>
            <span>{t('chromeDebugPort')} {data?.target?.cdp_port ?? selectedAccount?.account.cdp_port ?? '-'}</span>
            <span style={{ wordBreak: 'break-all' }}>profile：{data?.target?.profile_dir || '-'}</span>
            {data?.at ? <span>检测时间 {fmtTime(data.at, false)}</span> : null}
          </Space>
        </div>
        <Space size={8} style={{ marginTop: 10 }} wrap>
          <Button size="small" disabled={!canManage} loading={busy === 'monitor-on'} onClick={() => flowToggle('monitor', true)}>
            {t('monitorStart')}
          </Button>
          <Button size="small" disabled={!canManage} loading={busy === 'monitor-off'} onClick={() => flowToggle('monitor', false)}>
            {t('monitorStop')}
          </Button>
          <Button size="small" disabled={!canManage} loading={busy === 'queue-on'} onClick={() => flowToggle('queue', true)}>
            {t('startAllQueues')}
          </Button>
          <Button size="small" disabled={!canManage} loading={busy === 'queue-off'} onClick={() => flowToggle('queue', false)}>
            {t('stopAllQueues')}
          </Button>
        </Space>

        {steps?.length ? (
          <div style={{ marginTop: 12 }}>
            {steps.some((s) => !s.ok) ? (
              <Alert
                type="warning"
                showIcon
                style={{ marginBottom: 8 }}
                message={`有 ${steps.filter((s) => !s.ok).length} 步没成功，看下面的原因`}
                description={
                  <ul style={{ margin: 0, paddingLeft: 18, fontSize: 12.5 }}>
                    {steps.filter((s) => !s.ok).map((s) => (
                      <li key={s.step}>
                        <b>{s.step}</b>：{s.detail}
                      </li>
                    ))}
                  </ul>
                }
              />
            ) : null}
            {steps.map((s) => (
              <div key={s.step} className="ais-health-row">
                <span>
                  <span className={`ais-dot ${s.ok ? 'ok' : 'bad'}`} />
                  {s.step}
                </span>
                <span style={{ fontSize: 12, color: 'var(--ink-muted)' }}>{s.detail}</span>
              </div>
            ))}
          </div>
        ) : null}
      </Card>

      {overall && !overall.ok ? (
        <Alert
          type="error"
          showIcon
          message="当前状态不能正常干活"
          description={<span style={{ fontSize: 12.5 }}>{overall.reason}</span>}
        />
      ) : null}

      <Card
        title={
          <Space>
            <KeyOutlined />
            {tf('1688 登录（自动滑块）')}
            <Tag>{selectedAccount?.account.name || '请选择账户'} · {selectedAccount?.account.cdp_port || '-'}</Tag>
          </Space>
        }
        extra={
          <Tag color={login.logged_in ? 'success' : 'error'} style={{ marginInlineEnd: 0 }}>
            {login.logged_in ? `已登录${login.account ? '：' + login.account : ''}` : '未登录'}
          </Tag>
        }
      >
        <Typography.Paragraph style={{ fontSize: 12.5, color: 'var(--ink-soft)', marginBottom: 10 }}>
          当前只操作 <b>{selectedAccount?.account.name || '-'}</b>（{selectedAccount?.account.cdp_port || '-'}）。
          机器负责：切换到密码登录页签 → 填该账户在 <code>.env</code> 中配置的账号密码 → 点「登录」→ <b>自动拖动一次滑块</b> → 有「保持登录」弹窗就点「保持」。
          <br />
          滑块失败或出现短信验证码时，登录页会切到前台，你再人工完成。验证完成后什么都不用点：<b>这里检测到登录态生效就会自动确认</b>。
          <br />
          不想过滑块就用<b>「扫码登录」</b>：把登录页切到前台，手机扫一下，同样自动确认。
        </Typography.Paragraph>

        <Descriptions column={2} size="small" style={{ maxWidth: 620 }}>
          <Descriptions.Item label={tf('登录配置')}>{acctValue || '未配置'}</Descriptions.Item>
          <Descriptions.Item label={tf('密码')}>
            {loginInfo.data?.has_password ? tf('已配置（不回显）') : '未配置'}
          </Descriptions.Item>
          <Descriptions.Item label={tf('凭证来源')}>
            {loginInfo.data?.using_fallback_credentials
              ? '暂用 NO1 凭证'
              : loginInfo.data?.credentials_own
                ? tf('该账户独立凭证')
                : '未配置独立凭证'}
          </Descriptions.Item>
          <Descriptions.Item label={tf('当前实例')}>{login.account || '尚未登录'}</Descriptions.Item>
        </Descriptions>

        <Space size={10} style={{ marginTop: 12 }} wrap>
          <Button type="primary" icon={<LoginOutlined />} disabled={!canManage} loading={loginRunning} onClick={() => doLogin('password')}>
            {tf('一键登录')}
          </Button>
          <Button
            icon={<ScanOutlined />}
            disabled={!canManage}
            loading={loginRunning}
            onClick={() => doLogin('qr')}
            title={tf('不填密码：把登录页切到前台，用手机扫二维码')}
          >
            {tf('扫码登录')}
          </Button>
          <Typography.Text type="secondary" style={{ fontSize: 12 }}>
            登录成功后只影响 {selectedAccount?.account.name || '当前账户'}，不会切换其他账户的 profile。
          </Typography.Text>
        </Space>

        {loginStage ? (
          <Alert
            style={{ marginTop: 12 }}
            type={
              loginStage.stage === 'logged_in'
                ? 'success'
                : loginStage.stage === 'failed' || loginStage.stage === 'need_credentials'
                  ? 'warning'
                  : 'info'
            }
            showIcon
            message={`登录进度：${loginStage.stage}`}
            description={<span style={{ fontSize: 12.5 }}>{loginStage.detail}</span>}
          />
        ) : null}

        {probeLoginPage ? (
          <Alert
            style={{ marginTop: 12 }}
            type={probeLoginPage.verdict?.state === 'captcha' || probeLoginPage.verdict?.state === 'sms_code' ? 'warning' : 'info'}
            showIcon
            message="登录页当前状态"
            description={
              <span style={{ fontSize: 12.5 }}>
                {probeLoginPage.error || probeLoginPage.verdict?.detail || '—'}
                {probeLoginPage.user_filled ? ' · 账号已填' : ' · 账号未填'}
                {probeLoginPage.pass_filled ? ' · 密码已填' : ' · 密码未填'}
              </span>
            }
          />
        ) : null}

        <div style={{ marginTop: 10, fontSize: 12, color: 'var(--ink-muted)' }}>
          多账户凭证由 <code>.env</code> 的 <code>TAOBAO_USERNAME_NOn / TAOBAO_SECRET_NOn</code> 管理；
          接口只返回账号和“是否配置密码”，不回显密码。
        </div>
      </Card>

      <Row gutter={[16, 16]}>
        <Col xs={24} lg={14}>
          <Card
            title={
              <Space>
                <SafetyCertificateOutlined />
                {tf('检测项')}
                <Tag>{selectedAccount?.account.name || '-'}</Tag>
              </Space>
            }
            extra={<Typography.Text type="secondary" style={{ fontSize: 12 }}>点「立即体检」可验证聊天页可读性</Typography.Text>}
          >
            {checks.length ? (
              checks.map((c) => (
                <div className="ais-health-row" key={c.key}>
                  <Tooltip title={CHECK_HINT[c.key] || ''}>
                    <span>
                      {checkIcon(c)}
                      {c.label}
                    </span>
                  </Tooltip>
                  <span style={{ color: c.ok ? 'var(--ink-soft)' : LEVEL_COLOR[c.level] || 'var(--ink-muted)', fontSize: 12, maxWidth: '62%', textAlign: 'right' }}>
                    {c.detail}
                  </span>
                </div>
              ))
            ) : (
              <Empty description="还没有检测结果" image={Empty.PRESENTED_IMAGE_SIMPLE} />
            )}
          </Card>
        </Col>
        <Col xs={24} lg={10}>
          <Card
            title={
              <Space>
                <LoginOutlined />
                {tf('1688 账号与登录态')}
                <Tag>{selectedAccount?.account.name || '-'}</Tag>
              </Space>
            }
            extra={
              <Tag color={login.logged_in ? 'success' : 'error'} style={{ marginInlineEnd: 0 }}>
                {login.logged_in ? '已登录' : '未登录'}
              </Tag>
            }
          >
            <Descriptions column={1} size="small" labelStyle={{ width: 96, color: 'var(--ink-muted)' }}>
              <Descriptions.Item label={tf('登录账号')}>{login.account || login.member_id || '-'}</Descriptions.Item>
              <Descriptions.Item label={tf('登录态')}>{login.validity || '-'}</Descriptions.Item>
              <Descriptions.Item label={tf('会员 cookie')}>
                {(login.markers || []).length ? (login.markers || []).join(' / ') : <Typography.Text type="secondary">无</Typography.Text>}
                {(login.weak_markers || []).length ? (
                  <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                    （另有登录页残留：{(login.weak_markers || []).join(' / ')}）
                  </Typography.Text>
                ) : null}
              </Descriptions.Item>
              <Descriptions.Item label={tf('cookie 到期')}>
                {login.nearest_expiry ? fmtTime(login.nearest_expiry, false) : '-'}
              </Descriptions.Item>
              <Descriptions.Item label={tf('服务端探测')}>
                {login.server?.ok ? (
                  <Space direction="vertical" size={0}>
                    <span>{login.server.logged_in ? '未跳转登录页（会话有效）' : '被重定向到登录页（会话已失效）'}</span>
                    <Typography.Text type="secondary" style={{ fontSize: 11.5, wordBreak: 'break-all' }}>
                      HTTP {login.server.status} · {login.server.final_url?.slice(0, 120)}
                    </Typography.Text>
                  </Space>
                ) : (
                  <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                    探测不可用：{login.server?.error || '未执行'}
                  </Typography.Text>
                )}
              </Descriptions.Item>
              <Descriptions.Item label={tf('判定')}>{data?.verdict?.reason || login.reason || '-'}</Descriptions.Item>
            </Descriptions>
            {data?.chat_note ? (
              <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                {String(data.chat_note)}
              </Typography.Text>
            ) : null}
            {data?.chat && !(data.chat as { error?: string }).error ? (
              <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                聊天页可读：会话 {(data.chat as { convs?: number }).convs ?? '-'} 条 ·
                登录名 {((data.chat as { nicks?: string[] }).nicks || []).join('/') || '-'}
              </Typography.Text>
            ) : null}
          </Card>
        </Col>
      </Row>

      <Card
        title={<Space><ChromeOutlined />{selectedAccount?.account.name || '当前账户'}打开的页面（{data?.pages?.length ?? 0}）</Space>}
        styles={{ body: { paddingTop: 8 } }}
        extra={
          data?.counts ? (
            <Typography.Text type="secondary" style={{ fontSize: 12 }}>
              聊天 {data.counts.chat ?? 0} / 搜索 {data.counts.search ?? 0} / 结果 {data.counts.results ?? 0} / 其它{' '}
              {data.counts.other ?? 0}
              {data.counts.login_page ? ` · 登录页 ${data.counts.login_page}` : ''}
            </Typography.Text>
          ) : null
        }
      >
        {data?.pages?.length ? (
          <Table<BrowserTab>
            size="small"
            rowKey="id"
            pagination={false}
            dataSource={data.pages}
            columns={columns}
            scroll={{ x: 640 }}
          />
        ) : (
          <Empty description="浏览器里没有可用页面" image={Empty.PRESENTED_IMAGE_SIMPLE} />
        )}
      </Card>

      <Card
        title={
          <Space>
            <ChromeOutlined />
            {tf('Chrome 路径设置')}
          </Space>
        }
        extra={
          <Space size={6}>
            <Tag color={chromePath?.source === 'setting' ? 'blue' : chromePath?.source === 'env' ? 'gold' : 'default'}>
              {chromePath?.source_cn || '自动检测'}
            </Tag>
            {chromePath?.exists ? <Tag color="success">已找到</Tag> : <Tag color="error">未找到</Tag>}
          </Space>
        }
      >
        <Descriptions column={1} size="small" labelStyle={{ width: 110, color: 'var(--ink-muted)' }}>
          <Descriptions.Item label={tf('当前生效')}>
            {chromePath?.resolved ? (
              <Typography.Text style={{ fontSize: 12 }} copyable>
                {chromePath.resolved}
              </Typography.Text>
            ) : (
              <Typography.Text type="danger" style={{ fontSize: 12 }}>
                没找到 chrome.exe ——「一键启动」会失败，请在下面填完整路径
              </Typography.Text>
            )}
          </Descriptions.Item>
          <Descriptions.Item label={tf('调试 profile')}>
            <Typography.Text style={{ fontSize: 12 }} copyable>
              {data?.target?.profile_dir || chromePath?.profile_dir || '-'}
            </Typography.Text>
          </Descriptions.Item>
          {chromePath?.candidates?.length ? (
            <Descriptions.Item label={tf('自动检测到')}>
              <Space direction="vertical" size={2}>
                {chromePath.candidates.map((c) => (
                  <Typography.Link key={c} style={{ fontSize: 12 }} onClick={() => setPathInput(c)}>
                    {c}
                  </Typography.Link>
                ))}
              </Space>
            </Descriptions.Item>
          ) : null}
        </Descriptions>

        <Space.Compact style={{ width: '100%', marginTop: 10 }}>
          <Input
            value={pathValue}
            onChange={(e) => setPathInput(e.target.value)}
            placeholder="留空 = 自动检测（Program Files / Program Files (x86) / LOCALAPPDATA）"
            disabled={!canManage}
            allowClear
          />
          <Button type="primary" disabled={!canManage} loading={busy === 'chrome-path'} onClick={() => saveChromePath(pathValue.trim())}>
            保存
          </Button>
          <Button disabled={!canManage} loading={busy === 'chrome-path'} onClick={() => saveChromePath('')}>
            恢复自动检测
          </Button>
          <Button disabled={!canManage} loading={busy === 'chrome-detect'} onClick={detectChrome}>
            重新检测
          </Button>
        </Space.Compact>
        <div style={{ marginTop: 8, fontSize: 12, color: 'var(--ink-muted)' }}>
          保存的是本机 chrome.exe 的完整路径（例如 <code>C:\Program Files\Google\Chrome\Application\chrome.exe</code>），
          只影响「一键启动」时拉起哪个浏览器，不会改动你日常使用的 Chrome。
          {chromePath?.env_value ? ` 环境变量 CHROME_EXE 当前是 ${chromePath.env_value}，页面设置优先。` : ''}
          {!canManage ? '（当前身份仅可查看，需“状态监控操作”权限才能修改）' : ''}
        </div>
      </Card>

      {probeResult ? (
        <Card title={<Space><SyncOutlined />体检原始结果</Space>} styles={{ body: { paddingTop: 10 } }}>
          <Typography.Paragraph style={{ fontSize: 12, color: 'var(--ink-soft)', marginBottom: 8 }}>
            「立即体检」会读一次聊天页（只读）：核心文档在不在、会话列表能不能读出来、页面上有没有登录框。
          </Typography.Paragraph>
          <pre className="ais-json">{JSON.stringify({ verdict: probeResult.verdict, chat: probeResult.chat, login: { account: probeResult.login?.account, validity: probeResult.login?.validity } }, null, 2)}</pre>
        </Card>
      ) : null}
    </Space>
  );
}
