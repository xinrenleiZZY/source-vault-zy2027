# -*- coding: utf-8 -*-
"""
领星登录适配层（对接统一登录库 lingxing_common）

职责：
  1. 复用 CDP 端口上已启动的浏览器完成领星登录，不另起 profile
  2. 统一处理登录细节：勾选「5天内自动登录」、MFA「我知道了 / 暂不绑定 / 完成登录」、
     关闭升级指引、切换平台
  3. 提供登录页检测，供图片上传流程兜底判断

说明：
  lingxing_common 基于 DrissionPage，本项目上传流程基于 Playwright。
  两者都通过同一个 CDP 端口操作同一个浏览器实例，登录完成后由 Playwright 继续接管页面。
"""
import os
from pathlib import Path

from config import BROWSER_CDP_PORT, LINGXING_BASE_URL, LOG_DIR
from utils.logger import log_info, log_error

_LOGIN_FORM_SELECTOR = 'input[placeholder="手机号/用户名/邮箱"]'

# 持有登录结果，避免 DrissionPage 对象被回收后影响正在运行的浏览器
_logged_in = None


def is_on_login_page(page) -> bool:
    """检测 Playwright 页面是否为登录页（元素优先，URL 兜底）"""
    try:
        el = page.locator(_LOGIN_FORM_SELECTOR).first
        if el.count() > 0 and el.is_visible():
            return True
    except Exception:
        pass
    return "/login" in (page.url or "").lower()


def ensure_login(browser_port: int = None, target_path: str = "/erp/home") -> bool:
    """
    确保领星处于已登录状态

    参数:
        browser_port: CDP 端口，默认 config.BROWSER_CDP_PORT（18800）
        target_path: 登录完成后的落地页

    返回: True=登录就绪，False=失败
    """
    global _logged_in

    username = os.getenv("LX_USERNAME", "").strip()
    password = os.getenv("LX_PASSWORD", "").strip()
    if not username or not password:
        log_error("未配置 LX_USERNAME / LX_PASSWORD，无法登录领星")
        return False

    try:
        from lingxing_common.login.bootstrap import login_with
        from lingxing_common.login.models import Credentials, LoginTarget, Platform
    except ImportError as e:
        log_error(f"未安装统一登录库 lingxing-common: {e}")
        log_error("安装: pip install lingxing-common")
        return False

    port = browser_port or BROWSER_CDP_PORT
    log_info(f"使用统一登录库登录领星（CDP 端口 {port}）...")

    try:
        logged_in = login_with(
            Credentials(username=username, password=password),
            LoginTarget(base_url=LINGXING_BASE_URL, target_path=target_path, platform=Platform.AMAZON),
            browser_port=port,
            screenshot_dir=Path(LOG_DIR),
        )
    except Exception as e:
        log_error(f"领星登录失败: {e}")
        return False

    _logged_in = logged_in

    # 不调用 logged_in.quit()，浏览器保持运行供 Playwright 接管
    log_info(f"领星登录就绪（{logged_in.session.method.value}）: {logged_in.session.current_url}")
    return True
