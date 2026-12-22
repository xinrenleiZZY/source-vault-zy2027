-- =============================================================================
-- 一期_02_iam_rbac.sql
--   一期统一登录端 · RBAC（全局权限目录 + 租户内角色/授权）
--   PostgreSQL 16 · 依赖：一期_01_iam_core.sql
--   执行顺序（新库）：01_iam_core → 02_iam_rbac → 03_iam_seed → 05_iam_session
--             → 06_sys_audit → 07_bootstrap_admin
--   执行顺序（存量库）：01 → 02 → 03 → 05 → 06 → 08_vms_credential
--             → 04_migrate_v0 → 07_bootstrap_admin
--   一期不做：角色继承 iam_role_inherit、组织维度 scope_org_id、数据权限、菜单
-- =============================================================================

BEGIN;

-- -----------------------------------------------------------------------------
-- 1. iam_permission —— 全局功能权限目录（tenant_id 固定 0）
--    权限码格式：模块:资源:动作，如 iam:user:read（支持通配 iam:*:*）
--    全局超级权限使用保留码 "*"；仅内置 admin 角色默认绑定，require_perm 需优先处理
-- -----------------------------------------------------------------------------
CREATE TABLE iam_permission (
    id            bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY, -- 主键
    tenant_id     bigint      NOT NULL DEFAULT 0,                       -- 全局目录固定0
    created_at    timestamptz NOT NULL DEFAULT now(),                   -- 创建时间
    created_by    bigint      NULL,                                     -- 创建人用户ID
    updated_at    timestamptz NOT NULL DEFAULT now(),                   -- 更新时间
    updated_by    bigint      NULL,                                     -- 更新人用户ID
    deleted_at    timestamptz NULL,                                     -- 软删除时间
    version       integer     NOT NULL DEFAULT 0,                       -- 乐观锁版本号

    parent_id     bigint       NULL,                                    -- 父权限ID，自引用构成权限树
    code          varchar(128) NOT NULL,                                -- 权限码，全局唯一（模块:资源:动作）
    perm_name     varchar(100) NOT NULL,                                -- 权限中文名（授权树展示）
    perm_type     varchar(32)  NOT NULL DEFAULT 'api',                  -- 类型：module/menu/button/api/field
    module_code   varchar(64)  NOT NULL DEFAULT '',                     -- 模块段（冗余，便于按模块检索）
    resource_code varchar(64)  NOT NULL DEFAULT '',                     -- 资源段
    action_code   varchar(32)  NOT NULL DEFAULT '',                     -- 动作段（通配为 *）
    http_method   varchar(16)  NULL,                                    -- API权限绑定的HTTP方法
    path_pattern  varchar(200) NULL,                                    -- API权限绑定的路径模板
    perm_level    integer      NOT NULL DEFAULT 1,                      -- 树层级，根=1
    ancestors     varchar(1000) NOT NULL DEFAULT '/',                   -- 权限树全路径（含自身）
    is_wildcard   boolean      NOT NULL DEFAULT false,                  -- 是否通配权限
    is_system     boolean      NOT NULL DEFAULT false,                  -- 系统内置，不可删除
    field_mask    jsonb        NOT NULL DEFAULT '{}'::jsonb,            -- 字段脱敏配置（三期使用）
    sort_order    integer      NOT NULL DEFAULT 0,                      -- 授权树排序号
    status        varchar(32)  NOT NULL DEFAULT 'enabled',              -- 状态 enabled/disabled
    description   varchar(500) NULL,                                    -- 权限说明

    CONSTRAINT fk_iam_permission_parent FOREIGN KEY (parent_id)
        REFERENCES iam_permission (id) ON DELETE RESTRICT,
    CONSTRAINT ck_iam_permission_global CHECK (tenant_id = 0),
    CONSTRAINT ck_iam_permission_type   CHECK (perm_type IN ('module', 'menu', 'button', 'api', 'field')),
    CONSTRAINT ck_iam_permission_method CHECK (http_method IS NULL OR http_method IN ('GET', 'POST', 'PUT', 'PATCH', 'DELETE', '*')),
    CONSTRAINT ck_iam_permission_status CHECK (status IN ('enabled', 'disabled')),
    CONSTRAINT ck_iam_permission_code_format
        CHECK (
            code = '*'
            OR code ~ '^[a-z][a-z0-9_-]*(:[a-z0-9_*.-]+){1,3}$'
        ),
    CONSTRAINT ck_iam_permission_level CHECK (perm_level >= 1)
);

