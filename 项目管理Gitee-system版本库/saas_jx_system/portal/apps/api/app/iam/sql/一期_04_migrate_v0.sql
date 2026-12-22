-- =============================================================================
-- 一期_04_migrate_v0.sql
--   从现网 v0（2026-11-19 盘点为 1 库 13 表）迁移 IAM 部分到一期结构
--   迁移对象：users / roles / user_roles  →  iam_user / iam_role / iam_user_role
--   不迁移：apps / app_roles / vms / vm_roles / notifications（门户与消息二期）
--
--   前置条件：
--     1) 01_iam_core、02_iam_rbac、03_iam_seed 已执行
--        05_iam_session、06_sys_audit 可先可后
--     2) 旧表在同一 portal 库的 public schema
--     3) 已做 pg_dump 备份；并在测试库空跑验证过
--     4) 本脚本不得与 07_bootstrap_admin 调换顺序；07 必须最后执行
--   迁移协议：
--     · 旧表保留不删（双写/回滚窗口），本脚本只“复制”到新表
--     · 幂等：所有插入均带 NOT EXISTS / ON CONFLICT，可重复执行
--     · 密码沿用旧 users.password（bcrypt），不重置、用户无感
-- =============================================================================

BEGIN;

-- 0. 强制前置校验：数据不满足映射条件时直接失败，不允许静默跳过或合并账号。
DO $$
BEGIN
    IF EXISTS (
        SELECT 1
          FROM users
         WHERE btrim(COALESCE(username, '')) <> ''
         GROUP BY btrim(username)
        HAVING count(*) > 1
    ) THEN
        RAISE EXCEPTION '迁移中止：users.username 去空格后存在重复值，请先人工归并';
    END IF;

    IF EXISTS (
        SELECT 1
          FROM users
         WHERE btrim(COALESCE(username, '')) = ''
    ) THEN
        RAISE EXCEPTION '迁移中止：存在空用户名账号，请先人工处理';
    END IF;

    IF EXISTS (
        SELECT 1
          FROM users
         WHERE password IS NULL OR btrim(password) = ''
    ) THEN
        RAISE EXCEPTION '迁移中止：存在空密码哈希账号，请先人工处理';
    END IF;

    IF EXISTS (
        SELECT 1
          FROM users
         WHERE password !~ '^\$2[aby]\$'
    ) THEN
        RAISE EXCEPTION '迁移中止：password 不是已支持的 bcrypt($2a/$2b/$2y) 格式';
    END IF;

    IF EXISTS (
        SELECT 1
          FROM users
         WHERE btrim(COALESCE(to_jsonb(users)->>'email', '')) <> ''
         GROUP BY lower(btrim(to_jsonb(users)->>'email'))
        HAVING count(*) > 1
    ) THEN
        RAISE EXCEPTION '迁移中止：users.email 忽略大小写后存在重复值';
    END IF;

    IF EXISTS (
        SELECT 1
          FROM roles
         WHERE btrim(COALESCE(name, '')) <> ''
         GROUP BY lower(btrim(name))
        HAVING count(*) > 1
    ) THEN
        RAISE EXCEPTION '迁移中止：roles.name 转小写后存在重复 role_code，请先人工归并';
    END IF;
END $$;

-- -----------------------------------------------------------------------------
-- 0.1 迁移前人工体检（脚本前置校验之外的可读报告）
-- -----------------------------------------------------------------------------
-- 0.1 新旧账号数对照
-- SELECT (SELECT count(*) FROM users) AS v0_users,
--        (SELECT count(*) FROM iam_user WHERE deleted_at IS NULL) AS v1_users;
--
-- 0.2 用户名重复/空白检查（新表为全局唯一，冲突会在这里暴露）
-- SELECT username, count(*) FROM users GROUP BY username HAVING count(*) > 1;
-- SELECT id, username FROM users WHERE btrim(COALESCE(username,'')) = '';
--
-- 0.3 旧角色清单（确认 name → role_code 小写后无冲突）
-- SELECT id, name, is_system FROM roles ORDER BY id;
--
-- 0.4 旧用户角色关联是否有孤儿
-- SELECT count(*) FROM user_roles ur
--  WHERE NOT EXISTS (SELECT 1 FROM users u WHERE u.id = ur.user_id)
--     OR NOT EXISTS (SELECT 1 FROM roles r WHERE r.id = ur.role_id);

