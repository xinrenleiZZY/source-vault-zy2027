"""Make virtual machines global and restrict the admin role to the admin account."""
from __future__ import annotations

from alembic import op

revision = "0023"
down_revision = "0022"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Applications remain tenant-isolated. VM grants may target the same
    # global VM from roles in multiple tenants.
    op.execute(
        """
        CREATE OR REPLACE FUNCTION fn_iam_resource_grant_guard()
        RETURNS trigger LANGUAGE plpgsql AS $$
        DECLARE
            role_tenant bigint;
            resource_tenant bigint;
        BEGIN
            SELECT tenant_id INTO role_tenant FROM iam_role
             WHERE id = NEW.role_id AND deleted_at IS NULL;
            IF role_tenant IS NULL OR role_tenant <> NEW.tenant_id THEN
                RAISE EXCEPTION '资源授权角色与租户不匹配';
            END IF;
            IF NEW.resource_type = 'app' THEN
                SELECT tenant_id INTO resource_tenant FROM apps
                 WHERE id = NEW.resource_id;
                IF resource_tenant IS NULL OR resource_tenant <> NEW.tenant_id THEN
                    RAISE EXCEPTION '资源与授权租户不匹配';
                END IF;
            END IF;
            RETURN NEW;
        END $$;
        """
    )

    # VM records and live connection state are global across tenants.
    op.execute("ALTER TABLE vms NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE vms DISABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE vm_connection_sessions NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE vm_connection_sessions DISABLE ROW LEVEL SECURITY")

    # The remaining tables stay tenant scoped; temporarily disable RLS only
    # while duplicate VM references are repointed to the canonical record.
    for table in ("favorites", "iam_resource_grant"):
        op.execute(f"ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")

    op.execute(
        """
        CREATE TEMP TABLE vm_global_map ON COMMIT DROP AS
        WITH ranked AS (
            SELECT id,
                   first_value(id) OVER (
                       PARTITION BY lower(name), ip, port
                       ORDER BY tenant_id ASC, id ASC
                   ) AS canonical_id
              FROM vms
        )
        SELECT id AS duplicate_id, canonical_id
          FROM ranked
         WHERE id <> canonical_id
        """
    )

    op.execute(
        """
        INSERT INTO vm_roles (vm_id, role_id)
        SELECT map.canonical_id, relation.role_id
          FROM vm_roles relation
          JOIN vm_global_map map ON map.duplicate_id = relation.vm_id
        ON CONFLICT DO NOTHING
        """
    )
    op.execute(
        """
        DELETE FROM vm_roles relation
         USING vm_global_map map
         WHERE relation.vm_id = map.duplicate_id
        """
    )
    op.execute(
        """
        INSERT INTO iam_resource_grant (
            tenant_id, role_id, resource_type, resource_id,
            effect, source, created_by, created_at
        )
        SELECT grant_row.tenant_id, grant_row.role_id, 'vm',
               map.canonical_id, grant_row.effect, grant_row.source,
               grant_row.created_by, grant_row.created_at
          FROM iam_resource_grant grant_row
          JOIN vm_global_map map
            ON grant_row.resource_type = 'vm'
           AND grant_row.resource_id = map.duplicate_id
         WHERE grant_row.deleted_at IS NULL
           AND NOT EXISTS (
               SELECT 1
                 FROM iam_resource_grant existing
                WHERE existing.tenant_id = grant_row.tenant_id
                  AND existing.role_id = grant_row.role_id
                  AND existing.resource_type = 'vm'
                  AND existing.resource_id = map.canonical_id
                  AND existing.effect = grant_row.effect
                  AND existing.deleted_at IS NULL
           )
        """
    )
    op.execute(
        """
        DELETE FROM iam_resource_grant grant_row
         USING vm_global_map map
         WHERE grant_row.resource_type = 'vm'
           AND grant_row.resource_id = map.duplicate_id
        """
    )
    op.execute(
        """
        INSERT INTO favorites (
            tenant_id, user_id, resource_type, resource_id, created_at
        )
        SELECT favorite.tenant_id, favorite.user_id, 'vm',
               map.canonical_id, favorite.created_at
          FROM favorites favorite
          JOIN vm_global_map map
            ON favorite.resource_type = 'vm'
           AND favorite.resource_id = map.duplicate_id
         WHERE NOT EXISTS (
             SELECT 1
               FROM favorites existing
              WHERE existing.tenant_id = favorite.tenant_id
                AND existing.user_id = favorite.user_id
                AND existing.resource_type = 'vm'
                AND existing.resource_id = map.canonical_id
         )
        """
    )
    op.execute(
        """
        DELETE FROM favorites favorite
         USING vm_global_map map
         WHERE favorite.resource_type = 'vm'
           AND favorite.resource_id = map.duplicate_id
        """
    )
    op.execute(
        """
        UPDATE vm_connection_sessions session
           SET vm_id = map.canonical_id
          FROM vm_global_map map
         WHERE session.vm_id = map.duplicate_id
        """
    )
    op.execute(
        """
        DELETE FROM vms vm
         USING vm_global_map map
         WHERE vm.id = map.duplicate_id
        """
    )

    op.execute(
        """
        CREATE UNIQUE INDEX IF NOT EXISTS uk_vms_global_name_ip_port
        ON vms (lower(name), ip, port)
        """
    )

    for table in ("favorites", "iam_resource_grant"):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")

    # Only the literal admin account may retain or receive the admin role.
    op.execute(
        """
        UPDATE iam_user_role membership
           SET deleted_at = now(),
               status = 'revoked',
               updated_at = now()
          FROM iam_role role, iam_user account
         WHERE membership.role_id = role.id
           AND membership.user_id = account.id
           AND role.role_code = 'admin'
           AND membership.deleted_at IS NULL
           AND lower(account.username) <> 'admin'
        """
    )
    op.execute(
        """
        UPDATE iam_user_tenant
           SET perm_version = perm_version + 1,
               updated_at = now()
         WHERE deleted_at IS NULL
        """
    )


def downgrade() -> None:
    op.execute(
        """
        CREATE OR REPLACE FUNCTION fn_iam_resource_grant_guard()
        RETURNS trigger LANGUAGE plpgsql AS $$
        DECLARE
            role_tenant bigint;
            resource_tenant bigint;
        BEGIN
            SELECT tenant_id INTO role_tenant FROM iam_role
             WHERE id = NEW.role_id AND deleted_at IS NULL;
            IF role_tenant IS NULL OR role_tenant <> NEW.tenant_id THEN
                RAISE EXCEPTION '资源授权角色与租户不匹配';
            END IF;
            IF NEW.resource_type = 'app' THEN
                SELECT tenant_id INTO resource_tenant FROM apps WHERE id = NEW.resource_id;
            ELSIF NEW.resource_type = 'vm' THEN
                SELECT tenant_id INTO resource_tenant FROM vms WHERE id = NEW.resource_id;
            END IF;
            IF resource_tenant IS NULL OR resource_tenant <> NEW.tenant_id THEN
                RAISE EXCEPTION '资源与授权租户不匹配';
            END IF;
            RETURN NEW;
        END $$;
        """
    )
    op.execute("DROP INDEX IF EXISTS uk_vms_global_name_ip_port")
    op.execute("ALTER TABLE vms ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE vms FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE vm_connection_sessions ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE vm_connection_sessions FORCE ROW LEVEL SECURITY")
