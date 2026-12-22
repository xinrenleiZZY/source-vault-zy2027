# ADR 0001：统一鉴权上下文与只读兼容用户路径

- 状态：已采纳
- 日期：2026-12-11

## 背景

业务路由同时使用 `require_permission()` 和 `get_current_user()`，导致同一请求解析两次 Principal。旧用户兼容层在 GET 中同步旧表，用户列表还逐用户查询成员、旧用户和角色，20 个用户产生 197 条 SQL。

## 决策

1. `get_current_user()` 依赖 `get_principal()`，由 FastAPI 复用单次 Principal。
2. `load_legacy_user()` 改为纯只读，不再调用 `sync_user_and_roles()` 或提交事务。
3. 旧表同步只保留在创建、更新、角色变更等写路径。
4. `/api/users` 使用分页、成员、角色批量查询。
5. 用户和资源列表显式禁止加载不需要的 ORM 关系。
6. 不移除旧表、不修改 `id/uid` 契约。

## 数据库影响

- 无表结构 DDL；
- 无表删除；
- 当前 `IAMUser.legacy_user_id` 映射完整；
- 兼容表继续供旧外键和旧接口使用。

## 结果

- 用户列表 SQL：197 → 14；
- 用户列表延迟：约 1.5–1.8 s → 约 0.24–0.37 s；
- GET 用户列表写 SQL：0；
- `/api/auth/me` 重复：消除。

## 回滚

回滚代码即可恢复旧兼容同步行为；数据库无需回滚。
