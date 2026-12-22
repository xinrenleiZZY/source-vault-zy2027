"""Module A: enroll products into Amazon Transparency.

Flow:
1. Fetch listing info (title / brand / store / FNSKU) from Lingxing
2. Pair UPC (reuse existing binding by ASIN remark, else allocate unused UPC)
3. Generate ProductOnboardingTemplate-{store}-{date}.xlsm (copy official template)
4. Upload to transparency.amazon.com enrollment/upload, wait for Job Completed
5. Generate import template and import into Lingxing transparencyManage
"""

import asyncio
from collections import OrderedDict
from typing import Dict, List, Optional

from core.browser import BrowserManager
from core.state_store import StateStore
from modules.base import BaseTransparencyModule
from api.lingxing_api import LingXingAPI
from api.lingxing_web import LingxingWebAPI
from utils.excel_util import (
    create_onboarding_excel,
    create_import_excel,
    generate_onboarding_filename,
    generate_import_filename,
)
from config.settings import LINGXING, LX_BROWSER, TRANSPARENCY
from config.store_mapping import (
    get_store_info,
    normalize_shop_name,
)


class AddTransparencyModule(BaseTransparencyModule):
    """Add-transparency module"""

    def __init__(self, browser: BrowserManager, lingxing_api: LingXingAPI = None, state: StateStore = None):
        super().__init__(browser)
        self.lingxing = lingxing_api
        self.state = state or StateStore()

    # ──────── Step 1: fetch listing info ────────
    async def fetch_listing_info(self, asin: str, store_name: str = "") -> Dict:
        """Fetch listing info: title / brand / store / FNSKU via showOnline API."""
        print(f"\n===== [FetchListing] ASIN: {asin} =====")
        info = {"asin": asin, "title": "", "brand": "", "shop": "", "store_id": "",
                "msku": "", "fnsku": "", "parent_asin": "", "store_name": store_name}

        # API path (browser session based, works in UI mode too)
        try:
            web_api = LingxingWebAPI(self.page)
            row = await web_api.fetch_listing(asin)
            if row:
                info.update({k: row.get(k, "") for k in row})
                store = normalize_shop_name(row.get("shop") or row.get("seller_name") or "")
                info["store_name"] = store or store_name
                print(f"[FetchListing] hit: title={row.get('title')!r}")
                print(f"              brand={row.get('brand')!r} shop={row.get('shop')!r} "
                      f"fnsku={row.get('fnsku')!r} store_id={row.get('store_id')!r}")
                return info
        except Exception as e:
            print(f"[FetchListing] API fail, fallback UI: {e}")

        # Fallback: UI search + table scrape
        try:
            await self.navigate_to(LINGXING["listing_url"])
            search_input = self.page.locator("input:visible")
            for i in range(await search_input.count()):
                inp = search_input.nth(i)
                try:
                    if await inp.is_editable() and "radio" not in ((await inp.get_attribute("class")) or ""):
                        await inp.click()
                        await asyncio.sleep(0.3)
                        await inp.fill(asin)
                        await inp.press("Enter")
                        break
                except Exception:
                    continue
            await self.browser.wait(5)
            rows = self.page.locator("table tbody tr")
            count = await rows.count()
            for i in range(min(count, 20)):
                row = rows.nth(i)
                if asin in await row.inner_text():
                    cells = row.locator("td")
                    n = await cells.count()
                    texts = [(await cells.nth(j).inner_text()).strip() for j in range(min(n, 8))]
                    print(f"[FetchListing] row hit {i}: {texts}")
                    break
        except Exception as e:
            print(f"[FetchListing] UI extract fail: {e}")

        if not info["title"]:
            print(f"[FetchListing] ASIN {asin} no listing info")
            self.state.add_error(info["store_name"] or store_name, asin, "listing", "Listing info fetch failed")
        return info

    # ──────── Step 2: pair UPC ────────
    async def pair_upc(self, asin: str, store_name: str = "") -> Optional[str]:
        """Pair an unused UPC to the ASIN (idempotent).

        Order:
        1. local state.db binding
        2. Lingxing UPC remark == ASIN (reuse)
        3. allocate first unused+blank-remark UPC, write remark via editRemarkInfo
        """
        print(f"\n===== [PairUPC] ASIN: {asin} =====")

        # 1) local idempotency
        binding = self.state.get_upc_binding(asin)
        if binding:
            print(f"[PairUPC] local binding exists: {binding['upc']} (reuse)")
            return binding["upc"]

        web_api = LingxingWebAPI(self.page)

        # 2) reuse existing remark binding in Lingxing
        try:
            bound_upc = await web_api.find_binding_by_asin(asin)
            if bound_upc:
                print(f"[PairUPC] lingxing binding exists: {bound_upc} (reuse & record)")
                self.state.save_upc_binding(asin, bound_upc, store_name)
                return bound_upc
        except Exception as e:
            print(f"[PairUPC] find binding failed: {e}")

        # 3) allocate new unused UPC
        upc = None
        try:
            upc = await web_api.select_first_unused_upc()
            if upc:
                print(f"[PairUPC] candidate unused UPC: {upc}")
        except Exception as e:
            print(f"[PairUPC] API fetch UPC failed, fallback page scan: {e}")

        if not upc:
            await self._reset_upc_filters()
            unused_tab = self.page.locator("text=未使用")
            if await unused_tab.count() > 0:
                await unused_tab.click()
                await self.browser.wait(1)
            upc = await self._extract_unused_upc()

        if not upc:
            print(f"[PairUPC] no available UPC, manual handling needed for {asin}")
            self.state.add_error(store_name, asin, "upc", "no unused blank-remark UPC")
            return None

        filled = await self._write_remark(upc, asin, store_name)
        if not filled:
            print(f"[PairUPC] remark write not confirmed for UPC {upc}")
            return None

        self.state.save_upc_binding(asin, upc, store_name)
        print(f"[PairUPC] ASIN {asin} -> UPC {upc} (recorded)")
        return upc

    async def _write_remark(self, upc: str, asin: str, store_name: str = "") -> bool:
        """Write UPC remark = ASIN via editRemarkInfo API (fallback: page)."""
        if LINGXING.get("upc_update_url"):
            try:
                ok = await LingxingWebAPI(self.page).update_upc_remark(upc, asin)
                if ok:
                    print(f"[PairUPC] remark written via API: {asin}")
                    return True
            except Exception as e:
                print(f"[PairUPC] API remark write failed: {e}")
        await self._reset_upc_filters()
        return await self._fill_remark_by_upc(upc, asin)

    async def _reset_upc_filters(self):
        """Enter UPC manage page: clear date range, then click Reset.

        Requirement: 进入 UPC 管理页需要把日期去掉，直接先点击重置，再操作列表。
        """
        await self.navigate_to(LINGXING["upc_manage_url"])
        await self.browser.wait(2)
        try:
            # 1) clear date range (开始日期 / 结束日期)
            clear_icon = self.page.locator(".el-range__close-icon")
            if await clear_icon.count() > 0:
                await clear_icon.first.click()
                await self.browser.wait(0.8)
                print("[Reset] date range cleared")
            else:
                for ph in ("开始日期", "结束日期"):
                    loc = self.page.locator(f'input[placeholder="{ph}"]')
                    if await loc.count() > 0:
                        await loc.first.fill("")
                await self.page.keyboard.press("Enter")
                await self.browser.wait(0.8)
                print("[Reset] date inputs cleared")
        except Exception as e:
            print(f"[Reset] clear date failed (continue): {e}")

        # 2) click reset
        try:
            reset_btn = self.page.locator("text=重置")
            if await reset_btn.count() > 0:
                await reset_btn.first.click()
                await self.browser.wait(1.5)
                print("[Reset] clicked")
        except Exception as e:
            print(f"[Reset] click failed: {e}")

    async def _extract_unused_upc(self) -> Optional[str]:
        try:
            rows = self.page.locator("table tbody tr")
            count = await rows.count()
            for i in range(min(count, 50)):
                cells = rows.nth(i).locator("td")
                cell_count = await cells.count()
                texts = []
                for j in range(cell_count):
                    texts.append((await cells.nth(j).inner_text()).strip())
                joined = "".join(texts)
                if "未使用" in joined:
                    for t in texts:
                        if t.isdigit() and 8 <= len(t) <= 14:
                            return t
        except Exception as e:
            print(f"[PairUPC] table scan failed: {e}")
        return None

    async def _fill_remark_by_upc(self, upc: str, asin: str) -> bool:
        try:
            rows = self.page.locator("table tbody tr")
            count = await rows.count()
            for i in range(min(count, 100)):
                row = rows.nth(i)
                if upc in await row.inner_text():
                    inputs = row.locator("input")
                    n = await inputs.count()
                    if n > 0:
                        last_input = inputs.nth(n - 1)
                        await last_input.fill(asin)
                        await self.browser.wait(0.5)
                        await last_input.press("Enter")
                        await self.browser.wait(1)
                        print(f"[PairUPC] remark written on page: {asin}")
                        return True
        except Exception as e:
            print(f"[PairUPC] page remark fill failed: {e}")
        return False

    # ──────── Step 3: generate onboarding template ────────
    async def create_onboarding_file(self, products: List[Dict], store_name: str, brand_name: str = "") -> str:
        print(f"\n===== [CreateOnboarding] store: {store_name} =====")
        output_path = generate_onboarding_filename(store_name)
        create_onboarding_excel(products, output_path, brand_name)
        return output_path

    # ──────── Step 4: upload to transparency site ────────
    async def upload_to_transparency(self, file_path: str) -> bool:
        print(f"\n===== [UploadToTransparency] =====")
        await self.navigate_to(TRANSPARENCY["enrollment_upload_url"])
        await self.browser.wait(2)

        uploaded = await self.upload_file(file_path)
        if not uploaded:
            print("[Upload] file upload failed, manual handling needed")
            self.state.add_error("", "", "enrollment_upload", "transparency upload failed")
            return False
        await self.browser.wait(1)

        await self.click_upload()
        await self.browser.wait(1)

        success = await self.wait_for_completion()
        if not success:
            print("[Upload] review not completed, check Job history manually")
            self.state.add_error("", "", "enrollment_upload", "transparency review not completed")
        return success

    # ──────── Step 5: import into Lingxing ────────
    async def sync_to_lingxing(self, products: List[Dict], store_name: str) -> bool:
        print(f"\n===== [SyncToLingxing] store: {store_name} =====")
        store_info = get_store_info(store_name)
        account = store_info["lingxing_account"] if store_info else store_name

        output_path = generate_import_filename(store_name)
        create_import_excel(products, output_path, account)

        # 领星浏览器保障：先强杀 16600 占用再启动 + 多用户登录态管理（自动登录+捕获登录态）
        try:
            from login_logic.lingxing_api.browser_guard import ensure_lx_browser_ready
            port = LX_BROWSER.get("cdp_port", 16600)
            await asyncio.to_thread(ensure_lx_browser_ready, port)
        except Exception as e:
            print(f"[Sync] 领星浏览器保障失败: {e}")
            self.state.add_error(store_name, "", "import", f"领星浏览器保障失败: {e}")
            return False

        await self.navigate_to(LINGXING["transparency_url"])

        # click 导入商品 (import products) button
        import_btn = self.page.locator("text=导入商品")
        if await import_btn.count() > 0:
            await import_btn.first.click()
            await self.browser.wait(1)
            print("[Sync] 已点击页面「导入商品」按钮，打开导入弹窗")
        else:
            print("[Sync] 页面未找到「导入商品」主按钮，可能已处于弹窗内")

        # 不再点击弹窗内的「导入商品/导入产品」按钮：该按钮是 el-upload 上传触发器，
        # 点击会弹出 Windows 原生文件选择框（Playwright 无法捕获/关闭，会残留在桌面）。
        # 文件输入框 #import-wrapper input[type=file] 随弹窗渲染即存在，直接由
        # upload_file 对 input 赋值上传即可，无需点击。
        await self.browser.wait(2)   # 等待弹窗内上传控件渲染

        uploaded = await self.upload_file(output_path)
        if not uploaded:
            print("[Sync] lingxing import upload control not found, manual import needed")
            self.state.add_error(store_name, "", "import", "lingxing import upload control not found")
            return False

        error_btn = self.page.locator("text=下载失败原因")
        if await error_btn.count() > 0 and await error_btn.first.is_visible():
            await error_btn.first.click()
            print("[Sync] failed records exist, failure reasons downloaded")
            self.state.add_error(store_name, "", "import", "lingxing import has failed records")
            return False
        return True

    # ──────── full flow ────────
    async def run(self, asins: List[str], store_name: str = ""):
        """Execute the full add-transparency flow.

        Args:
            asins: ASIN list
            store_name: optional store override; if empty, store is derived from
                each ASIN's listing (shop field).
        """
        print(f"\n{'='*60}")
        print("Module A: Add Transparency")
        print(f"ASINs: {asins} | store override: {store_name or '(from listing)'}")
        print(f"{'='*60}")

        # step 1+2: fetch listing and pair UPC per ASIN
        products_by_store: Dict[str, List[Dict]] = OrderedDict()
        skipped = []
        for asin in asins:
            info = await self.fetch_listing_info(asin, store_name)
            store = store_name or info.get("store_name") or ""
            upc = await self.pair_upc(asin, store)
            if not upc:
                skipped.append(asin)
                print(f"[Skip] ASIN {asin} no UPC, not enrolled")
                continue
            info["gtin"] = upc
            info["store_name"] = store
            if not store:
                print(f"[Skip] ASIN {asin} store unknown, not enrolled")
                skipped.append(asin)
                continue
            products_by_store.setdefault(store, []).append(info)

        if not products_by_store:
            print("[Abort] all ASINs lack UPC or store")
            return
        if skipped:
            print(f"[Result] skipped {len(skipped)} ASINs: {skipped}")

        # process store by store
        store_results = []
        for store, products in products_by_store.items():
            print(f"\n{'='*60}")
            print(f"store: {store} ({len(products)} ASINs)")
            print(f"{'='*60}")
            store_info = get_store_info(store)
            if not store_info:
                print(f"[Error] unknown store: {store}, skipped")
                for prod in products:
                    self.state.add_error(store, prod["asin"], "store", "store not in mapping table")
                store_results.append((store, False, f"{len(products)} 个ASIN 未知店铺"))
                continue

            brand = store_info["brand"]
            onboarding_products = []
            for prod in products:
                onboarding_products.append({
                    "asin": prod["asin"],
                    "gtin": prod["gtin"],
                    "product-title": prod.get("title", ""),
                    "brand-name": prod.get("brand") or brand,
                    "sku": prod.get("msku", ""),
                    "fnsku": prod.get("fnsku", ""),
                })

            # step 3: onboarding template (copy official xlsm)
            onboarding_file = await self.create_onboarding_file(onboarding_products, store, brand)
            print(f"[Onboarding] file: {onboarding_file}")

            # step 4: upload to transparency (Amazon login check)
            logged_in = await self.ensure_amazon_logged_in(TRANSPARENCY["enrollment_upload_url"])
            if not logged_in:
                print(f"[Upload] store {store} not logged into Amazon, upload skipped")
                for prod in products:
                    self.state.add_error(store, prod["asin"], "enrollment_upload", "amazon not logged in")
                continue
            upload_ok = await self.upload_to_transparency(onboarding_file)

            # step 5: import into Lingxing
            import_ok = False
            if upload_ok:
                import_products = []
                for prod in products:
                    import_products.append({
                        "asin": prod["asin"],
                        "gtin": prod["gtin"],
                        "title": prod.get("title", ""),
                        "brand": prod.get("brand") or brand,
                        "msku": prod.get("msku", ""),
                        "fnsku": prod.get("fnsku", ""),
                        "account": store_info["lingxing_account"],
                        "status": "Enrolled",
                        "label_type": "Label4",
                    })
                import_ok = await self.sync_to_lingxing(import_products, store)

            for prod in products:
                self.state.save_sync_record(store, prod["asin"], "成功" if (upload_ok and import_ok) else "失败")
            self.state.set_checkpoint("add_transparency", store, "done")
            store_results.append(
                (store, upload_ok and import_ok, f"{len(products)} 个ASIN {'成功' if (upload_ok and import_ok) else '失败'}"))

        print(f"\n[完成] Module A flow finished")

        # 飞书通知：阶段完成统一触发
        try:
            from utils.feishu_util import FeishuNotifier
            lines = [f"- {store}: {msg}" for store, _, msg in store_results]
            if skipped:
                lines.append(f"\n跳过 {len(skipped)} 个 ASIN: {skipped}")
            all_ok = all(ok for _, ok, _ in store_results)
            FeishuNotifier().notify_stage_complete(
                "阶段一 加入透明标签", all_ok, "\n".join(lines) or "无店铺处理")
        except Exception as e:
            print(f"[飞书] 阶段通知失败: {e}")
