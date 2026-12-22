"""Password reset verification codes and delivery channels."""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import os
import secrets
import smtplib
import ssl
import time
from dataclasses import dataclass
from email.message import EmailMessage
from email.utils import formataddr
from typing import Literal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.iam.models import IAMUser
from app.models.feishu import FeishuBinding
from app.models.user import User
from app.services.feishu import send_text_to_open_id
from app.services.branding import BrandProfile, get_brand_profile_async

ResetChannel = Literal["email", "feishu"]

CODE_TTL_SECONDS = max(60, int(os.getenv("FORGOT_PASSWORD_CODE_TTL_SECONDS", "600")))
RESEND_COOLDOWN_SECONDS = max(
    30, int(os.getenv("FORGOT_PASSWORD_RESEND_SECONDS", "60"))
)
MAX_VERIFY_ATTEMPTS = 5

_local_codes: dict[str, dict] = {}
_local_cooldowns: dict[str, float] = {}
_local_lock = asyncio.Lock()


class ResetCodeError(Exception):
    def __init__(self, status_code: int, detail: str):
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


@dataclass
class ResetAccount:
    user: IAMUser
    legacy_user: User | None
    email: str | None
    feishu_open_id: str | None
    feishu_name: str | None

    def channels(self) -> list[dict[str, str]]:
        items: list[dict[str, str]] = []
        if self.email:
            items.append(
                {
                    "type": "email",
                    "label": "邮箱验证码",
                    "target": mask_email(self.email),
                }
            )
        if self.feishu_open_id:
            items.append(
                {
                    "type": "feishu",
                    "label": "飞书验证码",
                    "target": f"飞书 · {self.feishu_name or '已绑定账号'}",
                }
            )
        return items


def mask_email(value: str) -> str:
    email = value.strip()
    local, separator, domain = email.partition("@")
    if not separator:
        return "***"
    if len(local) <= 2:
        masked = f"{local[:1]}***"
    elif len(local) <= 4:
        masked = f"{local[:2]}***"
    else:
        masked = f"{local[:2]}***{local[-1]}"
    return f"{masked}@{domain}"


