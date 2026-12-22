# 测试版 Python 智能排班实现方案

| 项目 | 内容 |
| --- | --- |
| 文档版本 | V1.1 |
| 日期 | 2026-11-27 |
| 阶段 | 基础闭环已实现，等待飞书导入测试 |
| 目标用户 | 人事测试人员、IT 开发人员 |
| 技术方向 | Python 脚本 + JSON 配置 + 飞书兼容 XLSX |
| 上游业务方案 | `方案_V2_综合版.md` V2.2 |
| 当前目标 | 先验证排班规则和飞书文件格式，暂不建设数据库和完整 Web 系统 |

## 1. 方案结论

第一阶段不做数据库、不做登录、不做审批流、不做常驻后端服务，只实现一个可重复运行的 Python 排班程序。

首版链路：

```text
11.27 人员台账
  -> 一次性生成 JSON 草稿
  -> 人工核对 JSON
  -> Python 排班引擎
  -> 规则校验
  -> 飞书兼容 XLSX
  -> 人事导入飞书测试租户
  -> 反馈修改规则
```

核心原则：

1. JSON 是测试阶段的数据源，但不是最终生产数据库。
2. 排班算法只依赖内部领域模型，不依赖 JSON、Excel 或飞书 API。
3. 飞书模板只由导出适配器处理，规则代码中不出现工作表名称、单元格坐标和样式。
4. 同一份 JSON 和同一个月份必须生成完全一致的结果。
5. 未确认规则必须阻止正式导出，不能靠默认值静默通过。
6. 项目从第一天就保留 Repository 接口，后续可以把 JSON 实现替换成数据库实现。
7. 第一阶段先生成飞书导入文件，不直接调用飞书写入接口。

### 1.1 当前实现状态

已完成首轮可运行闭环：

- `attendance_scheduler` Python 包。
- 从 11.27 台账和五份飞书模板生成 JSON 主数据。
- 公司、部门、人员、班次、规则、节假日、调整和模板 JSON。
- 2026-12 排班计算、节假日覆盖和人工调整。
- 飞书兼容 XLSX 的保真复制与单元格写入。
- 校验报告、排班预览、参考差异和文件哈希清单。
- 12 条自动化测试。

2026-12 验证结果：

- 90 名员工完成主数据生成。
- 66 名人员可自动排班。
- 24 名人员在 12 月参考排班中没有有效考勤组，作为警告保留。
- 生成 2,046 个排班日。
- 与五份现有飞书排班逐格比较，2,046 个单元格全部一致。
- 五份兼容文件已成功生成并通过回读校验。

当前仍需人工确认：

- “AB班次轮换”的解释。
- 24 名未分配人员在正式排班中的组别和 UID。
- 仓库特殊、财务值班等尚未形成周期规则的场景。
- 飞书测试租户的实际上传结果。

当前班次分类已按最新口径调整：

- 正常班次：`A班`、`B班`、`仓库班`。
- 特殊班次：`temu班`、`IT部A班`、`JIT值班`、`财务值班`。
- 休息和日期状态：`正常休息`、`调休`、`补班`。

`schedule_group` 只区分 `NORMAL_SHIFT` 和 `SPECIAL_SHIFT`；逐日结果再用 `shift_category` 区分 `NORMAL`、`SPECIAL`、`REST`。

人员身份与模板显示名分开：

- 人员唯一身份使用 `UID + name`。
- `template_name_text` 只用于写入飞书模板 D 列，允许重复和修改。
- 导出按 UID 定位模板行，不使用 `template_name_text` 查找人员。
- `配置.json` 的 `personnel_name_format` 控制展示名格式。
- 可通过 `personnel_name_formats_by_company` 为公司单独覆盖格式。

## 2. 原型范围

### 2.1 本阶段要实现

