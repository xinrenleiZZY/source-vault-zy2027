"""Create IAM resource grants and backfill legacy app/vm role assignments."""
from __future__ import annotations

from alembic import op

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS iam_resource_grant (
            id             bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            tenant_id      bigint NOT NULL REFERENCES iam_tenant(id),
            role_id        bigint NOT NULL REFERENCES iam_role(id),
            resource_type  varchar(16) NOT NULL,
            resource_id    bigint NOT NULL,
            effect         varchar(16) NOT NULL DEFAULT 'allow',
            source         varchar(16) NOT NULL DEFAULT 'manual',
            created_by     bigint NULL,
            created_at     timestamptz NOT NULL DEFAULT now(),
            deleted_at     timestamptz NULL,
            CONSTRAINT ck_resource_grant_type
                CHECK (resource_type IN ('app', 'vm')),
            CONSTRAINT ck_resource_grant_effect
                CHECK (effect IN ('allow', 'deny')),
            CONSTRAINT ck_resource_grant_source
                CHECK (source IN ('manual', 'legacy', 'system'))
        )
        """
    )
    op.execute(
        """
        CREATE UNIQUE INDEX IF NOT EXISTS uk_iam_resource_grant
        ON iam_resource_grant (
            tenant_id, role_id, resource_type, resource_id, effect
        )
        WHERE deleted_at IS NULL
        """
    )
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_iam_resource_grant_role
        ON iam_resource_grant (tenant_id, role_id, resource_type)
        WHERE deleted_at IS NULL
        """
    )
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
    op.execute("DROP TRIGGER IF EXISTS trg_iam_resource_grant_guard ON iam_resource_grant")
    op.execute(
        """
        CREATE TRIGGER trg_iam_resource_grant_guard
        BEFORE INSERT OR UPDATE ON iam_resource_grant
        FOR EACH ROW EXECUTE FUNCTION fn_iam_resource_grant_guard()
        """
    )
    op.execute(
        """
        INSERT INTO iam_resource_grant (
            tenant_id, role_id, resource_type, resource_id,
            effect, source, created_at
        )
        SELECT a.tenant_id, ir.id, 'app', ar.app_id, 'allow', 'legacy', now()
          FROM app_roles ar
          JOIN apps a ON a.id = ar.app_id
          JOIN iam_role ir
            ON ir.tenant_id = a.tenant_id
           AND ir.legacy_role_id = ar.role_id
           AND ir.deleted_at IS NULL
         WHERE NOT EXISTS (
             SELECT 1 FROM iam_resource_grant g
              WHERE g.tenant_id = a.tenant_id
                AND g.role_id = ir.id
                AND g.resource_type = 'app'
                AND g.resource_id = ar.app_id
                AND g.effect = 'allow'
                AND g.deleted_at IS NULL
         )
        """
    )
    op.execute(
        """
        INSERT INTO iam_resource_grant (
            tenant_id, role_id, resource_type, resource_id,
            effect, source, created_at
        )
        SELECT v.tenant_id, ir.id, 'vm', vr.vm_id, 'allow', 'legacy', now()
          FROM vm_roles vr
          JOIN vms v ON v.id = vr.vm_id
          JOIN iam_role ir
            ON ir.tenant_id = v.tenant_id
           AND ir.legacy_role_id = vr.role_id
           AND ir.deleted_at IS NULL
         WHERE NOT EXISTS (
             SELECT 1 FROM iam_resource_grant g
              WHERE g.tenant_id = v.tenant_id
                AND g.role_id = ir.id
                AND g.resource_type = 'vm'
                AND g.resource_id = vr.vm_id
                AND g.effect = 'allow'
                AND g.deleted_at IS NULL
         )
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS iam_resource_grant")
    op.execute("DROP FUNCTION IF EXISTS fn_iam_resource_grant_guard()")
