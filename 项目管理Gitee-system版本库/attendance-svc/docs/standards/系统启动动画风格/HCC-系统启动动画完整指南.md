# HCC 系统启动动画完整指南

> 版本：3.6.0 ｜ 适用代码：HCC 3.6.0（服务端 + Web 管理页）｜ 更新日期：2026-12-04 ｜ 维护：IT 技术支持
>
> 本指南说明 HCC「系统启动动画」的完整设计、设置、部署、接口配置、风格迁移与排障，适用于 Web 管理端登录后的首屏过场。管理端托盘应用的启动动画请见配套文档《HCC 应用启动动画完整指南》。

[[PAGEBREAK]]

## 目录

- 1. 概述与定位
- 2. 设计原则
- 3. 效果一览
- 4. 动画规格
- 5. 设置页使用指南
- 6. 部署与升级
- 7. 接口与配置参考
- 8. 风格迁移与二次开发
- 9. 排障手册
- 10. 验收清单
- 11. 附录

[[PAGEBREAK]]

## 1. 概述与定位

### 1.1 什么是系统启动动画

系统启动动画是**管理员通过企业门户 SSO 登录 HCC 系统成功后、主界面数据就绪前的首屏过场**。它把"等待接口返回"的空窗期变成有信息量的授权叙事：建立安全会话 → 门户身份核验 → 角色授权 → 资产索引加载 → 欢迎访问。

它不是登录页，不是开机视频，也不阻塞任何功能：任何异常、超时或用户跳过都会立即揭幕，最坏结果只是"没有动画"。

### 1.2 两套启动动画的分工

| 对比项 | 系统启动动画（本文） | 应用启动动画（配套文档） |
|---|---|---|
| 载体 | Web 管理端页面（浏览器） | 管理端托盘应用（HCCAdminTray.exe） |
| 触发 | SSO 登录成功、`/api/auth/me` 返回 200 后 | 托盘图标就绪后 |
| 时长 | 完整约 8.4s；轻量约 2.5–3s | 约 3.2s |
| 配置 | 「设置 → 启动动画」，服务端 `data/boot.json` | `%LOCALAPPDATA%\HCCAdminTray\config.json` 或托盘菜单 |
| 跳过 | 按钮 / Esc / 点击 | Esc / 点击 |
| 形态 | 全屏网页遮罩层 | 520×320 无边框桌面窗口 |

### 1.3 适用场景

- 每天使用系统的管理员：建议「每天一次 + 轻量」；
- 演示、巡检、新同事首次使用：建议「每次打开 + 完整」；
- 不希望有动画：设置页关闭「启用启动动画」即可，立即生效，无需发版。

## 2. 设计原则

1. **纯增量**：动画异常、资源失败、超时一律立即揭幕；绝不黑屏、绝不锁死主界面。
2. **数据驱动收尾**：前几幕节奏固定，资产索引一幕等待真实接口；数据就绪即收尾，硬上限 10 秒。
3. **可跳过、可关闭**：右上角「跳过 ESC」、Esc、点击均可提前揭幕；设置页可一键关闭。
4. **真实数据、真实阶段**：身份名称/工号/角色、资产总数都来自真实接口，不写死演示文案。
5. **零新增资产**：不引入图片、字体、外部音频；只用 CSS / SVG，内网环境零额外请求。

## 3. 效果一览

### 3.1 完整样式（五幕，约 8.4s）

![第一幕：黑幕与品牌，主机资产中心 / HOST CONFIGURATION CENTER](assets/01-scene1-black-brand.png)

![第二幕：品牌波形一笔画，建立安全会话 / ESTABLISHING SECURE SESSION](assets/02-scene2-wave-connecting.png)

![第三幕：身份与角色，角色授权 · HCC · IT / ROLE GRANTED](assets/03-scene3-identity.png)

![第四幕：资产索引，正在载入资产索引 / LOADING ASSET INDEX](assets/04-scene4-assets.png)