- 读取公司、部门、人员、班次、规则、节假日和人工调整 JSON。
- 根据 11.27 台账生成或维护人员主数据。
- 生成指定月份每名人员的每日排班。
- 支持办公室 A/B 双周相位。
- 支持仓库基层每周单休。
- 支持仓库管理跟随办公室规则。
- 支持 JIT 独立休息序列。
- 支持财务值班和特殊人员的显式规则。
- 支持法定节假日和调休补班覆盖。
- 支持人工单日调整。
- 生成排班预览、校验报告和差异报告。
- 按公司/考勤组导出飞书兼容 XLSX。
- 对导出文件做结构回读检查。

### 2.2 本阶段不实现

- 数据库。
- 登录和权限系统。
- Web 页面。
- 飞书开放接口直接写入。
- 飞书审批流。
- 调休余额自动核算。
- 薪资计算。
- 消息通知。
- 多实例部署。
- 智能优化排班。

这些能力放到验证通过后的数据库和系统阶段。

## 3. 测试版架构

```mermaid
flowchart LR
    J[JSON 数据源] --> R[Repository]
    R --> E[排班引擎]
    C[规则与日历] --> E
    O[人工调整] --> E
    E --> V[校验器]
    V --> P[排班预览 / 差异报告]
    V --> X[飞书 XLSX 导出器]
    X --> F[飞书测试租户]
```

### 3.1 模块职责

| 模块 | 职责 |
| --- | --- |
| `repository` | 从 JSON 读取并返回领域对象；后续替换为数据库实现 |
| `calendar` | 日期、周序号、节假日、补班日和时间区间 |
| `rules` | A/B 相位、仓库单休、JIT、财务值班和人工调整 |
| `engine` | 逐人逐日计算排班 |
| `validator` | 数据完整性、规则冲突和导出前检查 |
| `exporter` | 复制飞书模板、填充排班、更新 `sheet2` |
| `reporter` | 生成预览、统计、差异和运行报告 |
| `cli` | 提供命令行入口和参数 |

### 3.2 依赖关系

核心领域层只能依赖 Python 标准库和类型模型，不应直接导入 `openpyxl` 或飞书 SDK。

```text
CLI
  -> Application Service
    -> Repository Interface
    -> Schedule Engine
    -> Validator
    -> Exporter Interface

JSON Repository
Database Repository
Feishu XLSX Exporter
Feishu API Exporter
```

这样后续从 JSON 切换到数据库、从 Excel 切换到开放接口时，不需要重写规则算法。

## 4. 推荐技术栈

| 用途 | 建议 |
| --- | --- |
| Python | Python 3.12 |
| 数据模型和校验 | Pydantic 2 |
| XLSX 模板处理 | `openpyxl`，异常模板增加兼容适配器 |
| 测试 | `pytest` |
| 命令行 | `argparse` 或 `Typer` |
| 日期 | Python `datetime.date`，业务时区固定 `Asia/Shanghai` |
| 日志 | 标准库 `logging` |
| 配置 | UTF-8 JSON |

测试版不引入 FastAPI、SQLAlchemy、Redis、Celery 或前端框架。

其中一个飞书模板存在非标准样式节点，`openpyxl` 可能无法直接打开。导出适配器需要支持：

1. 正常模板：直接复制并填充。
2. 异常模板：先由飞书重新导出或人工另存为标准模板。
3. 若仍异常：提供基于 XLSX XML 的保真写入器，只替换单元格值，不重建整个工作簿。

在完成模板兼容验证前，不能宣称支持该模板的自动导出。

## 5. 目录设计

```text
attendance-svc/
  attendance_scheduler/
    __init__.py
    cli.py
    config.py
    models.py
    repository.py
    json_repository.py
    calendar_service.py
    rule_engine.py
    schedule_engine.py
    validator.py
    xlsx_exporter.py
    reporter.py
  data/
    prototype/
      配置.json
      公司.json
      部门.json
      人员.json
      班次.json
      排班规则.json
      节假日.json
      人工调整.json
      导出模板.json
    sample/
      anonymous_people.json
    private/
      README.md
  templates/
    feishu/
      <公司简称>/
        <考勤组>/
          <模板文件>.xlsx
      manifest.json
  outputs/
    2026-12/
      preview/
      xlsx/
      reports/
      manifests/
  tests/
    fixtures/
    test_calendar.py
    test_cycle.py
    test_warehouse.py
    test_jit.py
    test_holiday.py
    test_overrides.py
    test_exporter.py
    test_golden_month.py
```

