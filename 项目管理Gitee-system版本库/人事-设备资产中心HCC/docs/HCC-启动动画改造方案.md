# HCC 启动动画改造方案（基于 dsh-startup-screen v1.3.0 的分析）

> 状态：**方案评审稿，不落代码**。本文只做分析与设计，不改任何业务代码、接口、字段。
> 分析对象：`github:6shenhonghong9/dsh-startup-screen` v1.3.0（本机已装入 DSH desktop profile，源码位于
> `%USERPROFILE%\.dsh\profiles\desktop\node_modules\dsh-startup-screen\`）。
> 目标系统：HCC 主机资产中心（`server/` FastAPI + `server/static/` 纯静态页面 + `admin_tray.py` / `collector/agent.py` 两个托盘）。
> **文档快照说明**：分析时代码为 3.4.0，当前已推进到 **3.6.0**（`?v=3.6.0-boot`）；文中行号基于分析时快照，实现时以函数名/选择器为准。实现级规格见配套的 [`HCC-启动动画设计方案.md`](./HCC-启动动画设计方案.md)。
> 结论适用范围：**“系统页面首屏动画”与“托盘启动动画”两条路线都成立**，但两者播放策略、实现技术、风险点不同，建议分期做。

---

## 0. 摘要（一页版）

**一句话**：这个插件真正值得拿的不是那段动画本身，而是它的**四层做法**——① 用“授权序列”把启动包装成叙事；② 首屏注入 + 三档超时兜底，保证“最坏只是没动画，绝不黑屏锁死”；③ 把身份/文案/音频做成可配置、可按会话/按天去重的产品化能力；④ 桌面端播放期把标题栏整层透明化的沉浸细节。素材（人声/音效/原片风格）有明确版权红线，**不能直接用于公司内部系统**，必须替换。

**两条落地路线**：

| 路线 | 载体 | 技术 | 工作量 | 建议 |
|---|---|---|---|---|
| **A. 系统页面首屏动画** | 浏览器里的 HCC 管理页（`server/static/`） | 纯 HTML/CSS/JS，零新依赖、零新请求、无构建 | 0.5 天（轻量版）/ 1.5–2 天（六幕完整版） | **一期做，先做轻量版** |
| **B. 托盘启动动画** | `HCCAdminTray.exe` 启动时的无边框 splash 窗口 | tkinter（已有设计系统 `ui_kit`，零新依赖） | 1.5–2 天 | 二期做 |

**关键设计取舍**（与插件不同的地方）：

1. 插件的动画是“播片”，到点才揭幕；HCC 的动画应做成**登录态/数据加载态的外衣**：以 `/api/auth/me` 与 `/api/overview` 就绪为收尾条件，最短展示 2.2s、最长硬上限 10s（对齐门户 10s 超时），随时可跳过。
2. 插件是暖白档案底板；HCC 主界面是深海军蓝玻璃（`styles.css:7-43`）。**不引入暖白**，改用深底 + 品牌绿 `#3ddc97` + 蓝 `#5294ff`，复用现有令牌与氛围光斑，避免“启动页和主界面像两个产品”。
3. 身份参数不用设置页手填，直接取真实 SSO 数据：`display_name` / `username` / `roles`（`app.js:123-130`、`api.py:260-265`），这比插件里写死的 `JOYCE MOORE` 更有意义。
4. 音频默认**静音**（内网浏览器无用户手势，autoplay 必然被拦），只保留“点击后可开启”；不做人声，先把视觉与文案做扎实。
5. 首访 401 会整页 302 跳门户（`app.js:93-95,107-110`），动画**只在已登录（me 200）后播放**，避免被跳转截断。

**不做什么**：不引第三方依赖、不引视频/GIF、不做原片素材复刻、不把动画做成阻塞登录的必经路径、不为此改服务端接口或数据表。

---

## 1. 插件到底做了什么

### 1.1 形态与架构

插件是“Host 半侧 + 浏览器半侧 + 静态运行时”三块，零依赖、零构建（`package.json:36-38,97`；README:97 明写“依赖：无”）：

```
DSH Host（Cordis）─ lib/index.js apply()
  ├─ 4 条 HTTP 路由：/dsh-startup/{splash.css, splash.js, asset/*.mp3, config}
  ├─ webServer.tapIndex()：改 index.html —— head 插 CSS + 关键黑幕样式；body 首个节点插 #dsh-startup-root
  │                      + 内联配置 window.__DSH_STARTUP__ + 一段同步执行的 BOOTSTRAP_JS + defer splash.js
  └─ 配置落盘 ~/.dsh/dsh-startup.json（tmp+rename 原子写，index.js:150-157）
浏览器页面 ─ splash.js（1750 行）+ splash.css（1182 行）：建 DOM、跑时间线、WebAudio 音效/TTS、标题栏同步
DSH Client ─ lib/client.js：注册「设置 → 启动动画」面板；Host 注入没生效时自举兜底
```

技术要点：`tapIndex` 把启动层**在应用挂载前**写进 HTML，所以第一帧就是黑的，不会先闪出界面本体（`index.js:381-399`）；配置在解析期内联，运行时不需要 fetch（`index.js:389`）；CSS/JS 由 Host 路由按 mtime 缓存下发（`index.js:159-177`）。

### 1.2 六幕时间线（speed=1，无人为等待，真声素材可用时约 17.7s）

