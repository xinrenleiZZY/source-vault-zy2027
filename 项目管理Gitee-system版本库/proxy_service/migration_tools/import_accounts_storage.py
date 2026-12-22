# -*- coding: utf-8 -*-
"""Import Lingxing accounts through the storage layer (Redis or SQLite fallback)."""
import argparse
import base64
import json
import os
import sys
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from modules import config, storage  # noqa: E402


def _b64(text):
    return base64.b64encode(str(text).encode("utf-8")).decode("ascii")


def main():
    parser = argparse.ArgumentParser(
        description="Import Lingxing accounts through Redis or the persistent fallback"
    )
    parser.add_argument("--target-user", default="auto_replenish")
    parser.add_argument("--file", required=True)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--backup", help="Optional backup output path")
    parser.add_argument("--current-username", default="")
    args = parser.parse_args()

    with open(args.file, "r", encoding="utf-8") as handle:
        bundle = json.load(handle)
    if bundle.get("schema") != "lingxing-account-migration-v1":
        raise SystemExit("Unsupported account migration file")

    accounts, seen = [], set()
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

    user_id = args.target_user.strip()
    user_key = f"lx:user:{user_id}"
    user_data = storage.get_json(user_key)
    if not user_data:
        raise SystemExit(
            f"Target proxy user does not exist: {user_id}. Start proxy_service once first."
        )

    current_username = (
        args.current_username.strip()
        or bundle.get("current_username")
        or accounts[0]["username"]
    )
    if current_username not in seen:
        current_username = accounts[0]["username"]

    existing_index = storage.get_list(f"lx:acct_index:{user_id}")
    existing_set = set(existing_index)
    print(f"Storage backend: {storage.storage_status()['backend']}")
    print(f"Target proxy user: {user_id}")
    print(f"Accounts: {len(accounts)}")
    print(f"Existing target accounts: {len(existing_index)}")
    print(f"Accounts that will be updated: {len(existing_set.intersection(seen))}")
    print(f"Current account after import: {current_username}")

    if not args.apply:
        print("Dry run complete. Re-run with --apply to write changes.")
        return

    backup = {
        "schema": "lingxing-storage-import-backup-v1",
        "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "target_user": user_id,
        "target_index": existing_index,
        "target_current": storage.get_key(f"lx:acct_current:{user_id}") or "",
        "target_accounts": {
            username: storage.get_json(f"lx:acct:{user_id}:{username}") or {}
            for username in existing_index
        },
        "global_accounts": {
            account["username"]: storage.get_json(
                f"lx:gacct:{account['username']}"
            ) or {}
            for account in accounts
        },
    }
    backup_path = args.backup or str(
        Path(args.file).with_name(
            f"account-storage-import-backup-{datetime.now():%Y%m%d-%H%M%S}.json"
        )
    )
    with open(backup_path, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(backup, handle, ensure_ascii=False, indent=2)
        handle.write("\n")

    merged_index = list(existing_index)
    current_account = None
    global_index = storage.get_list("lx:gacct_index")
    for account in accounts:
        username = account["username"]
        account["user_id"] = user_id
        account["acct_key"] = username
        storage.set_json(f"lx:acct:{user_id}:{username}", account)
        if username not in merged_index:
            merged_index.append(username)

        mfa = account.get("mfa") or {}
        if mfa.get("secret"):
            storage.set_json(f"lx:mfa:{username}", {
                "secret": str(mfa.get("secret", "")).strip().upper(),
                "algorithm": str(mfa.get("algorithm") or "SHA1").strip().upper(),
            })

        global_account = {
            "username": username,
            "token": account.get("token", ""),
            "company_id": account.get("company_id", ""),
            "uid": account.get("uid", ""),
            "zid": account.get("zid", "1") or "1",
            "updated_at": account.get("bound_at")
            or datetime.now().isoformat(timespec="seconds"),
        }
        storage.set_json(f"lx:gacct:{username}", global_account)
        if username not in global_index:
            global_index.append(username)
        if username == current_username:
            current_account = account

    storage.set_list(f"lx:acct_index:{user_id}", merged_index)
    storage.set_list("lx:gacct_index", global_index)
    storage.set_key(f"lx:acct_current:{user_id}", current_username)

    current_account = current_account or accounts[0]
    user_data.update({
        "company_id": current_account.get("company_id", ""),
        "uid": current_account.get("uid", ""),
        "zid": current_account.get("zid", "1") or "1",
    })
    storage.set_json(user_key, user_data)

    token = current_account.get("token", "")
    if token:
        storage.set_key(
            f"lx:lingxing_token:{user_id}",
            token,
            ttl=config.TOKEN_EXPIRE_TIME,
        )
    if current_account.get("_pw"):
        storage.set_json(f"lx:cred:{user_id}", {
            "username": _b64(current_account["username"]),
            "password": current_account["_pw"],
        })

    print(f"Import complete: {len(accounts)} accounts")
    print(f"Backup: {os.path.abspath(backup_path)}")
    print("Restart proxy_service, then verify all Lingxing accounts.")


if __name__ == "__main__":
    main()
