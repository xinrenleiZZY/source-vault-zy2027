"""运行配置密钥的本地加密存储。

机器人 App Secret / Webhook URL 只写不读。落库前使用 Fernet 加密；
主密钥默认放在数据库同目录的 `.config.key`，自动生成且权限尽量设为 0600。
"""

from __future__ import annotations

import base64
import os
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken

from app.config import settings


class SecretStoreError(RuntimeError):
    """密钥文件或密文不可用时抛出。"""


def _key_path() -> Path:
    if settings.config_key_path:
        path = Path(settings.config_key_path).expanduser()
        return path if path.is_absolute() else settings.base_dir / path
    return Path(settings.db_path).expanduser().resolve().parent / ".config.key"


def _load_or_create_key() -> bytes:
    path = _key_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        key = base64.urlsafe_b64encode(os.urandom(32))
        try:
            fd = os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError:
            pass
        else:
            with os.fdopen(fd, "wb") as handle:
                handle.write(key)
    try:
        key = path.read_bytes().strip()
    except OSError as exc:
        raise SecretStoreError(f"读取配置密钥文件失败: {path}") from exc
    try:
        Fernet(key)
    except (ValueError, TypeError) as exc:
        raise SecretStoreError(f"配置密钥文件格式无效: {path}") from exc
    return key


def encrypt_secret(value: str) -> str:
    text = str(value or "").strip()
    if not text:
        return ""
    return Fernet(_load_or_create_key()).encrypt(text.encode("utf-8")).decode("ascii")


def decrypt_secret(value: str) -> str:
    token = str(value or "").strip()
    if not token:
        return ""
    try:
        return Fernet(_load_or_create_key()).decrypt(token.encode("ascii")).decode("utf-8")
    except (InvalidToken, ValueError, UnicodeError) as exc:
        raise SecretStoreError("无法解密已保存的机器人配置，请检查 .config.key 是否匹配") from exc


__all__ = ["SecretStoreError", "decrypt_secret", "encrypt_secret"]
