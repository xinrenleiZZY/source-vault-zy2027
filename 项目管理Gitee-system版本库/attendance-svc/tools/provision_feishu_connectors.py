from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from urllib.parse import quote_plus

from sqlalchemy import select

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from feishu_api.app_registry import load_app_registry
from hr_attendance_service.db import Database
from hr_attendance_service.migrations import upgrade_database
from hr_attendance_service.models import AttendanceCompany, FeishuConnector


def load_env() -> dict[str, str]:
    values: dict[str, str] = dict(os.environ)
    env_file = ROOT / "deploy/.env"
    if not env_file.exists():
        return values
    for line in env_file.read_text(encoding="utf-8-sig").splitlines():
        if "=" not in line or line.lstrip().startswith("#"):
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip()
    return values


def database_url(env: dict[str, str]) -> str:
    configured = env.get("DATABASE_URL", "").strip()
    if configured:
        return configured
    host = env.get("ATTENDANCE_DB_HOST", "attendance-db")
    port = env.get("ATTENDANCE_DB_PORT", "5432")
    password = quote_plus(env.get("ATTENDANCE_DB_PASSWORD", ""))
    return (
        f"postgresql+psycopg://attendance:{password}@{host}:{port}/hr_attendance"
    )


def main() -> None:
    env = load_env()
    registry = load_app_registry(ROOT / "config/feishu_apps.json")
    config = json.loads(
        (ROOT / "config/feishu_connectors.json").read_text(encoding="utf-8")
    )
    database = Database(database_url(env))
    with database.engine.begin() as connection:
        upgrade_database(connection)
    created_companies = 0
    updated_companies = 0
    created_connectors = 0
    updated_connectors = 0
    with database.session_factory() as session:
        for item in config["connectors"]:
            app = registry.get(item["app_key"])
            company = session.get(AttendanceCompany, item["company_id"])
            if company is None:
                company = AttendanceCompany(
                    company_id=item["company_id"],
                    company_code=item["company_code"],
                    company_name=item["company_name"],
                    timezone="Asia/Shanghai",
                    status="ACTIVE",
                )
                session.add(company)
                created_companies += 1
            else:
                company.company_code = item["company_code"]
                company.company_name = item["company_name"]
                company.status = "ACTIVE"
                updated_companies += 1

            connector = session.get(FeishuConnector, item["connector_id"])
            if connector is None:
                session.add(
                    FeishuConnector(
                        connector_id=item["connector_id"],
                        company_id=item["company_id"],
                        connector_name=item["connector_name"],
                        app_id=app.app_id,
                        secret_env=app.secret_env,
                        capabilities=item["capabilities"],
                        status="ACTIVE",
                    )
                )
                created_connectors += 1
            else:
                connector.company_id = item["company_id"]
                connector.connector_name = item["connector_name"]
                connector.app_id = app.app_id
                connector.secret_env = app.secret_env
                connector.capabilities = item["capabilities"]
                connector.status = "ACTIVE"
                connector.last_error = None
                updated_connectors += 1
        session.commit()

        rows = session.scalars(
            select(FeishuConnector).order_by(FeishuConnector.company_id)
        ).all()
        missing_secrets = [
            row.secret_env
            for row in rows
            if not env.get(row.secret_env)
        ]
        print(
            json.dumps(
                {
                    "companies_created": created_companies,
                    "companies_updated": updated_companies,
                    "connectors_created": created_connectors,
                    "connectors_updated": updated_connectors,
                    "connectors": [
                        {
                            "company_id": row.company_id,
                            "connector_id": row.connector_id,
                            "connector_name": row.connector_name,
                            "app_id": row.app_id,
                            "secret_env": row.secret_env,
                            "status": row.status,
                            "last_sync_at": (
                                row.last_sync_at.isoformat()
                                if row.last_sync_at
                                else None
                            ),
                        }
                        for row in rows
                    ],
                    "missing_secret_envs": missing_secrets,
                    "feishu_called": False,
                },
                ensure_ascii=False,
                indent=2,
            )
        )


if __name__ == "__main__":
    main()
