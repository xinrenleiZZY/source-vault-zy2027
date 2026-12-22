-- =============================================================================
-- 一期_05_iam_session.sql
--   一期统一登录端 · 会话与刷新令牌（JWT 状态落库）
--   PostgreSQL 16 · 依赖：一期_01_iam_core.sql
--   执行顺序（新库）：01 → 02 → 03 → 05 → 06 → 07_bootstrap_admin
--   执行顺序（存量库）：01 → 02 → 03 → 05 → 06 → 08_vms_credential
--             → 04_migrate_v0 → 07_bootstrap_admin
--
--   定位：DB 表是权威（source of truth），Redis 只做缓存/黑名单
--     · access_token（JWT 30min）无状态，撤销靠 iam_user_session.status
--     · refresh_token（7天）一次性轮换，复用检测靠 iam_refresh_token 轮换链
--     · Redis 缓存（TTL 60s）：
--         iam:sess:{sid}       → {uid, tid, status, device_fp}
--         iam:rt:{token_hash}  → {uid, sid, family, status, exp}
--         iam:revoke:{sid}     → 1（踢人后立即生效的短TTL黑名单）
--       Redis 丢数据不影响会话正确性（回落到DB），只影响延迟
-- =============================================================================

BEGIN;

-- -----------------------------------------------------------------------------
-- 1. iam_user_session —— 登录态主档（一次登录/一次切换一行）
--    JWT 的 sid 指向本表；踢人/切租户/全设备下线靠本表
-- -----------------------------------------------------------------------------
CREATE TABLE iam_user_session (
    id                 bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY, -- 主键
    tenant_id          bigint      NOT NULL DEFAULT 0,                       -- 全局表固定0
    created_at         timestamptz NOT NULL DEFAULT now(),                   -- 创建时间
    created_by         bigint      NULL,                                     -- 创建人用户ID
    updated_at         timestamptz NOT NULL DEFAULT now(),                   -- 更新时间
    updated_by         bigint      NULL,                                     -- 更新人用户ID
    deleted_at         timestamptz NULL,                                     -- 软删除时间
    version            integer     NOT NULL DEFAULT 0,                       -- 乐观锁版本号

    user_id            bigint      NOT NULL,                                 -- 账号ID（FK iam_user）
    session_id         varchar(64) NOT NULL,                                 -- 会话标识，JWT sid，全局唯一
    active_tenant_id   bigint      NULL,                                     -- 当前活动租户ID；NULL=已认证待选租户
    status             varchar(32) NOT NULL DEFAULT 'pending_tenant',        -- 状态：pending_tenant/active/revoked/expired
    tenant_ticket_hash varchar(255) NULL,                                    -- 选租户一次性票据SHA-256（5分钟）
    login_type         varchar(32) NOT NULL DEFAULT 'password',              -- 登录方式：password/sso/refresh
    device_type        varchar(32) NOT NULL DEFAULT 'web',                   -- 设备类型：web/ios/android/pc/api/other
    device_fp          varchar(128) NULL,                                    -- 设备指纹（异常登录识别）
    device_name        varchar(100) NULL,                                    -- 设备名称（设备管理页展示）
    ip                 varchar(64) NOT NULL DEFAULT '',                      -- 登录IP（兼容IPv6）
    user_agent         varchar(500) NULL,                                    -- 浏览器UA
    location           varchar(200) NULL,                                    -- IP归属地
    login_at           timestamptz NOT NULL DEFAULT now(),                   -- 登录时间
    last_active_at     timestamptz NOT NULL DEFAULT now(),                   -- 最近活跃时间（滑动续期依据）
    expires_at         timestamptz NOT NULL,                                 -- 会话绝对过期时间（refresh 7天）
    revoked_at         timestamptz NULL,                                     -- 吊销时间
    revoke_reason      varchar(200) NULL,                                    -- 吊销原因
    remark             varchar(500) NULL,                                    -- 备注

    CONSTRAINT fk_iam_user_session_user FOREIGN KEY (user_id)
        REFERENCES iam_user (id) ON DELETE CASCADE,
    CONSTRAINT fk_iam_user_session_tenant FOREIGN KEY (active_tenant_id)
        REFERENCES iam_tenant (id) ON DELETE RESTRICT,
    CONSTRAINT ck_iam_user_session_status
        CHECK (status IN ('pending_tenant', 'active', 'revoked', 'expired')),
    CONSTRAINT ck_iam_user_session_type
        CHECK (login_type IN ('password', 'sso', 'refresh')),
    CONSTRAINT ck_iam_user_session_device
        CHECK (device_type IN ('web', 'ios', 'android', 'pc', 'api', 'other')),
    CONSTRAINT ck_iam_user_session_expire CHECK (expires_at > login_at),
    CONSTRAINT ck_iam_user_session_global CHECK (tenant_id = 0),
    -- active 会话必须有租户；pending_tenant 必须没有；revoked/expired 不限
    CONSTRAINT ck_iam_user_session_tenant_state
        CHECK ((status = 'active' AND active_tenant_id IS NOT NULL)
            OR (status = 'pending_tenant' AND active_tenant_id IS NULL)
            OR status IN ('revoked', 'expired'))
);

