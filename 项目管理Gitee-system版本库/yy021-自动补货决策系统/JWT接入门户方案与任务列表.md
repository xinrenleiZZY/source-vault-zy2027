# 自动补货决策系统 · 接入企业门户 JWT 单点登录（SSO）方案与任务列表

> **2026-11-26 v3 迁移说明**：本文第三至七章保留为历史实施记录，其中共享
> `JWT_SECRET`、HS256、`user_id` 主键和 `6680` 登录入口均已过期。
> 当前实现以门户指南 v3.0 为准：登录入口 `6690`、API/JWKS `6681`、
> RS256 + JWKS、`iss/aud=portal`、`uid + tid` 身份键和 SSO state 防护。

> **目标门户**：企业应用门户 · 192.168.40.194（portal-web `:6680` / portal-api `:6681` / portal-db `:6682`）
> **本系统**：自动补货决策系统 · 192.168.40.34（web `:9100` / api `:9101` / db `:5433`，容器 `auto_replenish_*`）
> **方案依据**：`E:\2026ZZY\应用门户系统\saas_jx_system\JWT接入开发指南.md`（方案B：一次性 code → 服务端换 token）
> **已落地同类案例**：`saas_jx_system\接入JWT方案任务列表_20260902_164904.md`（HZX ASIN 智能搜索，同一方案已跑通，可参照）
> **编写日期**：2026-10-14　**最近实施**：2026-11-02　**状态**：第一阶段已实施并部署

## 实施结果（2026-11-02）

- [x] 后端新增门户 JWT 验签、当前用户、角色依赖与服务身份令牌。
- [x] 新增 `/api/auth/sso-redirect`、`/api/auth/sso/callback`、`/api/auth/me`、`/api/auth/logout`。
- [x] 所有 `/api/v1/*` 业务接口接入用户 JWT；`app-info` 与健康检查保持公开。
- [x] 账号准入范围与门户应用可见角色一致：`admin`、`gm`、`运营` 可使用全部功能，其他角色拒绝访问。
- [x] 实时读取门户当前用户及 `PORTAL_APP_ID=2` 的应用可见性，角色和禁用状态变更会失效旧权限。
- [x] 页面进入及从其他标签页返回时强制向门户重新授权，门户换号后自动切换为本系统新账号。
- [x] 前端接入统一登录态、401 自动回门户、用户/角色展示与退出本系统。
- [x] 日报网页大屏截图注入内部服务身份，不再退化为登录页。
- [x] 已重建并上线 `auto_replenish_api`、`auto_replenish_web`、`auto_replenish_scheduler`。
- [x] 实测真实门户 `sso-authorize → sso-code → sso-exchange → HttpOnly Cookie → 业务接口`。
- [x] 实测普通门户账号可登录，但触发管理写接口返回 403。
- [x] 门户应用卡片「自动补货决策系统」已指向 `http://192.168.40.34:9100/products`，无需再改。

尚未处理：

- 当前门户与外部应用仍共用占位 `JWT_SECRET`，需要约定维护窗口同步轮换为强随机值。
- 当前入口为 HTTP，`SSO_COOKIE_SECURE=false`；切换 HTTPS 后必须改为 `true`。
- 未执行人工输入门户密码的浏览器验收；已使用门户真实 `sso-authorize` 与 code 交换完成等价全链路联调。

---

## 一、结论摘要

1. 本系统接入门户 SSO **可行且工作量可控**：门户侧 `login?redirect=` / `sso-exchange` / `sso-authorize` 三个能力已在 40.194 上**实测可用**，门户侧基本零改动（仅需修应用注册表里的 URL）。
2. 最关键的前置条件——**共享 JWT_SECRET——已实测通过**：用 portal-api 真实签发的 token 在本地做 HS256 验签，门户密钥即 `saas_jx_system\.env` 中的默认占位值，本项目照抄同一值即可立刻打通（长期建议两边同步换成强随机值）。
3. 本系统**目前没有任何登录/用户体系**，只有"写操作服务令牌" `API_AUTH_TOKEN`（浏览器不可见，由 Next 服务端注入）。SSO 不替换它，而是在其上**叠加用户身份层**。
4. 两个必须提前拍板的点：
   - 本系统在 `192.168.40.34`、门户在 `192.168.40.194`，属**跨站**（IP 不同）→ 门户**内嵌（embedded）方式不可行**，只能 `new_tab` 打开。
   - 日报大屏图片是**无登录态的 headless Chromium 截图** `http://auto_replenish_web:8000/board`（`app/services/report_image.py`）→ 加鉴权后必须先给截图浏览器注入服务身份，否则日报图片会退化成登录页（本方案已给出对策）。
5. **"每个账号 / 每个页面 / 每个功能"的细粒度权限——可行**。门户提供"身份 + 角色"（实测已有 13 个账号，含 `采购`/`运营`/`p0` 等自定义角色），但门户**不提供页面级权限位**；细粒度矩阵需由本系统自建，身份与角色仍完全复用门户。另有生态内 6670 权限服务可选作"账号级开关"的统一管理面。详见**第八章**。

---

## 二、已核实的事实（勘察结论）

### 2.1 本系统现状

