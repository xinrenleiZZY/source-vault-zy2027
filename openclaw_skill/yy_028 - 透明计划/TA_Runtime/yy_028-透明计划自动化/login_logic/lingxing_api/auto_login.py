# -*- coding: utf-8 -*-
"""领星自动登录 + 登录态捕获保存（仿 browser_auth.py，适配本项目本地存储）

流程：
  1. 用 lingxing_common 完成登录（连上/复用本机 16600 浏览器；登录态有效则复用，
     失效则账号登录，包内已含「阅读并同意」勾选 / 绑定手机页 / MFA 弹窗处理）
  2. 监听 showOnline 请求，捕获 auth-token / company_id / uid
  3. 登录态保存到 data/output_2/lingxing_login_state.json
     （含完整 cookie 列表 + AK_FULL_COOKIE 字符串，供 fetch API 复用）

使用：
    from login_logic.lingxing_api.auto_login import auto_login_lx
    state = auto_login_lx("http://127.0.0.1:16600", "xiazhanggui", "123amazonc.")
    # state = {"token":..., "company_id":..., "uid":..., "cookie_string":..., "cookies":[...]}
"""
from __future__ import annotations

import json
import os
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

from dependency_guard import retry_after_upgrade

from .config import LingxingConfig
from ..browser_session import PlaywrightSyncSession

# 登录态保存位置（阶段二产物目录）
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
DEFAULT_SAVE_PATH = PROJECT_ROOT / "data" / "output_2" / "lingxing_login_state.json"
ENV_FILE = PROJECT_ROOT / ".env"

# 领星 Listing 页（触发 showOnline 请求，捕获登录态）
LISTING_URL = "https://huizhixin.lingxing.com/erp/listing"


def _capture_login_state(page, wait_seconds: int = 15) -> dict:
    """跳转 Listing 页，捕获 showOnline 请求头中的 auth-token / company_id / uid

    最多尝试 2 轮（跳转 + 触发搜索），提高捕获成功率。
    """
    captured = {"token": None, "company_id": None, "uid": None}

    def _on_request(request):
        try:
            url = request.url or ""
        except Exception:
            return
        if "showOnline" not in url:
            return
        try:
            headers = request.all_headers()
        except Exception:
            return
        token = headers.get("auth-token", "")
        if token:
            captured["token"] = token
            captured["company_id"] = headers.get("x-ak-company-id", "")
            captured["uid"] = headers.get("x-ak-uid", "")

    page.on("request", _on_request)
    for _round in range(2):
        try:
            page.goto(LISTING_URL, wait_until="domcontentloaded", timeout=30000)
        except Exception:
            print("[登录态] 跳转 Listing 超时，仍等待捕获请求...")
        time.sleep(2)

        # 触发搜索以强制发出 showOnline 请求
        try:
            si = page.locator('input[type="text"]').first
            if si.count() > 0 and si.is_visible():
                si.click()
                time.sleep(0.3)
                si.fill("B0")
                si.press("Enter")
        except Exception:
            print("[登录态] 搜索触发失败，等待页面自动请求...")

        for _ in range(wait_seconds):
            if captured["token"]:
                break
            time.sleep(1)
        if captured["token"]:
            break
        print(f"[登录态] 第 {_round + 1} 轮未捕获到 token，重试...")

    return captured


def _build_cookie_string(cookies: list) -> str:
    """把浏览器 cookie 列表组回 "k=v; k2=v2" 字符串（AK_FULL_COOKIE 格式）"""
    return "; ".join(f"{c.get('name', '')}={c.get('value', '')}" for c in cookies if c.get("name"))


def _cookie_str_value(cookie_string: str, key: str) -> str:
    """从 "k=v; k2=v2" 形式的 cookie 串中按 `;` 分段取指定键的值"""
    for part in cookie_string.split(";"):
        name, _, value = part.strip().partition("=")
        if name.strip() == key:
            return value.strip()
    return ""


def save_login_state(state: dict, save_path: Path = None) -> Path:
    """保存登录态到本地 JSON 文件"""
    path = save_path or DEFAULT_SAVE_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[登录态] 已保存: {path}")
    return path


def update_env_cookie(cookie_string: str) -> bool:
    """用新登录态 cookie 更新 .env 的 AK_FULL_COOKIE（不存在则跳过）"""
    if not cookie_string or not ENV_FILE.exists():
        return False
    try:
        lines = ENV_FILE.read_text(encoding="utf-8").splitlines()
        changed = False
        for i, line in enumerate(lines):
            if line.strip().startswith("AK_FULL_COOKIE="):
                lines[i] = f"AK_FULL_COOKIE='{cookie_string}'"
                changed = True
                break
        if changed:
            ENV_FILE.write_text("\n".join(lines) + "\n", encoding="utf-8")
            # 同步进程环境变量：settings._load_env_file 只做 setdefault，
            # 进程启动时注入的旧 Cookie 会一直留在 os.environ，导致本进程内
            # 后续 HTTP 请求仍用旧登录态（领星接口 8003）。
            os.environ["AK_FULL_COOKIE"] = cookie_string
            print("[登录态] 已更新 .env 的 AK_FULL_COOKIE")
            return True
    except Exception as e:
        print(f"[登录态] 更新 .env 失败: {e}")
    return False


