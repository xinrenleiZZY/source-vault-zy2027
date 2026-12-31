"""Add AIS-side DSH session mapping, approved facts and call audit."""

from alembic import op


revision = "20261230_0019"
down_revision = "20261222_0018"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("SELECT pg_advisory_xact_lock(7620261230)")
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS ops.dsh_sessions (
            campaign_id       BIGINT NOT NULL,
            conv_key          TEXT NOT NULL,
            account_id        TEXT NOT NULL DEFAULT 'no1',
            session_key       TEXT NOT NULL,
            session_id        TEXT,
            revision          BIGINT NOT NULL DEFAULT 0,
            status            TEXT NOT NULL DEFAULT 'active',
            supplier_ref      TEXT NOT NULL DEFAULT '',
            kb_version        TEXT NOT NULL DEFAULT '',
            sop_version       TEXT NOT NULL DEFAULT '',
            recovery_count    BIGINT NOT NULL DEFAULT 0,
            last_recovery_at  BIGINT,
            created_at        BIGINT,
            updated_at        BIGINT,
            PRIMARY KEY (campaign_id, conv_key)
        )
        """
    )
    op.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_dsh_sessions_session_key "
        "ON ops.dsh_sessions(session_key)"
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS ops.dsh_approved_facts (
            campaign_id       BIGINT NOT NULL,
            conv_key          TEXT NOT NULL,
            field             TEXT NOT NULL,
            value_json        TEXT NOT NULL,
            evidence_ids_json TEXT NOT NULL DEFAULT '[]',
            confidence        DOUBLE PRECISION,
            proposal_id       TEXT NOT NULL DEFAULT '',
            analysis_id       TEXT NOT NULL DEFAULT '',
            approved_at       BIGINT NOT NULL,
            updated_at        BIGINT NOT NULL,
            PRIMARY KEY (campaign_id, conv_key, field)
        )
        """
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS ops.dsh_calls (
            id                    BIGSERIAL PRIMARY KEY,
            client_request_id     TEXT NOT NULL UNIQUE,
            request_id            TEXT,
            endpoint              TEXT NOT NULL,
            method                TEXT NOT NULL,
            campaign_id           BIGINT,
            account_id            TEXT NOT NULL DEFAULT '',
            conv_key              TEXT NOT NULL DEFAULT '',
            session_id            TEXT NOT NULL DEFAULT '',
            analysis_id           TEXT NOT NULL DEFAULT '',
            reply_id              TEXT NOT NULL DEFAULT '',
            commit_id             TEXT NOT NULL DEFAULT '',
            kb_version            TEXT NOT NULL DEFAULT '',
            sop_version           TEXT NOT NULL DEFAULT '',
            matched_rule_ids_json TEXT NOT NULL DEFAULT '[]',
            status_code           BIGINT NOT NULL DEFAULT 0,
            error_code            TEXT NOT NULL DEFAULT '',
            error_message         TEXT NOT NULL DEFAULT '',
            retryable             BOOLEAN NOT NULL DEFAULT FALSE,
            recovery_recovered    BOOLEAN NOT NULL DEFAULT FALSE,
            recovery_code         TEXT NOT NULL DEFAULT '',
            duration_ms           BIGINT NOT NULL DEFAULT 0,
            created_at            BIGINT NOT NULL,
            finished_at           BIGINT NOT NULL
        )
        """
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_dsh_calls_campaign "
        "ON ops.dsh_calls(campaign_id, created_at DESC)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_dsh_calls_session "
        "ON ops.dsh_calls(session_id, created_at DESC)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_dsh_calls_created "
        "ON ops.dsh_calls(created_at DESC)"
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS ops.dsh_calls")
    op.execute("DROP TABLE IF EXISTS ops.dsh_approved_facts")
    op.execute("DROP TABLE IF EXISTS ops.dsh_sessions")