真实员工数据放在 `data/private/` 时必须被 `.gitignore` 排除。可以提交的测试数据必须去标识化。

## 6. JSON 设计规范

### 6.1 通用规则

- 文件使用 UTF-8，无注释，2 空格缩进。
- 所有文件必须包含 `schema_version`。
- 内部 ID 使用稳定字符串，例如 `EMP_0001`、`C_HUANRONG`。
- 飞书 UID 使用字符串，不能存成 JSON 数字。
- 日期使用 `YYYY-MM-DD`，月份使用 `YYYY-MM`。
- 业务星期使用 `MONDAY` 到 `SUNDAY`。
- 空值使用 `null`，不能使用空字符串代替。
- 规则未确认时使用明确状态，例如 `status: "PENDING"`。
- 不允许用姓名关联人员、公司或班次。

### 6.2 `配置.json`

```json
{
  "schema_version": "1.0",
  "timezone": "Asia/Shanghai",
  "week_start": "MONDAY",
  "cycle_anchor_monday": "2026-12-07",
  "default_mode": "DRY_RUN",
  "output_root": "outputs",
  "template_root": "templates/feishu",
  "strict_validation": true
}
```

`cycle_anchor_monday` 是测试锚点，需在正式测试前由人事确认。

### 6.3 `公司.json`

```json
{
  "schema_version": "1.0",
  "companies": [
    {
      "company_id": "C_EXAMPLE",
      "name": "示例科技有限公司",
      "short_name": "示例",
      "status": "ACTIVE"
    }
  ]
}
```

### 6.4 `部门.json`

```json
{
  "schema_version": "1.0",
  "departments": [
    {
      "department_id": "D_EXAMPLE_IT",
      "company_id": "C_EXAMPLE",
      "name": "IT部",
      "parent_department_id": null,
      "department_path": "示例科技有限公司-IT部",
      "status": "ACTIVE"
    }
  ]
}
```

保存结构化的 `department_path`，导出时仍使用该展示文本，不能临时用英文部门标准名替换。

### 6.5 `人员.json`

```json
{
  "schema_version": "1.0",
  "source_version": "2026-11-27",
  "employees": [
    {
      "employee_id": "EMP_EXAMPLE_001",
      "uid": "0000000000000000001",
      "employee_no": null,
      "name": "张三",
      "company_id": "C_EXAMPLE",
      "department_id": "D_EXAMPLE_IT",
      "company_department_text": "示例科技有限公司-IT部",
      "template_name_text": "张三-IT部A班-示例",
      "source_shift": "A班",
      "actual_shift_category": "A班",
      "rule_profile": "OFFICE_A",
      "fixed_shift_code": "A_SHIFT",
      "status": "ACTIVE",
      "effective_from": "2026-12-01",
      "effective_to": null
    }
  ]
}
```

要求：

- `employee_id` 与 `uid` 均唯一。
- `uid` 必填后才能导出，缺少时可生成内部预览但不可正式导出。
- 每人只有一个有效公司。
- 每人只有一个有效规则档。
- `template_name_text` 原样用于飞书文件，不能根据姓名重新拼接。
- `actual_shift_category = "特殊班次"` 时，必须同时配置具体规则和具体模板班次。

### 6.6 `班次.json`

