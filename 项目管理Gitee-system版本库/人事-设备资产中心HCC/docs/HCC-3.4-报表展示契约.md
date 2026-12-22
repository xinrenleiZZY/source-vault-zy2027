# HCC 3.4 月度报表在线展示契约

> 目标：月度报表从「只能下载 xlsx」升级为**页面内在线预览**（KPI + 六张表），Excel 导出与页面数据同源、完全一致。
> 版本 3.4.0（服务端/托盘/前端版本号统一，客户端代码不变、仅版本串，需重建安装包以配合自动更新）。

## 0. 版本

- `server/api.py` `APP_VERSION` → `3.4.0`
- `collector/agent.py VERSION`、`admin_tray.py VERSION`、`profile_store` 默认 `托盘版本`、`main.py --version`、`server/static/index.html` 的 `?v=` → `3.4.0`（由 Lead/对应 owner 改，本契约约定）
- README / docs 版本串 → V3.4.0（QA）

## 1. 服务端（`server/report.py`、`server/sheets.py`、`server/store.py`、`server/api.py`）

### 1.1 数据准备（同源）

新增 `report.prepare_month_report(store, month) -> dict`，内部产出：
- `records`：本月**每台设备最新一次快照**（按机器指纹去重，取 `采集时间` 最大的一条；`m.enabled=1`；字段保持快照 payload 原样 + 姓名/部门/职务/计算机名）。
  - 新增 `Store.month_latest_records(month)`（SQL/内存去重均可，返回顺序按部门、姓名、计算机名），`month_records` 保留兼容旧行为。
- `depts`：按 `config.norm_dept` 归并 → `{部门: [records]}`。
- `missing`：人员台账配置时用 `ledger.load_ledger(path)` + `ledger.find_missing(records, ledger, excluded, include_probation)`；台账未配置/不可读 → `[]`。
- `extra`：有台账时 `ledger.find_extra(records, ledger)`；否则 `[]`。
- `abnormal`：`数据状态=异常` 或 `异常说明` 非空。
- 台账来源：环境变量 `HCC_LEDGER_PATH`（存在则优先）→ `settings.load()["台账路径"]`（存在文件时）；
  `include_probation = settings["试用期计入未采集"]`；`排除名单` 若为存在的 json 文件，读取 names 列表/`{"names":[]}` 传给 find_missing。

`build_month_xlsx(store, month)` 改为使用 `prepare_month_report` 的同一批 rows 写表，保证 xlsx 与页面一致；xlsx 表名/表头/空态占位文案保持现状（`未采集清单` 空时写「本月无未采集人员」，`台账外人员` 空时写「台账与采集人员完全一致」，`异常设备清单` 空时写「本月无异常设备」）。

在 `sheets.py` 抽出行构造函数供两处复用（write_* 内部改调它们，输出保持一致）：
`summary_rows(depts, month)`、`dept_rows(dept, recs)`、`master_rows(records)`、`missing_rows(rows)`、`extra_rows(records)`、`abnormal_rows(records)`。

### 1.2 新接口（企业门户 SSO，`portal.user(request)`）

```
GET /api/report/preview?month=YYYY-MM
```
200 响应：
```json
{
  "month": "2026-11",
  "generated_at": "2026-11-16 15:20:00",
  "stats": {"departments": 3, "devices": 12, "abnormal": 1,
            "missing": 2, "extra": 0, "changes": 0},
  "ledger": {"configured": true, "source": "env|settings", "include_probation": false,
             "note": ""},
  "months": ["2026-11", "2026-10"],
  "sections": [
    {"key": "summary", "title": "汇总",
     "headers": ["序号","部门","电脑数量","备注"],
     "rows": [["1","IT信息技术部门",12,""], ["", "合计", 12, "统计月份 2026-11"]],
     "count": 3, "empty_message": "本月暂无采集数据", "note": ""},
    {"key": "departments", "title": "部门明细",
     "groups": [{"dept": "IT信息技术部门", "headers": [10 列 DEPT_HDR],
                 "rows": [[...]]}],
     "count": 3, "empty_message": "本月暂无部门明细", "note": ""},
    {"key": "master", "title": "总表", "headers": [21 列 MASTER_HDR],
     "rows": [[...]], "count": 12, "empty_message": "本月暂无采集数据", "note": ""},
    {"key": "missing", "title": "未采集清单", "headers": [5 列 MISSING_HDR],
     "rows": [], "count": 0, "empty_message": "本月无未采集人员", "note": "未配置人员台账…"},
    {"key": "abnormal", "title": "异常设备清单", "headers": [7 列 ABNORMAL_HDR],
     "rows": [[...]], "count": 1, "empty_message": "本月无异常设备", "note": ""},
    {"key": "extra", "title": "台账外人员", "headers": [7 列 EXTRA_HDR],
     "rows": [], "count": 0, "empty_message": "台账与采集人员完全一致", "note": ""}
  ]
}
```
- `rows` 内全部是**展示用字符串/数字**（与 xlsx 单元格一致），前端只渲染不再加工；xlsx 的空态占位行只出现在 xlsx，页面用 `empty_message` 渲染空状态。
- `months`：近 24 个有快照的月份（`YYYY-MM`，倒序）+ 当前月，去重排序。
- 月份非法（非 `YYYY-MM`）→ 422；未登录 → 401；角色无权 → 403。
- 另加 `GET /api/report/months`（SSO）→ `{"items":[...]}`；`preview.months` 复用同一实现。
- `GET /api/export/xlsx?month=` 保持路径/鉴权/文件名不变，内容与 preview 同源。

