# HCC 3.1 功能迭代契约（开发前必读）

> 本文是 3.1 迭代的**唯一接口/字段契约**。三个开发方向（服务端、客户端托盘、Web 页面）各自只改自己范围内的文件，
> 跨端字段名、HTTP 路径、错误码必须严格按本文实现，不得自行改名。

## 0. 版本号

- `server/api.py` 的 `APP_VERSION` → `"3.1.0"`
- `collector/agent.py` 的 `VERSION` → `"3.1.0"`；`collector/profile_store.py` 默认 `托盘版本` → `"3.1.0"`
- `server/static/index.html` 中 `styles.css?v=` / `app.js?v=` → `3.1.0`
- 测试里断言版本的地方同步改 `3.1.0`

## 1. 需求映射

| # | 需求 | 实现位置 |
|---|---|---|
| 1 | 客户端界面更美观 | `collector/agent.py` 的 `edit_profile` 与 `show_status` 对话框重做样式 |
| 2 | 人员资料增加 `入职时间`（必填）、`设备序列号`自动获取；每日采集自动带上两者 | `collector/` + 服务端登记 |
| 3 | 首次登录建立人员设备领用档案（基础信息 + 激活时间=首次登录时间） | `server/store.py` 新表 `employees` / `device_leases` |
| 4 | 新页面「人员设备配件更换」，自动比对新旧采集识别配件更换入日志 | `changes` 表 + `/api/parts-changes` + 新页面 |
| 5 | 机器档案页「解除绑定」→ 标记「设备回收」，托盘需重新登录才能采集 | `POST /api/machines/{fp}/unbind`；托盘 409 处理 |
| 6 | 客户端「离职设备归还」→ 二次确认（5 秒后可点）→ 记录申请时间；机器档案「确认验收」→ 解绑、标记「离职设备回收」 | `return_requests` 表 + 托盘菜单 + Web 按钮 |
| 7 | 客户端「设备归还」同上，标记「设备正常归还」 | 同上 |
| 8 | 员工可绑定多台设备 | `employees` 1 : N `device_leases`；一台设备同时只属于一名员工 |

## 2. 数据库（`server/store.py`，`init_db` 内幂等迁移）

`machines` 表新增列（用 `PRAGMA table_info` 判断后 `ALTER TABLE ... ADD COLUMN`）：

```sql
device_serial     TEXT NOT NULL DEFAULT ''   -- 设备序列号
onboard_date      TEXT NOT NULL DEFAULT ''   -- 入职时间 YYYY-MM-DD
first_login_at    TEXT NOT NULL DEFAULT ''   -- 激活时间（该设备首次登录）
binding_status    TEXT NOT NULL DEFAULT '已绑定'
                        -- 已绑定 / 未绑定 / 设备回收 / 离职设备回收 / 设备正常归还
unbound_at        TEXT NOT NULL DEFAULT ''
return_state      TEXT NOT NULL DEFAULT ''   -- '' / 待验收
return_kind       TEXT NOT NULL DEFAULT ''   -- '' / 离职设备归还 / 设备归还
```

新表：

