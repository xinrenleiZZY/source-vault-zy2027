# -*- coding: utf-8 -*-
"""紫鸟浏览器 CDP 登录 — 可复用驱动模块（整合 V13.8.10 版本，与项目贴合）

职责：仅提供底层浏览器启动/附着能力，与业务逻辑完全解耦。
功能：
  1. 紫鸟开放平台 API 统一封装请求（支持多账号配置）
  2. 本地紫鸟网关进程自动探测、端口扫描、复用已有服务
  3. 自动拉起紫鸟 WebDriver 驱动，等待核心服务就绪
  4. 店铺列表查询、店铺名称双层匹配（精确优先、模糊兜底）
  5. 复用已打开店铺：通过窗口标题反查调试端口
  6. 新店铺启动：调用 API 拉起店铺，获取 CDP 调试端口
  7. 店铺启动后窗口标题校验，防止串店
  8. Playwright CDP 附着浏览器，返回可操作 Page 对象

使用：
    from login_logic.ziniao_client import connect_ziniu_and_get_page
    playwright, page = connect_ziniu_and_get_page("店铺名")
    page.goto("https://目标网址")
    playwright.stop()

兼容旧接口（供 entry.py 使用）：
    from login_logic.ziniao_client import ZiniaoClient, find_and_start_shop
"""
import os
import re
import subprocess
import time
import uuid
import json
import base64
import logging

import requests
from playwright.sync_api import sync_playwright

from dependency_guard import retry_after_upgrade

from .config import (
    ZINIAO_API_PORT,
    ZINIAO_API_TIMEOUT,
    ZINIAO_API_URL,
    ZINIAO_BROWSER_BOOT_WAIT,
    ZINIAO_BROWSER_PATH,
    ZINIAO_COMPANY,
    ZINIAO_CORE_WAIT_INTERVAL,
    ZINIAO_CORE_WAIT_RETRIES,
    ZINIAO_LOCAL_SHOP_NAME,
    ZINIAO_PASSWORD,
    ZINIAO_TITLE_CHECK_INTERVAL,
    ZINIAO_TITLE_CHECK_RETRIES,
    ZINIAO_USERNAME,
    CDP_CTX_WAIT_RETRIES,
)

logger = logging.getLogger("ziniao")


# ============================================================
# 一、紫鸟 API 统一请求封装
# ============================================================
def api_call(action: str, extra=None, api_url: str | None = None, auth_config=None) -> dict:
    """
    统一封装紫鸟开放平台 POST 接口请求，自动填充鉴权信息
    :param action: 紫鸟 API 操作，如 getBrowserList / startBrowser / updateCore
    :param extra: 扩展请求参数，合并到请求体
    :param api_url: 自定义 API 地址，不传则读默认/授权配置
    :param auth_config: 账号独立配置 {company, username, password, api_url, api_port}
    :return: dict 紫鸟 API 原始返回 JSON
    """
    auth_config = auth_config or {}
    payload = {
        "action": action,
        "requestId": str(uuid.uuid4()),
        "company": auth_config.get("company") or ZINIAO_COMPANY,
        "username": auth_config.get("username") or ZINIAO_USERNAME,
        "password": auth_config.get("password") or ZINIAO_PASSWORD,
    }
    if extra:
        payload.update(extra)
    target_api_url = api_url or auth_config.get("api_url") or ZINIAO_API_URL
    resp = requests.post(target_api_url, json=payload, timeout=ZINIAO_API_TIMEOUT)
    resp.raise_for_status()
    resp.encoding = "utf-8"
    return resp.json()


def wait_core_ready(max_retries: int = ZINIAO_CORE_WAIT_RETRIES,
                    api_url=None, auth_config=None) -> bool:
    """
    循环检测紫鸟网关核心服务是否就绪（updateCore 心跳接口）
    401（凭据错误/已过期）时立即失败，避免无意义长重试
    :return: True=服务正常可用
    """
    for _ in range(max_retries):
        try:
            res = api_call("updateCore", api_url=api_url, auth_config=auth_config)
            if str(res.get("statusCode")) == "0":
                return True
        except requests.exceptions.HTTPError as e:
            if e.response is not None and e.response.status_code in (401, 403):
                logger.warning(f"紫鸟 API 凭据无效（{e.response.status_code}），停止重试")
                return False
        except Exception:
            pass
        time.sleep(ZINIAO_CORE_WAIT_INTERVAL)
    return False


