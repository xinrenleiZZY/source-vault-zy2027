# 产品部设计跟进独立服务

将产品部提醒、人员、群聊、调度、日志和异常清单从 `jxspace-api` 中拆成独立
FastAPI 服务。主系统通过 `/api/product/*` 代理访问。

## 端点

```text
GET  /health
GET  /meta

/api/product/reminders/*
/api/product/schedules/*
/api/product/logs/*
/api/product/group-chats/*
/api/product/abnormal/*
/api/product/design-checks/*
```

## 环境变量

| 变量 | 说明 |
|---|---|
| `DATABASE_URL` | PostgreSQL；为空时使用本地 SQLite |
| `JXSPACE_PROJECT_DIR` | 项目根目录，默认 `/app/project` |
| `JXSPACE_DATA_DIR` | settings.json 所在目录，默认 `/app/data` |
| `PRODUCT_DATA_DIR` | 分析缓存目录，默认服务自己的 data |
| `PRODUCT_SERVICE_TOKEN` | 服务间 Token |
| `PRODUCT_BACKEND` | `service` 时默认启用本服务调度 |
| `PRODUCT_SERVICE_SCHEDULER_ENABLED` | 可选覆盖调度开关 |

## 多机器人

机器人在 `JXSPACE_DATA_DIR/settings.json` 的 `bot_accounts` 中维护。产品部
使用 `app_id` 作为稳定标识，不会通过 API 返回 `app_secret`。

- `/product/group-chats`：为每个群选择发送机器人；未绑定群使用默认机器人。
- `/product/persons`：为每名人员分别维护不同机器人对应的 `open_id`。
- 群提醒的 `@` 提及使用该群绑定机器人下的 `open_id`。
- 未绑定机器人的群与旧数据兼容，继续使用 `bot_accounts` 第一项。

映射存储在独立表 `group_bot_mappings` 和 `person_bot_identities` 中，
服务启动时会自动建表，不需要重建已有业务表。

## 配置中心

产品部页面 `/product/config` 支持配置：

- 设计跟进默认机器人：读取设计跟进表、逐人提醒和异常清单使用。
- 设计确认默认机器人：确认群未绑定机器人时使用。
- Wiki 节点 Token：设计跟进表读取与数据预览使用。

配置保存在 `product_settings` 表。页面保存后，下一次任务读取配置时立即
生效，不需要重启 `product-service`。环境变量仍作为首次使用时的默认值。

## 设计任务承接确认

工作日 `09:00` 向名单内每名设计人员私聊发送个人确认卡；私聊失败时只对
该人员回退到群提醒。`09:30` 仍向群发送汇总，并私聊孙玥逐人结果。
长连接事件在 `08:00-10:00` 由 `feishu-listener` 接收。

- `design_persons`：启用的设计人员名单及其 `open_id`。
- `design_check_batches`：每日正式批次或手工测试批次。
- `design_check_recipients`：批次内人员快照和回复结果。
- `design_check_recipient_deliveries`：逐人卡片、群兜底和回执消息记录。
- `design_check_summary_deliveries`：09:30 汇总的分通道投递记录。
- 回复通过 `batch_id`、提醒 `message_id` 关联具体批次和原始提醒。
- 同一人员同一批次只记录一次，非名单人员不会写入回复。
- 截止时间后的有效回复标记为“逾期回复”。
- 写入成功后在原私聊发送 `记录结果 / 最新记录时间`；09:25 前覆盖时更新原回执。
- 工作日 `09:20` 和 `09:29:30` 优先补查名单人员自己的私聊；仅在私聊失败且
  已发送群兜底卡片的批次中，补查短时间窗口内引用该卡片的回复，按
  `message_id` 去重。

统计页面：`/product/design-checks`，可按日期和批次查看人员回复状态。

## 当前边界

- 产品部业务逻辑、调度器和运行日志归本服务。
- 仍然复用根目录的飞书客户端和 Bot 发送模块。
- 第一版复用同一个 PostgreSQL；表名保持不变。
