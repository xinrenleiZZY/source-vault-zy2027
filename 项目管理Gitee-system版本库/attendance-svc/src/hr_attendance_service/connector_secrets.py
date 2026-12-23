from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path


def _store_path() -> Path:
    configured = os.getenv("ATTENDANCE_CONNECTOR_SECRET_STORE")
    if configured:
        return Path(configured)
    if os.name == "nt":
        return Path(tempfile.gettempdir()) / "hr_attendance_connector_secrets.json"
    return Path("/app/data/connector-secrets.json")


def load_connector_secrets() -> None:
    path = _store_path()
    if not path.exists():
        return
    try:
        values = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    if not isinstance(values, dict):
        return
    for key, value in values.items():
        if isinstance(key, str) and isinstance(value, str) and value:
            os.environ[key] = value


def inject_connector_secret(secret_env: str, secret: str) -> None:
    key = secret_env.strip()
    value = secret.strip()
    if not key or not value:
        raise ValueError("secret environment key and secret value are required")
    os.environ[key] = value

    path = _store_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        stored = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        stored = {}
    if not isinstance(stored, dict):
        stored = {}
    stored[key] = value

    temporary = path.with_suffix(f"{path.suffix}.tmp")
    temporary.write_text(
        json.dumps(stored, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    try:
        temporary.chmod(0o600)
    except OSError:
        pass
    os.replace(temporary, path)
