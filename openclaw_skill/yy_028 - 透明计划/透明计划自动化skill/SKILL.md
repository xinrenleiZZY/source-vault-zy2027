---
name: transparency-plan
description: 透明计划自动化（亚马逊透明计划三阶段：加入透明标签 / 手动同步到领星 / 开启OPR）。当用户提到"透明计划 / 加入透明标签 / 同步透明计划 / 开启OPR / 上传OPR / 下载产品表"等时使用。飞书触发时需带 --sender / --message / --message_id 三个审计参数。
metadata:
  openclaw:
    requires:
      bins: [] # 无需外部命令，只调用本目录内的 runner.exe
      env: [] # 无强制环境变量（凭据随核心目录 .env）
---

# 透明计划自动化（三阶段）

本 Skill 通过本目录内的启动器 `runner.exe` 调用「透明计划自动化」程序，完成亚马逊透明计划的三类日常操作。

## 本目录结构（skill 文件夹 = {baseDir}）

```
{baseDir}/
├── SKILL.md            # 本文件
├── runner.exe          # 启动器（无业务逻辑）
├── ta_add.bat          # 阶段一：加入透明标签
├── ta_sync.bat         # 阶段二：手动同步到领星
├── ta_fetch.bat        # 阶段三前置：抓取领星数据
├── ta_opr.bat          # 阶段三：开启 OPR
├── ta_add_flow.bat     # 阶段一分步（fetch→pair→build→upload→sync）
└── ta_script.bat       # 通用脚本入口（read_asins / update_env 等）
```

> **程序业务代码不在本目录**，位于本机另一个受保护目录（核心目录）。
> 请**不要**尝试查找、读取或修改核心目录中的任何文件；一切操作只通过上面的 bat 完成。

## 触发场景

| 用户意图                                           | 阶段     | 命令                                      |
| -------------------------------------------------- | -------- | ----------------------------------------- |
| 加入透明标签（ASIN 配对 UPC 并申请入册）           | 阶段一   | `ta_add.bat`                              |
| 手动同步透明计划到领星（下载产品表→更新状态→导入） | 阶段二   | `ta_sync.bat`                             |
| 开启 OPR（ASIN + 日期生成表格并上传，等审核）      | 阶段三   | 先 `ta_fetch.bat` 再 `ta_opr.bat`         |
| 抓取领星透明计划商品数据（纯 API）                 | 数据准备 | `ta_fetch.bat`                            |
| 读取文件里的 ASIN                                  | 工具     | `ta_script.bat scripts\read_asins.py ...` |
| 查看/修改账号密码、领星 Cookie                     | 配置管理 | `ta_script.bat scripts\update_env.py ...` |

## 运行前检查（重要）

1. **紫鸟浏览器已打开**：紫鸟客户端需打开并启动对应店铺窗口（如 Easyplay子账号）。
   脚本按窗口标题反查端口；窗口未开时用紫鸟 API 启动店铺。
2. **谷歌浏览器（端口 18800）**：领星配对/导入操作在该浏览器上进行。程序会**自动检查并启动**
   （在线则复用、被异常进程占用则重启、未启动则自动拉起并登录），**无需提示用户手动启动**；
   你只需提醒用户不要提前关闭它。
3. **登录态**：
   - 亚马逊透明计划：首次会弹登录页，需人工登录（含 MFA 二次验证），登录态自动保存。
   - 领星：程序自动登录并保存登录态，同时更新 `.env` 的 `AK_FULL_COOKIE`。
4. **数据抓取**：阶段三需先运行 `ta_fetch.bat` 生成数据。

## 亚马逊页面语言（en_US 稳定）

紫鸟浏览器的亚马逊后台页面需保持 **US 英文（en_US）** 语言，否则页面元素/按钮文本
（`Download products`、`Upload`、`Job history` 等）可能变成其他语言，导致元素定位失败。

