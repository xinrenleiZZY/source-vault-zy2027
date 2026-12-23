# -*- coding: utf-8 -*-
"""Recover expired Lingxing account login states using saved credentials + MFA."""
import argparse
import json
import logging
import os
import subprocess
import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from modules import browser_auth, login_watchdog, token_manager  # noqa: E402


def _probe(username):
    acct = token_manager.get_global_account(username)
    if not acct or not acct.get("token"):
        return {"status": "no_token", "message": "账号尚未登录"}
    return login_watchdog._probe_account(username, acct)


def recover_one(username):
    """Recover one account inside this process and return a secret-free summary."""
    username = (username or "").strip()
    if not username:
        return {"username": "", "status": "failed", "message": "username 为空"}

    before = _probe(username)
    if before.get("status") == "ok":
        return {
            "username": username,
            "status": "ok",
            "action": "skipped",
            "message": "登录态有效",
        }

    cred = token_manager.find_credentials_for_account(username)
    if not cred or not cred.get("password"):
        return {
            "username": username,
            "status": "failed",
            "action": "credential_lookup",
            "message": "未找到可用密码凭据",
        }

    mfa = browser_auth.get_mfa_status(username)
    state = browser_auth.auto_login(
        cred["user_id"], username, cred["password"]
    )

    try:
        from modules import account_browser
        account_browser.release_browser(f"lx_account:{username}")
    except Exception:
        pass

    if isinstance(state, dict) and state.get("token"):
        after = login_watchdog.check_one(username, with_recovery=False)
        return {
            "username": username,
            "status": "recovered",
            "action": "password_totp_login" if mfa.get("configured") else "password_login",
            "probe_status": after.get("status", ""),
            "message": "已用保存密码自动重登",
        }
    if isinstance(state, dict) and state.get("two_factor_required"):
        return {
            "username": username,
            "status": "needs_2fa",
            "action": "password_login",
            "message": "重登触发人工二次验证",
        }
    return {
        "username": username,
        "status": "failed",
        "action": "password_login",
        "message": "自动登录未返回有效 token",
    }


def list_accounts(only=None):
    usernames = [
        a.get("username", "")
        for a in token_manager.list_all_accounts()
        if a.get("username")
    ]
    if only:
        wanted = {x.strip() for x in only if x and x.strip()}
        usernames = [u for u in usernames if u in wanted]
    return sorted(dict.fromkeys(usernames))


def main():
    parser = argparse.ArgumentParser(
        description="Recover expired Lingxing account login states."
    )
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--username", action="append", default=[])
    parser.add_argument("--one", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--timeout", type=int, default=240)
    parser.add_argument("--output", default="")
    args = parser.parse_args()

    # Never print tokens; browser_auth INFO logs can include token prefixes.
    logging.getLogger().setLevel(logging.WARNING)

    if args.one:
        if not args.username:
            raise SystemExit("--one 需要 --username")
        result = recover_one(args.username[0])
        print(json.dumps(result, ensure_ascii=False))
        return 0 if result.get("status") in ("ok", "recovered") else 2

    usernames = list_accounts(args.username)
    report = {
        "apply": bool(args.apply),
        "accounts": [],
    }
    if not args.apply:
        for username in usernames:
            probe = _probe(username)
            cred = token_manager.find_credentials_for_account(username)
            report["accounts"].append({
                "username": username,
                "probe_status": probe.get("status", ""),
                "credential_found": bool(cred and cred.get("password")),
                "mfa_configured": bool(
                    browser_auth.get_mfa_status(username).get("configured")
                ),
            })
    else:
        for username in usernames:
            started = time.time()
            try:
                proc = subprocess.run(
                    [
                        sys.executable,
                        str(Path(__file__).resolve()),
                        "--one",
                        "--username",
                        username,
                    ],
                    capture_output=True,
                    text=True,
                    timeout=max(30, int(args.timeout)),
                )
                lines = [line for line in proc.stdout.splitlines() if line.strip()]
                result = json.loads(lines[-1]) if lines else {
                    "username": username,
                    "status": "failed",
                    "message": f"子进程无输出(exit={proc.returncode})",
                }
                if proc.returncode not in (0, 2) and result.get("status") not in ("ok", "recovered"):
                    result["stderr_tail"] = proc.stderr[-300:]
            except subprocess.TimeoutExpired:
                result = {
                    "username": username,
                    "status": "timeout",
                    "message": f"该账号恢复超过 {args.timeout}s，已终止子进程",
                }
            except Exception as exc:
                result = {
                    "username": username,
                    "status": "failed",
                    "message": str(exc)[:300],
                }
            result["duration_s"] = round(time.time() - started, 1)
            report["accounts"].append(result)
            print(json.dumps(result, ensure_ascii=False), flush=True)
            time.sleep(1)

    summary = {
        "total": len(report["accounts"]),
        "ok": sum(1 for x in report["accounts"] if x.get("status") == "ok"),
        "recovered": sum(1 for x in report["accounts"] if x.get("status") == "recovered"),
        "needs_2fa": sum(1 for x in report["accounts"] if x.get("status") == "needs_2fa"),
        "failed": sum(1 for x in report["accounts"] if x.get("status") in ("failed", "timeout")),
    }
    report["summary"] = summary
    if args.output:
        output = os.path.abspath(args.output)
        os.makedirs(os.path.dirname(output), exist_ok=True)
        with open(output, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(report, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
    print(json.dumps({"summary": summary, "output": args.output}, ensure_ascii=False))
    return 0 if summary["failed"] == 0 and summary["needs_2fa"] == 0 else 2


if __name__ == "__main__":
    raise SystemExit(main())
