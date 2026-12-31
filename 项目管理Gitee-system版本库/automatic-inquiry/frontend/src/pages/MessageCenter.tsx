import { useEffect, useMemo, useRef, useState } from 'react';
import {
  Alert,
  Avatar,
  Badge,
  Button,
  Empty,
  Image,
  Input,
  Select,
  Space,
  Spin,
  Switch,
  Tag,
  Tooltip,
  Typography,
  message as antMessage,
} from 'antd';
import {
  CheckCircleOutlined,
  ClockCircleOutlined,
  CustomerServiceOutlined,
  ReloadOutlined,
  SendOutlined,
  UserOutlined,
  WarningOutlined,
} from '@ant-design/icons';
import { useQuery, useQueryClient } from '@tanstack/react-query';

import { detailOf, get, post } from '../api/client';
import { useAuth } from '../auth/AuthContext';
import dayjs from 'dayjs';

type AccountStatus = {
  id: string;
  name: string;
  source: string;
  status: string;
  sdk_version: string;
  login_ok: boolean;
  bound: boolean;
  queue_size: number;
  last_poll_at: number;
  last_reconcile_at: number;
  last_event_at: number;
  last_error: string;
};

type StatusResponse = {
  accounts: AccountStatus[];
  counts: {
    conversations: number;
    messages: number;
    pending_sends: number;
  };
};

type Conversation = {
  account_id: string;
  conv_key: string;
  conv_name: string;
  peer_name: string;
  self_name: string;
  source_unread_count: number;
  unread_count: number;
  last_message_id: string;
  last_message_preview: string;
  last_message_role: string;
  last_message_at: number;
  source: string;
  manual_takeover: boolean;
  manual_takeover_by: string;
  campaign_ids: number[];
};

type ChatMessage = {
  account_id: string;
  conv_key: string;
  message_id: string;
  source_message_id: string;
  source: string;
  role: 'supplier' | 'buyer' | 'system';
  sender_name: string;
  receiver_name: string;
  sent_at: number;
  message_type: string;
  text_content: string;
  image_url: string;
  link_url: string;
  raw_type: string;
  send_status: string;
};

const TYPE_LABEL: Record<string, string> = {
  text: '文字',
  image: '图片',
  card: '卡片',
  other: '其他',
};

function fmtAt(value = 0) {
  if (!value) return '-';
  const at = dayjs(value);
  return at.isSame(dayjs(), 'day') ? at.format('HH:mm') : at.format('MM-DD HH:mm');
}

function newRequestId() {
  try {
    return crypto.randomUUID();
  } catch {
    return `${Date.now()}-${Math.random().toString(16).slice(2)}`;
  }
}

function safeHttpUrl(value: string) {
  try {
    const url = new URL(value);
    return url.protocol === 'http:' || url.protocol === 'https:' ? url.toString() : '';
  } catch {
    return '';
  }
}

function renderTextWithLinks(text: string) {
  const parts = text.split(/(https?:\/\/[^\s<>]+)/gi);
  return parts.map((part, index) => {
    const href = /^https?:\/\//i.test(part) ? safeHttpUrl(part) : '';
    return href ? (
      <Typography.Link
        key={`${href}-${index}`}
        href={href}
        target="_blank"
        rel="noopener noreferrer"
        style={{ wordBreak: 'break-all' }}
      >
        {part}
      </Typography.Link>
    ) : <span key={`text-${index}`}>{part}</span>;
  });
}

