from __future__ import annotations

from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy.engine import Connection

from . import models  # noqa: F401


PROJECT_ROOT = Path(__file__).resolve().parents[2]


def alembic_config(connection: Connection | None = None) -> Config:
    config = Config(str(PROJECT_ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(PROJECT_ROOT / "alembic"))
    if connection is not None:
        config.attributes["connection"] = connection
    return config


def upgrade_database(connection: Connection) -> None:
    command.upgrade(alembic_config(connection), "head")


def stamp_database(connection: Connection, revision: str = "head") -> None:
    command.stamp(alembic_config(connection), revision)
