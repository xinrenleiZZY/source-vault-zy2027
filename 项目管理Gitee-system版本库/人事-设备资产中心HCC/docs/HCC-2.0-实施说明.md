# HCC 2.0 实施说明

当前发布版本：`V3.7.0`。员工端和管理端托盘启动就绪后与每 6 小时自动检查更新，
发现新版本自动下载、校验 SHA256 并重启升级；失败回退旧版本并写 `update.log`。

> 3.7 迭代新增：BUG1（验收倒计时 Tcl 崩溃/进程退出/重复“已确认验收”）修复——Tk 回调只置
> `relogin_due`+`root.after(close)`，gui_lock 释放后后台线程统一重登，清空前二次查询服务端状态
> （回收/已恢复已绑定/仍待验收/网络失败四分支）；BUG2（机器档案「解除绑定」仅已绑定可点、
> 「确认验收」仅待验收可点）；离职确认 `POST /api/employees/{id}/resign` 批量回收人员全部设备；
> 入职基线（每租约一条）+ 离职快照 + 硬件差异报告（CPU/内存/硬盘/显卡，缺失/更换/新增/一致），
> 员工提交「离职设备归还」上传硬件快照，报告支持列表/详情/excel 4 sheet 导出与浏览器打印 PDF；
> 版本 3.7.0（server/agent/admin/profile/main/static ?v=）。验收以
> `docs/HCC-3.7-离职确认与硬件差异契约.md` 为准，功能概览见根目录 `README.md`。
>
> 3.6.3 新增（员工端启动状态路由）：托盘启动第一步不直接按本地缓存开窗，`_on_ready` 只启动一次
> 后台 `_startup_route()` 查询 `GET /api/agent/state`（timeout=8），完成前不开窗、完成后只开一个目标窗口：
> 已绑定→正常/资料缺→首次配置；待验收→等待窗口（不显示旧状态窗）；回收类→清旧信息后直接重登资料框
> （不走 10 秒）；404/410→清令牌+指纹（保留服务器）后首次配置并提示；网络失败回退本地状态逻辑，
> 10 秒轮询保留。路由中托盘入口提示「正在检查设备状态」。版本 3.6.3
> （服务端/员工端/管理端/profile/main），Web 静态无功能改动。
> 验收以 `docs/HCC-3.6.3-启动状态路由契约.md` 为准，功能概览见根目录 `README.md`。
>
> 3.6.2 修复（管理端托盘更新）：菜单「检查版本更新/立即更新」回调只起后台线程并立即返回，
> 网络检查/确认/下载/校验/启动更新子进程均在后台执行，pystray 回调不再卡顿（修复点“是”无反应、
> 需手动退出托盘才继续）；更新成功 `_finish_after_update` 幂等收尾（停托盘/停启动动画/关设置窗 Tk root）
> 并启动退出看门狗（打包版默认 8 秒，源码/测试模式不武装，`HCC_NO_UPDATE_WATCHDOG=1` 可关闭）；
> 开始/成功/失败均有托盘通知，失败不抛异常、托盘继续旧版本。版本 3.6.2
> （服务端/员工端/管理端/profile/main），Web 静态无功能改动。
> 验收以 `docs/HCC-3.6.2-QA验收报告.md` / task-30 为准，功能概览见根目录 `README.md`。
>
> 3.6.1 修复：回收（确认验收/解除绑定）后托盘强制进入重新登录——启动/点击托盘直接弹资料框、
  10 秒倒计时结束必开资料框（gui_lock 占用重试 3 次+兜底阻塞）、资料框防叠加且关闭后可重开；
  回收时清理旧人员与旧采集信息（姓名/部门/职务/入职时间/设备序列号/上次记录/采集/上传/
  成功日期/异常），保留指纹/计算机名/令牌/服务器与回收类绑定状态，重登前不展示旧信息。
