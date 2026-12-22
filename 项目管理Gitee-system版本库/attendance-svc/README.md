# 人事考勤系统

当前版本包含独立 Next.js Web、FastAPI 业务服务、PostgreSQL 和滚动排班调度器；JSON 与 Python CLI 保留为排班引擎原型和回归基准。

系统采用独立 Next.js Web、FastAPI 服务和 PostgreSQL，仅通过 40.194 门户完成 SSO 与权限接入。正式开发方案见 [人事考勤系统开发方案.md](docs/design/人事考勤系统开发方案.md)。

系统视觉、双主题和排班日历设计见 [系统风格与主题定制方案.md](docs/design/系统风格与主题定制方案.md)。

可运行后端服务说明见 [人事考勤服务开发说明.md](docs/operations/人事考勤服务开发说明.md)。

当前容器、数据库和局域网验收状态见 [人事考勤系统落地状态.md](docs/operations/人事考勤系统落地状态.md)。

正式 SSO、应用注册、RBAC 和 DS 接入结果见 [门户正式接入说明.md](docs/operations/门户正式接入说明.md)。

飞书智能排班 API 测试范围见 [飞书智能排班API测试类目.md](docs/reference/飞书智能排班API测试类目.md)，
本轮只读测试结果见 [飞书T0-T4只读测试报告_20261205.md](docs/reports/飞书T0-T4只读测试报告_20261205.md)。

多公司机器人身份隔离方案见 [多机器人身份获取器设计方案.md](docs/design/多机器人身份获取器设计方案.md)。

日历覆盖范围、跨公司同步和时间轴总览见
[日历覆盖范围与同步总览实现报告_20261205.md](docs/reports/日历覆盖范围与同步总览实现报告_20261205.md)。

企业级优化实施任务和审批条件见 [企业级优化实施任务.md](docs/operations/企业级优化实施任务.md)。

## 系统启动

```powershell
if (-not (Test-Path deploy\.env)) {
  Copy-Item deploy\.env.example deploy\.env
}
# 填写 ATTENDANCE_DB_PASSWORD 和 HR_ATTENDANCE_SERVICE_TOKEN
docker compose -f deploy\compose.yaml up -d --build
```

访问：

```text
http://192.168.0.193:7800
```

浏览器只通过 Web `7800` 访问。API 和 PostgreSQL 不映射宿主机端口，只能通过
`attendance-network` 被 Web 和 API 容器访问。缺少数据库密码或服务 Token 时，
Compose 和业务服务都会拒绝启动。

数据库迁移和备份：

```powershell
docker compose -f deploy\compose.yaml --profile tools run --rm migrate
.\deploy\scripts\backup.ps1
.\deploy\scripts\restore-test.ps1 -BackupPath .\backups\daily\<file>.dump
```

完整部署使用 `.\deploy\scripts\deploy.ps1`。开发阶段不构建 wheel，
本地依赖通过 `uv sync --locked --no-install-project` 安装。

## 排班引擎原型

```powershell
uv sync --frozen --no-install-project
$env:PYTHONPATH = (Resolve-Path src)
$python = ".\.venv\Scripts\python.exe"
& $python -m attendance_scheduler bootstrap --force
& $python -m attendance_scheduler validate
& $python -m attendance_scheduler generate --month 2026-12
& $python -m attendance_scheduler compare --month 2026-12 --fail-on-error
& $python -m attendance_scheduler export --month 2026-12 --force --fail-on-error
& $python -m pytest
& $python -m pytest -m private
```

运行后主要输出：

```text
data/raw/                            真实台账与飞书排班模板（Git 忽略）
data/private/prototype/              JSON 主数据与规则
outputs/2026-12/preview/             排班预览 CSV/JSON
outputs/2026-12/reports/             校验及参考排班差异
outputs/2026-12/xlsx/                飞书兼容排班表
outputs/2026-12/manifests/           运行版本信息
```

## 当前数据结果

从 2026-11-27 台账和五份 12 月飞书排班文件生成：