# ============================================================
# 二、本地进程 & 监听端口探测
# ============================================================
def get_running_ziniao_pids() -> list[str]:
    """查询本地运行的紫鸟主进程/网关进程 PID"""
    try:
        out = subprocess.check_output(
            "wmic process where \"name='ziniao.exe' or name='ziniao-gateway.exe'\" get ProcessId /format:list",
            text=True, errors="ignore")
    except Exception:
        return []
    pids = []
    for line in out.splitlines():
        line = line.strip()
        if line.startswith("ProcessId="):
            pid = line.split("=", 1)[1].strip()
            if pid.isdigit():
                pids.append(pid)
    return pids


def get_pid_listening_ports(pids: list[str]) -> list[int]:
    """根据紫鸟进程 PID 查询其监听的本机 TCP 端口（LISTENING）"""
    if not pids:
        return []
    try:
        out = subprocess.check_output("netstat -ano", text=True, errors="ignore")
    except Exception:
        return []
    ports = set()
    for raw in out.splitlines():
        line = raw.strip()
        if "LISTENING" not in line:
            continue
        match = re.search(r"(?:127\.0\.0\.1|0\.0\.0\.0):(\d+)\s+\S+\s+LISTENING\s+(\d+)$", line)
        if match and match.group(2) in pids:
            ports.add(int(match.group(1)))
    return sorted(ports)


def discover_existing_api_url(auth_config=None) -> str | None:
    """
    扫描本地紫鸟监听端口，校验是否为可用 API 网关（getBrowserList 能返回店铺列表）
    :return: 可用 API 地址 http://127.0.0.1:port，无则 None
    """
    pids = get_running_ziniao_pids()
    ports = get_pid_listening_ports(pids)

    # 首选端口放最前
    preferred_port = auth_config.get("api_port") if auth_config else None
    ordered_ports = []
    if preferred_port:
        try:
            preferred_port = int(preferred_port)
            if preferred_port in ports:
                ordered_ports.append(preferred_port)
        except Exception:
            pass
    ordered_ports.extend([p for p in ports if p not in ordered_ports])

    for port in ordered_ports:
        api_url = f"http://127.0.0.1:{port}"
        try:
            if not wait_core_ready(1, api_url, auth_config=auth_config):
                continue
            res = api_call("getBrowserList", api_url=api_url, auth_config=auth_config)
            browser_list = res.get("browserList") or []
            if str(res.get("statusCode")) == "0" and browser_list:
                return api_url
        except Exception:
            continue
    return None


# ============================================================
# 三、紫鸟 WebDriver 网关启动 & 就绪检测
# ============================================================
def start_webdriver(auth_config=None):
    """拉起紫鸟客户端，以 WebDriver HTTP 网关模式启动"""
    browser_path = (auth_config or {}).get("browser_path") or ZINIAO_BROWSER_PATH
    api_port = int((auth_config or {}).get("api_port") or ZINIAO_API_PORT)
    boot_wait = int((auth_config or {}).get("boot_wait") or ZINIAO_BROWSER_BOOT_WAIT)
    if not os.path.exists(browser_path):
        raise Exception(f"紫鸟客户端不存在：{browser_path}")
    subprocess.Popen([
        browser_path,
        "--run_type=web_driver",
        "--ipc_type=http",
        f"--port={api_port}",
    ])
    time.sleep(boot_wait)


def ensure_webdriver_ready(auth_config=None) -> str:
    """
    对外统一入口：确保本地存在可用紫鸟 API 网关服务
    复用已打开网关（窗口标题反查优先，见 get_store_debug_port）→ 校验默认地址 → 无则启动紫鸟 WebDriver
    :return: 可用紫鸟 API 网关地址
    """
    auth_config = auth_config or {}
    target_api_url = auth_config.get("api_url") or ZINIAO_API_URL
    logger.info(f"检查紫鸟服务：{target_api_url}")

    # 1) 默认端口快速探测（端口未监听会立即 ConnectionError，不会拖慢）
    if wait_core_ready(1, auth_config=auth_config):
        logger.info(f"检测到紫鸟服务已可用：{target_api_url}")
        return target_api_url

    # 2) 扫描紫鸟进程真实监听端口（如 9481 API 网关），避免固定端口不匹配
    url = discover_existing_api_url(auth_config=auth_config)
    if url:
        logger.info(f"复用已打开紫鸟服务：{url}")
        return url

    # 3) 直接启动紫鸟 WebDriver
    logger.info("未检测到可用紫鸟服务，准备启动紫鸟")
    start_webdriver(auth_config=auth_config)
    if not wait_core_ready(auth_config=auth_config):
        raise Exception(f"紫鸟启动失败：未能连接服务 {target_api_url}")
    logger.info(f"紫鸟服务已就绪：{target_api_url}")
    return target_api_url


