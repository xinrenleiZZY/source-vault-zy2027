-- =============================================================================
-- 一期_01_iam_core.sql
--   一期统一登录端 · 账号 / 租户 / 成员关系 / 登录日志
--   PostgreSQL 16
--   执行顺序（新库）：01 → 02 → 03 → 05 → 06 → 07_bootstrap_admin
--   执行顺序（存量库）：01 → 02 → 03 → 05 → 06 → 08_vms_credential
--             → 04_migrate_v0 → 07_bootstrap_admin
--   会话与刷新令牌见 一期_05_iam_session.sql；失败计数一期用 Redis（见文件末尾）
--   设计依据：docs/46-统一登录端表设计-一期.md
--   约定：每表公共字段 8 列；全局表 tenant_id 固定 0；唯一约束一律部分唯一索引
-- =============================================================================

BEGIN;

-- -----------------------------------------------------------------------------
-- 1. iam_tenant —— 租户（集团/公司）
--    一期只有 1 行（tenant_id = id = 1），结构预留多租户
-- -----------------------------------------------------------------------------
CREATE TABLE iam_tenant (
    id               bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY, -- 主键
    tenant_id        bigint      NOT NULL,                                  -- 隔离键，与 id 同值
    created_at       timestamptz NOT NULL DEFAULT now(),                    -- 创建时间
    created_by       bigint      NULL,                                      -- 创建人用户ID
    updated_at       timestamptz NOT NULL DEFAULT now(),                    -- 更新时间
    updated_by       bigint      NULL,                                      -- 更新人用户ID
    deleted_at       timestamptz NULL,                                      -- 删除时间，软删除标记
    version          integer     NOT NULL DEFAULT 0,                        -- 乐观锁版本号

    code             varchar(32)  NOT NULL,                                 -- 租户编码，唯一
    name             varchar(100) NOT NULL,                                 -- 租户全称
    short_name       varchar(50)  NULL,                                     -- 租户简称
    tenant_type      varchar(32)  NOT NULL DEFAULT 'group',                 -- 租户类型：group/company
    parent_tenant_id bigint       NULL,                                     -- 上级租户ID，NULL=顶级租户
    domain           varchar(200) NULL,                                     -- 绑定域名，未来按域名分流登录
    logo_url         varchar(1000) NULL,                                    -- 租户LOGO地址
    locale           varchar(16)  NOT NULL DEFAULT 'zh-CN',                 -- 默认语言
    time_zone        varchar(64)  NOT NULL DEFAULT 'Asia/Shanghai',         -- 默认时区
    max_user_count   integer      NULL,                                     -- 最大用户配额，NULL不限
    expire_at        timestamptz  NULL,                                     -- 到期时间
    status           varchar(32)  NOT NULL DEFAULT 'active',                -- 状态：active/suspended/closed
    remark           varchar(500) NULL,                                     -- 备注

    CONSTRAINT fk_iam_tenant_parent FOREIGN KEY (parent_tenant_id)
        REFERENCES iam_tenant (id) ON DELETE RESTRICT,
    CONSTRAINT ck_iam_tenant_type   CHECK (tenant_type IN ('group', 'company')),
    CONSTRAINT ck_iam_tenant_status CHECK (status IN ('active', 'suspended', 'closed'))
);

CREATE UNIQUE INDEX uk_iam_tenant_code
    ON iam_tenant (code) WHERE deleted_at IS NULL;
CREATE UNIQUE INDEX uk_iam_tenant_domain
    ON iam_tenant (domain) WHERE deleted_at IS NULL AND domain IS NOT NULL;
CREATE INDEX idx_iam_tenant_parent
    ON iam_tenant (parent_tenant_id) WHERE deleted_at IS NULL;

