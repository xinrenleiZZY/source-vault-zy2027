# HCC 启动动画设计方案（登录后首屏 · 完整规格）

> 版本定位：**设计规格 v2（2026-11-16 评审后修订）**，不落代码。当前代码快照为 **3.6.0**（`api.py:34`、`index.html:17/633` 均为 `?v=3.6.0-boot`），本特性随 **3.6.0** 发布。
> 本文与 [`HCC-启动动画改造方案.md`](./HCC-启动动画改造方案.md)（分析 + 路线）、[`demo/hcc-boot-demo.html`](./demo/hcc-boot-demo.html)（可运行原型）配套。
> **行号说明**：文中行号基于 2026-11 当前快照；代码若继续演进，实现时以**函数名/选择器/常量名**为准，行号仅用于快速定位。
> 约束：不改服务端接口/数据表；不新增依赖；前端纯静态（无构建）；只动 `server/static/` 三个文件（可选方案 B 另加 `/` 路由一行提示注入）。
> 术语：**启动动画 = 登录成功后、主界面数据就绪前的首屏过场**，不是开机视频，也不是登录页。

---

## 0. 先回答两个关键问题

**Q1：是登录后出现吗？**

是。准确时机是：**SSO 登录成功、浏览器带着有效 `hcc_portal_token` cookie 重新载入 `/`，且 `/api/auth/me` 返回 200 之后**。

现状链路（`server/api.py` + `server/static/app.js`）：

```
首访：GET / （不鉴权，直接返回页面壳；api.py:721-723）
      → app.js: GET /api/auth/me（app.js:132 connect() → api() 87-105）→ 401
      → redirectToPortal()（app.js:107）：GET /api/auth/sso-redirect（api.py:224）→ 302 门户 /login?redirect=...
      → 门户登录 → GET /api/auth/sso/callback（api.py:230）→ 服务端换 token 写 HttpOnly cookie → 302 回 /
      ↑ 这一整段是「整页跳转」，任何动画都会被卸载，所以首访不播

回到 /：GET / → app.js: GET /api/auth/me → 200
      → GET /api/overview（app.js:176 loadOverview()）→ 渲染主界面
      ↑ 动画只在这段播放（从 me 200 前后开始，到 overview 就绪收尾）
```

补充事实（决定设计）：`/api/auth/me` 在**没有 cookie** 时是**立即 401**（`portal_auth.py:95-98`，不发门户请求）；带 cookie 时才会实时调门户 `/api/auth/me`，超时 10s（`portal_auth.py:33`）。所以“门户慢 10s”只会发生在已登录的页面加载上——正是动画最该覆盖的窗口。

**Q2：能不能在登录还没判定时就先播？**

默认不做（安全优先）。但门户慢时用户要盯着 10s 骨架屏，体验很差。设计里给两种策略，见 §2.3：

- **策略 A（默认，M1）**：只在 `me` 200 后播。零服务端改动，零误播风险。
- **策略 B（增强，M2 可选）**：`/` 路由注入一个“本机有会话 cookie”的提示（只判断存在性，不校验），有提示就在页面加载 200ms 后起幕 1–2；`me` 返回后分流：200 继续 / 401 立即中止（页面本来就要跳门户）/ 403 中止并显示权限层 / 5xx 用“连接失败”收尾。

---

## 1. 定位与设计原则

**它不是宣传片，是“授权 + 加载过程的可视化”。** 每句话都对应一个真实阶段，每个数字都来自真实接口；任何时刻都可以跳过；任何失败都不阻塞主界面。

四条硬原则：

| # | 原则 | 落地判据 |
|---|---|---|
| P1 | **纯增量** | 动画代码异常/资源失败/超时 → 立即揭幕；最坏结果只是“没有动画”，绝不黑屏、绝不锁死 |
| P2 | **数据驱动收尾** | 固定幕 1–3（4.2s）；幕 4 等 `overview`；总时长约 8.4s，数据晚到则顺延，硬上限 10s |
| P3 | **可跳过且有总开关** | 右上角跳过 + Esc + 点击；`localStorage['hcc.boot.mode']='off'` 一键关闭；跳过也算已播 |
| P4 | **不引入新资产** | 零图片、零字体、零外部请求；只用 CSS/SVG/WebAudio（音效默认关） |

与 `dsh-startup-screen` v1.3.0 的关系：借“叙事结构 + 首屏注入 + 三档兜底 + 去重 + 逐字终端感”，**不搬**它的暖白档案风、真人录音/音效、DSH 专属注入与标题栏探针（见附录 C）。

---

## 2. 出现时机与播放判定

### 2.1 判定顺序（唯一真源：内联脚本 + me 200 后的二次判定）

```
内联脚本（页面解析期，同步，不需要 username）：
  force = URL ?boot=1 或 sessionStorage['hcc.boot.force']==='1'
  1. force                                   → 标记「播」，不写标记
  2. mode === 'off'（且 !force）             → 标记「不播」reason=off
  3. mode === 'session' 且 shown==='1'       → 标记「不播」reason=session
  4. 其余                                     → 标记「待定」，层保持隐藏（见 §10.1）

me 200 后的 app.js（此时才知道 username）：
  5. mode === 'daily' 且 localStorage['hcc.boot.day.<username>'] === 今天
                                             → 不播，reason=daily
  6. 否则                                     → boot.start()：显示层、锁滚动、t0 起算
  me 401/403/5xx → 不播
```

- **`mode` 的单一真源**：`localStorage['hcc.boot.mode']`（缺省/非法值回落 `daily`）；内联脚本与 `app.js` 读同一个键，**不存在第二个常量**（早期草稿里的 `BOOT_MODE` 常量作废）。
- **`force` 的写入者**：内联脚本检测到 `?boot=1` 时写 `sessionStorage['hcc.boot.force']='1'` 并清掉 URL；`force` 期间**不写任何“已播”标记**，也不受 `off` 限制（重播/演示/托盘菜单需要）。
- **空 `username`**：不写 `hcc.boot.day.` 这类空键，直接按“未播”处理；不写即不会误判。
- **层默认隐藏**：`#bootLayer` 以 `visibility:hidden` 静态存在（不是首帧黑幕），任何“不播”分支都不会出现黑屏/锁滚动；只有 `boot.start()` 才显示并锁滚动。因此**不存在“先黑一帧再移除”的闪烁问题**，内联脚本也不需要为去重而删节点。
- **日期用本地日期** `YYYY-MM-DD`（`toLocaleDateString('sv-SE')` 或手拼），不要用 `toISOString()`（UTC，上海时区会变成早上 8 点切换）。
- 键含 `username`：`hcc.boot.day.<username>`（多账号共用浏览器时互不影响）。

### 2.2 场景判定表

| # | 场景 | me 结果 | 是否播 | 说明 |
|---|---|---|---|---|
| 1 | 首访（无 cookie） | 401（立即） | ❌ | 整页跳门户，不播 |
| 2 | 门户登录后跳回 `/` | 200 | ✅ | 主场景，当天首次 |
| 3 | 已登录刷新（同 tab） | 200 | ❌（session 标记） | 刷新不重播 |
| 4 | 已登录新开标签页 | 200 | 视 mode | `daily` 不播、`session` 播一次、`always` 播 |
| 5 | 隔天首次 | 200 | ✅ | 本地日期变化 |
| 6 | 点击“退出企业门户”再登录 | 200 | ❌（当天已播） | 需要演示时用 `?boot=1` |
| 7 | 门户慢（3–10s） | 200（延迟） | ❌ 策略 A / ✅ 策略 B | 策略 A：`me` 期间无动画（正常骨架），返回后才播；策略 B：幕 1–2 等待，5s 内分流 |
| 8 | 门户不可达 | 5xx/超时 | ❌（策略 A）/ ✅收尾（策略 B） | 不播也不能加重等待感 |
| 9 | 角色无权（403） | 403 | ❌ | 显示现有 `#permissionLayer`，动画不进 |
| 10 | `?boot=1` | 任意 | ✅（200 时） | 演示/截图/托盘“重播” |
| 11 | reduced-motion | 200 | ✅（精简版） | 600ms 淡出 |
| 12 | 后台标签页打开 | 200 | ❌ 不播 | `document.hidden` → 层保持隐藏（见 §7.4） |

### 2.3 策略 A / B 对比

