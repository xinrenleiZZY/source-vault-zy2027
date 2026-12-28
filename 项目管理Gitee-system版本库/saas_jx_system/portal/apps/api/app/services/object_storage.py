"""Zenith OSS integration for replaceable portal branding and avatars."""
from __future__ import annotations

import base64
import hashlib
import hmac
import mimetypes
import os
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from urllib.parse import quote, urlsplit, urlunsplit

import httpx

from app.services.branding import get_brand_profile, get_brand_profile_async


class ObjectStorageError(RuntimeError):
    """Object storage is configured but the requested operation failed."""


@dataclass(frozen=True)
class ObjectStorageSettings:
    api_base_url: str
    public_base_url: str
    bucket: str
    access_key: str
    secret_key: str
    avatar_prefix: str
    app_icon_prefix: str
    agent_image_prefix: str
    branding_object: str

    @property
    def write_enabled(self) -> bool:
        return bool(self.access_key and self.secret_key)


def get_object_storage_settings(
    branding_object: str | None = None,
) -> ObjectStorageSettings:
    brand = get_brand_profile()
    api_base_url = (
        os.getenv("ZOSS_API_BASE_URL", "http://192.168.0.193:9600")
        .strip()
        .rstrip("/")
    )
    public_base_url = (
        os.getenv("ZOSS_PUBLIC_BASE_URL", api_base_url).strip().rstrip("/")
    )
    return ObjectStorageSettings(
        api_base_url=api_base_url,
        public_base_url=public_base_url,
        bucket=os.getenv("ZOSS_BUCKET", "resources").strip() or "resources",
        access_key=os.getenv("ZOSS_ACCESS_KEY", "").strip(),
        secret_key=os.getenv("ZOSS_SECRET_KEY", "").strip(),
        avatar_prefix=(
            os.getenv("ZOSS_AVATAR_PREFIX", "portal/avatars").strip().strip("/")
            or "portal/avatars"
        ),
        app_icon_prefix=(
            os.getenv(
                "ZOSS_APP_ICON_PREFIX",
                "portal/app-icons",
            ).strip().strip("/")
            or "portal/app-icons"
        ),
        agent_image_prefix=(
            os.getenv(
                "ZOSS_AGENT_IMAGE_PREFIX",
                "portal/agent-images",
            ).strip().strip("/")
            or "portal/agent-images"
        ),
        branding_object=(branding_object or brand.assets.logo_object).lstrip("/")
        or os.getenv(
            "ZOSS_BRANDING_OBJECT",
            "portal/branding/hzx-01.png",
        ).strip().lstrip("/")
        or "portal/branding/hzx-01.png",
    )


def public_asset_url(path: str | None) -> str | None:
    """Resolve an OSS-relative object path into a browser-accessible URL."""
    if not path:
        return None
    if path.startswith(("http://", "https://")):
        return path
    if path.startswith(("/f/", "/media/")):
        return f"{get_object_storage_settings().public_base_url}{path}"
    return None


def _object_path(bucket: str, key: str) -> str:
    encoded = "/".join(quote(part, safe="") for part in key.split("/"))
    return f"/f/{quote(bucket, safe='')}/{encoded}"


def object_public_url(key: str, bucket: str | None = None) -> str:
    """Return the browser/API URL for an OSS object key."""
    settings = get_object_storage_settings()
    target_bucket = (bucket or settings.bucket).strip()
    if not key.strip() or not target_bucket:
        raise ObjectStorageError("对象存储 key 不能为空")
    return (
        f"{settings.public_base_url}"
        f"{_object_path(target_bucket, key.lstrip('/'))}"
    )