```sql
CREATE TABLE IF NOT EXISTS employees (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    name           TEXT NOT NULL,
    department     TEXT NOT NULL DEFAULT '',
    position       TEXT NOT NULL DEFAULT '',
    onboard_date   TEXT NOT NULL DEFAULT '',
    first_login_at TEXT NOT NULL DEFAULT '',
    status         TEXT NOT NULL DEFAULT '在职',
    created_at     TEXT NOT NULL,
    updated_at     TEXT NOT NULL,
    UNIQUE(name, department)
);

CREATE TABLE IF NOT EXISTS device_leases (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    fingerprint    TEXT NOT NULL,
    employee_id    INTEGER NOT NULL,
    employee_name  TEXT NOT NULL DEFAULT '',
    department     TEXT NOT NULL DEFAULT '',
    position       TEXT NOT NULL DEFAULT '',
    onboard_date   TEXT NOT NULL DEFAULT '',
    device_serial  TEXT NOT NULL DEFAULT '',
    hostname       TEXT NOT NULL DEFAULT '',
    assigned_at    TEXT NOT NULL,               -- 领用时间 = 首次登录
    released_at    TEXT NOT NULL DEFAULT '',
    release_kind   TEXT NOT NULL DEFAULT '',    -- 设备回收 / 离职设备回收 / 设备正常归还
    status         TEXT NOT NULL DEFAULT '使用中'  -- 使用中 / 已回收 / 已归还 / 离职回收
);
CREATE INDEX IF NOT EXISTS idx_leases_fp ON device_leases(fingerprint, status);
CREATE INDEX IF NOT EXISTS idx_leases_emp ON device_leases(employee_id);

CREATE TABLE IF NOT EXISTS return_requests (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    fingerprint    TEXT NOT NULL,
    kind           TEXT NOT NULL,               -- 离职设备归还 / 设备归还
    employee_name  TEXT NOT NULL DEFAULT '',
    department     TEXT NOT NULL DEFAULT '',
    hostname       TEXT NOT NULL DEFAULT '',
    submitted_at   TEXT NOT NULL,
    status         TEXT NOT NULL DEFAULT '待验收',   -- 待验收 / 已验收 / 已取消（解绑或换绑时作废）
    accepted_at    TEXT NOT NULL DEFAULT '',
    accepted_by    TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_returns_status ON return_requests(status);
```

## 3. 服务端 Store 方法（`server/store.py`）

除现有方法外，新增/修改：

- `register_machine(payload, token)`：注册/重登时
  - 更新 machines 的 `employee_name/department/position/onboard_date/device_serial`；
  - `first_login_at` 仅在该设备首次为空时填 now（设备级「激活时间」不因换人重置）；
  - `binding_status='已绑定'`、`return_state=''`、`return_kind=''`、`unbound_at=''`；
  - upsert `employees(name, department)`：`position`、`onboard_date`、`first_login_at`（空则 now）、`status='在职'`；
  - 领用租约：同一员工仍在使用中 → 更新档案信息并保留原 `assigned_at`；
    设备当前在用的租约属于**其他员工** → 先把旧租约关闭（`released_at=now`、`release_kind='换绑'`、
    `status='已归还'`），再新建租约；新建租约 `assigned_at = now`（本次领用/首次登录时间），
    **不得复用设备旧 `first_login_at`**；
  - 返回中增加：`"绑定状态": "已绑定"`, `"首次登录时间"`, `"领用时间"`（=本次租约 assigned_at）, `"员工ID"`。
- `push_snapshot(payload)`：更新 `device_serial/onboard_date` 及租约；配件变更检测字段为
  `处理器/主板/内存/核显/独显/显示器/磁盘1/磁盘2/磁盘3/设备序列号`（`changes.field` 仍是字段名，分类见 `/api/parts-changes`）。
- `heartbeat(payload)`：返回增加 `"绑定状态": "已绑定"`。
- `machine_auth_state` 保持不变；新增 `machine_binding_state(fingerprint)` 返回 `binding_status`（查询用）。
- 新增：
  - `unbind_machine(fingerprint, kind, operator) -> dict | None`
    `kind ∈ {"设备回收","离职设备回收","设备正常归还"}`；清空 machines 的员工字段，
    置 `binding_status=kind`、`unbound_at=now`、`return_state=''`、`return_kind=''`；
    关闭该设备 `status='使用中'` 的租约（`released_at=now`、`release_kind=kind`、
    `status={"设备回收":"已回收","离职设备回收":"离职回收","设备正常归还":"已归还"}[kind]`）；
    写 pushes 日志 `manage/unbind`。
  - `submit_return_request(payload) -> dict`：校验 `kind`；同设备已有待验收申请则原样返回；
    插入申请；machines 置 `return_state='待验收'`、`return_kind=kind`；写 pushes `return_request`。
  - `pending_return_request(fingerprint) -> dict | None`（最近一条待验收/已验收）。
  - `accept_return_request(request_id, operator) -> tuple[dict, dict] | None`：仅 `待验收` 可验收，
    置 `status='已验收'`、`accepted_at`、`accepted_by`，调用 `unbind_machine(fp, kind 对应标记, operator)`；
    返回 (申请, 机器)。
  - `return_requests(status="", limit=100) -> list[dict]`：联 machines 取 hostname 等。
  - `parts_changes(limit=100, part="") -> list[dict]`：联 machines 取 hostname/employee/department，
    每行增加 `part`（分类）：处理器→CPU、主板→主板、内存→内存、核显/独显→显卡、
    显示器→显示器、磁盘1/2/3→硬盘、设备序列号→整机。
  - `machine_leases(fingerprint)`（详情用）、`machine_return_requests(fingerprint)`。
