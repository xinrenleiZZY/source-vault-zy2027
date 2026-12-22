"""统一调用入口：紫鸟启动店铺 + 领星登录

用法（异步项目里用 asyncio.to_thread 调用同步函数）：
    port = await asyncio.to_thread(start_store, "Seagoodbye")
    ok = await asyncio.to_thread(login_lingxing, port, "账号", "密码")
"""

from __future__ import annotations

from typing import Optional

from .ziniao_client import find_and_start_shop


def start_store(store_name: str, default_port: int = 18800) -> int:
    """启动/复用紫鸟店铺，返回该店铺的 CDP 调试端口

    优先走紫鸟 WebDriver API（自动探测端口、店铺匹配、启动），
    紫鸟不可用时回退到默认/配置端口。
    """
    try:
        name, port, _ = find_and_start_shop(store_name)
        if port:
            print(f"[紫鸟] 店铺已启动: {name} | CDP 端口: {port}")
            return int(port)
    except Exception as e:
        print(f"[紫鸟] 自动启动店铺失败，回退默认端口 {default_port}: {e}")
    return int(default_port)


def login_lingxing(
    cdp_port: int,
    account: str,
    password: str,
    home_url: str = "https://huizhixin.lingxing.com/erp/home",
) -> bool:
    """在指定 CDP 端口的浏览器上完成领星登录（login_logic 实现）"""
    from .browser_session import PlaywrightSyncSession
    from .lingxing_api import LingxingConfig, ensure_lingxing_login

    if not account or not password:
        print("[领星] 未配置账号/密码，跳过自动登录")
        return False

    session = PlaywrightSyncSession(f"http://127.0.0.1:{cdp_port}")
    try:
        session.get(home_url, 3)
        ensure_lingxing_login(session, LingxingConfig(username=account, password=password))
        return True
    finally:
        session.close()
