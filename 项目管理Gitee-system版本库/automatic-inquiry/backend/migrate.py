"""Serialize Alembic upgrades across API replicas before starting Uvicorn.

Each migration also uses transactional advisory locks, but those locks are
acquired after Alembic has already inspected its version table. Two replicas
starting together can therefore both observe the old revision and one later
fails while updating ``alembic_version``. This wrapper holds a session-level
lock across the complete upgrade before Alembic inspects the database.
"""

from __future__ import annotations

import sys

import psycopg2
from alembic import command
from alembic.config import Config

from app import config

MIGRATION_LOCK_ID = 7620260001


def main() -> int:
    cfg = Config("alembic.ini")
    cfg.set_main_option("script_location", "migrations")

    lock_conn = None
    try:
        if config.DATABASE_URL:
            lock_conn = psycopg2.connect(
                config.DATABASE_URL,
                connect_timeout=10,
            )
            lock_conn.autocommit = True
            with lock_conn.cursor() as cursor:
                cursor.execute(
                    "SELECT pg_advisory_lock(%s)",
                    (MIGRATION_LOCK_ID,),
                )
        command.upgrade(cfg, "head")
        return 0
    finally:
        if lock_conn is not None:
            try:
                with lock_conn.cursor() as cursor:
                    cursor.execute(
                        "SELECT pg_advisory_unlock(%s)",
                        (MIGRATION_LOCK_ID,),
                    )
            finally:
                lock_conn.close()


if __name__ == "__main__":
    sys.exit(main())