CREATE UNIQUE INDEX uk_iam_user_session_sid
    ON iam_user_session (session_id) WHERE deleted_at IS NULL;
CREATE INDEX idx_iam_user_session_user
    ON iam_user_session (user_id, status) WHERE deleted_at IS NULL;
CREATE INDEX idx_iam_user_session_tenant
    ON iam_user_session (active_tenant_id, status) WHERE deleted_at IS NULL;
CREATE INDEX idx_iam_user_session_expires
    ON iam_user_session (expires_at) WHERE status <> 'expired' AND deleted_at IS NULL;
CREATE INDEX idx_iam_user_session_ticket
    ON iam_user_session (tenant_ticket_hash)
    WHERE tenant_ticket_hash IS NOT NULL AND deleted_at IS NULL;

COMMENT ON TABLE  iam_user_session IS '登录会话主档。JWT 的 sid 指向本表；踢人/切租户/全设备下线靠它';
COMMENT ON COLUMN iam_user_session.id                 IS '主键ID';
COMMENT ON COLUMN iam_user_session.tenant_id          IS '全局表固定0（不随租户）';
COMMENT ON COLUMN iam_user_session.created_at         IS '创建时间';
COMMENT ON COLUMN iam_user_session.created_by         IS '创建人';
COMMENT ON COLUMN iam_user_session.updated_at         IS '更新时间';
COMMENT ON COLUMN iam_user_session.updated_by         IS '更新人';
COMMENT ON COLUMN iam_user_session.deleted_at         IS '软删除时间';
COMMENT ON COLUMN iam_user_session.version            IS '乐观锁版本号';
COMMENT ON COLUMN iam_user_session.user_id            IS '账号ID（FK iam_user）';
COMMENT ON COLUMN iam_user_session.session_id         IS '会话标识，JWT sid；全局唯一';
COMMENT ON COLUMN iam_user_session.active_tenant_id   IS '当前活动租户ID；NULL=已认证待选租户';
COMMENT ON COLUMN iam_user_session.status             IS '状态 pending_tenant待选租户/active/revoked/expired';
COMMENT ON COLUMN iam_user_session.tenant_ticket_hash IS '多租户选择票据SHA-256，一次性、5分钟';
COMMENT ON COLUMN iam_user_session.login_type         IS '登录方式 password/sso/refresh';
COMMENT ON COLUMN iam_user_session.device_type        IS '设备类型 web/ios/android/pc/api/other';
COMMENT ON COLUMN iam_user_session.device_fp          IS '设备指纹（异常登录识别）';
COMMENT ON COLUMN iam_user_session.device_name        IS '设备名称（设备管理页展示）';
COMMENT ON COLUMN iam_user_session.ip                 IS '登录IP（兼容IPv6）';
COMMENT ON COLUMN iam_user_session.user_agent         IS '浏览器UA';
COMMENT ON COLUMN iam_user_session.location           IS 'IP归属地';
COMMENT ON COLUMN iam_user_session.login_at           IS '登录时间';
COMMENT ON COLUMN iam_user_session.last_active_at     IS '最近活跃时间（滑动续期依据）';
COMMENT ON COLUMN iam_user_session.expires_at         IS '会话绝对过期时间（refresh 7天）';
COMMENT ON COLUMN iam_user_session.revoked_at         IS '吊销时间';
COMMENT ON COLUMN iam_user_session.revoke_reason      IS '吊销原因 logout/logout_all/password_changed/admin/risk/switch_tenant';
COMMENT ON COLUMN iam_user_session.remark             IS '备注';