```json
{
  "schema_version": "1.0",
  "shifts": [
    {
      "shift_code": "A_SHIFT",
      "template_name": "A班",
      "display_name": "A班",
      "start_time": "08:45",
      "end_time": "18:00",
      "break_ranges": [
        {
          "start_time": "12:00",
          "end_time": "13:30"
        }
      ],
      "cross_day": false,
      "is_rest": false,
      "flexible": false,
      "scopes": ["OFFICE", "WAREHOUSE_MANAGEMENT"]
    },
    {
      "shift_code": "REST",
      "template_name": "休息",
      "display_name": "休息",
      "cross_day": false,
      "is_rest": true,
      "scopes": ["ALL"]
    }
  ]
}
```

班次差异不仅可能是时间差异，也可能是导出名称差异。内部 `shift_code` 与模板 `template_name` 必须分开。

### 6.7 `排班规则.json`

```json
{
  "schema_version": "1.0",
  "week_pattern": {
    "week_start": "MONDAY",
    "anchor_monday": "2026-12-07",
    "week_types": ["DOUBLE_REST_WEEK", "SINGLE_REST_WEEK"]
  },
  "rule_profiles": [
    {
      "profile_code": "OFFICE_A",
      "mode": "OFFICE_CYCLE",
      "attendance_group_type": "OFFICE",
      "fixed_shift_code": "A_SHIFT",
      "shift_rotation": "FIXED",
      "phase_offset": 1,
      "sunday": "REST",
      "saturday_rule": "REST_ON_DOUBLE_REST_WEEK"
    },
    {
      "profile_code": "OFFICE_B",
      "mode": "OFFICE_CYCLE",
      "attendance_group_type": "OFFICE",
      "fixed_shift_code": "B_SHIFT",
      "shift_rotation": "FIXED",
      "phase_offset": 0,
      "sunday": "REST",
      "saturday_rule": "REST_ON_DOUBLE_REST_WEEK"
    },
    {
      "profile_code": "WAREHOUSE_FLOOR",
      "mode": "WEEKLY_REST",
      "attendance_group_type": "WAREHOUSE_BASIC",
      "fixed_shift_code": "WAREHOUSE_SHIFT",
      "rest_weekday": "SUNDAY"
    },
    {
      "profile_code": "JIT_A",
      "mode": "EXPLICIT_REST_DATES",
      "attendance_group_type": "OFFICE",
      "fixed_shift_code": "JIT_DUTY_SHIFT",
      "rest_rule_reference": "JIT_REST_SEQUENCE_A"
    },
    {
      "profile_code": "FINANCE_DUTY",
      "mode": "EXPLICIT_REST_DATES",
      "attendance_group_type": "OFFICE",
      "fixed_shift_code": "FINANCE_DUTY_SHIFT",
      "rest_rule_reference": "FINANCE_REST_SEQUENCE"
    }
  ],
  "special_pending": []
}
```

测试锚点推导结果：

```text
2026-12 样本中：
OFFICE_A phase_offset = 1
OFFICE_B phase_offset = 0
is_double_rest_week = ((week_index + phase_offset) % 2 == 0)
```

该结果需要与人事确认。若 D12 确认“AB班次轮换”表示个人轮换，则新增 `shift_rotation = ROTATING`，不能在现有固定模式上隐式改变。

### 6.8 `节假日.json`

```json
{
  "schema_version": "1.0",
  "calendar_version": "TEST-2026-12",
  "days": [
    {
      "date": "2026-12-08",
      "day_type": "STATUTORY_HOLIDAY",
      "name": "测试节假日",
      "applies_to": ["ALL"]
    },
    {
      "date": "2026-12-12",
      "day_type": "MAKEUP_WORKDAY",
      "name": "测试补班日",
      "applies_to": ["ALL"]
    }
  ]
}
```

上面的日期只用于测试，不是对真实法定节假日的声明。生产数据必须从正式年度日历导入。

### 6.9 `人工调整.json`

