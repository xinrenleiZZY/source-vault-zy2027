# 以下是JXSpace采购管理系统完整的全栈设计方案

---

## 完整架构设计方案

### 一、总体架构

```
┌─────────────────────────────────────────────────────────────────┐
│                        Docker Host                              │
│                                                                 │
│  ┌──────────┐          ┌──────────────────────────────┐        │
│  │ Python   │          │  Next.js 15 (App Router)     │        │
│  │ FastAPI  │◄──HTTP──►│  + React 19                  │        │
│  │ (后端API)│   7501   │                               │        │
│  │          │          │  Server Components (RSC)      │        │
│  │ • 任务引擎│          │  Server Actions               │        │
│  │ • 飞书Bot│          │  API Routes (email/代理)      │        │
│  │ • 文件IO │          │                               │        │
│  │ • 邮箱发送│          │  GitHub Profile 风格 UI       │        │
│  └────┬─────┘          └──────────┬───────────────────┘        │
│       │                           │                            │
│       ▼                           ▼                            │
│  ┌────────────┐          ┌──────────────────┐                  │
│  │ tasks.json │          │  Browser          │                  │
│  │settings.jsn│          │  :7500/dashboard  │                  │
│  │ logs/      │          │                   │                  │
│  └────────────┘          └──────────────────┘                  │
└─────────────────────────────────────────────────────────────────┘
```

| 服务 | 端口 | 技术栈 | 职责 |
|------|------|--------|------|
| **Web 前端** | **7500** | Next.js 15 + React 19 + Tailwind CSS | SSR/RSC 渲染、GitHub Profile 风格 UI |
| **API 后端** | **7501** | Python FastAPI | 任务调度、飞书消息、邮箱发送、文件IO |

### 二、目录结构

```
docker_wiki_feishu_bot/
├── jxspace-web/                          # Next.js 15 前端（新建）
│   ├── src/
│   │   ├── app/
│   │   │   ├── layout.tsx            # 根布局（主题、导航）
│   │   │   ├── page.tsx              # / → Dashboard 仪表盘
│   │   │   ├── dashboard/
│   │   │   │   └── page.tsx          # 综合仪表盘（主页面）
│   │   │   ├── tasks/
│   │   │   │   ├── page.tsx          # 任务列表（RSC）
│   │   │   │   └── [id]/page.tsx     # 任务详情（RSC）
│   │   │   ├── monitor/page.tsx      # 任务监控
│   │   │   ├── settings/
│   │   │   │   ├── page.tsx          # 设置页
│   │   │   │   └── email/page.tsx    # 邮箱配置+反馈
│   │   │   ├── logs/page.tsx         # 系统日志
│   │   │   └── api/                  # Next.js API Routes
│   │   │       ├── email/send/route.ts   # 邮箱发送（提取的QQ配置）
│   │   │       └── proxy/[...path]/route.ts  # 代理到Python后端
│   │   └── components/
│   │       ├── DashboardStats.tsx     # 统计卡片（RSC）
│   │       ├── GroupSendRecord.tsx    # 群发送记录（RSC）
│   │       ├── SenderRecord.tsx       # 发送人记录（RSC）
│   │       ├── RunLogFeed.tsx         # 运行日志流（RSC）
│   │       ├── ThemeToggle.tsx        # 主题切换（Client）
│   │       ├── NavSidebar.tsx         # 左侧导航（类似GitHub）
│   │       └── ProfileCard.tsx        # 应用简介卡片
│   ├── tailwind.config.ts
│   ├── next.config.ts
│   └── package.json
│
├── jxspace-api/                          # Python FastAPI 后端（新建）
│   ├── main.py                       # FastAPI 入口
│   ├── email_sender.py               # 提取的邮箱发送代码
│   ├── task_routes.py                # 任务CRUD API
│   ├── bot_routes.py                 # 飞书机器人 API
│   ├── stats_routes.py               # 统计 API
│   ├── settings_routes.py            # 设置 API
│   └── requirements.txt
│
├── jxspace-framework/                      # 原 PyQt5 项目（保留不动）
├── docker-compose.yml                # 新编排文件
├── scrape_lingxing.py                # 原文件不动
└── .env                              # 环境变量
```

### 三、Dashboard 页面详细布局（GitHub Profile 风格）

