# -*- coding: utf-8 -*-
"""Export Lingxing TOTP configurations from Redis."""
import argparse
import json
import os
from datetime import datetime

from redis import Redis


def main():
    parser = argparse.ArgumentParser(description="Export Lingxing MFA secrets")
    parser.add_argument("--host", default=os.getenv("SRC_REDIS_HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.getenv("SRC_REDIS_PORT", "6379")))
    parser.add_argument("--db", type=int, default=int(os.getenv("SRC_REDIS_DB", "0")))
    parser.add_argument("--password", default=os.getenv("SRC_REDIS_PASSWORD", ""))
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    client = Redis(
        host=args.host, port=args.port, db=args.db,
        password=args.password or None, decode_responses=True,
        socket_connect_timeout=5, socket_timeout=10,
    )
    client.ping()
    accounts = {}
    for key in client.scan_iter(match="lx:mfa:*", count=200):
        username = key.split("lx:mfa:", 1)[-1]
        raw = (client.get(key) or "").strip()
        if not raw:
            continue
        try:
            config = json.loads(raw)
        except json.JSONDecodeError:
            config = {"secret": raw, "algorithm": "SHA1"}
        if config.get("secret"):
            accounts[username] = {
                "secret": str(config["secret"]).strip().upper(),
                "algorithm": str(config.get("algorithm") or "SHA1").upper(),
            }
    output = os.path.abspath(args.output)
    os.makedirs(os.path.dirname(output), exist_ok=True)
    data = {
        "schema": "lingxing-mfa-migration-v1",
        "exported_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "accounts": accounts,
    }
    with open(output, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    print(f"Exported TOTP configs: {len(accounts)}")
    print(f"Output: {output}")
    print("WARNING: this file contains MFA secrets.")


if __name__ == "__main__":
    main()