```json
{
  "schema_version": "1.0",
  "overrides": [
    {
      "override_id": "OVR_202612_001",
      "employee_id": "EMP_EXAMPLE_001",
      "date_from": "2026-12-12",
      "date_to": "2026-12-12",
      "target_shift_code": "REST",
      "reason": "测试人工换休",
      "status": "APPROVED",
      "created_by": "TEST_HR",
      "created_at": "2026-11-27T10:00:00+08:00"
    }
  ]
}
```

只有 `APPROVED` 状态的调整参与计算。调整不能直接修改人员规则。

### 6.10 `导出模板.json`

```json
{
  "schema_version": "1.0",
  "templates": [
    {
      "template_id": "TPL_EXAMPLE_OFFICE_V1",
      "company_id": "C_EXAMPLE",
      "attendance_group_type": "OFFICE",
      "template_path": "templates/feishu/示例/办公室/办公室排班表.xlsx",
      "template_sha256": "<FILE_HASH>",
      "main_sheet": "排班表",
      "dictionary_sheet": "sheet2",
      "title_cell": "A1",
      "shift_info_cell": "A3",
      "header_row": 4,
      "data_start_row": 5,
      "metadata_columns": {
        "uid": "A",
        "department": "B",
        "employee_no": "C",
        "name": "D"
      },
      "date_start_column": "E",
      "not_in_group_strategy": "BLANK_PRESERVE_ROW",
      "allowed_values_range": "sheet2!A2:A5"
    }
  ]
}
```

不能通过同一条固定坐标假设覆盖所有模板。每个模板必须有独立的布局清单。

## 7. 排班核心模型

每日结果至少包含：

```json
{
  "employee_id": "EMP_EXAMPLE_001",
  "work_date": "2026-12-12",
  "company_id": "C_EXAMPLE",
  "attendance_group_type": "OFFICE",
  "rule_profile": "OFFICE_A",
  "shift_code": "A_SHIFT",
  "cell_state": "SHIFT",
  "week_type": "SINGLE_REST_WEEK",
  "day_source": "BASE_RULE",
  "holiday_code": null,
  "override_id": null,
  "export_value": "A班",
  "is_valid": true
}
```

`cell_state` 只允许：

| 值 | 含义 | 飞书模板表现 |
| --- | --- | --- |
| `SHIFT` | 上班 | 写具体班次 |
| `REST` | 已排休息 | 写“休息” |
| `NOT_IN_GROUP` | 员工不在当前考勤组 | 保持空白灰色 |
| `ERROR` | 无法计算 | 不生成正式文件 |

“休息”和“不在组”必须严格区分。

## 8. 排班算法

### 8.1 计算顺序

```text
1. 校验公司和人员主数据
2. 确定员工在当前日期有效的规则档
3. 计算基础排班
4. 应用法定节假日或补班日
5. 应用已批准人工调整
6. 校验仓库周休息
7. 将内部班次代码转换为模板显示值
8. 生成每日结果
```

### 8.2 办公室 A/B

```python
def office_shift(profile, d):
    if d.weekday() == 6:  # 周日
        return REST
    if d.weekday() == 5:  # 周六
        if is_double_rest_week(d, profile.phase_offset):
            return REST
        return profile.fixed_shift
    return profile.fixed_shift
```

相位函数：

```python
def week_index(d, anchor_monday):
    monday = d - timedelta(days=d.weekday())
    return (monday - anchor_monday).days // 7

def is_double_rest_week(d, phase_offset):
    return (week_index(d, ANCHOR_MONDAY) + phase_offset) % 2 == 0
```

### 8.3 仓库基层

```python
def warehouse_shift(profile, d):
    return REST if d.weekday() == profile.rest_weekday else profile.fixed_shift
```

每个普通自然周必须校验 6 个工作日和 1 个休息日。

### 8.4 JIT 和财务值班

JIT 和财务值班使用显式休息日期或可重复序列，不能通过“固定周几”硬编码。

测试版可以先支持：

- 固定日期列表。
- 14 天或 28 天重复序列。
- 每月人工调整覆盖。

### 8.5 节假日与补班

优先级：