| # | 阶段 | 起止(ms) | 视觉手法 | 声音 |
|---|---|---|---|---|
| 1 | 纯黑幕 | 0–820 | 根节点黑底，`dsu-boot` 黑罩在 run 前摘掉 | 无 |
| 2 | 鲸鱼标识 + “深度求索” | 820–1060 | opacity + translateY 入场（560ms） | 220→990Hz 滑音 |
| 3 | DEEPSEEK 字距收紧 | 1060–1940 | `letter-spacing .62em→.2em`，1.3s 缓动 | 无 |
| 4 | 扫光掠过 | 1940–2700 | 42% 宽白渐变条 `left:-50%→118%` | 无 |
| 5 | 过曝洗白 | 2700–2960 | 黑幕淡出 + 独立灰层 `#8b8a88` 淡入（**多层 div 交叉淡化，不是 filter/canvas**） | 带通噪声 0.75s |
| 6 | 暖白档案底板 | 2960–3720 | 双渐变底板（右上径向白 + 168° 暖白线性）+ 水印 | 噪声尾 |
| 7 | 第二幕 UI 入场 | 3720–4420 | 品牌块/页脚/身份读数/机框四角/阶格错峰 60–480ms | step 音效 |
| 8 | 五步授权序列 | 4420–12850 | 中文主字逐字 46ms/字、英文等宽 13ms/字、鲸鱼一笔画、十六进制瀑布、环形准星、扫描线 | line-1..5 真声 |
| 9 | 终幕 WELCOME | 12850–17720 | 欢迎框 → 色散故障（clip-path 分片 + blend）→ 光晕炸开 + 光条 + 70ms 白闪 → 机位后撤失焦 | chime + line-6 |

一句话记忆点：`820 / 1060 / 1940 / 2700 / 2960 / 3720 / 4420` 是前奏锚点，之后 `6700 / 8180 / 9490 / 10910 / 12850 / 17720`。

**可复刻的质感手法**（全部零依赖，值得抄）：

- 噪点：data-URI SVG `feTurbulence` 平铺，常态 opacity 0.05，峰值 0.11（`splash.css:153-160,804`）；
- 扫描线：一条 96px 高黑色垂直渐变，2.6s `top:-14%→102%`（`splash.css:987-1019`）；
- 色散：伪元素复制 `data-text`，`clip-path: inset()` 分 6 档切片位移 + `filter: blur(.5px)` + `mix-blend-mode`（`splash.css:674-711`）；
- 揭幕：根节点 `scale(1.035)+blur(5px)+opacity:0` 780ms（`splash.css:807-813`）；
- 一笔画 logo：SVG `stroke-dashoffset` 1400ms，再 420ms 落墨填充（`splash.js:1551-1576`）；
- 逐字终端感：每个字 `<span class="dsu-ch">` + 340ms 渐显，46ms 间隔排队（`splash.css:74-84`、`splash.js` 的 `typeIn`）。

### 1.3 音频与交互

- 两条互不连坐的通道：界面音效（WebAudio 合成，指数包络防爆音）与 人声（真声 mp3 优先、TTS 兜底），`ac(force)` 保证语音素材不被音效开关影响（`splash.js:997-1141`）。
- **时长决定节奏**：每步停留 = `max(hold, 语音时长 + 240ms)`，用户点快也不掐断语音（`splash.js:1526-1541`）。
- 素材缺失时整条链路都有合成/静默兜底：删掉 `lib/assets/` 仍能完整播放（`sfx:'synth'`、`voiceSource:'tts'`）。
- 交互：第 1、2 步等按钮 / Enter / Space；右上 SKIP + Esc；`requireInteraction`/`allowSkip` 可关（`splash.js:876-905,1715-1723`）。
- autoplay：脚本加载时预载音频（免手势），首次 `pointerdown/keydown/touchstart` 时 `resume()` + 静音空格预热引擎（`splash.js:1308-1317,1393-1403`）。

### 1.4 工程骨架（最值得抄的部分）

| 机制 | 做法 | 出处 |
|---|---|---|
| 首屏兜底 | 关键 CSS 在 head 内联：`html.dsu-lock` 锁滚动 + body 压黑 + 根节点 fixed 全屏黑底 | `index.js:185-192` |
| 9s 未启动兜底 | 内联 BOOTSTRAP 里 `setTimeout(9s)`，判据是 `__DSH_STARTUP_RUNNING__ !== true`（不是类名），到点摘黑幕解锁 | `index.js:194-202`、`splash.js:495-507` |
| 15s 停滞看门狗 | 每推进一幕重新上弦；等用户操作时 disarm（不踢走正在犹豫的人）；触发即 `finish()` | `splash.js:406-421` |
| 异常兜底 | `run()` 末尾 `.catch` → warn + `finish()`；音频/TTS 各自超时 | `splash.js:1477-1480,1100,1374` |
| 幂等收尾 | `finish()` 首行 `if (finished) return`；跳过/超时/异常/自然揭幕都走同一条收尾链 | `splash.js:1677-1706,1708-1713` |
| 重播隔离 | 全局代际号 `__DSH_STARTUP_GEN__` + `dispose()` 拆定时器/语音/滚动锁/根节点，再带时间戳重挂脚本 | `splash.js:401-447,449-480` |
| 去重标记 | `sessionStorage`（本会话一次）/ `localStorage`（每天一次，UTC 日期）/ `always`；**只有真跑到 finish 才写** | `splash.js:1690-1693`、`index.js:194-202` |
| 配置 | 单一 schema 两份（Host 与运行时），`normalize()` 夹取枚举/区间/颜色/长度；越界夹取、非法回落 | `index.js:110-139` |
| 路由安全 | 自定义路由先过 `connection.requestRejection`（401 栅栏）；mp3 走 `basename` + 正则白名单 + 拒 `..` | `index.js:244-268,320-342` |
| XSS | 内联 JSON 把 `<` 转 `\u003c`，去 U+2028/2029 | `index.js:180-182` |
| 可测试性 | 4 套 smoke（336 断言）用假 ctx / 最小 DOM stub / 定时器捕获，不装 DSH 也能跑 | `test/smoke-*.mjs` |

### 1.5 桌面端“标题栏整层透明化”的真实机制

不是 DWM、不是 CSS、不是窗口句柄，而是**劫持 DSH 桌面端 preload 的隐藏“测色探针”**：

