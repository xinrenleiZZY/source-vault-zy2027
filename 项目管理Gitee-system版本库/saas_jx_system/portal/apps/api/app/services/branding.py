"""Centralized runtime brand configuration with OSS-file priority."""
from __future__ import annotations

import asyncio
import json
import logging
import os
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

import httpx

logger = logging.getLogger("portal-api.branding")

_brand_cache: tuple[float, "BrandProfile"] | None = None
_brand_cache_lock = asyncio.Lock()

DEFAULT_BRAND_CONFIG: dict[str, Any] = {
    "schemaVersion": 1,
    "group": {
        "legalName": "汇挚鑫集团",
        "shortName": "汇挚鑫",
        "abbreviation": "HZX",
        "englishName": "HZX Group",
    },
    "portal": {
        "displayName": "汇挚鑫企业应用门户",
        "shellName": "汇挚鑫企业门户",
        "productName": "企业应用门户",
        "englishName": "UNIFIED APPLICATION PORTAL",
        "editionLabel": "Zenyth · Portal V1.0",
        "nodeLabel": "HZX-01",
        "buildLabel": "BUILD 2026.11",
        "browserTitle": "汇挚鑫企业应用门户 · Portal",
        "description": "企业内部应用统一入口门户",
        "apiTitle": "汇挚鑫企业应用门户 API",
        "apiDocTitle": "企业应用门户 API 文档",
        "copyright": "© IT · 汇挚鑫企业应用门户",
        "developerCredit": "</> IT · HZX-钟元",
        "developerWatermark": "HZX_DEVELOPER",
    },
    "messaging": {
        "emailSenderName": "企业应用门户",
        "emailSubjectPrefix": "企业应用门户",
        "notificationPrefix": "企业应用门户",
    },
    "assets": {
        "logoObject": "portal/branding/hzx-01-384.webp",
        "logoFallback": "/hzx-01-384.webp",
        "logoAlt": "汇挚鑫企业门户 Logo",
    },
}


@dataclass(frozen=True)
class GroupBrand:
    legal_name: str
    short_name: str
    abbreviation: str
    english_name: str


@dataclass(frozen=True)
class PortalBrand:
    display_name: str
    shell_name: str
    product_name: str
    english_name: str
    edition_label: str
    node_label: str
    build_label: str
    browser_title: str
    description: str
    api_title: str
    api_doc_title: str
    copyright: str
    developer_credit: str
    developer_watermark: str


@dataclass(frozen=True)
class MessagingBrand:
    email_sender_name: str
    email_subject_prefix: str
    notification_prefix: str


@dataclass(frozen=True)
class BrandAssets:
    logo_object: str
    logo_fallback: str
    logo_alt: str


@dataclass(frozen=True)
class BrandProfile:
    group: GroupBrand
    portal: PortalBrand
    messaging: MessagingBrand
    assets: BrandAssets
    source: str

    def public_dict(self) -> dict[str, Any]:
        """Explicit browser-safe DTO. Never expose the raw OSS config."""
        return {
            "schemaVersion": 1,
            "group": {
                "shortName": self.group.short_name,
                "abbreviation": self.group.abbreviation,
                "englishName": self.group.english_name,
            },
            "portal": {
                "displayName": self.portal.display_name,
                "shellName": self.portal.shell_name,
                "productName": self.portal.product_name,
                "englishName": self.portal.english_name,
                "editionLabel": self.portal.edition_label,
                "nodeLabel": self.portal.node_label,
                "buildLabel": self.portal.build_label,
                "browserTitle": self.portal.browser_title,
                "description": self.portal.description,
                "apiTitle": self.portal.api_title,
                "apiDocTitle": self.portal.api_doc_title,
                "copyright": self.portal.copyright,
                "developerCredit": self.portal.developer_credit,
                "developerWatermark": self.portal.developer_watermark,
            },
            "assets": {
                "logoFallback": self.assets.logo_fallback,
                "logoAlt": self.assets.logo_alt,
            },
        }


