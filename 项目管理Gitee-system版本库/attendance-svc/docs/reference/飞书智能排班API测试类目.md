# 飞书智能排班 API 测试类目

更新时间：2026-12-05

## 1. 当前接入边界

五家公司分别使用独立飞书应用，禁止跨公司复用机器人：

| 公司 | App ID | Secret 环境变量 | 连接器 |
| --- | --- | --- | --- |
| 广州桓荣科技有限公司 | `cli_aa7831f43a381cf5` | `FEISHU_HR_REMINDER_APP_SECRET` | `huanrong_attendance_bot` |
| 广州久昇电子商务科技有限公司 | `cli_aa7107f0e5385d3f` | `FEISHU_JIUSHENG_ATTENDANCE_APP_SECRET` | `jiusheng_attendance_bot` |
| 广州旭聿贸易有限公司 | `cli_aa7104336f381c0d` | `FEISHU_XUYU_ATTENDANCE_APP_SECRET` | `xuyu_attendance_bot` |
| 广州久辉国际贸易有限公司 | `cli_aa710b1a97785c04` | `FEISHU_JIUHUI_ATTENDANCE_APP_SECRET` | `jiuhui_attendance_bot` |
| 广州森旭达供应链有限公司 | `cli_aa7107792ef89cf5` | `FEISHU_SENXUDA_ATTENDANCE_APP_SECRET` | `senxuda_attendance_bot` |

`定时任务触发（新）` 保留为开发机器人，不绑定正式公司。

## 2. 智能排班必须的 API

### T0 应用与权限连通

| 类目 | API | 用途 | 风险 |
| --- | --- | --- | --- |
| 获取 tenant token | `POST /open-apis/auth/v3/tenant_access_token/internal` | 验证 App ID/Secret，并确认租户范围 | 只读 |
| 权限探测 | 调用轻量考勤查询接口 | 检查 `attendance:rule:readonly`、`attendance:task:readonly`、通讯录权限 | 只读 |

### T1 考勤基础资料

| 类目 | API | 用途 | 风险 |
| --- | --- | --- | --- |
| 考勤组列表 | `GET /open-apis/attendance/v1/groups` | 发现办公室、仓库基层、仓库管理等考勤组 | 只读 |
| 考勤组详情 | `GET /open-apis/attendance/v1/groups/:group_id` | 读取考勤组规则和配置 | 只读 |
| 组内成员 | `GET /open-apis/attendance/v1/groups/:group_id/list_user` | 建立人员与考勤组关系 | 只读 |
| 班次列表 | `GET /open-apis/attendance/v1/shifts` | 发现 A班、B班、仓库班、特殊班次 | 只读 |
| 班次详情 | `GET /open-apis/attendance/v1/shifts/:shift_id` | 获取上下班、午休、弹性、打卡规则 | 只读 |
| 员工姓名 | `POST /open-apis/contact/v3/users/basic_batch` | 使用 `user_id/open_id` 获取真实姓名 | 只读 |

### T2 现有排班读取

| 类目 | API | 用途 | 风险 |
| --- | --- | --- | --- |
| 查询排班表 | `POST /open-apis/attendance/v1/user_daily_shifts/query` | 核对飞书现有排班、生成差异和导入前预览 | 只读 |

查询应覆盖：

- 指定公司、月份、考勤组和人员。
- 工作日与休息日。
- 班次 ID 与班次名称。
- 分页完整性。
- API 返回与本地月度排班逐格对照。

## 3. 智能排班必须的写入 API

### T3 正式排班写入

| 类目 | API | 用途 | 风险 |
| --- | --- | --- | --- |
| 创建或修改排班 | `POST /open-apis/attendance/v1/user_daily_shifts/batch_create` | 将本地智能排班导入飞书 | 写操作 |

验收必须使用专门测试人员和测试日期，先验证：

1. 单员工单日新增。
2. 单员工连续日期写入。
3. 多人小批量写入。
4. 重复执行幂等性。
5. 部分失败时能否定位人员、日期、班次和错误码。
6. 写后查询结果与请求一致。
7. 重新生成排班不会误改其他人员。

该接口是当前阶段唯一允许进入正式业务链的飞书写操作。

### T4 临时排班

| 类目 | API | 用途 | 风险 |
| --- | --- | --- | --- |
| 临时排班 | `POST /open-apis/attendance/v1/user_daily_shifts/batch_create_temp` | 人工调整、JIT 临时值班、借调 | 写操作 |

建议在正式批量排班稳定后再测试。该接口只用于人工例外，不替代长期周期规则。

## 4. 排班完成后的考勤数据 API

以下接口不属于智能排班生成的核心链路，属于后续“考勤数据”阶段：

| 类目 | API | 用途 |
| --- | --- | --- |
| 打卡结果 | `POST /open-apis/attendance/v1/user_tasks/query` | 每日出勤结果、迟到早退、缺卡 |
| 打卡流水 | `POST /open-apis/attendance/v1/user_flows/query` | 原始打卡时间与地点 |
| 审批数据 | `POST /open-apis/attendance/v1/user_approvals/query` | 请假、加班、外出、出差等 |
| 补卡记录 | `POST /open-apis/attendance/v1/user_task_remedys/query` | 补卡申请和允许补卡时间 |
| 统计表头 | `POST /open-apis/attendance/v1/user_stats_fields/query` | 确认统计字段 |
| 统计数据 | `POST /open-apis/attendance/v1/user_stats_datas/query` | 月度出勤、加班、请假统计 |
| 归档规则 | `GET /open-apis/attendance/v1/archive_rule` | 归档报表规则 |

## 5. 不建议本系统调用的 API

以下能力继续由飞书管理员维护，本系统只读：

- 创建、修改、删除考勤组。
- 创建、修改、删除班次。
- 修改用户人脸识别设置。
- 导入或删除原始打卡流水。
- 写入补卡审批结果。
- 修改归档报表。

这些接口风险高，且不属于“根据现有考勤组和班次自动排班”的职责。

## 6. 推荐测试顺序

| 顺序 | 类目 | 建议 |
| --- | --- | --- |
| 1 | T0 应用与权限连通 | 五家公司分别执行，验证租户不串 |
| 2 | T1 考勤组、成员、班次 | 只读，优先测试 |
| 3 | T2 现有排班查询 | 只读，用真实月份核对 |
| 4 | T3 单员工单日写入 | 必须使用指定测试人员和日期 |
| 5 | T3 小批量写入 | 先 1 人 3 天，再多人测试 |
| 6 | T4 临时排班 | 人工调整稳定后测试 |
| 7 | 打卡、审批、统计 | 后续考勤数据阶段再选 |

## 7. 最低测试集

如果只选择一组，建议选择：

```text
T0 + T1 + T2 + T3（单员工单日）
```

这组即可验证：

- 机器人凭证是否正确。
- 能否识别各公司考勤组、成员和班次。
- 能否读取飞书现有排班。
- 能否把本地计算结果准确写入飞书。

临时排班、打卡结果、审批和统计暂不进入本轮测试。
