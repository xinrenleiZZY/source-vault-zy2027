"""Add role inheritance, cycle protection and baseline permission boundaries."""
from __future__ import annotations

from alembic import op

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS iam_role_inherit (
            id                   bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            tenant_id            bigint NOT NULL REFERENCES iam_tenant(id),
            role_id              bigint NOT NULL REFERENCES iam_role(id),
            inherits_role_id     bigint NOT NULL REFERENCES iam_role(id),
            include_permissions  boolean NOT NULL DEFAULT true,
            include_resources    boolean NOT NULL DEFAULT false,
            created_at           timestamptz NOT NULL DEFAULT now(),
            created_by           bigint NULL,
            deleted_at           timestamptz NULL,
            CONSTRAINT ck_role_inherit_not_self CHECK (role_id <> inherits_role_id)
        )
        """
    )
    op.execute(
        """
        CREATE UNIQUE INDEX IF NOT EXISTS uk_iam_role_inherit
        ON iam_role_inherit (tenant_id, role_id, inherits_role_id)
        WHERE deleted_at IS NULL
        """
    )
    op.execute(
        """
        CREATE OR REPLACE FUNCTION fn_iam_role_inherit_guard()
        RETURNS trigger LANGUAGE plpgsql AS $$
        DECLARE
            child_tenant bigint;
            parent_tenant bigint;
            cycle_found boolean;
        BEGIN
            IF NEW.role_id = NEW.inherits_role_id THEN
                RAISE EXCEPTION '角色不能继承自身';
            END IF;
            SELECT tenant_id INTO child_tenant FROM iam_role
             WHERE id = NEW.role_id AND deleted_at IS NULL;
            SELECT tenant_id INTO parent_tenant FROM iam_role
             WHERE id = NEW.inherits_role_id AND deleted_at IS NULL;
            IF child_tenant IS NULL OR parent_tenant IS NULL THEN
                RAISE EXCEPTION '继承角色不存在或已删除';
            END IF;
            IF child_tenant <> parent_tenant OR child_tenant <> NEW.tenant_id THEN
                RAISE EXCEPTION '角色继承不能跨租户';
            END IF;

            WITH RECURSIVE chain(node_id) AS (
                SELECT NEW.inherits_role_id
                UNION
                SELECT ri.inherits_role_id
                  FROM iam_role_inherit ri
                  JOIN chain c ON c.node_id = ri.role_id
                 WHERE ri.tenant_id = NEW.tenant_id
                   AND ri.deleted_at IS NULL
            )
            SELECT EXISTS (SELECT 1 FROM chain WHERE node_id = NEW.role_id)
              INTO cycle_found;
            IF cycle_found THEN
                RAISE EXCEPTION '角色继承形成循环';
            END IF;
            RETURN NEW;
        END $$;
        """
    )
    op.execute("DROP TRIGGER IF EXISTS trg_iam_role_inherit_guard ON iam_role_inherit")
    op.execute(
        """
        CREATE TRIGGER trg_iam_role_inherit_guard
        BEFORE INSERT OR UPDATE ON iam_role_inherit
        FOR EACH ROW EXECUTE FUNCTION fn_iam_role_inherit_guard()
        """
    )

    op.execute(
        """
        INSERT INTO iam_role_inherit (
            tenant_id, role_id, inherits_role_id,
            include_permissions, include_resources, created_at
        )
        SELECT child.tenant_id, child.id, parent.id, true, false, now()
          FROM iam_role child
          JOIN iam_role parent
            ON parent.tenant_id = child.tenant_id
           AND parent.role_code = 'user'
           AND parent.deleted_at IS NULL
         WHERE child.tenant_id = 1
           AND child.deleted_at IS NULL
           AND child.role_code NOT IN (
               'admin', 'user', 'guest', 'supplier', 'executive'
           )
           AND NOT EXISTS (
               SELECT 1 FROM iam_role_inherit ri
                WHERE ri.tenant_id = child.tenant_id
                  AND ri.role_id = child.id
                  AND ri.inherits_role_id = parent.id
                  AND ri.deleted_at IS NULL
           )
        """
    )
    op.execute(
        """
        INSERT INTO iam_role_inherit (
            tenant_id, role_id, inherits_role_id,
            include_permissions, include_resources, created_at
        )
        SELECT child.tenant_id, child.id, parent.id, true, false, now()
          FROM iam_role child
          JOIN iam_role parent
            ON parent.tenant_id = child.tenant_id
           AND parent.role_code = 'guest'
           AND parent.deleted_at IS NULL
         WHERE child.tenant_id = 1
           AND child.role_code = 'supplier'
           AND child.deleted_at IS NULL
           AND NOT EXISTS (
               SELECT 1 FROM iam_role_inherit ri
                WHERE ri.tenant_id = child.tenant_id
                  AND ri.role_id = child.id
                  AND ri.inherits_role_id = parent.id
                  AND ri.deleted_at IS NULL
           )
        """
    )

    # Least-privilege baseline: VM connection and Feishu management are not
    # inherent employee rights. Existing operators keep VM connectivity.
    op.execute(
        """
        UPDATE iam_role_permission rp
           SET deleted_at = now(),
               updated_at = now()
          FROM iam_role r, iam_permission p
         WHERE rp.role_id = r.id
           AND rp.permission_id = p.id
           AND r.tenant_id = 1
           AND r.role_code = 'user'
           AND p.code IN ('portal:vm:connect', 'portal:feishu:manage')
           AND rp.deleted_at IS NULL
        """
    )
    op.execute(
        """
        INSERT INTO iam_role_permission (
            tenant_id, role_id, permission_id, effect, granted_at, remark
        )
        SELECT 1, r.id, p.id, 'allow', now(), 'VM operator baseline'
          FROM iam_role r
          JOIN iam_permission p
            ON p.deleted_at IS NULL
           AND p.code = 'portal:vm:connect'
         WHERE r.tenant_id = 1
           AND r.role_code IN ('it', '运营')
           AND r.deleted_at IS NULL
           AND NOT EXISTS (
               SELECT 1 FROM iam_role_permission rp
                WHERE rp.role_id = r.id
                  AND rp.permission_id = p.id
                  AND rp.deleted_at IS NULL
           )
        """
    )
    op.execute(
        """
        UPDATE iam_user_tenant
           SET perm_version = perm_version + 1,
               updated_at = now()
         WHERE tenant_id = 1
           AND deleted_at IS NULL
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS iam_role_inherit")
    op.execute("DROP FUNCTION IF EXISTS fn_iam_role_inherit_guard()")