| | 策略 A：登录后播（默认） | 策略 B：会话预演（可选增强，M2） |
|---|---|---|
| 起始可见 | 层静态存在但 `visibility:hidden`；`me` 200 后 ~0ms 显示并起播 | 页面加载 200ms 后显示并起播幕 1–2（不含身份） |
| 服务端改动 | 无 | `GET /` 读 cookie 存在性，在 `<html>` 上加 `data-boot-hint="session"` |
| 首访误播 | 不会（层不可见，`me` 401 照常跳门户） | 不会（无 cookie 无提示） |
| 门户慢 10s | 层保持隐藏，用户看到的是现有骨架屏（与今天一致）；`me` 返回后才播 | 幕 1–2 + “正在核验门户身份…”，`me` 回来后分流 |
| cookie 过期 | 不会播 | 播 0.2–1s 后 `me` 401 → 隐藏层并跳门户（整页跳转，无残留） |
| 黑屏风险 | 无（未显示即不锁滚动） | `me` 401/403/5xx 必须隐藏层并解锁；**5s 内必须分流** |
| 建议 | **M1 先做** | M2 视“门户慢”实际投诉量决定 |

> 本文后续以策略 A 为基线；策略 B 的差异见 §10.4，未实现前不影响 M1。

---

## 3. 体验规格（5 幕 · 约 8.4s；data 晚就绪则顺延，硬上限 10s）

所有时间为 `t=0` 起算（`t=0` = `me` 200 且判定通过、`boot.start()` 的第一帧）。设计目标值，允许 ±10%。

固定节奏：幕 1–3 共 4.2s；幕 4 在 4.2s 出现并等 `overview`；幕 5 在 `max(overview 就绪 + 1.6s, 6.4s)` 开始，约 2.0s 后揭幕。

- `overview` 在 4.8s 前就绪 → 总时长约 **8.4s**；
- `overview` 更晚 → 总时长 = 就绪时刻 + 约 2.0s（幕 4 的“加载中”停留）；
- 总时长硬上限 **10s**（到点强制揭幕）。

`MIN_MS=2200` 只用于跳过/异常时的快速收尾，**不参与正常路径**（早期草稿用它提前揭幕，会跳过幕 5，作废）。

### 幕 1：黑幕 → 建立（0 – 1.0s）

| 项 | 规格 |
|---|---|
| 画面 | 全屏深底（`#050a12`）+ 网格（44px，radial mask 淡出）+ 噪点（opacity .05）；四角机框线错峰出现；左上角品牌块 `HCC / HOST CONFIGURATION CENTER` |
| 动效 | 网格/噪点/品牌块/四角/进度条在 `t=1.0s` 一起出现（与原型 `.lit` 同刻）：网格淡入 1.2s、品牌块 opacity 600ms、四角 stagger 80ms |
| 文案 | 中文主字 `主机资产中心`（clamp(24px,3vw,38px)、字距 .22em）英文副题 `HOST CONFIGURATION CENTER`（等宽 12px，字距 .44em） |
| 数据 | 静态 |
| 进度 | 5% |
| 声音 | 无（音效默认关） |

### 幕 2：品牌波形一笔画（1.0 – 2.2s）

| 项 | 规格 |
|---|---|
| 画面 | 中心上方 SVG 波形（340×86），stroke 2.2px，品牌绿 `#3ddc97`，drop-shadow 10px |
| 动效 | `stroke-dashoffset: len → 0`，1000ms，`cubic-bezier(.55,.06,.24,1)`，t≈1.2s 起 |
| 文案 | `建立安全会话` / `ESTABLISHING SECURE SESSION` |
| 进度 | 16% |
| 声音 | 可选 step 提示音（0.02 增益） |

### 幕 3：身份核验（2.2 – 4.2s，真实数据）

| 项 | 规格 |
|---|---|
| 画面 | 主字 `门户身份已核验`；副题 `PORTAL IDENTITY VERIFIED`；下方三栏元信息：`<姓名> · 工号 <username> · <角色>`；左下角三行状态点依次点亮 |
| 动效 | 主字 setZh（渐显 + 上移 10px，500ms）；元信息 2.9s 出现（进度 40%）；`角色授权` 3.5s 出现；状态行 stagger 120ms |
| 数据 | `/api/auth/me`：`display_name`、`username`、`roles` |
| 进度 | 30% → 40% → 52% |
| 声音 | 可选 tick |

### 幕 4：资产索引（4.2 – 6.4s，数据就绪驱动）

| 项 | 规格 |
|---|---|
| 画面 | 主字 `正在载入资产索引` / `LOADING ASSET INDEX`；就绪后：数字滚动 `128 台资产 · 96 台在线 · 41 台今日已采` + 一道扫描线（96px 高黑渐变，2.2s 自上而下） |
| 动效 | 数字滚动 900ms（easeOutCubic：`1-(1-k)^3`）；扫描线 `top:-16% → 104%` |
| 数据 | `/api/overview`：`total`、`online`、`today_collected`（缺失字段显示 `—`） |
| 等待分支 | 若 4.2s 时数据未就绪：停在幕 4，元信息位置显示 `等待后端数据…`（不报错、不弹窗） |
| 进度 | 64% → 84% |
| 时长 | 数据就绪后再停留 1.6s 进入幕 5；**总时长超过 t=10s 强制揭幕** |

### 幕 5：欢迎 + 揭幕（6.4 – 8.4s）

| 项 | 规格 |
|---|---|
| 画面 | 左下状态行淡出；主字 `欢迎访问，<姓名>`；副题 `WELCOME, SESSION ESTABLISHED`；绿色径向光晕从中心扩散；近白闪（`#eaf6ff`，峰值 opacity .55，保持 90ms）→ 340ms 降为 0；随后整层 `scale(1.035) + blur(5px) + opacity 0` |
| 动效 | 光晕 1250ms `cubic-bezier(.22,.68,.2,1)`；白闪 70ms 上升 + 90ms 保持 + 340ms 下降；揭幕 780ms `cubic-bezier(.4,0,.2,1)` |
| 数据 | me |
| 进度 | 96% → 100% |
| 声音 | 可选 confirm 音 |

### 收尾与分支

| 分支 | 行为 | 记已播 |
|---|---|---|
| 正常完成 | 幕 5 揭幕，移除层 + 解锁滚动 | ✅ |
| 跳过（按钮/Esc/点击） | 立即揭幕（700ms 淡出）；不播剩余幕；`MIN_MS` 只用于此分支的快速收尾 | ✅（force 期间不写） |
| 硬上限（10s） | 立即揭幕；若数字未滚完，直接落最终值 | ❌（下次可重试） |
| `overview` 失败 | 显示“资产索引暂不可用”，1.2s 后揭幕（不等待） | ✅（已算完整展示） |
| `me` 失败（仅策略 B） | 隐藏层、解锁、播“服务连接中断”≤1.2s 后揭幕 | ❌ |
| 未登录/403 | 不播；层保持隐藏；走现有跳转/权限层 | ❌ |
| 运行时异常 | 立即隐藏层 + 解锁 + `console.warn`；`window.__HCC_BOOT__.reason='error'` | ❌ |

---

## 4. 视觉规范

### 4.1 令牌（只新增 2 个，其余全部复用现行 `styles.css:7-43` 的真实令牌）

现行令牌（`styles.css:7-43`，**以这里为准，不要自造 `--sub`/`--primary` 之类不存在的名字**）：

| 用途 | 真实令牌 | 值 |
|---|---|---|
| 页面底色 | `--bg` | `#070d17` |
| 面板色 | `--panel-solid` / `--panel-2` | `#0f1b2c` / `#142239` |
| 描边 | `--line` / `--line-soft` / `--line-strong` | `rgba(148,174,210,.13)` / `.07` / `.22` |
| 文字 | `--text` / `--text-soft` / `--muted` / `--muted-dim` | `#eef5ff` / `#c6d7e9` / `#8ea1ba` / `#62809f` |
| 品牌色 | `--blue` / `--green` / `--cyan` / `--amber` / `--rose` / `--violet` | `#5294ff` / `#3ddc97` / `#37d1d9` / `#f6bb54` / `#ff728a` / `#a78bfa` |
| 缓动 | `--ease` | `cubic-bezier(.22,.8,.3,1)` |

启动层新增 2 个（写在 `#bootLayer` 作用域内，不污染全局）：

