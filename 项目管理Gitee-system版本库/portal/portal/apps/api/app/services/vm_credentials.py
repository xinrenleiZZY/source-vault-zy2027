"""VM credentials: legacy Fernet read compatibility and AES-256-GCM writes."""
from __future__ import annotations

import base64
import hashlib
import os

from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

LEGACY_PREFIX = "fernet:v1:"
AES_PREFIX = "aesgcm:v1:"
AAD = b"vms.password"


def _fernet() -> Fernet:
    key = os.getenv("VM_PASSWORD_ENCRYPTION_KEY", "").strip()
    if not key:
        raise RuntimeError("未配置 VM_PASSWORD_ENCRYPTION_KEY")
    try:
        return Fernet(key.encode("ascii"))
    except Exception as exc:
        raise RuntimeError("VM_PASSWORD_ENCRYPTION_KEY 格式无效") from exc


def _aes_key() -> bytes:
    configured = os.getenv("VM_AES_GCM_KEY", "").strip()
    if configured:
        try:
            raw = base64.urlsafe_b64decode(configured + "=" * (-len(configured) % 4))
        except Exception as exc:
            raise RuntimeError("VM_AES_GCM_KEY 格式无效") from exc
        if len(raw) != 32:
            raise RuntimeError("VM_AES_GCM_KEY 必须为 32 字节的 urlsafe base64")
        return raw
    legacy = os.getenv("VM_PASSWORD_ENCRYPTION_KEY", "").strip()
    if not legacy:
        raise RuntimeError("未配置 VM_PASSWORD_ENCRYPTION_KEY 或 VM_AES_GCM_KEY")
    try:
        material = base64.urlsafe_b64decode(legacy + "=" * (-len(legacy) % 4))
    except Exception as exc:
        raise RuntimeError("VM_PASSWORD_ENCRYPTION_KEY 格式无效") from exc
    return hashlib.sha256(material).digest()


def is_fernet(value: str | None) -> bool:
    return bool(value and value.startswith(LEGACY_PREFIX))


def is_aesgcm(value: str | None) -> bool:
    return bool(value and value.startswith(AES_PREFIX))


def is_encrypted(value: str | None) -> bool:
    return is_fernet(value) or is_aesgcm(value)


def encrypt_password(password: str, key_version: str | None = None) -> str:
    if not password:
        return password
    version = key_version or os.getenv("VM_CREDENTIAL_KEY_VERSION", "v1")
    nonce = os.urandom(12)
    ciphertext = AESGCM(_aes_key()).encrypt(nonce, password.encode("utf-8"), AAD)
    payload = base64.urlsafe_b64encode(nonce + ciphertext).rstrip(b"=").decode("ascii")
    return f"{AES_PREFIX}{version}:{payload}"


def encrypt_fernet(password: str) -> str:
    if not password:
        return password
    token = _fernet().encrypt(password.encode("utf-8")).decode("ascii")
    return f"{LEGACY_PREFIX}{token}"


def decrypt_password(value: str | None) -> str:
    if not value:
        return ""
    if is_fernet(value):
        try:
            return _fernet().decrypt(value[len(LEGACY_PREFIX) :].encode("ascii")).decode("utf-8")
        except (InvalidToken, ValueError) as exc:
            raise RuntimeError("虚拟机 Fernet 密码解密失败") from exc
    if is_aesgcm(value):
        try:
            _, _, version, encoded = value.split(":", 3)
            del version
            raw = base64.urlsafe_b64decode(encoded + "=" * (-len(encoded) % 4))
            return AESGCM(_aes_key()).decrypt(raw[:12], raw[12:], AAD).decode("utf-8")
        except Exception as exc:
            raise RuntimeError("虚拟机 AES-GCM 密码解密失败") from exc
    # The migration window permits legacy plaintext reads, but new writes never
    # produce this form.
    return value
