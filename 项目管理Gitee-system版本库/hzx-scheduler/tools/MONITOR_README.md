# HZX 机器人实时监控

这套监控只做读取和上报，不停止任务、不修改数据库、不重启机器人。

- `collector.py`：集中采集端，提供实时页面、状态事件、关键 API 请求和重复告警。
- `hzx-monitor-agent.ps1`：采集核心与 Windows 托盘模式，默认每 10 秒检测。
- `install-hzx-monitor-tray.ps1`：一条命令完成安装、开机启动和托盘启动。
- `uninstall-hzx-monitor-tray.ps1`：停止托盘、移除开机启动及可选数据。
- `check-hzx.ps1`：保留原有一次性深度排查，不影响实时监控。

## 一条 PowerShell 命令安装

采集端升级到 `2.2` 后，目标机器无需预先复制文件。直接执行：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -Command "& ([scriptblock]::Create((Invoke-WebRequest -UseBasicParsing 'http://192.168.40.194:6199/download/install-hzx-monitor-tray.ps1').Content)) -Collector 'http://192.168.40.194:6199/collect' -Tag '财务部-电脑01'"
```

安装器会自动执行：

- 从采集端下载最新监控代理。
- 安装到 `%LOCALAPPDATA%\HZXMonitorTray`。
- 生成托盘图标、`config.json`、日志目录和启动快捷方式。
- 注册当前用户开机自启动。
- 启动系统托盘并开始上报。
- 清理旧版 `HZX-Bot-Monitor-Agent` headless 计划任务，避免双实例。

升级时重复执行同一命令即可，现有 `config.json` 和日志会保留。需要重置配置时追加
`-Force`。采集端启用 `COLLECTOR_TOKEN` 时追加 `-Token "令牌"`。

也可以先把 `tools` 目录复制到目标机器，再运行本地安装器：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\install-hzx-monitor-tray.ps1 `
  -Collector "http://192.168.40.194:6199/collect" -Tag "财务部-电脑01"
```

## 能抓到的信息

- 哪台机器正在运行调度器，以及它的机器名、别名、主 IP、操作系统和时区。
- 调度器是通过 Docker、Python 进程还是非标准端口启动的。
- 容器名、镜像、宿主机端口、Compose 项目目录和启动时间。
- 数据库里的机器人名称、App ID、Open ID，以及任务总数和启用数。
- `/api/app-info` 指纹，即使容器名和端口改过也能识别。
- `agent_online`、`bot_started`、`bot_stopped`、`bot_instance_changed` 等状态变化。
- 同一 App ID 出现在多台在线机器上时，页面顶部直接告警。
- 精确记录以下两个实际发出请求的来源机器、时间、App ID、任务和触发方式：
  - `/open-apis/auth/v3/tenant_access_token/internal`
  - `/open-apis/im/v1/messages?receive_id_type=chat_id`
- 同一个任务在 5 分钟内由多台机器调用 `messages`，或同一 App ID 在多台机器调用
  `tenant_access_token` 时，页面直接告警。

代理不会上报 App Secret、SMTP 密码、数据库密码、Webhook 地址或 Webhook Secret。
请求审计也不会记录消息正文、Access Token、Authorization 或目标会话 ID。

> 飞书接口使用 HTTPS，仅检查端口无法看到 URL 路径。因此精确路径监控要求目标
> 机器的调度器包含本次的 `backend/app/request_audit.py` 和 `feishu.py` 审计代码。
> 只复制 `hzx-monitor-agent.ps1` 仍能发现重复进程，但看不到旧版本程序的 URL 路径。

## 1. 更新采集端和调度器

当前采集端容器已经把项目的 `tools` 目录挂载到 `/tools`。更新 `collector.py`
和 `backend/app` 后，执行：

```powershell
docker compose build app
docker compose up -d --no-deps app
docker restart hzx-collector
```

确认版本：

```powershell
Invoke-RestMethod http://127.0.0.1:6199/health
```

返回的 `version` 应为 `2.2`。监控页面：

```text
http://192.168.40.194:6199/
http://192.168.40.194:6199/monitor
```

原始 JSON：

```text
http://192.168.40.194:6199/api/monitor
```

采集端机器需要允许其他机器访问 `6199/TCP`。

## 2. 托盘功能

托盘右键菜单可以：

- 查看最近检测状态、HZX 机器人是否运行、关键飞书请求次数。
- 立即检测并上报。
- 暂停或恢复自动监控。
- 开关当前用户开机自启动。
- 打开实时监控页面、`config.json` 或日志目录。
- 退出托盘。

不传 `-Tag` 时会自动按主 IP 命名。托盘检测到本机出现 HZX 调度器、发出
`tenant_access_token` 或 `messages / chat_id` 请求时，会在右下角显示气泡提示。

安装目录：

```text
%LOCALAPPDATA%\HZXMonitorTray
```

日志与状态：

```text
%LOCALAPPDATA%\HZXMonitorTray\logs\agent.log
%LOCALAPPDATA%\HZXMonitorTray\logs\status.json
```

托盘退出后，可通过开始菜单“HZX 定时任务监控托盘”重新打开。

## 3. 检测参数

默认检查 `6100`、`6111`、`6900` 端口，并自动加入 Docker 发布的端口。
如果调度器使用了其他固定端口，可追加：

```powershell
-WatchPorts 6100,6111,6900,6123
```

对于 Docker 部署，代理会自动通过 `docker exec` 读取调度器容器内的：

```text
/app/data/feishu-request-audit.jsonl
```

如果调度器直接运行在宿主机，可以用 `-AuditFile` 指定审计文件：

```powershell
-AuditFile "D:\HZX-Scheduler\data\feishu-request-audit.jsonl"
```

## 4. 可选：限制上报权限

采集端默认允许局域网写上报。需要限制时，在 `hzx-collector` 容器中设置环境变量
`COLLECTOR_TOKEN`，然后让每台代理带同一个令牌启动：

```powershell
... -Token "你的随机长令牌"
```

页面和查询接口仍可只读访问；没有令牌的 POST 会返回 `401`。

## 状态说明

- `运行中`：心跳在线，并且至少发现一个调度器运行实例。
- `在线 / 未运行`：代理在线，但机器上未发现调度器。
- `心跳超时 / 上次运行`：机器失联，最后状态是运行中，需要检查机器或代理。
- `离线`：心跳超时，最后状态也未发现运行实例。

重复告警优先按机器人 App ID 分组；数据库无法读取时按 HZX 应用名称兜底。
因此容器改名、更换宿主机端口都不会影响识别。

关键 API 重复告警只统计最近 5 分钟内仍在线的机器：

- `messages / chat_id`：按 App ID + 任务 ID 分组，最直接证明同一任务被重复发送。
- `tenant_access_token`：按 App ID 分组，用于发现多个程序同时尝试使用同一机器人。

页面下方会列出最近 24 小时的请求审计；原始 JSON 在 `/api/monitor` 的
`requests` 和 `duplicate_request_groups` 字段中。

## 卸载

可在 Windows“设置 - 应用”卸载，或者运行：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass `
  -File "$env:LOCALAPPDATA\HZXMonitorTray\uninstall-hzx-monitor-tray.ps1"
```

默认保留配置和日志；彻底删除时追加 `-RemoveData`。
