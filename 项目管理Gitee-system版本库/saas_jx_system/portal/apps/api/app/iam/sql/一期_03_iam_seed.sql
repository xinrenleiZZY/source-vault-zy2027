-- =============================================================================
-- 一期_03_iam_seed.sql
--   一期统一登录端 · 基础种子（租户 / 权限码 / 角色）
--   PostgreSQL 16 · 依赖：一期_01_iam_core.sql、一期_02_iam_rbac.sql
--   执行顺序（新库）：01 → 02 → 03 → 05 → 06 → 07_bootstrap_admin
--   执行顺序（存量库）：01 → 02 → 03 → 05 → 06 → 08_vms_credential
--             → 04_migrate_v0 → 07_bootstrap_admin
--
--   本脚本不创建任何账号，避免存量迁移时按用户名去重而跳过真实管理员。
--   默认管理员由 07_bootstrap_admin.sql 在存量迁移之后"仅缺失时"创建。
--   幂等：全部使用 ON CONFLICT DO NOTHING，可重复执行
-- =============================================================================

BEGIN;

-- -----------------------------------------------------------------------------
-- 1. 租户（一期只有集团 1 行；tenant_id = id = 1）
-- -----------------------------------------------------------------------------
INSERT INTO iam_tenant (tenant_id, code, name, short_name, tenant_type, locale, time_zone, status)
VALUES (
    1,               -- 隔离键（= id）
    'hzxjt',         -- 租户编码
    '汇挚鑫集团',    -- 租户全称
    '汇挚鑫',        -- 租户简称
    'group',         -- 类型：集团
    'zh-CN',         -- 默认语言
    'Asia/Shanghai', -- 默认时区
    'active'         -- 状态：正常
)
ON CONFLICT DO NOTHING;

-- -----------------------------------------------------------------------------
-- 2. 权限码目录（全局 tenant_id = 0）
--    命名规范：模块:资源:动作；一期按实际受保护路由登记权限点 + 1 个全局超级权限
-- -----------------------------------------------------------------------------
INSERT INTO iam_permission (tenant_id, code, perm_name, perm_type, module_code, resource_code, action_code, is_system, status)
VALUES
    -- 用户管理
    (0, 'iam:user:read',            '用户查看',       'api', 'iam', 'user',       'read',            true, 'enabled'),
    (0, 'iam:user:create',          '用户新建',       'api', 'iam', 'user',       'create',          true, 'enabled'),
    (0, 'iam:user:update',          '用户修改',       'api', 'iam', 'user',       'update',          true, 'enabled'),
    (0, 'iam:user:disable',         '用户停用',       'api', 'iam', 'user',       'disable',         true, 'enabled'),
    (0, 'iam:user:reset-password',  '重置用户密码',   'api', 'iam', 'user',       'reset-password',  true, 'enabled'),
    -- 角色管理
    (0, 'iam:role:read',            '角色查看',       'api', 'iam', 'role',       'read',            true, 'enabled'),
    (0, 'iam:role:create',          '角色新建',       'api', 'iam', 'role',       'create',          true, 'enabled'),
    (0, 'iam:role:update',          '角色修改',       'api', 'iam', 'role',       'update',          true, 'enabled'),
    (0, 'iam:role:delete',          '角色删除',       'api', 'iam', 'role',       'delete',          true, 'enabled'),
    (0, 'iam:role:assign',          '角色分配',       'api', 'iam', 'role',       'assign',          true, 'enabled'),
    -- 权限管理
    (0, 'iam:permission:read',      '权限查看',       'api', 'iam', 'permission', 'read',            true, 'enabled'),
    (0, 'iam:permission:assign',    '权限配置',       'api', 'iam', 'permission', 'assign',          true, 'enabled'),
    -- 租户与日志
    (0, 'iam:tenant:read',          '租户查看',       'api', 'iam', 'tenant',     'read',            true, 'enabled'),
    (0, 'iam:tenant:manage',        '租户管理',       'api', 'iam', 'tenant',     'manage',          true, 'enabled'),
    (0, 'iam:log:read',             '登录日志查看',   'api', 'iam', 'log',        'read',            true, 'enabled'),
    (0, 'iam:profile:read',         '个人资料查看',   'api', 'iam', 'profile',    'read',            true, 'enabled'),
    (0, 'iam:profile:update',       '个人资料修改',   'api', 'iam', 'profile',    'update',          true, 'enabled'),
    (0, 'iam:audit:read',           '审计日志查看',   'api', 'iam', 'audit',      'read',            true, 'enabled'),
    (0, 'portal:app:read',          '门户应用查看',   'api', 'portal', 'app',     'read',            true, 'enabled'),
    (0, 'portal:app:manage',        '门户应用管理',   'api', 'portal', 'app',     'manage',          true, 'enabled'),
    (0, 'portal:vm:read',           '虚拟桌面查看',   'api', 'portal', 'vm',      'read',            true, 'enabled'),
    (0, 'portal:vm:connect',        '虚拟桌面连接',   'api', 'portal', 'vm',      'connect',         true, 'enabled'),
    (0, 'portal:vm:manage',         '虚拟桌面管理',   'api', 'portal', 'vm',      'manage',          true, 'enabled'),
    (0, 'portal:vm:remind',         '虚拟桌面提醒',   'api', 'portal', 'vm',      'remind',          true, 'enabled'),
    (0, 'portal:search:read',       '门户搜索使用',   'api', 'portal', 'search',  'read',            true, 'enabled'),
    (0, 'portal:notification:read', '通知查看',       'api', 'portal', 'notification', 'read',         true, 'enabled'),
    (0, 'portal:notification:write','通知确认',       'api', 'portal', 'notification', 'write',        true, 'enabled'),
    (0, 'portal:analytics:read',    '门户统计查看',   'api', 'portal', 'analytics', 'read',            true, 'enabled'),
    (0, 'portal:feishu:manage',     '飞书绑定管理',   'api', 'portal', 'feishu',   'manage',          true, 'enabled')