COMMENT ON TABLE  iam_tenant IS '租户（集团/公司）。tenant_id 与 id 同值；一期仅 1 行';
COMMENT ON COLUMN iam_tenant.id               IS '主键ID';
COMMENT ON COLUMN iam_tenant.tenant_id        IS '隔离键，与 id 同值';
COMMENT ON COLUMN iam_tenant.created_at       IS '创建时间';
COMMENT ON COLUMN iam_tenant.created_by       IS '创建人';
COMMENT ON COLUMN iam_tenant.updated_at       IS '更新时间';
COMMENT ON COLUMN iam_tenant.updated_by       IS '更新人';
COMMENT ON COLUMN iam_tenant.deleted_at       IS '软删除时间';
COMMENT ON COLUMN iam_tenant.version          IS '乐观锁版本号';
COMMENT ON COLUMN iam_tenant.code             IS '租户编码，全局唯一';
COMMENT ON COLUMN iam_tenant.name             IS '租户全称';
COMMENT ON COLUMN iam_tenant.short_name       IS '租户简称';
COMMENT ON COLUMN iam_tenant.tenant_type      IS '租户类型 group=集团 company=公司';
COMMENT ON COLUMN iam_tenant.parent_tenant_id IS '上级租户（集团→子公司），NULL=顶级';
COMMENT ON COLUMN iam_tenant.domain           IS '绑定域名（未来按域名分流登录）';
COMMENT ON COLUMN iam_tenant.logo_url         IS 'LOGO链接';
COMMENT ON COLUMN iam_tenant.locale           IS '本地化语言';
COMMENT ON COLUMN iam_tenant.time_zone        IS '时区';
COMMENT ON COLUMN iam_tenant.max_user_count   IS '最大用户数量限制，NULL=不限';
COMMENT ON COLUMN iam_tenant.expire_at        IS '租户到期时间，NULL=永久';
COMMENT ON COLUMN iam_tenant.status           IS '租户状态 active正常 suspended暂停 closed关停';
COMMENT ON COLUMN iam_tenant.remark           IS '备注';

-- -----------------------------------------------------------------------------
-- 2. iam_user —— 全局账号（登录主体）
--    账号不归属单一租户；通过 iam_user_tenant 绑定多个租户
--    一期密码字段内嵌（二期再拆 iam_credential）
-- -----------------------------------------------------------------------------
CREATE TABLE iam_user (
    id                   bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY, -- 主键
    tenant_id            bigint      NOT NULL DEFAULT 0,                       -- 全局表固定0（不随租户）
    created_at           timestamptz NOT NULL DEFAULT now(),                   -- 创建时间
    created_by           bigint      NULL,                                     -- 创建人用户ID
    updated_at           timestamptz NOT NULL DEFAULT now(),                   -- 更新时间
    updated_by           bigint      NULL,                                     -- 更新人用户ID
    deleted_at           timestamptz NULL,                                     -- 软删除时间
    version              integer     NOT NULL DEFAULT 0,                       -- 乐观锁版本号

    username             varchar(64)  NOT NULL,                                -- 登录名，全局唯一
    display_name         varchar(100) NULL,                                    -- 显示名
    email                varchar(200) NULL,                                    -- 一期保留邮箱资料；三期再拆登录标识
    legacy_user_id       bigint       NULL,                                    -- v0 users.id，仅用于兼容/映射
    user_type            varchar(32)  NOT NULL DEFAULT 'internal',             -- 账号类型：internal/external/supplier/system/api
    avatar_url           varchar(1000) NULL,                                   -- 头像地址
    locale               varchar(16)  NOT NULL DEFAULT 'zh-CN',                -- 语言偏好
    time_zone            varchar(64)  NOT NULL DEFAULT 'Asia/Shanghai',        -- 时区偏好
    status               varchar(32)  NOT NULL DEFAULT 'active',               -- 状态：active/disabled/locked/closed
    is_platform_admin    boolean      NOT NULL DEFAULT false,                  -- 平台超管标记（可跨租户，强审计）

    password_hash        varchar(255) NOT NULL,                                -- 密码哈希（bcrypt/argon2id，禁止明文）
    password_alg         varchar(32)  NOT NULL DEFAULT 'bcrypt',               -- 哈希算法：bcrypt/argon2id
    password_changed_at  timestamptz  NOT NULL DEFAULT now(),                  -- 密码最近修改时间
    password_expires_at  timestamptz  NULL,                                    -- 密码到期时间，NULL=不过期
    must_change_password boolean      NOT NULL DEFAULT false,                  -- 下次登录强制改密

    last_login_at        timestamptz  NULL,                                    -- 最近成功登录时间
    last_login_ip        varchar(64)  NULL,                                    -- 最近成功登录IP
    remark               varchar(500) NULL,                                    -- 备注

    CONSTRAINT ck_iam_user_global CHECK (tenant_id = 0),
    CONSTRAINT ck_iam_user_type   CHECK (user_type IN ('internal', 'external', 'supplier', 'system', 'api')),
    CONSTRAINT ck_iam_user_status CHECK (status IN ('active', 'disabled', 'locked', 'closed')),
    CONSTRAINT ck_iam_user_alg    CHECK (password_alg IN ('bcrypt', 'argon2id'))
);