- `machines()/machine()` 返回项增加：
  `device_serial, onboard_date, first_login_at, binding_status, unbound_at, return_state, return_kind`；
  以及 `pending_return`：`null` 或 `{id, kind, submitted_at, status}`。
- `employees()` 改为从 `employees LEFT JOIN machines` 聚合（按 name+department 聚合），
  返回 `id, employee_name, department, position, onboard_date, first_login_at, status,
  machine_count, online_count, last_push_at`（保留 `employee_name` 键名供旧前端兼容）。
- `overview()` 增加 `pending_returns`（待验收数）与 `parts_changes_7d`（近 7 天配件变更数）。

## 4. HTTP API 契约（`server/api.py`）

### 4.1 Agent 接口（Header `X-Agent-Token`）

所有 agent 接口先做令牌校验；若机器 `binding_status ∈ {设备回收, 离职设备回收, 设备正常归还}`，
对 `push / heartbeat / return-request` 返回 **HTTP 409**，`{"detail": "设备已回收，请重新填写人员信息"}`。
（`register` 允许：新员工在解绑后的设备上用原 token 重新登录绑定。）

1. `POST /api/agent/register`
   - 请求体新增字段：`入职时间`（`YYYY-MM-DD`，可空）、`设备序列号`（可空）。
   - 响应：现有字段 + `绑定状态`、`首次登录时间`、`领用时间`、`员工ID`。
2. `POST /api/agent/push`
   - 请求体新增：`入职时间`、`设备序列号`；服务端按 3 节处理。
3. `POST /api/agent/heartbeat` → 响应加 `绑定状态`。
4. `POST /api/agent/return-request`（新增）
   - 请求体：`{"机器指纹","类型":"离职设备归还"|"设备归还","姓名","部门","计算机名"}`
   - 响应：`{"id","状态":"待验收","提交时间","类型"}`
5. `GET /api/agent/return-request?fingerprint=...`（新增）→ `{"item": {...} | null}`

### 4.2 管理接口（企业门户 SSO，`portal.user(request)`）

6. `POST /api/machines/{fingerprint}/unbind` → 返回 machine 对象（含新字段）。404 机器不存在。
7. `GET /api/return-requests?status=&limit=` → `{"items":[ {id,fingerprint,hostname,kind,employee_name,department,position,submitted_at,status,accepted_at,accepted_by, device_serial} ]}`
8. `POST /api/return-requests/{id}/accept` → `{"request":{...},"machine":{...}}`；409 非待验收/申请对应设备已被换绑；404 不存在。
   验收人取 `portal.user(request)["display_name"]`。**补充口径**：`unbind_machine` 与重新绑定 `register_machine`
   时须把该设备遗留的「待验收」申请置为 `已取消`（accepted_at=now、accepted_by=操作人），避免旧申请误绑新员工。
9. `GET /api/parts-changes?part=&limit=` → `{"items":[ {id,fingerprint,hostname,employee_name,department,part,field,old_value,new_value,detected_at} ]}`
10. `GET /api/machines`、`GET /api/machines/{fp}`：返回 3 节新增字段；详情额外返回
    `leases`（领用档案）与 `return_requests`（归还申请）。
11. `GET /api/employees`、`GET /api/overview`：按 3 节调整（保留所有旧键）。

错误码约定：`401` 未登录、`403` 角色无权、`404` 不存在、`409` 状态冲突（已回收/非待验收）、`422` 参数错误。

## 5. 客户端托盘契约（`collector/`）

- 新文件 `collector/serial_number.py`：`read_serial() -> str`
  1) 优先 `wmic bios get serialnumber`（`subprocess.run`，`CREATE_NO_WINDOW`，timeout 15）；
  2) 失败退回 `powershell -NoProfile -Command "(Get-CimInstance Win32_BIOS).SerialNumber"`；
  3) 过滤空值/`Default string`/`To be filled by O.E.M.`/`None`/`0`。
