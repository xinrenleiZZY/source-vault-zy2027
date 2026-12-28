"""Separate application management from business application access."""
from __future__ import annotations

from alembic import op

revision = "0047"
down_revision = "0046"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Application managers retain manage/read/grant/share permissions, but no
    # longer receive blanket business visibility through read:all.
    op.execute(
        """
        UPDATE iam_role_permission rp
           SET deleted_at = now(),
               updated_at = now()
          FROM iam_role r, iam_permission p
         WHERE rp.role_id = r.id
           AND rp.tenant_id = r.tenant_id
           AND rp.permission_id = p.id
           AND r.role_code = 'app_vm_gm'
           AND r.deleted_at IS NULL
           AND p.code = 'portal:app:read:all'
           AND p.deleted_at IS NULL
           AND rp.deleted_at IS NULL
        """
    )


def downgrade() -> None:
    op.execute(
        """
        INSERT INTO iam_role_permission (
            tenant_id, role_id, permission_id, effect, granted_at, remark
        )
        SELECT r.tenant_id, r.id, p.id, 'allow', now(),
               'Rollback: restore app manager read-all'
          FROM iam_role r
          JOIN iam_permission p
            ON p.code = 'portal:app:read:all'
           AND p.deleted_at IS NULL
         WHERE r.role_code = 'app_vm_gm'
           AND r.deleted_at IS NULL
           AND NOT EXISTS (
               SELECT 1
                 FROM iam_role_permission rp
                WHERE rp.tenant_id = r.tenant_id
                  AND rp.role_id = r.id
                  AND rp.permission_id = p.id
                  AND rp.deleted_at IS NULL
           )
        """
    )