CREATE UNIQUE INDEX uk_iam_permission_code
    ON iam_permission (code) WHERE deleted_at IS NULL;
CREATE INDEX idx_iam_permission_parent
    ON iam_permission (parent_id) WHERE deleted_at IS NULL;
CREATE INDEX idx_iam_permission_module
    ON iam_permission (module_code, perm_type) WHERE deleted_at IS NULL;
CREATE INDEX idx_iam_permission_ancestors
    ON iam_permission (ancestors varchar_pattern_ops) WHERE deleted_at IS NULL;

COMMENT ON TABLE  iam_permission IS '功能权限编码目录（全局）。编码格式 模块:资源:动作，如 iam:user:read；"*" 为全局超级权限';
COMMENT ON COLUMN iam_permission.id            IS '主键ID';
COMMENT ON COLUMN iam_permission.tenant_id     IS '全局目录固定0';
COMMENT ON COLUMN iam_permission.created_at    IS '创建时间';
COMMENT ON COLUMN iam_permission.created_by    IS '创建人';
COMMENT ON COLUMN iam_permission.updated_at    IS '更新时间';
COMMENT ON COLUMN iam_permission.updated_by    IS '更新人';
COMMENT ON COLUMN iam_permission.deleted_at    IS '软删除时间';
COMMENT ON COLUMN iam_permission.version       IS '乐观锁版本号';
COMMENT ON COLUMN iam_permission.parent_id     IS '父权限ID，NULL=根';
COMMENT ON COLUMN iam_permission.code          IS '权限码，全局唯一（模块:资源:动作）；"*" 为全局超级权限';
COMMENT ON COLUMN iam_permission.perm_name     IS '权限中文名（授权树展示）';
COMMENT ON COLUMN iam_permission.perm_type     IS '权限类型 module/menu/button/api/field';
COMMENT ON COLUMN iam_permission.module_code   IS '模块段（如 iam）';
COMMENT ON COLUMN iam_permission.resource_code IS '资源段（如 user）';
COMMENT ON COLUMN iam_permission.action_code   IS '动作段（如 read），通配为 *';
COMMENT ON COLUMN iam_permission.http_method   IS 'API权限绑定的HTTP方法，NULL=不限';
COMMENT ON COLUMN iam_permission.path_pattern  IS 'API权限绑定的路径模板';
COMMENT ON COLUMN iam_permission.perm_level    IS '树层级，根=1';
COMMENT ON COLUMN iam_permission.ancestors     IS '权限树全路径（含自身），如 /1/5/9/';
COMMENT ON COLUMN iam_permission.is_wildcard   IS '是否通配权限';
COMMENT ON COLUMN iam_permission.is_system     IS '系统内置权限，不可删除';
COMMENT ON COLUMN iam_permission.field_mask    IS '字段脱敏配置（三期），如 {"salary":"mask"}';
COMMENT ON COLUMN iam_permission.sort_order    IS '授权树排序号';
COMMENT ON COLUMN iam_permission.status        IS '状态 enabled/disabled';
COMMENT ON COLUMN iam_permission.description   IS '权限说明';

