"""Add confirmed HR employee information bindings."""
from __future__ import annotations

from alembic import op

revision = "0048"
down_revision = "0047"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE employee_information_bindings (
            id                    serial PRIMARY KEY,
            tenant_id             bigint NOT NULL REFERENCES iam_tenant(id) ON DELETE CASCADE,
            user_id               integer NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            company_id            varchar(64) NOT NULL,
            employee_id           varchar(128) NOT NULL,
            employee_no           varchar(128),
            real_name             varchar(100) NOT NULL,
            real_name_normalized  varchar(100) NOT NULL,
            department_name       varchar(200),
            job_title             varchar(200),
            details               jsonb NOT NULL DEFAULT '{}'::jsonb,
            bound_at              timestamptz NOT NULL DEFAULT now(),
            updated_at            timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT uq_employee_binding_tenant_user
                UNIQUE (tenant_id, user_id),
            CONSTRAINT uq_employee_binding_tenant_name
                UNIQUE (tenant_id, real_name_normalized),
            CONSTRAINT uq_employee_binding_tenant_employee
                UNIQUE (tenant_id, company_id, employee_id)
        )
        """
    )
    op.execute(
        """
        CREATE INDEX ix_employee_binding_tenant_created
            ON employee_information_bindings (tenant_id, bound_at DESC)
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DROP INDEX IF EXISTS ix_employee_binding_tenant_created
        """
    )
    op.execute(
        """
        DROP TABLE IF EXISTS employee_information_bindings
        """
    )