- 5 家公司。
- 16 个公司部门组合。
- 90 名员工。
- 66 名人员可自动排班。
- 24 名人员在 12 月参考文件中没有有效考勤组，列为警告。
- 5 个飞书模板。
- 2026 年 12 月生成 2,046 个排班日。
- 与五份现有 12 月排班逐格比较，匹配 2,046 个单元格，差异 0。
- 可排班人员中：正常班次 63 人、特殊班次 3 人。

临时接口测试人员配置在 `配置.json` 的 `test_employee_ids` 中。当前登记：

- `EMP_1BA398DD09`：钟正洋-IT部B班-桓荣。

当前班次分类口径：

- 正常班次：`A班`、`B班`、`仓库班`。
- 特殊班次：`temu班`、`IT部A班`、`JIT值班`、`财务值班`。
- 休息和日期状态：`正常休息`、`调休`、`补班`。

排班预览字段：

| 字段 | 含义 |
| --- | --- |
| `employee_id` | 系统内部员工 ID，不使用姓名生成 |
| `uid` | 飞书员工 UID，模板匹配的稳定键 |
| `open_id` | 小汇助手应用下的飞书 open_id，用于联系人姓名接口 |
| `feishu_user_id` | 飞书姓名接口返回的 user_id；当前查询类型为 open_id |
| `feishu_user_id_type` | `feishu_user_id` 的 ID 类型 |
| `name` | 员工姓名 |
| `template_name_text` | 写入飞书模板 D 列的可变展示名称，不用于身份匹配 |
| `company` | 内部公司代码 |
| `department` | 公司-部门展示路径 |
| `template_id` | 该员工写入的飞书排班模板 |
| `attendance_group_type` | 飞书模板类型，目前为 `OFFICE` 或 `WAREHOUSE` |
| `schedule_group` | `NORMAL_SHIFT` 正常班次或 `SPECIAL_SHIFT` 特殊班次 |
| `rule_profile` | 用于计算休息日的具体规则档 |
| `date` | 排班业务日期 |
| `week_type` | 双休周、单休周或空值 |
| `cell_state` | `SHIFT` 上班、`REST` 休息、`NOT_IN_GROUP` 不在组、`ERROR` 错误 |
| `shift_code` | 内部班次代码 |
| `shift_category` | `NORMAL` 正常班次、`SPECIAL` 特殊班次、`REST` 休息状态 |
| `shift_display_name` | 业务展示名，例如 `仓库班`、`temu班`、`正常休息`、`调休` |
| `export_value` | 实际写入飞书的文本，如 `A班`、`仓库`、`休息` |
| `day_source` | 该结果来自基础规则、节假日、补班或人工调整 |
| `holiday` | 命中的节假日或补班名称 |
| `override_id` | 人工调整记录 ID |

## JSON 数据

`bootstrap` 会生成：

- `配置.json`
- `公司.json`
- `部门.json`
- `人员.json`
- `班次.json`
- `排班规则.json`
- `节假日.json`
- `人工调整.json`
- `导出模板.json`
- `数据源清单.json`

飞书人员展示名可以在 `配置.json` 中配置：

```json
{
  "personnel_name_format": "{name}-{shift_display}-{company_short}",
  "personnel_name_formats_by_company": {}
}
```

可用占位符：

```text
name
uid
employee_no
company
company_short
department
department_short
source_shift
actual_shift
shift_code
shift_display
```

人员身份使用 `UID + 姓名`，模板展示名可以修改且允许重复。导出时按模板 UID 定位人员行，再重新填写 `template_name_text`。

姓名同步会新增或更新独立的 `open_id` 字段，并刷新 `template_name_text`。默认不覆盖模板 `uid`，避免现有飞书模板人员行失配；只有明确开启 `update_template_uid_from_open_id` 后才会用 open_id 替换模板 UID。

`data/private/` 包含真实员工数据，已被 `.gitignore` 排除。

普通测试默认排除 `private` marker。真实台账回归必须显式执行
`python -m pytest -m private`，数据缺失时测试失败而不是跳过。

