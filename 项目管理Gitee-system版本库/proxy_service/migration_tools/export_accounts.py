# -*- coding: utf-8 -*-
"""Export Lingxing account snapshots without proxy-user records.

The export is intentionally based on the global account index. Historical and
test-user snapshots may contain unrelated accounts, so they are not exported
unless the same username is present in the global account index.
"""
import argparse
import json
import os
from datetime import datetime

from redis import Redis


def _json_value(client, key):
    raw = client.get(key)
    if not raw:
        return {}
    try:
        value = json.loads(raw)
    except (TypeError, json.JSONDecodeError):
        return {}
    return value if isinstance(value, dict) else {}


def _sort_time(account):
    return str(account.get("bound_at") or account.get("updated_at") or "")


def export_accounts(client):
    global_index = [str(x) for x in client.lrange("lx:gacct_index", 0, -1)]
    global_index = list(dict.fromkeys(x for x in global_index if x))

    snapshots = {}
    for key in client.scan_iter(match="lx:acct:*", count=500):
        account = _json_value(client, key)
        username = str(account.get("username") or "").strip()
        if not username or not account.get("token"):
            continue
        previous = snapshots.get(username)
        if previous is None or _sort_time(account) >= _sort_time(previous):
            snapshots[username] = account

    if not global_index:
        raise RuntimeError("lx:gacct_index is empty; no global Lingxing accounts found")

    accounts = []
    for username in global_index:
        global_account = _json_value(client, f"lx:gacct:{username}")
        snapshot = dict(snapshots.get(username) or {})
        mfa_raw = client.get(f"lx:mfa:{username}")
        mfa = {}
        if mfa_raw:
            try:
                mfa = json.loads(mfa_raw)
            except (TypeError, json.JSONDecodeError):
                mfa = {"secret": str(mfa_raw).strip(), "algorithm": "SHA1"}

        if not snapshot:
            snapshot = {
                "username": username,
                "company_id": global_account.get("company_id", ""),
                "uid": global_account.get("uid", ""),
                "zid": global_account.get("zid", "1"),
                "token": global_account.get("token", ""),
                "bound_at": global_account.get("updated_at", ""),
                "_pw": "",
            }
        else:
            for field in ("company_id", "uid", "zid", "token"):
                if not snapshot.get(field) and global_account.get(field):
                    snapshot[field] = global_account[field]

        # The original proxy user_id is deliberately not exported.
        snapshot.pop("user_id", None)
        snapshot["username"] = username
        snapshot["acct_key"] = username
        if mfa.get("secret"):
            snapshot["mfa"] = {
                "secret": mfa.get("secret", ""),
                "algorithm": str(mfa.get("algorithm") or "SHA1").upper(),
            }
        accounts.append(snapshot)

    accounts.sort(key=_sort_time, reverse=True)
    current = accounts[0]["username"] if accounts else ""
    return {
        "schema": "lingxing-account-migration-v1",
        "exported_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "account_count": len(accounts),
        "current_username": current,
        "accounts": accounts,
    }


def main():
    parser = argparse.ArgumentParser(description="Export Lingxing accounts from Redis")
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

    bundle = export_accounts(client)
    output = os.path.abspath(args.output)
    os.makedirs(os.path.dirname(output), exist_ok=True)
    with open(output, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(bundle, handle, ensure_ascii=False, indent=2)
        handle.write("\n")

    with_password = sum(bool(a.get("_pw")) for a in bundle["accounts"])
    print(f"Export complete: {bundle['account_count']} accounts")
    print(f"Accounts with saved credentials: {with_password}")
    print(f"Accounts with TOTP secret: {sum(bool(a.get('mfa')) for a in bundle['accounts'])}")
    print(f"Output: {output}")
    print("WARNING: this file contains access tokens and obfuscated passwords.")


if __name__ == "__main__":
    main()
