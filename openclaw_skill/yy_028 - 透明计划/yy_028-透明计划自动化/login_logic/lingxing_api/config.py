from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .constants import DEFAULT_BROWSER_ADDRESS, HOME_URL

# 领星谷歌浏览器 CDP 常量（browser_auth.py / browser_guard.py 引用）
LX_CDP_HOST = "127.0.0.1"
LX_CDP_PORT = 16600
LX_LOGIN_URL = "https://huizhixin.lingxing.com/login"
LX_LISTING_URL = "https://huizhixin.lingxing.com/erp/listing"


@dataclass
class LingxingConfig:
    """领星 ERP 登录配置"""
    username: str = "xiazhanggui"
    password: str = "123amazonc."
    home_url: str = HOME_URL
    login_timeout_seconds: int = 180


@dataclass
class BrowserConfig:
    """Chrome 浏览器配置"""
    address: str = DEFAULT_BROWSER_ADDRESS
    browser_path: str = ""
    user_data_dir: str = ""
    profile_directory: str = ""
    extra_args: list[str] = field(default_factory=list)
    startup_url: str = HOME_URL


@dataclass
class AppConfig:
    """领星应用配置"""
    lingxing: LingxingConfig
    browser: BrowserConfig


def load_config(path: Path | None) -> AppConfig:
    raw: dict[str, Any] = {}
    if path and path.exists():
        raw = json.loads(path.read_text(encoding="utf-8"))
    lingxing = raw.get("lingxing") or {}
    browser = raw.get("browser") or raw.get("chrome") or {}
    return AppConfig(
        lingxing=LingxingConfig(
            username=str(lingxing.get("username") or ""),
            password=str(lingxing.get("password") or ""),
            home_url=str(lingxing.get("home_url") or HOME_URL),
            login_timeout_seconds=int(lingxing.get("login_timeout_seconds") or 180),
        ),
        browser=BrowserConfig(
            address=str(browser.get("address") or browser.get("debug_address") or DEFAULT_BROWSER_ADDRESS),
            browser_path=str(browser.get("browser_path") or browser.get("binary_path") or ""),
            user_data_dir=str(browser.get("user_data_dir") or ""),
            profile_directory=str(browser.get("profile_directory") or ""),
            extra_args=list(browser.get("extra_args") or []),
            startup_url=str(browser.get("startup_url") or HOME_URL),
        ),
    )