export default function MessageCenter() {
  const { can } = useAuth();
  const queryClient = useQueryClient();
  const [accountId, setAccountId] = useState('');
  const [category, setCategory] = useState<'all' | 'unread' | 'takeover'>('all');
  const [keywordInput, setKeywordInput] = useState('');
  const [keyword, setKeyword] = useState('');
  const [active, setActive] = useState<Conversation | null>(null);
  const [draft, setDraft] = useState('');
  const [sending, setSending] = useState(false);
  const [loadingOlder, setLoadingOlder] = useState(false);
  const [syncing, setSyncing] = useState(false);
  const scrollRef = useRef<HTMLDivElement | null>(null);
  const canSend = can('ais:task:execute');

  const statusQuery = useQuery({
    queryKey: ['message-center-status'],
    queryFn: () => get<StatusResponse>('/api/message-center/status'),
    refetchInterval: 15_000,
  });

  useEffect(() => {
    if (accountId || !statusQuery.data?.accounts.length) return;
    const firstReady = statusQuery.data.accounts.find((item) => item.login_ok && item.bound)
      || statusQuery.data.accounts[0];
    setAccountId(firstReady.id);
  }, [accountId, statusQuery.data?.accounts]);

  const conversations = useQuery({
    queryKey: ['message-center-conversations', accountId, category, keyword],
    queryFn: () => get<{ items: Conversation[]; total: number }>('/api/message-center/conversations', {
      account_id: accountId,
      category,
      keyword: keyword || undefined,
      limit: 300,
      offset: 0,
    }),
    enabled: !!accountId,
    refetchInterval: 15_000,
  });

  const messages = useQuery({
    queryKey: ['message-center-messages', active?.account_id, active?.conv_key],
    queryFn: () => get<{ items: ChatMessage[] }>('/api/message-center/messages', {
      account_id: active!.account_id,
      conv_key: active!.conv_key,
      limit: 300,
    }),
    enabled: !!active,
    refetchInterval: 5_000,
  });

  useEffect(() => {
    const source = new EventSource('/api/message-center/events');
    const refresh = () => {
      void queryClient.invalidateQueries({ queryKey: ['message-center-conversations'] });
      void queryClient.invalidateQueries({ queryKey: ['message-center-messages'] });
      void queryClient.invalidateQueries({ queryKey: ['message-center-status'] });
    };
    source.onmessage = refresh;
    source.addEventListener('ready', refresh);
    return () => source.close();
  }, [queryClient]);

  useEffect(() => {
    const node = scrollRef.current;
    if (node) node.scrollTop = node.scrollHeight;
  }, [active?.conv_key, messages.data?.items.length]);

  const selectedAccount = useMemo(
    () => statusQuery.data?.accounts.find((item) => item.id === accountId),
    [accountId, statusQuery.data?.accounts],
  );

  useEffect(() => {
    if (!active || active.account_id !== accountId) {
      setActive(null);
    }
  }, [accountId, active]);

  const refreshNow = async () => {
    setSyncing(true);
    try {
      const result = await post<{ results: Array<{ ok: boolean; changed?: number; fetched?: number; error?: string }> }>(
        '/api/message-center/sync',
        { account_id: accountId },
      );
      const item = result.results[0];
      if (item?.ok) {
        antMessage.success(`已刷新：变更 ${item.changed || 0} 条，补取会话 ${item.fetched || 0} 个`);
      } else {
        antMessage.error(item?.error || '刷新失败');
      }
      await queryClient.invalidateQueries({ queryKey: ['message-center'] });
    } catch (error) {
      antMessage.error(detailOf(error));
    } finally {
      setSyncing(false);
    }
  };

  const toggleTakeover = async (enabled: boolean) => {
    if (!active) return;
    try {
      await post('/api/message-center/takeover', {
        account_id: active.account_id,
        conv_key: active.conv_key,
        enabled,
      });
      setActive({ ...active, manual_takeover: enabled });
      antMessage.success(enabled ? '已开启人工接管' : '已恢复自动处理');
      await queryClient.invalidateQueries({ queryKey: ['message-center-conversations'] });
    } catch (error) {
      antMessage.error(detailOf(error));
    }
  };

  const selectConversation = (item: Conversation) => {
    const next = { ...item, unread_count: 0 };
    setActive(next);
    queryClient.setQueriesData<{ items: Conversation[]; total: number }>(
      { queryKey: ['message-center-conversations'] },
      (current) => current ? {
        ...current,
        items: current.items.map((row) => (
          row.account_id === item.account_id && row.conv_key === item.conv_key
            ? { ...row, unread_count: 0 }
            : row
        )),
      } : current,
    );
    void post('/api/message-center/read', {
      account_id: item.account_id,
      conv_key: item.conv_key,
      message_id: item.last_message_id,
    }).then(() => {
      void queryClient.invalidateQueries({ queryKey: ['message-center-conversations'] });
    }).catch(() => {
      void queryClient.invalidateQueries({ queryKey: ['message-center-conversations'] });
    });
  };

  const sendReply = async () => {
    const text = draft.trim();
    if (!active || !text || sending || !canSend) return;
    setSending(true);
    try {
      await post('/api/message-center/replies', {
        account_id: active.account_id,
        conv_key: active.conv_key,
        text,
        client_request_id: newRequestId(),
      });
      setDraft('');
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ['message-center-messages'] }),
        queryClient.invalidateQueries({ queryKey: ['message-center-conversations'] }),
      ]);
      antMessage.success('回复已进入账户发送队列');
    } catch (error) {
      antMessage.error(detailOf(error));
    } finally {
      setSending(false);
    }
  };

  const loadOlder = async () => {
    if (!active || loadingOlder) return;
    setLoadingOlder(true);
    try {
      const result = await post<{ ok: boolean; loaded: number; exhausted: boolean }>(
        '/api/message-center/history',
        {
          account_id: active.account_id,
          conv_key: active.conv_key,
          count: 50,
        },
      );
      if (result.loaded) {
        antMessage.success(`已加载 ${result.loaded} 条更早消息`);
      } else {
        antMessage.info('没有更多可加载的历史消息');
      }
      await queryClient.invalidateQueries({ queryKey: ['message-center-messages'] });
    } catch (error) {
      antMessage.error(detailOf(error));
    } finally {
      setLoadingOlder(false);
    }
  };

  return (
    <div className="ais-message-center">
      <div className="ais-message-center-toolbar">
        <div>
          <Typography.Title level={3} style={{ margin: 0 }}>消息中心</Typography.Title>
          <Typography.Text type="secondary">
            账户级实时会话 · WebIM SDK 只读同步 · 回复进入原发送队列
          </Typography.Text>
        </div>
        <Space wrap>
          <Select
            value={accountId || undefined}
            style={{ width: 180 }}
            options={(statusQuery.data?.accounts || []).map((item) => ({
              value: item.id,
              label: `${item.name} · ${item.id.toUpperCase()}`,
            }))}
            onChange={setAccountId}
          />
          <Tag
            icon={selectedAccount?.bound ? <CheckCircleOutlined /> : <WarningOutlined />}
            color={selectedAccount?.bound && selectedAccount?.login_ok ? 'success' : 'warning'}
          >
            {selectedAccount?.bound && selectedAccount?.login_ok ? 'SDK 已连接' : 'SDK 未就绪'}
          </Tag>
          <Button icon={<ReloadOutlined />} loading={syncing} onClick={() => void refreshNow()}>
            立即同步
          </Button>
        </Space>
      </div>

      {selectedAccount?.last_error ? (
        <Alert
          type="warning"
          showIcon
          message="当前账户 SDK 采集异常"
          description={selectedAccount.last_error}
          style={{ marginBottom: 12 }}
        />
      ) : null}

      <div className="ais-message-center-shell">
        <aside className="ais-message-center-sidebar">
          <div className="ais-message-center-filters">
            <Input.Search
              allowClear
              value={keywordInput}
              placeholder="搜索客户、会话或最新消息"
              onChange={(event) => {
                setKeywordInput(event.target.value);
                if (!event.target.value) setKeyword('');
              }}
              onSearch={(value) => setKeyword(value.trim())}
            />
            <div className="ais-message-center-tabs">
              {([
                ['all', '全部'],
                ['unread', '未读'],
                ['takeover', '人工接管'],
              ] as const).map(([value, label]) => (
                <Button
                  key={value}
                  type={category === value ? 'primary' : 'text'}
                  size="small"
                  onClick={() => setCategory(value)}
                >
                  {label}
                </Button>
              ))}
            </div>
          </div>
          <div className="ais-message-center-conversations">
            {conversations.isLoading ? (
              <div className="ais-message-center-loading"><Spin /></div>
            ) : !(conversations.data?.items || []).length ? (
              <Empty description="暂无会话" image={Empty.PRESENTED_IMAGE_SIMPLE} />
            ) : conversations.data!.items.map((item) => (
              <button
                type="button"
                key={`${item.account_id}:${item.conv_key}`}
                className={`ais-message-center-conversation ${active?.account_id === item.account_id && active?.conv_key === item.conv_key ? 'active' : ''}`}
                onClick={() => selectConversation(item)}
              >
                <Avatar icon={<UserOutlined />} style={{ flex: '0 0 auto', background: '#e87532' }} />
                <span className="ais-message-center-conversation-main">
                  <span className="ais-message-center-conversation-top">
                    <strong>{item.conv_name || item.peer_name || '未知会话'}</strong>
                    <small>{fmtAt(item.last_message_at)}</small>
                  </span>
                  <span className="ais-message-center-conversation-bottom">
                    <span>
                      {item.last_message_role === 'buyer' ? '我方：' : ''}
                      {item.last_message_preview || '暂无消息'}
                    </span>
                    <Badge count={item.unread_count} size="small" overflowCount={99} />
                  </span>
                  {item.manual_takeover ? (
                    <span className="ais-message-center-takeover-tag">人工接管</span>
                  ) : null}
                </span>
              </button>
            ))}
          </div>
        </aside>

        <section className="ais-message-center-thread">
          {!active ? (
            <div className="ais-message-center-empty">
              <CustomerServiceOutlined />
              <Typography.Title level={4}>选择一个客户开始查看</Typography.Title>
              <Typography.Text type="secondary">
                消息直接从账户 WebIM SDK 获取，不需要打开或切换 1688 会话。
              </Typography.Text>
            </div>
          ) : (
            <>
              <header className="ais-message-center-thread-head">
                <div>
                  <Typography.Title level={4} style={{ margin: 0 }}>
                    {active.conv_name || active.peer_name || '未知客户'}
                  </Typography.Title>
                  <Typography.Text type="secondary">
                    {active.account_id.toUpperCase()} · {active.conv_key}
                  </Typography.Text>
                </div>
                <Space>
                  <Tooltip title="开启后暂停自动回复，仅由业务人员回复">
                    <Space size={6}>
                      <span>人工接管</span>
                      <Switch
                        checked={active.manual_takeover}
                        disabled={!canSend}
                        onChange={(checked) => void toggleTakeover(checked)}
                      />
                    </Space>
                  </Tooltip>
                </Space>
              </header>

              <div className="ais-message-center-messages" ref={scrollRef}>
                {!!messages.data?.items.length ? (
                  <div className="ais-message-center-load-more">
                    <Button size="small" loading={loadingOlder} onClick={() => void loadOlder()}>
                      加载更早消息
                    </Button>
                  </div>
                ) : null}
                {messages.isLoading ? (
                  <div className="ais-message-center-loading"><Spin /></div>
                ) : messages.isError ? (
                  <Alert type="error" showIcon message="消息加载失败" description={detailOf(messages.error)} />
                ) : !(messages.data?.items || []).length ? (
                  <Empty description="该会话暂时没有可显示的逐条消息" image={Empty.PRESENTED_IMAGE_SIMPLE} />
                ) : messages.data!.items.map((item) => {
                  const own = item.role === 'buyer';
                  return (
                    <div key={item.message_id} className={`ais-message-center-row ${own ? 'own' : ''}`}>
                      <div className="ais-message-center-bubble-wrap">
                        <div className="ais-message-center-meta">
                          <span>{own ? (item.sender_name || '我方') : (item.sender_name || active.conv_name)}</span>
                          <span>{fmtAt(item.sent_at)}</span>
                          {item.message_type !== 'text' ? <Tag>{TYPE_LABEL[item.message_type] || item.message_type}</Tag> : null}
                        </div>
                        <div className="ais-message-center-bubble">
                          {item.image_url ? (
                            <Image
                              src={item.image_url}
                              width={220}
                              style={{ borderRadius: 8, display: 'block' }}
                              fallback="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='220' height='120'%3E%3Crect width='220' height='120' fill='%23f2f2f2'/%3E%3Ctext x='110' y='64' text-anchor='middle' fill='%23999'%3E图片加载失败%3C/text%3E%3C/svg%3E"
                            />
                          ) : null}
                          {item.text_content ? (
                            <span>{renderTextWithLinks(item.text_content)}</span>
                          ) : null}
                          {safeHttpUrl(item.link_url) ? (
                            <Typography.Link
                              href={safeHttpUrl(item.link_url)}
                              target="_blank"
                              rel="noopener noreferrer"
                              style={{ width: 'fit-content', wordBreak: 'break-all' }}
                            >
                              打开消息链接
                            </Typography.Link>
                          ) : null}
                          {!item.image_url && !item.text_content ? <span>（{TYPE_LABEL[item.message_type] || '非文本消息'}）</span> : null}
                        </div>
                        {own ? (
                          <div className={`ais-message-center-send-state ${item.send_status}`}>
                            {item.send_status === 'pending' ? <ClockCircleOutlined /> : null}
                            {item.send_status === 'sent' ? <CheckCircleOutlined /> : null}
                            {item.send_status === 'failed' ? <WarningOutlined /> : null}
                            {item.send_status === 'pending' ? '发送中'
                              : item.send_status === 'sent' ? '已发送'
                                : item.send_status === 'failed' ? '发送失败'
                                  : '已接收'}
                          </div>
                        ) : null}
                      </div>
                    </div>
                  );
                })}
              </div>

              <footer className="ais-message-center-composer">
                <Input.TextArea
                  value={draft}
                  onChange={(event) => setDraft(event.target.value)}
                  placeholder={canSend ? '输入消息，Enter 发送，Shift + Enter 换行' : '当前账号没有发送权限'}
                  autoSize={{ minRows: 2, maxRows: 5 }}
                  maxLength={50000}
                  disabled={!canSend}
                  onKeyDown={(event) => {
                    if (
                      event.key === 'Enter'
                      && !event.shiftKey
                      && !event.ctrlKey
                      && !event.metaKey
                      && !event.nativeEvent.isComposing
                    ) {
                      event.preventDefault();
                      void sendReply();
                    }
                  }}
                />
                <Button
                  type="primary"
                  icon={<SendOutlined />}
                  loading={sending}
                  disabled={!canSend || !draft.trim()}
                  onClick={() => void sendReply()}
                >
                  发送
                </Button>
              </footer>
            </>
          )}
        </section>
      </div>
    </div>
  );
}