```
┌──────────────────────────────────────────────────────────────┐
│  [logo] JXSpace采购管理系统         🌙  🔔          [avatar]      │
│  ──────────────────────────────────────────────────────────  │
│                                                               │
│  ┌──────────────┐  ┌──────────────────────────────────────┐  │
│  │  Profile Card │  │  📊 运行统计                         │  │
│  │  ┌────────┐   │  │  ┌──────────────────────────────┐   │  │
│  │  │ avatar │   │  │  │ ████████████░░░░  1,234 次   │   │  │
│  │  └────────┘   │  │  │ ██████████████     56 次/今日 │   │  │
│  │  JXSpace采购管理系统  │  │  │                              │   │  │
│  │  V4.0.0       │  │  │ ✅ 成功 1,200   ❌ 失败 34   │   │  │
│  │  @IT-钟       │  │  │ 成功率: 97.2%                │   │  │
│  │  ───────────  │  │  │ ───────────                  │   │  │
│  │  📞 180...    │  │  │ 🟢 运行中 2  ⏸️ 暂停 3      │   │  │
│  │  ───────────  │  │  └──────────────────────────────┘   │  │
│  │  🌙 深色模式   │  │                                    │  │
│  │  ☀️ 亮色模式   │  │  ┌──────────────────────────────┐  │  │
│  └──────────────┘  │  │  👥 群发送记录 Top5            │  │  │
│                     │  │  测试群        ████  9 次     │  │  │
│  ┌──────────────┐   │  │  运营群        ██    3 次     │  │  │
│  │ ⚙️ 快捷设置   │   │  用户私聊       █     1 次     │  │  │
│  │               │   │  ───────────────────────         │  │  │
│  │ ☐ 错误自动上报 │   │  📤 发送人记录 Top5            │  │  │
│  │ ✉️ err@qq.com │   │  ou_76619...  ██████████  9 次  │  │  │
│  │               │   │  ou_33048...  ███████    7 次   │  │  │
│  │ 🔄 检查更新   │   │  ───────────────────────         │  │  │
│  │ ✉️ 邮箱反馈   │   │                               │  │  │
│  └──────────────┘   │  └──────────────────────────────┘  │  │
│                     │                                    │  │
│  ┌──────────────┐   │  ┌──────────────────────────────┐  │  │
│  │ 📋 应用信息   │   │  │ 📜 最近运行日志              │  │  │
│  │ 名称: JXSpace... │   │  │ [10:00] 生产日报 ✅ 1.3s    │  │  │
│  │ 版本: V4.0.0  │   │  │ [09:00] 库存提醒 ✅ 2.1s    │  │  │
│  │ 开发: IT-钟   │   │  │ [08:00] 销售汇总 ❌ 超时     │  │  │
│  │ 电话: 180... │   │  │ [07:00] 对账任务 ✅ 0.8s    │  │  │
│  └──────────────┘   │  │                          [→全部] │  │
│                     │  └──────────────────────────────┘  │  │
│                     │                                    │  │
│  ┌──────────────┐   │  ┌──────────────────────────────┐  │  │
│  │ 📎 快捷入口   │   │  │ 📈 24h 运行趋势              │  │  │
│  │ 任务管理     │   │  │  ▁▂▃▄▅▆▇██▇▆▅▄▃▂▁          │  │  │
│  │ 任务监控     │   │  │  06:00        12:00    18:00  │  │  │
│  │ 系统日志     │   │  └──────────────────────────────┘  │  │
│  └──────────────┘   │                                    │  │
│                     └──────────────────────────────────────┘  │
└──────────────────────────────────────────────────────────────┘
```

### 四、关键数据流

```
用户请求 /dashboard
       │
       ▼
Next.js Server Component (RSC)
       │
       ├── fetch("http://jxspace-api:7501/api/stats")      → 运行统计
       ├── fetch("http://jxspace-api:7501/api/tasks")       → 任务列表
       ├── fetch("http://jxspace-api:7501/api/logs?limit=5") → 最近日志
       └── fetch("http://jxspace-api:7501/api/settings")    → 配置
       │
       ▼
    SSR 渲染完整 HTML（包含所有数据）
       │
       ▼
    Browser 显示 → Client Components 接管交互
       │
       ├── 主题切换 → Cookie + RSC 重新渲染
       ├── 邮箱反馈 → Server Action → Python API /api/email/send
       └── 设置保存 → Server Action → Python API /api/settings
```

### 五、邮箱功能提取（已从 PyQt5 中摘出）

**QQ 邮箱配置参数：**

| 参数 | 值 | 来源 |
|------|-----|------|
| SMTP 服务器 | `smtp.qq.com` | `app.py` EmailWorker |
| 端口 | `587` (TLS) | `app.py` EmailWorker |
| 发件地址 | `2787326121@qq.com` | `app.py` EmailWorker |
| 授权码 | `nfjrsfsqiorkdega` | `app.py` EmailWorker |
| 默认收件人 | `2787326121@qq.com` | `settings.json` err_email |

**Next.js API Route 实现思路：**
```typescript
// src/app/api/email/send/route.ts
// 使用 nodemailer，复用上述 QQ 配置
```

### 六、RSC / Client Component 拆分策略

| 组件 | 类型 | 原因 |
|------|------|------|
| `DashboardStats` | **RSC** | 纯展示，数据在服务端获取 |
| `GroupSendRecord` | **RSC** | 纯展示，数据聚合统计 |
| `SenderRecord` | **RSC** | 纯展示 |
| `RunLogFeed` | **RSC** | 纯展示，可加自动刷新 |
| `ProfileCard` | **RSC** | 静态信息 |
| `ThemeToggle` | **Client** | 需要交互 + 写 Cookie |
| `EmailFeedback` | **Client** | 表单交互 |
| `SettingsForm` | **Client** | 表单交互 + Server Action |

### 七、Docker 编排

```yaml
services:
  jxspace-web:      # Next.js 15 → :7500
    build: ./jxspace-web
    ports: ["7500:3000"]
    depends_on: [jxspace-api]

  jxspace-api:      # Python FastAPI → :7501
    build: ./jxspace-api
    ports: ["7501:8000"]
    volumes:
      - ./jxspace-framework/tasks.json:/app/data/tasks.json
      - ./jxspace-framework/settings.json:/app/data/settings.json
      - ./jxspace-framework/logs:/app/data/logs
```

### 八、部署后的访问方式

| 地址 | 用途 |
|------|------|
| `http://localhost:7500/dashboard` | **综合仪表盘**（主页面） |
| `http://localhost:7500/tasks` | 任务管理 |
| `http://localhost:7500/monitor` | 任务监控 |
| `http://localhost:7500/settings` | 设置页 |
| `http://localhost:7500/settings/email` | 邮箱配置+反馈 |
| `http://localhost:7500/logs` | 系统日志 |

---

**这个方案你觉得如何？** 确认后我开始按以下顺序实现：

1. 创建 `jxspace-api/` — Python FastAPI 后端 + 邮箱代码提取
2. 创建 `jxspace-web/` — Next.js 15 项目 + Dashboard 页面
3. 更新 `docker-compose.yml` — 双服务编排
4. 更新 `entrypoint.sh` — 启动新架构