| 项 | 现状 | 证据位置 |
| --- | --- | --- |
| 浏览器入口 | `http://192.168.40.34:9100`（唯一入口） | `docker-compose.yml` web `9100:8000` |
| 前端 | Next.js 15 App Router + standalone，24 个路由（22 个页面 + 2 个 `[asin]` 动态详情页） | `web/src/app/**/page.tsx` |
| 后端 | FastAPI，18 个 `/api/v1/*` 路由模块 | `app/main.py` 底部 `include_router` |
| 前后端关系 | 浏览器只访问同源 `/api/*` → Next `rewrites` 代理到 `http://api:8001` | `web/next.config.ts` |
| 现有鉴权 | `API_AUTH_TOKEN`（**已启用**，64 字符）：后端中间件要求 `/api/v1/*` 带 `X-API-Token`；由 `web/src/middleware.ts` 服务端注入，不下发浏览器 | `app/main.py::_api_token_guard`、`web/src/middleware.ts` |
| 豁免路径 | `/api/v1/app-info`（前端启动读版本号用） | `app/main.py::_AUTH_EXEMPT_PATHS` |
| 登录/用户表 | **无**。`operators` 是"运营人员"业务表，不是登录账号 | `app/models/` |
| 定时任务 | 独立 `scheduler` 容器，**直接 import Python 模块、不走 HTTP** → 不受接口鉴权影响 | `app/scheduler_service.py` |
| 接口调用方式 | 前端全部走 `fetch`（`web/src/lib/api.ts`），**无** `<img src="/api/...">`、`window.open('/api/...')` 等直连用法 | 全量检索确认 |
| 部署脚本 | `scripts/release.ps1`（SHA 打标 + 冒烟）、`rollback.ps1`、`backup_db.ps1`、`start_all.ps1` | `scripts/` |

### 2.2 门户侧现状（40.194，实测）

| 能力 | 状态 |
| --- | --- |
| `POST /api/auth/login?redirect=<外部回调>` | **实测 OK** → 返回 `access_token` + `sso_code` |
| `POST /api/auth/sso-exchange` | **实测 OK** → `{access_token, user_id, username, display_name, roles}` |
| `POST /api/auth/sso-authorize` | 存在（已登录用户免密签发 code，门户 login 页自动调用） |
| 登录页 `?redirect=` 回跳 | 已实现，支持「已登录时免二次输密码」 |
| JWT 结构 | HS256；payload `{sub, user_id, roles, exp}`；有效期 8h（实测 `expires_in=28799`） |
| 实测账号 | `admin` → `roles: ["admin"]`（**注意：不含 `user`**，角色判定必须用"包含"而非等值） |
| 应用注册表 | DB `apps` 表 + 管理页 `/apps`；`open_mode`: `new_tab` / `self` / `embedded`；可按角色控制可见性 |
| 「自动补货决策系统」条目 | **已存在**，但 URL 仍指向旧地址 `http://192.168.0.193:9100/products`（`new_tab`，可见角色 admin/gm）→ 需更新 |
| 网络 | 40.34 → 40.194:6680/6681 **可达**（实测） |

---

## 三、总体方案

沿用门户已标准化的**方案B**：门户只管"验密码"，本系统只管"验 token"，两者共享同一 `JWT_SECRET`；token 通过**一次性 code 服务端交换**，绝不进浏览器 URL。

```
浏览器访问 http://192.168.40.34:9100/dashboard（无 cookie）
  │
  ├─① 前端守卫调 GET /api/auth/me → 401
  │     （Next 收到 → 服务端注入 X-API-Token → rewrite 到 FastAPI）
  │
  ├─② 显示「去企业门户登录」→ 点击跳 /api/auth/sso-redirect?path=/dashboard
  │     302 → http://192.168.40.194:6680/login?redirect=http%3A%2F%2F192.168.40.34%3A9100%2Fapi%2Fauth%2Fsso%2Fcallback%3Fpath%3D%2Fdashboard
  │
  ├─③ 用户在门户登录成功（若门户已登录则免密，走 sso-authorize）
  │     → 门户签发一次性 code（60 秒、用后即焚）
  │
  ├─④ 浏览器回跳 http://192.168.40.34:9100/api/auth/sso/callback?code=xxx&path=/dashboard
  │
  ├─⑤ 本系统后端用 code 调门户 POST /api/auth/sso-exchange
  │     （服务端到服务端：api 容器 → 192.168.40.194:6681）
  │     → 拿回 token + 用户名 + 角色
  │
  ├─⑥ 后端把 token 写入本系统域 HttpOnly cookie（jwt_token，path=/，max_age=28800）
  │     并 302 回 /dashboard
  │
  └─⑦ 之后每个 /api/v1/* 请求：后端用共享 JWT_SECRET 验签
        通过 → 放行，request.state.user = {sub, user_id, roles}
        失败 → 401 → 前端清 cookie 并跳回 ②
```

### 3.1 核心设计决策

**D1 — 认证端点放在 FastAPI（`/api/auth/*`），经 Next 代理访问**

理由：JWT 验签逻辑必须存在于 Python 侧（业务接口在 FastAPI），放在同一处避免双实现；`/api/auth/*` 不在 `/api/v1/*` 下，天然绕过 `API_AUTH_TOKEN` 守卫，零冲突。
备用方案：若实测发现 `Set-Cookie` 无法经 Next `rewrites` 透传到浏览器，则把这 4 个端点改为 **Next.js Route Handlers**（`web/src/app/api/auth/*/route.ts`），FastAPI 只保留验签。切换成本很低（仅端点位置变化，协议不变）。

**D2 — 双层鉴权并存，职责分离**

| 层 | 标识 | 管什么 | 谁注入 |
| --- | --- | --- | --- |
| 服务层（已有） | `X-API-Token` | 阻断绕过前端直连 `9101` 的裸调用 | Next 中间件，服务端注入 |
| 用户层（新增） | `jwt_token` cookie / `Authorization: Bearer` | 识别当前操作人 + 角色授权 | 登录回调写入，浏览器自动携带 |