1. DSH 主进程用 Electron Windows Controls Overlay：`titleBarStyle:'hidden'` + `titleBarOverlay:{color, symbolColor, height:40}`；
2. preload 建一个隐藏 `<span>`，底色取 `var(--dsw-specific-sidebar-fill)`、字色取 `var(--dsw-alias-label-primary)`，用 MutationObserver 监听变化 → `ipcRenderer.send('dsh-desktop:windows-appearance', …)`；
3. 主进程校验后调用 `win.setTitleBarOverlay({color, symbolColor})`；
4. 插件把探针的底色和字色都钉成 `rgba(0,0,0,0)`，再把相关 CSS 变量在 `<html>` 上内联成透明，然后“戳”一下 head 触发 observer → 主进程把 overlay 底色和按钮图标**一起**设成透明（`splash.js:222-396`）。

配套：60s 硬上限强制还原、MutationObserver 观察根节点被移除即还原、非 Windows/浏览器整段空转、探针找不到就静默降级（`splash.js:225,326-327,373-393`）。

**对 HCC 的意义**：HCC 没有 Electron 壳、也没有原生主窗口，这条具体实现**不能搬**。但它提炼出的两个原则可以搬：① 沉浸状态要配**硬上限 + 双重还原**；② 宿主集成要抽成 `enterImmersive()/exitImmersive()` 适配层，动画内核不感知宿主类型。

### 1.6 可移植边界

- **可 100% 搬**：`splash.css` 整份、`splash.js` 的动画内核（时间线/逐字/一笔画/色散/音效合成）、配置 schema 与夹取、去重逻辑、兜底纪律；
- **必须重写**：Host 注入与路由（HCC 直接写死进 `index.html` 即可）、设置面板、插件安装方式；
- **不能搬**：标题栏探针劫持（DSH 内部实现耦合）、cordis patch。

两个已知“不完美”，移植时要修掉：

1. `speed` 只缩放 JS 的 `wait()`，不缩放 CSS 过渡/关键帧（`--dsu-speed` 在 CSS 里声明了但从未被引用）→ 0.35 倍速时只是“停得更久”，不是等比慢放；
2. `prefers-reduced-motion` 只在 CSS 里停掉 3 个循环动画，JS 无 `matchMedia` 检查，不会缩短总时长。

---

## 2. 有什么可取之处（按“对 HCC 的价值”排序）

### 第一梯队：直接决定成败的工程纪律

1. **“最坏只是没动画”的兜底哲学**：9s 启动兜底 + 15s 停滞看门狗 + 异常 catch + 幂等收尾 + 60s 硬上限。HCC 的启动动画也必须是“纯增量”：任何失败都立刻揭幕，绝不锁屏、绝不吞异常。
2. **首屏注入位置**：在应用挂载前就把黑幕写进 HTML，而不是 JS 后插入——这是“不闪白/不闪骨架”的关键。HCC 现有页面虽然不闪白（CSS 阻塞渲染、深色 body），但要让遮罩**静态写在 HTML 里**才能避免“先看到骨架再盖上黑布”。
3. **以“数据就绪”为收尾条件，而不是固定时长**：插件用音频时长驱动节奏（语音没播完不推进）。HCC 的等价物是 `/api/auth/me` + `/api/overview` 就绪——这才是启动动画的真实价值：把 0.3–10s 的等待变成有信息量的过场。
4. **去重与模式**：会话/每天/总是三档 + 只在真正播完才写标记（失败可重试）。HCC 网页端按“人 + 日期”，托盘端按“机器 + 日期”，两套语义天然不同，直接照搬模式设计。

### 第二梯队：能显著提升“产品感”的叙事与交互

5. **把授权流程做成叙事**：`需要访问许可 → 身份资料确认 → 接收访问需求 → 开始读取权限 → 读取完毕·核验通过 → 欢迎访问`。HCC 恰好有真实对应物：企业门户 SSO、身份校验、角色授权、资产索引加载。**用真实阶段替换虚构台词**，是这次改造最值得做的“本土化”。
6. **中文主字 + 英文等宽副标题的双层排版**：既有仪式感，又符合内网 IT 系统的技术调性；英文等宽逐字打出（终端感）成本极低。
7. **交互动画而非播片**：第 1、2 步等用户确认；右上角跳过 + Esc；可配置开关。HCC 应保留“跳过常驻”，并把“等待操作”改成“等待数据”，不要真的让用户点两次按钮——那是宣传片逻辑，不是工具逻辑。
8. **身份参数化**：插件把身份名称/编号/权限等级做成设置项（`identity/identityId/accessLevel`）。HCC 不需要设置页，直接取 SSO 真实值，并在文案上体现（“欢迎访问，张三 · 工号 0087”）。

### 第三梯队：视觉与音频的“可抄清单”

9. **零依赖的质感配方**：data-URI SVG 噪点、CSS 扫描线、clip-path 色散、SVG 一笔画、错峰入场、指数包络合成音效。全部纯 CSS/JS/Canvas，体积小、内网友好。
10. **“过曝洗白”的实现思路**：多层 div opacity 交叉淡化（灰层 → 暖白底板 → 光晕/光条/白闪），而不是 `filter: brightness()` 一把梭。HCC 可以做“深色网格 → 品牌绿扫描 → 主界面”的等价过场。
11. **音频时长驱动节奏**：语音没播完不推进。HCC 若无音频，可用“数据就绪 + 最短阅读时间”近似（文案至少停留 700ms/句）。
12. **可观测标记**：`__DSH_STARTUP_BOOT__`、`__DSH_STARTUP_RUNNING__`、`__DSH_STARTUP_FAILED__`、`__DSH_STARTUP_STALLED__` 等全局标记，便于排查“到底走到哪一步”。HCC 可留一个 `window.__HCC_BOOT__ = {t0, endedAt, reason}`。

### 三条红线（不能照搬的部分）