# ============================================================
# 四、店铺列表查询 & 店铺匹配 & 店铺启动
# ============================================================
def get_browser_list(api_url: str, auth_config=None) -> list[dict]:
    """获取当前账号下全部店铺列表"""
    res = api_call("getBrowserList", api_url=api_url, auth_config=auth_config)
    if str(res.get("statusCode")) != "0":
        raise Exception(f"获取店铺失败：{res}")
    browser_list = res.get("browserList", [])
    logger.info(f"店铺列表读取完成，共 {len(browser_list)} 个")
    return browser_list


def select_target_browser(browser_list: list[dict], shop_name: str) -> dict:
    """
    店铺名称匹配：精确完全匹配 > 小写模糊包含匹配 > 列表第一个
    :return: 匹配成功的店铺信息
    """
    target = (shop_name or ZINIAO_LOCAL_SHOP_NAME or "").strip()
    if not target:
        return browser_list[0]
    exact = [b for b in browser_list if (b.get("browserName") or "").strip() == target]
    if exact:
        return exact[0]
    fuzzy = [b for b in browser_list if target.lower() in (b.get("browserName") or "").lower()]
    if fuzzy:
        return fuzzy[0]
    raise Exception(f"未找到店铺：{target}")


def start_browser(oauth: str, api_url: str, auth_config=None) -> int:
    """
    调用紫鸟 API 启动指定店铺，返回 CDP 调试端口
    :param oauth: 店铺唯一标识 browserOauth
    :return: int Chrome 调试端口
    """
    res = api_call("startBrowser", {"browserOauth": oauth}, api_url=api_url, auth_config=auth_config)
    if str(res.get("statusCode")) != "0":
        raise Exception(f"启动店铺失败：{res}")
    port = res.get("debuggingPort")
    if not port:
        raise Exception("未返回调试端口")
    return int(port)


# ============================================================
# 五、已打开店铺复用：窗口标题 <-> 调试端口
# ============================================================
def get_window_title_port_map() -> list[dict]:
    """PowerShell 查询所有已打开紫鸟店铺窗口：窗口标题-PID-监听端口

    为避免 PowerShell 中文输出到管道时的编码错乱（GBK/UTF-8 互转出现乱码），
    结果在 PowerShell 内先转 UTF-8 字节再 Base64 输出，Python 侧解码。
    """
    cmd = r"""
$rows = Get-Process -Name ziniaobrowser -ErrorAction SilentlyContinue | Where-Object {$_.MainWindowHandle -ne 0} |
Select-Object Id, MainWindowTitle,
@{Name='Port'; Expression={ (Get-NetTCPConnection -OwningProcess $_.Id -State Listen -ErrorAction SilentlyContinue).LocalPort -join ',' }}
if ($rows) { $json = $rows | ConvertTo-Json -Compress } else { $json = '' }
[Convert]::ToBase64String([System.Text.Encoding]::UTF8.GetBytes($json))
"""
    r = subprocess.run(["powershell", "-NoProfile", "-Command", cmd],
                       capture_output=True, text=True, encoding="utf-8", errors="ignore")
    raw = r.stdout.strip()
    if not raw:
        return []
    try:
        data = json.loads(base64.b64decode(raw).decode("utf-8"))
    except Exception:
        return []
    return [data] if isinstance(data, dict) else data


def normalize_shop_title(text: str) -> str:
    """窗口标题标准化：移除全部空白 + 统一小写"""
    return re.sub(r"\s+", "", str(text or "")).lower()


