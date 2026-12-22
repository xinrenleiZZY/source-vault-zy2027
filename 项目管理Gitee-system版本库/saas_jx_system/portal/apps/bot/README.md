# 小汇助手 · 飞书机器人

把门户的小汇智能搜索接进飞书，支持群聊 @ 提问、私聊提问、多轮追问，
以及 ASIN 经营数据查询（复用门户的经营利润分析工具）。

## 架构

```
飞书（WebSocket 长连接，无需公网地址）
  → xiaohui-bot 容器
  → portal-api POST /api/search/llm/stream（服务账号 JWT）
  → 文本回复
```

内网部署即可：机器人主动连 `open.feishu.cn`，不需要域名、证书或端口映射。

## 飞书后台配置

1. 开发者后台 → 应用「小汇助手」→ 添加应用能力 → **机器人**
2. 权限管理：开通 `im:message`（接收消息）、`im:message:send_as_bot`（发消息）
3. 事件与回调 → 订阅方式选 **使用长连接接收事件**
4. 添加事件：`im.message.receive_v1`（接收消息）
5. 发布版本，并把机器人添加到目标群（或由成员私聊）

> 群聊里默认需要 @小汇助手 才响应；私聊直接发消息。发送「新对话」可清空上下文。

## 配置

`.env` 中：

```env
FEISHU_APP_ID=cli_xxx
FEISHU_APP_SECRET=xxx
BOT_PORTAL_USERNAME=xiaohui-bot
BOT_PORTAL_PASSWORD=xxx
# 可选：账号属于多个租户时指定；留空自动选门户默认租户
BOT_PORTAL_TENANT_ID=
BOT_PORTAL_TENANT_CODE=
BOT_ALLOWED_CHAT_IDS=          # 空=不限群
BOT_REQUIRE_MENTION=true
BOT_MENTION_NAMES=小汇助手,小汇
BOT_HISTORY_TURNS=3
FEISHU_IDENTITY_ALLOWED_CHAT_IDS=oc_xxx   # 身份采集测试群白名单
FEISHU_IDENTITY_CAMPAIGN_ID=attendance_identity_20261127
FEISHU_CREDENTIALS_API_URL=http://portal-api:8000/api/knowledge/feishu/credentials
FEISHU_IDENTITY_DEFAULT_BOT_NAME=小汇助手(新)
# 逗号分隔；只给需要接收卡片点击的额外机器人建立 WebSocket
FEISHU_IDENTITY_ACTIVE_BOTS=
```

门户服务账号通过管理端创建（`POST /api/users`），建议分配 `gm` 角色：
小汇的检索逻辑里只有 `admin`/`gm` 能看到全部应用与虚拟机（普通角色只能看到
显式授权给该角色的资源）。该账号只被机器人用于搜索接口。

## 部署

```powershell
docker compose up -d --build xiaohui-bot feishu-identity-api
docker compose logs -f xiaohui-bot
```

发送身份确认测试卡：

```powershell
docker exec xiaohui-bot python -m feishu_identity.cli send-card `
  --chat-id oc_xxx --campaign-id attendance_identity_20261127
```

查看采集结果（`open_id` 默认脱敏）：

```powershell
docker exec xiaohui-bot python -m feishu_identity.cli list
docker exec xiaohui-bot python -m feishu_identity.cli health
```

飞书私聊小汇也可执行：

```text
身份帮助
身份管理卡片
群聊管理卡片
机器人管理卡片
身份认证卡片
管理员认证卡片
群成员收集卡片
身份采集启动 oc_xxx <FEISHU_IDENTITY_API_TOKEN> [批次ID]
身份采集启动 虾掌柜(新) oc_xxx <FEISHU_IDENTITY_API_TOKEN> [批次ID]
身份名单 <FEISHU_IDENTITY_API_TOKEN> [群ID] [txt|json]
身份名单 <FEISHU_IDENTITY_API_TOKEN> json
身份白名单添加 <FEISHU_IDENTITY_API_TOKEN> oc_xxx [备注]
身份白名单修改 <FEISHU_IDENTITY_API_TOKEN> oc_xxx 开发群
身份白名单移除 <FEISHU_IDENTITY_API_TOKEN> oc_xxx
身份白名单列表 <FEISHU_IDENTITY_API_TOKEN>
申请临时令牌 <永久令牌> <1h|4h|1d|7d>
更换永久令牌 <原永久令牌> <管理密码>
确认更换永久令牌 <管理密码>
机器人列表 <FEISHU_IDENTITY_API_TOKEN>
机器人启用 <FEISHU_IDENTITY_API_TOKEN> 虾掌柜(新)
使用身份认证 <令牌> <1d|1w|1m|1y> [open_id或姓名]
管理员认证 <永久令牌> <管理密码> [1d|1w|1m|1y] [open_id或姓名]
身份认证待审核 <管理密码>
通过身份认证 <管理密码> <申请ID>
```

身份管理命令只在私聊执行；群聊中发送时只提示切换私聊，不会回显令牌。
`身份名单` 会发送 UTF-8 TXT 或 JSON 附件，聊天正文只显示人数和文件名，完整
`open_id` 与员工信息在附件中。其他系统也可调用管理 API，详见
`feishu_identity/API.md`。

日志出现 `starting feishu websocket long connection ...` 且无报错即已连上。

## 问答示例

```
@小汇助手 长城在哪里
@小汇助手 B076CD95WM 2026-01-01 到 2026-04-25 的毛利润
@小汇助手 那它的毛利率是多少
@小汇助手 新对话
```