**D3 — 强制登录用中间件统一拦截，不逐个改 18 个路由**

后端新增一个 JWT 守卫中间件，覆盖 `/api/v1/*`，豁免：`/api/v1/app-info`（前端启动读版本）、`OPTIONS` 预检、`/health`、`/api/health`。角色级差异再用依赖注入精确加到少数端点上（见 3.3）。这样改动面从"18 个路由文件"收敛到"1 个中间件 + 1 个依赖模块"。

**D4 — token 存放：HttpOnly cookie，前端不读 token**

`credentials: 'include'`（同源可省但保留）+ 后端优先读 `Authorization` 头、兜底读 cookie（便于 curl 调试）。当前为 HTTP 环境 → `SSO_COOKIE_SECURE=false`；后续上 HTTPS 再改 `true`。

### 3.2 角色映射（三级）

| 门户角色 | 定位 | 权限 |
| --- | --- | --- |
| `admin` | 系统管理员 | 全部页面 + 全部管理入口 |
| `gm` | 管理 | 全部业务页 + 管理入口 |
| `user` / 任意有效 JWT | 普通运营 | 仅业务功能页 |
| 无 | — | 401 → 跳门户登录 |

判定规则（**注意实测差异**）：`roles` 含 `admin` → 全量；否则含 `gm` → 业务+管理；否则（含 `user` 或任意有效 token）→ 仅业务。三者均无 → 401。

### 3.3 页面与接口权限矩阵（建议稿，标 ★ 者待确认）

**业务页（user / gm / admin）**

| 页面 | 路由 |
| --- | --- |
| 仪表盘 | `/dashboard` |
| 数据大屏 | `/board` |
| 产品列表 / 详情 | `/products`、`/products/[asin]` |
| 计算结果 / 详情 | `/calculation`、`/calculation/[asin]` |
| 库存健康 | `/inventory` |
| 分析报告 | `/analysis` |
| 采购日报 | `/daily-report` |
| 节日日历 / 销售时间轴 | `/festival-calendar`、`/time-axis` |
| 生命周期 | `/lifecycle` |
| 导出中心 | `/export-center` |

**管理页（admin / gm）**

| 页面 | 路由 | 说明 |
| --- | --- | --- |
| 参数设置 | `/parameters` | 影响全局计算口径 |
| 设置 | `/settings` | 同上报备 |
| 运营人员 | `/operators` | 人员与飞书 ID |
| 今日同步数据 | `/sync-data` | 同步运维 |
| 同步日志 | `/sync-logs` | 含手动重跑 |
| 数据来源核验 | `/data-source` | 字段口径字典 |
| 分类工期 | `/category-leadtimes` | 工期基准 |
| 缓存天数语义分类 | `/semantic-classifications` | 口径维护 |
| ASIN 列表 ★ | `/asin-list` | 含"排除/保留名单"写操作，影响同步范围 |
| 任务大厅 ★ | `/task-hall` | 批量计算 / 私发（重任务） |
| 个人中心 ★ | `/developer` | 含作者与 IT 联系方式 |

**接口级角色门槛（在"已登录"基础上再收一层）**

| 接口组 | 门槛 | 理由 |
| --- | --- | --- |
| `config`（写）、`festival-calendar`（写/apply-lifecycle/import）、`category-leadtimes`（写）、`data-source`（写/scan）、`operators`（写）、`products/asin-lists/action`、`sync-logs/run` | admin/gm | 改全局口径与名单 |
| `calculation/trigger*`、`calculation/task-hall/*`、`daily-report/push`、`export-center`（建/删工单） | admin/gm ★ | 触发重任务 |
| 单 ASIN 计算触发、结果反馈/采纳、查询类、导出下载 | 已登录即可 | 运营日常动作，**不要一刀切封掉** |
| `/api/v1/app-info`、`/health`、`/api/health` | 公开 | 前端启动与探活需要 |

### 3.4 日报大屏截图的服务身份（关键，必须做）

`app/services/report_image.py::_render_board_screenshot()` 用 headless Chromium 打开 `http://auto_replenish_web:8000/board` 截图。加鉴权后该浏览器**没有 cookie** → 会截到登录遮罩，日报图片失真（且会先 `networkidle`/`wait_for_function` 超时 → 回退 matplotlib，版式与网页不一致）。

对策（推荐 A）：

- **A. 注入服务身份**：后端用共享 `JWT_SECRET` 自签一枚长有效期服务 token（`sub=report-bot`、`roles=["admin"]`），在 `page.goto` 之前 `await page.context.add_cookies([{name:"jwt_token", value:token, url:"http://auto_replenish_web:8000"}])`。浏览器侧鉴权强度不变。
- B. 兜底：把 `/board` 加入前端守卫豁免（页面仍在 :9100 可被未登录访问，仅内网可达）。

---

## 四、改动文件清单

### 4.1 后端（api 容器）

| # | 文件 | 改动 |
| --- | --- | --- |
| B1 | `app/config.py` | 新增 `JWT_SECRET` / `JWT_ALGORITHM` / `PORTAL_API_BASE_URL` / `SSO_LOGIN_URL` / `SSO_CALLBACK_URL` / `SSO_TOKEN_COOKIE_NAME` / `SSO_COOKIE_SECURE` |
| B2 | `requirements.txt` | 新增 `PyJWT` |
| B3 | `app/security.py` | **新建**：`verify_token()` / `get_current_user()` / `require_admin()` / `require_admin_or_gm()` / `make_service_token()` |
| B4 | `app/api/auth.py` | **新建**：`/api/auth/sso-redirect`、`/api/auth/sso/callback`、`/api/auth/me`、`/api/auth/logout` |
| B5 | `app/main.py` | 注册 auth 路由；新增 JWT 守卫中间件（`/api/v1/*`，豁免 `app-info`） |
| B6 | 部分 `app/api/v1/*.py` | 少数端点按 3.3 矩阵加 `Depends(require_admin_or_gm)`（只加管理类写接口） |
| B7 | `app/services/report_image.py` | 截图前注入服务身份 cookie（见 3.4） |
| B8 | `docker-compose.yml` + `.env` + `.env.example` | 注入 SSO 环境变量（`JWT_SECRET` 等） |