async def load_reset_account(
    db: AsyncSession, username: str
) -> ResetAccount | None:
    user = (
        await db.execute(
            select(IAMUser).where(
                IAMUser.username == username,
                IAMUser.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if user is None or user.status != "active":
        return None

    legacy = None
    if user.legacy_user_id:
        legacy = await db.get(User, int(user.legacy_user_id))
    if legacy is None:
        legacy = (
            await db.execute(select(User).where(User.username == username))
        ).scalar_one_or_none()

    binding = None
    if legacy is not None and legacy.enabled:
        binding = (
            await db.execute(
                select(FeishuBinding).where(FeishuBinding.user_id == legacy.id)
            )
        ).scalar_one_or_none()

    email = (user.email or (legacy.email if legacy else "") or "").strip() or None
    return ResetAccount(
        user=user,
        legacy_user=legacy,
        email=email,
        feishu_open_id=(binding.open_id if binding else None),
        feishu_name=(binding.feishu_name if binding else None),
    )


def _secret() -> str:
    value = (
        os.getenv("FORGOT_PASSWORD_SECRET", "").strip()
        or os.getenv("JWT_SECRET", "").strip()
        or os.getenv("IAM_INTERNAL_TOKEN", "").strip()
    )
    if not value:
        raise ResetCodeError(503, "验证码服务密钥未配置")
    return value


def _code_digest(username: str, channel: ResetChannel, code: str) -> str:
    payload = f"{username}:{channel}:{code}".encode("utf-8")
    return hmac.new(_secret().encode("utf-8"), payload, hashlib.sha256).hexdigest()


def _code_key(username: str, channel: ResetChannel) -> str:
    return f"portal:password-reset:code:{username}:{channel}"


def _cooldown_key(username: str, channel: ResetChannel) -> str:
    return f"portal:password-reset:cooldown:{username}:{channel}"


async def _redis():
    try:
        from redis.asyncio import from_url

        return from_url(
            os.getenv("REDIS_URL", "redis://redis:6379/0"),
            decode_responses=True,
        )
    except Exception:
        return None


async def issue_reset_code(username: str, channel: ResetChannel) -> str:
    """Reserve a resend slot, then create and store a six-digit code."""
    code = f"{secrets.randbelow(1_000_000):06d}"
    stored = {
        "digest": _code_digest(username, channel, code),
        "attempts": 0,
    }
    code_key = _code_key(username, channel)
    cooldown_key = _cooldown_key(username, channel)

    redis = await _redis()
    if redis is not None:
        try:
            async with redis:
                acquired = await redis.set(
                    cooldown_key,
                    "1",
                    ex=RESEND_COOLDOWN_SECONDS,
                    nx=True,
                )
                if not acquired:
                    retry_after = max(1, int(await redis.ttl(cooldown_key)))
                    raise ResetCodeError(
                        429, f"发送过于频繁，请 {retry_after} 秒后再试"
                    )
                await redis.set(
                    code_key,
                    json.dumps(stored, separators=(",", ":")),
                    ex=CODE_TTL_SECONDS,
                )
                return code
        except ResetCodeError:
            raise
        except Exception:
            pass

    async with _local_lock:
        now = time.time()
        retry_at = _local_cooldowns.get(cooldown_key, 0)
        if retry_at > now:
            retry_after = max(1, int(retry_at - now + 0.999))
            raise ResetCodeError(
                429, f"发送过于频繁，请 {retry_after} 秒后再试"
            )
        _local_cooldowns[cooldown_key] = now + RESEND_COOLDOWN_SECONDS
        _local_codes[code_key] = {
            **stored,
            "expires_at": now + CODE_TTL_SECONDS,
        }
    return code


async def discard_reset_code(username: str, channel: ResetChannel) -> None:
    code_key = _code_key(username, channel)
    cooldown_key = _cooldown_key(username, channel)
    redis = await _redis()
    if redis is not None:
        try:
            async with redis:
                await redis.delete(code_key, cooldown_key)
        except Exception:
            pass
    async with _local_lock:
        _local_codes.pop(code_key, None)
        _local_cooldowns.pop(cooldown_key, None)


async def verify_reset_code(
    username: str, channel: ResetChannel, code: str
) -> None:
    code_key = _code_key(username, channel)
    channel_keys = [
        _code_key(username, item) for item in ("email", "feishu")
    ]
    cooldown_keys = [
        _cooldown_key(username, item) for item in ("email", "feishu")
    ]
    redis = await _redis()
    stored: dict | None = None
    remaining_ttl = CODE_TTL_SECONDS

    if redis is not None:
        try:
            async with redis:
                raw = await redis.get(code_key)
                if raw:
                    stored = json.loads(raw)
                    remaining_ttl = max(1, int(await redis.ttl(code_key)))
                    digest = str(stored.get("digest") or "")
                    if hmac.compare_digest(
                        digest, _code_digest(username, channel, code)
                    ):
                        # A successful reset consumes every outstanding code for
                        # this account, so a second channel cannot reset it again.
                        await redis.delete(*channel_keys, *cooldown_keys)
                        return
                    attempts = int(stored.get("attempts") or 0) + 1
                    if attempts >= MAX_VERIFY_ATTEMPTS:
                        await redis.delete(code_key)
                        raise ResetCodeError(400, "验证码错误次数过多，请重新获取")
                    stored["attempts"] = attempts
                    await redis.set(
                        code_key,
                        json.dumps(stored, separators=(",", ":")),
                        ex=remaining_ttl,
                    )
                    raise ResetCodeError(400, "验证码错误或已过期")
        except ResetCodeError:
            raise
        except Exception:
            pass

    async with _local_lock:
        now = time.time()
        stored = _local_codes.get(code_key)
        if (
            not stored
            or float(stored.get("expires_at") or 0) <= now
        ):
            _local_codes.pop(code_key, None)
            raise ResetCodeError(400, "验证码错误或已过期")
        digest = str(stored.get("digest") or "")
        if hmac.compare_digest(digest, _code_digest(username, channel, code)):
            for item in channel_keys:
                _local_codes.pop(item, None)
            for item in cooldown_keys:
                _local_cooldowns.pop(item, None)
            return
        attempts = int(stored.get("attempts") or 0) + 1
        if attempts >= MAX_VERIFY_ATTEMPTS:
            _local_codes.pop(code_key, None)
            raise ResetCodeError(400, "验证码错误次数过多，请重新获取")
        stored["attempts"] = attempts
        raise ResetCodeError(400, "验证码错误或已过期")


def smtp_ready() -> bool:
    return bool(
        os.getenv("SMTP_HOST", "").strip()
        and os.getenv("SMTP_USERNAME", "").strip()
        and os.getenv("SMTP_PASSWORD", "").strip()
        and os.getenv("SMTP_FROM_EMAIL", "").strip()
    )


def _send_email_sync(to_email: str, code: str, brand: BrandProfile) -> None:
    if not smtp_ready():
        raise RuntimeError("邮件服务未配置")
    host = os.getenv("SMTP_HOST", "smtp.qq.com").strip()
    port = int(os.getenv("SMTP_PORT", "465"))
    username = os.getenv("SMTP_USERNAME", "").strip()
    password = os.getenv("SMTP_PASSWORD", "").strip()
    from_email = os.getenv("SMTP_FROM_EMAIL", username).strip()
    from_name = brand.messaging.email_sender_name
    use_ssl = os.getenv("SMTP_USE_SSL", "true").strip().lower() in {
        "1",
        "true",
        "yes",
        "on",
    }

    message = EmailMessage()
    message["Subject"] = f"{brand.messaging.email_subject_prefix}密码重置验证码"
    message["From"] = formataddr((from_name, from_email))
    message["To"] = to_email
    message.set_content(
        "\n".join(
            [
                "您好：",
                "",
                f"您的密码重置验证码是：{code}",
                f"验证码 {CODE_TTL_SECONDS // 60} 分钟内有效，仅可使用一次。",
                "如非本人操作，请忽略本邮件并联系管理员。",
                "",
                brand.portal.display_name,
            ]
        )
    )

    context = ssl.create_default_context()
    if use_ssl:
        with smtplib.SMTP_SSL(host, port, timeout=20, context=context) as client:
            client.login(username, password)
            client.send_message(message)
        return

    with smtplib.SMTP(host, port, timeout=20) as client:
        client.ehlo()
        client.starttls(context=context)
        client.ehlo()
        client.login(username, password)
        client.send_message(message)


async def send_email_code(to_email: str, code: str) -> None:
    brand = await get_brand_profile_async()
    await asyncio.to_thread(_send_email_sync, to_email, code, brand)


async def send_feishu_code(open_id: str, username: str, code: str) -> None:
    brand = await get_brand_profile_async()
    result = await send_text_to_open_id(
        open_id,
        "\n".join(
            [
                f"账号 {username} 正在重置{brand.portal.display_name}密码。",
                f"验证码：{code}",
                f"{CODE_TTL_SECONDS // 60} 分钟内有效，仅可使用一次。",
                "如非本人操作，请立即联系管理员。",
            ]
        ),
    )
    if not result.ok:
        raise RuntimeError(result.message or "飞书验证码发送失败")
