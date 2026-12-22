import { useMemo, useState, type ReactNode } from 'react';
import {
  Badge, Button, Drawer, Empty, Grid, Popconfirm, Popover, Segmented,
  Space, Tag, Tooltip, Typography, message
} from 'antd';
import {
  BellOutlined,
  CheckCircleOutlined,
  CloseCircleOutlined,
  DeleteOutlined,
  InfoCircleOutlined,
  WarningOutlined
} from '@ant-design/icons';
import { useNavigate } from 'react-router-dom';

import { useNotifications, type NotificationType } from '../notifications/NotificationContext';
import { detailOf } from '../api/client';
import { fmtTime } from '../utils/format';

const TYPE_ICON: Record<NotificationType, ReactNode> = {
  info: <InfoCircleOutlined />,
  success: <CheckCircleOutlined />,
  warning: <WarningOutlined />,
  error: <CloseCircleOutlined />
};

export default function NotificationCenter() {
  const navigate = useNavigate();
  const screens = Grid.useBreakpoint();
  const isMobile = screens.md === false;
  const {
    notifications, unreadCount, acknowledge, markRead, markAllRead, clearRead
  } = useNotifications();
  const [open, setOpen] = useState(false);
  const [filter, setFilter] = useState<'all' | 'unread'>('all');

  const visible = useMemo(
    () => filter === 'unread' ? notifications.filter((item) => !item.read) : notifications,
    [filter, notifications]
  );
  const readCount = useMemo(
    () => notifications.reduce((count, item) => count + (item.read ? 1 : 0), 0),
    [notifications]
  );

  const handleClearRead = async () => {
    try {
      const deleted = await clearRead();
      message.success(`已清理 ${deleted} 条已读通知`);
    } catch (error) {
      message.error(detailOf(error));
    }
  };

  const openDetail = (id: string, href?: string) => {
    if (!href) return;
    markRead(id, true);
    setOpen(false);
    navigate(href);
  };

  const toolsAndList = (
    <>
      <div className="ais-notification-tools">
        <Segmented
          size="small"
          value={filter}
          onChange={(value) => setFilter(value as 'all' | 'unread')}
          options={[
            { label: `全部 ${notifications.length}`, value: 'all' },
            { label: `未读 ${unreadCount}`, value: 'unread' }
          ]}
        />
      </div>

      <div className="ais-notification-list">
        {visible.length ? visible.map((item) => (
          <div
            className={`ais-notification-item${item.read ? '' : ' is-unread'}`}
            key={item.id}
          >
            <span className={`ais-notification-type is-${item.type}`}>{TYPE_ICON[item.type]}</span>
            <div className="ais-notification-body">
              <div className="ais-notification-title-row">
                <Typography.Text strong={!item.read}>{item.title}</Typography.Text>
                <Typography.Text type="secondary" className="ais-notification-time">
                  {fmtTime(item.createdAt, true)}
                </Typography.Text>
              </div>
              {item.description ? (
                <Typography.Paragraph
                  type="secondary"
                  ellipsis={{ rows: 2, tooltip: item.description }}
                  className="ais-notification-description"
                >
                  {item.description}
                </Typography.Paragraph>
              ) : null}
              <Space size={2} wrap>
                {!item.acknowledged ? (
                  <Button
                    size="small"
                    type="primary"
                    ghost
                    onClick={() => acknowledge(item.id)}
                  >
                    我知道了
                  </Button>
                ) : (
                  <Tag color="default" style={{ marginInlineEnd: 0 }}>已确认</Tag>
                )}
                <Button type="link" size="small" onClick={() => markRead(item.id, !item.read)}>
                  {item.read ? '标为未读' : '标为已读'}
                </Button>
                {item.href ? (
                  <Button type="link" size="small" onClick={() => openDetail(item.id, item.href)}>
                    查看详情
                  </Button>
                ) : null}
              </Space>
            </div>
          </div>
        )) : (
          <Empty
            image={Empty.PRESENTED_IMAGE_SIMPLE}
            description={filter === 'unread' ? '没有未读通知' : '暂无通知'}
          />
        )}
      </div>
    </>
  );

  const headActions = (
    <Space size={0} wrap>
      <Button type="link" size="small" disabled={!unreadCount} onClick={markAllRead}>
        全部已读
      </Button>
      <Popconfirm
        title="清理全部已读通知？"
        description="清理后已读记录会从通知中移除，未读通知不受影响。"
        okText="清理"
        cancelText="取消"
        okButtonProps={{ danger: true }}
        onConfirm={handleClearRead}
      >
        <Button
          type="link"
          size="small"
          danger
          icon={<DeleteOutlined />}
          disabled={!readCount}
        >
          清理已读
        </Button>
      </Popconfirm>
    </Space>
  );

  const content = (
    <div className="ais-notification-panel">
      <div className="ais-notification-head">
        <div>
          <Typography.Title level={5} style={{ margin: 0 }}>通知</Typography.Title>
          <Typography.Text type="secondary" style={{ fontSize: 12 }}>
            {unreadCount ? `${unreadCount} 条未读` : '暂无未读通知'}
          </Typography.Text>
        </div>
        {headActions}
      </div>
      {toolsAndList}
    </div>
  );

  const bellButton = (interactive: boolean) => (
    <Tooltip title={unreadCount ? `${unreadCount} 条未读通知` : '通知'}>
      <Badge count={unreadCount} size="small" overflowCount={99} offset={[-2, 3]}>
        <Button
          type="text"
          shape="circle"
          icon={<BellOutlined />}
          aria-label={unreadCount ? `通知，${unreadCount} 条未读` : '通知'}
          aria-expanded={open}
          onClick={interactive ? () => setOpen((value) => !value) : undefined}
        />
      </Badge>
    </Tooltip>
  );

  if (isMobile) {
    return (
      <>
        {bellButton(true)}
        <Drawer
          placement="right"
          width="100%"
          open={open}
          onClose={() => setOpen(false)}
          className="ais-notification-drawer"
          title={(
            <Space size={8}>
              <BellOutlined />
              <span>通知</span>
              <Typography.Text type="secondary" style={{ fontSize: 12, fontWeight: 400 }}>
                {unreadCount ? `${unreadCount} 条未读` : '暂无未读通知'}
              </Typography.Text>
            </Space>
          )}
          extra={headActions}
        >
          <div className="ais-notification-panel is-mobile">{toolsAndList}</div>
        </Drawer>
      </>
    );
  }

  return (
    <Popover
      content={content}
      trigger="click"
      placement="bottomRight"
      open={open}
      onOpenChange={setOpen}
      arrow={false}
      rootClassName="ais-notification-popover"
    >
      {bellButton(false)}
    </Popover>
  );
}
