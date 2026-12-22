"""登录管理器 - 领星系统登录

复刻自 yy_029-上传产品图片自动化需求-6.25（upload-product-images/browser/login.py），
该逻辑已在项目中验证可用。核心选择器：
    username_input : input[placeholder="手机号/用户名/邮箱"]
    password_input : input[placeholder="密码"]
    login_btn      : button:has-text("登录")
    user_avatar    : [class*='avatar']
    login_tab      : div.tab_item.active:has-text("账号登录")

流程（commit 模式 + 循环检测）：
    1. 打开领星 Listing 页（wait_until="commit"，只等 HTTP 响应头，不等待 networkidle）
    2. 循环检测页面状态：/erp/ 且非 login → 已登录；在 login 页 → 填账号密码登录
    3. 最多等待 60 秒，超时打印提示（可能存在滑块/短信验证码，需人工处理）

凭据来源（按优先级）：
    1. 构造参数 account/password
    2. config.json -> lingxing.login_account / login_password
    3. 环境变量 LX_USERNAME / LX_PASSWORD

可选增强：优先使用 data/selectors/lingxing_login.json 中的多策略选择器
（复刻自 V12 元素提取器），找不到时回退到内置选择器。
"""

import os

from .browser import BrowserManager
from .selector import load_strategies_from_json, smart_click, smart_fill
from config.settings import LINGXING


class LingxingLogin:
    """领星系统登录管理器（异步版）"""

    SELECTORS = {
        "username_input": 'input[placeholder="手机号/用户名/邮箱"]',
        "password_input": 'input[placeholder="密码"]',
        "login_btn": 'button:has-text("登录")',
        "user_avatar": "[class*='avatar']",
        "login_tab": 'div.tab_item.active:has-text("账号登录")',
    }

    def __init__(self, browser: BrowserManager, account: str = "", password: str = ""):
        self.browser = browser
        self.page = browser.page
        self.account = (
            account
            or LINGXING.get("login_account")
            or os.getenv("LX_USERNAME", "")
        )
        self.password = (
            password
            or LINGXING.get("login_password")
            or os.getenv("LX_PASSWORD", "")
        )
        self.logged_in = False

    async def ensure_logged_in(self, max_wait: int = 60) -> bool:
        """确保已登录领星系统（已登录则直接通过）"""
        if not self.account or not self.password:
            print("[登录] 未配置领星账号/密码（config.json lingxing.login_account 或环境变量 LX_USERNAME），跳过自动登录")
            return False

        print("[登录] 开始检查领星登录状态...")
        try:
            await self.page.goto(LINGXING["listing_url"], wait_until="commit", timeout=45000)
        except Exception as e:
            print(f"[登录] 打开领星页面异常: {e}")

        for _ in range(max_wait):
            try:
                current_url = self.page.url

                # 已进入 ERP 内部页面
                if "/erp/" in current_url and "login" not in current_url.lower():
                    if not await self._is_logged_in():
                        # 仍在登录页（例如跳转未完成）
                        print("[登录] 检测到登录页，执行登录...")
                        await self._do_login()
                        await self.browser.wait(1)
                        continue
                    print("[登录] 已进入领星系统主页")
                    self.logged_in = True
                    return True

                # 在登录页
                if "login" in current_url.lower():
                    if await self._is_logged_in():
                        print("[登录] cookie 已登录，自动进入系统")
                        self.logged_in = True
                        return True
                    print("[登录] 检测到登录页，执行登录...")
                    await self._do_login()
                    await self.browser.wait(1)
                    continue
            except Exception as e:
                print(f"[登录] 状态检测异常: {e}")

            # 页面加载中，等待
            await self.browser.wait(1)

        print("[登录] 登录超时（60 秒），请人工检查（可能存在滑块/短信验证码）")
        return False

    async def login(self) -> bool:
        """兼容旧入口"""
        return await self.ensure_logged_in()

    async def _is_logged_in(self) -> bool:
        """检测是否已登录（在 ERP 内部页面）"""
        url = self.page.url
        if "/erp/" not in url or "login" in url.lower():
            return False
        try:
            el = self.page.locator(self.SELECTORS["user_avatar"]).first
            if await el.count() > 0 and await el.is_visible():
                return True
            # 有些页面没有头像但有其他 ERP 特征
            if "listing" in url or "dashboard" in url:
                return True
        except Exception:
            if "listing" in url or "dashboard" in url:
                return True
        return False

    async def _do_login(self):
        """执行登录操作：账号登录 tab -> 用户名 -> 密码 -> 登录"""
        # 1) 账号登录 tab（优先使用 JSON 多策略）
        strategies = self._load_strategies(0)
        if strategies:
            if not await smart_click(self.page, strategies):
                await self._click("login_tab")
        else:
            await self._click("login_tab")
        await self.browser.wait(1)

        # 2) 用户名
        strategies = self._load_strategies(1)
        if strategies:
            if not await smart_fill(self.page, strategies, self.account):
                await self._fill("username_input", self.account)
        else:
            await self._fill("username_input", self.account)
        await self.browser.wait(0.5)

        # 3) 密码
        strategies = self._load_strategies(2)
        if strategies:
            if not await smart_fill(self.page, strategies, self.password):
                await self._fill("password_input", self.password)
        else:
            await self._fill("password_input", self.password)
        await self.browser.wait(0.5)

        # 4) 登录按钮
        strategies = self._load_strategies(3)
        if strategies:
            if not await smart_click(self.page, strategies):
                await self._click("login_btn")
        else:
            await self._click("login_btn")

    def _load_strategies(self, step_index: int):
        """从 data/selectors/lingxing_login.json 加载指定步骤策略"""
        from config.settings import DATA_DIR
        return load_strategies_from_json(str(DATA_DIR / "selectors" / "lingxing_login.json"), step_index)

    async def _fill(self, key: str, value: str):
        sel = self.SELECTORS.get(key)
        if not sel:
            return
        try:
            el = self.page.locator(sel).first
            if await el.count() > 0:
                await el.fill("")
                await el.fill(value)
        except Exception as e:
            print(f"[登录] 填写 {key} 异常: {e}")

    async def _click(self, key: str):
        sel = self.SELECTORS.get(key)
        if not sel:
            return
        try:
            el = self.page.locator(sel).first
            if await el.count() > 0:
                await el.click()
        except Exception as e:
            print(f"[登录] 点击 {key} 异常: {e}")