-- -----------------------------------------------------------------------------
-- 1. 账号：users → iam_user（全局账号，tenant_id=0）
--    字段映射：
--      users.id            → iam_user.legacy_user_id（持久映射，不复用新表 ID）
--      users.username      → iam_user.username（全局唯一）
--      users.password      → iam_user.password_hash（bcrypt 原样搬）
--      users.display_name  → iam_user.display_name（空则回填 username）
--      users.email         → iam_user.email（保留资料能力，不作为登录标识）
--      users.avatar_url    → iam_user.avatar_url
--      users.enabled       → iam_user.status（true→active / false→disabled）
--      旧 users.id 同时写入 legacy_user_id，供外部系统和旧 JWT 兼容；映射失败必须 fail-closed
-- -----------------------------------------------------------------------------
INSERT INTO iam_user (
    tenant_id, username, display_name, email, legacy_user_id,
    user_type, avatar_url, status,
    password_hash, password_alg, password_changed_at, must_change_password,
    created_at, updated_at
)
SELECT
    0,                                                              -- 全局账号固定0
    btrim(u.username),                                              -- 登录名
    COALESCE(NULLIF(btrim(u.display_name), ''), btrim(u.username)), -- 显示名（空则用登录名）
    NULLIF(btrim(COALESCE(to_jsonb(u)->>'email', '')), ''),         -- 邮箱资料（旧列可选）
    u.id,                                                           -- 旧 ID 持久映射
    'internal',                                                     -- 一期默认内部账号
    u.avatar_url,                                                   -- 头像
    CASE WHEN u.enabled THEN 'active' ELSE 'disabled' END,          -- 启用状态映射
    u.password,                                                     -- 旧 bcrypt 哈希
    'bcrypt',                                                       -- 旧系统 bcrypt
    COALESCE(
        NULLIF(to_jsonb(u)->>'updated_at', '')::timestamptz,
        NULLIF(to_jsonb(u)->>'created_at', '')::timestamptz,
        now()
    ),                                                              -- 密码变更时间（旧列可选）
    false,                                                          -- 迁移不强制改密
    COALESCE(NULLIF(to_jsonb(u)->>'created_at', '')::timestamptz, now()), -- 创建时间（旧列可选）
    COALESCE(NULLIF(to_jsonb(u)->>'updated_at', '')::timestamptz, now())  -- 更新时间（旧列可选）
FROM users u
WHERE btrim(COALESCE(u.username, '')) <> ''                          -- 跳过空用户名
  AND NOT EXISTS (
      SELECT 1 FROM iam_user x
       WHERE x.username = btrim(u.username) AND x.deleted_at IS NULL -- 幂等：已迁移则跳过
  );

-- -----------------------------------------------------------------------------
-- 2. 角色：roles → iam_role（租户 1；name → role_code 小写）
--    字段映射：
--      roles.name        → iam_role.role_code（lower） / role_name（原名）
--      roles.id          → iam_role.legacy_role_id（旧可见性表兼容键）
--      roles.is_system   → role_type=system、is_system=true
--      roles.description → description
-- -----------------------------------------------------------------------------
INSERT INTO iam_role (
    tenant_id, role_code, role_name, legacy_role_id, role_type, scope_level,
    is_system, is_assignable, status, description, created_at, updated_at
)
SELECT
    1,                                                              -- 一期租户1
    lower(btrim(r.name)),                                           -- 角色编码（小写）
    btrim(r.name),                                                  -- 角色名称
    r.id,                                                           -- 旧角色 ID 持久映射
    CASE WHEN r.is_system THEN 'system' ELSE 'custom' END,          -- 角色类型
    'tenant',                                                       -- 作用层级
    COALESCE(r.is_system, false),                                   -- 是否系统角色
    true,                                                           -- 允许手工分配
    'enabled',                                                      -- 状态
    r.description,                                                  -- 描述
    COALESCE(NULLIF(to_jsonb(r)->>'created_at', '')::timestamptz, now()), -- 创建时间（旧列可选）
    now()                                                           -- 更新时间
FROM roles r
WHERE btrim(COALESCE(r.name, '')) <> ''
  AND NOT EXISTS (
      SELECT 1 FROM iam_role x
       WHERE x.tenant_id = 1
         AND x.role_code = lower(btrim(r.name))
         AND x.deleted_at IS NULL
  );

-- 种子角色可能先于迁移创建，INSERT 按 role_code 跳过后在这里补齐旧 ID 映射。
UPDATE iam_role ir
   SET legacy_role_id = r.id,
       updated_at = now()
  FROM roles r
 WHERE ir.tenant_id = 1
   AND ir.deleted_at IS NULL
   AND ir.legacy_role_id IS NULL
   AND ir.role_code = lower(btrim(r.name));

-- -----------------------------------------------------------------------------
-- 3. 成员关系：每个旧账号 → 租户 1 一条（is_default=true）
--    说明：一期单租户迁移；未来多租户成员由管理端另建
-- -----------------------------------------------------------------------------
INSERT INTO iam_user_tenant (tenant_id, user_id, is_default, perm_version, status, source, remark)
SELECT
    1,          -- 租户1
    u.id,       -- 新账号ID
    true,       -- 默认租户
    1,          -- 初始权限版本
    'active',   -- 成员状态
    'migrate',  -- 来源
    'v0 迁移：单租户默认成员'
