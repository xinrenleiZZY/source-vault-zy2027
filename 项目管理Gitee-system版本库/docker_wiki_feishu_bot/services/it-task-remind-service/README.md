# it-task-remind-service

JXSpace 管理中心第三方模块：**IT任务提醒**。

- 模块 ID：`it-task-remind`
- 服务目录：`services/it-task-remind-service/`（相对项目根 `E:\2026ZZY\docker_wiki_feishu_bot`）
- 容器端口：`8000`（仅 Docker 内网）
- 数据源：飞书多维表格 `IT任务排期进度情况`
- 出口：飞书群「IT部」
- 前端：`jxspace-web` 原生页 `src/app/it-task-remind/page.tsx`（`ui.mode=platform`，不用 iframe）

## 一、它做什么

每天 **10:00** 读一次多维表格：

1. 只取 `状态 = 未开始` 的记录；
2. 只取 `IT对接人员` 非空的记录（空的直接跳过，不播报）；
3. 按 IT 对接人分组，在「IT部」群 @ 到本人，每人一节列出任务（P0→P3 排序，带部门与预计完成时间）；
4. 当天没有符合条件的任务 → **不发送**，只落一条状态记录；
5. 同一天同一份内容只发一次（按内容摘要去重），当天状态变了重跑会再发新的。

## 二、两个必须知道的坑

**1. 表里的 `open_id` 不能直接用来 @。**
表里 14 个 IT 对接人中有 7 个的 ID 属于旧租户/别的应用（调通讯录返回 `41050`，且不在群里）。
所以本模块**只按姓名归一匹配当前群成员**：`IT部A班-张莺弋`、`张莺弋`、`IT部A班-张莺弋-桓荣` 都归到同一个人。
匹配不到的人仍会列在消息里并标注「群内未匹配到该成员」，不会静默漏掉。

**2. 读表和发群必须是同一个飞书应用。**
`open_id` 是「应用维度」的，换应用就是另一串。本模块两处都用 `cli_aa67dafa34b85d03`（openclaw配置(新)）。

## 三、目录

```
it-task-remind-service/          # 放进 services/
├─ Dockerfile
├─ requirements.txt
├─ module.json                   # 平台读这个：id / pages / ui / tasks(cron 0 10 * * *) / database
├─ config.module.json            # 业务配置：表、群、字段名、噪声词
├─ .env.example                  # 运行时环境变量模板
├─ app/
│  ├─ main.py                    # /health /meta /openapi.json /api/it-task-remind/*
│  ├─ runtime.py                 # 配置、密钥、飞书依赖探针
│  ├─ scheduler.py               # 每天 10:00 触发
│  └─ reminder/
│     ├─ feishu.py               # 令牌 / 读表 / 群成员 / 发文本
│     ├─ match.py                # 姓名归一与 @ 解析
│     ├─ message.py             # 消息渲染
│     ├─ state.py               # 运行态存储：DATABASE_URL 优先，否则本地文件
│     └─ service.py              # 主流程与状态
├─ tests/
│  ├─ test_logic.py              # 姓名归一 / 消息渲染
│  └─ test_service.py            # 筛选 / 去重 / 无任务不发（假 Feishu）
└─ web/it-task-remind/page.tsx   # 原生页源码，复制到 jxspace-web，不属于容器
```

## 四、部署（194）

平台扫描的是 `services/*-service/module.json`（实测 `newbie-track` 的 `source` 为
`/app/project/services/newbie-track-service`），所以目录层级不要改。

### 第 1 步：原生页（jxspace-web）

```powershell
# 在 E:\2026ZZY\docker_wiki_feishu_bot 下
Copy-Item .\services\it-task-remind-service\web\it-task-remind `
          .\jxspace-web\src\app\it-task-remind -Recurse
```

然后重建前端（`jxspace-web`），否则 `/it-task-remind` 会 404。

### 第 2 步：业务容器

1. 把整个 `it-task-remind-service` 目录放到：
   `E:\2026ZZY\docker_wiki_feishu_bot\services\it-task-remind-service\`
2. 项目 `.env` 增加（不要提交真实值）：
   ```
   IT_REMIND_APP_SECRET=<飞书应用 App Secret>
   IT_REMIND_SERVICE_TOKEN=<随机长串>
   ```
3. 打开 `http://192.168.40.194:7500/settings/modules`，在「源码自动部署」里找到
   `it-task-remind`，点**构建并安装**。

   若平台配了 `JXSPACE_MODULE_ADMIN_TOKEN`，安装接口需带请求头 `X-JXSpace-Admin-Token: <值>`
   （页面上点按钮时前端会带）。

平台会自动：构建镜像 → 建容器 → 接 `docker_wiki_feishu_bot_default` 网络 →
按 `module.json` 建库（失败则回退本地 volume `jxspace-module-it-task-remind-data:/app/data`）→
等 `/health` 返回 `ok` → 写入目录注册与功能中心。

运行态去重状态跟着存储走：有 `DATABASE_URL` 就写 `jxspace_it_task_remind.it_remind_state`，
回退时写 `/app/data/state.json`（volume 保留，容器重建不丢）。

## 五、接口

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/health` | 真实探针：配置 / 密钥 / 飞书令牌与群成员 / 存储；返回 `database: up｜down` 与 `scheduler: {enabled, alive}`；飞书探针缓存 300 秒 |
| GET | `/meta` | 模块元信息 |
| GET | `/openapi.json` | FastAPI 自带 |
| GET | `/api/it-task-remind/preview` | 只读预览今日会 @ 谁、发什么原文 |
| POST | `/api/it-task-remind/run?force=true` | 立即发送一次（force 忽略当天去重） |
| GET | `/api/it-task-remind/state` | 最近发送记录与调度状态 |

`IT_REMIND_SERVICE_TOKEN` 非空时，`/api/*` 需要带 `Authorization: Bearer <token>`。

## 六、调度与幂等

- 只有一个调度器（进程内线程）；`module.json.tasks` 仅用于目录展示，不会自动建调度器。
- 命中 `10:00` 后当天最多尝试 3 次（`IT_REMIND_MAX_ATTEMPTS`），失败写日志并经 `/health` 暴露。
- 去重键：日期 + 内容摘要；重复执行不重复发消息。

## 七、配置改动入口

只改 `config.module.json`：

- 换表：`source.app_token` / `source.table_id`
- 换群：`notify.chat_id`
- 字段改名：`fields.*`（名字进配置，代码里不写死中文字段）
- 只工作日提醒：`skip_weekend: true`
