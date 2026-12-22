-- =============================================================================
-- 一期_06_sys_audit.sql
--   一期统一登录端 · 操作审计最小集
--   PostgreSQL 16 · 依赖：一期_01_iam_core.sql
--   用途：IAM 管理 API、拒绝事件和敏感操作写入；登录事件仍只写 iam_login_log
--   说明：本文件只建 portal_db.sys_audit_log，不引入平台域其他 sys_* 表
-- =============================================================================

BEGIN;

-- PG16 分区父表使用显式命名序列；避免 IDENTITY 在分区父表上的兼容性限制。
CREATE SEQUENCE sys_audit_log_id_seq AS bigint;

CREATE TABLE sys_audit_log (
    id            bigint       NOT NULL DEFAULT nextval('sys_audit_log_id_seq'::regclass),
    tenant_id     bigint       NOT NULL,
    user_id       bigint,
    username      varchar(100),
    client_id     varchar(64),
    module        varchar(64)  NOT NULL,
    action        varchar(64)  NOT NULL,
    resource_type varchar(64),
    resource_id   varchar(64),
    method        varchar(8),
    path          varchar(1000),
    ip            varchar(64),
    user_agent    varchar(500),
    request_id    varchar(64),
    trace_id      varchar(64),
    before_data   jsonb,
    after_data    jsonb,
    result        varchar(16)  NOT NULL DEFAULT 'success',
    http_status   integer,
    error_msg     text,
    duration_ms   integer,
    extra         jsonb,
    created_at    timestamptz  NOT NULL DEFAULT now(),
    PRIMARY KEY (id, created_at),
    CONSTRAINT ck_sys_audit_log_result
        CHECK (result IN ('success', 'failure'))
) PARTITION BY RANGE (created_at);

ALTER SEQUENCE sys_audit_log_id_seq OWNED BY sys_audit_log.id;

COMMENT ON TABLE sys_audit_log
    IS '统一操作审计（按月分区）。IAM 登录事件不重复写本表，仍以 iam_login_log 为准';
COMMENT ON COLUMN sys_audit_log.id            IS '主键第一部分（显式命名序列）；分区表主键为 (id, created_at)';
COMMENT ON COLUMN sys_audit_log.tenant_id     IS '租户ID；平台操作使用 0';
COMMENT ON COLUMN sys_audit_log.user_id       IS '操作人 iam_user.id，系统任务为 NULL';
COMMENT ON COLUMN sys_audit_log.username      IS '操作人用户名快照';
COMMENT ON COLUMN sys_audit_log.client_id     IS '调用方标识：SSO client_id 或 API Key 前缀';
COMMENT ON COLUMN sys_audit_log.module        IS '业务模块：iam/portal/wf/sys/ai/bi/intg';
COMMENT ON COLUMN sys_audit_log.action        IS '动作编码：create/update/delete/approve/export/login 等';
COMMENT ON COLUMN sys_audit_log.resource_type IS '资源类型（表名或实体名）';
COMMENT ON COLUMN sys_audit_log.resource_id   IS '资源ID（varchar 兼容业务单号）';
COMMENT ON COLUMN sys_audit_log.method        IS 'HTTP方法';
COMMENT ON COLUMN sys_audit_log.path          IS '请求路径（不记录敏感 query 参数）';
COMMENT ON COLUMN sys_audit_log.ip            IS '来源IP（兼容IPv6）';
COMMENT ON COLUMN sys_audit_log.user_agent    IS 'User-Agent，最长500字符';
COMMENT ON COLUMN sys_audit_log.request_id    IS '单次请求ID';
COMMENT ON COLUMN sys_audit_log.trace_id      IS '分布式追踪ID';
COMMENT ON COLUMN sys_audit_log.before_data   IS '变更前快照，敏感字段已脱敏';
COMMENT ON COLUMN sys_audit_log.after_data    IS '变更后快照，敏感字段已脱敏';
COMMENT ON COLUMN sys_audit_log.result        IS '结果：success/failure';
COMMENT ON COLUMN sys_audit_log.http_status   IS 'HTTP响应码';
COMMENT ON COLUMN sys_audit_log.error_msg     IS '失败原因；禁止密码/令牌/身份证';
COMMENT ON COLUMN sys_audit_log.duration_ms   IS '请求耗时（毫秒）';
COMMENT ON COLUMN sys_audit_log.extra         IS '扩展字段：渠道、UA指纹等低频信息';
COMMENT ON COLUMN sys_audit_log.created_at    IS '分区键：写入时间，不可UPDATE';

CREATE INDEX idx_audit_log_tenant_created
    ON sys_audit_log (tenant_id, created_at DESC);
CREATE INDEX idx_audit_log_resource
    ON sys_audit_log (resource_type, resource_id);
CREATE INDEX idx_audit_log_user
    ON sys_audit_log (user_id, created_at DESC);
CREATE INDEX idx_audit_log_request
    ON sys_audit_log (request_id);

-- 幂等创建月分区；与 portal_db_03_sys.sql 对齐，预建 12 个月。
CREATE OR REPLACE FUNCTION fn_sys_audit_log_create_partition(p_month date)
RETURNS text
LANGUAGE plpgsql
AS $$
DECLARE
    v_start date := date_trunc('month', p_month)::date;
    v_end   date := (date_trunc('month', p_month) + interval '1 month')::date;
    v_name  text := format('sys_audit_log_p%s', to_char(v_start, 'YYYYMM'));
BEGIN
    IF to_regclass(v_name) IS NOT NULL THEN
        RETURN v_name;
    END IF;

    EXECUTE format(
        'CREATE TABLE %I PARTITION OF sys_audit_log FOR VALUES FROM (%L) TO (%L)',
        v_name,
        to_char(v_start, 'YYYY-MM-DD') || ' 00:00:00+08',
        to_char(v_end,   'YYYY-MM-DD') || ' 00:00:00+08'
    );
    RETURN v_name;
END;
$$;

DO $$
DECLARE
    i integer;
BEGIN
    FOR i IN 0..11 LOOP
        PERFORM fn_sys_audit_log_create_partition(
            (date_trunc('month', current_date) + make_interval(months => i))::date
        );
    END LOOP;
END;
$$;

-- DEFAULT 分区保证漏维护时写审计不中断；生产必须监控其行数为 0。
CREATE TABLE sys_audit_log_pdefault PARTITION OF sys_audit_log DEFAULT;

COMMIT;

-- 运行要求：
--   1) INSERT 一律写父表 sys_audit_log，禁止直写分区；
--   2) 审计只追加，业务代码不得 UPDATE/DELETE；
--   3) 每月 25 日前调用 fn_sys_audit_log_create_partition(next_month)；
--   4) sys_audit_log_pdefault 行数非 0 时立即告警并补建分区。

-- 回滚（仅用于空环境或演练库）：
--   DROP TABLE IF EXISTS sys_audit_log CASCADE;
--   DROP FUNCTION IF EXISTS fn_sys_audit_log_create_partition(date);