## 当前限制

- 已在正式飞书租户完成考勤组成员增删、临时班次增删改查、单日排班写入和清空验证。
- “AB班次轮换”仍按“每人固定 A/B、人群双周相位相反”实现。
- 24 名未出现在 12 月有效排班中的员工需要补充考勤组和 UID。
- 仓库特殊、财务值班等尚未形成正式周期规则的场景使用 `PENDING_RULE` 阻断。
- 当前只替换模板中的日期和排班单元格，不自动增加或删除人员行。
- 飞书 API 单条和单日写入已验证；全量只读链路已验证，批量写入、失败重试、审计和回滚服务尚未产品化。
- 独立 Web、FastAPI 和 PostgreSQL 已实现。
- 局域网开发入口：`http://192.168.0.193:7800`。

## 员工姓名同步区块

40.194 公司系统负责群卡片和 open_id 采集，本项目通过独立模块拉取员工 open_id 并刷新飞书姓名。

已接入正式地址：

```text
http://192.168.40.194:16692/api/feishu/identity/employees
```

鉴权头：

```text
X-API-Token: <COMPANY_IDENTITY_API_TOKEN>
```

先配置环境变量：

```powershell
$env:COMPANY_IDENTITY_API_TOKEN = "<company-api-token>"
$env:FEISHU_IDENTITY_APP_ID = "<feishu-app-id>"
$env:FEISHU_IDENTITY_APP_SECRET = "<feishu-app-secret>"
```

只预览：

```powershell
& $python -m feishu_identity sync --dry-run
```

确认后更新 `人员.json`：

```powershell
& $python -m feishu_identity sync --apply
```

配置位于 [config/feishu_identity.json](config/feishu_identity.json)，接口说明见 [员工姓名同步功能区块设计方案.md](docs/design/员工姓名同步功能区块设计方案.md)。

2026-11-27 首次联调结果：

- 公司身份 API 返回 6 条 `VERIFIED` 身份。
- 6 条身份全部匹配到本地员工。
- 小汇助手已开通 `contact:user.basic_profile:readonly`。
- 6 人的真实 `i18n_name.zh_cn` 已从飞书 `basic_batch` 获取。
- 6 人的 `open_id`、`feishu_user_id`、`feishu_user_id_type` 和 `template_name_text` 已更新。
- 模板 UID 保持原值，未影响飞书模板人员行。
- 飞书返回的“恒荣”等原文按原样保留，不自动纠正。
- 普通测试 129 条通过，私有台账回归 2 条通过。

飞书 API 接口区：

```powershell
& $python -m feishu_api apps
& $python -m feishu_api attendance groups --app scheduler
& $python -m feishu_api attendance shifts --app scheduler
```

当前考勤接口已验证：

```text
考勤组：办公室考勤
班次：A班、B班、IT部A班、默认班次
```

业务层 `AttendanceApi` 只开放考勤组、成员、班次和排班查询，以及一个 `add_schedule` 排班新增入口。考勤组增删改、班次增删改和排班物理删除不进入正式业务调用链。底层 `AttendanceEndpoints` 仅用于接口联调、单测和运维诊断。

排班引擎支持固定单双休、指定星期休息、14天大小周、任意 N 天循环、相反相位、公司特殊日期、法定节假日、调休补班、员工规则有效期和人工调整审计。

多租户只读同步、人员组别补齐、规则绑定和月度排班预览的设计见 [多租户考勤排班规则设计.md](docs/design/多租户考勤排班规则设计.md)。

五家公司的正式考勤机器人已登记，桓荣使用“人事年假合同提醒”，
“定时任务触发（新）”仅保留为开发机器人。当前尚未触发飞书业务测试。

## 架构边界

排班计算、校验和导出已经分层：

```text
JSON Repository
  -> ScheduleEngine
  -> Validator
  -> Raw XLSX Template Exporter
  -> Feishu compatible files
```

后续切换 PostgreSQL 时替换 Repository；升级为 Web 系统时复用排班引擎、校验器和导出器。
