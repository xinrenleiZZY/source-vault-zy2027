# HCC 3.4 月度报表在线展示 QA 验收报告

- 验收人：qa-dev（QA）
- 验收时间：2026-11-16
- 唯一契约：`docs/HCC-3.4-报表展示契约.md`（回归 3.1/3.2/3.3 行为）
- 写作用域：`tests/`、`README.md`、`docs/`；`server/`、`collector/`、`admin_tray.py`、`server/static/` 实现文件零改动，截图只读未修改

## 1. 验收命令与结果

| 项目 | 命令 | 结果 |
|---|---|---|
| 全量测试 | `python -m pytest -q` | **111 passed, 35 warnings in 23.88s**（wall≈25.7s；0 failed / 0 skipped / 0 xfail） |
| 语法编译 | `python -m compileall -q -x "build\|__pycache__" .` | 通过（55 个 .py，exit 0；排除 `build/`、`__pycache__`） |
| 版本号 | server / agent / admin_tray / profile 默认 / main.py --version / static ?v= | 全部 **3.4.0**（自动化断言，见 §2.1） |

构成：3.1/3.2/3.3 既有 93 条用例全部保持通过 + 3.4 新增 `tests/test_34_report.py` 17 条 + 发布说明更新与 agent 包 sha 确定性回归 1 条（`tests/test_32_manifest.py`）。

## 2. 测试用例清单

### 2.1 版本断言统一 3.4.0
- `tests/test_api.py`：`/api/version` 与注册 `托盘版本`。
- `tests/test_31_features.py`：注册 `托盘版本`、静态资源 `styles.css?v=` / `app.js?v=`。
- `tests/test_31_collector.py`：`profile_store.DEFAULTS["托盘版本"]` 与 `load()` 默认值。
- `tests/test_32_manifest.py`：`REMOTE_VERSION` → 3.4.0；默认发布说明已随 3.4 更新为「3.4 月度报表在线展示 + 自动更新」。
- `tests/test_32_manifest.py` 新增确定性回归 `test_agent_manifest_deterministic_across_app_restarts`：同一 artifacts 目录创建两个独立 app 实例（等价容器重启 / 进程级缓存清空），断言 manifest、sha256/size 与 `/api/source/download` 字节完全一致；并锚定注入 `agent_seed.json` 的固定 ZIP 时间戳 `1980-01-01`（**已修复/已回归**，防止跨重启 sha 漂移）。
- `tests/test_32_updater.py`：`test_all_versions_are_34`（APP_VERSION/agent/admin/profile/main.py --version）。
- `tests/test_33_ui.py`：`test_versions_are_34`、`test_static_assets_and_web_contract_34`（含 UI 组件冒烟版本串）。
- 既有 3.1/3.2/3.3 行为用例（领用档案/配件变更/409 重登/自动更新清单与策略/UI 组件）全部保持绿。

