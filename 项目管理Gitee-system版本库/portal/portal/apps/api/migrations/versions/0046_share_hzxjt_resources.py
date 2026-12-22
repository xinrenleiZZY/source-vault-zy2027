"""Share every HZXJT app and VM with all active companies."""
from __future__ import annotations

from alembic import op

revision = "0046"
down_revision = "0045"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Migration runs as the table owner. Temporarily lift forced RLS while
    # preparing a company-wide sharing operation, then restore it below.
    for table in ("apps", "vms", "portal_resource_share", "iam_resource_grant"):
        op.execute(f"ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")

    op.execute(
        """
        CREATE TEMP TABLE resource_share_targets (
            tenant_id bigint PRIMARY KEY
        ) ON COMMIT DROP
        """
    )
    op.execute(
        """
        INSERT INTO resource_share_targets (tenant_id)
        SELECT id
          FROM iam_tenant
         WHERE id <> 1
           AND status = 'active'
           AND deleted_at IS NULL
        """
    )
    op.execute(
        """
        CREATE TEMP TABLE hzxjt_owned_resources ON COMMIT DROP AS
        SELECT 'app'::varchar(16) AS resource_type, app_row.id AS resource_id
          FROM apps app_row
         WHERE app_row.tenant_id = 1
        UNION ALL
        SELECT 'vm'::varchar(16), vm_row.id
          FROM vms vm_row
         WHERE vm_row.tenant_id = 1
        """
    )

    # Create explicit pending rows first so the share table transition trigger
    # validates ownership, then activate them as the requested bulk operation.
    op.execute(
        """
        INSERT INTO portal_resource_share (
            resource_type, resource_id, owner_tenant_id, target_tenant_id,
            status, created_at, updated_at
        )
        SELECT resource.resource_type,
               resource.resource_id,
               1,
               target.tenant_id,
               'pending',
               now(),
               now()
          FROM hzxjt_owned_resources resource
         CROSS JOIN resource_share_targets target
         WHERE NOT EXISTS (
             SELECT 1
               FROM portal_resource_share existing
              WHERE existing.resource_type = resource.resource_type
                AND existing.resource_id = resource.resource_id
                AND existing.owner_tenant_id = 1
                AND existing.target_tenant_id = target.tenant_id
                AND existing.status IN ('pending', 'active')
         )
        """
    )
    op.execute(
        """
        UPDATE portal_resource_share share_row
           SET status = 'active',
               responded_at = COALESCE(share_row.responded_at, now()),
               updated_at = now()
          FROM resource_share_targets target
         WHERE share_row.owner_tenant_id = 1
           AND share_row.target_tenant_id = target.tenant_id
           AND share_row.resource_type IN ('app', 'vm')
           AND share_row.status = 'pending'
        """
    )

    # Receiver grants are regenerated from HZXJT's current grants. Existing
    # target-local grants for these shared resources are replaced so every
    # company has the same role-code set.
    op.execute(
        """
        DELETE FROM iam_resource_grant grant_row
         USING hzxjt_owned_resources resource,
               resource_share_targets target
         WHERE grant_row.tenant_id = target.tenant_id
           AND grant_row.resource_type = resource.resource_type
           AND grant_row.resource_id = resource.resource_id
        """
    )
    op.execute(
        """
        INSERT INTO iam_resource_grant (
            tenant_id, role_id, resource_type, resource_id,
            effect, source, created_at
        )
        SELECT target.tenant_id,
               target_role.id,
               source_grant.resource_type,
               source_grant.resource_id,
               source_grant.effect,
               source_grant.source,
               now()
          FROM iam_resource_grant source_grant
          JOIN hzxjt_owned_resources resource
            ON resource.resource_type = source_grant.resource_type
           AND resource.resource_id = source_grant.resource_id
          JOIN iam_role source_role
            ON source_role.id = source_grant.role_id
           AND source_role.tenant_id = 1
           AND source_role.deleted_at IS NULL
          JOIN resource_share_targets target ON true
          JOIN iam_role target_role
            ON target_role.tenant_id = target.tenant_id
           AND target_role.role_code = source_role.role_code
           AND target_role.deleted_at IS NULL
         WHERE source_grant.tenant_id = 1
           AND source_grant.deleted_at IS NULL
           AND source_grant.resource_type IN ('app', 'vm')
        """
    )

    # Every active member's next request sees the new resource visibility from
    # the database immediately; bumping the marker also refreshes any caches.
    op.execute(
        """
        UPDATE iam_user_tenant membership
           SET perm_version = perm_version + 1,
               updated_at = now()
          FROM resource_share_targets target
         WHERE membership.tenant_id = target.tenant_id
           AND membership.deleted_at IS NULL
        """
    )

    # Migration contract: every owned resource has exactly one active share
    # for every active target company.
    op.execute(
        """
        DO $$
        DECLARE
            invalid_resource text;
        BEGIN
            SELECT resource.resource_type || '#' || resource.resource_id
              INTO invalid_resource
              FROM resource_share_targets target
              CROSS JOIN hzxjt_owned_resources resource
             WHERE NOT EXISTS (
                   SELECT 1
                     FROM portal_resource_share share_row
                    WHERE share_row.resource_type = resource.resource_type
                      AND share_row.resource_id = resource.resource_id
                      AND share_row.owner_tenant_id = 1
                      AND share_row.target_tenant_id = target.tenant_id
                      AND share_row.status = 'active'
             )
             LIMIT 1;
            IF invalid_resource IS NOT NULL THEN
                RAISE EXCEPTION
                    '资源 % 缺少目标公司的有效共享关系',
                    invalid_resource;
            END IF;
        END $$;
        """
    )

    for table in ("apps", "vms", "portal_resource_share", "iam_resource_grant"):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")


def downgrade() -> None:
    # Bulk sharing is an operational data action with audit value. Receiver
    # grants and shares are intentionally not silently removed on schema
    # rollback; administrators can revoke them through sharing management.
    pass