-- -----------------------------------------------------------------------------
-- 2. iam_refresh_token —— 刷新令牌（一次性轮换 + 家族式复用检测）
--    只存 SHA-256；每次刷新轮换一行，旧 token 再出现=复用攻击
-- -----------------------------------------------------------------------------
CREATE TABLE iam_refresh_token (
    id                 bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY, -- 主键
    tenant_id          bigint      NOT NULL DEFAULT 0,                       -- 全局表固定0
    created_at         timestamptz NOT NULL DEFAULT now(),                   -- 创建时间
    created_by         bigint      NULL,                                     -- 创建人用户ID
    updated_at         timestamptz NOT NULL DEFAULT now(),                   -- 更新时间
    updated_by         bigint      NULL,                                     -- 更新人用户ID
    deleted_at         timestamptz NULL,                                     -- 软删除时间
    version            integer     NOT NULL DEFAULT 0,                       -- 乐观锁版本号

    user_id            bigint      NOT NULL,                                 -- 账号ID（FK iam_user）
    session_id         bigint      NULL,                                     -- 所属会话ID（FK iam_user_session）
    token_hash         varchar(255) NOT NULL,                                -- 令牌SHA-256（明文仅返回一次）
    token_family_id    varchar(64) NOT NULL,                                 -- 令牌家族ID（同一次登录共享）
    prev_token_id      bigint      NULL,                                     -- 上一代令牌ID（轮换链）
    rotate_seq         integer     NOT NULL DEFAULT 0,                       -- 轮换代数
    scope              varchar(500) NULL,                                    -- 授权作用域快照
    ip                 varchar(64) NULL,                                     -- 签发时IP
    user_agent         varchar(500) NULL,                                    -- 签发时UA
    issued_at          timestamptz NOT NULL DEFAULT now(),                   -- 签发时间
    expires_at         timestamptz NOT NULL,                                 -- 绝对过期时间（7天）
    used_at            timestamptz NULL,                                     -- 被使用时间；非NULL再次出现=复用
    revoked_at         timestamptz NULL,                                     -- 吊销时间
    revoke_reason      varchar(200) NULL,                                    -- 吊销原因
    reuse_detected_at  timestamptz NULL,                                     -- 复用命中时间（安全告警）
    status             varchar(32) NOT NULL DEFAULT 'active',                -- 状态：active/used/revoked/reused/expired

    CONSTRAINT fk_iam_refresh_token_user FOREIGN KEY (user_id)
        REFERENCES iam_user (id) ON DELETE CASCADE,
    CONSTRAINT fk_iam_refresh_token_session FOREIGN KEY (session_id)
        REFERENCES iam_user_session (id) ON DELETE CASCADE,
    CONSTRAINT fk_iam_refresh_token_prev FOREIGN KEY (prev_token_id)
        REFERENCES iam_refresh_token (id) ON DELETE SET NULL,
    CONSTRAINT ck_iam_refresh_token_status
        CHECK (status IN ('active', 'used', 'revoked', 'reused', 'expired')),
    CONSTRAINT ck_iam_refresh_token_seq CHECK (rotate_seq >= 0),
    CONSTRAINT ck_iam_refresh_token_expire CHECK (expires_at > issued_at),
    CONSTRAINT ck_iam_refresh_token_global CHECK (tenant_id = 0)
);

CREATE UNIQUE INDEX uk_iam_refresh_token_hash
    ON iam_refresh_token (token_hash) WHERE deleted_at IS NULL;
CREATE INDEX idx_iam_refresh_token_family
    ON iam_refresh_token (token_family_id);                 -- 复用 → 整族吊销