```css
#bootLayer{
  --boot-bg: #050a12;        /* 比 --bg 再深一档，避免与主界面黑度相同 */
  --boot-ink: var(--text);   /* 直接复用 */
  --boot-accent: var(--green);
  background: var(--boot-bg); color: var(--boot-ink);
}
```

**不做暖白主题**：HCC 主界面是深海军蓝玻璃（`styles.css:7-43`），暖白启动页会像两个产品；也不做主题切换（省一套设计与验收）。

### 4.2 字体与排版

沿用项目现有字体栈（`styles.css:56` 与各等宽处使用），不引入 webfont：

| 用途 | 字体栈 | 字号 | 字重 | 字距 |
|---|---|---|---|---|
| 中文主字 | `"Segoe UI", "Microsoft YaHei UI", "PingFang SC", "Microsoft YaHei", sans-serif` | `clamp(24px, 3vw, 38px)` | 600 | .22em |
| 英文副题 | `"Cascadia Code", Consolas, monospace` | 12px | 400 | .44em |
| 品牌块 | 同中文主字 | 30px | 700 | .30em |
| 元信息/状态行 | `"Cascadia Code", Consolas, monospace` | 10–12px | 400 | .16em |
| 数字 | 同中文主字（`font-variant-numeric: tabular-nums`） | 26–44px | 600 | .04em |

> 原型 `docs/demo/hcc-boot-demo.html` 里为了观感用了 `Bahnschrift/DIN` 作为数字/品牌字体；**落地时以本表为准**（项目内没有 DIN，不要新增字体依赖）。

所有主字块 `min-height` 固定（防抖动）；中文用 `text-indent` 补字距造成的视觉偏移。

### 4.3 栅格与层级

- 边距：左右 46px、上下 44px（≤900px 时 24px）；
- 版心：`top:47%` 垂直居中，宽 `min(780px, 86vw)`；
- 进度条：左对齐、`width:min(520px,46vw)`、`bottom:34px`、1px、品牌绿；
- 层级（`z-index`）：启动层 9999（现有 `#permissionLayer` 之上，由它自己控制在动画结束后才可能有意义）；扫描线/噪点/光晕在层内用 0–3。

### 4.4 响应式与缩放

| 断点 | 变化 |
|---|---|
| ≥1600px | 版心 780px，字号取上限 |
| 1366–1600 | 默认 |
| 900–1366 | 边距 32px，字号按 clamp 缩放 |
| <900 | 边距 24px；隐藏品牌副标；状态行与进度条按安全区上移 24px（与现有 `styles.css` 的 800 断点保持同一量级，落地时以现有媒体查询为准） |
| <640 | 隐藏品牌副标（与原型一致） |
| 200% 浏览器缩放 | 版心 `86vw` + clamp，不出现横向滚动；主字最多 2 行 |

> 原型为演示页在底部加了控制条，生产页没有控制条，**不要照搬原型为控制条让位的偏移**。

---

## 5. 动效实现规范

### 5.1 动画清单（全部 CSS，禁止 JS 逐帧改布局）

> 下表是**落地命名**：统一 `boot-` 前缀，且选择器全部限定在 `#bootLayer` 作用域内（例：`#bootLayer .boot-zh`）。
> 原型 `docs/demo/hcc-boot-demo.html` 是独立页，为了短用了简名（`.zh/.en/.lines/.scanline/...`），抽取代码时按下表改名，**不要把通用名裸写进主样式表**。

**原型 class → 生产 class 映射（必须照此改名）**

| 原型（demo） | 生产（styles.css） | 作用 |
|---|---|---|
| `.grid` / `.grain` | `.boot-grid` / `.boot-grain` | 网格 / 噪点 |
| `.corner` ×4 | `.boot-corner` ×4 | 四角机框 |
| `.wave` / `#wavePath` | `.boot-wave` / `#bootWavePath` | 品牌波形 SVG |
| `.zh` / `.en` | `.boot-zh` / `.boot-en` | 中文主字 / 英文副题 |
| `.meta` | `.boot-meta` | 元信息行 |
| `.lines p` | `.boot-lines p` | 左下三行状态 |
| `.skip` | `.boot-skip` | 跳过按钮 |
| `.scanline` / `.glow` / `.flash` | `.boot-scan` / `.boot-glow` / `.boot-flash` | 扫描线 / 光晕 / 白闪 |
| `.progress i` | `.boot-progress i` | 进度条 |
| `#bootLayer.lit` | 同名（触发类） | `t=1.0s` 第二组元素入场 |
| `.zh.show` / `.en.show` / `.meta.show` / `.lines p.show` | `.boot-show`（统一） | 文案渐显触发 |
| `.lines p.on` | `.boot-on` | 状态点变绿 |
| `.scanline.go` / `.glow.go` | `.boot-go` | 扫描/光晕启动 |
| `#bootLayer.out` | 同名（触发类） | 揭幕过渡 |
| `#bootLayer.gone` | 同名 | 移除后兜底 |

> 数字滚动是唯一允许的 JS 逐帧例外（`requestAnimationFrame` 改 `textContent`，不触发布局）。

| 层 | 类/伪元素 | 实现 | 时长/缓动 |
|---|---|---|---|
| 网格 | `.boot-grid` | `background-image` 双 linear-gradient 44px + radial `mask-image`，opacity 0→.9 | 1.2s ease |
| 噪点 | `.boot-grain` | data-URI SVG `feTurbulence`（baseFrequency .85，octaves 2），opacity .05，`mix-blend-mode:overlay` | 静态 |
| 机框 | `.boot-corner` ×4 | 1px 线 + translate(±10px) 入场，stagger 80ms | .5s/.7s |
| 波形 | `.boot-wave path` | JS 设 `stroke-dasharray/offset = getTotalLength()`，transition 到 0 | 1s `cubic-bezier(.55,.06,.24,1)` |
| 主字 | `.boot-zh` | opacity 0→1 + translateY(10px)→0 | .5s/.6s `cubic-bezier(.16,.84,.24,1)` |
| 状态行 | `.boot-line` | opacity + translateY(6px)，stagger 120ms | .45s |
| 状态点 | `.boot-line.on i` | 背景变绿 + box-shadow 8px | .3s |
| 扫描线 | `.boot-scan` | 96px 黑渐变，top -16%→104% | 2.2s `cubic-bezier(.42,0,.58,1)`，只跑一次 |
| 光晕 | `.boot-glow` | `radial-gradient` 130vmax，scale(.06)→1 + opacity 0→1 | 1.25s `cubic-bezier(.22,.68,.2,1)` |
| 白闪 | `.boot-flash` | 纯白层 opacity 0→.55（70ms）→0（340ms） | 见左 |
| 揭幕 | `#bootLayer.out` | `opacity:0; transform:scale(1.035); filter:blur(5px)` | 700/780ms `cubic-bezier(.4,0,.2,1)` |
| 进度条 | `.boot-progress i` | `width` 过渡 | .7s `cubic-bezier(.16,.84,.24,1)` |

### 5.2 性能约束

- 只动 `transform / opacity / filter`；不触发布局（不写 `top/left/width` 关键帧，进度条除外——它是 1px 细线，代价可忽略）；
- `will-change` 只加在 `#bootLayer` 与光晕（播放期加，结束移除）；
- 噪点用一张 SVG data-URI，不 canvas 逐帧；
- 动画期间 `document.documentElement` 加 `boot-lock`（`overflow:hidden`），结束必须移除（否则主界面滚不动）；
- 帧率目标：1366×768 集显 60fps；如掉帧，先砍噪点/光晕（它们在 reduced-motion 分支本来就不显示）。

---

## 6. 数据与文案映射

### 6.1 字段映射

| 位置 | 来源 | 规则 |
|---|---|---|
| 姓名（幕 3/幕 5） | `me.display_name || me.username || "门户用户"` | 长度 > 12 字符截断 + `…`；`textContent` 写入（不用 innerHTML） |
| 工号 | `me.username` | 空 → `—`；过长 > 16 截断 |
| 角色 | `me.roles`（数组） | `join(' · ')`；>3 个显示前 3 + `等 N 个`；空 → `未分配角色` |
| 资产总数 | `overview.total` | 数字千分位；`null/undefined` → `—` |
| 在线 / 今日已采 | `overview.online` / `overview.today_collected` | 同上；今日已采附带完成率（现有逻辑） |
| 服务时间 | `overview.server_time` | 已有页脚使用，动画不重复显示 |

