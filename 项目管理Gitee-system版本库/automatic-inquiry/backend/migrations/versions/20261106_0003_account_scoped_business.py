"""Scope business facts by browser account.

Revision ID: 20261106_0003
Revises: 20261028_0002
Create Date: 2026-11-06
"""

from __future__ import annotations

from alembic import op

from app import config, db, db_schema


revision = "20261106_0003"
down_revision = "20261028_0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 使用与应用启动相同的幂等逻辑，保证已有数据库、ORM/驱动和迁移落地一致。
    with db.connect_pg(config.BUSINESS_DB_SCHEMA) as conn:
        db_schema.ensure_business_account_schema(conn)


def downgrade() -> None:
    schema = config.BUSINESS_DB_SCHEMA
    for table, old_pk in db_schema.BUSINESS_PRIMARY_KEYS.items():
        qtable = f'"{schema}"."{table}"'
        op.execute(f"""
            DO $$
            DECLARE pk_name text;
            BEGIN
              SELECT conname INTO pk_name
              FROM pg_constraint
              WHERE conrelid='{schema}.{table}'::regclass AND contype='p';
              IF pk_name IS NOT NULL THEN
                EXECUTE format('ALTER TABLE {schema}.%I DROP CONSTRAINT %I', '{table}', pk_name);
              END IF;
            END $$;
        """)
        cols = ", ".join(f'"{name}"' for name in old_pk)
        op.execute(f"ALTER TABLE {qtable} ADD PRIMARY KEY ({cols})")
        op.execute(f"ALTER TABLE {qtable} DROP COLUMN account_id")