def get_store_debugging_port_by_title(store_name: str) -> int | None:
    """按店铺名称模糊匹配窗口标题，反查已打开店铺的调试端口

    窗口标题可能是 "Easyplay子账号" / "Easyplay子账号 - Google Chrome"，
    传入名可能是 "Easyplay"，故用去空白+小写后的包含匹配。
    """
    target = normalize_shop_title(store_name)
    if not target:
        return None
    for item in get_window_title_port_map():
        title = normalize_shop_title(item.get("MainWindowTitle", ""))
        if title and target in title:
            ports = [p for p in str(item.get("Port", "")).split(",") if p.strip().isdigit()]
            if ports:
                return int(ports[0])
    return None


def is_cdp_port(port: int) -> bool:
    """探测端口是否为 Chrome CDP 调试端口（/json/version 能返回 Browser 信息）"""
    try:
        resp = requests.get(f"http://127.0.0.1:{int(port)}/json/version", timeout=2)
        return resp.ok and "Browser" in (resp.json() or {})
    except Exception:
        return False


def pick_cdp_port_by_title(store_name: str) -> int | None:
    """
    按窗口标题匹配店铺窗口，并从其监听端口里挑出真正的 CDP 调试端口

    一个店铺浏览器进程会同时监听扩展/内部端口，不能盲取第一个，
    逐个用 /json/version 校验后再返回。
    """
    target = normalize_shop_title(store_name)
    if not target:
        return None
    for item in get_window_title_port_map():
        title = normalize_shop_title(item.get("MainWindowTitle", ""))
        if not title or target not in title:
            continue
        ports = [int(p) for p in str(item.get("Port", "")).split(",") if p.strip().isdigit()]
        for port in ports:
            if is_cdp_port(port):
                return port
    return None


def get_window_title_by_port(port: int) -> str:
    """按调试端口反查店铺窗口标题"""
    target_port = str(port)
    for item in get_window_title_port_map():
        ports = [p.strip() for p in str(item.get("Port", "")).split(",") if p.strip().isdigit()]
        if target_port in ports:
            return (item.get("MainWindowTitle") or "").strip()
    return ""


def ensure_shop_title_matches(expected_shop: str, port: int,
                              max_retries: int = ZINIAO_TITLE_CHECK_RETRIES,
                              interval: int = ZINIAO_TITLE_CHECK_INTERVAL):
    """店铺启动后循环校验窗口标题，防止串店/加载未完成"""
    expected = (expected_shop or "").strip()
    if not expected:
        raise Exception("店铺名称不能为空")
    last_title = ""
    for _ in range(max_retries):
        last_title = get_window_title_by_port(port)
        if last_title:
            norm_actual = normalize_shop_title(last_title)
            norm_expected = normalize_shop_title(expected)
            # 窗口标题可能是 "Easyplay子账号" 而期望是 "Easyplay"，做包含匹配防串店
            if norm_actual and (norm_actual == norm_expected or norm_expected in norm_actual):
                logger.info(f"店铺校验通过：期望={expected} 当前={last_title}")
                return
        time.sleep(interval)
    raise Exception(f"店铺校验失败：期望店铺={expected}，当前窗口标题={last_title or '空'}，端口={port}")


# ============================================================
# 六、CDP 附着浏览器
# ============================================================
def open_page_via_cdp(cdp_url: str):
    """
    通过 CDP 调试地址附着已启动的紫鸟店铺浏览器
    优先复用现有普通标签页，无则新建空白标签页
    :param cdp_url: CDP 调试地址 http://127.0.0.1:端口
    :return: tuple(sync_playwright.Playwright, Page)
    """
    playwright = sync_playwright().start()
    try:
        browser = playwright.chromium.connect_over_cdp(cdp_url)
        ctx = None
        for _ in range(CDP_CTX_WAIT_RETRIES):
            if browser.contexts:
                ctx = browser.contexts[0]
                break
            time.sleep(1)
        if not ctx:
            raise Exception("无浏览器上下文")

        page = None
        # 优先复用非扩展、非空白的普通标签页
        for p in ctx.pages:
            if not p.url.startswith("chrome-extension://") and p.url != "about:blank":
                page = p
                break
        # 无可用标签页，新建空白页
        if not page:
            logger.info("无可用标签页，创建新标签页")
            page = ctx.new_page()

        logger.info(f"选中页面：{page.url}")
        return playwright, page
    except Exception:
        playwright.stop()
        raise