```text
已批准节假日值班
  > 法定节假日休息
  > 已批准人工调整
  > 调休补班
  > 基础规则
```

节假日只覆盖当天，不改变周序号和下一周相位。

## 9. 校验规则

### 9.1 数据错误

| 编号 | 校验 |
| --- | --- |
| E001 | JSON 不符合 schema |
| E002 | ID 重复 |
| E003 | 引用的公司、部门、人员、班次或规则不存在 |
| E004 | 员工没有有效公司或规则档 |
| E005 | 员工在同一时点属于多个公司或考勤组 |
| E006 | 导出前 UID 为空或重复 |
| E007 | 日期无效或不是连续整月 |
| E008 | 模板允许班次中没有目标班次 |
| E009 | `特殊班次` 未映射到具体规则或班次 |
| E010 | 模板结构、表头或工作表与清单不一致 |

### 9.2 规则警告和阻断

| 编号 | 校验 |
| --- | --- |
| E101 | 办公室 A/B 相位未配置 |
| E102 | 仓库基层普通周不是 6 工 1 休 |
| E103 | 仓库补班周出现 7 天连续出勤且无补休 |
| E104 | JIT 每周休息日不符合配置 |
| E105 | 法定节假日与补班日冲突 |
| E106 | 人工调整与节假日硬规则冲突 |
| E107 | 离职日期之后仍生成排班 |
| E108 | 排班值不是目标模板允许值 |

任何 `E` 级错误都阻止正式导出。`DRY_RUN` 可以继续生成内部预览，但不能生成“可导入”文件。

## 10. 飞书 XLSX 导出设计

### 10.1 导出流程

```text
读取模板清单
  -> 校验模板哈希和结构
  -> 复制模板
  -> 写入标题和班次说明
  -> 生成当月日期表头
  -> 写入人员和每日排班
  -> 处理不在组人员的空白灰色单元格
  -> 更新 sheet2
  -> 保存到 outputs
  -> 再次打开并回读
  -> 校验 UID、日期、班次值和结构
  -> 写入 manifest
```

### 10.2 文件命名

建议：

```text
<公司简称>_<考勤组类型>_<YYYYMM>_v<序号>.xlsx
```

例如：

```text
桓荣_办公室_202612_v1.xlsx
森旭达_仓库基层_202612_v1.xlsx
```

最终文件名规则可由人事调整，但必须唯一且可追溯。

### 10.3 输出目录

```text
outputs/2026-12/
  preview/
    排班预览.csv
    排班预览.json
  xlsx/
    <公司>/<考勤组>/<文件>.xlsx
  reports/
    validation_report.json
    validation_summary.md
    compare_with_reference.csv
  manifests/
    run_manifest.json
```

## 11. 命令行设计

### 11.1 校验数据

```powershell
python -m attendance_scheduler validate --month 2026-12
```

输出：

- JSON 结构错误。
- 缺失引用。
- 人员未映射。
- 特殊班次未确认。
- 模板结构错误。

### 11.2 生成预览

```powershell
python -m attendance_scheduler generate --month 2026-12 --mode dry-run
```

输出预览 CSV、JSON 和规则校验报告，不生成用于飞书导入的文件。

### 11.3 导出飞书文件

```powershell
python -m attendance_scheduler export --month 2026-12 --company 桓荣 --group 办公室
```

默认不允许覆盖已有文件。显式覆盖需要参数：

```powershell
python -m attendance_scheduler export --month 2026-12 --force
```

### 11.4 与现有 12 月人工排班比较

```powershell
python -m attendance_scheduler compare `
  --generated outputs/2026-12/preview `
  --reference data/raw/飞书12月多公司主体排班
```

输出逐人逐日差异，区分：

- 规则差异。
- 特殊人员差异。
- 模板空白差异。
- 参考文件中作废行差异。

### 11.5 一键测试

```powershell
python -m attendance_scheduler run --month 2026-12 --mode dry-run --fail-on-error
```