**禁止**：把 `roles` 或姓名拼进 `innerHTML`；后端返回的字符串可能含尖括号（安全红线，参考现有 `escapeHtml`）。

### 6.2 文案总表（唯一真源，实现时放常量）

| 幕 | 中文主字 | 英文副题 | 说明 |
|---|---|---|---|
| 1 | 主机资产中心 | HOST CONFIGURATION CENTER | 静态 |
| 2 | 建立安全会话 | ESTABLISHING SECURE SESSION | 静态 |
| 3a | 门户身份已核验 | PORTAL IDENTITY VERIFIED | me 200 |
| 3b | （元信息）`张三 · 工号 0087 · HCC · IT` | — | 动态 |
| 3c | 角色授权 · HCC · IT | ROLE GRANTED | 动态，角色为空→`未分配角色` |
| 4a | 正在载入资产索引 | LOADING ASSET INDEX | 静态 |
| 4b | （元信息）`128 台资产 · 96 台在线 · 41 台今日已采` | — | overview 就绪 |
| 5 | 欢迎访问，张三 | WELCOME, SESSION ESTABLISHED | me |
| 跳过按钮 | 跳过 ESC | — | 右侧 |

底部状态行（左下角三行，与幕对应）：

1. `门户身份已核验` / `PORTAL IDENTITY VERIFIED`
2. `角色授权` / `ROLE GRANTED`
3. `正在载入资产索引` / `LOADING ASSET INDEX`

### 6.3 异常文案

| 情形 | 主字 | 副题 | 处理 |
|---|---|---|---|
| overview 5xx | 资产索引暂不可用 | ASSET INDEX UNAVAILABLE | 继续收尾（不等待），主界面自己会显示错误态 |
| me 5xx（仅策略 B） | 服务连接中断 | CONNECTION LOST | 1.2s 后揭幕，主界面显示“服务离线” |
| 任意 JS 异常 | — | — | 立即揭幕，console.warn |

---

## 7. 状态机

### 7.1 状态

```
idle → gate → (suppressed → done)
             ↓
          scene1 → scene2 → scene3 → scene4(waitingData) → scene5 → revealing → done
                          ↘ aborted（401/403/error）
```

### 7.2 事件与转移

| 状态 | 事件 | 动作 | 下一状态 |
|---|---|---|---|
| gate | 判定不播（off/session） | 层保持隐藏；不锁滚动；只记标记 | done |
| gate | 待定 | 什么都不做（层隐藏、不记 t0、不挂 cap） | idle |
| idle | `start(me)` 且 daily 命中 | 隐藏层，reason=daily | done |
| idle | `start(me)` 且应播 | 显示层、锁滚动、**t0 起算**、挂 9s failsafe + 10s 上限、挂跳过 | scene1 |
| scene1/2/3 | tick 到点 | 推进文案/进度/动效 | 下一幕 |
| scene3 | 进入 scene4（4.2s） | 写姓名/工号/角色已完成 | scene4 |
| scene4 | overview ok | 数字滚动 + 扫描线 + `dataReady=true` | scene4→scene5（`max(now+1.6s, 6.4s)`） |
| scene4 | overview 失败 | 显示异常文案，`dataReady=true`（不 abort） | scene5 |
| 任意 | skip / Esc / 点击 | 若 `idle` 先记 `pendingSkip`；否则揭幕 | revealing→done |
| 任意 | 10s 硬上限 | 揭幕，数字落终值 | revealing→done |
| 任意 | 9s failsafe（层已显示但主逻辑未推进） | 揭幕 + FAILED 标记 | revealing→done |
| 任意 | 未捕获异常 / unhandledrejection | 揭幕 + warn | revealing→done |

### 7.3 守卫规则（照抄插件的纪律）

1. **幂等**：`reveal()` 首行 `if (S.finished) return;`；
2. **代际号**：`start()` 时 `++gen`，所有 `await`/定时器回调后检查 `gen !== S.gen || S.finished`；
3. **定时器统一登记**，`reveal()` 时全部 clearTimeout；
4. **标记只写一次且只在用户已知时写**：`done/skip` 写；`daily/session/off/timeout/failsafe/error` 不写；**force 期间一律不写**；`username` 为空不写 day 键；
5. **滚动锁必须成对**：`start()` 加 `boot-lock`，`reveal()`/`hideLayer()` 移除，`try/finally` 兜底；
6. **DOM 一律判空**：层可能已被外部移除（跳转/热重载），任何 `$('bootXxx')` 后判空再操作。

### 7.4 可见性/后台标签页

- 页面加载时 `document.hidden === true`：**不播**（层保持隐藏），`me`/`overview` 正常走；`app.js` 的 `gate()` 里检查并记 `reason=hidden`。
- 播放中切到后台：不暂停（Chrome 会节流定时器，画面会“跳帧”，但时间线用 `performance.now()` 计算，不会错位）；
- 回到前台时若 `elapsed > 10000ms` → 直接 `reveal('timeout')`，避免回来还要再看半截。

---

## 8. 去重、持久化与开关

| 键 | 存储 | 值 | 写入者 |
|---|---|---|---|
| `hcc.boot.day.<username>` | localStorage | `YYYY-MM-DD` | `reveal()`（done/skip，且非 force、username 非空） |
| `hcc.boot.shown` | sessionStorage | `'1'` | `reveal()`（done/skip，且非 force） |
| `hcc.boot.mode` | localStorage | `daily/session/always/off` | 用户/管理员手动设置（**唯一真源**） |
| `hcc.boot.force` | sessionStorage | `'1'` | 内联脚本检测到 `?boot=1` 时写入；`reveal()` 播完即清除并去掉 URL 参数（一次性强制，避免本会话反复重播） |

- 时区：**本地日期**，不要 UTC；
- 跨标签页：不加速写锁，接受“两标签几乎同时打开各播一次”（`storage` 事件监听可作为 M3 优化）；
- 强制重播：`?boot=1`（托盘菜单“重播启动动画”就打开 `/?boot=1`）；`?boot=1` 优先于 `off`，且不写任何“已播”标记；
- 关闭入口：设置页「启用启动动画」开关（服务端 `data/boot.json`）；`?boot=1` 为一次性强制预览；**本期已做服务端配置**（`GET/POST /api/boot-config` + 首屏注入）。
- **不新增服务端配置/接口/数据表**（策略 B 除外，只加一个 `/` 路由的 cookie 存在性判断）。

---

## 9. 无障碍与降级

| 项 | 规格 |
|---|---|
| `prefers-reduced-motion` | 不做逐字/扫描/光晕/白闪；静态显示 600ms 后**直接揭幕**（不做淡出：现有全局 `transition-duration:.001ms!important` 会杀掉过渡，boot 块不要试图对抗它）；与原型一致 |
| 键盘 | 跳过按钮可聚焦；`Esc` 全局生效；不设置焦点陷阱 |
| 读屏 | `aria-live="polite"` 只放在中文主字上；进度用 `role="progressbar" aria-valuenow`（可选）；播放期间给 `.app-shell` 加 `aria-hidden="true"`，`reveal()` 时移除（生产 HTML 目前没有这个属性，需在 §10.1 一并加上） |
| 对比度 | `#eef5ff` on `#050a12` ≈ 17:1；品牌绿 on 深底 ≈ 8:1，均达 AA |
| 200% 缩放 | §4.4 |
| 旧内核 | 无 `mask-image`/`backdrop-filter` 时退化为纯色底（装饰层 `display:none`），文案与收尾不受影响 |
| 无 JS | `<noscript>` 隐藏启动层（§10.1 b）；JS 被拦/未加载时层保持隐藏，页面照常显示骨架屏 |

---

## 10. 集成改造清单（文件级）

> 只动 `server/static/` 三件套；策略 B 另在 `server/api.py` 加 2 行。

### 10.1 `server/static/index.html`

**a) `<head>` 内追加**（放在现有 `<link rel="stylesheet" …>` 之前，保证阻塞渲染前生效）：

```html
<style id="hccBootCritical">
  html.boot-lock{overflow:hidden!important}
  html.boot-lock body{background:#050a12!important}
  #bootLayer{position:fixed;inset:0;z-index:9999;background:#050a12;color:#eef5ff;overflow:hidden}
  #bootLayer.boot-hidden{visibility:hidden}
  #bootLayer.out{pointer-events:none}
  #bootLayer.gone{display:none}
</style>
```

