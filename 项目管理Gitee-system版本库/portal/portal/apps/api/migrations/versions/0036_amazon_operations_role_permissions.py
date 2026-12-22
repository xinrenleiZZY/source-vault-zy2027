"""Rename the Amazon operations role and synchronize its permissions."""
from __future__ import annotations

from alembic import op

revision = "0036"
down_revision = "0035"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # The canonical source is the 35-permission operation role in HZXJT.
    op.execute(
        """
        DO $$
        DECLARE
            source_count integer;
        BEGIN
            SELECT count(*)
              INTO source_count
              FROM iam_role r
              JOIN iam_role_permission rp
                ON rp.role_id = r.id
               AND rp.tenant_id = r.tenant_id
               AND rp.deleted_at IS NULL
              JOIN iam_permission p
                ON p.id = rp.permission_id
               AND p.deleted_at IS NULL
               AND p.status = 'enabled'
             WHERE r.tenant_id = 1
               AND r.role_code = 'position_operations'
               AND r.deleted_at IS NULL;
            IF source_count <> 35 THEN
                RAISE EXCEPTION
                    'position_operations source permission count is %, expected 35',
                    source_count;
            END IF;
        END $$;
        """
    )
    op.execute(
        """
        UPDATE iam_role
           SET role_code = 'position_amazon_operations',
               updated_at = now()
         WHERE role_code = 'position_amazon'
           AND deleted_at IS NULL
        """
    )
    op.execute(
        """
        DELETE FROM iam_role_permission rp
         USING iam_role target_role
         WHERE rp.tenant_id = target_role.tenant_id
           AND rp.role_id = target_role.id
           AND target_role.role_code = 'position_amazon_operations'
           AND target_role.deleted_at IS NULL
        """
    )
    op.execute(
        """
        INSERT INTO iam_role_permission (
            tenant_id, role_id, permission_id, effect, granted_at, remark
        )
        SELECT target_role.tenant_id,
               target_role.id,
               source_rp.permission_id,
               'allow',
               now(),
               'Synced from position_operations by migration 0036'
          FROM iam_role target_role
          JOIN iam_role source_role
            ON source_role.tenant_id = 1
           AND source_role.role_code = 'position_operations'
           AND source_role.deleted_at IS NULL
          JOIN iam_role_permission source_rp
            ON source_rp.role_id = source_role.id
           AND source_rp.tenant_id = source_role.tenant_id
           AND source_rp.deleted_at IS NULL
          JOIN iam_permission p
            ON p.id = source_rp.permission_id
           AND p.deleted_at IS NULL
           AND p.status = 'enabled'
         WHERE target_role.role_code = 'position_amazon_operations'
           AND target_role.deleted_at IS NULL
        """
    )
    op.execute(
        """
        UPDATE iam_user_tenant membership
           SET perm_version = perm_version + 1,
               updated_at = now()
         WHERE membership.deleted_at IS NULL
           AND EXISTS (
               SELECT 1
                 FROM iam_role role
                WHERE role.tenant_id = membership.tenant_id
                  AND role.role_code = 'position_amazon_operations'
                  AND role.deleted_at IS NULL
           )
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DELETE FROM iam_role_permission rp
         USING iam_role target_role
         WHERE rp.tenant_id = target_role.tenant_id
           AND rp.role_id = target_role.id
           AND target_role.role_code = 'position_amazon_operations'
           AND target_role.deleted_at IS NULL
        """
    )
    op.execute(
        """
        INSERT INTO iam_role_permission (
            tenant_id, role_id, permission_id, effect, granted_at, remark
        )
        SELECT target_role.tenant_id,
               target_role.id,
               permission.id,
               'allow',
               now(),
               'Restored by migration 0036 downgrade'
          FROM iam_role target_role
          JOIN iam_permission permission
            ON permission.code IN (
                'iam:org:join:read',
                'iam:org:join:request',
                'iam:tenant:join:read',
                'iam:tenant:join:request',
                'portal:api-docs:read',
                'portal:approval:read'
            )
           AND permission.deleted_at IS NULL
         WHERE target_role.role_code = 'position_amazon_operations'
           AND target_role.deleted_at IS NULL
        """
    )
    op.execute(
        """
        UPDATE iam_role
           SET role_code = 'position_amazon',
               updated_at = now()
         WHERE role_code = 'position_amazon_operations'
           AND deleted_at IS NULL
        """
    )
    op.execute(
        """
        UPDATE iam_user_tenant membership
           SET perm_version = perm_version + 1,
               updated_at = now()
         WHERE membership.deleted_at IS NULL
           AND EXISTS (
               SELECT 1
                 FROM iam_role role
                WHERE role.tenant_id = membership.tenant_id
                  AND role.role_code = 'position_amazon'
                  AND role.deleted_at IS NULL
           )
        """
    )