![第五幕：欢迎访问 / WELCOME, SESSION ESTABLISHED](assets/05-scene5-welcome.png)

| 幕 | 时间 | 画面要点 | 中文主字 | 英文副题 | 进度 |
|---|---|---|---|---|---|
| 1 | 0–1.0s | 深底、网格、噪点、四角机框、品牌块 | 主机资产中心 | HOST CONFIGURATION CENTER | 5% |
| 2 | 1.0–2.2s | SVG 波形一笔画（stroke-dashoffset） | 建立安全会话 | ESTABLISHING SECURE SESSION | 16% |
| 3 | 2.2–4.2s | 身份核验、工号、角色；左下状态行逐条点亮 | 门户身份已核验 → 角色授权 | PORTAL IDENTITY VERIFIED → ROLE GRANTED | 30%/40%/52% |
| 4 | 4.2s 起 | 等 `/api/overview`；就绪后数字滚动 + 扫描线 | 正在载入资产索引 | LOADING ASSET INDEX | 64% → 84% |
| 5 | `max(数据就绪+1.6s, 6.4s)` | 光晕炸开 + 近白闪 + 机位后撤失焦揭幕 | 欢迎访问，{姓名} | WELCOME, SESSION ESTABLISHED | 96% → 100% |

### 3.2 轻量样式（三幕，约 2.5–3s）

轻量样式去掉角色、资产、欢迎的长叙事，只保留「品牌 → 身份核验 → 数据就绪」三幕，适合每天都打开系统的管理员，减少等待感。节奏：约 0.3s 入品牌与波形、0.8s 身份核验、1.5s 进入资产索引、数据就绪后约 0.6s 收尾揭幕。

## 4. 动画规格

### 4.1 播放判定（唯一真源）

播放判定分两段：页面解析期的内联脚本负责"不依赖身份"的判定，`me` 返回后再做按用户的每日去重。

```text
页面解析期（内联 hccBootGate）：
  force = URL 带 ?boot=1 或 sessionStorage['hcc.boot.force']=='1'
  1. force                                              → 允许播放（不写“已播”标记）
  2. 服务端配置 enabled=false 或 mode=off               → 不播，层保持隐藏
  3. mode=session 且 sessionStorage['hcc.boot.shown']=1 → 不播
  4. 其余                                                → 待定

me 返回 200 后（app.js HCCBoot.start）：
  5. mode=daily 且 localStorage['hcc.boot.day.<username>'] == 今天 → 不播
  6. 否则：显示启动层、锁滚动、t0 起算、开始播放
  me 401/403/5xx → 不播（401 由页面跳门户，403 走权限层）
```

关键行为：

- **首访不播**：无 cookie 时 `/` 先返回页面壳，`me` 立即 401，整页跳门户登录；这一轮动画会被卸载，所以不播。
- **层默认隐藏**：`#bootLayer` 静态存在但 `visibility:hidden`，不播时用户看到的是正常骨架屏，不会黑屏。
- **一次性强制预览**：`?boot=1` 只播一次，播完自动清除 `hcc.boot.force` 并去掉 URL 参数，避免本会话反复重播。
- **后台标签页不播**：`document.hidden` 为真时直接跳过，避免定时器节流导致时间线错位。

### 4.2 视觉规范

| 项 | 规范 |
|---|---|
| 启动底 | `--boot-bg: #050a12`（比主界面 `--bg #070d17` 再深一档） |
| 主文字 | `--text #eef5ff`；次级 `--muted #8ea1ba`；描边 `--line rgba(148,174,210,.13)` |
| 品牌色 | `--green #3ddc97`（品牌绿）；辅色 `--blue #5294ff` |
| 中文主字 | 微软雅黑 / 苹方，`clamp(24px, 3vw, 38px)`，600 字重，字距 0.22em |
| 英文副题 | Cascadia Code / Consolas 等宽，12px，字距 0.44em |
| 版心 | 宽 `min(780px, 86vw)`，垂直居中于 47% |
| 网格 | 44px 间距，径向遮罩淡出 |
| 噪点 | data-URI SVG `feTurbulence`，透明度 0.05，不加载图片文件 |
| 层级 | 启动层 `z-index: 9999`，高于权限层（50） |
| 断点 | 900px / 640px；窄屏隐藏品牌副标、状态行上移 |
| 无障碍 | 支持 `prefers-reduced-motion`：静态显示 600ms 后直接揭幕 |

