# newbie-track-service

JXSpace 管理中心第三方模块：**新人带教跟踪**。

- 模块 ID：`newbie-track`
- 容器名：`newbie-track-service`
- 端口：`8000`（仅 Docker 内网）
- 目录：`services/newbie-track-service/`
- 数据库：`hzx_newbie_track`（`database.enabled=true`，由平台自动建库）

## 一、它做什么

把原来「手动跑脚本」的 6 个时间点搬进常驻服务：

| 时间（周一至周六） | 动作 |
|---|---|
| 17:30 | 首次提醒未填新人 |
| 17:50 | 二次提醒 |
| 18:00 | 汇总填报结果，给带教发待复核确认单 |
| 09:00 | 带教复核提醒一 |
| 09:30 | 带教复核提醒二 |
| 10:00 | 复核超时，升级主管 |

同时每 20 秒轮询群消息，带教回复「1」即视为确认（按 `msg_id` 幂等）。

## 二、目录结构

```
newbie-track-service/
├─ Dockerfile
├─ requirements.txt
├─ module.json          # 平台读这个：id / 页面 / 6 条 cron / 建库
├─ config.module.json   # 业务配置（群、表、open_id 映射），不含密钥
├─ .env.example         # 运行时环境变量模板
├─ app/
│  ├─ main.py           # /health /meta /api/newbie-track/*
│  ├─ runtime.py        # Engine 单例组装
│  ├─ scheduler.py      # 6 个时间点 + 回执轮询
│  ├─ pgstate.py        # state 落 PostgreSQL（无库时回退文件）
│  └─ newbie_track/     # 原业务包，逻辑未改（含 15 条单测）
├─ ui/index.html        # 模块页面：今日应填/已填/未填/待复核
└─ tests/test_api.py
```

## 三、部署（194）

1. 把整个 `newbie-track-service` 目录放到：

   ```
   E:\2026ZZY\docker_wiki_feishu_bot\services\newbie-track-service\
   ```

2. 在项目的 `.env` 增加（值由管理员填，勿提交）：

   ```
   NEWBIE_TRACK_APP_SECRET=<飞书应用 Secret>
   NEWBIE_TRACK_SERVICE_TOKEN=<随机长串>
   ```

3. 打开 `http://192.168.40.194:7500/settings/modules`，在「源码自动部署」区
   找到 `newbie-track`，点**构建并安装**。

4. 平台会自动：构建镜像 → 创建容器 → 加入 `docker_wiki_feishu_bot_default`
   → 建库 `hzx_newbie_track` → 等 `/health` 通过 → 注册进功能中心。

## 四、接口

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/health` | 检查数据库与调度线程 |
| GET | `/meta` | 模块元数据 |
| GET | `/api/newbie-track/status?day=YYYY-MM-DD` | 今日（或指定日）填报状态 |
| POST | `/api/newbie-track/run?slot=17:30` | 手动触发某个时间点（幂等） |
| POST | `/api/newbie-track/reply` | 手动投递回执 `{sender,text,msg_id}` |
| POST | `/api/newbie-track/reload` | 重新加载 `config.module.json` |

除 `/health`、`/meta` 外都需要 `Authorization: Bearer <NEWBIE_TRACK_SERVICE_TOKEN>`（Token 为空时不校验，仅限联调）。

## 五、调度归属（重要）

**同一业务只能有一个调度器。** 本模块默认自带进程内调度
（`NEWBIE_TRACK_SCHEDULER=true`）。`module.json` 里的 6 条 cron 也会出现在
平台任务列表。

- 若平台确实会按 cron 回调 `/api/newbie-track/run`，请把环境变量改成
  `NEWBIE_TRACK_SCHEDULER=false`，避免两个调度器同时跑。
- 即使两边同时触发也不会重复发消息 —— Engine 按「日期+时间点+收件人」去重。

## 六、状态存储

- 有 `DATABASE_URL`：state 存 `newbie_track_state` 表（一行 JSONB），容器重建不丢。
- 无 `DATABASE_URL`：回退 `data/state.json`，**容器重建会丢**，`/health` 会显示
  `state: file`。生产必须让平台注入数据库。

## 七、本地自检

```powershell
python -m compileall app
python -m unittest discover -s tests -v
```

## 八、排障

| 现象 | 检查 |
|---|---|
| 安装后 502 | `docker logs newbie-track-service`；确认服务名与端口 |
| `/health` 返回 `degraded` 且 `error` 含「缺少飞书凭证」 | `.env` 未注入 `NEWBIE_TRACK_APP_SECRET` |
| 401 | 两边 `NEWBIE_TRACK_SERVICE_TOKEN` 不一致 |
| 到点没发消息 | 先看 `/status` 的 `missing` 是否为空；表空即无人可提醒 |
| 同一时间点重复发 | 检查是否同时开了进程内调度与平台 cron |