## 12. 测试设计

### 12.1 测试层级

| 层级 | 验证内容 |
| --- | --- |
| 单元测试 | 周序号、A/B 相位、单休、节假日、调整优先级 |
| 集成测试 | JSON 加载、规则计算、导出、回读 |
| 黄金样例 | 2026 年 12 月已知模式 |
| 模板兼容测试 | 五份真实飞书模板 |
| 飞书验收 | 在飞书测试租户上传文件并检查排班 |

### 12.2 黄金用例

| 编号 | 用例 | 预期 |
| --- | --- | --- |
| T01 | A 班 2026-12-05 周六 | 休息 |
| T02 | A 班 2026-12-12 周六 | 上班 |
| T03 | B 班 2026-12-05 周六 | 上班 |
| T04 | B 班 2026-12-12 周六 | 休息 |
| T05 | 跨年 2026-12-31 到 2027-01-01 | 相位连续 |
| T06 | 仓库基层普通周 | 6 工 1 休 |
| T07 | 仓库基层补班周 | 不出现未处理的 7 天出勤 |
| T08 | JIT 周日和隔周周一休息 | 与人工样例一致 |
| T09 | JIT 周六和隔周周五休息 | 与人工样例一致 |
| T10 | 特殊班次未映射 | 阻止正式导出 |
| T11 | 人工将上班日改为休息 | 结果覆盖基础规则 |
| T12 | 人工调整在重算后 | 仍然保留 |
| T13 | 跨 30 天、31 天、28 天月份 | 日期列完全正确 |
| T14 | UID 为长数字 | 保持文本 |
| T15 | 非本组员工 | 空白灰色，不写“休息” |
| T16 | 飞书模板 `sheet2` 不含目标班次 | 阻止导出 |
| T17 | 两次相同输入运行 | 输出内容一致 |
| T18 | 模板结构变化 | 指纹或结构校验失败 |

### 12.3 测试通过标准

- 所有数据文件通过 schema 校验。
- 90 人、5 家公司、16 个公司部门组合完全加载。
- 标准 A/B、仓库基层人员排班与 12 月样例一致。
- JIT、财务和仓库特殊人员的差异被准确列出。
- 生成的 XLSX 至少有一份办公室和一份仓库模板成功导入飞书测试租户。
- 文件中的 UID、表头、日期、班次值和空白语义与模板一致。
- 相同输入生成结果完全一致。
- 未确认规则无法被静默忽略。

## 13. 差异对比与人工验收

测试阶段必须保留“系统计算结果”和“人事现有 12 月排班”两份数据。

差异表字段：

```text
公司、部门、UID、姓名、考勤组、日期、
系统班次、参考班次、差异类型、规则来源、是否允许差异、备注
```

差异类型：

- `MATCH`
- `RULE_DIFF`
- `SPECIAL_PENDING`
- `NOT_IN_GROUP`
- `VOID_REFERENCE`
- `MISSING_REFERENCE`
- `MISSING_GENERATED`

验收时由人事逐项处理，不自动把参考文件中的错误当作正确规则。

## 14. 日志和可追溯性

每次运行生成：

```text
run_id
started_at
finished_at
month
input_files
input_hashes
rule_version
calendar_version
template_versions
generated_assignments
error_count
warning_count
output_files
output_hashes
```

程序日志不输出完整员工信息，只输出员工 ID、日期、错误码和文件名。

## 15. JSON 转数据库

### 15.1 保持不变的边界

数据库迁移时保持以下代码不变：

- `ScheduleEngine`
- `RuleResolver`
- `CalendarService`
- `Validator`
- `FeishuXlsxExporter`

只替换 Repository：

```python
class Repository(Protocol):
    def list_employees(self, company_id: str | None = None): ...
    def get_rule_profile(self, employee_id: str, work_date: date): ...
    def list_shifts(self): ...
    def get_calendar_days(self, month: str): ...
    def list_overrides(self, month: str): ...
```