-- -----------------------------------------------------------------------------
-- 2. iam_role —— 租户内角色
--    一期不做继承（parent_id/角色继承二期再加）
-- -----------------------------------------------------------------------------
CREATE TABLE iam_role (
    id            bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY, -- 主键
    tenant_id     bigint      NOT NULL,                                 -- 所属租户ID
    created_at    timestamptz NOT NULL DEFAULT now(),                   -- 创建时间
    created_by    bigint      NULL,                                     -- 创建人用户ID
    updated_at    timestamptz NOT NULL DEFAULT now(),                   -- 更新时间
    updated_by    bigint      NULL,                                     -- 更新人用户ID
    deleted_at    timestamptz NULL,                                     -- 软删除时间
    version       integer     NOT NULL DEFAULT 0,                       -- 乐观锁版本号

    role_code     varchar(64)  NOT NULL,                                -- 角色编码，租户内唯一（程序引用）
    role_name     varchar(100) NOT NULL,                                -- 角色名称，租户内唯一
    legacy_role_id bigint      NULL,                                    -- v0 roles.id；旧 app_roles/vm_roles 兼容映射
    role_type     varchar(32)  NOT NULL DEFAULT 'custom',               -- 角色类型 system/business/custom/app
    scope_level   varchar(32)  NOT NULL DEFAULT 'tenant',               -- 作用层级 platform/tenant/org
    is_system     boolean      NOT NULL DEFAULT false,                  -- 内置系统角色，不可删/不可改码
    is_assignable boolean      NOT NULL DEFAULT true,                   -- 是否允许手工分配
    sort_order    integer      NOT NULL DEFAULT 0,                      -- 排序号
    status        varchar(32)  NOT NULL DEFAULT 'enabled',              -- 状态 enabled/disabled
    description   varchar(500) NULL,                                    -- 角色说明
    remark        varchar(500) NULL,                                    -- 备注

    CONSTRAINT fk_iam_role_tenant FOREIGN KEY (tenant_id)
        REFERENCES iam_tenant (id) ON DELETE RESTRICT,
    CONSTRAINT ck_iam_role_type   CHECK (role_type IN ('system', 'business', 'custom', 'app')),
    CONSTRAINT ck_iam_role_scope  CHECK (scope_level IN ('platform', 'tenant', 'org')),
    CONSTRAINT ck_iam_role_status CHECK (status IN ('enabled', 'disabled'))
);

CREATE UNIQUE INDEX uk_iam_role_tenant_code
    ON iam_role (tenant_id, role_code) WHERE deleted_at IS NULL;
CREATE UNIQUE INDEX uk_iam_role_tenant_legacy_id
    ON iam_role (tenant_id, legacy_role_id)
    WHERE legacy_role_id IS NOT NULL AND deleted_at IS NULL;
CREATE UNIQUE INDEX uk_iam_role_tenant_name
    ON iam_role (tenant_id, role_name) WHERE deleted_at IS NULL;
CREATE INDEX idx_iam_role_type
    ON iam_role (tenant_id, role_type, status) WHERE deleted_at IS NULL;

COMMENT ON TABLE  iam_role IS '租户内角色。role_code 为程序引用编码，禁止用中文名做判断';
COMMENT ON COLUMN iam_role.id            IS '主键ID';
COMMENT ON COLUMN iam_role.tenant_id     IS '所属租户ID（FK iam_tenant）';
COMMENT ON COLUMN iam_role.created_at    IS '创建时间';
COMMENT ON COLUMN iam_role.created_by    IS '创建人';
COMMENT ON COLUMN iam_role.updated_at    IS '更新时间';
COMMENT ON COLUMN iam_role.updated_by    IS '更新人';
COMMENT ON COLUMN iam_role.deleted_at    IS '软删除时间';
COMMENT ON COLUMN iam_role.version       IS '乐观锁版本号';
COMMENT ON COLUMN iam_role.role_code     IS '角色编码，租户内唯一（程序引用）';
COMMENT ON COLUMN iam_role.legacy_role_id IS 'v0 roles.id；禁止依赖新旧自增 ID 数值相等，只能通过本映射关联';
COMMENT ON COLUMN iam_role.role_name     IS '角色名称，租户内唯一';
COMMENT ON COLUMN iam_role.role_type     IS '角色类型 system/business/custom/app';
COMMENT ON COLUMN iam_role.scope_level   IS '作用层级 platform/tenant/org';
COMMENT ON COLUMN iam_role.is_system     IS '内置系统角色：不可删、不可改编码';
COMMENT ON COLUMN iam_role.is_assignable IS '是否允许手工分配；false=仅流程/同步授予';
COMMENT ON COLUMN iam_role.sort_order    IS '排序号';
COMMENT ON COLUMN iam_role.status        IS '状态 enabled/disabled';
COMMENT ON COLUMN iam_role.description   IS '角色说明';
COMMENT ON COLUMN iam_role.remark        IS '备注';