### 4.2 前端（web 容器）

| # | 文件 | 改动 |
| --- | --- | --- |
| F1 | `web/src/lib/auth.ts` | **新建**：`me()` / `logout()` / `ssoRedirect(path)` + `AuthProvider` / `useAuth()` |
| F2 | `web/src/lib/api.ts` | `fetchJSON` 统一 401 拦截 → 清 cookie 并跳 `/api/auth/sso-redirect?path=<当前地址>`；**排除 `/api/auth/*` 自身避免死循环** |
| F3 | `web/src/app/layout.tsx` | 包裹 `AuthProvider`；未登录时渲染全屏"去企业门户登录"遮罩（与既有 `LoadingCover` 协调，避免遮罩叠加/卡住） |
| F4 | `web/src/components/NavSidebar.tsx` | 底部展示登入门户用户名 + 角色徽标 + 登出；按角色过滤 `navStructure` 无权限入口 |
| F5 | 各页面（按 3.3 矩阵） | 第一阶段：管理页加 `RoleGate`（非 admin/gm → 提示无权限并跳回 `/dashboard`）；**前端隐藏入口 + 后端接口双校验**。第二阶段改为按权限 key 判定（见 8.5） |
| F6 | `web/Dockerfile` | 无需改（`API_AUTH_TOKEN` 为运行时环境变量；新增组件随 rebuild 生效） |

### 4.3 门户侧（改动极小）

| # | 位置 | 改动 |
| --- | --- | --- |
| P1 | 门户 `/apps` 管理页（DB `apps` 表） | 把「自动补货决策系统」URL 从 `http://192.168.0.193:9100/products` 更新为 `http://192.168.40.34:9100/products` |
| P2 | 同上 | 打开方式保持 `new_tab`（**不要选"门户内嵌"**，跨站会导致 cookie 不生效 + iframe 被拦） |
| P3 | 同上 | 可见角色：当前 `admin/gm`；若普通运营也要用，需给应用绑定 `user` 角色（决策点 2） |
| P4 | 门户 `.env`（可选） | 与本次系统同步更换强随机 `JWT_SECRET`（两边必须同时改并重启，否则全员登录失效） |

---

## 五、任务列表

依赖顺序：`T0 → T1 → T2 → T3 → T4 → T5 → T6 → T7`
> 细粒度"每账号 / 每页面 / 每功能"权限为独立第二阶段，任务见 **8.6（T8 系列）**，建议在 T1–T7 上线后启动。

### T0 前置确认（已完成勘察，落地前再校验一次）

- [ ] **T0-1** 确认门户可达：`portal-api :6681`、`portal-web :6680` 从 40.34 可达（已实测 ✅）
- [ ] **T0-2** 确认门户 SSO 三件套可用：`login?redirect=` → `sso_code` → `sso-exchange`（已实测 ✅）
- [ ] **T0-3** 确认 **JWT_SECRET 一致**：门户运行值 = `saas_jx_system\.env` 值（已验证 ✅，本地 HS256 验签通过）
- [ ] **T0-4** 确认浏览器访问入口：`http://192.168.40.34:9100`，且客户端网段可访问该端口（含防火墙）
- [ ] **T0-5** 备份：`scripts\backup_db.ps1` + 记录当前镜像标签（`docker images auto_replenish_api`）便于回滚

### T1 后端配置与依赖

- [ ] **T1-1** `app/config.py` 增加 7 个 SSO 配置项（默认值对齐部署环境）
- [ ] **T1-2** `requirements.txt` 增加 `PyJWT`
- [ ] **T1-3** `.env` / `.env.example` / `docker-compose.yml` 注入 SSO 变量，其中：
  `PORTAL_API_BASE_URL=http://192.168.40.194:6681`、`SSO_LOGIN_URL=http://192.168.40.194:6680/login`、
  `SSO_CALLBACK_URL=http://192.168.40.34:9100/api/auth/sso/callback`、`SSO_COOKIE_SECURE=false`
- [ ] **T1-4** 验收：容器内 `printenv JWT_SECRET` 与门户一致；`import jwt` 正常

### T2 后端认证核心

- [ ] **T2-1** 新建 `app/security.py`：验签（过期/非法分别 401 文案）、`get_current_user`（先 `Authorization` 头、兜底 cookie）、`require_admin`、`require_admin_or_gm`、`make_service_token`
- [ ] **T2-2** 新建 `app/api/auth.py` 四端点：`sso-redirect`（302 到门户登录页，redirect 需 URL 编码）、`sso/callback`（code→`sso-exchange`→写 HttpOnly cookie→302 回 `path`，失败降级回 sso-redirect）、`me`、`logout`
- [ ] **T2-3** `app/main.py` 注册 auth 路由 + 新增 JWT 守卫中间件（豁免 `app-info` / `OPTIONS`）
- [ ] **T2-4** 按 3.3 矩阵给管理类写接口加 `Depends(require_admin_or_gm)`（**不动**单 ASIN 触发、反馈/采纳、查询与下载）
- [ ] **T2-5** 统一 401/403 返回体（`{"detail": ...}`），便于前端拦截与提示
- [ ] **T2-6** 验收（curl）：无 token 访问 `/api/v1/calculation/run-summary` → 401；带 `jwt_token` cookie → 200；`/api/auth/me` → `{id, username, roles}`；`/api/auth/logout` 清 cookie

