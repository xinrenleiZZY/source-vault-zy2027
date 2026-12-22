# HCC 3.5 部门主数据与部门配置 QA 验收报告

- 验收人：qa-dev（QA）
- 验收时间：2026-11-16
- 唯一契约：`docs/HCC-3.5-部门主数据契约.md`（回归 3.1~3.4 行为）
- 写作用域：`tests/`、`README.md`、`docs/`；`server/`、`collector/`、`admin_tray.py`、`server/static/` 实现文件零改动

## 1. 验收命令与结果

| 项目 | 命令 | 结果 |
|---|---|---|
| 全量测试 | `python -m pytest -q` | **123 passed, 39 warnings in 22.34s**（wall≈23.8s；0 failed / 0 skipped / 0 xfail） |
| 语法编译 | `python -m compileall -q -x "build\|__pycache__" .` | 通过（57 个 .py，exit 0；排除 `build/`、`__pycache__`） |
| 版本号 | server / agent / admin_tray / profile 默认 / main.py --version / static ?v= | 全部 **3.5.0**（自动化断言，见 §2.1） |

构成：3.1~3.4 既有 111 条用例全部保持通过 + 3.5 新增 `tests/test_35_departments.py` 12 条。
新增 `tests/conftest.py`：在测试模块导入前把 `HCC_DATA_DIR` 指向 `tempfile.mkdtemp()`（已显式设置则不覆盖），避免 import `server.api` / 未来默认 `create_app()` 触碰生产库；`server/api.py` 的模块级 app 已改延迟创建（`__getattr__`），uvicorn `server.api:app` 正常，conftest 为双保险。

## 2. 测试用例清单

### 2.1 版本断言统一 3.5.0
- `tests/test_api.py`、`tests/test_31_features.py`（含 static ?v=）、`tests/test_31_collector.py`（profile 默认）、
  `tests/test_32_manifest.py`（REMOTE_VERSION + 默认发布说明已同步 3.5 文案）、
  `tests/test_32_updater.py`（`test_all_versions_are_35`）、`tests/test_33_ui.py`（版本/静态）、
  `tests/test_34_report.py`（静态 ?v=3.5.0）。
- 3.1~3.4 全部行为用例保持绿（领用档案/配件变更/409 重登/自动更新/UI/报表）。

### 2.2 新增 `tests/test_35_departments.py`（12 条）
| 分组 | 用例要点 |
|---|---|
| 播种/幂等 | 空库 init 后部门列表 == 契约 §0 九部门、`sort_order` == 10..90、每项含 `id/name/sort_order/employee_count/machine_count`；重复 `init_db()` 不重复播种且 id 不变 |
| 老库迁移/合并 | 手工造 3.4 老库（无 departments 表），machines/employees/device_leases 含 `IT部/it部/IT/人力资源部/亚马逊运营部/空值/未知`：迁移后 machines 全部归一（空值/未知保留原值）；employees 张三角色 `IT部` 与已存在 `IT信息技术部门` 冲突合并为一条、租约 `employee_id` 改指保留档案且**无悬空**；启动日志出现「[部门主数据] … 归一」；迁移幂等（二次 init 无变更日志、数据不变） |
| CRUD | GET 9 条且排序正确；POST 201（含排序号 95 置末）、重名/前后空格重名 409、空名与 33 字 422；PATCH 改名后 machines/employees/device_leases 三表级联、仅改排序号后列表顺序变化、重名 409、不存在 404；DELETE 有人员/设备引用 → 409 且 detail 含「人员/设备」、数据不变；不存在 404；无引用删除成功 `{"status":"deleted","name":...}` |
| 权限/公开 | 未登录 GET/POST/PATCH/DELETE 全 401；非授权角色（roles=["user"]）GET 403 且 detail 含「无权」；`/api/public/departments` 免认证、仅 `{"items":[name...]}` 字符串数组、顺序与部门表一致 |
| 报表归并 | 新增「市场部」+ 含该部门 2026-11 快照 → preview 部门分组出现独立「市场部」；历史「IT部」「it部」快照仍归并到「IT信息技术部门」（2 台）；`build_month_xlsx` 同源：sheet 名/`DEPT_HDR` 表头/行数与 preview 分组一致，stats.departments=2 |
| 上报归一 | register 部门 `it部` → 机器/员工/租约均为 `IT信息技术部门`；push 部门 `人力资源部` → 机器/员工/租约同步为 `人事部`；部门表外写法 `外部协作部` 保留原值不丢数据 |
| 客户端 | `api_client.public_departments`：dict/字符串混合 items 解析去重为名称列表、请求路径/超时正确、空 items→[]、网络 ApiError、格式异常 ApiError；`profile_store.DEFAULT_DEPARTMENTS` == 契约九部门 == `config.DEPT_CANON`、`部门列表` 默认 []、`department_options` 缓存/空/去重/trim；`agent.department_allowed` 合法/前后空格/非法/空/None；`ui_kit.Select` get/set/set_options/focus/set_error（Tk 可用时 withdraw 隐藏窗口验证；无 Tk 自动 skip） |
| 静态契约 | 人员配对页**无** `changeRows`/「配置变更记录」/`HARDWARE CHANGES`，app.js **无** `/api/changes`；新增导航 `data-view="departments"`、「部门配置」、`view-departments`、`deptRows/deptAddBtn/deptModal/deptModalTitle/deptModalSub`；app.js 含 `/api/departments` 增删改查调用；机器档案 `#departmentFilter` 与人员配对 `#employeeDepartmentFilter` 均来自 `/api/departments`；`?v=3.5.0` |
| conftest | 断言 `HCC_DATA_DIR` 已设置、目录存在且不等于仓库 `server/data`（隔离生效） |