# ============================================================
# 七、对外唯一顶层入口
# ============================================================
def get_store_debug_port(shop_name: str, auth_config=None) -> int:
    """
    按店铺获取 CDP 调试端口：优先复用已打开店铺，无则通过紫鸟 API 全新启动
    :param shop_name: 目标店铺名称（如 Easyplay）
    :param auth_config: 多账号独立授权配置（可选，单账号使用全局 config）
    :return: CDP 调试端口 int
    """
    target = (shop_name or ZINIAO_LOCAL_SHOP_NAME or "").strip()
    if not target:
        raise Exception("店铺名称不能为空")

    # 第一步：尝试复用本地已打开店铺
    port = get_store_debugging_port_by_title(target)
    if port:
        logger.info(f"检测到已打开店铺，准备复用：{target}")
        ensure_shop_title_matches(target, port)
        return int(port)

    # 第二步：全新启动店铺
    api_url = ensure_webdriver_ready(auth_config=auth_config)
    shops = get_browser_list(api_url, auth_config=auth_config)
    shop = select_target_browser(shops, shop_name)
    debug_port = start_browser(shop["browserOauth"], api_url, auth_config=auth_config)
    logger.info(f"店铺已返回调试端口：{debug_port}")
    # 窗口标题校验用紫鸟实际店铺名（如 Easyplay子账号），而非传入别名（如 Easyplay）
    actual_name = shop.get("browserName") or target
    ensure_shop_title_matches(actual_name, debug_port)
    logger.info(f"已启动店铺：{actual_name}")
    return int(debug_port)


def get_store_debug_port_via_common(shop_name: str, platform: str = "amazon") -> int:
    """
    新链路：用 ziniao_common 启动/复用店铺，只返回 CDP 调试端口（不 attach 页面）

    失败时会先核对 ziniao-common 版本，落后于 requirements.txt 就自动升级并重试一次。
    """
    return retry_after_upgrade(
        _open_shop_and_get_port, shop_name, platform, packages=["ziniao-common"]
    )


def _open_shop_and_get_port(shop_name: str, platform: str = "amazon") -> int:
    """
    与 connect_ziniao_and_get_page 的差异：只做「实例就绪 → 登录 → 匹配店铺 →
    启动/复用店铺」，不附着页面、退出时也不关店（session 的 close 会 stop_shop）。
    阶段二/三是长流程，需要自己持有 playwright 连接反复切页，因此这里只借启动能力。
    """
    from ziniao_common import load_settings
    from ziniao_common.bootstrap import build_api, build_process
    from ziniao_common.clients.client_launcher import ZiniaoClientLauncher
    from ziniao_common.services.session import select_shop

    if not (shop_name or "").strip():
        raise Exception("店铺名称不能为空")

    settings = load_settings()
    if not (settings.company or "").strip():
        settings.company = ZINIAO_COMPANY
    # 阶段二/三只需要端口，不做目标页强校验
    settings.target_url = ""
    settings.login_goto_target = False

    process = build_process(settings)
    api = build_api(settings)
    launcher = ZiniaoClientLauncher(
        api,
        process,
        api_url=settings.api_url,
        dual_user=settings.dual_user_mode,
        launch_mode=settings.launch_mode,
    )

    api.base_url = launcher.ensure_ready()
    api.apply_auth()
    shop = select_shop(api.list_shops(), shop_name)

    # 已运行店铺优先复用，避免重复启店（重复启店会把别人正在用的窗口关掉）
    port = api.running_debug_port(shop.oauth, shop.browser_id)
    if not port:
        port = process.port_by_title(shop.name)
    if port:
        logger.info(f"ziniao_common 复用已运行店铺 {shop.name}，调试端口：{port}")
        return int(port)

    port = api.start_shop(shop.oauth, browser_id=shop.browser_id or None)
    ensure_shop_title_matches(shop.name, port)
    logger.info(f"ziniao_common 已启动店铺 {shop.name}，调试端口：{port}")
    return int(port)


class _CommonPageSession:
    """把 ziniao_common 的上下文管理器适配成旧的 (playwright, page) 契约。

    调用方结尾统一调 pw.stop()，这里映射为关闭上下文：
    释放 CDP 连接与 Playwright 驱动，不关闭店铺窗口（仍可复用）。
    """

    def __init__(self, stack, page):
        self._stack = stack
        self._page = page

    def stop(self):
        try:
            self._stack.close()
        except Exception as e:
            logger.warning(f"关闭 ziniao_common 会话失败：{e}")


