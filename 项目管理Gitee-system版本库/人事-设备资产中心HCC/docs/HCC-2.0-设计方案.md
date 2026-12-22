# 主机信息采集中心 2.0（HCC）设计方案与实施计划

> 现状：`renshi_host_collect_src_20261105`（tkinter 单次采集 + AIDA64 命令行 + SMB 共享盘）
> 参考：`E:\ZY2026\模型健康监控中心`（MHC，已跑通的「托盘 + 一键安装 + 源码分发 + 轮询同步」骨架）
> 本文档只定义目标、边界与验收标准；代码按第 15 节分阶段落地。
>
> **2026-11-05 实施更新**：Web 管理端已接入企业应用门户 JWT SSO，
> 原设计中的独立管理令牌已废弃。门户应用“主机资产中心”限制
> `admin / gm / IT` 角色，HCC 后端同时在线校验门户当前角色。
> 详见 `docs/门户接入说明.md`。

---

## 1. 为什么必须换掉现在的设计

| # | 现状问题 | 造成的实际后果 | 2.0 对策 |
|---|---|---|---|
| 1 | 采集靠员工双击「采集并上传」，且有 1–5 日采集窗口 | 漏采、催办、每月都要人盯 | 托盘常驻 + 每日定时 + 开机补采，零人工 |
| 2 | 跑一次 `aida64.exe /HW` 要 30s，且依赖图吧工具箱装在员工机 | 员工机会装/不会装/装在不同盘；杀了 AIDA64 进程就采不到；AIDA64 驱动常被杀软误报 | 默认改用 **Windows 原生 CIM/SMBIOS 采集（2~3s，零第三方）**；AIDA64 降级为「字段缺失时的增强兜底」 |
| 3 | 回传靠 SMB 共享 + `share.txt` 明文口令 + `net use` | 口令进仓库；1219/掉线/VPN 断开就丢数据；测试库和生产库容易串 | 主链路改 **HTTPS/HTTP API + 机器令牌**；SMB 只做离线兜底（可选、不带口令） |
| 4 | 数据只落 JSON 文件，无数据库、无在线状态 | 不知道谁在线、谁知道 IP 变了、谁换了机器；查一个人要翻 Excel | Docker 服务端：Postgres 入库 + Web 看板 + 实时在线/心跳 |
| 5 | 无实时性，无法回答「这台机器现在是什么配置/谁在用」 | 人事/IT 对不上账 | 心跳 5 分钟 + 每日快照 + 人员-机器配对表 |
| 6 | 汇总端 `server/build.py` 在本包里缺失 | 出表链路跑不起来 | 服务端直接生成 xlsx（表头口径沿用旧表），并保留旧 JSON 导入 |
| 7 | 安装/升级靠人拷 exe | 版本碎片化、口径不一致 | 网页「一键命令安装 / 点击下载托盘」+ 托盘自更新 |

结论：**不是小修，是把「一次性采集脚本」升级成「常驻资产代理 + 中心服务 + 管理看板」**，技术上完全可行，且参考项目已经把托盘、一键安装、源码分发、自更新这些最难啃的工程细节验证过了。

---

## 2. 目标与非目标

**目标**
- 员工机：装一次，开机自启，每日自动采集一次（可配时间），首次填姓名/部门/职务，之后零操作。
- 采集项：硬件全量（与旧表口径一致）+ IP/MAC/网关/DNS + 在线心跳 + 机器指纹。
- 服务端（Docker）：入库、去重、配对员工、变更检测、Web 查看/筛选/导出 xlsx、下载托盘、一键安装命令。
- 管理端（汇总机托盘）：常驻看板（在线数/今日已采/异常/未配对），新机接入与异常气泡提醒，一键打开网页/导出。
- 迁移：旧 `\\share\YYYY-MM\*.json` 可批量导入，旧表口径不变。

**非目标（本期不做）**
- 不做软件清单/进程/外设/USB 管控；不做远程控制；不做域内强制下发（可选后续接 GPO/Intune）。
- 不追求秒级硬件监控；「实时」指在线状态与 IP 心跳（5 分钟）。

---