- `native_collect.build_record()` 增加 `"设备序列号": read_serial() or 整机序列号 or 主板序列号`。
- `profile_store.DEFAULTS` 增加：`入职时间`、`设备序列号`、`归还申请时间`、`归还类型`、`归还状态`。
- `agent.make_payload()` / `register_payload()` 带上 `入职时间`、`设备序列号`。
- `api_client` 增加：
  `submit_return_request(server, payload, token)`, `get_return_request(server, fingerprint, token)`。
- 资料对话框（截图那个「HCC 人员资料」）：
  - 新增必填 `入职时间`（校验 `YYYY-MM-DD`，也接受 `2026/11/16`、`2026.11.16` 并归一化）；
  - 新增只读 `设备序列号`，打开对话框时后台 `read_serial()` 自动填入，提供「重新读取」；
  - 保留原字段与首次配置行为；`_needs_config()` 增加 `入职时间` 判断；
  - **界面美化**：分区（上报服务器 / 本人资料 / 采集设置）、深色主题、留白、必填星号、
    错误提示、悬停按钮，窗口尺寸约 640×680，仍只用 tkinter。
- 托盘菜单 + 状态窗新增「设备归还…」「离职设备归还…」：
  - 二次确认弹窗，**确认按钮 5 秒倒计时结束后才可点**；
  - 确认后调用 `POST /api/agent/return-request`，本地记录申请时间/类型/状态，
    `暂停采集=True`，状态显示「已提交设备归还申请，等待管理员验收」；
  - 失败（网络/409）要提示且不丢状态。
- 回收处理：push/heartbeat/register 收到 **409** 时
  - 清空本地 `姓名/部门/职务/入职时间`（保留服务器地址与令牌），`暂停采集=True`；
  - 清空 outbox 中旧快照队列（旧员工数据不再补传）；
  - 通知并弹出资料框要求重新登录；重新保存后自动恢复采集。
- 版本号 `VERSION = "3.1.0"`；`collector/gui.py`（旧版 AIDA 界面）只做字段兼容，不必重做视觉。

## 6. Web 页面契约（`server/static/`）

- 导航新增「配件更换」（`data-view="parts"`，`titles.parts="配件更换"`），新 section `view-parts`：
  表格列：时间 / 设备 / 使用人 / 部门 / 配件 / 变更前 / 变更后；顶部按配件类别筛选
  （全部/CPU/主板/内存/显卡/显示器/硬盘/整机），数据来自 `/api/parts-changes`。
- 「机器档案」页：
  - 表格增加 设备序列号、入职时间 列；
  - 行内操作：`查看`、`解除绑定`（confirm 后 `POST /api/machines/{fp}/unbind`）；
    当 `pending_return` 存在时显示 `确认验收`（confirm 后 `POST /api/return-requests/{id}/accept`）；
  - 页面上方增加「待验收归还」面板（`/api/return-requests?status=待验收`），逐条显示
    设备/使用人/类型/提交时间 + 确认验收按钮；
  - 详情弹窗补充：设备序列号、入职时间、首次登录（激活）时间、绑定状态、领用档案、归还记录。
- 「人员配对」页：人员表增加 入职时间 / 激活时间 / 状态 列；绑定管理表增加 序列号、绑定状态。
- 概览页：新增「待验收归还」指标卡（`pending_returns`），6 张卡片自适应。
- 状态徽标：`已绑定` 绿、`待验收` 琥珀、`设备回收/离职设备回收/设备正常归还` 灰/红、
  `未绑定` 灰。样式写在 `styles.css`，不引入外部库。
- 所有新按钮沿用 `link-button` / `primary-button` / `ghost-button` 类；操作成功后刷新当前视图。

## 7. 验收与协作规则

- 各自只改自己写作用域内的文件；**不要**改动别人的文件，**不要**跑 `docker compose`（由 Lead 统一集成）。
- 完成后自测：`python -m compileall <自己改的 py 文件>`；涉及导入的 `python -c "import ..."`；
  Web 端用 `python -m http.server` 无法验证接口，交给 QA 集成验证。
- 中文注释、中文界面文案；不新增第三方依赖；Python 3.12。
- 最终由 QA 跑全量 `pytest`、Lead 重建 Docker 并做端到端验证。