### 4.3 时序与参数

| 参数 | 完整样式 | 轻量样式 |
|---|---|---|
| 总时长 | 约 8.4s（数据晚到则顺延） | 约 2.5–3s |
| 硬上限 | 10s（到点强制揭幕） | 10s |
| 身份核验 | 2.2s | 0.8s |
| 资产索引 | 4.2s | 1.5s |
| 欢迎/揭幕 | `max(数据就绪+1.6s, 6.4s)` 起，约 1.2s 后揭幕 | 数据就绪后约 0.6s 揭幕 |
| 扫描线 | 2.2s 自上而下一次 | 同左 |
| 光晕 | 1250ms `cubic-bezier(.22,.68,.2,1)` | 同左 |
| 近白闪 | `#eaf6ff`，峰值 0.55，70ms 上升 + 90ms 保持 + 340ms 下降 | 同左 |
| 揭幕 | `scale(1.035)+blur(5px)+opacity:0`，780ms | 同左 |

### 4.4 数据与文案映射

| 位置 | 数据来源 | 规则 |
|---|---|---|
| 姓名 | `/api/auth/me` → `display_name \|\| username` | 超过 12 字符截断加 `…`；`textContent` 写入防 XSS |
| 工号 | `me.username` | 空显示 `—`；超过 16 字符截断 |
| 角色 | `me.roles`（数组） | `·` 连接；超过 3 个显示"等 N 个"；空显示"未分配角色" |
| 资产数字 | `/api/overview` → `total` / `online` / `today_collected` | 千分位格式化；缺失显示 `—` |
| 欢迎语 | `me.display_name` | "欢迎访问，{姓名}" |

文案总表：

| 幕 | 中文 | 英文 |
|---|---|---|
| 1 | 主机资产中心 | HOST CONFIGURATION CENTER |
| 2 | 建立安全会话 | ESTABLISHING SECURE SESSION |
| 3a | 门户身份已核验 | PORTAL IDENTITY VERIFIED |
| 3b | 角色授权 · {角色} | ROLE GRANTED |
| 4a | 正在载入资产索引 | LOADING ASSET INDEX |
| 4b（失败） | 资产索引暂不可用 | ASSET INDEX UNAVAILABLE |
| 5 | 欢迎访问，{姓名} | WELCOME, SESSION ESTABLISHED |
| 跳过按钮 | 跳过 ESC | — |

### 4.5 交互与兜底

- **跳过**：右上角「跳过 ESC」、Esc 键、点击启动层任意位置；设置页可关闭"允许跳过"（关闭后隐藏按钮且 Esc 不响应）。
- **9 秒 failsafe**：层已显示但数据迟迟未就绪时强制收尾。
- **10 秒硬上限**：无论数据是否返回都揭幕，避免长时间占用首屏。
- **异常兜底**：任何脚本异常立即揭幕并 `console.warn`；内联脚本另有 20 秒灾难兜底（app.js 未加载时解除读屏隐藏、收起启动层）。
- **无障碍**：主字是唯一 `aria-live` 区域；播放期间 `.app-shell` 对读屏隐藏，揭幕后移除。
- **服务端不可用降级**：设置接口 404 时，配置降级到本浏览器 localStorage，首屏仍按本地配置播放。

## 5. 设置页使用指南

### 5.1 入口

登录 HCC 后，左侧导航最下方「⚙ 设置」→「启动动画」。

### 5.2 配置项