async def upload_object(
    *,
    key: str,
    content: bytes,
    content_type: str,
    filename: str,
    metadata: dict[str, str] | None = None,
) -> dict[str, str]:
    settings = get_object_storage_settings()
    if not settings.write_enabled:
        raise ObjectStorageError("未配置 ZOSS_ACCESS_KEY / ZOSS_SECRET_KEY")

    timeout = httpx.Timeout(15.0, connect=5.0)
    try:
        async with httpx.AsyncClient(
            base_url=settings.api_base_url,
            timeout=timeout,
            follow_redirects=True,
        ) as client:
            encoded_key = "/".join(
                quote(part, safe="") for part in key.split("/")
            )
            path = (
                f"/api/v1/buckets/{quote(settings.bucket, safe='')}"
                f"/objects/{encoded_key}"
            )
            date = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            body_sha = hashlib.sha256(content).hexdigest()
            string_to_sign = "\n".join(
                ["PUT", path, "", date, body_sha]
            )
            signature = hmac.new(
                settings.secret_key.encode("utf-8"),
                string_to_sign.encode("utf-8"),
                hashlib.sha256,
            ).hexdigest()
            headers = {
                "X-Zoss-Access-Key": settings.access_key,
                "X-Zoss-Date": date,
                "X-Zoss-Content-Sha256": body_sha,
                "X-Zoss-Signature": signature,
                "Content-Type": content_type,
            }
            for meta_key, meta_value in (metadata or {}).items():
                safe_key = "".join(
                    char
                    for char in meta_key.lower()
                    if char.isalnum() or char in {"-", "_"}
                )
                if safe_key:
                    headers[f"X-Zoss-Meta-{safe_key}"] = quote(
                        str(meta_value)[:500],
                        safe="-._~:/",
                    )
            if filename:
                # HTTP header values must be ASCII. Percent-encoding keeps
                # Chinese and other Unicode filenames lossless and avoids
                # httpx/h11 raising "'ascii' codec can't encode characters".
                headers["X-Zoss-Meta-filename"] = quote(
                    filename[:200],
                    safe="-._~",
                )
            response = await client.put(
                path,
                content=content,
                headers=headers,
            )
            response.raise_for_status()
            payload = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise ObjectStorageError(f"对象存储上传失败：{exc}") from exc

    object_path = str(payload.get("url") or _object_path(settings.bucket, key))
    return {
        "url": object_path,
        "public_url": public_asset_url(object_path) or object_path,
        "bucket": str(payload.get("bucket") or settings.bucket),
        "key": str(payload.get("key") or key),
    }


async def read_object_as_data_url(
    *,
    key: str,
    bucket: str | None = None,
    max_bytes: int = 8 * 1024 * 1024,
) -> str:
    """Read an OSS image and convert it to a DeepSeek-compatible Data URL.

    DeepSeek is called from the API container, while the OSS endpoint is an
    internal LAN address. Resolving the object here avoids requiring the model
    provider to reach that internal address directly.
    """
    url = object_public_url(key, bucket)
    timeout = httpx.Timeout(20.0, connect=5.0)
    try:
        async with httpx.AsyncClient(
            timeout=timeout,
            follow_redirects=True,
        ) as client:
            async with client.stream("GET", url) as response:
                response.raise_for_status()
                content_type = (
                    response.headers.get("content-type", "")
                    .split(";", 1)[0]
                    .strip()
                    .lower()
                )
                if not content_type.startswith("image/"):
                    content_type = (
                        mimetypes.guess_type(key)[0] or "image/png"
                    )
                if content_type == "image/jpg":
                    content_type = "image/jpeg"
                if content_type not in {
                    "image/png",
                    "image/jpeg",
                    "image/webp",
                    "image/gif",
                }:
                    raise ObjectStorageError("OSS 对象不是支持的图片格式")

                body = bytearray()
                async for chunk in response.aiter_bytes():
                    body.extend(chunk)
                    if len(body) > max_bytes:
                        raise ObjectStorageError("OSS 图片超过 8MB")
    except ObjectStorageError:
        raise
    except httpx.HTTPError as exc:
        raise ObjectStorageError(f"读取 OSS 图片失败：{exc}") from exc

    if not body:
        raise ObjectStorageError("OSS 图片内容为空")
    encoded = base64.b64encode(bytes(body)).decode("ascii")
    return f"data:{content_type};base64,{encoded}"


_branding_probe: tuple[float, str | None] = (0.0, None)


async def branding_logo_url() -> str | None:
    """Return the active OSS branding URL, or None when the object is absent."""
    global _branding_probe
    brand = await get_brand_profile_async()
    now = time.monotonic()
    if now - _branding_probe[0] < 30:
        return _branding_probe[1]

    settings = get_object_storage_settings(brand.assets.logo_object)
    object_url = (
        f"{settings.public_base_url}"
        f"{_object_path(settings.bucket, settings.branding_object)}"
    )
    resolved: str | None = None
    try:
        async with httpx.AsyncClient(
            timeout=httpx.Timeout(4.0, connect=2.0),
            follow_redirects=True,
        ) as client:
            response = await client.head(object_url)
            if response.status_code == 200:
                etag = response.headers.get("etag", "").strip('"')
                if etag:
                    parts = urlsplit(object_url)
                    object_url = urlunsplit(
                        parts._replace(query=f"v={quote(etag, safe='')}")
                    )
                resolved = object_url
    except httpx.HTTPError:
        resolved = None
    _branding_probe = (now, resolved)
    return resolved