def _deep_merge(base: Mapping[str, Any], override: Mapping[str, Any]) -> dict[str, Any]:
    result = dict(base)
    for key, value in override.items():
        current = result.get(key)
        if isinstance(current, Mapping) and isinstance(value, Mapping):
            result[key] = _deep_merge(current, value)
        elif value is not None:
            result[key] = value
    return result


def _read_json(path: Path) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        logger.warning("ignore invalid brand config %s: %s", path, exc)
        return None
    if not isinstance(payload, dict):
        logger.warning("ignore brand config %s: root must be an object", path)
        return None
    return payload


def _repo_config_dir() -> Path:
    # portal/apps/api/app/services/branding.py -> saas_jx_system/config
    module_path = Path(__file__).resolve()
    if len(module_path.parents) > 5:
        return module_path.parents[5] / "config"
    return Path.cwd() / "config"


def _config_paths() -> tuple[Path, Path]:
    default_dir = Path(os.getenv("PORTAL_BRAND_CONFIG_DIR", "/app/config"))
    repo_dir = _repo_config_dir()
    configured_oss = os.getenv("PORTAL_BRAND_OSS_CONFIG", "").strip()
    configured_repo = os.getenv("PORTAL_BRAND_CONFIG", "").strip()
    oss_path = Path(configured_oss or str(default_dir / "brand-oss.json"))
    repo_path = Path(configured_repo or str(default_dir / "brand.json"))
    if (
        not configured_repo
        and not repo_path.is_file()
        and (repo_dir / "brand.json").is_file()
    ):
        repo_path = repo_dir / "brand.json"
    if (
        not configured_oss
        and not oss_path.is_file()
        and (repo_dir / "brand-oss.json").is_file()
    ):
        oss_path = repo_dir / "brand-oss.json"
    return oss_path, repo_path


def _text(mapping: Mapping[str, Any], key: str, default: str) -> str:
    value = mapping.get(key)
    if value is None:
        return default
    return str(value).strip()


def _profile_from_config(config: Mapping[str, Any], source: str) -> BrandProfile:
    group = config["group"]
    portal = config["portal"]
    messaging = config["messaging"]
    assets = config["assets"]
    defaults = DEFAULT_BRAND_CONFIG

    return BrandProfile(
        group=GroupBrand(
            legal_name=_text(group, "legalName", defaults["group"]["legalName"]),
            short_name=_text(group, "shortName", defaults["group"]["shortName"]),
            abbreviation=_text(group, "abbreviation", defaults["group"]["abbreviation"]),
            english_name=_text(group, "englishName", defaults["group"]["englishName"]),
        ),
        portal=PortalBrand(
            display_name=_text(portal, "displayName", defaults["portal"]["displayName"]),
            shell_name=_text(portal, "shellName", defaults["portal"]["shellName"]),
            product_name=_text(portal, "productName", defaults["portal"]["productName"]),
            english_name=_text(portal, "englishName", defaults["portal"]["englishName"]),
            edition_label=_text(portal, "editionLabel", defaults["portal"]["editionLabel"]),
            node_label=_text(portal, "nodeLabel", defaults["portal"]["nodeLabel"]),
            build_label=_text(portal, "buildLabel", defaults["portal"]["buildLabel"]),
            browser_title=_text(portal, "browserTitle", defaults["portal"]["browserTitle"]),
            description=_text(portal, "description", defaults["portal"]["description"]),
            api_title=_text(portal, "apiTitle", defaults["portal"]["apiTitle"]),
            api_doc_title=_text(portal, "apiDocTitle", defaults["portal"]["apiDocTitle"]),
            copyright=_text(portal, "copyright", defaults["portal"]["copyright"]),
            developer_credit=_text(
                portal,
                "developerCredit",
                defaults["portal"]["developerCredit"],
            ),
            developer_watermark=_text(
                portal,
                "developerWatermark",
                defaults["portal"]["developerWatermark"],
            ),
        ),
        messaging=MessagingBrand(
            email_sender_name=_text(
                messaging,
                "emailSenderName",
                defaults["messaging"]["emailSenderName"],
            ),
            email_subject_prefix=_text(
                messaging,
                "emailSubjectPrefix",
                defaults["messaging"]["emailSubjectPrefix"],
            ),
            notification_prefix=_text(
                messaging,
                "notificationPrefix",
                defaults["messaging"]["notificationPrefix"],
            ),
        ),
        assets=BrandAssets(
            logo_object=_text(assets, "logoObject", defaults["assets"]["logoObject"]),
            logo_fallback=_text(assets, "logoFallback", defaults["assets"]["logoFallback"]),
            logo_alt=_text(assets, "logoAlt", defaults["assets"]["logoAlt"]),
        ),
        source=source,
    )


