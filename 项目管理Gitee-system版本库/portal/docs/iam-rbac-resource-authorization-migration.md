# IAM/RBAC 与门户资源授权统一方案

> 日期：2026-11-22
> 目标：把 `app_roles/vm_roles` 的旧资源可见性迁移到 IAM 角色授权模型，使账号、JWT、角色和资源权限形成一套可解释、可审计的体系

## 1. 当前模型

当前实际存在两层授权：

### 1.1 IAM 功能权限

```text
iam_user
  → iam_user_role
  → iam_role
  → iam_role_permission
  → iam_permission
```

用于判断：

- 能否登录、切换租户；
- 能否读取用户、角色、审计；
- 能否查看应用、连接 VM、管理应用或 VM；
- 是否拥有全局只读权限。

### 1.2 旧资源可见性

```text
用户
  → 旧 roles
  → app_roles
  → apps

用户
  → 旧 roles
  → vm_roles
  → vms
```

IAM 角色通过 `iam_role.legacy_role_id` 与旧 `roles` 关联。

应用/VM 列表当前流程：

1. 检查 `portal:app:read` 或 `portal:vm:read`；
2. 应用访问只认 `portal:app:read:all` 或 `iam_resource_grant`，应用管理权限不再自动放行业务访问；
3. VM 管理权限仍保留本租户 VM 运维可见性；
4. 资源授权全部使用 IAM 角色 ID，不再比较旧 `app_roles/vm_roles`。

### 1.3 当前问题

- 同一个角色需要在 IAM 页面配功能权限，在应用/VM 页面配资源；
- `IT/运营/采购/人事` 等角色目前 IAM 权限数为 0，主要依赖旧资源映射；
- `app_roles/vm_roles` 使用旧角色 ID，不能直接表达 IAM 角色；
- 部分逻辑仍按 `admin/gm` 角色名兜底；
- 角色详情页无法一次看到权限、应用、VM 和成员；
- 后续增加资源类型时会继续复制关联表。

## 2. 推荐目标模型

### 2.1 角色代表什么

**角色代表稳定的职责和功能权限包，不直接等同于姓名、岗位或组织。**

例如：

| 角色 | 职责 | 功能权限 | 资源授权 |
|---|---|---|---|
| `admin` | 平台超级管理员 | `*` | 无需逐项授权 |
| `executive` | BOSS/高管 | 全局只读、无管理 | `read:all` |
| `department_manager` | 部门主管 | 本部门审批、成员查看 | 部门数据和指定资源 |
| `it_operator` | IT 运维 | VM 查看、连接、可能管理 | 指定应用/VM |
| `procurement_operator` | 采购 | 采购类应用查看 | 采购相关应用 |
| `operations_operator` | 运营 | 运营类应用查看 | 运营相关应用 |
| `hr_operator` | 人事 | 人事类应用查看 | 人事相关应用 |
| `portal_user` | 普通员工 | 基础门户能力 | 按角色或部门授权资源 |

组织、岗位和汇报关系单独存放：

```text
iam_org
iam_employee
iam_user_tenant
```

“总经理”“主管”可以显示为角色名称或员工职务，但系统判断必须依赖稳定的 `role_code`、权限码和资源授权。

### 2.2 四层判断

```text
身份：是谁                 → iam_user
职责：拥有什么功能权限     → iam_role + iam_role_permission
范围：能访问哪些资源       → iam_resource_grant
数据：能看哪些组织数据     → 后续 DataScope
```

### 2.3 新增统一资源授权表

V1 推荐新增：

```text
iam_resource_grant
```

建议字段：

| 字段 | 类型 | 说明 |
|---|---|---|
| `id` | bigint identity | 主键 |
| `tenant_id` | bigint | 租户 |
| `role_id` | bigint | IAM 角色 ID，不是旧角色 ID |
| `resource_type` | varchar(32) | `app` / `vm` |
| `resource_id` | bigint | apps.id / vms.id |
| `effect` | varchar(16) | `allow` / `deny` |
| `source` | varchar(32) | `manual` / `legacy` / `system` |
| `created_at` | timestamptz | 创建时间 |
| `created_by` | bigint | 操作人 |
| `deleted_at` | timestamptz | 软删除 |

唯一约束：

```text
(tenant_id, role_id, resource_type, resource_id)
WHERE deleted_at IS NULL
```

索引：

```text
(tenant_id, resource_type, resource_id)
(tenant_id, role_id, resource_type)
```

## 3. 统一后的授权规则

### 3.1 应用

```text
1. 必须有 portal:app:read
2. 有 portal:app:read:all：查看本租户及已共享的全部启用应用
3. 否则：用户当前租户角色在 iam_resource_grant 中有 app allow
4. portal:app:manage 只用于应用管理页，不代表允许进入业务系统
5. 显式 deny 优先
```

### 3.2 虚拟机