-- -----------------------------------------------------------------------------
-- 3. iam_role_permission —— 角色 → 权限（allow / deny，deny 优先）
-- -----------------------------------------------------------------------------
CREATE TABLE iam_role_permission (
    id            bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY, -- 主键
    tenant_id     bigint      NOT NULL,                                 -- 所属租户ID（须与角色一致）
    created_at    timestamptz NOT NULL DEFAULT now(),                   -- 创建时间
    created_by    bigint      NULL,                                     -- 创建人用户ID
    updated_at    timestamptz NOT NULL DEFAULT now(),                   -- 更新时间
    updated_by    bigint      NULL,                                     -- 更新人用户ID
    deleted_at    timestamptz NULL,                                     -- 软删除时间
    version       integer     NOT NULL DEFAULT 0,                       -- 乐观锁版本号

    role_id       bigint      NOT NULL,                                 -- 角色ID
    permission_id bigint      NOT NULL,                                 -- 权限ID（全局目录）
    effect        varchar(16) NOT NULL DEFAULT 'allow',                 -- 效果 allow/deny（deny优先）
    granted_at    timestamptz NOT NULL DEFAULT now(),                   -- 授权时间
    granted_by    bigint      NULL,                                     -- 授权人用户ID
    remark        varchar(500) NULL,                                    -- 备注

    CONSTRAINT fk_iam_role_permission_role FOREIGN KEY (role_id)
        REFERENCES iam_role (id) ON DELETE CASCADE,
    CONSTRAINT fk_iam_role_permission_perm FOREIGN KEY (permission_id)
        REFERENCES iam_permission (id) ON DELETE CASCADE,
    CONSTRAINT ck_iam_role_permission_effect CHECK (effect IN ('allow', 'deny'))
);

CREATE UNIQUE INDEX uk_iam_role_permission_pair
    ON iam_role_permission (tenant_id, role_id, permission_id) WHERE deleted_at IS NULL;
CREATE INDEX idx_iam_role_permission_role
    ON iam_role_permission (tenant_id, role_id) WHERE deleted_at IS NULL;
CREATE INDEX idx_iam_role_permission_perm
    ON iam_role_permission (permission_id) WHERE deleted_at IS NULL;

COMMENT ON TABLE  iam_role_permission IS '角色功能权限。effect=deny 优先于 allow';
COMMENT ON COLUMN iam_role_permission.id            IS '主键ID';
COMMENT ON COLUMN iam_role_permission.tenant_id     IS '所属租户ID（须与角色一致，触发器校验）';
COMMENT ON COLUMN iam_role_permission.created_at    IS '创建时间';
COMMENT ON COLUMN iam_role_permission.created_by    IS '创建人';
COMMENT ON COLUMN iam_role_permission.updated_at    IS '更新时间';
COMMENT ON COLUMN iam_role_permission.updated_by    IS '更新人';
COMMENT ON COLUMN iam_role_permission.deleted_at    IS '软删除时间';
COMMENT ON COLUMN iam_role_permission.version       IS '乐观锁版本号';
COMMENT ON COLUMN iam_role_permission.role_id       IS '角色ID（FK iam_role）';
COMMENT ON COLUMN iam_role_permission.permission_id IS '权限ID（FK iam_permission，全局目录）';
COMMENT ON COLUMN iam_role_permission.effect        IS '效果 allow/deny，同码 deny 优先';
COMMENT ON COLUMN iam_role_permission.granted_at    IS '授权时间';
COMMENT ON COLUMN iam_role_permission.granted_by    IS '授权人用户ID';
COMMENT ON COLUMN iam_role_permission.remark        IS '备注';