CREATE UNIQUE INDEX uk_iam_user_username
    ON iam_user (username) WHERE deleted_at IS NULL;
CREATE UNIQUE INDEX uk_iam_user_legacy_id
    ON iam_user (legacy_user_id) WHERE legacy_user_id IS NOT NULL AND deleted_at IS NULL;
CREATE UNIQUE INDEX uk_iam_user_email
    ON iam_user (lower(email))
    WHERE email IS NOT NULL AND btrim(email) <> '' AND deleted_at IS NULL;
CREATE INDEX idx_iam_user_status
    ON iam_user (status) WHERE deleted_at IS NULL;

COMMENT ON TABLE  iam_user IS '全局账号。一个账号可绑定多个租户（iam_user_tenant），不归属单一租户';
COMMENT ON COLUMN iam_user.id                   IS '主键ID';
COMMENT ON COLUMN iam_user.tenant_id            IS '全局表固定0（不随租户）';
COMMENT ON COLUMN iam_user.created_at           IS '创建时间';
COMMENT ON COLUMN iam_user.created_by           IS '创建人';
COMMENT ON COLUMN iam_user.updated_at           IS '更新时间';
COMMENT ON COLUMN iam_user.updated_by           IS '更新人';
COMMENT ON COLUMN iam_user.deleted_at           IS '软删除时间';
COMMENT ON COLUMN iam_user.version              IS '乐观锁版本号';
COMMENT ON COLUMN iam_user.username             IS '登录名，全局唯一（软删后可复用）';
COMMENT ON COLUMN iam_user.display_name         IS '显示名，默认取档案姓名';
COMMENT ON COLUMN iam_user.email                IS '一期邮箱资料（非登录标识）；三期再拆 iam_user_identity';
COMMENT ON COLUMN iam_user.legacy_user_id       IS 'v0 users.id；双写、旧 JWT 和外部系统关联兼容键';
COMMENT ON COLUMN iam_user.user_type            IS '账号类型 internal内部/external外部/supplier供应商/system系统/api接口';
COMMENT ON COLUMN iam_user.avatar_url           IS '头像URL';
COMMENT ON COLUMN iam_user.locale               IS '语言偏好';
COMMENT ON COLUMN iam_user.time_zone            IS '时区偏好';
COMMENT ON COLUMN iam_user.status               IS '账号状态 active正常/disabled停用/locked锁定/closed注销';
COMMENT ON COLUMN iam_user.is_platform_admin    IS '平台超管标记：可跨租户运维，使用必须审计';
COMMENT ON COLUMN iam_user.password_hash        IS '密码哈希（bcrypt 60 / argon2id ~97 字符），禁止明文/可逆加密';
COMMENT ON COLUMN iam_user.password_alg         IS '密码哈希算法 bcrypt/argon2id，支持按行平滑升级';
COMMENT ON COLUMN iam_user.password_changed_at  IS '密码最近修改时间';
COMMENT ON COLUMN iam_user.password_expires_at  IS '密码到期时间，NULL=不过期';
COMMENT ON COLUMN iam_user.must_change_password IS '下次登录是否强制改密（首次登录/管理员重置）';
COMMENT ON COLUMN iam_user.last_login_at        IS '最近成功登录时间';
COMMENT ON COLUMN iam_user.last_login_ip        IS '最近成功登录IP';
COMMENT ON COLUMN iam_user.remark               IS '备注';