### T3 日报截图服务身份

- [ ] **T3-1** `app/services/report_image.py`：截图前 `add_cookies` 注入服务 token（T2-1 的 `make_service_token`）
- [ ] **T3-2** 验收：手动触发生成日报图片，确认截图正常、**未回退 matplotlib**（日志无"网页大屏截图失败，回退 matplotlib 绘图"）

### T4 前端登录与守卫

- [ ] **T4-1** 新建 `web/src/lib/auth.ts`（auth 端点封装 + `AuthProvider` / `useAuth`）
- [ ] **T4-2** `web/src/lib/api.ts` 统一 401 拦截（排除 `/api/auth/*`，带一次性触发标志防死循环）
- [ ] **T4-3** `web/src/app/layout.tsx` 接入 `AuthProvider` + 未登录全屏遮罩（"去企业门户登录"），与 `LoadingCover` 协同
- [ ] **T4-4** `NavSidebar` 增加用户信息/角色/登出 + 按角色过滤导航项
- [ ] **T4-5** 管理页（3.3 矩阵）加 `RoleGate`，无权限显示提示并跳回 `/dashboard`
- [ ] **T4-6** 验收：未登录打开任意页 → 遮罩 + 跳门户；登录回跳后正常渲染；`/api/auth/me` 显示正确用户名与角色；点登出后立即恢复未登录态

### T5 角色与权限矩阵落地

- [ ] **T5-1** 前端角色矩阵与后端接口门槛逐项对齐（前端隐藏 ≠ 后端放行）
- [ ] **T5-2** 用 `admin` / `gm` / `user` 三种账号分别走查：可见页面、可点按钮、直接拼 URL 越权访问
- [ ] **T5-3** 越权用例：`user` 账号直接请求管理类写接口 → 403；无 token → 401

### T6 部署

- [ ] **T6-1** `docker compose build api web`（web 需重建，新增组件与守卫）
- [ ] **T6-2** `docker compose up -d api web scheduler`（scheduler 无代码变更，可不动）
- [ ] **T6-3** 门户 `/apps` 更新「自动补货决策系统」URL 为 `http://192.168.40.34:9100/products`
- [ ] **T6-4** 冒烟：`scripts\release.ps1` 走一遍（含 `/health`、经 web 代理的 `run-summary`）

### T7 验证与收尾

- [ ] **T7-1** 端到端：未登录 → 跳门户 → 登录 → 回跳 → cookie 生效 → 业务可用 → 登出 → 再访问回弹登录
- [ ] **T7-2** 门户入口：登录门户后从应用卡片点进本系统，验证**免二次登录**（走 `sso-authorize` 链路）
- [ ] **T7-3** 回归：`scheduler` 定时任务日志正常（同步 / 计算 / 日报推送）
- [ ] **T7-4** 回归：导出中心工单创建与文件下载（blob 下载需带 cookie）
- [ ] **T7-5** 回归：日报大屏图片生成（T3-2）与飞书推送
- [ ] **T7-6** 回归：产品页/计算页的图片与静态资源（`/创始人.png` 等 `public/` 资源不受鉴权影响）
- [ ] **T7-7** 回滚演练：`scripts\rollback.ps1 -Tag <上一个 sha>`
- [ ] **T7-8** 文档：更新 `docs/` 系统逻辑说明与版本号；按 `docs/版本与发布规范.md` 打 tag 发布
- [ ] **T7-9** 安全收尾：`JWT_SECRET` 仅存 `.env`（确认 `.gitignore` 覆盖，**不得进 git/文档**）；生产 HTTPS 后置 `SSO_COOKIE_SECURE=true`；建议评估关闭 `/docs`、`/openapi.json` 公网暴露

---

## 六、验证脚本（curl 速查）

> 注意本系统是双层鉴权：调 `/api/v1/*` 需要**同时**带 `X-API-Token`（服务层）与 `jwt_token`（用户层）。

```bash
# ① 门户登录，拿到一次性 code（redirect 必须 URL 编码）
curl -s -X POST "http://192.168.40.194:6681/api/auth/login?redirect=http%3A%2F%2F192.168.40.34%3A9100%2Fapi%2Fauth%2Fsso%2Fcallback%3Fpath%3D%2Fdashboard" \
  -H "Content-Type: application/json" \
  -d '{"username":"admin","password":"<门户密码>"}'

# ② 用 code 换 token（模拟本系统后端行为）
curl -s -X POST "http://192.168.40.194:6681/api/auth/sso-exchange" \
  -H "Content-Type: application/json" -d '{"code":"<上一步 sso_code>"}'

# ③ 本系统：无 token 应 401
curl -s -o /dev/null -w "%{http_code}\n" "http://192.168.40.34:9101/api/v1/calculation/run-summary"

# ④ 本系统：带 cookie（走 web 代理，X-API-Token 由 Next 注入）应 200
curl -s -o /dev/null -w "%{http_code}\n" "http://192.168.40.34:9100/api/v1/calculation/run-summary" \
  -b "jwt_token=<token>"

# ⑤ 当前用户信息
curl -s "http://192.168.40.34:9100/api/auth/me" -b "jwt_token=<token>"

# ⑥ 角色越权（user 账号应 403）
curl -s -X POST "http://192.168.40.34:9100/api/v1/config/SOME_KEY" -b "jwt_token=<user_token>" \
  -H "Content-Type: application/json" -d '{"value":"x"}'
```

