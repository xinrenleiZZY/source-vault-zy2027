-- =============================================================================
-- 一期_07_bootstrap_admin.sql
--   一期统一登录端 · 兜底管理员
--   PostgreSQL 16 · 依赖：一期_01、02、03；存量环境还依赖 04_migrate_v0
--   执行顺序：必须最后执行（存量环境不得在 04 之前执行）
--
--   原则：
--     1) 已有"admin 角色 + 有效租户成员"的账号时，不改写任何账号；
--     2) 存在 admin 角色但关系不完整时，直接失败，交人工修复；
--     3) 完全不存在有效管理员时，才允许从受控环境变量创建一次性引导账号；
--     4) 禁止在 SQL/Git 中硬编码已知默认口令。
-- =============================================================================

BEGIN;

CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- 临时表只记录“本次新建”的 admin。已有 admin 即使缺少成员/角色，也不在本脚本中扩权，
-- 其数据问题由迁移校验阻断并由管理员按审计流程修复。
CREATE TEMP TABLE _iam_bootstrap_created_admin (
    user_id bigint PRIMARY KEY
) ON COMMIT DROP;

-- 迁移执行器在独立事务中通过 SET LOCAL 注入以下参数，值不得进入命令历史或日志：
--   app.bootstrap_admin_password  必填，至少 12 字符，仅无有效管理员时使用
--   app.bootstrap_admin_username  可选，默认 admin
DO $$
DECLARE
    v_password text := nullif(current_setting('app.bootstrap_admin_password', true), '');
    v_username text := coalesce(
        nullif(current_setting('app.bootstrap_admin_username', true), ''),
        'admin'
    );
    v_has_valid_admin boolean;
    v_has_partial_admin boolean;
    v_user_id bigint;
BEGIN
    SELECT EXISTS (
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
           AND r.tenant_id = 1
           AND r.role_code = 'admin'
           AND r.deleted_at IS NULL
         WHERE u.status = 'active'
           AND u.deleted_at IS NULL
    ) INTO v_has_valid_admin;

    IF v_has_valid_admin THEN
        RETURN;
    END IF;

    SELECT EXISTS (
        SELECT 1
          FROM iam_user_role ur
          JOIN iam_role r
            ON r.id = ur.role_id
           AND r.tenant_id = 1
           AND r.role_code = 'admin'
           AND r.deleted_at IS NULL
         WHERE ur.tenant_id = 1
           AND ur.status = 'active'
           AND ur.deleted_at IS NULL
    ) INTO v_has_partial_admin;

    IF v_has_partial_admin THEN
        RAISE EXCEPTION
            '存在 admin 角色授权但缺少有效账号/租户成员，禁止自动扩权，请人工修复';
    END IF;

    IF v_password IS NULL OR char_length(v_password) < 12 THEN
        RAISE EXCEPTION
            '不存在有效管理员，且 app.bootstrap_admin_password 未提供或少于 12 字符';
    END IF;

    INSERT INTO iam_user (
        tenant_id, username, display_name, user_type, status,
        password_hash, password_alg, must_change_password, remark
    )
    VALUES (
        0,
        v_username,
        '系统管理员',
        'system',
        'active',
        crypt(v_password, gen_salt('bf', 12)),
        'bcrypt',
        true,
        '受控引导账号；首次登录强制改密'
    )
    RETURNING id INTO v_user_id;

    INSERT INTO _iam_bootstrap_created_admin (user_id)
    VALUES (v_user_id);
END $$;

-- 以下两段只给本次新建的 admin 补齐关系；存量 admin 一律由 04 的迁移结果决定。
INSERT INTO iam_user_tenant (
    tenant_id, user_id, is_default, perm_version, status, source, remark
)
SELECT 1, u.id, true, 1, 'active', 'manual', '兜底管理员默认租户成员'
  FROM iam_user u
  JOIN _iam_bootstrap_created_admin b ON b.user_id = u.id
 WHERE u.deleted_at IS NULL
   AND NOT EXISTS (
       SELECT 1
         FROM iam_user_tenant m
        WHERE m.tenant_id = 1
          AND m.user_id = u.id
          AND m.deleted_at IS NULL
   );

INSERT INTO iam_user_role (
    tenant_id, user_id, role_id, grant_source, grant_reason
)
SELECT 1, u.id, r.id, 'manual', '兜底管理员初始化'
  FROM iam_user u
  JOIN _iam_bootstrap_created_admin b ON b.user_id = u.id
  JOIN iam_role r
    ON r.tenant_id = 1
   AND r.role_code = 'admin'
   AND r.deleted_at IS NULL
 WHERE u.deleted_at IS NULL
   AND NOT EXISTS (
       SELECT 1
         FROM iam_user_role ur
        WHERE ur.tenant_id = 1
          AND ur.user_id = u.id
          AND ur.role_id = r.id
          AND ur.deleted_at IS NULL
   );

COMMIT;

-- 验收 SQL：
--   1) SELECT count(*) FROM iam_user u
--        JOIN iam_user_tenant m ON m.user_id=u.id AND m.tenant_id=1 AND m.status='active'
--        JOIN iam_user_role ur ON ur.user_id=u.id AND ur.tenant_id=1
--        JOIN iam_role r ON r.id=ur.role_id AND r.role_code='admin'
--       WHERE u.status='active' AND u.deleted_at IS NULL; -- 必须 >= 1
--   2) SELECT u.username, u.password_hash, u.must_change_password, r.role_code
--        FROM iam_user u
--        JOIN iam_user_role ur ON ur.user_id=u.id
--        JOIN iam_role r ON r.id=ur.role_id
--       WHERE u.username='admin'; -- 存量环境 hash 必须等于迁移前 users.password
