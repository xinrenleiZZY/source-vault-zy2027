"""板块C：透明标签手动同步自动化（店铺维度管理）— 阶段二

流程（A-透明标签手动同步自动化需求-店铺维度管理）：
1. 检测紫鸟是否打开，打开紫鸟，进入店铺（由 main.py 按店铺解析 CDP 端口完成）
2. 进入 https://transparency.amazon.com/v2/products/manage
3. 点击下载按钮（shadow DOM 定位），下载产品表
4. 下载文件通常保存在 %APPDATA%\\ziniaobrowserdatas\\ziniao browser\\{店铺名}，
   拷贝到 data/output_2 目录（阶段二产物）
5. 下载文件含字段：Brand / Product Name / Product Status / GTIN / SKU / ASIN
6. 复制阶段一对应店铺的「导入透明计划商品-店铺+日期」文件（data/output 最新版），
   按下载数据二次清洗和更新 Product Status：
       Enrolled / OPR Pending            -> Enrolled
       OPR Scheduled for + 日期          -> In OPR
       Protected                         -> Protected（不变）
   更新后的文件保存到 data/output_2
7. 回到领星 https://huizhixin.lingxing.com/erp/transparencyManage，
   复用阶段一「导入商品」逻辑上传新文件，即完成阶段二

支持：
- 单店铺手动执行
- 多店铺全量同步（8个店铺）

需求文档：A-透明标签手动同步自动化需求-店铺维度管理.docx
"""

import os
import shutil
import asyncio
from datetime import datetime
from typing import Callable, Dict, List, Optional

from core.browser import BrowserManager
from core.state_store import StateStore
from modules.base import BaseTransparencyModule
from api.lingxing_api import LingXingAPI
from utils.excel_util import (
    generate_import_filename,
    generate_output_filename,
    parse_transparency_file,
    create_import_excel,
    export_errors_excel,
)
from config.settings import LINGXING, TRANSPARENCY, OUTPUT_2_DIR, ZINIAO
from config.store_mapping import SYNC_STORES, get_lingxing_account