---

## 七、风险与对策

| # | 风险 | 影响 | 对策 | 级别 |
| --- | --- | --- | --- | --- |
| R1 | **跨站**（本系统 40.34 / 门户 40.194） | 门户"内嵌"打开时第三方 cookie 被拦、页面可能被 `X-Frame-Options` 阻止 | 门户入口固定用 `new_tab`（P2） | 高 |
| R2 | **日报大屏截图无登录态** | 日报图片退化为登录页或回退 matplotlib，版式不一致 | T3：截图前注入服务身份 cookie | 高 |
| R3 | `Set-Cookie` 经 Next `rewrites` 透传 | 若透传失效，回调后 cookie 写不进浏览器 | 落地首日实测；备用方案改 Next Route Handlers（D1 备用） | 中 |
| R4 | `JWT_SECRET` 当前为默认占位值 | 密钥可猜 → 身份可伪造（现存安全债，非本次引入） | 落地后两边同步换强随机值并重启（P4），值仅存 `.env` | 中 |
| R5 | 前端 24 个路由的角色矩阵若"一刀切" | 普通运营被挡在必要功能外，或管理入口被放开 | 按 3.3 矩阵逐项确认（决策点 3），后端双校验兜底 | 中 |
| R6 | 一键触发类接口只做前端隐藏 | 越权触发批量计算/私发 | T5-3 直接拼接口验证 403 | 中 |
| R7 | token 过期（8h）与登出 | 用户长时间在页面上操作后突然 401 | F2 统一 401 → 清 cookie → 跳门户，门户已登录时**免密自动回跳**（体验无损） | 低 |
| R8 | 门户 `sso_code` 为单实例内存存储 | 门户多副本部署时 code 可能换不到 token | 当前门户单实例，可用；多副本时改 Redis/DB（门户侧改造） | 低 |
| R9 | HTTP 环境下 `SSO_COOKIE_SECURE` | 误设 `true` 会导致 cookie 完全不写入 | 当前固定 `false`，上 HTTPS 再改 `true` | 低 |
| R10 | `/docs`、`/openapi.json` 公开 | 接口结构外泄（内网可控） | 建议生产环境关闭（T7-9） | 低 |
| R11 | 调试期双层鉴权 | 直接 curl `9101` 会因缺 `X-API-Token` 误判为"鉴权没生效" | 调试统一走 `9100`（Next 注入服务令牌），见第六节脚本 | 低 |

---

## 八、每账号 / 每页面 / 每功能的细粒度权限方案（追加）

> 起因：本系统需要"每个账号对每个页面的访问权限、功能权限"。问题等价于——**能不能直接接入门户系统的用户来做授权？**
> 结论：**可行**。身份与角色全部复用门户；"页面级 / 功能级"矩阵由本系统自建（门户本身没有这一层）。

### 8.1 门户能给什么、不能给什么（40.194 实测）

| 能力 | 门户是否提供 | 实证 |
| --- | --- | --- |
| 统一身份（账号 / 密码 / 禁用 / 改名） | ✅ | `portal-api /api/auth/*`、`users` 表；实测 13 个账号 |
| 角色（可自定义、多对多） | ✅ | `roles` + `user_roles`；实测已存在非系统角色 `采购`、`运营`、`p0` |
| 角色随 JWT 下发 | ✅ | payload `roles`；实测 `admin→["admin"]`、`zzy→["采购","p0"]`、`xxy→["运营"]` |
| 应用级可见性（整站一张卡片） | ✅ | `apps` + `app_roles`（按角色控制能否看到"自动补货决策系统"入口） |
| **页面级权限** | ❌ | `roles` 表只有 `name / description / is_system`，无任何权限位 |
| **功能级（按钮/操作）权限** | ❌ | 同上；`apps` 粒度只到"整站" |
| 账号级功能开关（独立服务） | ✅（可选） | `6670 hzx-features-service` v3.0.0：`user_features(portal_username, features)`；实测在线，13 账号中 **0** 个有自定义记录（全部走角色默认） |

**一句话**：门户回答"你是谁、你是什么角色"，回答不了"你能进哪个页面、能点哪个按钮"。所以细粒度权限必须有本系统自己的事实源，但**账号、角色、登录态 100% 复用门户，绝不建第二套账号**。

### 8.2 推荐的四层权限模型

| 层 | 来源 | 作用 |
| --- | --- | --- |
| L1 身份 | 门户 JWT（`sub` / `user_id`） | 谁在操作；离职在门户禁用即全平台失效 |
| L2 角色 | 门户 JWT（`roles`） | 决定**默认权限模板**（按角色名组织，门户新增角色也能在本系统内配模板，不会把人莫名关在门外） |
| L3 账号覆盖 | 本系统（或 6670） | 三态 `继承 / 允许 / 拒绝`，处理"同为运营，A 能改参数、B 不能" |
| L4 数据范围（可选） | 本系统 + `operators` / `primary_operator` | `all` / `own`：只能看本人负责的 ASIN 数据（贴合现有业务字段） |

判定优先级：**账号拒绝 > 账号允许 > 角色模板 > 兜底**（兜底沿用门户指南：任意有效 JWT → 仅业务页）。

### 8.3 三条实现路线对比