-- -----------------------------------------------------------------------------
-- 3. iam_user_tenant —— 账号 ↔ 租户 多对多成员关系（一期核心）
--    一行 = 某人在某租户的成员身份，携带该租户的权限版本 perm_version
-- -----------------------------------------------------------------------------
CREATE TABLE iam_user_tenant (
    id             bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY, -- 主键
    tenant_id      bigint      NOT NULL,                                 -- 所绑定租户ID
    created_at     timestamptz NOT NULL DEFAULT now(),                   -- 创建时间
    created_by     bigint      NULL,                                     -- 创建人用户ID
    updated_at     timestamptz NOT NULL DEFAULT now(),                   -- 更新时间
    updated_by     bigint      NULL,                                     -- 更新人用户ID
    deleted_at     timestamptz NULL,                                     -- 软删除时间
    version        integer     NOT NULL DEFAULT 0,                       -- 乐观锁版本号

    user_id        bigint      NOT NULL,                                 -- 全局账号ID
    employee_id    bigint      NULL,                                     -- 该租户下员工档案ID（二期启用）
    primary_org_id bigint      NULL,                                     -- 该租户内主组织ID（JWT org 来源，二期启用）
    is_default     boolean     NOT NULL DEFAULT false,                   -- 是否默认租户（登录后自动进入）
    perm_version   integer     NOT NULL DEFAULT 1,                       -- 该租户内权限版本（JWT pv 来源）
    status         varchar(32) NOT NULL DEFAULT 'active',                -- 成员状态：pending/active/suspended/left
    source         varchar(32) NOT NULL DEFAULT 'manual',                -- 加入来源：manual/invite/sync/migrate
    joined_at      timestamptz NOT NULL DEFAULT now(),                   -- 加入时间
    left_at        timestamptz NULL,                                     -- 退出时间
    last_access_at timestamptz NULL,                                     -- 最近访问该租户时间
    remark         varchar(500) NULL,                                    -- 备注

    CONSTRAINT fk_iam_user_tenant_tenant FOREIGN KEY (tenant_id)
        REFERENCES iam_tenant (id) ON DELETE RESTRICT,
    CONSTRAINT fk_iam_user_tenant_user FOREIGN KEY (user_id)
        REFERENCES iam_user (id) ON DELETE CASCADE,
    CONSTRAINT ck_iam_user_tenant_status CHECK (status IN ('pending', 'active', 'suspended', 'left')),
    CONSTRAINT ck_iam_user_tenant_source CHECK (source IN ('manual', 'invite', 'sync', 'migrate')),
    CONSTRAINT ck_iam_user_tenant_pv     CHECK (perm_version >= 1),
    CONSTRAINT ck_iam_user_tenant_left   CHECK (left_at IS NULL OR left_at >= joined_at)
);

-- 一个账号在一个租户只有一条成员关系
CREATE UNIQUE INDEX uk_iam_user_tenant_pair
    ON iam_user_tenant (tenant_id, user_id) WHERE deleted_at IS NULL;
-- 每个账号最多一个默认租户（且必须 active）
CREATE UNIQUE INDEX uk_iam_user_tenant_default
    ON iam_user_tenant (user_id)
    WHERE is_default AND status = 'active' AND deleted_at IS NULL;
-- 登录后列“我的租户” / 租户成员列表
CREATE INDEX idx_iam_user_tenant_user
    ON iam_user_tenant (user_id, status) WHERE deleted_at IS NULL;
