# -*- coding: utf-8 -*-
"""Import Lingxing TOTP configurations into Redis."""
import argparse
import json
import sys
from pathlib import Path

from redis import Redis

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from modules import config  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description="Import Lingxing MFA secrets")
    parser.add_argument("--file", required=True)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    with open(args.file, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    if data.get("schema") != "lingxing-mfa-migration-v1":
        raise SystemExit("Unsupported MFA migration file")
    accounts = data.get("accounts") or {}
    client = Redis(
        host=config.REDIS_HOST, port=config.REDIS_PORT, db=config.REDIS_DB,
        password=config.REDIS_PASSWORD or None, decode_responses=True,
        socket_connect_timeout=5, socket_timeout=10,
    )
    client.ping()
    existing = sum(bool(client.get(f"lx:mfa:{username}")) for username in accounts)
    print(f"TOTP configs to import: {len(accounts)}")
    print(f"Existing configs that will be updated: {existing}")
    if not args.apply:
        print("Dry run complete. Re-run with --apply to write changes.")
        return
    for username, mfa in accounts.items():
        payload = {
            "secret": str(mfa.get("secret", "")).strip().upper(),
            "algorithm": str(mfa.get("algorithm") or "SHA1").strip().upper(),
        }
        client.set(f"lx:mfa:{username}", json.dumps(payload, ensure_ascii=False))
    print(f"Imported TOTP configs: {len(accounts)}")


if __name__ == "__main__":
    main()
