"""登录逻辑包（整合紫鸟 V13.8.10 驱动 + 领星登录）

内容：
    - lingxing_api/  : 领星 ERP 登录（XPath 多策略 + JS 注入 + MFA/绑定手机号处理）
    - ziniao_client.py : 紫鸟完整驱动（V13.8.10：API封装/端口探测/店铺复用防串店/CDP附着）
    - browser_session.py : Playwright(sync) 实现 BrowserSession 协议，让 lingxing_api 可运行
    - entry.py       : 统一入口 start_store / login_lingxing
"""

from __future__ import annotations

from .browser_session import PlaywrightSyncSession
from .entry import login_lingxing, start_store
from .lingxing_api import (
    LingxingConfig,
    ensure_lingxing_login,
    ensure_page,
    load_config,
)
from .ziniao_client import (
    ZiniaoClient,
    connect_ziniu_and_get_page,
    find_and_start_shop,
)

__all__ = [
    "PlaywrightSyncSession",
    "login_lingxing",
    "start_store",
    "LingxingConfig",
    "ensure_lingxing_login",
    "ensure_page",
    "load_config",
    "ZiniaoClient",
    "find_and_start_shop",
    "connect_ziniu_and_get_page",
]