**b) 不加静态滚动锁，层默认隐藏**

- `<html>` **不要**静态写 `class="boot-lock"`；锁定在 `boot.start()` 里加、`reveal()` 里移除（成对，且 `try/finally` 兜底）。
- 关键 CSS 里给启动层默认隐藏：`#bootLayer.boot-hidden{visibility:hidden}`。这样任何“不播/还没判定”的时刻都不会黑屏、不会锁滚动。
- 补 `<noscript>` 兜底（JS 禁用时彻底不展示启动层）：

```html
<noscript><style>#bootLayer{display:none!important}html.boot-lock{overflow:auto!important}</style></noscript>
```

**c) `<body>` 第一个节点**（在 `.ambient` 之前）插入完整静态结构 `#bootLayer`：

- 结构：网格/噪点/四角/品牌块/波形 SVG/主字/副题/元信息/状态行/跳过按钮/扫描线/光晕/近白闪/进度条；
- 结构与 class 见原型 `docs/demo/hcc-boot-demo.html`（抽取时按 §5.1 映射表改名）；容器 `<div id="bootLayer" class="boot-layer boot-hidden" aria-hidden="true">`；
- 同时给主界面容器 `.app-shell` 加 `aria-hidden="true"`（播放期间对读屏隐藏），`reveal()` 时移除；
- 首帧状态：容器隐藏；主字/副题/元信息为空；跳过按钮隐藏；进度 2%；品牌块 `HCC` 静态可见。

**DOM id / 初始状态契约（实现按此建，测试按此断言）**

| id | 用途 | 初始状态 | 写入方式 |
|---|---|---|---|
| `bootLayer` | 容器 | `boot-hidden`、`aria-hidden="true"` | class 切换 |
| `bootWavePath` | 波形 SVG path | `stroke-dashoffset = 全长` | JS 设 style |
| `bootZh` / `bootEn` | 中文主字 / 英文副题 | 空 | `textContent` |
| `bootMeta` | 元信息容器（`张三 · 工号 0087 · HCC · IT`） | 空、隐藏 | 三步分别写 `#bootName`/`#bootId`/`#bootRoles` |
| `bootLines` | 左下三行状态（`data-k=identity/role/assets`） | 全部隐藏 | class `boot-show` / `boot-on` |
| `bootSkip` | 跳过按钮 | 隐藏（开始播放才显示） | `hidden` 属性 |
| `bootProgress` | 进度条内层 | width 2% | style.width |
| `bootScan` / `bootGlow` / `bootFlash` | 扫描线 / 光晕 / 近白闪 | 隐藏/透明 | class `boot-go` / style.opacity |
| `bootCount` | 资产数字（在 meta 内） | `—` | `textContent`（rAF 例外） |

**d) `#bootLayer` 之后插入内联判定脚本（约 0.8KB，同步执行，不做计时、不删层）**：

```html
<script id="hccBootGate">
(function(){
  var force=false, mode='daily';
  try{
    force = /[?&]boot=1(?:&|$)/.test(location.search) ||
            sessionStorage.getItem('hcc.boot.force')==='1';
    if (force) { try{ sessionStorage.setItem('hcc.boot.force','1') }catch(e){} }
    mode = (localStorage.getItem('hcc.boot.mode')||'').trim() || 'daily';
    if (['daily','session','always','off'].indexOf(mode)<0) mode='daily';
  }catch(e){}
  var play = force || mode==='always' || mode==='daily' ||
             (mode==='session' && sessionStorage.getItem('hcc.boot.shown')!=='1');
  window.__HCC_BOOT_MODE__ = mode;
  window.__HCC_BOOT_FORCE__ = force;          // force 期间不写“已播”标记
  window.__HCC_BOOT_SKIP__ = !play;
  if(!play){
    var el=document.getElementById('bootLayer');
    if(el && el.parentNode) el.parentNode.removeChild(el);   // 确定不播：直接摘掉隐藏节点
  }
})()
</script>
```

> 说明：
> - 内联脚本只做**不依赖身份**的判定与标记；`daily` 的具体日期判断在 `me` 200 之后（`app.js`），因为只有那时才知道 `username`。
> - 层默认隐藏 ⇒ 即使 `daily` 最终命中、或 `me` 很慢、或 `app.js` 没跑起来，用户看到的都是正常骨架屏，**不会黑屏**。
> - 9s/10s 兜底不在这里：见 §10.3 的 `boot.start()`（显示层的同时挂 9s failsafe + 10s 硬上限）。

**e) 版本串**：`/static/styles.css?v=` 与 `/static/app.js?v=` 同步升级（版本一致性见 §12.4）。

### 10.2 `server/static/styles.css`

- 追加一个区块，注释头 `/* ===== Boot startup animation (login-gated) ===== */`；
- 使用 `#bootLayer` + `.boot-*` 命名空间，不修改既有选择器；
- 必含：§5.1 全部规则、§4.4 媒体查询、`@media (prefers-reduced-motion: reduce)` 内的 boot 分支；
- 体积预算：**≤ 22KB**（未压缩）。

### 10.3 `server/static/app.js`

**位置**：`HCCBoot` 模块必须定义在 `init()` **之前**（`app.js` 最后一行就是 `init();`，追加到文件末尾会触发 TDZ：`Cannot access 'HCCBoot' before initialization`）。建议放在 `init()` 定义上方（约 `app.js:1294` 之前），用 IIFE + `window.HCCBoot = HCCBoot` 暴露。

**接入点（connect 需要拆成两段）**：

| 位置 | 现状 | 改动 |
|---|---|---|
| `init()`（`app.js:1294`；`init()` 调用 `:1312`） | `setupEvents → loadVersion → connect → 30s setInterval` | 开头 `if (window.HCCBoot) HCCBoot.gate();`（只判定/绑定，**不记 t0、不挂 cap**） |
| `connect()` 第一段（`app.js:132`，`me` 请求） | `me` 与 `overview` 同一个 try | `me` 成功后**立刻** `HCCBoot.start(me)`（写身份、显示层、t0、9s failsafe + 10s 上限）；再做 `daily` 判定 |
| `loadOverview()`（`app.js:176`） | 在 connect 内 | 成功 → `HCCBoot.data(state.overview)`；失败 → `HCCBoot.dataFailed()`（**不 abort 动画**，显示“资产索引暂不可用”后正常收尾） |
| `connect()` catch（`app.js:141-144`） | 设置离线 | `HCCBoot.abort(reason)`：`me` 失败时隐藏层/解锁；`overview` 失败不走到这里（上面已单独处理） |
| 新增 | — | `HCCBoot.skip()`、`HCCBoot.reveal(reason)` |

**注意**：
- `api()` 401 时会 `window.location.replace`（`app.js:93-96`），页面即将卸载，动画层不需要额外清理，但 `reveal()` 仍要幂等。
- `loadOverview()` 也会被 30s 刷新调用：`HCCBoot.data()` 首行必须 `if (S.finished || S.dataReady) return;`，并对 `#bootCount`/`#bootScan` 判空。
- 跳过可能发生在 `me` 200 之前（用户点黑幕/按 Esc）：此时只记 `pendingSkip=true` 并快速隐藏；等 `start(me)` 时若 `pendingSkip` 则直接写标记并跳过播放，避免写出 `hcc.boot.day.null`。

### 10.4 策略 B 的额外改动（仅 M2 可选；不做则整节跳过）

`server/api.py` 的 `/` 路由（`api.py:721-723`）改为：

```python
@app.get("/", response_class=HTMLResponse)
def index(request: Request):
    html = (web_dir / "index.html").read_text(encoding="utf-8")
    if request.cookies.get("hcc_portal_token"):
        html = html.replace("<html", '<html data-boot-hint="session"', 1)
    return HTMLResponse(html)
```

- 只判断 cookie 存在性，**不校验**（校验仍由 `me` 完成）；
- 提示挂在 `<html>` 的 `data-boot-hint` 上（不是 `#bootLayer`）；内联脚本只读取它并置 `window.__HCC_BOOT_PREVIEW__ = true`，**不在这里显示层**；
- `app.js` 的 `gate()` 看到 `__HCC_BOOT_PREVIEW__` 时立即执行 `previewStart()`：显示层 + 锁滚动 + 起幕 1–2 + 挂 **5s 分流超时**；`me` 回来后：
  - 200 → 走正常 `start(me)`（幕 3 接着播）；
  - 401 → `hideLayer('unauth')`（页面随即跳门户）；
  - 403 → `hideLayer('forbidden')`（走权限层）；
  - 5xx/超时 → `reveal('unauth-error')`（“服务连接中断”≤1.2s）。