```text
1. 必须有 portal:vm:read
2. 有 portal:vm:manage 或 portal:vm:read:all：查看全部启用 VM
3. 否则：用户当前租户角色在 iam_resource_grant 中有 vm allow
4. 连接 VM 还必须拥有 portal:vm:connect
```

### 3.3 JWT

JWT 仍是身份和会话凭据，不是资源清单。

JWT 保留：

```text
uid
user_id
tid
roles
pv
sid
jti
iss
aud
exp
```

不把应用 ID、VM ID 或完整权限列表塞进 JWT。

后端每次请求：

1. 验签；
2. 校验数据库会话；
3. 读取当前角色和 `perm_version`；
4. 读取当前资源授权；
5. 做最终判断。

前端 JWT 和 `/auth/me` 只用于展示，后端数据库仍是授权权威。

## 4. 配置页面

### 4.1 角色管理

角色详情建议分为四个页签：

```text
基本信息
功能权限
应用可见范围
VM 可见范围
```

同一个角色页面同时展示：

- 已分配用户；
- 功能权限；
- 可见应用；
- 可见 VM；
- 变更审计。

### 4.2 用户管理

用户管理只负责：

- 创建账号；
- 启停账号；
- 分配 IAM 角色；
- 绑定组织和员工。

不在用户页面直接维护大量应用/VM。

### 4.3 应用和 VM 管理

资源页面继续管理：

- 名称；
- URL/IP；
- 图标、分类；
- 启停；
- 排序；
- 凭据。

“可见角色”可以保留为快捷入口，但必须读写统一的
`iam_resource_grant`，不能继续写 `app_roles/vm_roles`。

## 5. 迁移方案

### 阶段 R0：备份与基线

- 备份正式库。
- 导出当前用户、角色、应用、VM、`app_roles`、`vm_roles`。
- 对每个用户保存“可见应用 ID 集合”和“可见 VM ID 集合”作为回归快照。

### 阶段 R1：新增表与回填

Alembic revision：

```text
0008_iam_resource_grants
```

执行：

1. 创建 `iam_resource_grant`。
2. 通过 `iam_role.legacy_role_id` 将 `app_roles` 映射为 IAM 角色授权。
3. 同样迁移 `vm_roles`。
4. 检查无法映射、重复和孤儿记录。

### 阶段 R2：双写

新增环境开关：

```text
RESOURCE_GRANT_MODE=legacy|shadow|new
```

- `legacy`：读取旧表，新表只回填。
- `shadow`：继续读旧表，写入同时写旧表和新表。
- `new`：读取和写入新表，旧表保持只读。

应用/VM 角色配置接口在 `shadow` 阶段双写。

### 阶段 R3：切换读取

切换前校验：

- 9 个角色的应用/VM 集合一致；
- 31 个用户的应用/VM 可见集合一致；
- 33 个应用、23 台 VM 没有资源丢失；
- BOSS 全局只读不增加管理权限；
- 搜索、收藏、RDP 和 API 结果一致。

通过后将模式切到 `new`。

### 阶段 R4：清理兼容逻辑

- 应用/VM 列表只从 `iam_resource_grant` 读取；
- 搜索和 `can_access_resource()` 使用相同服务；
- 删除 `admin/gm` 角色名兜底；
- 应用/VM 管理 API 只接受 IAM 角色 ID；
- 旧 `role_ids` 参数保留一个发布周期并映射到 IAM ID。

### 阶段 R5：旧表归档

观察 30 天：

- 旧 `app_roles/vm_roles` 只读；
- 不再有任何代码引用；
- 完成数据核对；
- 经批准后归档或删除。

## 6. 回滚

- 新表为新增表，回滚代码后可继续读取旧表。
- 在 `shadow` 阶段保留双写，回切成本最低。
- 进入 `new` 前必须保留旧表快照。
- 进入 `new` 后新增授权无法自动回写旧表，回滚必须先导出差异。

## 7. 推荐角色和权限矩阵

| 权限 | admin | executive | department_manager | it_operator | procurement | operations | hr | user |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| profile read/update | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| app read | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| app read all | ✓ | ✓ |  |  |  |  |  |  |
| app manage | ✓ |  |  | 按需 |  |  |  |  |
| vm read | ✓ | ✓ | ✓ | ✓ |  |  |  | ✓ |
| vm read all | ✓ | ✓ |  |  |  |  |  |  |
| vm connect | ✓ | 按需 | 按需 | ✓ |  |  |  | 按需 |
| vm manage | ✓ |  |  | ✓ |  |  |  |  |
| analytics read | ✓ | ✓ | 按需 | 按需 | 按需 | ✓ | 按需 | 按需 |
| audit read | ✓ | 按需 |  |  |  |  |  |  |

资源是否可见继续通过 `iam_resource_grant` 控制。

## 8. 最终原则

```text
账号只属于 IAM
角色只属于 IAM
JWT 只证明身份和会话
功能权限决定“能不能操作”
资源授权决定“能访问哪一个应用/VM”
组织数据范围决定“能看哪些人/部门的数据”
后端数据库是唯一授权权威
```