## 3. 总体架构

```
员工机（Client Tray）                 Docker 主机（HCC 服务端）                   汇总机（Admin Tray）
┌─────────────────────────┐         ┌────────────────────────────────┐        ┌──────────────────────┐
│ hcc-agent（PowerShell）  │  HTTP   │ hcc-api  FastAPI  :7701        │  HTTP  │ hcc-admin-tray        │
│  · 首次配置 姓名/部门/职务│ ──────▶ │  · /agent/register|push|beat   │ ◀───── │  · 30s 轮询 /overview │
│  · 每日 09:30 采集        │         │  · /machines /employees        │        │  · 在线/异常气泡       │
│  · 心跳 5min（IP/MAC）    │ ◀────── │ hcc-web  Next.js  :7700        │        │  · 打开网页/导出        │
│  · outbox 断网补传        │  指令    │ hcc-db   Postgres  :7702       │        │  · 本地兜底读共享盘     │
│  · 自更新 / 单实例        │         │  · xlsx 报表 / 飞书推送         │        └──────────────────────┘
└─────────────────────────┘         └────────────────────────────────┘
            │  可选离线兜底：写一份 JSON 到 \\汇总机\主机采集\YYYY-MM\
            └──────────────────────────────────────────────────────────▶ 共享目录（服务端不可达时）
```

**为什么管理端托盘用「拉」而不是让员工机直接推给它**
- 汇总机不需要开入站端口、不暴露在员工网段；
- 服务端是唯一事实来源，托盘只是视图，重启/离线不影响数据；
- 服务端不可用时，托盘可退化成「读共享盘 JSON」的本地看板（第 10 节）。

---

## 4. 组件与目录结构

```
主机采集中心/
├─ agent/                        # 员工机托盘（无第三方依赖）
│  ├─ hcc_agent.ps1             # 主程序：托盘 + 定时 + 采集 + 推送
│  ├─ collect_native.ps1        # CIM/SMBIOS 采集
│  ├─ collect_aida.ps1          # 可选：AIDA64 增强（缺字段时）
│  ├─ start_agent.cs / .exe     # C# 自编译无控制台启动器（学 MHC）
│  ├─ installer.ps1             # 复制/自启/图标/config/首次配置
│  ├─ uninstall.ps1
│  └─ assets/                   # tray-icon.png/.ico
├─ server/
│  ├─ api/                      # FastAPI + SQLAlchemy
│  │  ├─ main.py
│  │  ├─ app/{models,routers,services}/
│  │  └─ Dockerfile
│  ├─ web/                      # Next.js 15
│  ├─ docker-compose.yml
│  └─ .env.example
├─ admin-tray/                  # 汇总机托盘（学 MHC mhc-server-tray）
├─ install/hcc-install.ps1      # 一键安装脚本（服务端注入地址后下发）
└─ docs/
```

端口：**7700 web / 7701 api / 7702 db**（避开 MHC 的 7600–7602；上线前以 `netstat` 实测为准）。

---

## 5. 数据模型（Postgres，SQLite 兜底便于本机开发）

| 表 | 关键字段 | 说明 |
|---|---|---|
| `machines` | `fingerprint`(UK, 机器指纹), hostname, os, cpu, board, mem, gpu, disks_json, ip_json, mac, agent_version, employee_id, first_seen, last_seen, last_push_at, status | 一台机器一行；`last_seen` 由心跳刷新 |
| `employees` | 工号/姓名/部门/职务/状态/是否试用/来源(台账/托盘)/绑定指纹 | 人员主数据，台账导入 + 托盘自报合并 |
| `snapshots` | machine_id, day(YYYY-MM-DD), hardware_json, net_json, source(`native`/`aida`), cost_ms, status, abnormal, raw_summary | 每日一条唯一（`(machine_id, day)`），重复推送覆盖 |
| `heartbeats` | machine_id, ts, ip_json, version | 只留近 24h，定时清理；用于在线判定 |
| `changes` | machine_id, field, old, new, detected_at, notify | 内存/CPU/显卡/磁盘变化时自动比对生成 |
| `pushes` | machine_id, received_at, kind, result, message | 推送流水，排查漏采 |
| `settings.json` | 推送令牌、飞书、报表目录、采集时间、版本、端口 | 沿用 MHC「数据库 + JSON」混合模式 |

