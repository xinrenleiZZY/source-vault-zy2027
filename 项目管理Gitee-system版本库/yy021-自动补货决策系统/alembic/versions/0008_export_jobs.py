"""导出中心导出工单表 export_jobs

Revision ID: 0008_export_jobs
Revises: 0007_festival_kind
Create Date: 2026-10-14

新增 export_jobs：页面点「导出」提交的工单（来源页面 / 筛选条件 / 字段 / 进度 /
行数 / 落盘文件），由后台异步生成 CSV，导出中心负责展示与下载。
使用 IF NOT EXISTS，可在既有库上重复执行。
"""

from alembic import op

revision = "0008_export_jobs"
down_revision = "0007_festival_kind"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS export_jobs (
            id BIGSERIAL PRIMARY KEY,
            job_id VARCHAR(32) NOT NULL UNIQUE,
            source VARCHAR(32) NOT NULL,
            source_label VARCHAR(64) NOT NULL,
            source_path VARCHAR(255),
            params_json TEXT,
            params_summary TEXT,
            fields_json TEXT,
            status VARCHAR(16) NOT NULL DEFAULT 'pending',
            progress INTEGER NOT NULL DEFAULT 0,
            stage VARCHAR(64),
            total_rows INTEGER,
            file_name VARCHAR(160),
            file_path VARCHAR(255),
            file_size BIGINT,
            error_message TEXT,
            created_at TIMESTAMP NOT NULL DEFAULT now(),
            started_at TIMESTAMP,
            finished_at TIMESTAMP
        )
        """
    )
    op.execute("CREATE INDEX IF NOT EXISTS ix_export_jobs_job_id ON export_jobs (job_id)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_export_jobs_created_at ON export_jobs (created_at)")


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_export_jobs_created_at")
    op.execute("DROP INDEX IF EXISTS ix_export_jobs_job_id")
    op.execute("DROP TABLE IF EXISTS export_jobs")