def _port_from_cdp_url(cdp_url: str) -> int:
    """从 CDP 地址解析调试端口（http://127.0.0.1:16600 → 16600）"""
    parsed = urlparse(cdp_url if "://" in cdp_url else f"http://{cdp_url}")
    return int(parsed.port or 16600)


def _login_via_common(port: int, username: str, password: str) -> None:
    """用 lingxing_common 完成领星登录（失败升级依赖后重试由调用方包裹）。

    显式传参覆盖 .env：端口用项目固定端口；platform 置空表示不切换平台，
    避免登录后弹「多平台管理环境」提示、改变原有页面状态。
    """
    from lingxing_common.login import ConfigError as LxConfigError
    from lingxing_common.login import LoginError as LxLoginError
    from lingxing_common.login import login_from_settings
    from lingxing_common.login.config import load_settings as load_login_settings

    try:
        settings = load_login_settings(
            username=username,
            password=password,
            browser_port=port,
            target_path="/erp/home",
            platform="",
            screenshot_dir=PROJECT_ROOT / "logs",
        )
        login_from_settings(settings)
    except LxConfigError as e:
        raise ValueError(f"领星登录配置不合法：{e}") from e
    except LxLoginError as e:
        raise RuntimeError(f"领星自动登录失败：{e}") from e
    print("[领星] 登录就绪（lingxing_common）")


def auto_login_lx(
    cdp_url: str = "http://127.0.0.1:16600",
    username: str = "",
    password: str = "",
    save_path: Path = None,
    update_env: bool = True,
) -> dict:
    """在指定 CDP 浏览器上完成领星自动登录，并捕获保存登录态。

    Args:
        cdp_url: 谷歌浏览器 CDP 地址（默认 16600）
        username: 领星账号（缺省读 LingxingConfig 默认值）
        password: 领星密码（缺省读 LingxingConfig 默认值）
        save_path: 登录态保存路径，默认 data/output_2/lingxing_login_state.json
        update_env: 是否用新 cookie 更新 .env 的 AK_FULL_COOKIE

    Returns:
        {"token", "company_id", "uid", "cookie_string", "cookies", "saved_at", "username"}

    Raises:
        ConnectionError: CDP 连接失败
        RuntimeError: 登录失败或未捕获到登录态
    """
    cfg = LingxingConfig()
    username = username or cfg.username
    password = password or cfg.password
    if not username or not password:
        raise ValueError("未配置领星账号/密码")

    print(f"\n===== [领星自动登录] {cdp_url} =====")

    # 1) 用 lingxing_common 完成登录：登录态有效则复用，失效则账号登录
    #    （包内已含「阅读并同意」勾选 / 绑定手机页 / MFA 弹窗处理）
    retry_after_upgrade(
        _login_via_common, _port_from_cdp_url(cdp_url), username, password,
        packages=["lingxing-common"],
    )

    # 2) Playwright 附着同一浏览器，捕获/保存登录态
    session = PlaywrightSyncSession(cdp_url)
    try:
        # 3) 捕获 showOnline 请求头中的登录态
        state = _capture_login_state(session._page)

        # 4) 抓取领星域 cookie，组装 AK_FULL_COOKIE 字符串
        cookies = []
        try:
            cookies = session._context.cookies("https://huizhixin.lingxing.com")
        except Exception as e:
            print(f"[登录态] 读取 cookie 失败: {e}")
        cookie_string = _build_cookie_string(cookies)

        # 4.5) 兜底：showOnline 未捕获到时，从浏览器 cookie 解析登录态。
        #      cookie 内含 authToken / uid / company_id / zid，登录态其实有效，
        #      不应因页面没发出该请求就中断整个流程。
        if not state.get("token"):
            tok = (_cookie_str_value(cookie_string, "authToken")
                   or _cookie_str_value(cookie_string, "auth-token"))
            if tok:
                state = {
                    "token": tok.replace("%2F", "/").replace("%2B", "+"),
                    "company_id": _cookie_str_value(cookie_string, "company_id"),
                    "uid": _cookie_str_value(cookie_string, "uid"),
                }
                print("[登录态] showOnline 未捕获到 token，已从浏览器 cookie 兜底解析")
        if not state.get("token"):
            raise RuntimeError(
                "登录成功但未捕获到 auth-token（页面未发出 showOnline 请求，且 cookie 中无 authToken）")

        result = {
            "saved_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "username": username,
            "token": state["token"],
            "company_id": state.get("company_id") or "",
            "uid": state.get("uid") or "",
            "cookie_string": cookie_string,
            "cookies": cookies,
        }
        print(f"[登录态] 捕获成功: token={result['token'][:15]}..., "
              f"company_id={result['company_id']}, uid={result['uid']}")

        # 5) 保存登录态 + 可选更新 .env
        save_login_state(result, save_path)
        if update_env and cookie_string:
            update_env_cookie(cookie_string)
        return result
    finally:
        session.close()


if __name__ == "__main__":
    state = auto_login_lx()
    print(f"登录态: token={state['token'][:20]}... 已保存")
