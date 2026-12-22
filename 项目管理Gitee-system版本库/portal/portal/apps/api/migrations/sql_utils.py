from __future__ import annotations

import re
from pathlib import Path

from alembic import op

SQL_DIR = Path(__file__).resolve().parents[1] / "app" / "iam" / "sql"


def run_sql_file(name: str) -> None:
    path = SQL_DIR / name
    source = path.read_text(encoding="utf-8")
    source = re.sub(r"(?m)^\s*\\.*$", "", source)
    source = re.sub(r"(?im)^\s*BEGIN\s*;\s*$", "", source)
    source = re.sub(r"(?im)^\s*COMMIT\s*;\s*$", "", source)
    if source.strip():
        connection = op.get_bind()
        # psycopg2's execute() must receive SQL without SQLAlchemy params when
        # the script contains PostgreSQL format() templates (`%I`, `%L`).
        raw = connection.connection
        with raw.cursor() as cursor:
            cursor.execute(source)