- 不改任何接口契约、不加表；M2 之前该分支不存在，内联脚本读到 hint 也不会显示层。

### 10.5 不改的东西

`server/api.py` 的接口/数据表、`portal_auth.py`、托盘端（托盘动画是独立方案，见改造方案 §5）、`?v=` 之外的任何查询参数、现有 DOM id。

---

## 11. 实现伪代码（骨架，直接可转 JS）

> 说明：这是骨架而非完整实现——`timeline()`、`countUp()`、`scan()`、`showText()`、`writeIdentity()`、`bindSkip()`、`today()`、`dayKey()` 需要按本文章节补全；所有 DOM 操作前判空。

```js
// 必须定义在 init() 之前；调用点用 window.HCCBoot && 守卫，便于回滚
window.HCCBoot = (function () {
  var FAILSAFE = 9000, MAX = 10000;
  var S = { gen:0, state:'idle', finished:false, t0:0, user:'', force:false,
            mode:'daily', dataReady:false, pendingSkip:false,
            timers:[], capId:0, failId:0 };

  function $(id){ return document.getElementById(id); }

  function gate(){                      // init() 开头：只判定/绑定，不显示、不记 t0
    if (window.__HCC_BOOT_SKIP__) { S.state='done'; return; }
    S.mode = window.__HCC_BOOT_MODE__ || 'daily';
    S.force = !!window.__HCC_BOOT_FORCE__;
    bindSkip();
  }

  function start(me){                   // me 200 后调用；这才是 t0
    if (S.state !== 'idle') return;
    S.user = me.username || '';
    if (S.pendingSkip) { if (!S.force) writeMarks(); return hideLayer('skip'); }
    if (S.mode==='daily' && !S.force && dayKey(S.user)===today()) return hideLayer('daily');
    S.state='playing'; S.t0=performance.now(); S.gen++;
    layer = $('bootLayer');
    layer.classList.remove('boot-hidden');
    layer.setAttribute('aria-hidden','false');
    document.documentElement.classList.add('boot-lock');
    writeIdentity(me);
    S.failId = setTimeout(function(){ if(S.state==='playing') reveal('failsafe'); }, FAILSAFE);
    S.capId  = setTimeout(function(){ if(S.state==='playing') reveal('timeout');  }, MAX);
    timeline(S.gen);                    // 1.0 lit / 1.2 wave / 2.2 identity / 2.9 meta / 3.5 role / 4.2 scene4
  }

  function data(overview){              // loadOverview 成功（30s 刷新会重复调用）
    if (S.state!=='playing' || S.dataReady) return;
    S.dataReady = true;
    countUp(overview && overview.total);
    scan();
    scene4Ready();                      // 幕5 起点 = max(now+1.6s, 6.4s)
  }

  function dataFailed(){                // overview 失败：不 abort 动画
    if (S.state!=='playing') return;
    S.dataReady = true;
    showText('资产索引暂不可用','ASSET INDEX UNAVAILABLE');
    scene4Ready();
  }

  function skip(){
    if (S.finished) return;
    if (S.state==='idle') { S.pendingSkip = true; return; }  // me 还没回来：先记，start 时处理
    reveal('skip');
  }

  function reveal(reason){
    if (S.finished) return;
    S.finished = true; S.state='done';
    clearTimeout(S.capId); clearTimeout(S.failId);
    S.timers.forEach(clearTimeout); S.timers = [];
    window.__HCC_BOOT__ = { reason:reason, elapsed:performance.now()-S.t0, user:S.user };
    if (!S.force && (reason==='done' || reason==='skip')) writeMarks();
    hideLayer(reason);
    try { window.dispatchEvent(new CustomEvent('hcc-boot:done')); } catch(e){}
  }

  function hideLayer(reason){
    document.documentElement.classList.remove('boot-lock');
    if (!layer) return;
    layer.classList.add('out');                 // pointer-events:none
    setTimeout(function(){ layer.classList.add('gone'); }, 820);
  }

  function writeMarks(){ try {
    localStorage.setItem('hcc.boot.day.' + S.user, today());
    sessionStorage.setItem('hcc.boot.shown', '1');
  } catch(e){} }

  return { gate:gate, start:start, data:data, dataFailed:dataFailed,
           skip:skip, reveal:reveal };
})();
```

---

## 12. 测试与验收

### 12.1 新增静态断言（`tests/test_36_boot.py`，与现有测试风格一致）

- [ ] `index.html` 含 `id="bootLayer"`、`class="...boot-hidden"`、`id="hccBootCritical"`、`id="hccBootGate"`；
- [ ] **反断言**：`<html` 标签上不含 `boot-lock`（锁定只能由 JS 加）；
- [ ] `#bootLayer` 出现在 `.app-shell` 之前（源码顺序断言）；
- [ ] `styles.css` 的 boot 段落（按注释头 `/* ===== Boot startup animation` 切片）内包含：`#bootLayer.boot-hidden`、`#bootLayer.out`、`@media (prefers-reduced-motion` 分支；
- [ ] `app.js` 中 `HCCBoot` 的定义位置下标 **小于** `function init(` 的下标（TDZ 防护断言）；
- [ ] `app.js` 含 `MAX = 10000`、`hcc.boot.day.`、`__HCC_BOOT_SKIP__`；`?boot=1` 判定在 `index.html` 的内联脚本里（断言 index.html）；
- [ ] boot 切片内不含 `src=`/`href=`/`<img`；允许噪点 data-URI 里的 `xmlns='http://www.w3.org/2000/svg'`（不按 `http://` 全量断言）；
- [ ] boot 切片体积：CSS 段 ≤ 22KB、JS 段 ≤ 8KB（按注释标记切片计字节，不用“整文件 ≤40KB”这种含糊断言）；
- [ ] 版本串一致（清单见 §12.4，**以 `grep 3\.5\.0 tests/` 的结果为准**，不要硬编码“6 处/3 个测试”）。

### 12.2 手工验收矩阵

| 场景 | 步骤 | 期望 |
|---|---|---|
| 首访 | 清 cookie 打开 `/` | 不播，直接跳门户 |
| 登录后 | 门户登录跳回 | 播完整 5 幕，~8.4s，结束进主界面 |
| 刷新 | F5 | 不播（session） |
| 新标签页 | 同浏览器新开 `/` | 当天不播（daily） |
| 隔天 | 改系统日期/清 localStorage 日期键 | 播 |
| 跳过 | 播中点跳过 / Esc / 点层 | 立即揭幕，且当天不再播 |
| 强刷 | `/?boot=1` | 强制播（即使 `mode=off`），且不写“已播”标记 |
| 慢后端 | 打桩 `/api/overview` 延迟 3s/8s | 幕 4 等待 → 就绪后收尾；8s 时 10s 内强制揭幕 |
| 慢门户 | 打桩 `/api/auth/me` 延迟 3s/8s | 策略 A：这段时间**无动画**（骨架屏），`me` 返回后才开始；不黑屏 |
| 门户不可达 | 打桩 503 | 策略 A：不播；策略 B：“服务连接中断”收尾；主界面显示离线 |
| 403 | 用无权角色 | 显示 `#permissionLayer`，不播 |
| reduced-motion | 系统开启 | 静态文案 600ms → 立即揭幕（无淡出） |
| 多标签 | 同时开两个 | 各播一次（接受）或一个播（可选 storage 事件） |
| 分辨率 | 1920/1366/1024 + 100/125/150% DPI | 不溢出、不遮挡、字号可读 |
| 200% 缩放 | 浏览器缩放 | 无横向滚动，主字 ≤2 行 |

### 12.3 性能/体积验收

- 新增总字节：CSS ≤22KB + JS ≤8KB（未压缩），HTML 结构 ≤6KB；
- 无新增网络请求（全部内联进现有三个文件；音频默认不加载）；
- 首屏关键 CSS ≤1.5KB，解析期不引发额外布局；
- 1366×768 集显 60fps（可用 Chrome DevTools Performance 抽帧）。

### 12.4 回归清单

