# -*- coding: utf-8 -*-
"""Import Lingxing accounts from an export into one proxy user.

This does not import old proxy-user password hashes, logs, quotas, or data rows.
"""
import argparse
import base64
import json
import os
import sys
from datetime import datetime
from pathlib import Path

from redis import Redis

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from modules import config  # noqa: E402


def _b64(text):
    return base64.b64encode(str(text).encode("utf-8")).decode("ascii")


def _read_json(client, key):
    raw = client.get(key)
    if not raw:
        return {}
    try:
        value = json.loads(raw)
    except (TypeError, json.JSONDecodeError):
        return {}
    return value if isinstance(value, dict) else {}


def _backup_target(client, user_id, usernames):
    index_key = f"lx:acct_index:{user_id}"
    backup = {
        "schema": "lingxing-account-import-backup-v1",
        "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "target_user": user_id,
        "target_index": [str(x) for x in client.lrange(index_key, 0, -1)],
        "target_current": client.get(f"lx:acct_current:{user_id}"),
        "target_accounts": {},
        "global_accounts": {},
    }
    for acct_key in backup["target_index"]:
        backup["target_accounts"][acct_key] = _read_json(
            client, f"lx:acct:{user_id}:{acct_key}"
        )
    for username in usernames:
        backup["global_accounts"][username] = _read_json(
            client, f"lx:gacct:{username}"
        )
    return backup


def main():
    parser = argparse.ArgumentParser(description="Import Lingxing accounts into one proxy user")
    parser.add_argument("--target-user", required=True)
    parser.add_argument("--file", required=True)
    parser.add_argument("--apply", action="store_true", help="Write changes. Default is dry-run.")
    parser.add_argument("--backup", help="Optional backup output path")
    parser.add_argument("--current-username", default="")
    args = parser.parse_args()

    target_user = args.target_user.strip()
    if not target_user:
        raise SystemExit("target user is empty")

    with open(args.file, "r", encoding="utf-8") as handle:
        bundle = json.load(handle)
    if bundle.get("schema") != "lingxing-account-migration-v1":
        raise SystemExit("Unsupported account migration file")

    accounts = []
    seen = set()
    for raw in bundle.get("accounts") or []:
        if not isinstance(raw, dict):
            continue
        username = str(raw.get("username") or "").strip()
        if not username or username in seen:
            continue
        seen.add(username)
        accounts.append(dict(raw))
    if not accounts:
        raise SystemExit("No accounts found in migration file")

    client = Redis(
        host=config.REDIS_HOST,
        port=config.REDIS_PORT,
        db=config.REDIS_DB,
        password=config.REDIS_PASSWORD or None,
        decode_responses=True,
        socket_connect_timeout=5,
        socket_timeout=15,
    )
    client.ping()

    user_key = f"lx:user:{target_user}"
    target_user_data = _read_json(client, user_key)
    if not target_user_data:
        raise SystemExit(f"Target proxy user does not exist: {target_user}")

    usernames = [a["username"] for a in accounts]
    current_username = (
        args.current_username.strip()
        or bundle.get("current_username")
        or usernames[0]
    )
    if current_username not in usernames:
        current_username = usernames[0]

    print(f"Target proxy user: {target_user}")
    print(f"Accounts to import: {len(accounts)}")
    print(f"Accounts with saved credentials: {sum(bool(a.get('_pw')) for a in accounts)}")
    print(f"Current account after import: {current_username}")

    existing_index = [str(x) for x in client.lrange(f"lx:acct_index:{target_user}", 0, -1)]
    existing = set(existing_index)
    overlap = sorted(existing.intersection(usernames))
    print(f"Existing target accounts: {len(existing_index)}")
    print(f"Accounts that will be updated: {len(overlap)}")

    if not args.apply:
        print("Dry run complete. Re-run with --apply to write changes.")
        return

    backup = _backup_target(client, target_user, usernames)
    backup_path = args.backup or str(
        Path(args.file).with_name(
            f"account-import-backup-{datetime.now().strftime('%Y%m%d-%H%M%S')}.json"
        )
    )
    with open(backup_path, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(backup, handle, ensure_ascii=False, indent=2)
        handle.write("\n")

    merged_index = list(existing_index)
    current_account = None
    for account in accounts:
        username = account["username"]
        account["user_id"] = target_user
        account["acct_key"] = username
        client.set(f"lx:acct:{target_user}:{username}",
                   json.dumps(account, ensure_ascii=False))
        if username not in merged_index:
            merged_index.append(username)

        mfa = account.get("mfa") or {}
        if mfa.get("secret"):
            client.set(
                f"lx:mfa:{username}",
                json.dumps({
                    "secret": str(mfa.get("secret", "")).strip().upper(),
                    "algorithm": str(mfa.get("algorithm") or "SHA1").strip().upper(),
                }, ensure_ascii=False),
            )

        global_account = {
            "username": username,
            "token": account.get("token", ""),
            "company_id": account.get("company_id", ""),
            "uid": account.get("uid", ""),
            "zid": account.get("zid", "1") or "1",
            "updated_at": account.get("bound_at") or datetime.now().isoformat(timespec="seconds"),
        }
        client.set(f"lx:gacct:{username}",
                   json.dumps(global_account, ensure_ascii=False))
        global_index = [str(x) for x in client.lrange("lx:gacct_index", 0, -1)]
        if username not in global_index:
            global_index.append(username)
            client.delete("lx:gacct_index")
            if global_index:
                client.rpush("lx:gacct_index", *global_index)

        if username == current_username:
            current_account = account

    client.delete(f"lx:acct_index:{target_user}")
    if merged_index:
        client.rpush(f"lx:acct_index:{target_user}", *merged_index)
    client.set(f"lx:acct_current:{target_user}", current_username)

    current_account = current_account or accounts[0]
    target_user_data["company_id"] = current_account.get("company_id", "")
    target_user_data["uid"] = current_account.get("uid", "")
    target_user_data["zid"] = current_account.get("zid", "1") or "1"
    client.set(user_key, json.dumps(target_user_data, ensure_ascii=False))

    token = current_account.get("token", "")
    if token:
        client.set(f"lx:lingxing_token:{target_user}",
                   token, ex=config.TOKEN_EXPIRE_TIME)
    password_obfuscated = current_account.get("_pw", "")
    if password_obfuscated:
        credentials = {
            "username": _b64(current_account["username"]),
            "password": password_obfuscated,
        }
        client.set(f"lx:cred:{target_user}",
                   json.dumps(credentials, ensure_ascii=False))

    print(f"Import complete: {len(accounts)} accounts")
    print(f"Target backup: {os.path.abspath(backup_path)}")
    print("Restart proxy_service once, then check the Lingxing account page.")


if __name__ == "__main__":
    main()
