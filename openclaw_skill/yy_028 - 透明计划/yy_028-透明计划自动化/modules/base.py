"""模块基类 - 提供模块公共方法"""

import asyncio
import json
import os
from typing import List, Dict, Optional
from urllib.parse import urlparse
from playwright.async_api import Page

from core.browser import BrowserManager
from config.settings import TRANSPARENCY, ZINIAO

TRANSPARENCY_HOST = "transparency.amazon.com"


def _page_url_matches(url: str, target_url: str = "") -> bool:
    """判断标签页 URL 是否属于透明计划站（给定 target_url 时再校验路由）

    - 域名必须是 transparency.amazon.com，避免把卖家后台（sellercentral 的
      manage/promotions 等）凭正文关键词误判成透明计划页面；
    - 路由用包含比较，兼容站点追加语言前缀/查询参数（如 /en_US/v2/opr/upload）。
    """
    try:
        parsed = urlparse(url or "")
    except Exception:
        return False
    if (parsed.hostname or "").lower() != TRANSPARENCY_HOST:
        return False
    if not target_url:
        return True
    target_path = urlparse(target_url).path.rstrip("/").lower()
    if not target_path:
        return True
    return target_path in parsed.path.lower()


class BaseTransparencyModule:
    """透明计划模块基类"""

    def __init__(self, browser: BrowserManager):
        self.browser = browser
        self.page: Page = browser.page

    async def navigate_to(self, url: str):
        """导航到指定页面（紫鸟扩展可能劫持首次导航，最多重试 3 次）"""
        print(f"[导航] 打开: {url}")
        for attempt in range(3):
            try:
                await self.page.goto(url, wait_until="domcontentloaded", timeout=30000)
                break
            except Exception as e:
                # SPA/扩展可能触发 ERR_ABORTED（导航被重定向/替换），不视为致命错误
                print(f"[导航] 第{attempt+1}次加载中断（{type(e).__name__}）: {str(e)[:100]}")
                await self.browser.wait(2)
        await self.browser.wait(2)
        print(f"[导航] 当前页面: {self.page.url[:120]}")

    async def wait_for_completion(self, timeout: int = 300, check_interval: int = 20):
        """等待透明计划网站 Job 完成

        页面会自动刷新，等待状态从 InProgress 变为 Completed 或 Failed
        """
        elapsed = 0
        while elapsed < timeout:
            await self.browser.wait(check_interval)
            elapsed += check_interval
            print(f"[等待] 已等待 {elapsed}s...")

            status = await self._read_job_status()
            if status == "completed":
                print("[完成] Job 状态: Completed")
                return True
            if status == "failed":
                print("[失败] Job 状态: Failed，需人工介入")
                return False

        print(f"[超时] 等待 {timeout}s 后仍未完成")
        return False

    async def _read_job_status(self) -> Optional[str]:
        """读取 Job history 区域状态，返回 completed / failed / None（进行中或无法识别）

        优先在包含 "Job history" 的容器内查找，避免页面其他区域误匹配。
        """
        # 方式1：定位 Job history 容器后在其范围内查状态
        try:
            job_history = self.page.get_by_text("Job history", exact=False)
            if await job_history.count() > 0:
                container = job_history.last.locator("xpath=ancestor::div[1]")
                if await container.count() > 0:
                    if await container.get_by_text("Completed", exact=True).count() > 0:
                        return "completed"
                    if await container.get_by_text("Failed", exact=True).count() > 0:
                        return "failed"
        except Exception:
            pass

        # 方式2：全局精确文本兜底
        try:
            if await self.page.get_by_text("Completed", exact=True).count() > 0:
                return "completed"
            if await self.page.get_by_text("Failed", exact=True).count() > 0:
                return "failed"
        except Exception:
            pass
        return None

    async def upload_file(self, file_path: str, js_selector: str = None) -> bool:
        """上传文件

        优先直接定位 file input（Playwright 可穿透 open shadow DOM）赋值；
        其次点击 shadow DOM 中的 #select-file 按钮并用 file_chooser 拦截选择框；
        再次用给定 JS 选择器点击按钮（多层 shadow DOM 时 Playwright CSS 无法穿透）；
        最后兜底 PyAutoGUI 系统级上传（点击按钮 -> 弹窗输入路径 -> Enter -> ESC 关闭弹窗）。

        Args:
            file_path: 待上传文件路径
            js_selector: 可选 JS 表达式，返回待点击的按钮元素（如
                document.querySelector(...).shadowRoot.querySelector("button")）

        透明计划网站上按钮元素（已实测确认）：
            JS:   ...kat-file-upload.shadowRoot.querySelector("#select-file").shadowRoot.querySelector("button")
            XPath: //*[@id="select-file"]//button
        """
        print(f"[上传] 文件: {file_path}")

        # 方式1：直接定位 file input 赋值（不弹系统对话框），未成功重试5次
        # 上传按钮在"导入商品"弹窗内，弹窗加载需时间 -> 先等弹窗稳定；
        # 优先在弹窗容器（#import-wrapper / .el-dialog）内定位 input，找不到再兜底 page 级。
        max_retries = 5
        await self.browser.wait(1)  # 让弹窗/控件先渲染
        for attempt in range(1, max_retries + 1):
            # 候选作用域：弹窗容器优先（上传按钮在弹窗内），page 级兜底兼容无弹窗场景
            scoped_selectors = [
                '#import-wrapper input[type="file"]',
                '.el-dialog input[type="file"]',
                'input[type="file"]',
            ]
            file_input = None
            for sel in scoped_selectors:
                try:
                    loc = self.page.locator(sel)
                    if await loc.count() > 0:
                        file_input = loc.first
                        print(f"[上传] 命中 file input 选择器: {sel}")
                        break
                except Exception as e:
                    print(f"[上传] 探测选择器 {sel} 异常: {e}")
            if file_input is None:
                if attempt == 1:
                    print(f"[上传] 未找到 file input（第{attempt}次，弹窗可能未稳定）")
                else:
                    print(f"[上传] file input 仍未出现，重试 {attempt}/{max_retries}")
                await self.browser.wait(1)
                continue
            try:
                await file_input.set_input_files(file_path)
                await self.browser.wait(1)
                print(f"[上传] 第{attempt}次 file input 直接赋值成功")
                return True
            except Exception as e:
                print(f"[上传] 第{attempt}次直接赋值失败: {e}")
                await self.browser.wait(0.8)
        print(f"[上传] file input 直接赋值重试 {max_retries} 次均失败")

        # 方式2：点击 #select-file 按钮（shadow DOM），用 file_chooser 拦截文件选择框
        try:
            async with self.page.expect_file_chooser(timeout=10000) as fc_info:
                await self._click_file_select_button()
            file_chooser = await fc_info.value
            await file_chooser.set_files(file_path)
            await self.browser.wait(1)
            print("[上传] 已通过 file_chooser 拦截上传")
            return True
        except Exception as e:
            print(f"[上传] file_chooser 拦截失败: {e}")

        # 方式3：用给定 JS 选择器点击（多层 shadow DOM），先尝试 file_chooser 拦截，
        # 拦截失败再走 PyAutoGUI 系统级上传（弹窗 -> 输入路径 -> Enter -> ESC）
        if js_selector:
            try:
                async with self.page.expect_file_chooser(timeout=10000) as fc_info:
                    await self.page.evaluate(
                        f"(() => {{ const el = {js_selector}; if (el) {{ el.click(); return true; }} return false; }})()"
                    )
                file_chooser = await fc_info.value
                await file_chooser.set_files(file_path)
                await self.browser.wait(1)
                print("[上传] 已通过 JS 选择器 + file_chooser 拦截上传")
                return True
            except Exception as e:
                print(f"[上传] JS 选择器 file_chooser 拦截失败，转系统对话框: {e}")
            try:
                clicked = await self.page.evaluate(
                    f"(() => {{ const el = {js_selector}; if (el) {{ el.click(); return true; }} return false; }})()"
                )
                if clicked:
                    print("[上传] 已通过 JS 选择器点击上传按钮")
                    await self.browser.wait(1)
                    return await self._upload_via_system_dialog(file_path)
            except Exception as e2:
                print(f"[上传] JS 选择器点击失败: {e2}")

        # 方式4：兜底点击文本按钮
        for label in ("Upload file", "Upload"):
            upload_btn = self.page.get_by_text(label, exact=True)
            if await upload_btn.count() > 0:
                await upload_btn.first.click()
                await self.browser.wait(1)
        print("[上传] 未找到可编程上传控件；若弹出系统对话框，请人工选择或启用 PyAutoGUI 自动上传")
        return False

    async def _upload_via_system_dialog(self, file_path: str) -> bool:
        """系统级上传兜底：弹窗已打开，用 PyAutoGUI 输入路径并回车，随后 ESC 关闭弹窗"""
        try:
            import pyautogui
            import time
            time.sleep(1.5)
            # 输入完整路径并回车
            pyautogui.write(str(file_path), interval=0.02)
            time.sleep(0.5)
            pyautogui.press("enter")
            await self.browser.wait(3)
            # 关闭可能残留的弹窗（部分浏览器上传完成后仍停留在选择框）
            pyautogui.press("esc")
            await self.browser.wait(1)
            print("[上传] 已通过 PyAutoGUI 系统级上传")
            return True
        except Exception as e:
            print(f"[上传] PyAutoGUI 上传失败: {e}")
            return False

    async def _click_file_select_button(self) -> bool:
        """点击透明计划网站上传按钮（支持 shadow DOM）"""
        # CSS 选择器可穿透 open shadow root（优先）
        css_selectors = [
            "#select-file button",
            "kat-file-upload button",
            "kat-file-upload #select-file",
        ]
        for sel in css_selectors:
            try:
                loc = self.page.locator(sel)
                if await loc.count() > 0:
                    await loc.first.click()
                    return True
            except Exception:
                continue

        # XPath（需已展开 shadow DOM 或由浏览器自动降级）
        try:
            loc = self.page.locator('xpath=//*[@id="select-file"]//button')
            if await loc.count() > 0:
                await loc.first.click()
                return True
        except Exception:
            pass

        raise RuntimeError("未找到文件选择按钮 (#select-file)")

    async def select_spreadsheet_option(self):
        """选择 Spreadsheet template 选项"""
        spreadsheet = self.page.locator("text=Spreadsheet template")
        if await spreadsheet.count() > 0:
            await spreadsheet.click()
            await self.browser.wait(1)

    async def click_upload(self):
        """点击 Upload 按钮（精确定位 kat-button 文本为 Upload 的按钮）

        页面存在多处 "Upload" 文本（Upload failed./Date uploaded/Upload file 等），
        用 shadow DOM 遍历精确匹配。
        """
        js = r"""
        () => {
            const btns = document.querySelectorAll("#root kat-button");
            for (const b of btns) {
                const sr = b.shadowRoot;
                if (!sr) continue;
                const target = sr.querySelector("button > div.content") ||
                               sr.querySelector("button");
                if (target && (target.innerText || "").trim() === "Upload") {
                    target.click();
                    return true;
                }
            }
            return false;
        }
        """
        try:
            if await self.page.evaluate(js):
                print("[上传] 已点击 Upload 按钮")
                await self.browser.wait(1)
                return
        except Exception:
            pass
        # 兜底：精确文本按钮
        upload_btn = self.page.get_by_text("Upload", exact=True)
        if await upload_btn.count() > 0:
            await upload_btn.first.click()
            print("[上传] 已点击 Upload（文本按钮）")
            await self.browser.wait(1)

    async def click_download_products(self):
        """点击 Download products 按钮"""
        download_btn = self.page.locator("text=Download products")
        if await download_btn.count() > 0:
            await download_btn.click()
            print("[下载] 正在下载透明计划产品列表...")
            await self.browser.wait(5)

    async def switch_to_store(self, store_name: str = None):
        """切换到指定店铺（紫鸟浏览器多店铺场景）"""
        if store_name:
            print(f"[店铺] 切换到: {store_name}")
            # 店铺选择逻辑依赖 config.json 的 ziniao.stores 端口映射：
            # main.py 会在连接前按店铺解析 CDP 端口（settings.resolve_cdp_port）。
            # 若同一浏览器多窗口，需在此通过 window/target 句柄切换。
            await self.browser.wait(1)

    async def ensure_amazon_logged_in(self, target_url: str, timeout: int = 600) -> bool:
        """确保透明计划站（Amazon）已登录

        打开 target_url；若被重定向到 Amazon 登录页，说明当前浏览器未登录该店铺的
        亚马逊账号。此时先尝试自动点击已记住的账号/继续按钮；仍无法登录则打印提示，
        请人工在弹出的有头浏览器里完成登录（含 MFA），登录完成后脚本自动继续。

        注意：整个过程保持紫鸟浏览器连接不中断，登录成功后登录态由紫鸟客户端保存，
        下次启动店铺窗口时无需重新登录。

        Args:
            target_url: 目标页面（如 enrollment/upload 或 products/manage）
            timeout: 等待人工登录的最大秒数

        Returns:
            True 表示已登录并回到目标页
        """
        print(f"\n[亚马逊] 打开: {target_url}")
        await self.navigate_to(target_url)

        # 若被重定向到登录页，尝试自动点击登录（紫鸟已记住账号时可免密进入）
        if self._is_signin_page():
            print("[亚马逊] 检测到登录页，尝试自动登录...")
            auto = await self._try_auto_login()
            if auto:
                print("[亚马逊] 自动登录成功")
            else:
                print("[亚马逊] 无法自动登录，请在紫鸟窗口手动登录该店铺的亚马逊账号（含 MFA/验证码）")

        # 轮询等待登录完成（遍历所有标签页，用户在任一标签页完成登录均可识别）
        elapsed = 0
        interval = 5
        last_nav = 0
        while elapsed < timeout:
            target_page = await self._find_transparency_page(target_url)
            if target_page:
                if target_page is not self.page:
                    print(f"[窗口] 切换到已登录标签页: {(await target_page.title())[:40]}")
                    self.page = target_page
                    self.browser.page = target_page
                # 已登录但停在别的透明计划路由时，重新导航到目标页再继续
                if not _page_url_matches(self.page.url, target_url):
                    print(f"[亚马逊] 已登录但不在目标页（当前: {self.page.url[:120]}），重新打开: {target_url}")
                    await self.navigate_to(target_url)
                if not _page_url_matches(self.page.url, target_url):
                    if _page_url_matches(self.page.url):
                        # 仍在透明计划域名内（可能是站点重定向到其它路由），不再死等
                        print(f"[警告] 当前透明计划路由与目标不一致（目标: {target_url}，"
                              f"实际: {self.page.url[:120]}）")
                    else:
                        print(f"[亚马逊] 导航后未停留在透明计划页面（当前: {self.page.url[:120]}），继续等待")
                        await self.browser.wait(interval)
                        elapsed += interval
                        continue
                print(f"[亚马逊] 已登录，进入透明计划页面: {self.page.url[:120]}")
                await self._save_amazon_cookies()
                await self.dismiss_amazon_tour_popup()
                return True
            # 未检测到透明计划页面：若不在登录页，周期重试打开目标页
            # （紫鸟扩展可能劫持首次导航，导致窗口停在卖家后台等其它地址）
            if not self._is_signin_page() and elapsed - last_nav >= 20:
                print(f"[亚马逊] 未检测到透明计划页面（当前: {self.page.url[:120]}），重试打开目标页")
                await self.navigate_to(target_url)
                last_nav = elapsed
            await self.browser.wait(interval)
            elapsed += interval
            if elapsed % 60 == 0:
                print(f"[亚马逊] 已等待 {elapsed}s，当前页面: {self.page.url[:120]}，请完成登录")
        print(f"[亚马逊] 等待登录超时（{timeout}s），请手动确认后重跑")
        return False

    # ──────── Amazon 新手引导弹窗（偶发遮挡页面）自动关闭 ────────
    async def dismiss_amazon_tour_popup(self, max_attempts: int = 3) -> bool:
        """关闭 Amazon「Discover the new selling experience」新手引导弹窗

        紫鸟打开店铺时，Amazon 卖家后台偶发弹出 30 秒导览弹窗（含 "Later" /
        "Take tour" 按钮），会遮挡页面元素。检测到该弹窗时点击 "Later" 关闭；
        未出现或点击失败均不影响主流程。

        Args:
            max_attempts: 最多检测次数（每次间隔 1s，兼容弹窗延迟渲染）

        Returns:
            True 表示已点击 "Later" 关闭
        """
        for attempt in range(1, max_attempts + 1):
            try:
                pages = list(self.page.context.pages)
            except Exception:
                pages = [self.page]
            for p in pages:
                try:
                    later = p.get_by_text("Later", exact=True)
                    tour = p.get_by_text("Take tour", exact=True)
                    title = p.get_by_text("Discover the new selling experience", exact=False)
                    # 需具备弹窗标题，或 "Later"+"Take tour" 同时出现，才判定为该导览弹窗，
                    # 避免误点页面中其它 "Later" 文案
                    if await title.count() == 0 and (await later.count() == 0 or await tour.count() == 0):
                        continue
                    for i in range(await later.count()):
                        if await later.nth(i).is_visible():
                            await later.nth(i).click()
                            print("[亚马逊] 已点击弹窗「Later」，关闭新手引导弹窗")
                            return True
                except Exception as e:
                    print(f"[亚马逊] 关闭新手引导弹窗异常: {e}")
            if attempt < max_attempts:
                await self.browser.wait(1)
        return False

    async def _find_transparency_page(self, target_url: str = ""):
        """在所有标签页中查找已登录的透明计划页面（跳过登录/验证页）

        只认 transparency.amazon.com 域名下的标签页：卖家后台（如 sellercentral
        的 manage/promotions）正文里也常有 upload/enroll 等词，按正文关键词判定
        会把错误标签页当成透明计划页，导致后续上传全部打在错页上。
        优先返回 URL 命中目标路由（target_url）的标签页，否则返回任一透明计划页。
        """
        try:
            pages = self.page.context.pages
        except Exception:
            return None
        skip = ("signin", "ap/signin", "ap/mfa", "ap/cvf", "ap/otp",
                "ap/signinapproval", "about:blank", "devtools://")
        fallback = None
        for p in pages:
            try:
                url = p.url
            except Exception:
                continue
            if any(k in url.lower() for k in skip):
                continue
            if not _page_url_matches(url):
                continue
            if target_url and _page_url_matches(url, target_url):
                return p
            if fallback is None:
                fallback = p
        return fallback

    async def _save_amazon_cookies(self):
        """登录（含二次验证）完成后抓取新登录态保存到本地，供后续复用"""
        try:
            cookies = await self.page.context.cookies("https://www.amazon.com")
            if not cookies:
                return
            base = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "output_2")
            path = os.path.abspath(os.path.join(base, "amazon_cookies.json"))
            os.makedirs(base, exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                json.dump(cookies, f, ensure_ascii=False, indent=2)
            print(f"[登录态] 已保存新的亚马逊登录态: {path}（{len(cookies)} 个 cookie）")
        except Exception as e:
            print(f"[登录态] 保存 cookie 失败: {e}")

    def _is_signin_page(self) -> bool:
        """判断当前页面是否为亚马逊登录/二次验证页"""
        url = self.page.url.lower()
        return any(k in url for k in (
            "signin", "ap/signin", "ap/cvf", "ap/signinapproval",
            "ap/mfa", "ap/approachfordevice", "ap/verify", "ap/otp",
        ))

    async def _try_auto_login(self) -> bool:
        """尝试自动登录：优先点击密码提交按钮 #signInSubmit，再尝试文本按钮

        亚马逊登录页按钮：
            document.querySelector("#signInSubmit")   # 密码页提交按钮
        登录后可能还有二次验证（MFA/验证码），由 ensure_amazon_logged_in 轮询等待人工完成。
        """
        # 1) 优先点击 #signInSubmit（若紫鸟已填好密码，点击即提交）
        try:
            btn = self.page.locator("#signInSubmit")
            if await btn.count() > 0:
                await btn.first.click()
                print("[亚马逊] 已点击登录按钮 #signInSubmit")
                await self.browser.wait(3)
                return True
        except Exception:
            pass

        # 2) 兜底：文本按钮
        candidates = ["Sign in", "Continue", "Login"]
        for label in candidates:
            try:
                loc = self.page.get_by_text(label, exact=True)
                if await loc.count() > 0:
                    await loc.first.click()
                    print(f"[亚马逊] 已点击: {label}")
                    await self.browser.wait(2)
                    return True
            except Exception:
                continue
        return False

    async def _is_transparency_page_ready(self) -> bool:
        """判断是否已进入透明计划页面（manage 或 upload 页面均可识别）"""
        try:
            body = await self.page.evaluate("document.body ? document.body.innerText : ''")
        except Exception:
            body = ""
        keywords = ("download products", "product status", "upload", "enroll",
                    "job history", "add products", "transparency")
        return any(k in body.lower() for k in keywords)