CREATE INDEX idx_iam_refresh_token_user
    ON iam_refresh_token (user_id, status) WHERE deleted_at IS NULL;
CREATE INDEX idx_iam_refresh_token_session
    ON iam_refresh_token (session_id) WHERE deleted_at IS NULL;
CREATE INDEX idx_iam_refresh_token_expires
    ON iam_refresh_token (expires_at) WHERE status = 'active' AND deleted_at IS NULL;

COMMENT ON TABLE  iam_refresh_token IS '刷新令牌。只存SHA-256；每次刷新轮换一行，旧token再出现=复用攻击';
COMMENT ON COLUMN iam_refresh_token.id                IS '主键ID';
COMMENT ON COLUMN iam_refresh_token.tenant_id         IS '全局表固定0（不随租户）';
COMMENT ON COLUMN iam_refresh_token.created_at        IS '创建时间';
COMMENT ON COLUMN iam_refresh_token.created_by        IS '创建人';
COMMENT ON COLUMN iam_refresh_token.updated_at        IS '更新时间';
COMMENT ON COLUMN iam_refresh_token.updated_by        IS '更新人';
COMMENT ON COLUMN iam_refresh_token.deleted_at        IS '软删除时间';
COMMENT ON COLUMN iam_refresh_token.version           IS '乐观锁版本号';
COMMENT ON COLUMN iam_refresh_token.user_id           IS '账号ID（FK iam_user）';
COMMENT ON COLUMN iam_refresh_token.session_id        IS '所属会话ID（FK iam_user_session）';
COMMENT ON COLUMN iam_refresh_token.token_hash        IS '令牌SHA-256；明文只在响应中出现一次';
COMMENT ON COLUMN iam_refresh_token.token_family_id   IS '同一次登录派生的轮换链共享；复用即整族吊销';
COMMENT ON COLUMN iam_refresh_token.prev_token_id     IS '上一代令牌ID，形成轮换链';
COMMENT ON COLUMN iam_refresh_token.rotate_seq        IS '轮换代数，异常增长可告警';
COMMENT ON COLUMN iam_refresh_token.scope             IS '授权作用域快照（空格分隔）';
COMMENT ON COLUMN iam_refresh_token.ip                IS '签发时IP';
COMMENT ON COLUMN iam_refresh_token.user_agent        IS '签发时UA';
COMMENT ON COLUMN iam_refresh_token.issued_at         IS '签发时间';
COMMENT ON COLUMN iam_refresh_token.expires_at        IS '绝对过期时间（默认7天）';
COMMENT ON COLUMN iam_refresh_token.used_at           IS '非NULL后再次出现 → 判定复用，全设备下线';
COMMENT ON COLUMN iam_refresh_token.revoked_at        IS '吊销时间';
COMMENT ON COLUMN iam_refresh_token.revoke_reason     IS '吊销原因 rotated/logout/reuse_detected/admin/password_changed';
COMMENT ON COLUMN iam_refresh_token.reuse_detected_at IS '复用检测命中时间（安全审计/告警）';
COMMENT ON COLUMN iam_refresh_token.status            IS '状态 active/used/revoked/reused/expired';

COMMIT;

-- =============================================================================
-- 运行约定（应用层）
--   1) 登录/选租户成功后写 session + refresh；refresh 明文放 HttpOnly Cookie。
--   2) access 里的 sid 每次请求：
--        a. Redis GET iam:sess:{sid}（TTL 60s）；未命中查DB并回填；
--        b. 校验 status='active' 且 token.tid = active_tenant_id；
--        c. 校验 pv = iam_user_tenant.perm_version。
--   3) 刷新：按 token_hash 查行 → 校验未用/未过期 → 置 used、插新行（prev_token_id 链）
--      → 发新 access。旧行已 used 又被使用 → 该 family 全部 revoked + 全设备下线。
--   4) 踢人/改密/切租户：更新 session.status='revoked' + 吊销该 session 下 refresh，
--      并写 Redis iam:revoke:{sid}=1（短TTL，保证多实例立即生效）。
--   5) 清理：每日任务把过期 session/refresh 置 expired（保留30天后物理删）。
-- =============================================================================
