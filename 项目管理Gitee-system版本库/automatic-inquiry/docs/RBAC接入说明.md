# 40194 门户 RBAC 接入说明

## 1. 应用与权限命名空间

| 项目 | 值 |
| --- | --- |
| 应用编码 | `ais` |
| 应用名称 | 自动询价系统 |
| 权限文件 | `deploy/portal/ais-permissions.json` |
| 有效权限接口 | `/api/v1/iam/auth/me/permissions` |

本系统不把 JWT 里的角色快照当成完整权限清单。普通业务用户每次请求都会由后端读取门户
有效权限点并执行服务端判断，权限点结果缓存 30 秒。

## 2. 权限点准入

系统不硬编码角色或岗位名称。用户只要通过门户获得至少一个 `ais:*` 权限点，即可进入业务系统；
没有任何本应用权限点的有效登录用户访问业务 API 返回 HTTP 404。

`admin`、`department_manager`、`gm` 不再享有系统内置特权。需要全部功能时，也必须在门户角色中
分配全部 `ais:*` 权限点，包括 `ais:data_scope:all`。

## 3. 数据范围权限点

`ais:data_scope:all` 是唯一的数据范围总开关：

- 分配：可访问全部人的配置方案、客户、任务关联数据、图片和短语，也能修改、删除全部对象。
- 不分配：只能访问本人创建的方案、本人任务关联的客户和比价数据，以及本人上传的图片和创建的短语。

对象归属不会根据 `admin`、`department_manager`、`gm` 或 `position_procurement` 名称自动放行。

| 模块 | 未分配 `ais:data_scope:all` 时 |
| --- | --- |
| 首页仪表盘 | 查看；统计只计算本人创建任务关联的数据 |
| 实时流程大屏 | 查看 |
| 状态监控 | 是否可操作只取决于是否分配 `ais:monitor:execute` |
| 任务管理 | 读取、创建、修改、归档、启动、采集、追问、补分析、导出 |
| 比价配置方案 | 查看全部、创建/复制；只允许修改和删除创建人是自己的方案 |
| 比价表 | 查询和导出本人任务关联的数据 |
| 客户与供应商 | 只查看本人创建任务关联的客户和会话 |
| 图片库 | 只查看、绑定和删除自己上传的图片 |
| 快捷短语 | 只查看、修改和删除自己创建的短语 |
| 系统参数 / IT 配置 | 是否可修改只取决于对应 `update` 权限点 |
| 知识库 | 是否可写只取决于对应权限点 |

“本人客户”通过任务的 `created_by` 判定。采购人员能查看某个客户，当且仅当该客户与采购人员
创建的至少一个任务存在联系记录、短语发送、报价或会话关联。

历史任务或历史素材如果没有创建人记录，未分配 `ais:data_scope:all` 的用户默认看不到。

## 4. 门户导入

先取得门户管理员 JWT，然后执行：

```powershell
cd Automatic_Inquiry_System\backend
$env:PORTAL_ADMIN_TOKEN = "<门户管理员 JWT>"
..\.venv\Scripts\python.exe scripts\portal_rbac_sync.py
```

该命令只查询应用并预检权限文件。确认后正式注册应用、预检并导入：

```powershell
..\.venv\Scripts\python.exe scripts\portal_rbac_sync.py --apply
```

也可以在门户“角色管理 → 导入权限点”中直接上传：

```text
deploy/portal/ais-permissions.json
```

权限导入不会自动授权角色。导入后需要在门户中分别配置：

- `admin`、`department_manager`、`gm`：分配全部 42 个 `ais:*`，必须包含
  `ais:data_scope:all`
- `position_procurement`：分配下方“应分配”的 33 个权限点

系统不会再额外按身份拒绝任何权限点。分配给某个角色的权限点就是该角色实际拥有的能力。

### 采购岗位建议分配

```text
ais:dashboard:read
ais:flow:read
ais:monitor:read
ais:task:read
ais:task:create
ais:task:update
ais:task:delete
ais:task:execute
ais:task:export
ais:pricing_plan:read
ais:pricing_plan:create
ais:pricing_plan:update
ais:pricing_plan:delete
ais:compare:read
ais:compare:export
ais:customer:read
ais:customer:export
ais:image:read
ais:image:create
ais:image:update
ais:image:delete
ais:phrase:read
ais:phrase:create
ais:phrase:update
ais:phrase:delete
ais:knowledge:read
ais:logs:read
ais:settings:read
ais:it_config:read
ais:ai:read
ais:ai:execute
ais:account:read
ais:account:update
```

不要分配：

```text
ais:data_scope:all
ais:monitor:execute
ais:customer:manage
ais:settings:update
ais:it_config:update
ais:knowledge:create
ais:knowledge:update
ais:knowledge:delete
ais:knowledge:publish
```

如果确实需要采购岗位维护客户名单，再额外分配 `ais:customer:manage`。

## 5. 服务配置

```env
PORTAL_APP_CODE=ais
PORTAL_PERMISSIONS_URL=http://192.168.40.194:6690/api/v1/iam/auth/me/permissions
PORTAL_RBAC_CACHE_SEC=30
```

主门户不可用或权限接口返回错误时，业务请求返回 HTTP 503。所有身份都必须依赖门户有效权限点。

## 6. 验证要点

```text
没有任何 ais:* 权限点                        → 404
分配全部 ais:* 和 ais:data_scope:all         → 全部功能及全部数据
有 data_scope:all 但未分配 monitor:execute   → 状态监控只读
采购岗位读取状态监控                         → 200，页面无启停按钮
采购岗位调用浏览器启停                       → 403
采购岗位修改他人配置方案                     → 404
采购岗位读取他人客户                         → 404 或不出现在列表
采购岗位读取他人图片/短语                    → 不出现在列表，直接访问返回 404
采购岗位导出客户/比价表                      → 仅包含本人任务关联数据
```
