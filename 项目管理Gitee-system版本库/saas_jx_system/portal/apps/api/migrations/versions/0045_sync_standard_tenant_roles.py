"""Synchronize all active companies to the 23 standard roles of HZXJT."""
from __future__ import annotations

from alembic import op

revision = "0045"
down_revision = "0044"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # The source count is part of the contract. Refuse to normalize tenants
    # against an accidentally incomplete source tenant.
    op.execute(
        """
        DO $$
        DECLARE
            source_count integer;
        BEGIN
            SELECT count(*) INTO source_count
              FROM iam_role
             WHERE tenant_id = 1
               AND deleted_at IS NULL;
            IF source_count <> 23 THEN
                RAISE EXCEPTION
                    '枢纽标准角色应为 23 个，当前为 % 个',
                    source_count;
            END IF;
        END $$;
        """
    )

    op.execute(
        """
        CREATE TEMP TABLE role_sync_tenants (
            tenant_id bigint PRIMARY KEY
        ) ON COMMIT DROP
        """
    )
    op.execute(
        """
        INSERT INTO role_sync_tenants (tenant_id)
        SELECT id
          FROM iam_tenant
         WHERE id <> 1
           AND status = 'active'
           AND deleted_at IS NULL
        """
    )

    # Extras must be removed from active authorization first. Rows are
    # soft-deleted to retain audit history and avoid breaking references.
    op.execute(
        """
        CREATE TEMP TABLE role_sync_extras ON COMMIT DROP AS
        SELECT role_row.id AS role_id,
               role_row.tenant_id,
               role_row.role_code
          FROM iam_role role_row
          JOIN role_sync_tenants target
            ON target.tenant_id = role_row.tenant_id
         WHERE role_row.deleted_at IS NULL
           AND NOT EXISTS (
               SELECT 1
                 FROM iam_role source_role
                WHERE source_role.tenant_id = 1
                  AND source_role.deleted_at IS NULL
                  AND source_role.role_code = role_row.role_code
           )
        """
    )
    op.execute(
        """
        UPDATE iam_user_role user_role
           SET status = 'revoked',
               deleted_at = now(),
               updated_at = now()
          FROM role_sync_extras extra
         WHERE user_role.role_id = extra.role_id
           AND user_role.tenant_id = extra.tenant_id
           AND user_role.deleted_at IS NULL
        """
    )
    op.execute(
        """
        UPDATE iam_role_permission permission_grant
           SET deleted_at = now(),
               updated_at = now()
          FROM role_sync_extras extra
         WHERE permission_grant.role_id = extra.role_id
           AND permission_grant.tenant_id = extra.tenant_id
           AND permission_grant.deleted_at IS NULL
        """
    )
    op.execute(
        """
        UPDATE iam_role_inherit inheritance
           SET deleted_at = now()
          FROM role_sync_extras extra
         WHERE (
               inheritance.role_id = extra.role_id
               OR inheritance.inherits_role_id = extra.role_id
           )
           AND inheritance.tenant_id = extra.tenant_id
           AND inheritance.deleted_at IS NULL
        """
    )
    op.execute(
        """
        UPDATE iam_role_data_scope data_scope
           SET deleted_at = now(),
               updated_at = now()
          FROM role_sync_extras extra
         WHERE data_scope.role_id = extra.role_id
           AND data_scope.tenant_id = extra.tenant_id
           AND data_scope.deleted_at IS NULL
        """
    )
    op.execute(
        """
        UPDATE iam_resource_grant resource_grant
           SET deleted_at = now()
          FROM role_sync_extras extra
         WHERE resource_grant.role_id = extra.role_id
           AND resource_grant.tenant_id = extra.tenant_id
           AND resource_grant.deleted_at IS NULL
        """
    )
    op.execute(
        """
        UPDATE iam_role role_row
           SET status = 'disabled',
               deleted_at = now(),
               updated_at = now()
          FROM role_sync_extras extra
         WHERE role_row.id = extra.role_id
           AND role_row.tenant_id = extra.tenant_id
           AND role_row.deleted_at IS NULL
        """
    )

    # Upsert by role_code so existing target role IDs and eligible user-role
    # bindings remain intact while metadata exactly follows HZXJT.
    op.execute(
        """
        INSERT INTO iam_role (
            tenant_id, role_code, role_name, role_type, scope_level,
            is_system, is_assignable, sort_order, status,
            description, remark, created_at, updated_at
        )
        SELECT target.tenant_id,
               source.role_code,
               source.role_name,
               source.role_type,
               source.scope_level,
               source.is_system,
               source.is_assignable,
               source.sort_order,
               source.status,
               source.description,
               source.remark,
               now(),
               now()
          FROM role_sync_tenants target
         CROSS JOIN iam_role source
         WHERE source.tenant_id = 1
           AND source.deleted_at IS NULL
        ON CONFLICT (tenant_id, role_code)
            WHERE deleted_at IS NULL
        DO UPDATE SET
            role_name = EXCLUDED.role_name,
            role_type = EXCLUDED.role_type,
            scope_level = EXCLUDED.scope_level,
            is_system = EXCLUDED.is_system,
            is_assignable = EXCLUDED.is_assignable,
            sort_order = EXCLUDED.sort_order,
            status = EXCLUDED.status,
            description = EXCLUDED.description,
            remark = EXCLUDED.remark,
            updated_at = now()
        """
    )

    # Exact permission mirror for all 23 standard roles.
    op.execute(
        """
        DELETE FROM iam_role_permission permission_grant
         USING role_sync_tenants target,
               iam_role target_role,
               iam_role source_role
         WHERE target_role.tenant_id = target.tenant_id
           AND target_role.deleted_at IS NULL
           AND source_role.tenant_id = 1
           AND source_role.deleted_at IS NULL
           AND source_role.role_code = target_role.role_code
           AND permission_grant.tenant_id = target.tenant_id
           AND permission_grant.role_id = target_role.id
        """
    )
    op.execute(
        """
        INSERT INTO iam_role_permission (
            tenant_id, role_id, permission_id, effect,
            granted_at, granted_by, remark
        )
        SELECT target_role.tenant_id,
               target_role.id,
               source_grant.permission_id,
               source_grant.effect,
               now(),
               NULL,
               source_grant.remark
          FROM role_sync_tenants target
          JOIN iam_role target_role
            ON target_role.tenant_id = target.tenant_id
           AND target_role.deleted_at IS NULL
          JOIN iam_role source_role
            ON source_role.tenant_id = 1
           AND source_role.deleted_at IS NULL
           AND source_role.role_code = target_role.role_code
          JOIN iam_role_permission source_grant
            ON source_grant.tenant_id = 1
           AND source_grant.role_id = source_role.id
           AND source_grant.deleted_at IS NULL
        """
    )

    # Rebuild role inheritance using local target role IDs mapped by role_code.
    op.execute(
        """
        UPDATE iam_role_inherit inheritance
           SET deleted_at = now()
          FROM role_sync_tenants target
         WHERE inheritance.tenant_id = target.tenant_id
           AND inheritance.deleted_at IS NULL
        """
    )
    op.execute(
        """
        INSERT INTO iam_role_inherit (
            tenant_id, role_id, inherits_role_id,
            include_permissions, include_resources,
            created_at, created_by
        )
        SELECT target.tenant_id,
               target_child.id,
               target_parent.id,
               source_inherit.include_permissions,
               source_inherit.include_resources,
               now(),
               NULL
          FROM role_sync_tenants target
          JOIN iam_role source_child
            ON source_child.tenant_id = 1
           AND source_child.deleted_at IS NULL
          JOIN iam_role source_parent
            ON source_parent.tenant_id = 1
           AND source_parent.deleted_at IS NULL
          JOIN iam_role_inherit source_inherit
            ON source_inherit.tenant_id = 1
           AND source_inherit.role_id = source_child.id
           AND source_inherit.inherits_role_id = source_parent.id
           AND source_inherit.deleted_at IS NULL
          JOIN iam_role target_child
            ON target_child.tenant_id = target.tenant_id
           AND target_child.deleted_at IS NULL
           AND target_child.role_code = source_child.role_code
          JOIN iam_role target_parent
            ON target_parent.tenant_id = target.tenant_id
           AND target_parent.deleted_at IS NULL
           AND target_parent.role_code = source_parent.role_code
        """
    )

    # Role data scopes only contain tenant-independent scope types and field
    # masks, so they can be mirrored safely. Organization membership remains
    # tenant-local.
    op.execute(
        """
        UPDATE iam_role_data_scope data_scope
           SET deleted_at = now(),
               updated_at = now()
          FROM role_sync_tenants target
         WHERE data_scope.tenant_id = target.tenant_id
           AND data_scope.deleted_at IS NULL
        """
    )
    op.execute(
        """
        INSERT INTO iam_role_data_scope (
            tenant_id, role_id, resource_code, scope_type,
            field_mask, created_at, updated_at
        )
        SELECT target.tenant_id,
               target_role.id,
               source_scope.resource_code,
               source_scope.scope_type,
               source_scope.field_mask,
               now(),
               now()
          FROM role_sync_tenants target
          JOIN iam_role source_role
            ON source_role.tenant_id = 1
           AND source_role.deleted_at IS NULL
          JOIN iam_role target_role
            ON target_role.tenant_id = target.tenant_id
           AND target_role.deleted_at IS NULL
           AND target_role.role_code = source_role.role_code
          JOIN iam_role_data_scope source_scope
            ON source_scope.tenant_id = 1
           AND source_scope.role_id = source_role.id
           AND source_scope.deleted_at IS NULL
        """
    )

    # Force active sessions to rebuild their authorization snapshot.
    op.execute(
        """
        UPDATE iam_user_tenant membership
           SET perm_version = perm_version + 1,
               updated_at = now()
          FROM role_sync_tenants target
         WHERE membership.tenant_id = target.tenant_id
           AND membership.deleted_at IS NULL
        """
    )

    op.execute(
        """
        DO $$
        DECLARE
            invalid_tenant bigint;
            actual_count integer;
        BEGIN
            SELECT target.tenant_id, count(role_row.id)
              INTO invalid_tenant, actual_count
              FROM role_sync_tenants target
              LEFT JOIN iam_role role_row
                ON role_row.tenant_id = target.tenant_id
               AND role_row.deleted_at IS NULL
             GROUP BY target.tenant_id
            HAVING count(role_row.id) <> 23
             LIMIT 1;
            IF invalid_tenant IS NOT NULL THEN
                RAISE EXCEPTION
                    '租户 % 同步后角色数量为 %，应为 23',
                    invalid_tenant, actual_count;
            END IF;
        END $$;
        """
    )


def downgrade() -> None:
    # This normalization intentionally preserves soft-deleted history. The
    # previous per-tenant role variations are not reconstructed on rollback.
    pass