| 配置项 | 可选值 | 默认 | 说明 |
|---|---|---|---|
| 启用启动动画 | 开 / 关 | 开 | 总开关；关闭后登录成功直接进主界面 |
| 显示模式 | 每次会话 / 每次打开 / 每天一次 | 每天一次 | 分别对应 `session` / `always` / `daily` |
| 动画样式 | 完整 / 轻量 | 完整 | 完整五幕约 8.4s；轻量三幕约 2.5–3s |
| 允许跳过 | 开 / 关 | 开 | 关闭后隐藏跳过按钮且 Esc 失效 |
| 立即预览 | 按钮 | — | 跳转 `/?boot=1` 一次性强制播放，播完清理参数 |

### 5.3 保存与生效

1. 修改后点「保存设置」，提示"已保存，下次打开页面生效"。
2. 配置保存在服务端 `data/boot.json`（Docker 为 `/app/data/boot.json`），**对所有打开本系统的浏览器生效**。
3. 当前页面不会立刻重播；刷新页面或下次登录后按新配置生效。
4. 保存后想立即看效果，用「立即预览」。

### 5.4 服务端未更新时的降级

如果设置页提示「服务端未更新（/api/boot-config 404）」，说明前端静态文件已是新版、但服务端容器还是旧镜像。此时：

- 配置会保存到**本浏览器** `localStorage['hcc.boot.cfg']`，本浏览器立即生效；
- 首屏判定也会读取这份本地缓存；
- 跨浏览器需重建服务端镜像（见第 6 章）后，在设置页**重新保存一次**。

## 6. 部署与升级

### 6.1 文件位置

| 内容 | 路径 |
|---|---|
| Web 启动动画 | `server/static/index.html`、`server/static/styles.css`、`server/static/app.js` |
| 服务端配置与注入 | `server/api.py`、`server/boot_config.py` |
| 配置数据 | `server/data/boot.json`（容器内 `/app/data/boot.json`） |
| 测试 | `tests/test_36_boot_web.py`、`tests/test_36_boot_api.py` |

### 6.2 服务端升级（Docker）

静态目录是挂载的，改前端文件即时生效；但 `server/*.py` 打进镜像，必须重建：

```powershell
cd "E:\ZY2026\人事-设备资产中心HCC\renshi_host_configuration_center"
docker compose up -d --build

# 验证版本应为 3.6.0
docker compose exec hcc-api python -c "from server.api import APP_VERSION; print(APP_VERSION)"
# 验证路由已注册：未登录应返回 401，不是 404
curl.exe -i http://127.0.0.1:7700/api/boot-config
```

浏览器 `Ctrl+F5` 强刷（静态资源版本 `?v=3.6.0-boot`）。

### 6.3 版本串一致性

升级版本时必须同时修改以下位置，否则测试会失败：

- `server/api.py` 的 `APP_VERSION`
- `server/static/index.html` 两处 `?v=`
- `collector/agent.py`、`admin_tray.py`、`collector/profile_store.py`、`main.py` 的版本号（三端统一）
- 测试中断言版本的用例（`grep 3.6.0 tests/`）

### 6.4 回滚与灰度

- **关闭动画**：设置页关闭「启用启动动画」即可，无需发版；
- **恢复默认**：删除 `server/data/boot.json`（默认：启用、每天一次、完整样式、允许跳过）；
- **灰度**：先给管理员把模式设为「每次打开」自测，确认后改回「每天一次」；
- **回滚代码**：还原 `index.html/styles.css/app.js` 的 boot 段、`api.py` 两个路由与注入、`boot_config.py`，并升版本号。

## 7. 接口与配置参考

### 7.1 配置结构（`data/boot.json`）

```json
{
  "enabled": true,
  "mode": "daily",
  "style": "full",
  "allowSkip": true
}
```

| 字段 | 类型 | 取值 | 默认 |
|---|---|---|---|
| `enabled` | bool | true / false | true |
| `mode` | string | `daily` / `session` / `always` | `daily` |
| `style` | string | `full`（完整）/ `light`（轻量） | `full` |
| `allowSkip` | bool | true / false | true |

