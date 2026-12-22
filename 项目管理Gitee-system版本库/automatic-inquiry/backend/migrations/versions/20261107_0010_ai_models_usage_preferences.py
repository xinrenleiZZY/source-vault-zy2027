"""Add multi-provider AI models, usage attribution, and account preferences."""

from alembic import op


revision = "20261107_0010"
down_revision = "20261107_0009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS pgcrypto")
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS ops.ai_providers (
            provider_id   TEXT PRIMARY KEY,
            name          TEXT NOT NULL,
            protocol      TEXT NOT NULL DEFAULT 'openai_compatible',
            base_url      TEXT NOT NULL,
            api_key_enc   BYTEA,
            enabled       BIGINT NOT NULL DEFAULT 1,
            config_json   TEXT NOT NULL DEFAULT '{}',
            created_at    BIGINT NOT NULL,
            updated_at    BIGINT NOT NULL
        )
        """
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS ops.ai_models (
            id                  BIGSERIAL PRIMARY KEY,
            provider_id         TEXT NOT NULL,
            model_key           TEXT NOT NULL,
            display_name        TEXT NOT NULL,
            context_window      BIGINT,
            max_output_tokens   BIGINT NOT NULL DEFAULT 4096,
            supports_vision     BIGINT NOT NULL DEFAULT 0,
            supports_json       BIGINT NOT NULL DEFAULT 1,
            input_price         DOUBLE PRECISION,
            output_price        DOUBLE PRECISION,
            currency            TEXT NOT NULL DEFAULT 'CNY',
            enabled             BIGINT NOT NULL DEFAULT 1,
            is_default          BIGINT NOT NULL DEFAULT 0,
            config_json         TEXT NOT NULL DEFAULT '{}',
            created_at          BIGINT NOT NULL,
            updated_at          BIGINT NOT NULL,
            UNIQUE(provider_id, model_key)
        )
        """
    )
    op.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_ai_models_one_default "
        "ON ops.ai_models(is_default) WHERE is_default = 1"
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS ops.ai_model_routes (
            route_key   TEXT PRIMARY KEY,
            model_id    BIGINT,
            updated_at  BIGINT NOT NULL
        )
        """
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS ops.user_preferences (
            username          TEXT PRIMARY KEY,
            user_id           BIGINT,
            theme             TEXT NOT NULL DEFAULT 'system',
            language          TEXT NOT NULL DEFAULT 'system',
            task_notifications BIGINT NOT NULL DEFAULT 1,
            recent_event_notifications BIGINT NOT NULL DEFAULT 1,
            updated_at        BIGINT NOT NULL
        )
        """
    )
    op.execute(
        "ALTER TABLE ops.notifications "
        "ADD COLUMN IF NOT EXISTS category TEXT NOT NULL DEFAULT 'general'"
    )
    for column, kind in (
        ("provider_id", "TEXT"),
        ("provider_name", "TEXT"),
        ("model_config_id", "BIGINT"),
        ("portal_user_id", "BIGINT"),
        ("portal_username", "TEXT"),
        ("estimated_cost", "DOUBLE PRECISION"),
        ("currency", "TEXT"),
    ):
        op.execute(
            f"ALTER TABLE business.ai_calls "
            f"ADD COLUMN IF NOT EXISTS {column} {kind}"
        )

    now = "EXTRACT(EPOCH FROM clock_timestamp()) * 1000"
    op.execute(
        f"""
        INSERT INTO ops.ai_providers(
            provider_id,name,protocol,base_url,enabled,config_json,created_at,updated_at
        ) VALUES (
            'deepseek','DeepSeek','openai_compatible','https://api.deepseek.com',
            1,'{{}}',{now},{now}
        ) ON CONFLICT(provider_id) DO NOTHING
        """
    )
    op.execute(
        f"""
        INSERT INTO ops.ai_models(
            provider_id,model_key,display_name,context_window,max_output_tokens,
            supports_vision,supports_json,currency,enabled,is_default,config_json,
            created_at,updated_at
        ) VALUES (
            'deepseek','deepseek-flash','DeepSeek Flash',64000,4096,
            1,1,'CNY',1,1,'{{}}',{now},{now}
        ) ON CONFLICT(provider_id,model_key) DO NOTHING
        """
    )
    op.execute(
        """
        UPDATE business.ai_calls
        SET provider_id='deepseek', provider_name='DeepSeek',
            currency=COALESCE(currency,'CNY')
        WHERE COALESCE(model,'') LIKE 'deepseek%'
          AND COALESCE(provider_id,'')=''
        """
    )
    op.execute(
        """
        UPDATE business.ai_calls c
        SET model_config_id=m.id
        FROM ops.ai_models m
        WHERE c.model_config_id IS NULL
          AND m.provider_id='deepseek'
          AND m.model_key=c.model
        """
    )
    op.execute(
        """
        CREATE SEQUENCE IF NOT EXISTS business.ai_calls_gateway_id_seq
            START WITH 1000000000000
        """
    )
    op.execute(
        "ALTER TABLE business.ai_calls ALTER COLUMN id "
        "SET DEFAULT nextval('business.ai_calls_gateway_id_seq')"
    )


def downgrade() -> None:
    op.execute(
        "ALTER TABLE business.ai_calls ALTER COLUMN id DROP DEFAULT"
    )
    op.execute("DROP SEQUENCE IF EXISTS business.ai_calls_gateway_id_seq")
    for column in (
        "currency", "estimated_cost", "portal_username", "portal_user_id",
        "model_config_id", "provider_name", "provider_id",
    ):
        op.execute(
            f"ALTER TABLE business.ai_calls DROP COLUMN IF EXISTS {column}"
        )
    op.execute(
        "ALTER TABLE ops.notifications DROP COLUMN IF EXISTS category"
    )
    op.execute("DROP TABLE IF EXISTS ops.user_preferences")
    op.execute("DROP TABLE IF EXISTS ops.ai_model_routes")
    op.execute("DROP TABLE IF EXISTS ops.ai_models")
    op.execute("DROP TABLE IF EXISTS ops.ai_providers")