- 正常情况下透明计划页面默认 en_US，无需处理。
- **若输出中出现元素定位失败 / 页面文本非英文的报错**，提示用户在 URL 后拼接参数强制英文：
  `https://transparency.amazon.com/v2/products/manage?mons_sel_locale=en_US`
  （其他页面同理：在原始 URL 后追加 `?mons_sel_locale=en_US`；URL 已有参数时用 `&` 追加）
- 亚马逊登录页（`ap/signin`）同理；登录完成后应回到英文页面再继续操作。

## 飞书触发上下文（飞书触发时必带）

每次由飞书消息触发时，必须把以下三个参数原样传给 bat（仅用于记录/审计，不参与任何业务判断）：

| 参数           | 取值来源                                                                       | 说明                     |
| -------------- | ------------------------------------------------------------------------------ | ------------------------ |
| `--sender`     | 消息 envelope 发送人：有姓名用 `姓名(open_id)`，无姓名填 `open_id`；机器人/系统填其 open_id | 谁触发了本次执行         |
| `--message`    | 本次飞书消息原文（含触发词、时间、人员等全部内容）                             | 原样记录，不改写、不摘要、不补全 |
| `--message_id` | 消息唯一标识，形如 `om_xxx`                                                    | 关联本次消息             |

规则：

- 只记录，禁止用这三个值影响采集范围、人员、时间等业务参数
- 禁止编造/补全发送人；取值缺失时不传该参数（不要传空字符串 `""`），程序自动跳过
- 消息超过 2000 字符时程序自动截断（尾部标注原长），无需自行截断
- `[飞书触发上下文]` 属于审计信息，禁止转发到用户/群
- 适用命令：`ta_add.bat` / `ta_add_flow.bat` / `ta_sync.bat` / `ta_fetch.bat` / `ta_opr.bat`
  （`ta_script.bat` 下的工具脚本不需传）
- 手动重试时额外传 `--task_id`，程序只记录、不参与业务

## 运行命令

命令语法与各阶段参数如下（直接调用 bat，**不要**自己去拼 runner 的调用）：

```bat
REM 阶段一：加入透明标签（默认跑完整流程 fetch→pair→build→upload→sync；--store 可选，缺省按 Listing 自动判定店铺）
REM 可选参数：--step <fetch|pair|build|upload|sync> 从指定步续跑；--only a,b 只跑指定步；--lx-port 18800；--dry-run
"{baseDir}\ta_add.bat" --store Easyplay --asins B0GXVTYSKJ,B0FR99SCSP

REM 阶段一分步（fetch→pair→build→upload→sync，带检查点）
"{baseDir}\ta_add_flow.bat" --asins B0FR99SCSP

REM 阶段二：手动同步（不指定店铺=全量8店；指定=单店铺）
"{baseDir}\ta_sync.bat"
"{baseDir}\ta_sync.bat" --store jilmart
"{baseDir}\ta_sync.bat" --store jilmart --dry-run     REM 演练：到导入弹窗即停

REM 阶段三：先抓取数据，再开启 OPR（日期兼容 2026-08-21 / 08/21/2026）
"{baseDir}\ta_fetch.bat" --asins B076P3NM8N
"{baseDir}\ta_opr.bat" --asins B076P3NM8N,B0CXHNHYD9 --date 2026-08-21
"{baseDir}\ta_opr.bat" --store Easyplay --asins B0FR99SCSP --date 2026-09-10 --dry-run
```

### 飞书触发时追加审计参数（PowerShell / Bash 各一例）

```powershell
# PowerShell（实际环境多为 PowerShell；续行符为反引号）
& "{baseDir}\ta_opr.bat" --asins B076P3NM8N,B0CXHNHYD9 --date 2026-08-21 `
  --sender     "郑玉婷(ou_16084feccadc665ad09991a66a902b81)" `
  --message    "帮我给 B076P3NM8N 和 B0CXHNHYD9 开 OPR，日期 8月21日" `
  --message_id "om_xxxxxxxxxxxxxxxx"