> 版本 3.6.1（服务端/员工端/管理端/profile/main），Web 静态无功能改动。
> 验收以 `docs/HCC-3.6.1-修复契约.md` 为准，功能概览见根目录 `README.md`。
>
> 3.6 迭代新增（含并行的启动动画/设置页改造）：人员软删除（`DELETE /api/employees/{id}`，
> 有在绑设备 409、租约历史保留、`include_deleted` 可查）；归还/回收状态机
> （`GET /api/agent/state`，托盘 10 秒轮询、待验收等待窗口、设备回收/确认验收后 10 秒重新登录）；
> 机器历史轨迹（`machine().timeline`，机器档案「历史轨迹」弹窗）；更新菜单回调后台化 +
> `_finish_after_update` 幂等 + 8 秒退出看门狗（`HCC_NO_UPDATE_WATCHDOG`）。同时保留
> 启动动画（系统页面五幕 + 管理端托盘 splash）与「设置」页启动动画配置（`/api/boot-config`）。
> 接口与验收以 `docs/HCC-3.6-回收状态机与历史契约.md` 为准。
>
> 3.5 迭代新增：部门主数据（`departments` 表，初始九部门 + 排序号），员工端「部门」改为
> 只读下拉（`/api/public/departments` + 本地缓存/内置默认），新增 Web「部门配置」页
> （增删改查、改名级联 machines/employees/device_leases、有引用禁止删除），人员配对页移除
> 「配置变更记录」；存量库旧部门写法幂等归一、employees 唯一冲突自动合并（租约无悬空）；
> 报表按部门主数据分组并与 Excel 同源。接口与验收以 `docs/HCC-3.5-部门主数据契约.md` 为准。
>
> 3.4 迭代新增：月度报表页面内在线预览（月份选择 + 5 张 KPI + 六表 Tab + 搜索分页），
> 接口 `GET /api/report/preview` / `GET /api/report/months` 与 `GET /api/export/xlsx`
> 使用 `report.prepare_month_report` 同一批数据（同源、同设备同月去重、禁用设备排除）；
> 人员台账支持 `HCC_LEDGER_PATH` 环境变量与 `settings.json` 配置。
> 接口与验收以 `docs/HCC-3.4-报表展示契约.md` 为准。
>
> 3.3 迭代新增：统一 UI 设计系统 `collector/ui_kit.py`（深色设计令牌、品牌头、圆角卡片、
> 自绘按钮/输入框/复选框/徽标/进度条/滚动区/错误条），员工端资料/状态/归还确认/提示窗与
> 新增「更新进度窗」重做，管理端连接设置重做，Web 管理页视觉升级；业务逻辑/接口/字段不变。
> 界面规范与验收以 `docs/HCC-3.3-UI美化契约.md` 为准。
>
> 3.2 迭代新增：托盘自动更新（`collector/updater.py` + 服务端免认证
> `GET /api/source/version?target=agent|admin`，`GET /api/version` 追加 sha256/size/date；
> 下载按钮仅用于首次安装，`HCC_NO_AUTO_UPDATE=1` 可关闭后台自动应用）。
> 接口与字段以 `docs/HCC-3.2-自动更新契约.md` 为准。
>
> 3.1 迭代在本文件描述的基础上新增：人员设备领用档案与激活时间、入职时间/设备序列号
> 采集与上报、配件更换分类页、解除绑定（设备回收）与离职/设备归还确认验收。
> 接口与字段以 `docs/HCC-3.1-契约.md` 为准。

设备管理规则：

- 禁用：设备仍可注册、心跳、采集和上传，但月度 Excel 不包含该设备。
- 删除：资产记录和历史数据从列表删除，并写入删除凭据；员工端下一次心跳
  收到 HTTP 410 后自动卸载托盘、自启项和快捷方式。

本文件记录实际代码与 `HCC-2.0-设计方案.md` 的对应关系，以及本期采用的技术取舍。

## 运行组件

| 组件 | 入口 | 运行位置 |
|---|---|---|
| 员工端托盘 | `main.py` / `collector/agent.py` | 员工 Windows 电脑 |
| 原生采集器 | `collector/collect_native.ps1` | 员工 Windows 电脑 |
| Docker 服务端 | `server/api.py` | Docker 主机，端口 7700 |
| 管理网页 | `server/static/` | 与 API 同源提供 |
| 管理端托盘 | `admin_tray.py` | 汇总机/IT 电脑 |
| 一键安装 | `server/deploy/install_*.ps1` | 由服务端动态下发 |

Web 管理身份来自企业应用门户 JWT SSO。HCC 使用 HttpOnly Cookie 保存门户 token，
并在每个受保护 API 请求上用该 token 调门户 `/api/auth/me`，不共享门户 JWT 密钥。
允许角色由 `HCC_ALLOWED_ROLES` 控制，当前为 `admin,gm,IT`。

## 与设计稿的差异

1. 数据库由 Postgres 调整为 SQLite 单文件。当前规模下运维更简单，仍是事务数据库；数据层集中在 `server/store.py`，可替换。
2. Web 由 Next.js 调整为无构建依赖的静态 HTML/CSS/JS，与 API 同容器同端口提供，减少两个容器和 Node 构建链。
3. 服务端总端口统一为 `7700`，网页和 API 不再拆到两个端口；减少防火墙配置。
4. 安装包采用 PyInstaller onedir + ZIP。员工机不依赖 Python，一键脚本负责下载和解压。
5. AIDA64 不再是默认或兜底运行依赖。旧 AIDA64 解析代码保留用于迁移，不进入新托盘主流程。

## 关键可靠性

- 快照唯一键：`snapshots(fingerprint, day)`，同机同日重复上报会覆盖。
- 机器主键：UUID + 主板/整机序列号组合的稳定机器指纹，不随 IP 变化。
- 注册令牌：服务器为每台机器签发独立 `agent_token`，push/heartbeat 都校验。
- 补传：失败快照进入 `%APPDATA%\HostCollector\outbox`，心跳周期触发重试。
- 每日去重：本地记录 `最后采集日期`，失败不会当天反复采集；数据由 outbox 重试。
- 在线判定：默认 15 分钟内收到心跳。
- 配置变更：与上一份快照比较 CPU、主板、内存、显卡、显示器、磁盘，生成 changes 记录。

## 验收命令

```powershell
python -m pytest -q
powershell -NoProfile -ExecutionPolicy Bypass -File tools\check_ps1.ps1
python main.py --collect-json
.\start.ps1
```

构建后的员工端可执行：

```powershell
.\build\release\HostCollector\HostCollector.exe --self-check
```

结果写入同目录 `self_check.txt`。