### 7.2 接口

`GET /api/boot-config`（需 SSO 登录）：

```json
{ "ok": true, "config": { "enabled": true, "mode": "daily", "style": "full", "allowSkip": true },
  "defaults": { "enabled": true, "mode": "daily", "style": "full", "allowSkip": true } }
```

`POST /api/boot-config`（需 SSO 登录）按 patch 合并并原子落盘，未知字段丢弃、非法值回落默认。

`GET /` 会把当前配置以安全 JSON 注入首屏并加 `Cache-Control: no-store`：

```html
<script>window.__HCC_BOOT_CFG__={"enabled": true, "mode": "daily", "style": "full", "allowSkip": true};</script>
```

### 7.3 浏览器存储键

| 键 | 存储 | 作用 |
|---|---|---|
| `hcc.boot.day.<username>` | localStorage | 每天一次模式的日期标记 |
| `hcc.boot.shown` | sessionStorage | 每次会话模式标记 |
| `hcc.boot.force` | sessionStorage | `?boot=1` 一次性强制标记（播完清除） |
| `hcc.boot.cfg` | localStorage | 服务端 404 时的本浏览器配置降级 |

### 7.4 权限

`GET/POST /api/boot-config` 走企业门户 SSO；允许的角色由环境变量 `HCC_ALLOWED_ROLES`（默认 `admin,gm,IT`）控制。任何被授权角色都可修改启动动画配置；如需限制为管理员，可在路由内追加角色判断。

## 8. 风格迁移与二次开发

### 8.1 可复用资产

- **视觉语言**：深底 + 网格 + 品牌绿描线 + 等宽英文副题 + 逐字出现 + 扫描线/光晕收尾；
- **CSS 动画配方**：一笔画（stroke-dashoffset）、扫描线关键帧、近白闪、揭幕（scale+blur+opacity）；
- **文案结构**：阶段化叙事（建立会话 → 身份 → 角色 → 资产 → 欢迎）；
- **代码边界**：`HCCBoot` 模块与 `#bootLayer` 结构可直接移植到其他 Web 系统。

注意：**不要复用第三方插件（dsh-startup-screen）的真人录音、音效与影视风格素材**，本项目所有可迁移内容均为自有实现。

### 8.2 迁移到其他 Web 系统的步骤

1. 复制启动层 DOM（`#bootLayer` 及其子节点）到目标页面 `<body>` 首部，默认加 `boot-hidden`；
2. 复制 `#hccBootCritical` 关键样式与 `styles.css` 的 boot 段（替换品牌色与文案）；
3. 复制 `HCCBoot` 模块，把 `readCfg` 的数据源换成目标系统配置；
4. 在目标系统登录成功/首屏数据就绪处调用 `HCCBoot.start(user)` 与 `HCCBoot.data(overview)`；
5. 按第 4 章参数表调整节奏，按需删除"资产/角色"幕，只保留轻量三幕。

### 8.3 关键实现要点

- 启动层必须在应用挂载前静态存在，且默认隐藏，避免首屏闪烁；
- 配置在页面解析期内联注入，动画运行时不发额外请求；
- 所有定时器登记清理，用代际号防止重播串线；
- 揭幕是幂等操作：跳过、超时、异常、正常完成走同一条收尾链。

## 9. 排障手册

