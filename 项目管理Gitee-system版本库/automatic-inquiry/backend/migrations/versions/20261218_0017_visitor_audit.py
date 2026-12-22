"""Add visitor audit storage for page views and UI clicks."""

from alembic import op


revision = "20261218_0017"
down_revision = "20261216_0016"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("SELECT pg_advisory_xact_lock(7620261217)")
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS ops.visitor_audit (
            id           BIGSERIAL PRIMARY KEY,
            at           BIGINT NOT NULL,
            username     TEXT NOT NULL DEFAULT '',
            display_name TEXT NOT NULL DEFAULT '',
            ip           TEXT NOT NULL DEFAULT '',
            event_type   TEXT NOT NULL DEFAULT 'page_view',
            path         TEXT NOT NULL DEFAULT '',
            page_title   TEXT NOT NULL DEFAULT '',
            target       TEXT NOT NULL DEFAULT '',
            referrer     TEXT NOT NULL DEFAULT '',
            user_agent   TEXT NOT NULL DEFAULT '',
            meta         TEXT NOT NULL DEFAULT '{}'
        )
        """
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_visitor_audit_at "
        "ON ops.visitor_audit(at DESC)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_visitor_audit_user "
        "ON ops.visitor_audit(username, at DESC)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_visitor_audit_ip "
        "ON ops.visitor_audit(ip, at DESC)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_visitor_audit_type "
        "ON ops.visitor_audit(event_type, at DESC)"
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS ops.visitor_audit")