1. **素材版权（最高风险）**：插件 README 的免责声明（README:174-193）明确写着——人声/音效取自第三方视频，视觉风格参考自动画作品，“未授权任何商业用途”。**公司内部系统直接复用这些 mp3 或复刻原片画面/角色标识有侵权风险**；只能借“档案/终端”的排版语言，音频必须自建（TTS 合成或干脆不做），视觉元素必须换成 HCC 自有品牌（波形 logo、品牌绿、资产数据）。
2. **DSH 运行时绑定**：标题栏探针、cordis patch、`settings.section`、`connection.requestRejection` 都是 DSH 专属，HCC 里没有对应物，硬搬只会引入无意义复杂度。
3. **“播片逻辑”不能进工具**：插件默认 17.7s、必须点两次确认；HCC 是每天要用的管理台，**绝不能**为了仪式感让管理员等 17s 或必须点按钮。必须做到：默认轻量、可跳过、以数据就绪收尾、有总开关。

---

## 3. HCC 现有两个启动入口（改造落点）

### 3.1 系统页面链路（现状）

```
人工/门户入口 → http://<hcc>:7700/  （Docker/FastAPI，start.ps1 / docker-compose.yml:10-11）
GET /                      → 直接返回 server/static/index.html（api.py:645-650，不鉴权）
GET /static/styles.css     → head 内阻塞渲染（index.html:8）
GET /static/app.js         → init()（app.js:1052-1068）→ loadVersion() → connect()
connect()                  → GET /api/auth/me
   401 → redirectToPortal() → /api/auth/sso-redirect → 302 门户登录 → callback → 写 cookie → 302 回 /
   200 → GET /api/overview → 渲染指标/最近设备 → setServerState(true)
   （403 → #permissionLayer 弹出；门户不可达 → 最长 10s 后“服务离线”）
```

关键事实（也是改造约束）：

- 页面**不闪白**：CSS 在 head、body 深色；但会显示“深色骨架屏”（`index.html:46-54,72-103,115,141`）；
- 首屏真实等待窗口：登录后至少 2 次门户往返（me、overview，`portal_auth.py:32-33` 超时 10s）；门户故障时骨架最长停 10s，且**没有任何进度提示**——这正是启动动画最有价值的覆盖窗口；
- 真实身份数据齐备：`display_name`/`username`/`roles`（`app.js:123-130`，`api.py:260-265`）；
- 没有独立登录表单，**“多步授权”没有真实 UI 可映射** → 六步只能做成视觉叙事，建议改成 4 步真实阶段（连接 → 身份 → 角色 → 资产）；
- 前端纯静态、无构建、零外部资源（`styles.css:1-5`），`/static` 是只读 bind mount、`/` 每次读盘 → **改前端可热更新，不必重建镜像**；
- 浏览器目标实际是 Chromium 85+（已用 `??`/可选链/`backdrop-filter`/`mask-image`，零 polyfill），IE/旧 Edge 现状即不支持；
- 版本串硬约束：`APP_VERSION`（`api.py:32`）、两个托盘 VERSION、`profile_store`、`main.py --version`、`index.html` 两处 `?v=3.4.0` 必须同步，且 3 个测试文件写死版本（`tests/test_33_ui.py:181-195`、`tests/test_31_features.py:1018-1019`、`tests/test_34_report.py:484-485`）。

### 3.2 托盘链路（现状）

- `HCCAdminTray.exe` 源码就在仓库根 `admin_tray.py`（941 行，PyInstaller 6.16 one-dir，`console=False`，hiddenimports 含 `pystray._win32`）；
- 启动：`main():923-937` → `--check` 只做连通性检查（**绝不能弹窗**）→ 单实例互斥 → `AdminTray().run():261-272`：DPI 感知 → 写 HKCU 自启 → 建托盘图标 → 起 30s 轮询线程 → `icon.run(setup=on_ready)` 进消息循环；
- **没有主窗口、没有启动画面、不起服务、不自动开浏览器**；只有“打开资产看板”菜单项才 `os.startfile(web_url)`；
- 已具备可直接复用的组件：`collector/ui_kit.py` 的深色令牌、品牌波形 logo、`ProgressBar` 的 `after(40,tick)` 帧循环、`enable_dpi_awareness()`、`gui_lock`、`apply_window()`；
- 打包/发布：`build_release.ps1` → `server/artifacts/HCCAdminTray.zip` → 客户端通过 `/api/source/version?target=admin` 自动更新。

---

## 4. 方案 A：系统页面首屏启动动画（推荐一期）

> 可运行原型（不碰源码）：双击 [`docs/demo/hcc-boot-demo.html`](demo/hcc-boot-demo.html) 即可在浏览器里体验五幕序列、跳过、10s 硬上限、数据延迟与 reduced-motion 分支。它是独立单文件，零依赖、file:// 直接打开，可随时删除。

### 4.1 体验脚本（“已登录”后约 8.4s，可跳过）

原则：**文案全部来自真实阶段和数据**，不编台词；每句都对应一个真实状态。

| 幕 | 时间 | 画面 | 文案（中 / 英） | 数据来源 |
|---|---|---|---|---|
| 1 | 0–1.0s | 纯黑→深蓝底，网格/点阵淡入，右上角小字 `HCC · SESSION` | `主机资产中心` / `HOST CONFIGURATION CENTER` | 静态 |
| 2 | 1.0–2.0s | 品牌波形 logo 用 SVG 一笔画描出（stroke-dashoffset），品牌绿描边 | `建立安全会话` / `ESTABLISHING SECURE SESSION` | 静态 |
| 3 | 2.0–4.5s | 终端式三行状态，逐字打出；左侧状态点依次变绿 | `门户身份已核验` / `PORTAL IDENTITY VERIFIED`；`<display_name> · 工号 <username>`；`角色授权：<roles>` | `/api/auth/me` |
| 4 | 4.5–6.5s | 指标数字滚动计数（资产总数/在线/今日已采），扫描线过一遍 | `正在载入资产索引` / `LOADING ASSET INDEX`；`共 N 台资产 · M 台在线` | `/api/overview` |
| 5 | 6.4–8.4s | 光晕收拢 + 白闪一下 + 机位后撤失焦揭幕（scale 1.03 + blur(4px) + opacity 0，约 700ms） | `欢迎访问，<display_name>` / `WELCOME` | `/api/auth/me` |