### 15.2 数据库核心表

- `companies`
- `departments`
- `employees`
- `employee_org_assignments`
- `employee_rule_profiles`
- `rule_profiles`
- `shifts`
- `calendar_versions`
- `calendar_days`
- `manual_overrides`
- `schedule_runs`
- `schedule_assignments`
- `export_templates`
- `schedule_exports`
- `audit_logs`

### 15.3 迁移步骤

1. 冻结 JSON schema 版本。
2. 建立数据库表。
3. 编写 `db_repository.py`，保持 Repository 接口一致。
4. 将 JSON 数据导入数据库。
5. 对同一月份同时运行 JSON 版和数据库版。
6. 比较每日排班、错误码和导出文件哈希。
7. 确认一致后，把数据库设为默认数据源。
8. JSON 保留为测试 fixture、初始化种子和灾备导出格式。

### 15.4 迁移门禁

- 90 人、5 家公司、班次和规则数量一致。
- 所有 UID 映射一致。
- 同一月份的排班结果 100% 一致。
- 导出文件的内容一致。
- 错误和警告数量一致。

## 16. 从脚本升级到系统

测试通过后，按以下顺序升级：

1. 保留现有 Python 排班核心和 CLI。
2. 增加 FastAPI 服务，封装同一套领域逻辑。
3. 增加 Web 排班矩阵和导出页。
4. 增加数据库 Repository。
5. 增加用户身份和企业权限。
6. 增加定时任务、版本锁定和审批。
7. 增加飞书 API 直写适配器。
8. 保留 XLSX 导出作为回滚通道。

系统阶段不应复制一套新的排班算法。

## 17. 实施计划

### 17.1 第一阶段：规则与数据

预计 2 至 3 人日：

- 建立目录和 Python 包。
- 定义 JSON schema 和领域模型。
- 从 11.27 台账生成候选 JSON。
- 加入人工确认清单。

### 17.2 第二阶段：排班引擎

预计 3 至 4 人日：

- 实现日期和双周相位。
- 实现 A/B、仓库单休、JIT 和节假日。
- 实现人工调整。
- 实现校验器。

### 17.3 第三阶段：导出与对比

预计 3 至 4 人日：

- 实现模板读取和写入。
- 实现 `sheet2` 和日期表头更新。
- 实现回读校验。
- 实现 12 月差异报告。

### 17.4 第四阶段：测试交付

预计 2 至 3 人日：

- 完成黄金用例。
- 导出办公室和仓库样例。
- 由人事在飞书测试租户导入。
- 记录差异并调整规则。

原型验证总工期约 2 至 3 周，不含后续 UI 和数据库开发。

## 18. 需要人事确认的事项

在脚本开始生成正式测试文件前，需要确认：

1. `cycle_anchor_monday = 2026-12-07` 是否有效。
2. A 班 `phase_offset = 1`、B 班 `phase_offset = 0` 是否符合正式规则。
3. “AB班次轮换”是否指个人轮换；首版默认按每人固定 A/B、人群相位相反。
4. 5 名“特殊班次”人员分别使用哪套规则和哪个具体模板班次。
5. JIT 两种轮休序列是否按 12 月样本延续。
6. 仓库基层是否全部周日休息。
7. 节假日和补班的正式测试日期。
8. 10 月或 11 月是否可作为跨月回归样本。

## 19. 首轮测试建议

第一轮不要直接处理全部公司。建议顺序：

1. 用 1 名 A 班、1 名 B 班、1 名仓库基层和 1 名 JIT 人员建立匿名 fixture。
2. 跑通一个月，人工检查 31 天。
3. 用桓荣 32 人验证办公室 A/B。
4. 用森旭达 11 人验证仓库单休和仓库管理。
5. 用旭聿验证 JIT、temu 和特殊班次阻断。
6. 最后导入全部 5 家公司、90 人。

这样可以把算法错误和飞书模板错误分开定位。