### 2.2 新增 `tests/test_34_report.py`（17 条）
| 分组 | 用例要点 |
|---|---|
| 结构 | `/api/report/preview?month=2026-11` 200；`month/generated_at`（格式断言）/`stats/ledger/months/sections` 齐全；六块 section key 顺序 `summary/departments/master/missing/abnormal/extra`；`headers` 与 `server.config.*_HDR` 逐项一致；`rows` 全部可 `json.dumps`；每块含 `count/empty_message/note`；部门 section 为 `groups` 且每组 headers==`DEPT_HDR` |
| 去重/统计 | 同设备同月两次快照（A：11-05 64GB、11-12 32GB）→ `stats.devices==总表行数==3`，张三行取最新 `采集时间 2026-11-12` + 32GB，旧 64GB 不出现；统计 departments=2、abnormal=1、changes=0；汇总 2 部门 + 合计行（合计=3，备注「统计月份 2026-11」）；部门明细 开发部 2 / IT信息技术部门 1；异常清单含 王五/硬盘健康异常 |
| 禁用设备排除 | FP-RPT-D 赵六先采集后禁用 → 不出现在总表/部门明细/统计中（总表姓名集合仅 张三/李四/王五） |
| **同源**（含台账） | 同一 store/month：preview 与 `build_month_xlsx` 解析结果逐表一致——表名顺序（汇总 + 部门表按部门排序 + 总表/未采集清单/异常设备清单/台账外人员）、表头、行数、单元格（`None→""` 归一）；覆盖汇总/部门明细/总表/未采集/异常/台账外六表 |
| 空态 | 无数据月份（2025-01）：stats 全 0；master/missing/abnormal/extra rows=[]、departments groups=[]；summary 仅「合计」行；xlsx 空态占位行按契约例外校验（本月无未采集人员/本月无异常设备/台账与采集人员完全一致） |
| 台账-正常 | `HCC_LEDGER_PATH` 指向临时 xlsx（姓名/部门/职务/状态/试用）→ `ledger.configured=true/source="env"/include_probation=false/note=""`；missing=孙八（行格式 序号/部门/姓名/设备/备注）、extra=李四+王五；`include_probation=true`（monkeypatch settings）→ 周九进入未采集；`排除名单` json → 孙八排除、missing=0 |
| 台账-异常 | 损坏台账（非 xlsx 字节）→ 接口仍 200、`configured=false`、note 含「台账读取失败」、missing/extra rows=[]；未配置 → `ledger={configured:false,source:"",include_probation:false,note:LEDGER_MISSING_NOTE}`、missing/extra 空且 section note 提示 |
| 月份 | 缺省无 month → 当前月；非法 month 参数化 422（`2026-13/2026-1/abc/2026/11/2026-00/2026-1a/26-11`，detail 含 YYYY-MM）；`/api/report/months` 与 `preview.months` 完全一致、倒序、含 2026-11/2026-10/当前月 |
| 鉴权 | 未登录：preview/months/export 均 401；非授权角色（roles=["user"]）：preview/months 403 且 detail 含「无权」 |
| 静态契约 | `?v=3.4.0`；`#view-reports`、`reportTabs/reportMonth/reportMonths/reportMeta/reportRefreshBtn/exportBtn/reportNote/reportLoading/reportError/reportRetryBtn/reportSection`、5 个 KPI 值 id（`reportKpiDepartments/Devices/Missing/Abnormal/Extra`）、六个 `data-report-tab`、下载 Excel；app.js 含 `/api/report/preview` 与 `/api/export/xlsx` |
| 截图 | `build/screenshots/after/` 下 `web-report-1366x768.png`、`web-report-1920x1080.png`、`web-report-summary/departments/missing/error-1366x768.png` 存在；PIL 校验 1366×768 / 1920×1080 精确尺寸、其余 1366 宽且尺寸合理 |

## 3. 截图与页面验收结论
- 已读取（未修改）报表页截图：`web-report-1366x768.png` 展示统计月份 + 最近月份 chips（2026-11/10/09/08）、「刷新预览 / 下载 Excel」、生成时间与台账状态、5 张 KPI 卡（部门数 3 / 已采集 45 / 未采集 0 / 异常 2 / 台账外 0）、六个 Tab、总表搜索框 + 每页 20/50/100 + 「共 45 条」+ 分页、吸顶表头与表格横向滚动；`web-report-summary-1366x768.png` 展示汇总表（序号/部门/电脑数量/备注 + 合计行「统计月份 2026-11」）。
- 结论：报表页视觉与 3.3 设计语言一致（深色玻璃卡片/品牌绿/表格层次），六表 + KPI + 月份切换 + 搜索分页齐全，**页面在线展示验收通过**；`error-1366x768.png` 覆盖加载失败提示。
- 注意：截图为开发/Lead 用模拟数据渲染（45 台等），自动化测试用独立小数据集验证逻辑；两者不冲突。

## 4. 发现的观察项（均为低危，未改实现）

