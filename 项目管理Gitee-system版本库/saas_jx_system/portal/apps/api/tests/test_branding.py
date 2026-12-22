from __future__ import annotations

import asyncio
import json

from app.services import branding
from app.services.branding import get_brand_profile


def _write(path, payload):
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")


def test_oss_brand_config_takes_precedence(tmp_path, monkeypatch):
    repo = tmp_path / "brand.json"
    oss = tmp_path / "brand-oss.json"
    _write(repo, {"portal": {"displayName": "Repository Portal"}})
    _write(
        oss,
        {
            "portal": {
                "displayName": "OSS Portal",
                "nodeLabel": "OSS-01",
            }
        },
    )
    monkeypatch.setenv("PORTAL_BRAND_CONFIG", str(repo))
    monkeypatch.setenv("PORTAL_BRAND_OSS_CONFIG", str(oss))

    brand = get_brand_profile()

    assert brand.source == "oss"
    assert brand.portal.display_name == "OSS Portal"
    assert brand.portal.node_label == "OSS-01"
    assert brand.portal.product_name == "企业应用门户"


def test_repository_brand_config_is_fallback(tmp_path, monkeypatch):
    repo = tmp_path / "brand.json"
    _write(repo, {"portal": {"displayName": "Repository Portal"}})
    monkeypatch.setenv("PORTAL_BRAND_CONFIG", str(repo))
    monkeypatch.setenv("PORTAL_BRAND_OSS_CONFIG", str(tmp_path / "missing.json"))

    brand = get_brand_profile()

    assert brand.source == "repo"
    assert brand.portal.display_name == "Repository Portal"
    assert brand.assets.logo_object == "portal/branding/hzx-01-384.webp"


def test_remote_oss_config_overrides_repository(tmp_path, monkeypatch):
    repo = tmp_path / "brand.json"
    _write(repo, {"portal": {"displayName": "Repository Portal"}})
    monkeypatch.setenv("PORTAL_BRAND_CONFIG", str(repo))
    monkeypatch.setenv("PORTAL_BRAND_OSS_CONFIG", str(tmp_path / "missing.json"))

    async def fake_download():
        return {"portal": {"displayName": "Remote OSS Portal", "nodeLabel": "OSS-02"}}

    monkeypatch.setattr(branding, "_download_oss_config", fake_download)
    monkeypatch.setattr(branding, "_brand_cache", None)
    brand = asyncio.run(branding.get_brand_profile_async(force=True))

    assert brand.source == "oss-remote"
    assert brand.portal.display_name == "Remote OSS Portal"
    assert brand.portal.node_label == "OSS-02"