收尾规则：

- `minMs=2200`（最短展示，避免“闪一下就没了”）；
- 数据在幕 3 就绪 → 不提前结束，播到幕 5 收尾（总长约 8.4s，用户可跳过）；
- 数据未就绪 → 幕 3 下方显示“正在读取资产索引…”，停留等待；
- `maxMs=10000` 硬上限（对齐门户 10s 超时）→ 强制揭幕；
- 跳过后直接进主界面，不写“已播”标记（下次还能看到？——建议**写**，跳过一次就别再烦），由产品定；
- 任何异常 → 立即揭幕，控制台 warn 一条。

### 4.2 插入点与文件改动清单（不新增依赖、不新增请求）

**改动 1：`server/static/index.html`（必须在 HTML 里静态存在，不能 JS 注入）**

- `<head>`：新增 `<style id="hccBootCritical">`：`html.boot-lock{overflow:hidden}`、body 压深色、`#bootLayer{position:fixed;inset:0;z-index:9999;background:#050a12}`；同时给 `<html>` 静态加 `class="boot-lock"`（页面解析即锁，避免露出骨架）。
- `<body>` 第一个节点（`.ambient` 之前）插入完整静态结构：

```html
<div id="bootLayer" data-phase="scene1" aria-hidden="true">
  <div class="boot-grid"></div>          <!-- CSS 网格/点阵 -->
  <div class="boot-grain"></div>         <!-- data-URI SVG 噪点 -->
  <div class="boot-brand">HCC<span>HOST CONFIGURATION CENTER</span></div>
  <svg class="boot-wave" viewBox="0 0 320 80">…波形 path…</svg>
  <div class="boot-status">
    <p data-line="connect"><i></i><b>建立安全会话</b><em>ESTABLISHING SECURE SESSION</em></p>
    <p data-line="identity" hidden><i></i><b>门户身份已核验</b><em>PORTAL IDENTITY VERIFIED</em></p>
    <p data-line="who" hidden><b id="bootName">门户用户</b><em id="bootId">—</em></p>
    <p data-line="role" hidden><b>角色授权</b><em id="bootRoles">—</em></p>
    <p data-line="assets" hidden><b>正在载入资产索引</b><em>LOADING ASSET INDEX</em></p>
  </div>
  <div class="boot-host" id="bootHost" hidden><!-- HOST ××× --></div>
  <button class="boot-skip" id="bootSkip" type="button">跳过 <kbd>Esc</kbd></button>
</div>
```

- `<script defer src="/static/boot.js?v=3.6.0">`（或直接把逻辑并入 `app.js` 末尾，省一个请求——**推荐并入 app.js**）。

**改动 2：`server/static/styles.css`**

- 追加 `#bootLayer` 段落（约 180–220 行），命名空间 `boot-*`，全部使用现有令牌 + 3 个启动专用变量：
  `--boot-bg:#050a12`、`--boot-ink:#eef5ff`、`--boot-accent:#3ddc97`（复用品牌绿）。
- 关键帧清单：`boot-grid-in`、`boot-wave-draw`（stroke-dashoffset）、`boot-scan`（扫描线 2.2s）、`boot-count`（数字无 CSS，JS 驱动）、`boot-glow`、`boot-reveal`（`scale(1.03)+blur(4px)`）。
- 无障碍：在现有全局 `@media (prefers-reduced-motion: reduce)` 兜底（`styles.css:1546-1554`）之外，单独加 `#bootLayer` 的直接显示分支（不逐字、不扫描，600ms 淡出）。

**改动 3：`server/static/app.js`**

- `connect()` 成功/失败处收尾（`app.js:132-145`）；`init()` 里启动判定（`app.js:1052-1068`）。
- 伪代码（示意，不落地）：

```js
const BOOT = { t0: performance.now(), mode: "daily", minMs: 2200, maxMs: 10000, done: false, ready: false };

function bootDecision(me) {            // 只在 me 200 之后调用
  const mode = "daily";                // 常量或 localStorage 覆盖
  if (mode === "off") return bootReveal("off");
  if (mode === "session" && sessionStorage.getItem("hcc.boot.shown")) return bootReveal("session");
  if (mode === "daily" && localStorage.getItem("hcc.boot." + me.username) === today()) return bootReveal("daily");
  bootStart(me);                       // 写文案、挂跳过、推进阶段
}

function bootReady(overview) {         // loadOverview 成功后
  BOOT.ready = true;
  countUp("#bootAssets", overview.total, 1200);
  bootAdvance("assets");
  bootFinishSoon();
}

function bootFinishSoon() {            // minMs 与 dataReady 双条件
  const wait = Math.max(0, BOOT.minMs - (performance.now() - BOOT.t0));
  setTimeout(bootReveal, wait);
}

function bootReveal(reason) {
  if (BOOT.done) return; BOOT.done = true;
  window.__HCC_BOOT__ = { endedAt: Date.now(), reason };
  layer.classList.add("boot-out");     // 700ms；结束后 remove
  document.documentElement.classList.remove("boot-lock");
  if (reason !== "skip") localStorage.setItem("hcc.boot." + BOOT.user, today());
  if (reason !== "skip") sessionStorage.setItem("hcc.boot.shown", "1");
}
```

- 兜底：`setTimeout(bootReveal, 10000)` 在 bootStart 时就挂；`try/catch` 包住全部；`Esc` / 点击跳过 → `bootReveal("skip")`。
- 身份文案用 `textContent` 写入（项目已有 `escapeHtml`，不要 innerHTML）。
- **首访 401**：`connect()` 的 catch 里直接 `bootReveal("unauth")`（此时页面正在 302，动画不该出现）。

### 4.3 播放判定与去重