### 1.3 Store
- `month_latest_records(month)`：按机器指纹取本月最新快照（payload 解析、machines 名字兜底同 month_records），排序 部门/姓名/计算机名。
- `snapshot_months(limit=24)`：`SELECT DISTINCT substr(day,1,7) FROM snapshots ... ORDER BY 1 DESC LIMIT`，再与当前月合并去重倒序。

## 2. Web（`server/static/`）

重做 `#view-reports`（保留导航 data-view="reports" 与页面标题“月度报表”）：
1. **顶部操作区**：月份 `input[type=month]`（默认当月，可点开已有月份 chips/下拉）、`刷新预览`(primary)、`下载 Excel`(secondary，沿用 /api/export/xlsx)；右侧显示「生成时间 / 台账状态」。
2. **KPI 卡片**（5 张）：部门数、已采集设备、未采集、异常设备、台账外人员；数据来自 `stats`。
3. **Tab 栏**：汇总 / 部门明细 / 总表 / 未采集清单 / 异常设备 / 台账外人员（对应 sections.key）；当前 tab 高亮；切 tab 不重新请求。
4. 表格通用能力：
   - 吸顶表头、斑马纹、行悬停、横向滚动（总表 21 列）；
   - 总表/部门明细：关键词搜索（姓名/部门/计算机名/处理器等，前端过滤）+ 分页（20/50/100 每页）+ 共 N 条；
   - 部门明细：部门下拉切换 group；「主机信息」保留多行（`white-space: pre-line`）；
   - 空数据：按 `empty_message` 渲染空状态；`note` 非空时在表头上方显示提示条（例如未配置台账）。
5. 加载态：骨架/加载文案；请求失败显示错误提示并可重试；`401/403` 走既有门户跳转/无权限逻辑。
6. 页面进入/切回时自动加载（`switchView("reports")`）；月份/刷新触发重新请求 `/api/report/preview`。
7. 打印样式（可选）：隐藏侧栏/操作区，表格黑白可读。
8. 资源版本 `?v=3.4.0`；不引入外部库；所有文本 `escapeHtml`。

## 3. 测试（QA）

新增 `tests/test_34_report.py`：
- preview 结构：200、month、stats、sections 六块 key 齐全、headers 与 `config.*_HDR` 一致、rows 为可 JSON 序列化；
- **同源性**：同一 store/month 下 preview sections 与 `build_month_xlsx` 解析结果逐表一致（表名/表头/行数；xlsx 空态占位行例外：preview rows 为空）；
- 去重：同设备同月多次快照 → preview devices/总表行数=设备数（取最新一条，姓名/采集时间为最新）；
- 台账：monkeypatch `HCC_LEDGER_PATH` 指向临时 xlsx/json 台账 → missing/extra 正确、ledger.configured=true、include_probation 生效；未配置 → missing/extra 空且 note 提示；
- 月份列表 `/api/report/months` 与 preview.months 一致；
- 鉴权：未登录 401、非授权角色 403；非法 month 422；禁用设备排除；
- 静态契约：`?v=3.4.0`、报表页 DOM id 存在；
- 全量 pytest 全绿（现有 93 条保持）。

## 4. 交付与协作

- 写作用域：server-dev=`server/report.py`、`server/sheets.py`、`server/store.py`、`server/api.py`；web-dev=`server/static/*`；QA=`tests/`、`README.md`、`docs/`；Lead=版本串（agent/admin/profile/main）、构建、Docker、验收。
- 不改采集/上传/归还/自动更新等既有业务；报表 xlsx 表头/表名/空态文案不变。
- 完成后：重建 3.4.0 安装包与容器，跑更新演练；页面截图（1366×768/1920×1080）作为验证据。