-- -----------------------------------------------------------------------------
-- 4. iam_user_role —— 用户 × 角色 × 租户（一期无组织维度）
-- -----------------------------------------------------------------------------
CREATE TABLE iam_user_role (
    id             bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY, -- 主键
    tenant_id      bigint      NOT NULL,                                 -- 生效租户ID
    created_at     timestamptz NOT NULL DEFAULT now(),                   -- 创建时间
    created_by     bigint      NULL,                                     -- 创建人用户ID
    updated_at     timestamptz NOT NULL DEFAULT now(),                   -- 更新时间
    updated_by     bigint      NULL,                                     -- 更新人用户ID
    deleted_at     timestamptz NULL,                                     -- 软删除时间
    version        integer     NOT NULL DEFAULT 0,                       -- 乐观锁版本号

    user_id        bigint      NOT NULL,                                 -- 被授权账号ID
    role_id        bigint      NOT NULL,                                 -- 角色ID（须同租户）
    effective_from timestamptz NOT NULL DEFAULT now(),                   -- 生效时间（支持未来生效）
    effective_to   timestamptz NULL,                                     -- 失效时间，NULL=长期
    grant_source   varchar(32) NOT NULL DEFAULT 'manual',                -- 授权来源 manual/sync/workflow/app/migrate
    grant_reason   varchar(500) NULL,                                    -- 授权事由（临时授权必填）
    granted_by     bigint      NULL,                                     -- 授权人用户ID
    granted_at     timestamptz NOT NULL DEFAULT now(),                   -- 授权时间
    status         varchar(32) NOT NULL DEFAULT 'active',                -- 状态 active/expired/revoked/pending
    remark         varchar(500) NULL,                                    -- 备注

    CONSTRAINT fk_iam_user_role_tenant FOREIGN KEY (tenant_id)
        REFERENCES iam_tenant (id) ON DELETE RESTRICT,
    CONSTRAINT fk_iam_user_role_user FOREIGN KEY (user_id)
        REFERENCES iam_user (id) ON DELETE CASCADE,
    CONSTRAINT fk_iam_user_role_role FOREIGN KEY (role_id)
        REFERENCES iam_role (id) ON DELETE CASCADE,
    CONSTRAINT ck_iam_user_role_status CHECK (status IN ('active', 'expired', 'revoked', 'pending')),
    CONSTRAINT ck_iam_user_role_source CHECK (grant_source IN ('manual', 'sync', 'workflow', 'app', 'migrate')),
    CONSTRAINT ck_iam_user_role_period CHECK (effective_to IS NULL OR effective_to > effective_from)
);

CREATE UNIQUE INDEX uk_iam_user_role_grant
    ON iam_user_role (tenant_id, user_id, role_id) WHERE deleted_at IS NULL;
CREATE INDEX idx_iam_user_role_user
    ON iam_user_role (tenant_id, user_id, status) WHERE deleted_at IS NULL;
CREATE INDEX idx_iam_user_role_role
    ON iam_user_role (tenant_id, role_id, status) WHERE deleted_at IS NULL;
CREATE INDEX idx_iam_user_role_expire
    ON iam_user_role (effective_to)
    WHERE effective_to IS NOT NULL AND status = 'active' AND deleted_at IS NULL;

