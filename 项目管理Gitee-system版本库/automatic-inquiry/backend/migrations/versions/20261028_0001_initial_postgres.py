"""Initial PostgreSQL schemas for system, business and account notifications."""

from alembic import op
from sqlalchemy import text

from app.db_schema import BUSINESS_DDL, SYSTEM_DDL

revision = "20261028_0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    connection = op.get_bind()
    for statement in (item.strip() for item in SYSTEM_DDL.split(";")):
        if statement:
            connection.execute(text(statement))
    for statement in (item.strip() for item in BUSINESS_DDL.split(";")):
        if statement:
            connection.execute(text(statement))
    connection.execute(text("CREATE SCHEMA IF NOT EXISTS knowledge"))


def downgrade() -> None:
    # 数据迁移不可逆：降级只移除空环境中的 schema，生产回滚应使用数据库备份。
    op.execute("DROP SCHEMA IF EXISTS business CASCADE")
    op.execute("DROP SCHEMA IF EXISTS ops CASCADE")
