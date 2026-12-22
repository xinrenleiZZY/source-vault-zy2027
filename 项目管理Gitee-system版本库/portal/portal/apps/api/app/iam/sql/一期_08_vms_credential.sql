-- =============================================================================
-- 一期_08_vms_credential.sql
--   一期 P0 安全修复 · 旧 vms 密码密文化（仅结构准备）
--   PostgreSQL 16 · 依赖：旧库 public.vms
--
--   说明：
--     1) 本脚本只增加密文列，不执行加密；加密必须由受控迁移程序完成，
--        AES-GCM 密钥不得进入 SQL、数据库、日志或 Git；
--     2) 现网 vms.password 可能是 fernet:v1 格式，兼容程序必须支持 Fernet 读取；
--     3) 迁移程序逐行执行 Fernet 解密 → AES-256-GCM 加密 → 验证 → 清空旧 password；
--     4) 新密文格式：aesgcm:v1:<key_version>:<base64url(nonce||ciphertext||tag)>。
-- =============================================================================

BEGIN;

DO $$
BEGIN
    IF to_regclass('public.vms') IS NULL THEN
        RAISE EXCEPTION '执行中止：未找到 public.vms，本脚本只能用于存量 v0 库';
    END IF;
END $$;

ALTER TABLE vms
    ALTER COLUMN password DROP NOT NULL,
    ADD COLUMN IF NOT EXISTS password_cipher text,
    ADD COLUMN IF NOT EXISTS password_key_version varchar(32),
    ADD COLUMN IF NOT EXISTS password_updated_at timestamptz;

COMMENT ON COLUMN vms.password_cipher
    IS 'AES-256-GCM 密文：aesgcm:v1:<key_version>:<base64url(nonce||ciphertext||tag)>';
COMMENT ON COLUMN vms.password_key_version
    IS '加密密钥标识，用于轮换与历史数据解密';
COMMENT ON COLUMN vms.password_updated_at
    IS '凭据最近加密/更新时间；NULL 表示待迁移';

-- 同一行不得同时保留旧凭据值与新密文。分阶段迁移应在一个 UPDATE 中完成 Fernet→AES 切换。
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
          FROM pg_constraint
         WHERE conname = 'ck_vms_password_exclusive'
           AND conrelid = 'vms'::regclass
    ) THEN
        ALTER TABLE vms
            ADD CONSTRAINT ck_vms_password_exclusive
            CHECK (NOT (password IS NOT NULL AND password_cipher IS NOT NULL));
    END IF;
END $$;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
          FROM pg_constraint
         WHERE conname = 'ck_vms_password_cipher_format'
           AND conrelid = 'vms'::regclass
    ) THEN
        ALTER TABLE vms
            ADD CONSTRAINT ck_vms_password_cipher_format
            CHECK (
                password_cipher IS NULL
                OR password_cipher ~ '^aesgcm:v1:[A-Za-z0-9._-]+:[A-Za-z0-9_-]+$'
            );
    END IF;
END $$;

COMMIT;

-- 迁移程序验收：
--   SELECT count(*) FROM vms WHERE password IS NOT NULL;                    -- 强制密文化后必须 = 0
--   SELECT count(*) FROM vms WHERE password_cipher IS NULL;                 -- 必须 = 0
--   SELECT password_key_version, count(*) FROM vms GROUP BY 1;              -- 密钥来源可追溯

-- 回滚限制：
--   若旧 password 已被清空，删除新增列不能恢复明文；只能从迁移前备份恢复。
--   DROP TABLE/COLUMN 不在本脚本中自动执行。