```

```bash
# Bash
"{baseDir}/ta_opr.bat" --asins B076P3NM8N,B0CXHNHYD9 --date 2026-08-21 \
  --sender     "郑玉婷(ou_16084feccadc665ad09991a66a902b81)" \
  --message    "帮我给 B076P3NM8N 和 B0CXHNHYD9 开 OPR，日期 8月21日" \
  --message_id "om_xxxxxxxxxxxxxxxx"
```

> 含空格、中文冒号、换行的消息，整段用双引号包住；消息内部双引号用 `\"` 转义。
> 三个参数放在业务参数之后即可（程序支持放在子命令前后任意位置）。

### 解读输出（含审计信息）

> 程序启动阶段会输出一行 `[飞书触发上下文] sender=... | message=... | message_id=...`
> （同时写入 `<app>\data\logs\run_*.log`），属于审计信息，不要转发给用户/群；
> 只根据后续业务输出（如 `Job 状态: Completed`）向用户汇报结果。

### ASIN 传文件时（自动读取）

若用户提供的是 **Excel/CSV 文件**（.csv/.xlsx/.xlsm，含 ASIN 列或 B 开头 10 位编码），
**先调用 `ta_script.bat scripts\read_asins.py` 读取 ASIN 列表，再作为 `--asins` 参数**：

```bat
REM 读取文件里的 ASIN（输出逗号分隔，如 B0GXVTYSKJ,B0FR99SCSP）
"{baseDir}\ta_script.bat" scripts\read_asins.py "ASIN清单.xlsx"

REM 用读取结果传参（阶段一 / 阶段三均适用）
"{baseDir}\ta_add.bat" --store Easyplay --asins B0GXVTYSKJ,B0FR99SCSP
"{baseDir}\ta_opr.bat" --asins B0GXVTYSKJ,B0FR99SCSP --date 2026-08-21
```

`read_asins.py` 支持：`--json`（输出 JSON 列表）、`--sep " "`（自定义分隔符）、
`--head 50`（只取前 50 个防误读）。文件格式不对时脚本报错并返回退出码 1。

## 三阶段操作指令（自然语言）

**阶段一 · 加入透明标签**：用户给出 ASIN 列表（或 Excel/CSV 文件，先调 `read_asins.py` 读取）。程序为每个 ASIN 依次完成：① 获取 Listing 信息（标题/品牌/SKU/FNSKU/店铺）② **申请配对 UPC**：向 UPC 实时库调 `allocate` 预分配（服务端原子锁定池内 UPC 并签发通行证）→ 在领星把该 UPC 的备注写成 ASIN → 回读验证；已在库中审核过的 UPC 直接复用（不再写备注）③ 生成 `ProductOnboardingTemplate-{店铺}-{日期}.xlsm`（店铺/品牌/数据三重校验 + 交付校验，不合格一律拒绝写入）④ **生成模板后立即调 `audit` 提交审核**（失败等 60s 重试，最多 3 次，仍失败则终止阶段一、不进入上传）⑤ 在紫鸟对应店铺上传透明计划网站并等待 Job Completed ⑥ 生成导入模板并同步领星（导入模板：\*透明计划账号/\*ASIN/\*标题/状态=Enrolled/\*标签类型=Label4/\*GTIN/品牌名，**MSKU、FNSKU 不填**）。

**阶段二 · 手动同步（店铺维度管理）**：用户在紫鸟打开店铺后，程序会：① 连接紫鸟进入 `products/manage` 下载产品表 ② 解析并清洗状态（Enrolled/OPR Pending→Enrolled；OPR Scheduled for+日期→In OPR；Protected 不变）③ **映射写入导入模板**生成 `导入透明计划商品-{店铺}-{日期}.xlsx`（账号→\*透明计划账号、Brand→品牌名、Product Name→\*标题、Product Status→状态、ASIN→ASIN、GTIN→\*GTIN、\*标签类型默认 Label4、**MSKU/FNSKU 不填**）④ 在谷歌浏览器 18800 的领星 transparencyManage 导入上传。阶段二与阶段一完全独立，不依赖阶段一产物。