- [ ] 版本一致性：当前快照为 **3.6.0**，升版时需同步 `APP_VERSION`（`api.py:34`）、`agent.VERSION`、`admin.VERSION`、`profile_store.DEFAULTS["托盘版本"]`、`main.py --version`、`index.html` 两处 `?v=`；断言分布在 `tests/test_33_ui.py:184-204`、`tests/test_34_report.py:484-485`、`tests/test_31_features.py:1018-1019`、`tests/test_32_updater.py:705-708`、`tests/test_32_manifest.py:26`、`tests/test_35_departments.py:633-634`、`tests/test_api.py:44`、`tests/test_36_*`（以实际为准，新增版本断言前先 `grep 3\.6\.0 tests/`）；
- [ ] 主界面滚动、`#permissionLayer`、弹窗（z-index）、侧栏、报表页不受影响；
- [ ] `?v=` 改版本后强刷有更新、代理不喂旧缓存；
- [ ] `#bootLayer` 移除后 `documentElement.classList` 与 `body` 样式恢复干净（无残留 `overflow:hidden`）；
- [ ] UI 截图基线：`build/screenshots/after/web-boot-*.png`（播放中 + 揭幕后）。

---

## 13. 埋点与可观测

- `window.__HCC_BOOT__ = { reason, elapsed, user }`（`reason` 来自 `reveal()`：`done|skip|daily|timeout|failsafe|error`；`off|session|hidden|unauth|forbidden` 由 `hideLayer()` 记录，不经过 `reveal()`）；
- `window.__HCC_BOOT_SKIP__` / `__HCC_BOOT_MODE__` / `__HCC_BOOT_FORCE__` / `__HCC_BOOT_PREVIEW__` 四个标记，供排查“为什么没播”；
- 控制台只在异常时 `console.warn('[hcc-boot] …')`，正常路径静默；
- 后续若接入日志，可在 `reveal()` 里发一条无个人信息的 `boot` 事件（M3）。

---

## 14. 发布、灰度与回滚

| 项 | 方案 |
|---|---|
| 灰度 | 先给管理员设 `localStorage['hcc.boot.mode']='always'` 自测 1–2 天 → 改回 `daily` 全员；出问题改 localStorage 即可关（`off`），不用发版 |
| 回滚 | 四处一起回：① `index.html` 的 boot 结构 + 内联脚本；② `styles.css` 的 boot 段落；③ `app.js` 的 `HCCBoot` 模块；④ `init()/connect()/loadOverview()` 里的调用点（调用点用 `window.HCCBoot &&` 守卫，可先单独删模块）。无数据/接口影响 |
| 缓存 | 版本串升一次；回滚也升（避免浏览器用旧 `?v=` 缓存） |
| 影响面 | 仅登录后首屏；未登录/403/门户故障路径与现状一致（策略 B 除外） |

---

## 15. 里程碑与工作量

| 阶段 | 交付 | 工作量 | 依赖 |
|---|---|---|---|
| M1 | 轻量版：3 幕 / 2.5s + 判定 + 跳过 + 10s 兜底 + 静态断言 + 截图 | 0.5–1 天 | 无 |
| M2 | 五幕完整版 + 数据驱动收尾 + reduced-motion + 验收矩阵 | 1–1.5 天 | M1 上线观察 |
| M3 | 策略 B（会话预演）/ 托盘“重播”菜单 / 埋点 | 0.5–1 天 | 门户慢的实测数据 |
| 托盘 | Tk splash（独立方案，见改造方案 §5） | 1.5–2 天 | 与 M2 并行 |

---

## 附录 A：参数总表

| 参数 | 值 | 说明 |
|---|---|---|
| `TOTAL` | 8.4s（设计值） | 含 780ms 揭幕过渡；数据晚到则顺延 |
| `MIN_MS` | 2200ms | **仅用于跳过/异常时的快速收尾**，不参与正常路径 |
| `MAX_MS` | 10000ms | 硬上限（t0 起算） |
| 幕时长 | 1.0 / 1.2 / 2.0 / 2.2 / ~2.0s | 幕 1–5 |
| 数字滚动 | 900ms | easeOutCubic |
| 扫描线 | 2.2s | 只一次 |
| 光晕 | 1250ms | cubic-bezier(.22,.68,.2,1) |
| 白闪 | 70ms 上 + 90ms 保持 + 340ms 下 | 峰值 .55，色 `#eaf6ff` |
| 揭幕 | 780ms | scale 1.035 + blur 5px |
| 进度 | 5→16→30→40→52→64→84→96→100% | 每幕推进 |

## 附录 B：与 dsh-startup-screen 的对照

| 维度 | 插件做法 | HCC 决定 |
|---|---|---|
| 叙事 | 六步虚构授权 | 5 幕真实阶段（连接/身份/角色/资产/欢迎） |
| 时长 | 17.7s + 两次确认 | 8.4s + 可跳过，数据就绪收尾 |
| 底板 | 暖白档案 | 深海军蓝 + 品牌绿（与主界面一致） |
| 素材 | 第三方真人录音/音效 | 全部自建，默认静音 |
| 注入 | DSH `tapIndex` + 路由 | 直接写进 `index.html` 静态结构 |
| 兜底 | 9s/15s/60s 三档 | 内联判定不删层（层默认隐藏）+ 9s failsafe + 10s 硬上限 + try/catch |
| 去重 | session/daily/always | 同模式 + 按 username 的 daily 键（本地日期） |
| 桌面沉浸 | 探针劫持 `setTitleBarOverlay` | 不适用（浏览器无标题栏控制权） |
| 设置页 | 38 项 | 做「设置 → 启动动画」：启用 / 显示模式 / 动画样式（完整·轻量）/ 允许跳过 / 立即预览；服务端保存（404 时降级本浏览器） |

## 附录 C：明确不做

1. 不做暖白主题、不做视频/GIF、不做真人录音/插件素材；
2. 不做“必须点两次确认”的交互；跳过永远可用；
3. 不改服务端接口/数据表（策略 B 只加 1 个 cookie 存在性判断）；
4. 不做 Electron/WebView2 壳；
5. 不把动画做成登录必经步骤——判定失败/超时一律直接进主界面；
6. 本次不含托盘动画（见改造方案 §5）。

---

## 16. 评审修订记录（v1 → v2）

