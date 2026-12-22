"""永久令牌、临时令牌和管理密码认证。"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

SHANGHAI = timezone(timedelta(hours=8))
TOKEN_TTLS = {
    "1h": 3600,
    "4h": 4 * 3600,
    "1d": 24 * 3600,
    "7d": 7 * 24 * 3600,
}
CHANGE_CONFIRM_SECONDS = 30 * 60


class TokenAuthError(RuntimeError):
    """令牌状态错误，可安全返回给调用方。"""


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def verify_password(password: str, encoded: str) -> bool:
    try:
        algorithm, iterations, salt_hex, digest_hex = encoded.split("$", 3)
        if algorithm != "pbkdf2_sha256":
            return False
        digest = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            bytes.fromhex(salt_hex),
            int(iterations),
        )
        return hmac.compare_digest(digest.hex(), digest_hex)
    except (ValueError, TypeError):
        return False


class TokenAuthStore:
    def __init__(
        self,
        path: str,
        initial_permanent_token: str,
        password_hash: str,
    ) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.initial_permanent_token = initial_permanent_token
        self.password_hash = password_hash
        self._lock = threading.RLock()
        self._bootstrap()

    def _load(self) -> dict:
        if not self.path.exists():
            return {
                "schema_version": "1.0",
                "permanent_token_hash": "",
                "temporary_tokens": [],
                "pending_change": None,
            }
        with self.path.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
        if not isinstance(data, dict):
            raise RuntimeError("令牌认证文件格式错误")
        data.setdefault("temporary_tokens", [])
        data.setdefault("pending_change", None)
        return data

    def _save(self, data: dict) -> None:
        temp = self.path.with_suffix(self.path.suffix + ".tmp")
        with temp.open("w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp, self.path)

    def _bootstrap(self) -> None:
        with self._lock:
            data = self._load()
            if data.get("permanent_token_hash"):
                return
            if not self.initial_permanent_token:
                raise RuntimeError("缺少 FEISHU_IDENTITY_API_TOKEN")
            data["permanent_token_hash"] = hash_token(
                self.initial_permanent_token
            )
            self._save(data)

    def _active_temporary(self, data: dict) -> list[dict]:
        now = time.time()
        active = [
            row
            for row in data.get("temporary_tokens") or []
            if float(row.get("expires_ts") or 0) > now
        ]
        if len(active) != len(data.get("temporary_tokens") or []):
            data["temporary_tokens"] = active
        return active

    def authenticate(self, token: str, require_permanent: bool = False) -> str | None:
        if not token:
            return None
        token_hash = hash_token(token)
        with self._lock:
            data = self._load()
            if hmac.compare_digest(
                token_hash,
                str(data.get("permanent_token_hash") or ""),
            ):
                return "permanent"
            if require_permanent:
                return None
            temporary = self._active_temporary(data)
            for row in temporary:
                if hmac.compare_digest(
                    token_hash,
                    str(row.get("token_hash") or ""),
                ):
                    return "temporary"
            return None

    def issue_temporary(self, permanent_token: str, ttl: str) -> dict:
        ttl = str(ttl or "").strip().lower()
        if ttl not in TOKEN_TTLS:
            raise ValueError("临时令牌时长只支持 1h、4h、1d、7d")
        if self.authenticate(permanent_token, require_permanent=True) != "permanent":
            raise PermissionError("必须使用有效的永久令牌")
        token = "fid_tmp_" + secrets.token_urlsafe(32)
        now = datetime.now(SHANGHAI)
        expires = now + timedelta(seconds=TOKEN_TTLS[ttl])
        with self._lock:
            data = self._load()
            temporary = self._active_temporary(data)
            temporary.append({
                "token_id": secrets.token_hex(8),
                "token_hash": hash_token(token),
                "ttl": ttl,
                "created_at": now.isoformat(timespec="seconds"),
                "expires_at": expires.isoformat(timespec="seconds"),
                "expires_ts": int(expires.timestamp()),
            })
            data["temporary_tokens"] = temporary
            self._save(data)
        return {
            "token": token,
            "token_type": "temporary",
            "ttl": ttl,
            "expires_at": expires.isoformat(timespec="seconds"),
        }

    def prepare_change(
        self,
        permanent_token: str,
        password: str,
        chat_id: str = "",
        user_id: str = "",
    ) -> dict:
        if self.authenticate(permanent_token, require_permanent=True) != "permanent":
            raise PermissionError("原永久令牌无效")
        if not self.password_hash or not verify_password(password, self.password_hash):
            raise PermissionError("管理密码错误")
        now = datetime.now(SHANGHAI)
        expires = now + timedelta(seconds=CHANGE_CONFIRM_SECONDS)
        pending = {
            "pending_id": secrets.token_hex(12),
            "created_at": now.isoformat(timespec="seconds"),
            "expires_at": expires.isoformat(timespec="seconds"),
            "expires_ts": int(expires.timestamp()),
            "chat_id": chat_id,
            "user_id": user_id,
            "permanent_token_hash": hash_token(permanent_token),
        }
        with self._lock:
            data = self._load()
            data["pending_change"] = pending
            self._save(data)
        return {
            "confirmation_required": True,
            "expires_at": expires.isoformat(timespec="seconds"),
            "timeout_seconds": CHANGE_CONFIRM_SECONDS,
        }

    def confirm_change(
        self,
        password: str,
        chat_id: str = "",
        user_id: str = "",
        permanent_token: str = "",
    ) -> dict:
        if not self.password_hash or not verify_password(password, self.password_hash):
            raise PermissionError("管理密码错误")
        with self._lock:
            data = self._load()
            pending = data.get("pending_change")
            if not isinstance(pending, dict):
                raise TokenAuthError("没有待确认的永久令牌更换申请")
            if float(pending.get("expires_ts") or 0) <= time.time():
                data["pending_change"] = None
                self._save(data)
                raise TokenAuthError("永久令牌更换确认已超过 30 分钟，已失效")
            if chat_id and pending.get("chat_id") != chat_id:
                raise PermissionError("确认会话与申请会话不一致")
            if user_id and pending.get("user_id") != user_id:
                raise PermissionError("确认人与申请人不是同一飞书用户")
            if permanent_token:
                if not hmac.compare_digest(
                    hash_token(permanent_token),
                    str(pending.get("permanent_token_hash") or ""),
                ):
                    raise PermissionError("原永久令牌与待确认申请不一致")

            new_token = "fid_perm_" + secrets.token_urlsafe(32)
            data["permanent_token_hash"] = hash_token(new_token)
            invalidated = len(self._active_temporary(data))
            data["temporary_tokens"] = []
            data["pending_change"] = None
            self._save(data)
        return {
            "token": new_token,
            "token_type": "permanent",
            "invalidated_temporary_tokens": invalidated,
            "changed_at": datetime.now(SHANGHAI).isoformat(timespec="seconds"),
        }