COMMENT ON TABLE  iam_user_role IS '租户内用户角色授权。tenant_id 决定“在哪个租户生效”';
COMMENT ON COLUMN iam_user_role.id             IS '主键ID';
COMMENT ON COLUMN iam_user_role.tenant_id      IS '生效租户ID（FK iam_tenant）';
COMMENT ON COLUMN iam_user_role.created_at     IS '创建时间';
COMMENT ON COLUMN iam_user_role.created_by     IS '创建人';
COMMENT ON COLUMN iam_user_role.updated_at     IS '更新时间';
COMMENT ON COLUMN iam_user_role.updated_by     IS '更新人';
COMMENT ON COLUMN iam_user_role.deleted_at     IS '软删除时间';
COMMENT ON COLUMN iam_user_role.version        IS '乐观锁版本号';
COMMENT ON COLUMN iam_user_role.user_id        IS '被授权账号ID（FK iam_user）';
COMMENT ON COLUMN iam_user_role.role_id        IS '角色ID（FK iam_role，必须同租户）';
COMMENT ON COLUMN iam_user_role.effective_from IS '生效时间，支持未来生效';
COMMENT ON COLUMN iam_user_role.effective_to   IS '失效时间，NULL=长期；到期任务置expired并bump pv';
COMMENT ON COLUMN iam_user_role.grant_source   IS '授权来源 manual/sync/workflow/app/migrate';
COMMENT ON COLUMN iam_user_role.grant_reason   IS '授权事由，临时授权必须填写（审计）';
COMMENT ON COLUMN iam_user_role.granted_by     IS '授权人用户ID';
COMMENT ON COLUMN iam_user_role.granted_at     IS '授权时间';
COMMENT ON COLUMN iam_user_role.status         IS '状态 active/expired/revoked/pending';
COMMENT ON COLUMN iam_user_role.remark         IS '备注';

-- -----------------------------------------------------------------------------
-- 5. 一致性触发器
-- -----------------------------------------------------------------------------

-- 5.1 角色与授权必须同租户（防止 A 租户角色授到 B 租户）
CREATE OR REPLACE FUNCTION fn_iam_assert_role_tenant() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    v_role_tenant bigint;   -- 角色实际所属租户
BEGIN
    SELECT tenant_id INTO v_role_tenant
      FROM iam_role
     WHERE id = NEW.role_id AND deleted_at IS NULL;

    IF v_role_tenant IS NULL THEN
        RAISE EXCEPTION 'iam_role % 不存在或已删除', NEW.role_id;
    END IF;
    IF NEW.tenant_id <> v_role_tenant THEN
        RAISE EXCEPTION '租户不匹配：授权行 tenant_id=%，角色 tenant_id=%', NEW.tenant_id, v_role_tenant;
    END IF;
    RETURN NEW;
END $$;

COMMENT ON FUNCTION fn_iam_assert_role_tenant() IS '触发器函数：校验授权行的 tenant_id 与角色一致';

CREATE TRIGGER trg_iam_role_permission_same_tenant
    BEFORE INSERT OR UPDATE ON iam_role_permission
    FOR EACH ROW EXECUTE FUNCTION fn_iam_assert_role_tenant();

COMMENT ON TRIGGER trg_iam_role_permission_same_tenant ON iam_role_permission
    IS '写入角色权限前校验角色与授权行同租户';

-- 5.2 授权对象必须是该租户的有效成员
CREATE OR REPLACE FUNCTION fn_iam_assert_membership() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM iam_user_tenant
         WHERE tenant_id = NEW.tenant_id
           AND user_id   = NEW.user_id
           AND status    = 'active'
           AND deleted_at IS NULL
    ) THEN
        RAISE EXCEPTION '用户 % 不是租户 % 的有效成员，禁止授权', NEW.user_id, NEW.tenant_id;
    END IF;
    RETURN NEW;
END $$;

COMMENT ON FUNCTION fn_iam_assert_membership() IS '触发器函数：校验授权对象是该租户的有效成员';

CREATE TRIGGER trg_iam_user_role_membership
    BEFORE INSERT OR UPDATE ON iam_user_role
    FOR EACH ROW EXECUTE FUNCTION fn_iam_assert_membership();

COMMENT ON TRIGGER trg_iam_user_role_membership ON iam_user_role
    IS '写入用户角色前校验成员关系有效';

