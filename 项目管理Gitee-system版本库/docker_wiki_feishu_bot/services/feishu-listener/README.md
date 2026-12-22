# feishu-listener

飞书事件长连接监听服务。服务进程常驻，但只在配置的工作日时间窗口内启动
`lark-oapi` WebSocket 连接：

- 默认连接窗口：`Asia/Shanghai` 时区周一至周五 `08:00-10:00`
- 默认机器人：`cli_aa63224f03381d0f`
- 默认监听群：`oc_573f1235277381b02df28ba6c2f01609`（开发部-桓荣）
- 卡片点击事件：`card.action.trigger`
- 消息事件：`im.message.receive_v1`

事件按天追加到 `/app/listener-data/events_YYYYMMDD.jsonl`。按钮回复和引用消息
会被记录，供后续批次统计使用。

关键环境变量：

| 变量 | 默认值 |
| --- | --- |
| `FEISHU_LISTENER_APP_ID` | `cli_aa63224f03381d0f` |
| `FEISHU_LISTENER_CHAT_IDS` | `oc_573f1235277381b02df28ba6c2f01609`，多个群用逗号分隔 |
| `FEISHU_LISTENER_START_HOUR` | `8` |
| `FEISHU_LISTENER_END_HOUR` | `10` |
| `FEISHU_LISTENER_WEEKDAYS` | `1,2,3,4,5` |
| `FEISHU_LISTENER_TIMEZONE` | `Asia/Shanghai` |