## 3. 生产库迁移只读核对（辅助证据）
对 `server/data/hcc.db` **副本**（只读，不改生产库）核对：`PRAGMA integrity_check = ok`；`departments` 9 条且顺序 10..90；machines/employees/device_leases 中已无 `IT部/it部/IT/人力资源部/亚马逊运营部` 等旧写法（machines 空部门 1 台按契约保留）；`device_leases.employee_id` 悬空数 = 0。与 Lead 提供的「已迁移 + integrity ok」一致。

## 4. 发现的观察项（均为低危/边界，未改实现）

1. **PATCH 部门 `{"name": null}` 返回 200 no-op**（`server/api.py` `_department_payload` / `store.rename_department` 把 None 当作“未提供 name”）：契约要求「空 422」，空字符串确实 422，但显式 null 建议也返回 422，避免调用方误解为改名成功。
2. **改名级联的极端 UNIQUE 冲突未兜底**：若目标部门名恰好等于某条**孤儿员工档案**的 `department` 值（该值不在 `departments` 表，例如历史脏数据），`store.rename_department` 级联 `UPDATE employees SET department=?` 触发 `sqlite3.IntegrityError: UNIQUE constraint failed`，接口会 500（正常数据/部门表内重名已由 409 拦截，触发概率低）。建议在级联时捕获 UNIQUE 冲突并按合并或 409 处理。
3. **删除保护口径**：`delete_department` 只统计 `employees`/`machines` 引用；若某部门已无人员/设备、但历史 `device_leases` 仍带该部门值，删除会成功，历史租约的 department 成为悬空展示值（不影响人员/设备统计与报表归并）。
4. **未知部门清洗**：`normalize_department` 对部门表外写法会经过 `config.clean_dept`（会去掉末尾数字/装饰符），如未知「测试部2」会被清洗为「测试部」；已知部门优先精确匹配，不受影响。
5. **改名后历史快照分组**：报表先按当前部门表精确匹配、再走 `norm_dept`（仅覆盖历史别名）；若把某部门改名成全新名字，改名前的历史快照会以旧名单独成组，直到新数据产生。契约只要求改名后新数据正确分组，属预期边界，建议业务知悉。
6. **`updater.USER_AGENT` 仍为 `HCC-Updater/3.3`**：3.5 客户端 updater 代码未改（契约 §0 未列该字段），不影响自动更新；测试只断言前缀。
7. **`_seed_departments` 仅空表播种**：若历史异常导致 departments 表只剩部分行，不会自动补齐缺失部门（正常迁移路径不会出现）。CSS 头注释仍为 3.3 历史说明（低危文案）。

## 5. 需 Lead 真机/Docker 验证的点

1. **Docker 重建 + 生产库**：确认容器内 `departments` 播种/迁移日志、页面部门配置页可增删改查；改名后刷新机器/人员/报表数据。
2. **部门配置页交互**：新增/编辑弹窗（名称必填 ≤32 字、排序号）、重名 409 提示、删除有引用部门 409 展示后端 detail、空状态/加载态；机器档案与人员配对部门筛选与新增部门联动（无需刷新页面逻辑异常）。
3. **员工端下拉**：资料对话框部门只读下拉（服务端 `/api/public/departments` 在线、断网/失败走缓存/内置九部门）；旧值不在列表时的临时加入与保存校验；旧版 AIDA 界面 Combobox 只读。
4. **人员配对页**：确认「配置变更记录」面板彻底消失、其余人员表/绑定管理功能正常。
5. **报表**：新增/改名部门后 preview 与 xlsx 同源分组一致；历史旧写法（IT部等）仍归标准部门。
6. **升级演练**：3.5.0 安装包自动更新后两端显示 3.5.0（`tools/e2e_update_drill.py`），`/api/source/version` sha 稳定。

## 6. 未覆盖/说明
- 未跑 `docker compose`（Lead 负责）；未在真实员工机上验证下拉交互与旧版 AIDA 界面；真实生产库迁移以只读副本核对，未重放写入。
- Tk 组件用例在无桌面环境自动 skip（本机 12 条全部执行通过）；未覆盖 Windows 125%/150% DPI 下的下拉弹层表现。
- 未对部门配置页做像素级视觉验收（沿用 3.4 页面样式）。

## 7. 最终结论
- 3.5 部门主数据通过全量自动化验收：**123 条用例全部通过（既有 111 + 新增 12），0 failed / 0 skipped / 0 xfail，22.34s**；`compileall` 57 个 .py 通过；三端版本号统一 3.5.0。
- 迁移/播种幂等、employees 冲突合并与租约无悬空、CRUD/级联/删除保护/权限/公开接口/报表归并/上报归一/客户端下拉/静态契约均已断言；生产库副本只读核对 integrity ok、旧写法已清零、租约无悬空。
- 未发现阻塞级实现缺陷；剩余为需 Lead 真机/Docker 完成的验证项（§5）与 §4 的低危边界观察项，不影响 3.5 验收与交付。
