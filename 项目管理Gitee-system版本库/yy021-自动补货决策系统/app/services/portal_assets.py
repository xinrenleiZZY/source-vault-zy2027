"""门户返回资源的地址归一化。"""

from __future__ import annotations

from urllib.parse import unquote, urlsplit

from app.config import settings


def normalize_portal_avatar_url(raw_url: str | None) -> str | None:
    """把门户新旧头像路径统一为浏览器可直接访问的 API 静态地址。"""
    if not raw_url or not raw_url.strip():
        return None
    raw = raw_url.strip()
    path = unquote(urlsplit(raw).path if "://" in raw else raw.split("?", 1)[0])
    marker = "/resources/portal/avatars/"
    if marker in path:
        filename = path.rsplit("/", 1)[-1]
        if filename:
            return (
                f"{settings.PORTAL_API_BASE_URL.rstrip('/')}"
                f"/static/avatars/{filename}"
            )
    if path.startswith("/static/avatars/"):
        return f"{settings.PORTAL_API_BASE_URL.rstrip('/')}{path}"
    if raw.startswith(("http://", "https://")):
        return raw
    if raw.startswith("/"):
        return f"{settings.PORTAL_API_BASE_URL.rstrip('/')}{raw}"
    return raw