CREATE INDEX idx_iam_user_tenant_tenant
    ON iam_user_tenant (tenant_id, status) WHERE deleted_at IS NULL;

COMMENT ON TABLE  iam_user_tenant IS '账号↔租户 多对多成员关系；一行=某人某租户的身份，携带该租户的 perm_version';
COMMENT ON COLUMN iam_user_tenant.id             IS '主键ID';
COMMENT ON COLUMN iam_user_tenant.tenant_id      IS '所绑定的租户（真实值，FK iam_tenant）';
COMMENT ON COLUMN iam_user_tenant.created_at     IS '创建时间';
COMMENT ON COLUMN iam_user_tenant.created_by     IS '创建人';
COMMENT ON COLUMN iam_user_tenant.updated_at     IS '更新时间';
COMMENT ON COLUMN iam_user_tenant.updated_by     IS '更新人';
COMMENT ON COLUMN iam_user_tenant.deleted_at     IS '软删除时间';
COMMENT ON COLUMN iam_user_tenant.version        IS '乐观锁版本号';
COMMENT ON COLUMN iam_user_tenant.user_id        IS '全局账号ID（FK iam_user）';
COMMENT ON COLUMN iam_user_tenant.employee_id    IS '该租户下的员工档案ID（二期启用并补FK）';
COMMENT ON COLUMN iam_user_tenant.primary_org_id IS '该租户内主组织ID，JWT org 声明来源（二期启用）';
COMMENT ON COLUMN iam_user_tenant.is_default     IS '是否登录默认租户；每个账号最多一个';
COMMENT ON COLUMN iam_user_tenant.perm_version   IS '该租户内权限版本，JWT pv 来源；角色/授权变更时+1';
COMMENT ON COLUMN iam_user_tenant.status         IS '成员状态 pending待加入/active正常/suspended停用/left已退出';
COMMENT ON COLUMN iam_user_tenant.source         IS '加入来源 manual手工/invite邀请/sync同步/migrate迁移';
COMMENT ON COLUMN iam_user_tenant.joined_at      IS '加入租户时间';
COMMENT ON COLUMN iam_user_tenant.left_at        IS '退出租户时间，NULL=仍在';
COMMENT ON COLUMN iam_user_tenant.last_access_at IS '最近一次访问该租户的时间';
COMMENT ON COLUMN iam_user_tenant.remark         IS '备注';

-- -----------------------------------------------------------------------------
-- 4. iam_login_log —— 登录/选租户/切换审计（只追加）
--    日志表按规范省略 updated_at/updated_by/deleted_at/version
--    user_id 不建外键：账号注销后日志仍需保留取证
-- -----------------------------------------------------------------------------
CREATE TABLE iam_login_log (
    id          bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY, -- 主键
    tenant_id   bigint      NOT NULL DEFAULT 0,                       -- 登录/切换后进入的租户；未确定=0
    created_at  timestamptz NOT NULL DEFAULT now(),                   -- 日志时间

    user_id     bigint      NULL,                                     -- 账号ID（逻辑引用，不建FK）
    username    varchar(64) NOT NULL DEFAULT '',                      -- 登录名快照（含不存在的账号）
    login_type  varchar(32) NOT NULL DEFAULT 'password',              -- 类型：password/sso/refresh/logout/select/switch
    result      varchar(32) NOT NULL DEFAULT 'fail',                  -- 结果：success/fail
    fail_reason varchar(100) NULL,                                    -- 失败原因
    risk_level  varchar(16) NOT NULL DEFAULT 'low',                   -- 风险等级：low/medium/high/critical
    ip          varchar(64) NOT NULL DEFAULT '',                      -- 来源IP（兼容IPv6）
    user_agent  varchar(500) NULL,                                    -- 浏览器UA
    device_type varchar(32) NULL,                                     -- 设备类型
    device_fp   varchar(128) NULL,                                    -- 设备指纹
    location    varchar(200) NULL,                                    -- IP归属地
    session_id  varchar(64) NULL,                                     -- 成功后签发的会话/选择票据
    request_id  varchar(64) NULL,                                     -- 请求ID，串联网关日志
    trace_id    varchar(64) NULL,                                     -- 链路TraceID
    detail      jsonb       NOT NULL DEFAULT '{}'::jsonb,             -- 扩展明细（脱敏：禁止放密码/token）

    CONSTRAINT ck_iam_login_log_type   CHECK (login_type IN ('password', 'sso', 'refresh', 'logout', 'select', 'switch')),
    CONSTRAINT ck_iam_login_log_result CHECK (result IN ('success', 'fail')),
    CONSTRAINT ck_iam_login_log_risk   CHECK (risk_level IN ('low', 'medium', 'high', 'critical'))
);