| 路线 | 做法 | 优点 | 代价 | 取舍 |
| --- | --- | --- | --- | --- |
| **A. 本系统自建矩阵（推荐）** | 本系统 DB 存 `role_permissions` + `user_permissions`，自带「权限管理」页 | 无跨主机实时依赖；页面/功能/数据范围都能建模；6670 挂了不影响鉴权 | 多一处管理入口 | ✅ 主方案 |
| B. 复用 6670 作为账号级权限源 | 给 6670 注册 `yy021.*` 功能 key，账号级读写走 `/admin/users/{username}` | 与"采购数据管家"共用同一管理面，符合生态"功能权限来自 6670"的既有约定 | 要改另一个项目并重启；6670 为 `restart: "no"` 且每次请求要回调门户，可用性风险；其清单是扁平 6 键，装不下 50+ 权限 | 作为 **L3 的可选通道**，不阻塞 A |
| C. 只用门户角色 | 直接用 `admin / gm / user / 采购 / 运营 / p0` | 最省事，门户即可管；**零新增代码** | 做不到"每个账号"；账号一多角色就膨胀 | 作为**第一阶段**先行 |

**推荐节奏（风险最低）**：
1. 先做 **C**（即 T0–T7 范围，只到"登录 + 三级角色"）→ 先把 SSO 打通上线；
2. 再做 **A**，且矩阵的**内置默认值 = C 的行为**（上线瞬间行为零变化），随后才开放"按账号微调"；
3. 需要统一管理面时再接 **B**（把 L3 的存储换成 6670），A 与 B 不互斥。

### 8.4 权限清单设计（草案）

**页面权限 key（`page.*`，覆盖现有 24 个路由）**

| 分组 | key |
| --- | --- |
| 总览 | `page.dashboard`、`page.board` |
| 产品 | `page.products`、`page.asin_list`、`page.operators`、`page.lifecycle`、`page.category_leadtimes`、`page.semantic_classifications` |
| 分析 | `page.calculation`、`page.inventory`、`page.analysis`、`page.daily_report` |
| 日历与时间 | `page.festival_calendar`、`page.time_axis` |
| 任务与导出 | `page.task_hall`、`page.export_center` |
| 运维 | `page.sync_data`、`page.sync_logs`、`page.data_source` |
| 管理 | `page.parameters`、`page.settings`、`page.permissions`（权限管理，仅 admin） |
| 其他 | `page.developer` |

（`/products/[asin]`、`/calculation/[asin]` 详情页随各自列表页权限）

**功能权限 key（`func.*`，按动作粒度）**

| 分组 | key（示例） |
| --- | --- |
| 计算 | `func.calc.trigger_single`、`func.calc.trigger_batch`、`func.calc.task_hall` |
| 结果 | `func.result.feedback`、`func.result.adopt` |
| 名单 | `func.asin_list.edit` |
| 口径与参数 | `func.params.edit`、`func.festival.edit`、`func.category_leadtime.edit`、`func.semantic.edit` |
| 数据来源 | `func.data_source.edit`、`func.data_source.scan` |
| 人员 | `func.operators.manage` |
| 同步与推送 | `func.sync.run`、`func.daily_report.push`、`func.ai.evaluate` |
| 导出 | `func.export.create`、`func.export.delete` |
| 产品与成本 | `func.product.cost_edit`、`func.product.operator_edit` |

**默认模板（角色 → 权限）**

| 角色 | 页面 | 功能 |
| --- | --- | --- |
| `admin` | 全部 | 全部（含 `page.permissions`） |
| `gm` | 全部（除权限管理） | 全部业务功能 |
| `user` / `运营` / 其他自定义角色 | 业务页 | 日常动作：单 ASIN 触发、反馈、采纳、查询、导出 |
| 无任何角色 | 业务页（只读）★ | 仅查询类 |

★ 待确认：`testuser` 这类 0 角色账号是否允许进入（见 8.8 第 3 项）。

### 8.5 技术实现要点

**后端（api 容器）**

| 项 | 做法 |
| --- | --- |
| 数据表 | 新增 `role_permissions(role_name, perm_key)`、`user_permissions(portal_username, perm_key, state)`，`state ∈ inherit / allow / deny`；用 `alembic` 建迁移（项目已有 alembic） |
| 事实源 | 新建 `app/permissions.py`：`PERMISSIONS` 全量清单（key / 中文名 / 分组 / 默认角色）为**唯一事实源**，前端不硬编码 |
| 解析与缓存 | `resolve_permissions(username, roles) -> set[str]`，进程内 60s 缓存；管理页保存后立即清缓存（单实例部署，直接清 dict） |
| 登录态 vs 授权 | 中间件只做"必须登录"（T2-3 已有），**细粒度授权用依赖** `require_perm("func.params.edit")`，避免把业务映射塞进全局中间件 |
| 下发给前端 | `GET /api/auth/permissions` → 当前账号可见页面 key 集合 + 功能 key 集合 + 角色（供前端渲染导航与按钮） |
| 逐项挂载 | 按 8.4 清单，把每个页面/功能对应的后端接口挂上 `require_perm`；**只在前端隐藏不算数** |
| 管理接口 | `GET/PUT /api/v1/permissions/roles/{role}`（角色模板）、`GET/PUT /api/v1/permissions/users/{username}`（账号覆盖），全部限 `admin`；`gm` 只读 |

**前端（web 容器）**

| 项 | 做法 |
| --- | --- |
| Hook | `useAuth().can(key)` / `canPage(path)`，数据来自 `/api/auth/permissions` |
| 导航 | `NavSidebar` 按 `canPage` 过滤（替代原 F4 的角色硬编码） |
| 按钮/操作列 | `<PermissionGate perm="func.params.edit">…</PermissionGate>` |
| 页面兜底 | 无权限直接访问 URL → 提示"无访问权限"并跳回 `/dashboard`；**后端同时 401/403** |
| 权限管理页 | 新增 `/permissions`（仅 `admin`）：左侧账号列表、右侧按分组勾选页面/功能，并显示每项**生效来源**（角色默认 / 账号允许 / 账号拒绝） |
| 账号列表来源 | 优先门户 `GET /api/users`（需 admin token，避免拼错用户名）；拉取失败回退本系统 `last_seen` 记录 |