-- 5.3 角色/授权变化 → 该租户成员的 perm_version + 1（权限即时失效）
CREATE OR REPLACE FUNCTION fn_iam_user_role_bump_pv() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        UPDATE iam_user_tenant
           SET perm_version = perm_version + 1
         WHERE tenant_id = OLD.tenant_id
           AND user_id   = OLD.user_id
           AND deleted_at IS NULL;
        RETURN OLD;
    ELSE
        UPDATE iam_user_tenant
           SET perm_version = perm_version + 1
         WHERE tenant_id = NEW.tenant_id
           AND user_id   = NEW.user_id
           AND deleted_at IS NULL;
        RETURN NEW;
    END IF;
END $$;

COMMENT ON FUNCTION fn_iam_user_role_bump_pv() IS '触发器函数：用户角色变更后递增该租户成员权限版本';

CREATE TRIGGER trg_iam_user_role_bump_pv
    AFTER INSERT OR UPDATE OR DELETE ON iam_user_role
    FOR EACH ROW EXECUTE FUNCTION fn_iam_user_role_bump_pv();

COMMENT ON TRIGGER trg_iam_user_role_bump_pv ON iam_user_role
    IS '用户角色增删改后递增 iam_user_tenant.perm_version';

-- 5.4 角色权限映射变化 → 该角色下全部有效成员 perm_version + 1
--     仅监听 iam_user_role 不够：管理员给角色增删权限时，也必须让该角色会员的旧令牌失效。
CREATE OR REPLACE FUNCTION fn_iam_role_permission_bump_pv() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP IN ('UPDATE', 'DELETE') THEN
        UPDATE iam_user_tenant m
           SET perm_version = perm_version + 1
          FROM iam_user_role ur
         WHERE ur.tenant_id = OLD.tenant_id
           AND ur.role_id   = OLD.role_id
           AND ur.status    = 'active'
           AND ur.deleted_at IS NULL
           AND m.tenant_id  = ur.tenant_id
           AND m.user_id    = ur.user_id
           AND m.deleted_at IS NULL;
    END IF;

    -- UPDATE 未改变角色时，上一段已经完成一次递增，避免重复 bump。
    IF TG_OP = 'INSERT'
       OR (TG_OP = 'UPDATE' AND NEW.role_id IS DISTINCT FROM OLD.role_id) THEN
        UPDATE iam_user_tenant m
           SET perm_version = perm_version + 1
          FROM iam_user_role ur
         WHERE ur.tenant_id = NEW.tenant_id
           AND ur.role_id   = NEW.role_id
           AND ur.status    = 'active'
           AND ur.deleted_at IS NULL
           AND m.tenant_id  = ur.tenant_id
           AND m.user_id    = ur.user_id
           AND m.deleted_at IS NULL;
    END IF;

    IF TG_OP = 'DELETE' THEN
        RETURN OLD;
    END IF;
    RETURN NEW;
END $$;

COMMENT ON FUNCTION fn_iam_role_permission_bump_pv()
    IS '角色权限映射增删改后递增该角色全部有效成员的 perm_version，确保旧令牌失效';

CREATE TRIGGER trg_iam_role_permission_bump_pv
    AFTER INSERT OR UPDATE OR DELETE ON iam_role_permission
    FOR EACH ROW EXECUTE FUNCTION fn_iam_role_permission_bump_pv();

COMMENT ON TRIGGER trg_iam_role_permission_bump_pv ON iam_role_permission
    IS '角色权限增删改后递增受影响成员的 perm_version';

COMMIT;

-- =============================================================================
-- 一期暂不做（二期再补）：
--   iam_role_inherit（角色继承 DAG，≤3层，触发器防环）
--   iam_user_role.scope_org_id（组织维度授权，依赖 iam_org）
--   iam_role_data_scope（数据权限，依赖 iam_org）
--   iam_menu（前端导航硬编码，一期不动）
-- =============================================================================