CREATE INDEX idx_iam_login_log_user
    ON iam_login_log (tenant_id, user_id, created_at DESC);
CREATE INDEX idx_iam_login_log_username
    ON iam_login_log (tenant_id, username, created_at DESC);
CREATE INDEX idx_iam_login_log_ip
    ON iam_login_log (tenant_id, ip, created_at DESC);
CREATE INDEX idx_iam_login_log_result
    ON iam_login_log (tenant_id, result, created_at DESC);

COMMENT ON TABLE  iam_login_log IS '登录/选租户/切换审计。只追加；user_id 不建FK；保留12个月';
COMMENT ON COLUMN iam_login_log.id          IS '主键ID';
COMMENT ON COLUMN iam_login_log.tenant_id   IS '登录/切换后进入的租户；未确定租户时为0';
COMMENT ON COLUMN iam_login_log.created_at  IS '日志时间';
COMMENT ON COLUMN iam_login_log.user_id     IS '账号ID（逻辑引用，不建FK）';
COMMENT ON COLUMN iam_login_log.username    IS '登录名快照（含失败时输入的不存在账号）';
COMMENT ON COLUMN iam_login_log.login_type  IS '类型 password/sso/refresh/logout/select/switch';
COMMENT ON COLUMN iam_login_log.result      IS '结果 success/fail';
COMMENT ON COLUMN iam_login_log.fail_reason IS '失败原因 bad_credential/account_disabled/account_locked/captcha_wrong/no_tenant/tenant_suspended/not_member/ticket_expired等';
COMMENT ON COLUMN iam_login_log.risk_level  IS '风险等级 low/medium/high/critical';
COMMENT ON COLUMN iam_login_log.ip          IS '来源IP（兼容IPv6）';
COMMENT ON COLUMN iam_login_log.user_agent  IS '浏览器UA';
COMMENT ON COLUMN iam_login_log.device_type IS '设备类型';
COMMENT ON COLUMN iam_login_log.device_fp   IS '设备指纹';
COMMENT ON COLUMN iam_login_log.location    IS 'IP归属地';
COMMENT ON COLUMN iam_login_log.session_id  IS '成功后签发的会话ID或选择票据ID';
COMMENT ON COLUMN iam_login_log.request_id  IS '请求ID，串联网关/应用日志';
COMMENT ON COLUMN iam_login_log.trace_id    IS '链路TraceID';
COMMENT ON COLUMN iam_login_log.detail      IS '扩展明细（风控因子、选择的tenant_id等，必须脱敏）';

COMMIT;

-- =============================================================================
-- 一期不建（会话/令牌见 一期_05_iam_session.sql；失败计数用 Redis）
--   Redis 仅作会话/令牌的缓存与黑名单，DB 仍是权威：
--     iam:sess:{sid}      → {uid, tid, status, device_fp}（TTL 60s，未命中回源DB）
--     iam:rt:{sha256}     → {uid, sid, family, status, exp}
--     iam:revoke:{sid}    → 1（踢人/改密后立即生效的短TTL黑名单）
--     iam:fail:{account_key}:{ip} → 失败计数 + TTL（替代 iam_login_attempt 表）
--   二期可再补：iam_login_attempt（风控热表落库）
-- =============================================================================
