"""Grant the IT position tenant-wide access to the user directory."""
from __future__ import annotations

from alembic import op

revision = "0026"
down_revision = "0025"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        INSERT INTO iam_role_data_scope (
            tenant_id, role_id, resource_code, scope_type,
            field_mask, created_by, updated_by
        )
        SELECT
            r.tenant_id, r.id, 'iam:user', 'tenant',
            '{}'::jsonb, 0, 0
          FROM iam_role r
         WHERE r.deleted_at IS NULL
           AND r.status = 'enabled'
           AND r.role_code = 'position_it_information'
           AND EXISTS (
               SELECT 1
                 FROM iam_role_permission rp
                 JOIN iam_permission p ON p.id = rp.permission_id
                WHERE rp.tenant_id = r.tenant_id
                  AND rp.role_id = r.id
                  AND rp.effect = 'allow'
                  AND rp.deleted_at IS NULL
                  AND p.code = 'iam:user:read'
                  AND p.status = 'enabled'
                  AND p.deleted_at IS NULL
           )
           AND NOT EXISTS (
               SELECT 1
                 FROM iam_role_data_scope ds
                WHERE ds.tenant_id = r.tenant_id
                  AND ds.role_id = r.id
                  AND ds.resource_code = 'iam:user'
                  AND ds.deleted_at IS NULL
           )
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DELETE FROM iam_role_data_scope ds
         USING iam_role r
         WHERE ds.role_id = r.id
           AND ds.tenant_id = r.tenant_id
           AND r.role_code = 'position_it_information'
           AND ds.resource_code = 'iam:user'
           AND ds.scope_type = 'tenant'
           AND ds.created_by = 0
           AND ds.updated_by = 0
        """
    )