| 维度 | 建议 | 理由 |
|---|---|---|
| 时机 | 仅在 `/api/auth/me` 返回 200 后播 | 首访 401 会整页跳门户，动画会被截断 |
| 默认频率 | 每人每天一次（`localStorage` 键含 username + 日期） | 每天第一次打开有仪式感，之后不打扰 |
| 会话内 | `sessionStorage` 再兜一层（同 tab 刷新不重播） | 刷新频繁，避免重复 |
| 强制重播 | URL 加 `?boot=1` 或按住 Shift 打开 | 演示/截图需要 |
| 托盘联动 | 托盘菜单加“重播启动动画” → 打开看板 URL 带 `?boot=1` | 与插件 `replay()` 等价 |
| 关闭开关 | 常量 `BOOT_MODE = "off"`（服务端渲染时可传）或 localStorage 覆盖 | 治理兜底 |

注意：`localStorage` 是浏览器配置级、不是 Windows 用户级；多人共用一台机器同一浏览器配置时会共享标记——可接受，且可用 `?boot=1` 覆盖。

### 4.4 音频策略

- **默认静音**：`/` 是整页 SSO 跳转打开的，没有用户手势，Chromium 必然拦截有声播放；
- 可选“开启声音”按钮（右下角小喇叭），点击后 `AudioContext.resume()` 并播一次 0.3s 提示音；
- 素材自建：WebAudio 合成（参考插件的指数包络：gain 从 0.0001 指数上升 20ms 再指数回落，天然无爆音）足够；若要人声，用 TTS 预生成 3 句或直接不做；
- 音频文件必须本地化（`/static/`），禁止外链；若走素材路线，单段 ≤30KB、总 ≤150KB，懒加载（动画到幕 3 才 fetch）。

### 4.5 体积、性能与兼容

- 目标：新增 CSS ≤25KB、JS ≤8KB、无图片、无字体、无新请求（并入现有 3 个静态文件）；
- 动画只用 `transform/opacity/filter` 合成层属性；噪点用 data-URI SVG（一次解析），不使用 canvas 逐帧；
- 兼容基线 = 现状 Chromium 85+，不引入 `:has()`、容器查询等新语法；`backdrop-filter` 可退化；
- 只在 `#bootLayer` 上做动画，结束后整层 `display:none`（或 remove），**不留任何全局 filter/transform**，避免影响主界面滚动与 `position:fixed` 元素。

### 4.6 轻量版 vs 完整版

| | 轻量版（一期） | 完整版（二期） |
|---|---|---|
| 时长 | 2.2–3s | 8.4s（可跳过） |
| 幕数 | 3 | 5 |
| 内容 | 品牌波形描线 → 身份核验（真实姓名/工号）→ 数据就绪淡出 | 加资产数字滚动、扫描线、角色授权、欢迎词、机位后撤揭幕 |
| 改动 | index.html 静态层 + 90 行 CSS + 60 行 JS | 再加 ~150 行 CSS + 120 行 JS |
| 风险 | 极低 | 低（主要是节奏观感） |
| 建议 | **先做，1 周内可验收** | 轻量版跑一周后再决定是否升级 |

---

## 5. 方案 B：托盘启动动画（二期）

> **状态：已按本节实现（3.6.0）**。代码：`collector/tray_splash.py`（新）+ `admin_tray.py`（接入/菜单/配置）；
> 配置键 `splash_mode`（daily/always/first/off）、`splash_last_day`、`splash_first_done`；
> 菜单「启动动画：每天/总是/仅首次/关闭」；`--check`、单实例、缺配置弹窗时不播。
> 可运行预览（不碰 `admin_tray.py`）：双击 [`docs/demo/打开托盘预览.cmd`](demo/打开托盘预览.cmd)（或 `python docs\demo\tray-splash-demo.py`）；该实现未做音效、第三行固定“资产中心已就绪”。
> 补充：自动更新重启不播（`splash_suppress_once` 落盘标记，跨进程生效）；退出托盘时会 `tray_splash.stop()`。

### 5.1 形态与原则

托盘进程**没有主窗口**，唯一可行形态是：进程早期弹一个**自绘无边框 splash 窗口**（约 520×320），播放 2.5–4s 后淡出，托盘图标正常出现。

三条原则：

1. **图标优先**：`icon.run(setup=on_ready)` 先就绪，splash 在后台线程并行——不能因为动画推迟托盘图标出现（否则影响开机可用性）；
2. **零新依赖**：用 tkinter（已随 exe 打包，`pystray`/Pillow 之外不新增 PyQt/PySide）；音频用 `winsound`/`mciSendString`，或默认不做；
3. **绝不阻塞功能**：`--check` 模式、更新重启、单实例二次启动都不弹；任何异常直接跳过进托盘。

### 5.2 时间线（约 3.2s）

| 时间 | 画面 | 文案 |
|---|---|---|
| 0–0.4s | 窗口淡入（`-alpha` 0→0.98），圆角黑卡 + 网格 | — |
| 0.4–1.2s | Canvas 逐帧描出品牌波形 logo（参考 `ui_kit._draw_logo`） | `HCC 资产管理` / `ASSET TRAY` |
| 1.2–2.2s | 三行状态，状态点依次变绿 | `正在连接资产中心…` / `CONNECTING` |
| 1.6–2.2s | 第二行（来自 config 是否已配置、token 是否有效） | `正在核验门户身份…` / `VERIFYING IDENTITY` |
| 2.2–2.8s | 第三行（来自 `poll_once()` 结果） | 在线：`服务在线 · 共 N 台资产`；离线：`当前离线，已转后台重试`（琥珀色，不弹错误框） |
| 2.8–3.2s | 窗口缩小 + alpha 淡出（可往托盘图标方向收拢） | — |

### 5.3 Tk 实现要点（全部零新依赖）