去重键：`snapshots(machine_id, day)`；同一台机器一天多次推送只保留最新（与旧 `reader.dedupe` 口径一致）。

---

## 6. 采集项与采集方式

| 字段 | 首选来源 | 兜底 | 备注 |
|---|---|---|---|
| 计算机名/当前用户/OS | CIM `Win32_ComputerSystem` / `Win32_OperatingSystem` | — | |
| CPU 型号/核心/频率 | `Win32_Processor`（MaxClockSpeed） | AIDA64 | 输出「英特尔 酷睿i5-9400F @ 2.90GHz 六核」口径复用旧 `normalize.py` |
| 主板/芯片组 | `Win32_BaseBoard`；芯片组由 PnP LPC/ISA 桥推断 | AIDA64 | 芯片组原生拿不全，允许留空 |
| 内存条（品牌/容量/频率/条数） | `Win32_PhysicalMemory`（Manufacturer/PartNumber/ConfiguredClockSpeed/DeviceLocator） | AIDA64 SPD | 多数品牌机字段可用 |
| 核显/独显 | `Win32_VideoController` + PnP 设备 | AIDA64 | 过滤虚拟/远控显卡（沿用旧逻辑） |
| 显示器型号/尺寸 | `root\wmi` `WmiMonitorID` + EDID 解析尺寸 | AIDA64 | 尺寸需解析 EDID，代码量小 |
| 磁盘型号/容量 | `Win32_DiskDrive` / `Get-PhysicalDisk` | AIDA64 | |
| 磁盘健康 | `Get-PhysicalDisk` + `StorageReliabilityCounter`；`smartctl -j`（smartmontools，可选） | AIDA64 SMART | 无管理员时可能为空，需在 `abnormal` 说明 |
| 机器 UUID/主板序列号 | `Win32_ComputerSystemProduct.UUID` / `Win32_BaseBoard.SerialNumber` | AIDA64 DMI | 拼 `机器指纹` 沿用旧规则 |
| IP/MAC/网关/DNS | `Get-NetIPConfiguration` / `Get-NetAdapter` | — | 每日快照 + 5 分钟心跳都带上 |
| WiFi SSID | `netsh wlan show interfaces` | — | 可选，笔记本排障有用 |

**采集策略**
- 默认 `native`：约 2–3s，无第三方 exe，不触发杀软。
- 工具来源改为「新版图吧工具箱（tubatools，WinUI 3 / .NET 10 重构版）」优先，见第 18 节；旧版 `图吧工具箱202507\tools\综合检测\AIDA64` 布局继续兼容。
- `auto`：native 字段缺失（内存品牌/显示器尺寸/芯片组）且机器上能找到 AIDA64 时，才跑 `/HW` 增强；找不到就跳过并标注「增强不可用」。
- `aida`：保留旧链路，供个别老机器手动切换。
- 三个模式都产出**同一种 JSON schema（schema:2，兼容旧字段名）**，服务端与旧汇总脚本都能吃。

---

## 7. 客户端托盘（agent）设计

### 7.1 生命周期

```
安装 ──▶ 首次启动 ──▶ 弹出配置窗口（姓名/部门/职务*必填，服务器地址预置）
                      └─▶ POST /agent/register（指纹、主机名、版本、IP、人员）
每日 09:30（可配） ──▶ 采集 → POST /agent/push（失败进 outbox，指数退避重试）
每 5 分钟        ──▶ POST /agent/heartbeat（IP/MAC/版本/是否今日已采）
开机            ──▶ 自启；若「今天未采且已过采集时间」→ 10 分钟内补采
每 6 小时       ──▶ GET /agent/version 对比 → 有新版自更新（下载 zip → 替换 → 重启）
```

### 7.2 托盘菜单