FROM iam_user u
WHERE u.deleted_at IS NULL
  AND NOT EXISTS (
      SELECT 1 FROM iam_user_tenant m
       WHERE m.tenant_id = 1 AND m.user_id = u.id AND m.deleted_at IS NULL
  );

-- -----------------------------------------------------------------------------
-- 4. 用户角色：user_roles → iam_user_role（tenant_id=1）
--    说明：触发器会同步递增对应 iam_user_tenant.perm_version
-- -----------------------------------------------------------------------------
INSERT INTO iam_user_role (tenant_id, user_id, role_id, grant_source, grant_reason)
SELECT
    1,              -- 租户1
    iu.id,          -- 新账号ID
    ir.id,          -- 新角色ID
    'migrate',      -- 来源
    'v0 迁移：user_roles'
FROM user_roles ur
JOIN users u
       ON u.id = ur.user_id                                   -- 旧用户
JOIN iam_user iu
       ON iu.username = btrim(u.username) AND iu.deleted_at IS NULL  -- 按用户名关联新账号
JOIN roles r
       ON r.id = ur.role_id                                   -- 旧角色
JOIN iam_role ir
       ON ir.tenant_id = 1
      AND ir.role_code = lower(btrim(r.name))
      AND ir.deleted_at IS NULL                               -- 按角色编码关联新角色
WHERE NOT EXISTS (
      SELECT 1 FROM iam_user_role x
       WHERE x.tenant_id = 1
         AND x.user_id = iu.id
         AND x.role_id = ir.id
         AND x.deleted_at IS NULL
  );

-- -----------------------------------------------------------------------------
-- 5. 迁移后核对（人工执行）
-- -----------------------------------------------------------------------------
-- 账号：        SELECT count(*) FROM iam_user WHERE deleted_at IS NULL AND tenant_id = 0;
-- 成员：        SELECT count(*) FROM iam_user_tenant WHERE deleted_at IS NULL;
-- 角色：        SELECT role_code, count(*) FROM iam_role WHERE tenant_id = 1 GROUP BY 1 ORDER BY 1;
-- 授权：        SELECT r.role_code, count(*) FROM iam_user_role ur JOIN iam_role r ON r.id = ur.role_id GROUP BY 1;
-- 孤儿检查（应为0）：
--   SELECT count(*) FROM iam_user u WHERE u.deleted_at IS NULL
--    AND NOT EXISTS (SELECT 1 FROM iam_user_tenant m WHERE m.user_id = u.id AND m.deleted_at IS NULL);
--   SELECT count(*) FROM iam_user_role ur
--    WHERE NOT EXISTS (SELECT 1 FROM iam_user_tenant m
--                       WHERE m.tenant_id = ur.tenant_id AND m.user_id = ur.user_id AND m.deleted_at IS NULL);

-- 6. 强制迁移后校验：任何静默漏迁都中止整个事务
DO $$
BEGIN
    IF EXISTS (
        SELECT 1
          FROM users u
          LEFT JOIN iam_user iu
            ON iu.username = btrim(u.username)
           AND iu.deleted_at IS NULL
         WHERE btrim(COALESCE(u.username, '')) <> ''
           AND (iu.id IS NULL OR iu.password_hash IS DISTINCT FROM u.password)
    ) THEN
        RAISE EXCEPTION '迁移后校验失败：存在未映射账号或密码哈希不一致';
    END IF;

    IF EXISTS (
        SELECT 1
          FROM users
         WHERE btrim(username) = 'admin'
    ) AND NOT EXISTS (
        SELECT 1
          FROM iam_user u
          JOIN iam_user_tenant m
            ON m.user_id = u.id
           AND m.tenant_id = 1
           AND m.status = 'active'
           AND m.deleted_at IS NULL
          JOIN iam_user_role ur
            ON ur.user_id = u.id
           AND ur.tenant_id = 1
           AND ur.status = 'active'
           AND ur.deleted_at IS NULL
          JOIN iam_role r
            ON r.id = ur.role_id
           AND r.role_code = 'admin'
           AND r.deleted_at IS NULL
         WHERE u.username = 'admin'
           AND u.status = 'active'
           AND u.deleted_at IS NULL
    ) THEN
        RAISE EXCEPTION '迁移后校验失败：admin 账号/成员/管理角色不完整，禁止继续上线';
    END IF;
END $$;

COMMIT;

-- =============================================================================
-- 回滚要点
--   1) 新表整体删除即可回到 v0（旧表从未被改动）：
--      DROP TABLE IF EXISTS iam_user_role, iam_role_permission, iam_permission,
--                           iam_refresh_token, iam_user_session, iam_login_log,
--                           iam_user_tenant, iam_role, iam_user, iam_tenant CASCADE;
--   2) 迁移完成、业务切换成功后，旧表 users/roles/user_roles 再按计划下线；
--      下线前保持“新表写入 + 旧表只读”或双写（按实施计划 P1）。
-- =============================================================================