| 评审项 | 结论 | 落在本文 |
|---|---|---|
| 静态黑幕与“只在 me 200 后播”冲突 | **层改为默认 `visibility:hidden`**，不静态锁滚动；任何不播/未判定时刻都显示正常骨架屏 | §2.1、§2.3、§10.1 a/b |
| t0 / 10s 上限起点冲突 | `gate()` 只判定；**t0 与 cap 都在 `start(me)`**，从 me 200 起算 | §7.2、§10.3、§11 |
| MIN_MS 提前揭幕跳过幕 5 | 删除该逻辑；固定前 3 幕 + 幕 4 等数据 + 幕 5 收尾；`MIN_MS` 仅用于跳过/异常 | §3、§7.2、附录 A |
| `?boot=1` 与 `off` 优先级 | force 优先，且 force 期间不写“已播”标记 | §2.1、§8、§10.1 d、§11 |
| class 命名与原型不一致 | 补“原型 class → 生产 class”映射表 + 触发类（`.boot-show/.boot-on/.boot-go/.out`） | §5.1 |
| 令牌/字体变量不存在 | 改用 `styles.css:7-43` 真实令牌（`--text/--muted/--line/--blue/--green`）与真实字体栈 | §4.1、§4.2 |
| `HCCBoot` 追加到文件末尾会 TDZ | 明确“定义在 `init()` 之前”，调用点加 `window.HCCBoot &&` 守卫 | §10.3、§12.1 |
| 内联兜底会永久锁黑屏 | 内联脚本不删层、不锁滚动；failsafe 移到 `start()`（9s）+ 10s 硬上限 + 全局 error/rejection 兜底 | §10.1 d、§10.3、§7.2 |
| 行号失真 | 已按 3.5.0 快照修正（`init` 1294、`/` 721-723、`connect` 132、`api` 401 93-96） | §0、§10.3、§10.4 |
| connect 单 try 无法区分 me/overview 失败 | **拆两段**：me 成功即 `start(me)`；`loadOverview` 独立 try/catch 走 `data/dataFailed` | §10.3、§11 |
| onData 被 30s 刷新重复触发 | `data()` 首行 `state!=='playing' || dataReady` 直接 return，DOM 判空 | §10.3、§11 |
| 跳过发生在 me 之前会写出 `day.null` | `skip()` 在 `idle` 时只记 `pendingSkip`；`start(me)` 再定 | §7.2、§11 |
| 缺 DOM id / 初始状态契约 | 补 id 表（含初始 class 与写入方式） | §10.1 c |
| 生产页没有 `.app-shell` aria-hidden | 要求静态加、`reveal()` 移除 | §9、§10.1 c |
| `force` 键没有写入者 | 内联脚本写入，`reveal()` 不清除（会话级） | §8、§10.1 d |
| 模式来源三套不一致 | **唯一真源 `localStorage['hcc.boot.mode']`**，删除“常量改 off”的措辞 | §2.1、§8、§14 |
| 策略 B 的 hint 位置/读取缺失 | hint 挂 `<html data-boot-hint>`；`gate()` 读 `__HCC_BOOT_PREVIEW__` 后 `previewStart()`，并给 5s 分流超时 | §10.4 |
| 10s 只覆盖一次门户请求 | 明确：10s 是**动画上限**，主界面可能继续骨架（me/overview/records 各自 10s） | §1、附录 A |
| reduced-motion 与全局 1ms 规则冲突 | 文案改为“静态 600ms 后立即揭幕”，不依赖过渡 | §9、§12.2 |
| 慢门户验收用例与策略 A 不符 | 拆成“慢 overview”与“慢 me”两个用例，期望分别写清 | §12.2 |
| 版本串/测试同步写漏 | 改为“以 `grep 3\.5\.0 tests/` 为准”并列出全部版本源 | §12.4 |
| 新增断言本身冲突/空转 | 改为按 boot 注释切片断言；`?boot=1` 断言在 index.html；放行 `xmlns`；体积按切片字节 | §12.1 |
| 回滚“三处独立”不成立 | 改为四处一起回，调用点用 `window.HCCBoot &&` 可先删模块 | §14 |
| hidden 分支自相矛盾 | 统一为“hidden 不播、层隐藏”；播放中按 `performance.now()` 判断回前台超限 | §2.2、§7.4 |
| 移动端偏移照搬演示控制条 | 删除“避开控制条”，按生产安全区给值 | §4.4 |
| 文档/原型时序与进度不一致 | 统一：lit=1.0s、wave=1.2s、进度删 22 加 40、总时长 8.4s | §3、附录 A |
| 伪代码不可直接转 JS | 标注为骨架并补齐 `gate/start/data/dataFailed/skip/reveal` 与状态守卫 | §11 |

---

## 17. 实现落地（v2 → 3.6.0 代码）

> 本章记录实际实现与 v2 设计的差异，避免文档/代码两套口径。

### 17.1 服务端（boot-backend）
- 新增 `server/boot_config.py`：`DEFAULTS={enabled:True,mode:"daily",style:"full",allowSkip:True}`、`normalize`、`load/save`（tmp+`os.replace` 原子写）、`BootStore`（`data_dir/boot.json`，按 mtime 缓存）。配置**在服务端**（设计早期是 localStorage，本次改为系统级配置）。
- 设置页新增「动画样式」：完整 `full`（五幕 8.4s）/ 轻量 `light`（三幕约 2.5s，`timelineLight()` 实现：品牌 → 身份 → 数据就绪）；保存后 `GET /` 注入的 `style` 由 `HCCBoot` 读取。
- `server/api.py`：`GET/POST /api/boot-config`（均先 `portal.user`）；`GET /` 在 `</head>` 前注入 `window.__HCC_BOOT_CFG__=<safe json>` 并加 `Cache-Control: no-store`；幂等判定用 `BOOT_CFG_INJECT_RE`（只认真正的赋值片段，避免把前端 gate 的普通引用误判为已注入）。注入值：`{"enabled","mode","style","allowSkip"}`。
- **服务端未更新（接口 404）时的降级**：设置页读写失败返回 404 时，前端把配置写入 `localStorage['hcc.boot.cfg']` 并提示“仅本浏览器生效”；首屏 gate 在 `window.__HCC_BOOT_CFG__` 缺失时读取同一份本地缓存，因此静态资源热更新（服务端镜像未重建）也能预览/生效。重建镜像后自动恢复服务端配置。
- 版本号升到 **3.6.0**（托盘必须升版本，否则 3.5.0 客户端 `is_newer` 为假、永远收不到新包）；静态资源版本串改为 `?v=3.6.0-boot`（保留 `?v=3.6.0` 子串，既有测试断言不受影响）。

### 17.2 系统页面（boot-front）
- `index.html`：`#hccBootCritical` 关键样式；`#bootLayer.boot-hidden` 完整静态结构；`#hccBootGate` 内联判定（读注入配置 + `?boot=1` + `sessionStorage['hcc.boot.shown']`）；`<noscript>`；`.app-shell aria-hidden`；导航新增「设置」+ `#view-settings`；两处 `?v=3.6.0-boot`。
- `styles.css`：boot 段（`#bootLayer` 作用域 + `.boot-*` + `boot-lit/show/on/go/out` 触发类、900/640 断点、prefers-reduced-motion 静态分支）+ 设置页 `.settings-*`。
- `app.js`：`window.HCCBoot` IIFE 定义在 `init()` 之前；`connect()` 拆两段（me 成功即 `start(me)`，`loadOverview` 独立 try/catch → `data/dataFailed`）；`loadOverview()` 末尾 `HCCBoot.data`；`switchView('settings')` 加载配置；`init()` 首行 `gate()`。
- **与 v2 的差异（已接受）**：
  1. `?boot=1` 是**一次性强制**：gate 写入 `sessionStorage['hcc.boot.force']`，`reveal()` 后清除并 `history.replaceState` 去掉 URL 参数（否则本会话每次刷新都会重播）。
  2. 幕 1 的 `.boot-lit`/波形在 **1.0s** 触发（原型时序），v2 写 1.2s 属笔误，以代码为准。
  3. `reduced-motion` 也写“已播”标记（用户已看到静态首屏，避免每次重复）。
  4. 策略 B（会话预演 / `data-boot-hint`）**未实现**，留待 M2；服务端不注入 hint。
  5. JS 实际约 20–25KB（IIFE + 设置页），超过 v2 §12.3 的 8KB 指导值；不做压缩，接受。
  6. `hcc.boot.mode` localStorage 覆盖/常量不复存在：模式唯一真源是服务端 `data/boot.json`。

### 17.3 管理端托盘（boot-tray）
- 新增 `collector/tray_splash.py`（605 行）：纯 tkinter + 标准库；模块导入不建窗；`normalize_mode/today_str/should_play`；`SplashController`（daemon 线程、520×320 无边框、`-topmost` 不抢焦点、`-alpha` 淡入淡出、`-transparentcolor` 圆角降级、3.2s 时间线、Esc/点击跳过、5s failsafe、`on_done` 只一次）；`start_splash/stop`。
- `admin_tray.py`：`defaults()` 增加 `splash_mode/splash_last_day/splash_first_done`；`load_config` 归一化；`on_ready` 在图标就绪后、`needs_config()` 为假时 `_start_splash()`（持 `gui_lock` 与连接设置窗串行）；托盘菜单「启动动画：每天/总是/仅首次/关闭」循环；`--check`/单实例路径不播。
- **未做**：托盘音效（`sound` 仅占位，M3）、第三行动态资产数字（固定“资产中心已就绪”）、`first` 不进入菜单循环（保留在 `should_play` 中）。

### 17.4 验证状态（重要）
- 本次实现**未经执行验证**：本机 `pwsh` 为 `0xC0000142`（STATUS_DLL_INIT_FAILED），无法运行 `pytest`、无法启动浏览器/托盘 GUI。
- 交付后必须在可用环境执行：
  `pytest tests/test_36_boot_web.py tests/test_36_boot_api.py tests/test_36_tray_splash.py`
  + 全量回归；手工按 §12.2 验收（登录后播放、跳过、`?boot=1`、慢 `overview`、403、reduced-motion、1366/1920、托盘三档模式与 `--check`）。
- 托盘改动需要 `build_release.ps1` 重新打包 `HCCAdminTray.zip` 才能下发。

---

*本文为设计规格，未修改任何代码。实现时以本文 + 原型 `docs/demo/hcc-boot-demo.html` 为准；文案、时序、令牌如需调整，先改本文再改代码，保持单一真源。*
