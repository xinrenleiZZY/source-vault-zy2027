# RBAC 权限点接入方案

> **2026-12-04 实施更新**：代码权限目录新增 `aiar:page_advance_add_manage:read`（提前加订管理），
> 当前共 55 个权限点；管理员、管理层只读和运营默认拥有，需由门户管理员导入正式权限目录。
> 门户角色同时决定基础身份和有效权限点；本系统继续负责业务数据范围过滤。

> 依据：门户《第三方系统接入与权限点导入指南》（2026-11-24）
> 应用编码：`aiar`
> 53 个权限点已正式导入，角色已授权，本系统已切换为门户 IAM 权限事实源。

## 一、结论

可以接入门户 IAM 权限点，推荐采用“门户为权限事实源、本系统保留数据范围”的混合模式：

```text
门户 SSO 证明用户身份（uid + tid）
  → 门户角色/权限点决定页面和功能
  → 本系统决定可见业务数据范围
  → 门户权限变化后，本系统重新读取有效权限
```

不建议长期维持当前两套完全独立的权限体系。当前本系统已有 53 个权限点，适合先作为迁移桥接，
验证门户权限点结果与本系统计算结果一致后，再切换为门户单一口径。

## 二、为什么不直接使用 `roles`

门户 JWT 的 `roles` 只是签发时的角色快照，不能代表当前完整权限。正式判断应调用：

```http
GET /api/v1/iam/auth/me/permissions
Authorization: Bearer <portal-jwt>
```

响应：

```json
{
  "items": ["aiar:product:read", "aiar:calculation:execute"],
  "denied": [],
  "is_platform_admin": false
}
```

本系统只消费 `aiar:*` 命名空间和平台管理员 `*`，不直接信任 JWT 中的角色名称。

## 三、方案比较

| 方案 | 优点 | 风险/成本 | 结论 |
| --- | --- | --- | --- |
| 门户 IAM 单一事实源 | 统一管理、权限版本失效、审计完整 | 门户短时不可用会影响授权；需导入权限点和角色配置 | 最终目标 |
| 本系统自治 | 当前代码改动最少、不依赖门户 | 两套账号/角色管理，人员调整容易漂移 | 仅过渡或降级 |
| 双轨影子校验 | 可先验证映射，不影响现网；可平滑切换 | 短期存在两套配置和比对日志 | 推荐上线路径 |

## 四、权限点设计

当前本系统目录为 27 个页面权限和 26 个功能权限。门户编码使用三位格式：

```text
应用编码:资源编码:动作编码
```

建议将页面权限映射为 `read`，写操作使用 `create/update/delete/execute/export/approve/manage`。

示例：

| 本系统权限 | 门户权限点 | 类型 |
| --- | --- | --- |
| `page.dashboard` | `aiar:page_dashboard:read` | menu |
| `page.products` | `aiar:page_products:read` | menu |
| `page.parameters` | `aiar:page_parameters:read` | menu |
| `func.parameters.edit` | `aiar:function_parameters_edit:execute` | api/button |
| `func.calc.single` | `aiar:function_calc_single:execute` | api/button |
| `func.calc.batch` | `aiar:function_calc_batch:execute` | api/button |
| `func.plan.manage` | `aiar:function_plan_manage:execute` | api/button |
| `func.sync.run` | `aiar:function_sync_run:execute` | api/button |
| `func.export.create` | `aiar:function_export_create:execute` | api/button |
| `func.export.download` | `aiar:function_export_download:execute` | api/button |
| `func.permissions.manage` | `aiar:function_permissions_manage:execute` | api/button |

完整映射在实施阶段从 `app/permissions.py` 自动生成 `aiar-permissions.json`，避免手工维护漂移。
门户预检通过前，不把草稿导入正式角色。

## 五、推荐落地阶段

### Phase 0：目录确认

1. 固化 `app_code=aiar`。
2. 确认 53 个权限点的中文名称、类型和 API/菜单映射。
3. 生成门户 JSON/CSV 清单并执行 `dry_run` 预检。
4. 此时不分配任何权限。

### Phase 1：影子读取

1. 服务端携带用户 JWT 调用 `/api/v1/iam/auth/me/permissions`。
2. 按 `(tenant_id, uid)` 缓存门户有效权限，建议 15 秒。
3. 继续使用本系统现有权限判断，同时记录门户结果与本地结果的差异。
4. 不阻塞业务，只输出账号、缺失项、多余项和平台管理员标记。

### Phase 2：门户角色配置

1. 门户管理员导入 `aiar:*` 目录。
2. 按现有身份建立门户角色模板：
   - 管理员
   - 补货主管
   - 运营
   - 助理
   - 数据运维
   - 管理层只读
   - 访客
3. 门户完成角色权限勾选和账号角色分配。
4. 本系统复核每个测试账号的页面、按钮和 API。

### Phase 3：切换执行

1. 后端接口优先按门户权限点返回 403/200。
2. 前端导航和按钮改读 `/api/auth/me` 下发的门户有效权限。
3. 本系统“权限管理”页面改为门户权限只读状态，或直接下线。
4. 保留本地业务数据范围过滤，例如本人负责的 ASIN。

### Phase 4：收口

1. 观察期无差异后，冻结本地角色模板和账号覆盖编辑。
2. 保留最近一次门户权限缓存作为门户短时不可用时的降级数据。
3. 删除重复的角色授权事实源，避免双重管理。

## 六、本系统建议保留的权限边界

即使采用门户 IAM，以下能力仍建议由本系统负责：

- ASIN、店铺、负责人等业务数据范围过滤；
- 高风险任务的二次确认；
- 任务发起人、审批和审计记录；
- 本地缓存、限流和接口级参数校验；
- 管理接口的服务端最终鉴权。

门户负责账号是否启用、角色和权限点；本系统负责“该用户在此业务资源范围内能做什么”。

## 七、接入风险

| 风险 | 处理 |
| --- | --- |
| 门户短时不可用 | 权限缓存 + 明确降级策略；高风险写操作不降级 |
| 角色/权限刚变更 | 门户 `pv`/权限版本会使旧 token 失效；本系统遇 401 重新 SSO |
| 本地与门户权限漂移 | 先影子比对，再切换；切换后禁止双写 |
| 页面权限与 API 权限不一致 | 使用同一权限 key 表；前端隐藏只做体验，后端必须校验 |
| 自定义角色过多 | 以门户角色模板管理，本系统不再维护逐账号页面权限 |

## 八、需要门户管理员配合

1. 在应用管理确认 `app_code=aiar`；
2. 导入权限点清单并预检；
3. 创建/确认业务角色；
4. 为角色勾选 `aiar:*` 权限；
5. 给测试账号分配角色；
6. 提供一个平台管理员、一个业务主管、一个普通运营、一个访客测试账号。

## 九、当前状态

Phase 0–3 已完成。本系统页面与功能授权读取门户
`/api/v1/iam/auth/me/permissions`；本地权限方案仅保留为关闭 IAM 开关时的回退配置。
