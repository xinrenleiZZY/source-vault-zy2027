# HCC 3.5 部门主数据与配置页契约

> 需求（用户）：① 人员配对页去掉「配置变更记录」；② 部门改为主数据：表单里只能下拉选择（暂时关闭自定义输入），新增【部门配置】页面支持增删改查。
> 版本 3.5.0（服务端/员工端/管理端/前端统一；客户端需重建安装包以配合自动更新）。

## 0. 初始部门（按此顺序）

`IT信息技术部门`、`JIT运营部`、`TEMU运营部`、`亚马逊`、`人事部`、`开发部`、`财务部`、`运营部`、`采购部`

## 1. 数据库（`server/store.py`，幂等迁移）

```sql
CREATE TABLE IF NOT EXISTS departments (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL UNIQUE,
    sort_order  INTEGER NOT NULL DEFAULT 0,
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);
```

- `init_db` 内：表为空时按 §0 顺序插入（sort_order = 序号×10）；**已有库同样执行**。
- **别名迁移（幂等，只在首次/未迁移时执行，可重复运行无副作用）**：
  把 `machines.department`、`employees.department`、`device_leases.department` 中旧写法归一到新部门：
  - `IT部` / `it部` / `IT` → `IT信息技术部门`
  - `人力资源部` / `行政部` → `人事部`
  - `亚马逊运营部` → `亚马逊`
  - `仓储部`/`仓库`→`仓库部`（若不在部门表则保留原值，不强行建部门）
  - 空值保持空；已等于部门表名的保持不变；其余无法识别的保留原值（不丢数据）。
  - employees 有 `UNIQUE(name, department)`：迁移冲突时合并（保留一条，把 `device_leases.employee_id` 指向保留 id；重复行删除），不要抛错。
  - 迁移记录写入 logs/启动日志（`print` 即可），便于排查。
- 员工注册/推送时 `部门` 归一：若值能匹配现有部门（去空格、大小写不敏感、别名映射）→ 存部门表标准名；否则保留原值（兼容旧托盘），但新托盘只会提交下拉值。

Store 新方法：
- `department_names() -> list[str]`（按 sort_order, name）
- `departments() -> list[dict]`：`id,name,sort_order,employee_count,machine_count`（employees/machines 按 department 计数）
- `add_department(name, sort_order=0) -> dict`（trim；重复抛 ValueError；空抛 ValueError）
- `rename_department(id, name=None, sort_order=None) -> dict`：改名时**级联**更新 machines/employees/device_leases 的 department；重复/空抛 ValueError；不存在返回 None；排序号更新；写 pushes 日志（kind=manage）可选。
- `delete_department(id) -> tuple[bool, str]`：存在引用（employee_count/machine_count >0）→ `(False, "该部门下还有 N 名人员 / M 台设备，不能删除")`；不存在 `(False, "部门不存在")`；成功 `(True, "已删除")`。
- `normalize_department(raw: str) -> str`：按部门表 + 别名归一，匹配不到返回清洗后的原值。

## 2. 接口（`server/api.py`）