```
● 在线 · 今日已采集 09:31 · 已配对 张三/人事部
────────────────────────
立即采集
查看上次采集数据
重新配置（姓名/部门/职务）
打开采集网页
查看日志
退出
```
图标态：绿=今日已采、黄=待采集/离线、红=采集失败/未配对。
气泡提醒只在「首次配对成功 / 连续失败 / 采集异常」时出现，不打扰日常。

### 7.3 可靠性

- 单实例 Mutex（防双开）；C# launcher 做 watchdog（托盘崩溃自动拉起，最多 3 次/小时）。
- outbox：`%LOCALAPPDATA%\HCCAgent\outbox\*.json`，成功即删；启动与每次心跳时顺带重试。
- 所有 HTTP 带 15s 超时、失败退避（1/5/15/60 分钟）。
- 日志按天切分、保留 30 天；菜单「查看日志」直接打开目录。

### 7.4 自更新

沿用 MHC 的 `version.txt` + `/api/source/version` + zip 覆盖 + `-SelfUpdate` 重启参数；更新失败保留旧版本并记日志。

### 7.5 权限与合规

- 全部用当前用户权限（HKCU Run 自启、无需管理员）；SMBIOS/WMI 只读即可，个别机型 SMART 需要管理员时才降级。
- 首次配置窗口顶部写明采集范围（硬件信息 + 姓名/部门/职务 + IP），仅用于资产台账。
- 不采集文件、浏览器、聊天内容；不装驱动、不驻留内核。

---

## 8. 服务端 API（FastAPI）

| 方法 | 路径 | 用途 | 鉴权 |
|---|---|---|---|
| POST | `/api/agent/register` | 注册/更新机器+人员绑定 | 注册令牌（可选） |
| POST | `/api/agent/push` | 每日快照（幂等） | `X-Agent-Token` |
| POST | `/api/agent/heartbeat` | 心跳/IP | `X-Agent-Token` |
| GET | `/api/agent/version` | 托盘版本/是否强制更新 | 无 |
| GET | `/api/overview` | 概览卡片/趋势/最近推送 | 管理 token |
| GET | `/api/machines` `/api/machines/{fp}` | 列表/详情/历史 | 管理 token |
| GET | `/api/employees` | 人员-机器配对 | 管理 token |
| GET | `/api/records` | 采集流水（含失败原因） | 管理 token |
| GET | `/api/changes` | 硬件变更列表 | 管理 token |
| GET | `/api/export/xlsx?month=` | 导出月度 xlsx（部门表/总表/未采集/异常） | 管理 token |
| GET | `/api/source/download?target=agent\|full` | 托盘 zip / 全量源码 | 无 |
| GET | `/api/source/hcc-install` | 一键安装脚本（注入当前服务器地址） | 无 |
| GET | `/api/tray/sync/poll\|request\|ack` | 管理端托盘同步指令（直接复用 MHC 的轮询纪元模型） | 管理 token |
| GET | `/api/health` | 健康检查 | 无 |

鉴权：注册时下发每机 `agent_token` 存 config；管理端使用企业门户 JWT 与在线角色校验。
HTTP 头统一 UTF-8，`application/json; charset=utf-8`（PowerShell 5.1 必需，MHC 已踩过坑）。

---

## 9. Web 页面（Next.js，风格沿用 MHC）

| 路由 | 内容 |
|---|---|
| `/` | 概览：总台数/在线/今日已采/异常/未配对 + 7 天采集趋势 + 最近推送 + 在线机器滚动 |
| `/machines` | 机器表格（按部门/状态筛选，显示 IP、最后在线、人员）；详情含硬件、变更历史、采集流水 |
| `/employees` | 人员-机器配对；台账 xlsx 导入；换机/换人记录 |
| `/records` | 采集流水与失败重试（含 outbox 补传记录） |
| `/reports` | 月度报表：在线预览 + 导出 xlsx（表头与旧表一致） |
| `/deploy` | **一键安装命令（复制按钮）+ 下载托盘应用 + 手动安装说明** |
| `/settings` | 采集时间、令牌、飞书、报表目录、版本信息 |

---

## 10. 管理端托盘（汇总机）