class SyncTransparencyModule(BaseTransparencyModule):
    """透明标签手动同步自动化模块（阶段二：店铺维度管理）"""

    def __init__(self, browser: BrowserManager, lingxing_api: LingXingAPI = None,
                 state: StateStore = None, dry_run: bool = False):
        super().__init__(browser)
        self.lingxing = lingxing_api
        self.state = state or StateStore()
        self.dry_run = dry_run  # True=只演练不真实导入（步骤7 到导入弹窗即停）
        # 各店铺最近一次领星导入失败回执（error_list），供飞书卡片表格通知使用
        self.import_error_rows: Dict[str, list] = {}

    # ──────── 步骤1-4：下载产品列表 ────────
    async def download_products(self, store_name: str) -> Optional[str]:
        """从透明计划网站下载产品列表，并拷贝到 data/output_2

        Args:
            store_name: 店铺名

        Returns:
            拷贝后的文件路径，None 表示失败
        """
        print(f"\n===== [下载产品列表] 店铺: {store_name} =====")

        # 打开管理页并确保已登录（若跳转登录页：先尝试自动点击登录，再等待人工登录）
        await self.ensure_amazon_logged_in(TRANSPARENCY["manage_url"])
        await self.browser.wait(2)

        # 点击下载按钮并监听下载事件。
        # CDP 连接模式下 Playwright 接管浏览器下载，文件被捕获到临时目录
        # （而非紫鸟店铺下载目录），故直接通过 download 事件获取文件。
        try:
            async with self.page.expect_download(timeout=90000) as dl_info:
                clicked = await self._click_download_button()
                if not clicked:
                    print("[下载] 未找到 Download products 按钮，尝试点击文本按钮")
                    await self.click_download_products()
            download = await dl_info.value
            tmp_path = await download.path()
            if not tmp_path or not os.path.exists(tmp_path):
                print(f"[下载] 未获取到下载文件: {download.suggested_filename}")
                return None
            os.makedirs(OUTPUT_2_DIR, exist_ok=True)
            dst = self._safe_copy(tmp_path, "TransparencyProducts", store_name)
            if not dst:
                print("[下载] 目标文件被占用，未能保存下载文件")
                return None
            print(f"[下载] 已下载 {download.suggested_filename} → {dst}")
            return dst
        except Exception as e:
            print(f"[下载] 下载监听失败: {e}")

        # 兜底：检查紫鸟店铺下载目录的新文件
        download_dir = self._find_ziniao_download_dir(store_name)
        if download_dir:
            before = set(self._list_xlsx(download_dir))
        else:
            before = set()

        if not download_dir:
            print(f"[下载] 未定位到紫鸟下载目录: {ZINIAO['download_dir_base']}")
            return None

        # 查找新出现的 xlsx（优先级：TransparencyProducts > 最新）
        downloaded = self._find_newest_xlsx(download_dir, before)
        if not downloaded:
            print(f"[下载] 目录 {download_dir} 中未发现新下载文件")
            return None

        os.makedirs(OUTPUT_2_DIR, exist_ok=True)
        dst = self._safe_copy(downloaded, "TransparencyProducts", store_name)
        if not dst:
            print(f"[下载] 目录 {download_dir} 中新文件保存失败（可能被占用）")
            return None
        print(f"[下载] 文件已拷贝到阶段二目录: {dst}")
        return dst

    # ──────── 下载文件安全拷贝：目标被占用（如 WPS/Excel 打开）时追加时间戳换名 ────────
    def _safe_copy(self, src_path: str, prefix: str, store_name: str,
                   max_attempts: int = 3) -> Optional[str]:
        """拷贝 src_path 到 output_2，目标同名文件若被占用则自动换时间戳新名

        Args:
            src_path: 源文件（下载临时文件或紫鸟下载目录中的文件）
            prefix: 文件名前缀（如 "TransparencyProducts"）
            store_name: 店铺名
            max_attempts: 重试次数

        Returns:
            拷贝后的目标路径；全部失败返回 None
        """
        dst = generate_output_filename(prefix, store_name, output_dir=OUTPUT_2_DIR)
        for attempt in range(max_attempts):
            try:
                shutil.copy2(src_path, dst)
                return dst
            except (PermissionError, OSError):
                # 目标被其他程序占用（WPS/Excel 打开），换时间戳新名重试
                base, ext = os.path.splitext(dst)
                dst = f"{base}-{datetime.now().strftime('%H%M%S')}{ext}"
                continue
        return None

    # ──────── 步骤5-6：解析下载表并映射生成导入文件（与阶段一独立） ────────
    def build_import_file(self, downloaded_file: str, store_name: str) -> Optional[str]:
        """解析下载表，映射写入「导入透明计划商品模板」，生成新的导入文件

        阶段二与阶段一完全独立，不依赖阶段一产物：

        1) 下载表解析（含状态清洗）：
             Enrolled / OPR Pending            -> Enrolled
             OPR Scheduled for + 日期          -> In OPR
             Protected                         -> Protected（不变）
        2) 映射写入模板「导入透明计划商品模板.xlsx」，命名
           「导入透明计划商品-{店铺}-{日期}.xlsx」保存到 data/output_2：
             来源信息匹配(店铺映射领星账号) -> *透明计划账号
             Brand                          -> 品牌名
             Product Name                   -> *标题
             Product Status                 -> 状态
             ASIN                           -> ASIN
             GTIN                           -> *GTIN
             *标签类型                      -> 默认 Label4
             MSKU / FNSKU                   -> 不填

        Args:
            downloaded_file: 透明计划网站下载的产品表路径
            store_name: 店铺名

        Returns:
            生成的导入文件路径，None 表示失败
        """
        print(f"\n===== [生成导入文件] 店铺: {store_name} =====")

        # 1) 解析下载表（parse_transparency_file 已应用状态清洗规则）
        products = parse_transparency_file(downloaded_file)
        if not products:
            print("[解析] 下载表解析后无有效产品数据")
            self.state.add_error(store_name, "", "parse", "下载表解析后无有效产品数据")
            return None
        print(f"[解析] 下载表 {len(products)} 个产品（状态已清洗）")

        # 2) 映射写入模板 → data/output_2/导入透明计划商品-{店铺}-{日期}.xlsx
        account = get_lingxing_account(store_name) or store_name
        os.makedirs(OUTPUT_2_DIR, exist_ok=True)
        output = generate_import_filename(store_name, output_dir=OUTPUT_2_DIR)
        return create_import_excel(products, output, account)

    # ──────── 步骤7：导入领星（复用阶段一逻辑，谷歌浏览器 18800） ────────
    async def import_to_lingxing(self, file_path: str, store_name: str = "") -> bool:
        """将更新后的导入文件上传到领星 transparencyManage

        与阶段一 add_transparency.sync_to_lingxing 的导入逻辑一致：
        导入商品 -> 导入产品 -> 上传文件 -> 检查失败原因。
        dry_run=True 时到达导入弹窗即停，不真实上传文件。

        领星在谷歌浏览器（固定 18800 端口）中操作，与紫鸟（下载）是两个浏览器。
        """
        from core.browser import BrowserManager
        from config.settings import LX_BROWSER

        print(f"\n===== [导入领星] 文件: {file_path} =====\n"
              f"{'[演练] dry-run: 仅到达导入弹窗即停，不会真实上传导出文件' if self.dry_run else ''}")

        # 领星浏览器保障：先强杀 16600 占用再启动 + 多用户登录态管理（自动登录+捕获登录态）
        try:
            from login_logic.lingxing_api.browser_guard import ensure_lx_browser_ready
            port = LX_BROWSER.get("cdp_port", 16600)
            await asyncio.to_thread(ensure_lx_browser_ready, port)
        except Exception as e:
            print(f"[导入] 领星浏览器保障失败: {e}")
            self.state.add_error("", "", "import", f"领星浏览器保障失败: {e}")
            return False

        lx_browser = BrowserManager()
        try:
            await lx_browser.connect_cdp(LX_BROWSER["cdp_url"])
            ok = await self._do_import(file_path, lx_browser, store_name)
        except Exception as e:
            print(f"[导入] 连接谷歌浏览器失败: {e}")
            self.state.add_error("", "", "import", f"领星浏览器连接失败: {e}")
            ok = False
        finally:
            await lx_browser.close()
        return ok

    async def _do_import(self, file_path: str, browser: BrowserManager, store_name: str = "") -> bool:
        """在指定浏览器上执行领星 transparencyManage 导入（谷歌浏览器）"""
        page = browser.page

        # 打开导入弹窗：先校验当前 URL 为 transparencyManage，再点击「导入商品」主按钮；
        # 找不到主按钮（SPA 偶发未渲染 / 停留在其它页面）则刷新页面重试。
        await self._open_import_dialog(page, browser)

        # 不再点击弹窗内的「导入商品/导入产品」按钮：该按钮是 el-upload 上传触发器，
        # 点击会弹出 Windows 原生文件选择框（Playwright 无法捕获/关闭，会残留在桌面）。
        # 文件输入框 #import-wrapper input[type=file] 随弹窗渲染即存在，直接由
        # upload_file 对 input 赋值上传即可，无需点击。
        await browser.wait(2)   # 等待弹窗内上传控件渲染

        # 演练模式停止点：已到达导入弹窗，跳过真实上传（不导入）
        if self.dry_run:
            print("[同步] dry-run: 已到达导入弹窗，跳过真实上传（不导入）")
            # 优先 ESC，若未关闭弹窗则点击关闭按钮
            await self._close_import_dialog(page)
            return True

        # 上传文件（复用基类方法，但针对传入浏览器；基类 upload_file 使用 self.page，
        # 故临时切换 self.page 指向谷歌页，操作后恢复）
        # 同时监听 importTransparencyProductList 接口响应：该响应即「领星导入上传失败回执」，
        # error_list 中每一条即为上传失败的 ASIN（需记录入库并推送临时接口）。
        captured = {}  # {"data": <回执 JSON>}

        async def _async_capture(resp):
            try:
                data = await resp.json()
                captured["data"] = data
                print(f"[导入] 捕获 importTransparencyProductList 回执: "
                      f"request_id={data.get('request_id')} succ_num={data.get('succ_num')} "
                      f"fail_num={data.get('fail_num')}")
            except Exception as e:
                print(f"[导入] 解析 importTransparencyProductList 回执异常: {e}")

        def _on_import_response(resp):
            if "importTransparencyProductList" in resp.url:
                # async API 下响应 body 需 await，用 task 异步读取后写入 captured
                asyncio.create_task(_async_capture(resp))

        page.on("response", _on_import_response)

        async def _try_upload() -> bool:
            """临时把 self.page 指向谷歌领星页，复用基类 upload_file（内部重试 5 次）"""
            saved = self.page
            self.page = page
            try:
                return await self.upload_file(file_path)
            finally:
                self.page = saved

        try:
            uploaded = await _try_upload()
            if not uploaded:
                # 首轮 5 次未找到上传控件：多为页面未刷新/弹窗未打开，
                # 刷新页面并重新打开导入弹窗后再重试 5 次
                print("[上传] 首轮 5 次未找到上传控件，刷新页面并重开弹窗后重试")
                if await self._open_import_dialog(page, browser):
                    uploaded = await _try_upload()
                else:
                    print("[上传] 刷新后仍未打开导入弹窗，放弃二次上传")
            # 上传后等待3-5秒，让导入结果/失败回执返回到页面与监听
            await browser.wait(4)
        finally:
            page.remove_listener("response", _on_import_response)
        if not uploaded:
            print("[导入] 领星导入上传控件未找到，需人工导入")
            self.state.add_error(store_name, "", "import", "领星导入上传控件未找到")
            return False

        # 处理失败记录：优先用捕获到的 importTransparencyProductList 回执（error_list）
        import_data = captured.get("data")
        if self._handle_import_errors(import_data, store_name):
            print("[导入] 领星导入存在失败 ASIN（已记录+推送临时接口），判为部分失败")
            return False

        # 兜底：页面若仍出现"下载失败原因"按钮，说明有失败记录
        error_btn = page.locator("text=下载失败原因")
        if await error_btn.count() > 0 and await error_btn.first.is_visible():
            await error_btn.first.click()
            print("[导入] 存在失败记录，已下载失败原因")
            self.state.add_error(store_name, "", "import", "领星导入存在失败记录")
            return False

        print("[导入] 上传成功")
        return True

    def _handle_import_errors(self, data: dict, store_name: str = "") -> bool:
        """处理 importTransparencyProductList 失败回执：本地记录 + 推送临时接口入库

        Args:
            data: 领星导入接口原始回执 JSON（含 error_list / request_id / succ_num / fail_num）
            store_name: 店铺名（用于本地错误记录）

        Returns:
            True 表示存在失败 ASIN；False 表示无失败或 data 为空
        """
        if not isinstance(data, dict):
            return False
        error_list = data.get("error_list") or []
        fail_num = data.get("fail_num") or len(error_list)
        request_id = data.get("request_id") or ""
        if fail_num <= 0 or not error_list:
            print(f"[导入] 导入无失败 ASIN（succ_num={data.get('succ_num')}, fail_num={fail_num}）")
            return False

        print(f"[导入] 导入失败 {fail_num} 条 ASIN（request_id={request_id}），开始记录+推送")
        self.import_error_rows[store_name] = list(error_list)
        for item in error_list:
            asin = str(item.get("asin") or "")
            msg = str(item.get("msg") or item)
            self.state.add_error(store_name, asin, "import", msg)
            print(f"[导入]   失败 ASIN {asin}（row={item.get('row')}）: {msg}")

        # 推送临时接口入库（服务端按 request_id + asin + row 幂等去重，重复推送不重复插入）
        try:
            from api.upc_repo import push_import_errors
            result = push_import_errors(data)
            rd = result.get("data") if isinstance(result, dict) and isinstance(result.get("data"), dict) else result
            print(f"[导入] 推送 import-errors 成功: saved={rd.get('saved')} "
                  f"inserted={rd.get('inserted')} updated={rd.get('updated')} "
                  f"rows_in_payload={rd.get('rows_in_payload')}")
        except Exception as e:
            print(f"[导入] 推送 import-errors 失败: {e}")
        return True

    # ──────── 工具方法 ────────
    async def _open_import_dialog(self, page, browser, max_attempts: int = 2) -> bool:
        """导航到 transparencyManage 并点击「导入商品」主按钮，打开导入弹窗

        每轮先校验当前 URL 是否为 transparencyManage（不是则重新导航），再探测
        「导入商品」主按钮（SPA 渲染需时间，多探几次）；一整轮都探不到则刷新页面重试。

        Args:
            page: 领星页面
            browser: 浏览器管理器
            max_attempts: 打开弹窗的尝试轮数，每轮失败后刷新页面

        Returns:
            True 表示已成功点击「导入商品」主按钮
        """
        target_url = LINGXING["transparency_url"]
        for attempt in range(1, max_attempts + 1):
            try:
                cur = page.url or ""
            except Exception:
                cur = ""
            if "transparencyManage" not in cur:
                print(f"[导入] 当前 URL 非 transparencyManage（{cur[:80]}），重新导航")
                try:
                    await page.goto(target_url)
                except Exception as e:
                    print(f"[导入] 导航 transparencyManage 失败: {e}")
            else:
                print("[导入] URL 校验通过，已在 transparencyManage 页面")

            for _ in range(5):
                try:
                    import_btn = page.locator("text=导入商品")
                    if await import_btn.count() > 0 and await import_btn.first.is_visible():
                        await import_btn.first.click()
                        await browser.wait(1)
                        print("[导入] 已点击页面「导入商品」按钮，打开导入弹窗")
                        return True
                except Exception as e:
                    print(f"[导入] 探测「导入商品」按钮异常: {e}")
                await browser.wait(1)

            print(f"[导入] 未找到「导入商品」主按钮（第{attempt}/{max_attempts}轮），刷新页面重试")
            try:
                await page.goto(target_url)
            except Exception as e:
                print(f"[导入] 刷新页面失败: {e}")
            await browser.wait(2)

        print("[导入] 多次重试仍未找到「导入商品」主按钮")
        return False

    async def _close_import_dialog(self, page):
        """演练模式到达导入弹窗后关闭弹窗：优先 ESC，未关闭则点击对话框关闭按钮"""
        try:
            await page.keyboard.press("Escape")
            await self.browser.wait(1)
            print("[同步] 已按 ESC 尝试关闭导入弹窗")
        except Exception:
            pass
        try:
            close_btn = page.locator(".el-dialog__headerbtn")
            if await close_btn.count() > 0:
                await close_btn.first.click()
                await self.browser.wait(1)
                print("[同步] 已用关闭按钮关闭导入弹窗")
        except Exception as e:
            print(f"[同步] 关闭导入弹窗异常: {e}")

    async def _click_download_button(self) -> bool:
        """点击管理页下载按钮（支持 shadow DOM）

        实测页面有多个 kat-button，需求文档的固定选择器
        `#root > main > kat-box > kat-button` 命中第一个（空按钮）而实际下载按钮
        文本为 "Download products"，故改为遍历匹配文本。
        """
        js = r"""
        () => {
            const btns = document.querySelectorAll("#root > main kat-button");
            for (const b of btns) {
                const sr = b.shadowRoot;
                if (!sr) continue;
                const target = sr.querySelector("button > div.content") ||
                               sr.querySelector("button");
                if (target && /Download products/i.test(target.innerText || "")) {
                    target.click();
                    return true;
                }
            }
            return false;
        }
        """
        try:
            clicked = await self.page.evaluate(js)
            if clicked:
                print("[下载] 已点击 Download products 下载按钮")
                return True
        except Exception as e:
            print(f"[下载] shadow DOM 点击失败: {e}")

        # 兜底：文本按钮 Download products
        try:
            loc = self.page.get_by_text("Download products", exact=False)
            if await loc.count() > 0:
                await loc.first.click()
                print("[下载] 已通过文本点击 Download products")
                return True
        except Exception:
            pass
        return False

    def _find_ziniao_download_dir(self, store_name: str) -> Optional[str]:
        """定位紫鸟下载目录: %APPDATA%\\ziniaobrowserdatas\\ziniao browser\\{店铺名}

        店铺子目录名通常是紫鸟店铺全名（如 Easyplay子账号），与传入名（如 Easyplay）
        不完全一致，做去空白+小写包含匹配。
        """
        base = ZINIAO.get("download_dir_base") or ""
        if not os.path.isdir(base):
            print(f"[目录] 紫鸟下载基础目录不存在: {base}")
            return None

        target = store_name.replace(" ", "").lower()
        for name in os.listdir(base):
            full = os.path.join(base, name)
            if not os.path.isdir(full):
                continue
            if target in name.replace(" ", "").lower():
                print(f"[目录] 命中紫鸟店铺目录: {full}")
                return full
        return None

    def _list_xlsx(self, directory: str) -> List[str]:
        """列出目录下所有 Excel 文件（含 .crdownload 未完成下载）"""
        if not os.path.isdir(directory):
            return []
        return [
            f for f in os.listdir(directory)
            if f.lower().endswith((".xlsx", ".xlsm", ".xls", ".crdownload"))
        ]

    def _find_newest_xlsx(self, directory: str, before: set = None) -> Optional[str]:
        """查找目录中最新/新出现的 Excel 文件（优先 TransparencyProducts）"""
        before = before or set()
        files = [f for f in self._list_xlsx(directory) if f not in before]

        candidates = []
        for f in files:
            full = os.path.join(directory, f)
            if not os.path.isfile(full):
                continue
            candidates.append(full)

        if not candidates:
            return None
        for full in candidates:
            if "transparencyproducts" in os.path.basename(full).lower():
                return full
        return max(candidates, key=os.path.getmtime)

    # ──────── 单店铺同步 ────────
    async def sync_single_store(self, store_name: str):
        """同步单个店铺的透明计划到领星（阶段二）"""
        print(f"\n{'='*60}")
        print(f"开始同步单店铺（阶段二）: {store_name}")
        print(f"{'='*60}")

        # 断点续跑：当日已完成则跳过
        today = datetime.now().strftime("%Y-%m-%d")
        checkpoint = self.state.get_checkpoint("sync2", store_name)
        if checkpoint and checkpoint["step"] == "done" and checkpoint["payload"] == today:
            print(f"[跳过] {store_name} 今日已完成阶段二同步")
            return "skipped"

        # 步骤1-4：下载
        downloaded = await self.download_products(store_name)
        if not downloaded:
            print(f"[失败] {store_name} 下载失败")
            self.state.add_error(store_name, "", "download", "透明计划产品列表下载失败")
            self.state.set_checkpoint("sync2", store_name, "download_failed", today)
            return "failed"

        # 步骤5-6：更新导入文件
        import_file = self.build_import_file(downloaded, store_name)
        if not import_file:
            print(f"[失败] {store_name} 生成导入文件失败")
            self.state.set_checkpoint("sync2", store_name, "build_failed", today)
            return "failed"

        # 步骤7：导入领星
        success = await self.import_to_lingxing(import_file, store_name)
        status = "成功(演练)" if (success and self.dry_run) else ("成功" if success else "失败（部分）")
        print(f"[完成] 店铺 {store_name} 阶段二同步{status}")
        # 演练模式不写"done"检查点（避免误判今日已完成），仅记录
        if not self.dry_run:
            self.state.set_checkpoint("sync2", store_name, "done" if success else "upload_failed", today)
        self.state.save_sync_record(store_name, "", status)

        # 飞书通知：单店铺同步完成统一触发。
        # 有导入失败明细时发卡片（富文本 + ASIN 失败名单表格），否则发文本。
        try:
            from utils.feishu_util import FeishuNotifier
            notifier = FeishuNotifier()
            rows = self.import_error_rows.get(store_name) or []
            if not success and rows:
                notifier.notify_import_errors(store_name, rows)
            else:
                notifier.notify_stage_complete(
                    f"阶段二 手动同步·{store_name}", success,
                    f"店铺 {store_name} {status}\n下载产品表 → 更新状态 → 领星导入",
                    None,
                )
        except Exception as e:
            print(f"[飞书] 阶段通知失败: {e}")
        return status

    # ──────── 全量同步（8个店铺，默认） ────────
    async def sync_all_stores(self, stores: List[str] = None, resolve_port: Callable = None):
        """同步所有指定店铺（阶段二，默认 8 个店铺全量，逐个顺序处理）

        Args:
            stores: 店铺列表，默认同步 SYNC_STORES（8个店铺）
            resolve_port: 可选回调 (store_name) -> int 或 awaitable；每个店铺执行前
                          按店铺启动紫鸟并返回该店铺调试端口（reconnect_cdp 切换）
        """
        if stores is None:
            stores = SYNC_STORES

        print(f"\n{'='*60}")
        print(f"开始全量同步（阶段二）: {len(stores)} 个店铺")
        print(f"店铺列表: {stores}")
        print(f"{'='*60}")

        results = {}
        for store_name in stores:
            try:
                # 按店铺启动紫鸟 -> 获取该店铺调试端口 -> 重连
                if resolve_port:
                    port = resolve_port(store_name)
                    if asyncio.iscoroutine(port):
                        port = await port
                    if port:
                        await self.browser.reconnect_cdp(f"http://127.0.0.1:{port}")
                        self.page = self.browser.page
                        print(f"[店铺] 已切换紫鸟: {store_name} (端口 {port})")
                status = await self.sync_single_store(store_name)
                results[store_name] = status
            except Exception as e:
                print(f"[错误] {store_name} 同步失败: {e}")
                self.state.add_error(store_name, "", "exception", str(e))
                results[store_name] = f"失败: {e}"
            await self.browser.wait(2)

        self.report_summary(results)

    # ──────── 汇总与报错导出 ────────
    def report_summary(self, results: Dict[str, str]):
        """打印同步汇总，导出当日报错明细，并触发飞书阶段通知"""
        print(f"\n{'='*60}")
        print("同步结果汇总:")
        for store, status in results.items():
            print(f"  {store}: {status}")
        print(f"{'='*60}")

        today = datetime.now().strftime("%Y-%m-%d")
        errors = self.state.list_errors(today)
        report_path = None
        if errors:
            os.makedirs(OUTPUT_2_DIR, exist_ok=True)
            report_path = str(OUTPUT_2_DIR / f"透明计划报错-{datetime.now().strftime('%Y%m%d')}.xlsx")
            export_errors_excel(errors, report_path)
            print(f"[汇总] 报错明细已导出: {report_path}（请发给人工审核）")
        else:
            print("[汇总] 当日无报错记录")

        # 飞书通知：阶段完成统一触发（未配置时静默跳过，不中断流程）
        try:
            from utils.feishu_util import FeishuNotifier
            summary_lines = [f"- {store}: {status}" for store, status in results.items()]
            all_ok = all(not str(s).startswith("失败") for s in results.values())
            if errors:
                summary_lines.append(f"\n报错 {len(errors)} 条（详见文件）")
                for e in errors[:10]:
                    summary_lines.append(
                        f"  - {e['store']} | {e.get('asin', '')} | {e['step']} | {e['error']}")
            FeishuNotifier().notify_stage_complete(
                "阶段二 手动同步", all_ok, "\n".join(summary_lines), report_path)
        except Exception as ex:
            print(f"[飞书] 推送失败: {ex}")