SSO 鉴权（`portal.user`）：

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/departments` | `{"items":[{id,name,sort_order,employee_count,machine_count}]}`（sort_order/name 排序） |
| POST | `/api/departments` | body `{"name":"新部门","sort_order":90(可选)}`；成功 201/200 返回 item；重名 409；空/超 32 字 422 |
| PATCH | `/api/departments/{id}` | body `{"name":"改名"}` 或 `{"sort_order":30}`；改名级联；重名 409；空 422；不存在 404 |
| DELETE | `/api/departments/{id}` | 成功 `{"status":"deleted","name":...}`；被引用 409 + 说明；不存在 404 |

免认证（供员工端下拉，**不要暴露计数**）：

`GET /api/public/departments` → `{"items":["IT信息技术部门", ...]}`（按 sort_order/name）。

兼容：`GET /api/employees`、`/api/machines` 等返回不变；员工端上报的部门经 `normalize_department` 归一后入库（`register_machine`/`push_snapshot` 中部门字段）。

## 3. 报表与现有逻辑

- `config.DEPT_CANON` 更新为 §0 九个部门（顺序一致）；`config.DEPT_ALIAS` 增加上述旧写法映射（`IT部`/`IT`→IT信息技术部门、`人力资源部`→人事部、`亚马逊运营部`→亚马逊 等）。
- `report.prepare_month_report` 的部门归并：**先**用 `store.department_names()` 精确匹配，匹配不到再走 `config.norm_dept`（保证数据库里新增/改名的部门在报表里正确分组，同时兼容历史快照里的旧写法）。
- xlsx/预览表头、空态文案不变。

## 4. Web（`server/static/`）

1. **人员配对页**：删除「配置变更记录」面板（index.html 的 `HARDWARE CHANGES` article + 相关 DOM/JS 加载/渲染），页面保留人员表与设备绑定管理。
2. **部门配置页**（新增导航 `data-view="departments"`，标题「部门配置」，放在「人员配对」之后）：
   - 顶部说明 + 「新增部门」primary 按钮；
   - 表格列：序号/部门名称/人员数/设备数/排序/操作（编辑、删除）；
   - 新增/编辑用弹窗（复用现有 modal 样式）：名称必填（≤32 字）、排序号数字可选；保存后刷新列表与全局部门缓存；
   - 删除：confirm；若后端 409（有人员/设备）用错误提示展示后端 detail，不删除；
   - 空状态；加载态；操作失败提示。
3. **下拉数据源**：`机器档案` 部门筛选、`人员配对` 部门筛选改为从 `/api/departments` 取（替换现在从 machines 推导的逻辑），保留「全部部门」。
4. 版本 `?v=3.5.0`；不引入外部库；动态文本 escapeHtml；不影响其他页面功能与静态契约（除新增页面/删除变更面板外，现有 DOM id 尽量保留）。

## 5. 员工端（`collector/`）

1. `ui_kit` 新增 `Select` 组件（圆角下拉，键盘可操作）：
   `Select(parent, label, options, value="", *, required=False, hint="", placeholder="请选择")`，
   `.get() -> str`、`.set(value)`、`.set_options(list, value=None)`、`.focus()`、`.set_error(on)`；外观与 `Field` 一致，点击展开选项列表（Toplevel，深色圆角、可滚动、点击/回车选择、ESC 关闭、点击外部关闭）。
2. `collector/api_client.py`：新增 `public_departments(server, timeout=8) -> list[str]`（GET `/api/public/departments`，失败抛 ApiError）。
3. `collector/agent.py` 资料对话框：
   - 「部门」由文本输入改为 `ui_kit.Select`，选项来自 `/api/public/departments`（打开对话框时后台刷新，最多等 2~3 秒；失败用缓存/内置默认，不阻塞）；
   - 缓存写入 `profile["部门列表"]`（含时间），内置默认 = §0 九个部门；
   - 保存时部门必填且必须等于选项之一（防止旧值不在列表：打开时若当前值不在列表，把它临时加入选项）；
   - `collector/profile_store.py` 默认增加 `"部门列表": []`；版本 3.5.0。
   - 状态窗显示部门不变。
4. `collector/gui.py`（旧版 AIDA 界面）：部门字段改为只读 `ttk.Combobox(values=缓存部门列表或内置默认)`，保存写回；不重做视觉。
5. 版本：agent/admin_tray/profile 默认/main.py `--version` → 3.5.0。

## 6. 测试（QA）

新增 `tests/test_35_departments.py`：
- 迁移/播种：空库 init 后有 §0 九个部门（顺序）；重复 init 幂等；旧库（machines/employees/leases 含 IT部/it部/IT/人力资源部/亚马逊运营部）迁移后为标准名、employees 唯一约束冲突合并有效、空值保留；
- CRUD：GET 计数正确；POST 新增/重名 409/空 422；PATCH 改名级联 machines+employees+device_leases、重名 409、不存在 404；DELETE 无引用成功、有人员/设备 409 且数据不变；
- 权限：未登录 401、非授权角色 403；`/api/public/departments` 免认证、只返回名称数组、顺序正确；
- 报表兼容：部门表新增「市场部」后，含该部门的快照在 preview/xlsx 中独立分组；历史「IT部」快照仍归到「IT信息技术部门」；
- 员工端上报归一：payload 部门=it部 → 入库 IT信息技术部门；
- 员工端（可测部分）：`api_client.public_departments` mock 成功/失败；`ui_kit.Select` 存在 + 选项设置/get；agent 资料对话框部门选择逻辑可 mock（不弹真实窗口时 skip）；
- 静态契约：人员配对页不再含 `changeRows`/「配置变更记录」；新增部门配置页 DOM（departments nav、deptRows、deptAddBtn 等）；`?v=3.5.0`；
- 全量 pytest 全绿（现有 111 条保持）。

## 7. 协作与验收

- 写作用域：server-dev=`server/store.py`、`server/api.py`、`server/config.py`、`server/report.py`；agent-dev=`collector/ui_kit.py`、`collector/agent.py`、`collector/api_client.py`、`collector/gui.py`、`collector/profile_store.py`、`admin_tray.py`(版本)、`main.py`(版本)；web-dev=`server/static/*`；QA=`tests/`、`README.md`、`docs/`。
- Lead：生产库副本迁移演练（先复制 `server/data/hcc.db` 到临时目录验证迁移与报表）、构建 3.5.0、Docker、自动更新演练、页面截图。
- 验收：页面可增删改查部门；员工端只能下拉选部门；人员配对页无变更记录；报表按新部门正确分组；全部测试通过。