def _connect_via_common(shop_name: str, platform: str = "amazon"):
    """
    新链路：ziniao_common 一站式启动（实例复用/端口顺延/弹窗守卫 → 登录护航 → CDP 附着）

    失败时会先核对 ziniao-common 版本，落后于 requirements.txt 就自动升级并重试一次。
    :return: tuple(_CommonPageSession, Page)
    """
    return retry_after_upgrade(
        _open_common_session, shop_name, platform, packages=["ziniao-common"]
    )


def _open_common_session(shop_name: str, platform: str = "amazon"):
    from contextlib import ExitStack

    from ziniao_common import connect_ziniao_and_get_page, load_settings

    settings = load_settings()
    if not (settings.company or "").strip():
        # 项目 .env 未配置 ZINIAO_COMPANY，库默认空串（空公司名取不到店铺）
        settings.company = ZINIAO_COMPANY
    stack = ExitStack()
    page = stack.enter_context(
        connect_ziniao_and_get_page(shop_name, settings=settings, platform=platform)
    )
    logger.info(f"ziniao_common 已接管启动：{shop_name} → {getattr(page, 'url', '')}")
    return _CommonPageSession(stack, page), page


def connect_ziniu_and_get_page(shop_name: str, auth_config=None, platform: str = "amazon"):
    """
    模块对外唯一调用入口：新链路（ziniao_common）优先，失败回退旧链路
    :param shop_name: 目标店铺名称
    :param auth_config: 多账号独立授权配置（可选，单账号使用全局 config）
    :param platform: 平台名，默认 amazon
    :return: tuple(Playwright 兼容对象, Page) 业务结束后需手动 stop
    """
    try:
        return _connect_via_common(shop_name, platform=platform)
    except Exception as e:
        logger.warning(
            f"ziniao_common 启动链路不可用（{type(e).__name__}: {e}），回退旧链路启动 {shop_name}"
        )
    port = get_store_debug_port(shop_name, auth_config=auth_config)
    return open_page_via_cdp(f"http://127.0.0.1:{port}")


# ============================================================
# 八、兼容旧接口（供 entry.py / main.py 使用）
# ============================================================
class ZiniaoClient:
    """紫鸟 WebDriver 客户端（旧接口，基于 api_call 实现）"""

    def __init__(self, auth_config=None):
        self.auth_config = auth_config or {}
        self.api_url = None
        self._init_api()

    def _init_api(self):
        """自动检测紫鸟 WebDriver 端口"""
        url = discover_existing_api_url(auth_config=self.auth_config)
        if url:
            self.api_url = url
            return
        raise RuntimeError("紫鸟 WebDriver 未运行，请先启动紫鸟 (port 9515)")

    def get_browser_list(self):
        """获取店铺列表，返回 [(browserOauth, browserName, platform_name), ...]"""
        browsers = get_browser_list(self.api_url, auth_config=self.auth_config)
        return [
            (b["browserOauth"], b["browserName"], b.get("platform_name", "?"))
            for b in browsers
        ]

    def start_browser(self, browser_oauth):
        """启动指定店铺，返回 (debuggingPort, core_version)"""
        port = start_browser(browser_oauth, self.api_url, auth_config=self.auth_config)
        return port, "?"


def find_and_start_shop(target_name=None, auth_config=None):
    """
    找到店铺并启动（旧接口，供 entry.start_store 使用）
    :return: (browser_name, debugging_port, client)
    """
    client = ZiniaoClient(auth_config=auth_config)
    browsers = client.get_browser_list()

    if not browsers:
        raise RuntimeError("没有可用的店铺")

    if target_name:
        candidates = [b for b in browsers if target_name.lower() in b[1].lower()]
        if not candidates:
            raise RuntimeError(f"未找到包含 '{target_name}' 的店铺")
        target = candidates[0]
    else:
        target = browsers[0]

    oauth, name, platform = target
    print(f"启动店铺: {name} | {platform}")
    port, core_ver = client.start_browser(oauth)
    print(f"  ✅ 已启动 | DevTools 端口: {port} | 内核: {core_ver}")
    return name, port, client


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(name)s] %(message)s")
    shop = input("请输入店铺名称（回车使用默认）：").strip()
    pw, pg = connect_ziniu_and_get_page(shop)
    print(f"连接成功，当前页面：{pg.url}")
    pw.stop()