### 8.6 追加任务列表（T8 系列，第二阶段）

- [ ] **T8-1** 权限清单定稿：页面 24 项 + 功能约 20 项，确定 key / 中文名 / 分组 / 各角色默认模板（以 8.4 草案为起点评审）
- [ ] **T8-2** 后端：`role_permissions` / `user_permissions` 表 + alembic 迁移 + `app/permissions.py`（清单 + 解析 + 缓存）
- [ ] **T8-3** 后端：`require_perm` 依赖，并逐项挂到对应接口（对照 8.4 清单，含 `/api/v1/ops/*` 等运维接口的归属）
- [ ] **T8-4** 后端：`GET /api/auth/permissions` + 管理接口（角色模板 / 账号覆盖，限 admin）
- [ ] **T8-5** 前端：`can()` / `canPage()` + `NavSidebar` 过滤 + `PermissionGate` + 无权限页面兜底
- [ ] **T8-6** 前端：`/permissions` 权限管理页（角色模板编辑 + 单账号覆盖 + 生效来源展示）
- [ ] **T8-7** 账号列表打通：门户 `/api/users`，失败回退 `last_seen`
- [ ] **T8-8** 验收：三种角色 + 两个账号级覆盖（一 allow 一 deny）矩阵走查；用账号直接调无权限接口 → 403；新页面漏登记 key 的检查项
- [ ] **T8-9**（可选）**L4 数据范围**：`all` / `own`，按 `operators` / `primary_operator` 过滤产品与计算结果列表
- [ ] **T8-10**（可选）与 6670 对齐：注册 `yy021.*` 功能 key，把 L3 账号覆盖改为读写 6670，做单向同步

### 8.7 追加风险与对策

| # | 风险 | 对策 |
| --- | --- | --- |
| S1 | 两套清单漂移（3.3 矩阵 vs 8.4 清单） | 以 `app/permissions.py` 为**唯一事实源**；前端从接口取，不硬编码；3.3 矩阵降级为"设计说明" |
| S2 | 新增页面忘记登记 key | 权限判定**默认拒绝**（新页面必须显式登记）；并在发布检查清单里加"新页面权限登记"一项 |
| S3 | 每请求查权限表带来延迟 | 进程内 60s 缓存 + 保存即清；单实例部署足够 |
| S4 | 前端隐藏被绕过 | 后端逐接口 `require_perm` 双校验（T8-3 / T8-8） |
| S5 | 账号改名 / 删除导致覆盖记录成孤儿 | 用门户账号列表对账 + 本系统 `last_seen`；管理页标出"已失效账号" |
| S6 | 谁能改权限矩阵 | 仅 `admin`；`gm` 只读（避免 gm 自助提权） |
| S7 | 依赖 6670 时的可用性 | 若走 B，必须"6670 不可用 → 静默回退角色模板"，且不阻塞登录 |
| S8 | 权限收紧造成运营工作受阻 | 先按 C 上线观察真实使用，再按账号微调；默认模板宁可略宽，收紧需逐个确认 |

### 8.8 本节待确认决策点

1. 走 **A（本系统自建，推荐）/ B（复用 6670）/ C（仅角色）**，还是按推荐的 A+B 分阶段？
2. 账号级覆盖（L3）**现在就做**，还是先只做角色矩阵、观察后再加？
3. 0 角色账号（如门户里的 `testuser`）允许进入吗？允许的话是"只读业务页"还是"完全拒绝"？
4. 是否需要 **L4 数据范围**（运营只看自己负责的 ASIN）？这是"每个账号权限"里最容易漏、但对运营最敏感的一层。
5. 权限管理入口放**本系统 `/permissions`**，还是把 6670 管理页作为统一入口？

---

## 九、待确认决策点（请拍板后再实施）

1. **门户入口方式**：`new_tab`（推荐，零额外工作）还是必须"门户内嵌"？后者需要把本系统反代到门户同源（nginx `/apps/autoreplenish/*` + Next `basePath`）或把本系统迁到 40.194 同机，工作量显著增加。
2. **可见角色**：门户应用卡片当前仅 `admin/gm` 可见。普通运营（`user`）是否也需要使用本系统？若需要，要给应用绑定 `user` 角色。
3. **角色矩阵**：3.3 中打 ★ 的三项（`/asin-list`、`/task-hall`、`/developer`）归属业务页还是管理页？另外"单 ASIN 触发计算 / 结果反馈采纳"建议对所有登录用户开放，是否符合实际运营分工？
4. **是否顺带增强**：把当前登录用户自动写入计算结果的 `operator` / 反馈人 `user_feedback` / 采纳人 `adopted_by` / 导出工单创建人（免手填、可审计）。
5. **是否同步更换强随机 `JWT_SECRET`**：建议换（消除 R4），但需门户与本系统同时改并重启，需约定停机窗口。
6. **细粒度权限（每账号/每页面/每功能）**：门户侧无页面级权限位，需本系统自建矩阵；路线选择、账号级覆盖是否现在做、0 角色账号、数据范围等 5 个问题见 **8.8**。

---

_附：门户接入开发指南（完整字段、四语言示例、常见问题）见 `E:\2026ZZY\应用门户系统\saas_jx_system\JWT接入开发指南.md`；本系统无需自建用户表与密码体系，完全复用门户身份。_