ON CONFLICT DO NOTHING;

-- 全局超级权限：仅内置 admin 角色默认绑定；require_perm 必须先识别 "*"。
INSERT INTO iam_permission (
    tenant_id, code, perm_name, perm_type, module_code, resource_code,
    action_code, is_wildcard, is_system, status
)
VALUES (
    0, '*', '全局超级权限', 'api', '*', '*',
    '*', true, true, 'enabled'
)
ON CONFLICT DO NOTHING;

-- -----------------------------------------------------------------------------
-- 3. 角色（租户 1 内）
--    admin：内置系统角色，不可手工分配；gm/user：可分配业务角色
-- -----------------------------------------------------------------------------
INSERT INTO iam_role (tenant_id, role_code, role_name, role_type, scope_level, is_system, is_assignable, status, description)
VALUES
    (1, 'admin', '系统管理员', 'system',   'tenant', true,  false, 'enabled', '全部功能权限；不建议日常使用'),
    (1, 'user',  '普通用户',   'custom',   'tenant', false, true,  'enabled', '默认角色，仅登录与个人功能'),
    (1, 'gm',    '总经理',     'business', 'tenant', false, true,  'enabled', '只读管理 + 门户查看（二期扩展）')
ON CONFLICT DO NOTHING;

-- admin：仅绑定保留码 "*"。新增权限点时无需逐条回填 admin，避免漏授权。
INSERT INTO iam_role_permission (tenant_id, role_id, permission_id, effect, remark)
SELECT 1, r.id, p.id, 'allow', '初始化：管理员全量权限'
  FROM iam_role r
  JOIN iam_permission p ON p.tenant_id = 0 AND p.deleted_at IS NULL
 WHERE r.tenant_id = 1 AND r.role_code = 'admin' AND r.deleted_at IS NULL
   AND p.code = '*'
ON CONFLICT DO NOTHING;

-- gm：只读权限（用户/角色/权限/日志查看）
INSERT INTO iam_role_permission (tenant_id, role_id, permission_id, effect, remark)
SELECT 1, r.id, p.id, 'allow', '初始化：总经理只读'
  FROM iam_role r
  JOIN iam_permission p
    ON p.tenant_id = 0 AND p.deleted_at IS NULL
   AND p.code IN (
       'iam:user:read', 'iam:role:read', 'iam:permission:read',
       'iam:log:read', 'iam:audit:read', 'iam:profile:read',
       'iam:profile:update', 'portal:app:read', 'portal:app:manage',
       'portal:vm:read', 'portal:vm:connect', 'portal:vm:manage',
       'portal:vm:remind', 'portal:search:read',
       'portal:notification:read', 'portal:notification:write',
       'portal:analytics:read', 'portal:feishu:manage'
   )
 WHERE r.tenant_id = 1 AND r.role_code = 'gm' AND r.deleted_at IS NULL
ON CONFLICT DO NOTHING;

-- user：登录后的门户基础能力；资源列表仍按 app_roles/vm_roles 过滤。
INSERT INTO iam_role_permission (tenant_id, role_id, permission_id, effect, remark)
SELECT 1, r.id, p.id, 'allow', '初始化：普通用户门户能力'
  FROM iam_role r
  JOIN iam_permission p
    ON p.tenant_id = 0 AND p.deleted_at IS NULL
   AND p.code IN (
       'iam:profile:read', 'iam:profile:update', 'portal:app:read',
       'portal:vm:read', 'portal:vm:connect', 'portal:search:read',
       'portal:notification:read', 'portal:notification:write',
       'portal:analytics:read', 'portal:feishu:manage'
   )
 WHERE r.tenant_id = 1 AND r.role_code = 'user' AND r.deleted_at IS NULL
ON CONFLICT DO NOTHING;

COMMIT;

-- =============================================================================
-- 执行后自检（人工核对）
--   租户：                 SELECT id, tenant_id, code, name, status FROM iam_tenant;
--   权限码数量（预期 >= 30）： SELECT count(*) FROM iam_permission WHERE tenant_id = 0 AND deleted_at IS NULL;
--   角色与权限数：          SELECT r.role_code, count(*) FROM iam_role r
--                            LEFT JOIN iam_role_permission rp ON rp.role_id = r.id GROUP BY 1 ORDER BY 1;
--   超级权限唯一性：        SELECT count(*) FROM iam_permission
--                            WHERE code = '*' AND is_wildcard AND is_system AND deleted_at IS NULL;
--
-- 注意：
--   1) 本脚本不处理账号。存量环境必须先完成 04_migrate_v0.sql，再执行 07_bootstrap_admin.sql。
--   2) 07 只在不存在 admin 账号时创建兜底管理员；已有 admin 的密码哈希必须保留。
--   3) 生产环境建议把 admin 换成实名账号，admin 仅保留为灾备并纳入审计。
-- =============================================================================