- 窗口：`Toplevel`（主线程隐藏 root）或 `Tk()`；`overrideredirect(True)` 去标题栏与边框 → 等价“标题栏整层不可见”；
- 半透明：`attributes("-alpha", v)` 做淡入淡出；
- 圆角/异形：`attributes("-transparentcolor", "#0b1524")` + Canvas 画圆角卡（注意 color-key 会打掉该色抗锯齿边缘，圆角略硬；Win11 可额外用 DWM `DWMWA_WINDOW_CORNER_PREFERENCE` 补圆角）；
- 置顶与焦点：`-topmost`，但**不要**强制抢焦点；允许鼠标点击/Esc 立即跳过；
- 居中：复用 `ui_kit.apply_window` 的屏幕钳制逻辑（`ui_kit.py:154-184`）；
- DPI：`ui_kit.enable_dpi_awareness()`（`run()` 已调，`ui_kit.py:56-72`）；
- 帧循环：`after(16, tick)`，用 `Canvas.coords/itemconfig` 逐帧刷新（已有先例：`ui_kit.ProgressBar` 的 `after(40,tick)`、`collector/agent.py` 的 Tk 线程）；
- 线程：Tk 窗口放 daemon 线程 `mainloop()`，与 `pystray` 主线程并行；与现有 Tk 对话框共用 `gui_lock`（`admin_tray.py:183`）串行化，避免并发 Tk；
- 无任务栏按钮：`overrideredirect` 天然不出现；注意多显示器场景用主屏居中。

### 5.4 触发策略（config.json 新增键，默认值并入 `admin_tray.py:56-71`）

| 值 | 语义 | 建议 |
|---|---|---|
| `daily` | 每天第一次启动播 | **默认** |
| `always` | 每次启动都播（含开机自启） | 演示/领导检查时用 |
| `first` | 仅首次安装后播一次 | — |
| `off` | 不播 | 用户可关 |
| 例外 | `--check`、更新重启（`--after-update`）、单实例二次启动 | 永不播 |

### 5.5 音频

- 默认**关闭**；可选开启（config `splashSound: false`）；
- 零依赖方案：`winsound.PlaySound(wav, SND_ASYNC)`（需 WAV，可用 Python 标准库 `wave` 生成短提示音）或 ctypes `mciSendString` 播 mp3（Windows 自带 MCI）；
- 不引入 pygame/pydub 等依赖（不符合项目“禁止新依赖”纪律）。

### 5.6 失败降级与发布

- 任何异常（Tk 创建失败、线程异常、超时）→ 销毁 splash，托盘照常启动；5s 硬上限强制关闭；
- 发布链路：改 `admin_tray.py` + spec（若新增资源）→ `build_release.ps1` → `server/artifacts/HCCAdminTray.zip` → 客户端自动更新（`/api/source/version?target=admin`）；
- 版本串：`admin_tray.py:27` 的 VERSION 与 `APP_VERSION`、`collector/agent.py`、`profile_store`、`main.py`、`index.html ?v=` 同步升一次；
- 验收：`tools/e2e_admin_check.py`（编译版冒烟）+ `tools/_ui_shot.py`（截图基线 `build/screenshots/before|after/`）+ 手工检查 1366×768 / 1920×1080 / 150% DPI。

### 5.7 备选：WebView2 壳（三期可选）

若未来希望“托盘和网页共用同一份动画 HTML”：启动时用 WebView2 加载 `#bootLayer` 页面。代价：需 WebView2 Runtime（Win10/11 一般自带，但企业镜像不一定）、PyInstaller 体积 +~10MB、COM/线程初始化复杂度、与 Tk 设计系统割裂。**不建议一期做**，只在“以后桌面端统一成 Web 壳”时考虑。

---

## 6. 共用规范（两处同源）

1. **文案表**：五幕（connect / identity / role / assets / welcome）中英对照唯一真源，放在 `docs/HCC-启动动画规范.md`（可选新建），web 与托盘各自读取常量。
2. **令牌**：web CSS 变量与 `ui_kit.COLORS` 已有两套对齐（`styles.css:7-43`、`ui_kit.py:20-39`），新增启动专用三色
   `boot-bg:#050a12`、`boot-accent:#3ddc97`、`boot-muted:#6e86a3`；两处保持一致。
3. **阶段语义**：`connect → identity → role → assets → welcome` 五个阶段名两处一致，便于将来埋点/日志。
4. **可观测**：web 写 `window.__HCC_BOOT__ = {t0, endedAt, reason}`；托盘写一行 `boot.log`（来源、模式、耗时、是否离线）。
5. **开关归属**：web 用 `localStorage`/常量；托盘用 `config.json`；**都不放服务端配置**（避免为动画改接口/数据表）。

---

## 7. 实施路线与验收

| 阶段 | 内容 | 工作量 | 交付物 |
|---|---|---|---|
| M1 | 方案 A 轻量版（3 幕 / 2.2s）+ 开关 + 跳过 + 兜底 + 静态断言测试 | 0.5–1 天 | 改 3 个静态文件；新增 `tests/test_36_boot.py` |
| M2 | 方案 A 完整版（5 幕 / 8.4s）+ 数据驱动文案 + 截图基线 | 1–1.5 天 | 同上 + `build/screenshots/after/web-boot-*.png` |
| M3 | 方案 B 托盘 splash（3.2s / 每日一次 / 可跳过 / 零依赖） | 1.5–2 天 | 改 `admin_tray.py` + 重新打包 + e2e 冒烟 |
| M4（可选） | 托盘菜单“重播启动动画”、`?boot=1`、设置项、埋点 | 0.5–1 天 | 菜单项 + 文档 |

**M1 验收清单**：

- [ ] `/` 首帧即黑/深色，无骨架闪动；F5 刷新不重播（sessionStorage）；次日首开重播（localStorage）；
- [ ] 登录态下播放，`/api/auth/me` 200 之后才出现；首访 401 直接跳门户、不播；
- [ ] 数据就绪即收尾；门户慢时最多 10s 强制揭幕；
- [ ] 跳过按钮 + Esc 生效；`prefers-reduced-motion` 下 600ms 淡出；
- [ ] 多人共用同浏览器：按 `username` 区分标记；`?boot=1` 可强制重播；
- [ ] 结束后主界面滚动/弹层/fixed 元素不受影响；浏览器 1366×768、1920×1080、150% 缩放正常；
- [ ] 新增内容不引外链、不引字体、无新依赖；`?v=` 版本串与 `APP_VERSION` 等 5 处同步；
- [ ] 3 个既有版本断言测试更新通过；新增静态断言（含 `#bootLayer`、10s 上限、reduced-motion 分支、无外链、体积上限）。