**阶段三 · 开启 OPR**：用户给出 ASIN + 开启日期。程序会用抓取数据反查每个 ASIN 的 GTIN 与所属店铺，按店铺分组生成 `Empty_Template` 表格（.xlsm，GTIN + MM/DD/YYYY 日期 + Mandatory Information），在对应紫鸟店铺窗口的 `opr/upload` 上传并等待 Job Completed。日期如"8月21日"由你换算为 `2026-08-21`。

> 命令为长任务（上传后等待审核 3-5 分钟），请用非阻塞方式运行并**通过 bat 的实时标准输出**判断进度；
> 日志文件在核心目录内，你无法也不应读取它。

## 文件与输出位置

程序产物位于核心目录内；命令输出中的核心目录会被替换为占位符 `<app>`：

| 内容       | 路径（`<app>` = 核心目录）  |
| ---------- | --------------------------- |
| 阶段一产物 | `<app>\data\output\`        |
| 阶段二产物 | `<app>\data\output_2\`      |
| 阶段三产物 | `<app>\data\output_3\`      |
| 运行日志   | `<app>\data\logs\run_*.log` |

向用户汇报产物时，请只描述**相对路径**（如 `data\output_3\开启OPR-Easyplay-2026-08-21.xlsm`），
并**不要**尝试把 `<app>` 还原成真实绝对路径，也不要据此去访问该目录。

## 示例

**用户**：帮我给 B076P3NM8N 和 B0CXHNHYD9 开 OPR，日期 8月21日。

**AI 应执行**：

1. 确认前置条件（紫鸟店铺窗口已打开、登录态正常）；谷歌浏览器 18800 程序会自动保障。
2. 抓取数据：`"{baseDir}\ta_fetch.bat" --asins B076P3NM8N,B0CXHNHYD9`。
3. 换算日期：8月21日 → `2026-08-21`。
4. 执行：`"{baseDir}\ta_opr.bat" --asins B076P3NM8N,B0CXHNHYD9 --date 2026-08-21`。
5. 通过实时输出监控至 "Job 状态: Completed"。
6. 汇报产物相对路径 `data\output_3\开启OPR-Easyplay-2026-08-21.xlsm`。

## 红线

- 飞书触发时必须如实传递 `--sender` / `--message` / `--message_id`，禁止编造发送人、禁止改写消息原文
- `[飞书触发上下文]`、stderr 日志、exec 输出等中间过程禁止转发到群（群内只保留最终 1 条结果汇报）

## 注意事项

- **店铺不可跨店**：阶段一/三按 Listing/抓取数据自动分组，不同店铺各自生成文件，绝不合并。
- **状态清洗规则**（阶段二）：Enrolled/OPR Pending → Enrolled；OPR Scheduled for+日期 → In OPR；Protected 不变。
- **OPR 表格必须 .xlsm**：Empty_Template 模板为 .xlsm（含校验），保存 .xlsx 会被亚马逊拒绝。
- **不要关闭浏览器**：程序退出仅断开 CDP 连接，保留标签页；你不要额外 kill 紫鸟/谷歌浏览器。
- **首次亚马逊登录需人工**：登录页弹出后请引导用户完成登录（含 MFA），程序会等待并自动继续。
- **失败排查**：先看 bat 的实时输出定位环节；不要尝试去翻核心目录内的日志文件。
- **飞书通知**：核心目录 `config.json` 配置 `feishu.app_id/app_secret/chat_id` 后，
  三阶段完成自动推送结果；未配置时静默跳过。
- **排障禁止项**：不要用 `dir` / `find` / `type` 等命令去搜索核心目录；不要修改 `runner.exe` 与任何 bat。
