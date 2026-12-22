# -*- coding: utf-8 -*-
"""Export selected proxy-state keys from Redis into a portable JSON snapshot."""
import argparse
import json
import os
from datetime import datetime

from redis import Redis

PREFIXES = (
    "lx:user:",
    "lx:acct:",
    "lx:acct_index:",
    "lx:acct_current:",
    "lx:gacct:",
    "lx:gacct_index",
    "lx:mfa:",
    "lx:cred:",
    "lx:lingxing_token:",
    "lx:portal_link:",
)


def _matches(key):
    return any(key == prefix or key.startswith(prefix) for prefix in PREFIXES)


def main():
    parser = argparse.ArgumentParser(description="Export selected Redis state")
    parser.add_argument("--host", default=os.getenv("SRC_REDIS_HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.getenv("SRC_REDIS_PORT", "6379")))
    parser.add_argument("--db", type=int, default=int(os.getenv("SRC_REDIS_DB", "0")))
    parser.add_argument("--password", default=os.getenv("SRC_REDIS_PASSWORD", ""))
    parser.add_argument("--output", required=True)
    args = parser.parse_args()

    client = Redis(
        host=args.host,
        port=args.port,
        db=args.db,
        password=args.password or None,
        decode_responses=True,
        socket_connect_timeout=5,
        socket_timeout=15,
    )
    client.ping()

    records = []
    for key in sorted(client.scan_iter(match="lx:*", count=500)):
        if not _matches(str(key)):
            continue
        redis_type = client.type(key)
        ttl = client.ttl(key)
        if redis_type == "string":
            value = client.get(key)
        elif redis_type == "list":
            value = client.lrange(key, 0, -1)
        else:
            continue
        records.append({
            "key": key,
            "type": redis_type,
            "ttl": ttl if ttl and ttl > 0 else 0,
            "value": value,
        })

    output = os.path.abspath(args.output)
    os.makedirs(os.path.dirname(output), exist_ok=True)
    with open(output, "w", encoding="utf-8", newline="\n") as handle:
        json.dump({
            "schema": "lingxing-storage-snapshot-v1",
            "exported_at": datetime.now().astimezone().isoformat(timespec="seconds"),
            "key_count": len(records),
            "records": records,
        }, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    print(f"Exported {len(records)} selected Redis keys")
    print(f"Output: {output}")
    print("WARNING: this file contains credentials and access tokens.")


if __name__ == "__main__":
    main()