1. **`stats.changes` 恒为 0**：契约响应示例含 `changes` 字段，实现 `report_stats` 注释「硬件变更数暂未接入 changes 统计，保留字段与前端契约一致」。页面 KPI 未使用该字段，无功能影响；建议后续接入或从契约示例移除。
2. **summary section `count` 口径**：契约示例 `count: 3`（示例行数/设备数），实现为 `len(depts)`（部门数=2）；页面只渲染 rows，无功能影响。建议契约与实现统一口径（或明确 count=部门数）。
3. **extra section `note`**：未配置台账时实现给 `missing` 与 `extra` 都带同一提示 note；契约示例 extra note 为空。页面提示行为可接受，建议契约/实现统一（只在 missing 提示或两处一致）。
4. **`updater.USER_AGENT` 仍为 `HCC-Updater/3.3`**：3.4 客户端代码未改（契约 §0 只要求 agent/admin/profile/main 版本串），不影响服务端清单与自动更新；测试因此未强制断言 USER_AGENT 版本，只断言前缀。如需全版本串统一可顺手改为 3.4。
5. **CSS 头注释仍写「3.3 视觉打磨版」**：3.4 报表页样式沿用该 CSS，注释为历史说明，低危文案，可顺手更新。
6. 台账损坏捕获 `Exception` 较宽，但保证报表接口 200 降级（契约要求），已有测试覆盖。

## 5. 需 Lead 真机/Docker 验证的点

1. **Docker 重建后数据同源**：真实库运行 `/api/report/preview` 与 `/api/export/xlsx`，抽查六表（表名/表头/行数/单元格）一致；确认页面资源 `?v=3.4.0` 已刷新（避免旧缓存）；同时确认 agent 包 `/api/source/version?target=agent` 的 sha256 在容器重启前后保持一致（固定 seed 时间戳已由自动化回归覆盖）。
2. **真实人员台账**：分别用 `HCC_LEDGER_PATH` 与 `settings.json`「台账路径」验证 missing/extra；覆盖「状态=离职」「姓名标黄/试用列」「排除名单 JSON」「台账损坏」「未配置」分支；建议用真实人事台账副本只读验证。
3. **页面人工验收**：1366×768 与 1920×1080 下六表、月份 chips、搜索、分页、横向滚动、空状态、台账提示、加载失败重试；401 跳门户、403 无权限页沿用既有逻辑。
4. **数据边界**：同设备同月多次采集取最新（真机抽查姓名/采集时间/内存）；禁用设备仍采集但报表排除；跨月过滤正确。
5. **升级演练**：3.4.0 安装包（客户端仅版本串）自动更新后托盘/管理端显示 3.4.0，自动更新流程（`tools/e2e_update_drill.py`）仍通过。
6. **打印样式（可选）**：隐藏侧栏/操作区后表格黑白可读。

## 6. 未覆盖/说明
- 未跑 `docker compose`（Lead 负责）；页面视觉仅截图人工核对，未做像素级 diff；未与真实人事台账联调（自动化用临时台账）。
- 自动化验证「页面文案/接口/DOM 不变」，未覆盖浏览器端 JS 交互（搜索/分页/Tab 切换/失败重试）的实际运行行为，建议真机点击验收。
- 未覆盖打印样式与 125%/150% 缩放下的表格表现。

## 7. 最终结论
- 3.4 月度报表在线展示通过全量自动化验收：**111 条用例全部通过（既有 93 + 3.4 报表 17 + 发布说明/sha 确定性回归 1），0 failed / 0 skipped / 0 xfail，23.88s**；`compileall` 55 个 .py 通过；三端版本号统一 3.4.0；页面与 Excel 同源、去重/禁用/异常/台账/月份/鉴权/静态契约均已断言；6 张报表截图齐全；agent 包跨容器重启 sha 确定性（固定 `agent_seed.json` ZIP 时间戳 1980-01-01）已修复且回归覆盖、服务端默认发布说明已更新为 3.4 文案。
- 未发现阻塞级实现缺陷；剩余为需 Lead 在 Docker + 真机 + 真实台账完成的验证项（§5）与 §4 的低危观察项，不影响 3.4 验收与交付。