| 症状 | 可能原因 | 处理 |
|---|---|---|
| 设置页提示「保存失败：Not Found」 | 服务端容器仍是旧镜像，`/api/boot-config` 不存在 | 按 6.2 重建镜像，确认 `/api/health` 返回 3.6.0，再强刷页面 |
| 设置页提示「读取失败，使用默认值」 | 同上；或请求被代理拦截 | 先重建镜像；检查浏览器 Network 中 `/api/boot-config` 的状态码 |
| 保存后刷新不播放 | 当天已播（每天一次）、或关闭了启用、或浏览器缓存旧 JS | 用 `/?boot=1` 预览；检查设置；`Ctrl+F5` 强刷 |
| 一直不播放 | 首访未登录、403 无权限、后台标签页、模式为 session 且已播 | 查看 `window.__HCC_BOOT__` / `__HCC_BOOT_SKIP__`；按 4.1 节判定流程排查 |
| 黑屏或卡住 | 新旧静态文件错配（旧 CSS + 新 JS） | `Ctrl+F5` 强刷；20 秒灾难兜底会自动恢复；检查 `window.__HCC_BOOT_FAILED__` |
| 动画重复播放 | 用了 `?boot=1` 且旧版本未清理参数；或开了「每次打开」 | 3.6.0 已一次性清理；改为「每天一次」；检查多个标签页 |

## 10. 验收清单

- [ ] 登录成功后首屏播放完整五幕（约 8.4s），跳过 / Esc / 点击可提前揭幕；
- [ ] 设置页切换「轻量」后预览约 2.5–3s；
- [ ] 设置页保存后提示成功，刷新页面后配置生效，且对所有浏览器生效；
- [ ] 「每天一次」当天只播一次，次日再播；「每次会话」「每次打开」行为符合定义；
- [ ] 关闭启用后完全不播，直接进入主界面；
- [ ] 首访（未登录）不播，正常跳门户；
- [ ] 403 账号显示权限层、不播；
- [ ] `/?boot=1` 强制播放一次，播完 URL 参数被清理，刷新不重播；
- [ ] 打桩 `/api/overview` 慢 8s：幕 4 等待，10s 内强制收尾；
- [ ] 系统开启"减少动态"时静态显示 600ms 后立即揭幕；
- [ ] 1366×768、1920×1080、150% 缩放不溢出、不遮挡；
- [ ] `pytest tests/test_36_boot_web.py tests/test_36_boot_api.py` 通过；
- [ ] 全量 `pytest -q` 通过。

## 11. 附录

### 附录 A：文件清单

| 文件 | 说明 |
|---|---|
| `server/static/index.html` | 启动层结构、内联判定、设置页 DOM、`?v=` 版本串 |
| `server/static/styles.css` | boot 段落（视觉与动效）、设置页样式 |
| `server/static/app.js` | `HCCBoot` 状态机与时间线、设置页读写、404 降级 |
| `server/boot_config.py` | 服务端配置读写、归一化、原子落盘 |
| `server/api.py` | `/api/boot-config` 路由、`GET /` 配置注入 |
| `tests/test_36_boot_web.py` | Web 启动动画静态契约测试 |
| `tests/test_36_boot_api.py` | 配置 API/注入/安全序列化测试 |
| `docs/demo/hcc-boot-demo.html` | 可双击体验的离线 Web 动画原型 |

### 附录 B：参数总表

| 参数 | 值 |
|---|---|
| 完整样式总时长 | 约 8.4s（含 780ms 揭幕过渡） |
| 轻量样式总时长 | 约 2.5–3s |
| 动画硬上限 | 10s |
| 数据就绪后停留 | 1.6s（完整）/ 0.5s（轻量） |
| 波形一笔画 | 1000ms，`cubic-bezier(.55,.06,.24,1)` |
| 扫描线 | 2.2s，`cubic-bezier(.42,0,.58,1)` |
| 光晕 | 1250ms，`cubic-bezier(.22,.68,.2,1)` |
| 揭幕 | 780ms，`cubic-bezier(.4,0,.2,1)` |

### 附录 C：变更记录

| 版本 | 日期 | 内容 |
|---|---|---|
| 3.6.0 | 2026-11-16 | 首次实现：五幕/轻量两种样式、设置页配置、服务端 `data/boot.json` 与 `/api/boot-config`、`?boot=1` 一次性预览、服务端 404 降级。 |
| 本指南 | 2026-12-04 | 汇总设计与使用、部署、接口、迁移与排障说明，附实机截图。 |