- 30s 轮询 `/api/overview`；气泡：新机器接入、硬件变更、异常设备、超 7 天未上报。
- 菜单：打开网页、立即刷新、导出本月 xlsx 到本机、查看异常清单、日志、退出。
- 服务端不可达时：自动切「本地兜底模式」，读 `\\汇总机\主机采集\YYYY-MM\*.json` 展示最近数据，并在托盘标记「离线模式」。
- 复用 MHC `mhc-server-tray` 的结构（WinForms NotifyIcon + 配置 JSON + 日志 + 气泡）。

---

## 11. 一键安装与下载（用户要求的那一条命令）

`/deploy` 页面展示并支持复制：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -Command "iwr 'http://<服务器>:7700/api/source/hcc-install' -OutFile $env:TEMP\hcc-install.ps1; & $env:TEMP\hcc-install.ps1"
```

`hcc-install.ps1` 流程（参考 `mhc-install.ps1`）：
1. 从 `/api/source/download?target=agent` 下载 zip；
2. 解压到临时目录；
3. 调 `agent/installer.ps1`（复制到 `%LOCALAPPDATA%\HCCAgent`、生成图标、写 config、注册 HKCU 自启、编译 C# launcher）；
4. 启动托盘，首次运行弹配置窗口；
5. 清理临时文件。

同时提供「点击下载」：`/api/source/download?target=agent` 直接返回 zip；后续若改 PyInstaller/PySide6 可换成单 exe。页面附「手动安装（CMD/PowerShell 两段命令）」兜底，照抄 MHC 的 tabs 设计。

---

## 12. 安全与合规

- 主链路 token 鉴权；共享盘兜底不带任何口令（不再出现 `share.txt` 明文密码）。
- 内网可 HTTP，跨网段建议 HTTPS（自签证书 + 托盘忽略校验或内置 CA）。
- 数据最小化：只采硬件 + 姓名/部门/职务 + IP/MAC；日志不落敏感信息。
- 卸载脚本清理自启项、目录、计划任务；提供「停止采集」托盘开关（合规诉求）。
- AIDA64 仅作可选增强，默认不打包、不依赖，规避授权风险。

---

## 13. 部署

```bash
# server/
cp .env.example .env      # 配 DB_PASSWORD / HCC_HOST / 令牌
docker compose up -d --build
```
- 首次启动自动建表；`/api/health` 通过后 Web 可用。
- 备份：`pg_dump` 每日 + `mhc-data` 风格 settings JSON 卷。
- 升级：`git pull && docker compose up -d --build`；托盘侧靠自更新。

---

## 14. 与旧系统迁移

1. 保留旧采集端可继续跑（兼容期 1 个月），新托盘并行。
2. 写 `tools/import_legacy.py`：扫 `\\share\YYYY-MM\*.json` → 映射到 `snapshots`（`source=legacy`）。
3. 台账沿用 xlsx（姓名/部门/职务/状态/试用），导入 `employees`。
4. 月度报表表头与旧 `server/config.py` 完全一致，人事无感切换。

---

## 15. 实施计划（建议按此顺序）

| 阶段 | 产出 | 验收 |
|---|---|---|
| P0 骨架 | compose（api/web/db）+ 健康检查 + 空页面 | `docker compose up` 后 7700/7701 可访问 |
| P0.5 图吧调研 | clone tubatools，产出 `docs/tubatools-调研.md` + `tool_resolver` 规格 | 能列出工具清单/定位 AIDA64，旧新版布局都认 |
| P1 服务端 | 数据模型、register/push/heartbeat、概览/机器/人员 API、xlsx 导出 | Postman/脚本推一条能入库并出表 |
| P2 客户端托盘 | 采集（native）、配置窗口、定时、outbox、自启、日志 | 真机 24h 内自动采一次并补采成功 |
| P3 管理端托盘 | 轮询看板、气泡、导出、离线兜底 | 断服务端后仍能看共享盘数据 |
| P4 发布 | 一键安装脚本、/deploy 页、下载、自更新、卸载、旧数据导入 | 新机器 5 分钟内上线，卸载干净 |

预估：P0–P1 约 2–3 天、P2 约 2 天、P3 约 1 天、P4 约 1–2 天（在能编译/自测的环境下）。

---

## 16. 验收清单（Definition of Done）

- [ ] 员工机执行一条命令 → 托盘出现 → 首次填姓名/部门/职务 → 服务端 1 分钟内出现该机器且人员已配对。
- [ ] 次日 09:30 自动采集；关机错过 → 开机 10 分钟内补采。
- [ ] 断网 3 天 → 恢复后 outbox 全部补传，服务端只保留每天一条最新。
- [ ] 换机器/换人 → 页面能看出变更，历史不丢。
- [ ] 管理端托盘 30s 内反映在线数、异常、未配对。
- [ ] 页面导出的 xlsx 与旧表口径一致（表头/写法）。
- [ ] `/deploy` 页复制命令与点击下载都可用；托盘能自更新。
- [ ] 卸载后无自启项、无残留进程、无残留数据目录。

---

## 17. 主要风险与对策

| 风险 | 对策 |
|---|---|
| 公司 PC 禁用 PowerShell 执行策略/杀软拦截脚本 | 优先「C# launcher + Bypass 参数」，必要时对 exe/脚本签名，或改 PyInstaller 单 exe |
| 无管理员权限导致 SMART/部分字段缺失 | 标记「受限采集」，服务端展示而不是判失败；不强制提权 |
| 员工换机、一人多机、一机多人 | 以「指纹 + 人员」双键，页面人工合并/解绑 |
| 隐私顾虑 | 首次配置页明示范围；只采硬件与人员字段；提供停止开关 |
| 端口/防火墙 | 上线前 `netstat` 实测；只对员工网段开 7701，7700 限管理网段 |

---

## 18. 与新版图吧工具箱（tubatools）的对接

> 参考：<https://github.com/luolangaga/tubatools> —— 图吧工具箱基于 WinUI 3 / .NET 10 的重构版，
> 由社区驱动，工具可下载/自动更新，并带工具目录与元数据；另有 `tubatoolsPlugin` 社区插件仓库。
> （以上依据公开仓库说明与其提交记录，落地前会先 `git clone` 到本地逐项核实目录与清单格式。）

### 18.1 为什么要接它

- 旧方案把图吧当成「找 aida64.exe 的目录」，靠 7 级盲搜；新版图吧本身**管理工具清单、版本与下载**，
  这些信息就是现成的「工具目录」，比全盘扫更准、更快，也天然解决了「图吧装在任意位置」的问题。
- 新版是开源项目，目录结构与旧版 `图吧工具箱202507` 不同，且工具可能是**按需下载**的（未下载时本地不存在），
  旧的 7 级搜索会误判「没有 AIDA64」。需要一个显式的 `tool_resolver` 适配层。

### 18.2 接入点（按优先级）

| 级别 | 方式 | 说明 |
|---|---|---|
| A（推荐） | 读图吧本地工具目录/元数据 | 若其安装目录下存在 `*.json`/清单文件，枚举 `工具名 → 路径 → 版本 → 是否已下载`，直接定位 AIDA64/CPU-Z/HWiNFO，不再盲搜 |
| B | 兼容旧版布局 | `tools\综合检测\AIDA64\aida64.exe` 以及 `AIDA64_DIR` 环境变量、`aida.txt`，全部保留 |
| C | 工具箱根目录浅扫 | 只扫工具目录名（`AIDA64`/`综合检测`），限定 2~3 层，避免全盘 |
| D（可选） | 做成 tubatools 插件 | 把「采集并上报」做成 `tubatoolsPlugin` 生态里的一个插件，员工在图吧里一键采集；适合已装图吧的机器，但绑定其安装与插件机制 |
| E（可选） | 消费其工具元数据 | 网页「推荐工具」页展示版本/下载状态，便于 IT 统一工具版本 |

### 18.3 实现约束

- **只读本地文件，不调用图吧的网络/更新接口**（避免把采集链路的可用性绑在第三方服务上）。
- 适配层输出统一结构：`{tool: "aida64", exe: "C:\\...\\aida64.exe", version: "8.x", source: "catalog|legacy|env|scan"}`；
  找不到时返回 `{tool:"aida64", available:false, reason:"未安装/未下载"}`，采集照常走 native 并标注「增强不可用」。
- 图吧版本迭代快：只依赖「exe 存在 + `aida64.exe /R` 行为」，不依赖其内部 API/数据库；解析失败时降级。
- 合规：AIDA64 仍是第三方商业软件，默认不打包、不随我们的安装包分发；只使用员工机上已存在的副本。

### 18.4 交付物

- `agent/tool_resolver.ps1`：图吧目录/清单定位器（先支持 AIDA64，后续扩展 CPU-Z/HWiNFO）。
- `docs/tubatools-调研.md`：clone 后的实际目录结构、清单字段、按需下载行为、与旧版差异（P0.5 产出）。

### 18.5 待确认

1. 员工机统一安装新版 tubatools，还是「旧版 + 新版混装」都要支持？（建议都支持，新版本优先）
2. 是否要投入做 tubatools 插件（接入点 D），还是只做本地工具定位（A~C）？
3. 新版工具箱的自动更新/下载是否需要 IT 关掉（避免员工机自行升级导致口径漂移）？

---

## 19. 扩展模块：多文件夹自定义增量同步（HTTP）

> 与硬件采集解耦的独立模块，共用同一个托盘进程、同一套令牌与传输层。
> 结论：**HTTP 可以直接做增量同步**——HTTP 只是传输层，增量语义在应用层用「清单（manifest）+ 哈希 + 分块/断点」实现，不需要 rsync/SSH。

### 19.1 三种增量粒度（按复杂度递增，按需选）

| 级别 | 做法 | 增量效果 | 适用 |
|---|---|---|---|
| L1 文件级 | 客户端上报 `路径/大小/mtime/sha256` 清单，服务端比对后只返回需要上传/删除的文件 | 只传变化文件；改名可用内容哈希匹配成「移动」，不重传 | 办公文档、配置、日志归档（95% 场景够用） |
| L1.5 分块断点 | 大文件按 4–8MB 分块上传，`Range`/偏移续传，整文件 sha256 校验 | 弱网/大文件不重传 | 视频、安装包、大日志 |
| L2 块级差分 | 服务端返回旧文件的块签名（弱滚动校验 + 强哈希），客户端只发差异块（rsync 算法）；或内容定义分块（FastCDC）+ 块存储 | 文件内部也只传变化部分，天然去重/改名 | 大文件频繁改、多机重复数据 |
| L3 双向 | 需要冲突检测、删除墓碑、目录元数据 | 两边增量互推 | 慎做；建议直接集成 Syncthing |

**建议路线**：先 L1 + L1.5（自研可控），L2 用现成 chunk 库（如 FastCDC）增量加；L3 不做自研。

### 19.2 多文件夹「自定义自选择」的归属模型

- **IT 下发（enforced）**：统一要求的目录（如 `D:\工作资料`），员工不可删，只能看同步状态。
- **员工自选（opt-in）**：托盘里「添加文件夹」自选路径 + 包含/排除规则，需员工确认采集范围。
- 每个文件夹独立配置：`id / 路径 / include / exclude / 方向 / 删除策略 / 时段 / 带宽上限`。
- 默认策略：**只上传、不删远端、不做双向**；员工取消选择只停止同步，不删除已上传数据（保留策略由服务端决定）。

```json
{
  "folders": [
    {"id": "work-docs", "path": "D:\\工作资料", "mode": "upload",
     "include": ["**/*.docx", "**/*.xlsx", "**/*.pdf"],
     "exclude": ["~$*", "*.tmp", "**/node_modules/**"],
     "delete_policy": "keep", "schedule": "daily", "bandwidth_kbps": 2048},
    {"id": "logs", "path": "C:\\Logs", "mode": "upload",
     "include": ["**/*.log"], "exclude": [], "delete_policy": "keep", "schedule": "manual"}
  ]
}
```

### 19.3 HTTP 接口草案（服务端 FastAPI）

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/api/sync/plan` | 上传清单（folder_id + 文件列表），返回 `{upload:[], delete:[], skip:[], version}` |
| POST | `/api/sync/upload/init` | 开上传会话（path/size/sha256），返回 `upload_id`、已收偏移 |
| PUT | `/api/sync/upload/{id}?offset=` | 分块写入（`Content-Range` 或偏移参数），支持断点续传 |
| POST | `/api/sync/upload/{id}/commit` | 校验 sha256、落内容寻址 blob、更新索引 |
| GET | `/api/sync/file?folder=&path=` | 下载（支持 `Range`、`ETag`=sha256） |
| GET | `/api/sync/state?folder=&since=` | 增量变更（供 IT 回取/镜像用） |
| GET/PUT | `/api/sync/folders` | 管理端配置下发/查看各机文件夹 |

