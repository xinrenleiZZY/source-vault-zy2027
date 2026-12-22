"""领星 ERP 模块 — 纯页面操作（登录 + 页面导航），无需 API 鉴权。"""

from __future__ import annotations

from .browser import BrowserSession
from .config import AppConfig, BrowserConfig, LingxingConfig, load_config
from .login import ensure_lingxing_login, ensure_page

__all__ = [
    "AppConfig",
    "BrowserConfig",
    "BrowserSession",
    "LingxingConfig",
    "ensure_lingxing_login",
    "ensure_page",
    "load_config",
]
