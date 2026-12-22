# -*- coding: utf-8 -*-
"""
领星系统登录模块

职责：
  1. 打开 Listing 页面（commit 模式 + 循环检测，不等待 networkidle）
  2. 检测是否已登录 → 已登录则退登
  3. 登录账号 → 循环等待进入主页
"""
import os
import time
from dotenv import load_dotenv

from config import LINGXING_LISTING_URL
from utils.logger import log_info, log_error, log_warn


class LingxingLogin:

    SELECTORS = {
        "username_input": 'input[placeholder="手机号/用户名/邮箱"]',
        "password_input": 'input[placeholder="密码"]',
        "login_btn": 'button:has-text("登录")',
        # 退登相关
        "user_menu": '[class*="avatar"], .user-info, .el-dropdown',
        "logout_btn": 'span:has-text("退出"), li:has-text("退出"), a:has-text("退出")',
    }

    def __init__(self, page, username: str = None, password: str = None):
        self.page = page
        load_dotenv()
        self.username = username or os.getenv("LX_USERNAME", "")
        self.password = password or os.getenv("LX_PASSWORD", "")
        if not self.username or not self.password:
            log_warn("请在 .env 中设置 LX_USERNAME 和 LX_PASSWORD")

    def is_on_login_page(self) -> bool:
        """检测当前页面是否为登录页（元素优先，URL 兜底）"""
        url = (self.page.url or "").lower()
        # 先检测登录表单元素是否存在（最准确）
        try:
            el = self.page.locator(self.SELECTORS["username_input"]).first
            if el.count() > 0 and el.is_visible():
                return True
        except Exception:
            pass
        # URL 含 /login → 是登录页
        if "/login" in url:
            return True
        # URL 含 /erp/ 且不含 login → 不是登录页
        if "/erp/" in url:
            return False
        return False

    def login(self) -> bool:
        """
        完整登录流程（一次性，不循环）：
          1. goto Listing 页面 → commit 模式
          2. 已登录 → 退登 → 等待进入登录页
          3. 填写账号密码 → 点击登录 → 等待进入 ERP 主页
        """
        log_info("开始登录领星系统...")
        self.page.goto(LINGXING_LISTING_URL, wait_until="commit", timeout=45000)

        # -- 阶段1: 等待页面稳定，判断当前状态 --
        self._wait_page_stable()

        # -- 阶段2: 如果在 ERP 页面 → 退登一次 --
        if self._is_erp_page():
            log_info("已登录，执行退登...")
            self._do_logout()
            # 等待退登完成，进入登录页
            self._wait_for_login_page()

        # -- 阶段3: 在登录页 → 执行登录 --
        if self.is_on_login_page():
            log_info("检测到登录页，执行登录...")
            self._do_login()
            # 登录后处理 bindMobile 弹窗（绑定手机页）
            self._skip_bindmobile()
            # 等待登录完成，进入 ERP 主页
            self._wait_for_erp_page()
        elif self._is_erp_page():
            # 退登后 cookie 仍有效弹回 ERP（或已登录）→ 直接使用
            log_info("已处于 ERP 页面（登录态有效）")
        else:
            log_error(f"未在登录页，当前 URL: {self.page.url[:100]}")
            self._screenshot("not_login_page")
            return False

        # -- 阶段4: 最终检查 --
        if self._is_erp_page():
            log_info("登录成功，已进入系统主页")
            return True

        self._screenshot("login_timeout")
        log_error(f"登录超时，当前 URL: {self.page.url[:100]}")
        return False

    # ========== 页面判断 ==========

    def _is_erp_page(self) -> bool:
        """是否在 ERP 内部页面（已登录状态）"""
        url = (self.page.url or "").lower()
        if "/erp/" in url and "login" not in url:
            return True
        # 检测页面特征：有头像菜单
        try:
            menu = self.page.locator(self.SELECTORS["user_menu"]).first
            if menu.count() > 0 and menu.is_visible():
                return True
        except Exception:
            pass
        return False

    # ========== 等待辅助 ==========

    def _wait_page_stable(self, timeout: int = 10):
        """等待页面 URL 稳定（不再跳转中）"""
        for _ in range(timeout):
            url = (self.page.url or "").lower()
            if "/erp/" in url or "/login" in url:
                return
            time.sleep(1)
        log_warn("页面未在预期时间内稳定")

    def _wait_for_login_page(self, timeout: int = 15):
        """退登后等待进入登录页"""
        log_info("  等待进入登录页...")
        for _ in range(timeout):
            if self.is_on_login_page():
                log_info("  已进入登录页")
                return True
            time.sleep(1)
        log_warn("  超时未进入登录页")
        return False

    def _wait_for_erp_page(self, timeout: int = 20):
        """登录后等待进入 ERP 主页"""
        log_info("  等待进入系统主页...")
        for _ in range(timeout):
            if self._is_erp_page():
                log_info("  已进入主页，等待页面加载...")
                time.sleep(3)
                return True
            time.sleep(1)
        log_warn("  超时未进入主页")
        return False

    # ========== bindMobile 处理 ==========

    def _skip_bindmobile(self, timeout: int = 25):
        """登录后若跳转到 bindMobile（绑定手机号/MFA）页面，点击「跳过，暂不绑定」→「完成登录」继续。
        参考: 索评工具 LoginLingxing.py skip_bindmobile() (2026-08-17 验证有效)
        实测 (2026-08-17 17:10): 跳过按钮点击后页面变「已跳过MFA绑定」，还需再点「完成登录」才进 ERP。
        """
        # 轮询等待：登录提交后可能延迟数秒才跳转 bindMobile 或 ERP
        for _ in range(timeout):
            url = (self.page.url or "").lower()
            if "bindmobile" in url:
                break
            if "/erp/" in url:
                return  # 已进入 ERP，无需处理
            time.sleep(1)
        else:
            return  # 超时未出现 bindMobile，交回主流程

        log_info("检测到 bindMobile 页面，尝试点击「跳过，暂不绑定」...")
        clicked = False
        try:
            clicked = self.page.evaluate(
                """
                () => {
                    const isVisible = (element) => {
                        if (!element) return false;
                        const rect = element.getBoundingClientRect();
                        const style = window.getComputedStyle(element);
                        return rect.width > 0 && rect.height > 0 && style.display !== 'none' && style.visibility !== 'hidden';
                    };
                    const candidates = Array.from(document.querySelectorAll('button, a, span, div'));
                    const target = candidates.find((el) => isVisible(el) && (el.innerText || '').trim().includes('跳过'));
                    if (!target) return false;
                    target.click();
                    return true;
                }
                """
            )
        except Exception as e:
            log_warn(f"  点击跳过按钮异常: {e}")
        if clicked:
            log_info("  已点击跳过按钮，等待页面更新...")
            time.sleep(3)
        else:
            log_info("  未找到跳过按钮（可能已跳过），继续...")

        # 第二步: 点击「完成登录」（跳过后的确认按钮，必点才进 ERP）
        log_info("  尝试点击「完成登录」...")
        done_clicked = False
        try:
            done_clicked = self.page.evaluate(
                """
                () => {
                    const isVisible = (element) => {
                        if (!element) return false;
                        const rect = element.getBoundingClientRect();
                        const style = window.getComputedStyle(element);
                        return rect.width > 0 && rect.height > 0 && style.display !== 'none' && style.visibility !== 'hidden';
                    };
                    const candidates = Array.from(document.querySelectorAll('button, a, span, div'));
                    const target = candidates.find((el) => isVisible(el) && (el.innerText || '').trim().includes('完成登录'));
                    if (!target) return false;
                    target.click();
                    return true;
                }
                """
            )
        except Exception as e:
            log_warn(f"  点击完成登录异常: {e}")
        if done_clicked:
            log_info("  已点击完成登录，等待进入 ERP...")
            for _ in range(timeout):
                url = (self.page.url or "").lower()
                if "/erp/" in url:
                    break
                time.sleep(1)
            log_info(f"  当前 URL: {self.page.url[:100]}")
        else:
            log_info("  未找到完成登录按钮，尝试直接导航到 ERP 首页...")
            try:
                self.page.goto("https://huizhixin.lingxing.com/erp/home", wait_until="commit", timeout=30000)
                time.sleep(3)
            except Exception as e:
                log_warn(f"  导航 ERP 首页异常: {e}")

    # ========== 退登 ==========

    def _do_logout(self):
        """执行退登操作"""
        log_info("  退登: 点击用户菜单...")
        try:
            menu = self.page.locator(self.SELECTORS["user_menu"]).first
            if menu.count() > 0:
                menu.click()
                time.sleep(1)
        except Exception as e:
            log_warn(f"  点击用户菜单失败: {e}")

        log_info("  退登: 点击退出...")
        try:
            btn = self.page.locator(self.SELECTORS["logout_btn"]).first
            if btn.count() > 0:
                btn.click()
                time.sleep(2)
                log_info("  已退登")
                return
        except Exception as e:
            log_warn(f"  点击退出失败: {e}")

        # 回退：直接导航到登录页
        log_info("  退登失败，直接跳转登录页...")
        self.page.goto("https://huizhixin.lingxing.com/login", wait_until="commit", timeout=30000)
        time.sleep(2)

    # ========== 登录操作 ==========

    def _do_login(self):
        """执行登录操作"""
        # Step 0: 点击"账号登录"标签
        self._try_click_tab()

        # Step 1: 填写用户名
        self._fill_input(self.SELECTORS["username_input"], self.username)
        time.sleep(0.5)

        # Step 2: 填写密码
        self._fill_input(self.SELECTORS["password_input"], self.password)
        time.sleep(0.5)

        # Step 3: 点击登录按钮
        self._click(self.SELECTORS["login_btn"])
        log_info("  已提交登录，等待跳转...")

    def _try_click_tab(self):
        """点击"账号登录"标签"""
        try:
            tab = self.page.locator('text="账号登录"').first
            if tab.count() > 0 and tab.is_visible():
                tab.click()
                time.sleep(0.5)
                log_info("  已点击账号登录标签")
        except Exception:
            pass

    def _fill_input(self, selector: str, value: str):
        try:
            el = self.page.locator(selector).first
            if el.count() > 0:
                el.click()
                time.sleep(0.2)
                el.fill("")
                el.fill(value)
        except Exception as e:
            log_error(f"  填写失败 ({selector}): {e}")

    def _click(self, selector: str):
        try:
            el = self.page.locator(selector).first
            if el.count() > 0 and el.is_visible():
                el.click()
        except Exception as e:
            log_error(f"  点击失败 ({selector}): {e}")

    def _screenshot(self, name: str):
        try:
            from config import LOG_DIR
            self.page.screenshot(path=os.path.join(LOG_DIR, f"{name}_{int(time.time())}.png"))
        except Exception:
            pass