存储：**内容寻址 blob 落磁盘**（`data/blobs/<sha256前2>/<sha256>`）+ 数据库只存索引，不做「blob 进 PG」；相同内容跨机器/跨版本自动去重，改名=换路径引用，零传输。

### 19.4 客户端流程（托盘内）

```
添加/读取文件夹配置 → 全量扫描（size+mtime 快筛，仅变化项算 sha256）
  → 生成清单 → /api/sync/plan → 上传变化文件（分块+重试+限速）
  → 提交后写本地状态库（SQLite：path,size,mtime,sha256,version）
  → FileSystemWatcher 增量触发；每日一次全量对账（兜住 watcher 漏事件）
```
- 单实例队列 + 并发 2–4；失败退避；断网不丢状态（本地状态库 + 服务端 version）。
- 文件被占用/锁定：先尝试共享读，失败登记「跳过+原因」，下次重试；不阻塞整批。
- 跳过 OneDrive/网盘占位文件（reparse point），避免一同步就把云端文件全量下载。

### 19.5 必须提前定死的坑

1. **双向同步是另一个量级**：冲突、删除、改名、目录权限、时钟漂移。除非明确要做「两台机器镜像」，否则只做上传；双向建议直接上 Syncthing。
2. **删除语义**：默认 `delete_policy=keep`（本地删除不动远端）；要镜像删除必须显式开启并留墓碑，否则一次误删全没了。
3. **改名检测**：靠 sha256 命中→服务端改路径引用，不重传；L1 就能做。
4. **海量小文件**：10 万+ 文件时扫描/哈希是瓶颈，必须增量扫描 + 本地状态库 + 服务端批量清单（不要一文件一请求）；必要时上 CDC 去重。
5. **隐私与合规**：任意文件夹同步风险极高——默认排除浏览器配置、凭据目录、聊天记录；员工自选需确认；服务端有配额与审计。
6. **长路径/中文/大小写**：Windows 260 字符限制、`\\?\` 前缀、大小写不敏感冲突。
7. **带宽与时段**：默认限速 + 非工作时段同步，避免占满办公网。

### 19.6 现成方案（不想自研时）

- **restic**：内容定义分块 + 去重 + 加密，后端支持 S3/MinIO（HTTP）；客户端 exe 可由托盘调起，多文件夹用多个 backup 路径。
- **rclone**：file-level 增量 + 校验和，支持 SFTP/WebDAV/S3/HTTP 后端，配置简单。
- **Syncthing**：P2P 双向块级同步，适合少量固定机器，不适合几百台集中管控。
- **tus / zsync / casync/desync**：分别解决断点续传、HTTP 差分、内容寻址分块。

取舍：要「集中管控 + 网页查看 + 与采集同一套托盘/令牌」，自研 L1+L1.5 最省心；要「纯备份/去重/加密」，restic + MinIO 更稳。

### 19.7 工作量预估（可与 P0–P4 并行）

| 阶段 | 内容 | 预估 |
|---|---|---|
| S1 | 服务端 plan/upload/commit + blob 存储 + 文件夹配置；客户端扫描/清单/上传 | 3–4 天 |
| S2 | 断点续传、限速、本地状态库、watcher、跳过占位文件 | 2–3 天 |
| S3 | 网页「文件」页（按机器/文件夹浏览、下载、配额、审计） | 2 天 |
| S4（可选） | FastCDC 块级去重、增量差分 | 1–2 周 |