---

## 8. 风险与对策

| 风险 | 等级 | 对策 |
|---|---|---|
| 素材版权（插件人声/音效/原片风格） | **高** | 不复用任何插件素材；视觉只用 HCC 自有品牌与“档案/终端”排版语言；音频自建或不做 |
| 音频 autoplay 被拦 | 中 | 默认静音；点击后解锁；不做“必须听到声音”的文案设计 |
| 动画拖慢/遮挡首屏 | 中 | 最短 2.2s + 数据就绪收尾 + 10s 硬上限 + 跳过常驻 + 总开关 |
| 首访 401 截断动画 | 必然 | 判定放在 me 200 之后；unauth 直接揭幕 |
| 多人共用浏览器共享标记 | 中 | 按 username 建键；`?boot=1` 强制重播；接受“换人可能不播” |
| 内网旧内核/IE 模式 | 中 | 现状即不支持，动画沿用 Chromium 85+ 基线，不新增更高要求 |
| PyInstaller one-dir 冷启动晚于 Python | 中 | 接受 splash 晚 0.3–1s 出现；不为更早启动引入 PyInstaller Splash（静态图，无动画） |
| 版本串不同步导致缓存/断言失败 | 高 | 升版本一次改齐 5 处 + `?v=` + 3 个测试；改前端可热更新，但版本串必须先对齐 |
| 托盘动画与图标就绪顺序竞争 | 中 | 图标优先、splash 并行；异常一律跳过；`--check`/更新重启禁播 |
| 观感“像宣传片/太花” | 中 | 轻量版先行；默认每日一次；给关闭开关；收集一周反馈再决定是否升级完整版 |

---

## 9. 明确不做 / 暂不做

1. **不做** 插件素材（mp3/原片 logo/角色形象）的直接移植或二次创作；
2. **不做** 17s 全片复刻、强制两次点击确认；
3. **不做** 视频/GIF/大图启动页（违背“纯静态、零外部资源”现状）；
4. **不做** Electron/WebView2 桌面壳（HCC 是托盘 + 浏览器架构，改壳成本远超收益）；
5. **不做** DWM/无边框自绘标题栏路线（托盘是 Tk 小工具，`overrideredirect` 已够用）；
6. **暂不做** 服务端按用户去重的播放记录（当前无用户表，需改接口/数据表，收益低）。

---

## 10. 附录：可直接照着写的骨架（示意，不落地）

### A. Web 版启动层骨架（HTML）

```html
<!-- index.html：<head> 内 critical -->
<style id="hccBootCritical">
  html.boot-lock{overflow:hidden!important}
  html.boot-lock body{background:#050a12!important}
  #bootLayer{position:fixed;inset:0;z-index:9999;background:#050a12;color:#eef5ff}
</style>

<!-- index.html：<body> 第一个节点 -->
<div id="bootLayer" data-phase="scene1" role="status" aria-live="polite">
  <div class="boot-grid"></div>
  <div class="boot-grain"></div>
  <svg class="boot-wave" viewBox="0 0 320 80" aria-hidden="true"><path d="…"/></svg>
  <p class="boot-title">主机资产中心<em>HOST CONFIGURATION CENTER</em></p>
  <div class="boot-status" id="bootStatus"></div>
  <button class="boot-skip" id="bootSkip" type="button">跳过 ESC</button>
</div>
```

### B. Web 版收尾状态机（伪代码）

```
init():
  bootStart()  ← 只在 me 200 后调用
  setTimeout(reveal, 10000)  // 硬上限
  Esc/点击 → reveal("skip")
connect() 成功 → bootDecision(me) → bootStart(me)
loadOverview() 成功 → bootReady(overview) → countUp + bootFinishSoon()
connect() 失败/401 → reveal("unauth")  // 立刻揭幕，走原跳转
reveal(reason):
  if done: return
  done = true; 记录 __HCC_BOOT__; 写去重标记（skip 除外）
  layer.classList.add("boot-out"); 700ms 后 remove; 解 boot-lock
```

### C. 托盘 splash 骨架（Tk 伪代码）

```
def run_splash(on_ready, config):
    try:
        if not should_play(config): return
        t = threading.Thread(target=_splash_main, args=(on_ready,), daemon=True)
        t.start()
    except Exception:
        pass  # 静默降级，直接进托盘

def _splash_main(on_ready):
    root = tk.Tk(); root.overrideredirect(True); root.attributes("-topmost", True)
    root.attributes("-alpha", 0.0)
    # Canvas 画圆角卡 + 网格 + 波形；after(16, tick) 帧循环
    # 阶段：fade-in → logo draw → connect/verify → poll_once 结果 → fade-out
    # Esc / 点击 → 立即关闭；5s 超时 → 强制关闭
```

---

## 附：本方案的分析依据（只读核对）

- 插件：`lib/splash.js`（1750 行，全部读完）、`lib/splash.css`（1182 行）、`lib/index.js`（416 行）、`lib/client.js`（869 行）、`README.md`、`DESKTOP.md`、`INSTALL.md`、`AUDIO-FIELDS.md`、4 套 `test/smoke-*.mjs`、`package.json`、`cordis.patch.yml`、`preview/index.html`。
- HCC：`server/api.py`、`server/portal_auth.py`、`server/static/index.html|app.js|styles.css`、`server/__main__.py`、`admin_tray.py`（941 行）、`HostCollector.spec`/`HCCAdminTray.spec`/`build/pyinstaller/HCCAdminTray/*`、`collector/ui_kit.py`、`build_release.ps1`、`docker-compose.yml`、`start.ps1`、`docs/*`、`README.md`。
- 本次未修改任何业务代码、未运行任何构建/安装/部署命令；所有结论以源码行号为准，实际观感与首屏耗时仍建议实机点一遍再定稿。