def _load_local_config() -> tuple[dict[str, Any], str]:
    oss_path, repo_path = _config_paths()
    config = _deep_merge(DEFAULT_BRAND_CONFIG, {})
    source = "default"

    repo_config = _read_json(repo_path)
    if repo_config is not None:
        config = _deep_merge(config, repo_config)
        source = "repo"

    oss_config = _read_json(oss_path)
    if oss_config is not None:
        config = _deep_merge(config, oss_config)
        source = "oss"
    return config, source


def get_brand_profile() -> BrandProfile:
    """Load the local/mounted fallback profile without network access."""
    config, source = _load_local_config()
    return _profile_from_config(config, source)


def _oss_config_url() -> str:
    explicit = os.getenv("PORTAL_BRAND_OSS_URL", "").strip()
    if explicit:
        return explicit
    public_base = (
        os.getenv("ZOSS_PUBLIC_BASE_URL", "http://192.168.0.193:9600")
        .strip()
        .rstrip("/")
    )
    bucket = os.getenv("ZOSS_BUCKET", "resources").strip() or "resources"
    return f"{public_base}/f/{bucket}/portal/config/brand-oss.json"


async def _download_oss_config() -> dict[str, Any] | None:
    url = _oss_config_url()
    if not url:
        return None
    try:
        timeout_seconds = max(
            1.0,
            float(os.getenv("PORTAL_BRAND_OSS_TIMEOUT_SECONDS", "4")),
        )
    except ValueError:
        timeout_seconds = 4.0
    try:
        async with httpx.AsyncClient(
            timeout=httpx.Timeout(timeout_seconds, connect=min(2.0, timeout_seconds)),
            follow_redirects=True,
        ) as client:
            response = await client.get(
                url,
                headers={"Accept": "application/json", "Cache-Control": "no-cache"},
            )
        if response.status_code == 404:
            return None
        response.raise_for_status()
        payload = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        logger.warning("unable to load OSS brand config %s: %s", url, exc)
        return None
    if not isinstance(payload, dict):
        logger.warning("ignore OSS brand config %s: root must be an object", url)
        return None
    return payload


async def get_brand_profile_async(force: bool = False) -> BrandProfile:
    """Load OSS brand config first, then local mounted/repository fallbacks."""
    global _brand_cache
    try:
        cache_seconds = max(
            0.0,
            float(os.getenv("PORTAL_BRAND_CACHE_SECONDS", "30")),
        )
    except ValueError:
        cache_seconds = 30.0
    now = time.monotonic()
    if (
        not force
        and _brand_cache is not None
        and now - _brand_cache[0] <= cache_seconds
    ):
        return _brand_cache[1]

    async with _brand_cache_lock:
        now = time.monotonic()
        if (
            not force
            and _brand_cache is not None
            and now - _brand_cache[0] <= cache_seconds
        ):
            return _brand_cache[1]

        config, source = _load_local_config()
        remote_config = await _download_oss_config()
        if remote_config is not None:
            config = _deep_merge(config, remote_config)
            source = "oss-remote"
        profile = _profile_from_config(config, source)
        _brand_cache = (time.monotonic(), profile)
        return profile
