"""板块B：开启 OPR（Order Placement Restriction）自动化 — 阶段三

流程（A-开启OPR自动化需求）：
1. 运营提供 ASIN + 开启日期（以 ASIN 为维度，不定时单次操作，支持同一店铺多个 ASIN）
2. 从领星抓取数据（data/output_3/transparency_products.json，纯 API 获取）反查
   每个 ASIN 的 GTIN，并通过 brand_name / account_name 自动判定所属店铺
3. 按店铺分组生成 Empty_Template 表格，命名：开启OPR-店铺-日期，保存到 output_3
   - Sheet "Add products and OPR dates"：填 GTIN + OPR turn on date（同一店铺多 ASIN 同表）
   - Sheet "Add distributors"：填 Mandatory Information（按信息匹配表，唯一值）
   - 不同店铺绝对不可以填在一个表格（自动按店铺分组）
4. 紫鸟浏览器对应店铺打开 https://transparency.amazon.com/v2/opr/upload
5. 上传表格（先找组件，找不到点按钮，弹窗上传后 ESC 关闭）
6. 点击 Upload，等待 Job history 状态变为 Completed（约 20s 自动刷新，3-5 分钟）；
   Failed 则请求人工介入

需求文档：A-开启OPR自动化需求.docx
"""

import asyncio
import json
import time
from collections import OrderedDict
from typing import Dict, List, Optional, Callable
from datetime import datetime

from core.browser import BrowserManager
from core.state_store import StateStore
from modules.base import BaseTransparencyModule, _page_url_matches
from api.lingxing_api import LingXingAPI
from utils.excel_util import create_opr_excel, generate_opr_filename, format_opr_date
from config.settings import LINGXING, TRANSPARENCY, OUTPUT_3_DIR
from config.store_mapping import (
    get_store_info,
    get_mandatory_info,
    find_store_by_account,
    find_store_by_brand,
)


# 紫鸟店铺下载/页面选择器常量（可移植性：集中定义）
OPR_UPLOAD_BUTTON_JS = (
    'document.querySelector("#root > main > section:nth-child(3) > kat-table '
    "> kat-table-body > kat-table-row > kat-table-cell:nth-child(2) > div > kat-file-upload\")"
    '.shadowRoot.querySelector("#select-file").shadowRoot.querySelector("button")'
)

# 上传页控件就绪探测：kat-file-upload 是自定义元素，脚本未执行完时元素存在但
# shadowRoot 为空，此时所有选择器（含 JS 兜底）都拿不到文件输入框。
OPR_UPLOAD_READY_JS = """() => {
  const host = document.querySelector('kat-file-upload');
  return {
    host: !!host,
    shadow: !!(host && host.shadowRoot),
    selectFile: !!(host && host.shadowRoot && host.shadowRoot.querySelector('#select-file')),
    inputs: document.querySelectorAll('input[type="file"]').length,
    custom: (typeof customElements !== 'undefined') ? !!customElements.get('kat-file-upload') : null,
    readyState: document.readyState,
  };
}"""


class EnableOPRModule(BaseTransparencyModule):
    """开启 OPR 自动化模块（阶段三）"""

    def __init__(self, browser: BrowserManager, lingxing_api: LingXingAPI = None, state: StateStore = None):
        super().__init__(browser)
        self.lingxing = lingxing_api
        self.state = state or StateStore()

    # ──────── 步骤1-2：从抓取数据反查 ASIN 的 GTIN / 店铺 ────────
    def load_transparency_data(self, data_path: str = None) -> List[dict]:
        """读取领星抓取数据（纯 API 落盘 data/output_3/transparency_products.json）

        Returns:
            记录列表（每条含 asin/gtin/brand_name/account_name/seller_sku/fnsku 等）
        """
        path = data_path or str(OUTPUT_3_DIR / "transparency_products.json")
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
        except Exception as e:
            print(f"[OPR] 读取抓取数据失败: {path} ({e})")
            return []
        items = data.get("items") or []
        print(f"[OPR] 抓取数据载入: {len(items)} 条 ({path})")
        return items

    def resolve_gtin_and_store(self, asin: str, items: List[dict]) -> Optional[dict]:
        """按 ASIN 反查记录，返回 {asin, gtin, brand, account, store, mandatory_info}

        GTIN 取该 ASIN 的抓取记录：优先有 seller_sku/fnsku 的条目（阶段一真实导入），
        否则取第一条。店铺通过 account_name 优先、brand_name 兜底反查。
        """
        records = [it for it in items if str(it.get("asin") or "").strip() == asin]
        if not records:
            print(f"[OPR] 抓取数据中未找到 ASIN: {asin}")
            return None

        # 优先真实在售条目（有 seller_sku 和 fnsku），否则取第一条
        record = next(
            (r for r in records if (r.get("seller_sku") or "") and (r.get("fnsku") or "")),
            records[0],
        )
        gtin = str(record.get("gtin") or "").strip()
        if not gtin:
            print(f"[OPR] ASIN {asin} 无 GTIN")
            return None

        account = str(record.get("account_name") or "").strip()
        brand = str(record.get("brand_name") or "").strip()
        store = find_store_by_account(account) or find_store_by_brand(brand)
        if not store:
            print(f"[OPR] ASIN {asin} 无法判定店铺: account={account!r} brand={brand!r}")
            return None

        return {
            "asin": asin,
            "gtin": gtin,
            "brand": brand,
            "account": account,
            "store": store,
            "mandatory_info": get_mandatory_info(store) or "",
        }

    # ──────── 步骤3：按店铺分组生成 OPR 表格 ────────
    def group_by_store(self, asin_dates: List[dict], items: List[dict]) -> Dict[str, List[dict]]:
        """按店铺分组：{store: [{"asin","gtin","opr_date"}, ...]}，跨店铺自动分离"""
        groups: Dict[str, List[dict]] = OrderedDict()
        for item in asin_dates:
            asin = str(item.get("asin") or "").strip()
            if not asin:
                continue
            resolved = self.resolve_gtin_and_store(asin, items)
            if not resolved:
                self.state.add_error("", asin, "opr_resolve", "抓取数据反查 GTIN/店铺失败")
                continue
            store = resolved["store"]
            groups.setdefault(store, []).append({
                "asin": asin,
                "gtin": resolved["gtin"],
                "opr_date": format_opr_date(item.get("opr_date", "")),
            })
        return groups

    def create_opr_file(self, products: List[Dict], store_name: str, mandatory_info: str = "") -> str:
        """创建 OPR 开启表格（Empty_Template 格式），保存到 data/output_3

        Args:
            products: 产品列表，每项含 gtin, opr_date
            store_name: 店铺名
            mandatory_info: Mandatory Information（唯一值，来自信息匹配表）

        Returns:
            生成的文件路径
        """
        print(f"\n===== [创建OPR表格] 店铺: {store_name} =====")

        if not mandatory_info:
            mandatory_info = get_mandatory_info(store_name) or ""

        output_path = generate_opr_filename(store_name, output_dir=OUTPUT_3_DIR)
        create_opr_excel(products, output_path, mandatory_info)
        return output_path

    # ──────── 步骤4-6：上传到透明计划网站 ────────
    async def _wait_upload_ready(self, timeout: int = 25, reload_after: int = 8) -> bool:
        """等待 OPR 上传页控件就绪；组件未升级（shadowRoot 为空）时重载页面再等。

        典型现象：kat-file-upload 元素已存在但 shadowRoot 为 null，
        `input[type="file"]` 与 `#select-file` 都查不到 —— 这是页面脚本尚未执行完，
        不是选择器失效。重载一次通常可恢复；仍不行则打印诊断信息供人工判断。
        """
        start = time.time()
        info = {}
        reloaded = False
        while time.time() - start < timeout:
            try:
                info = await self.page.evaluate(OPR_UPLOAD_READY_JS)
            except Exception as e:
                info = {"error": str(e)}
            if info.get("selectFile") or info.get("inputs"):
                return True
            if not reloaded and time.time() - start >= reload_after:
                print(f"[上传] 控件未就绪 {info}，重载上传页后重试...")
                try:
                    await self.page.reload(wait_until="domcontentloaded", timeout=60000)
                except Exception as e:
                    print(f"[上传] 重载上传页失败: {e}")
                reloaded = True
                await self.browser.wait(3)
            await self.browser.wait(1)
        print(f"[上传] 上传控件未就绪: {info}")
        print(f"[上传] 当前页: {self.page.url}")
        if info.get("custom") is False:
            print("[上传] 诊断: kat-file-upload 自定义元素未定义 —— 页面脚本未加载"
                  "（网络/拦截/页面改版），不是选择器问题")
        return False

    async def upload_opr_file(self, file_path: str, dry_run: bool = False) -> bool:
        """在透明计划网站上传 OPR 表格并等待审核完成

        Args:
            file_path: OPR 表格路径
            dry_run: True=上传页选中文件即停，不点击 Upload（不产生真实提交）

        Returns:
            True=审核 Completed（或 dry_run 已选中文件）；False=Failed/未完成
        """
        print(f"\n===== [上传OPR表格] =====")
        # 与阶段一一致：先确保亚马逊已登录（未登录会被重定向到登录页导致上传失败）
        upload_url = TRANSPARENCY["opr_upload_url"]
        logged_in = await self.ensure_amazon_logged_in(upload_url)
        if not logged_in:
            print("[上传] 亚马逊未登录，OPR 上传跳过")
            self.state.add_error("", "", "opr_login", "亚马逊未登录，OPR 上传跳过")
            return False

        # 上传前守卫：必须停在 OPR 上传页，否则重新导航（避免在卖家后台等错误
        # 标签页上探测控件，干等 25s 再白重试 5 次）
        if not _page_url_matches(self.page.url, upload_url):
            print(f"[上传] 当前不在 OPR 上传页（{self.page.url[:120]}），重新打开: {upload_url}")
            await self.navigate_to(upload_url)
            if not _page_url_matches(self.page.url, upload_url):
                print(f"[上传] 仍未能进入 OPR 上传页（当前: {self.page.url[:120]}），中止上传")
                self.state.add_error("", "", "opr_page",
                                     f"未进入 OPR 上传页: {self.page.url[:120]}")
                return False
            self.page = self.browser.page

        # 上传文件（先等控件就绪，再找组件/点按钮，弹窗上传后 ESC 关闭）
        if not await self._wait_upload_ready():
            print("[上传] 上传控件未渲染完成，仍尝试一次上传（失败则需人工介入）")
        uploaded = await self.upload_file(file_path, js_selector=OPR_UPLOAD_BUTTON_JS)
        if not uploaded:
            print("[上传] 文件上传失败，需人工介入")
            self.state.add_error("", "", "opr_upload", "透明计划 OPR 上传失败")
            return False
        await self.browser.wait(1)

        # 演练模式：文件已选中即停，不点击 Upload
        if dry_run:
            print("[演练] 已选中文件，跳过点击 Upload（dry-run，未真实提交）")
            return True

        # 点击 Upload
        await self.click_upload()

        # 等待审核完成
        success = await self.wait_for_completion()
        if not success:
            print("[警告] OPR 开启审核未完成，请人工检查")
            self.state.add_error("", "", "opr_review", "OPR 审核未 Completed")
        return success

    # ──────── 完整流程（阶段三） ────────
    async def run(
        self,
        asin_dates: List[dict],
        store_name: str = "",
        resolve_port: Callable = None,
        data_path: str = None,
        dry_run: bool = False,
    ):
        """执行完整的开启 OPR 流程（阶段三）

        Args:
            asin_dates: [{"asin": "B0GXVTYSKJ", "opr_date": "9/10/2026"}, ...]
            store_name: 可选店铺名；为空则从抓取数据按 ASIN 自动判定并按店铺分组
            resolve_port: 保留兼容参数（已弃用）；紫鸟共用固定端口，店铺按窗口标题切换
            data_path: 抓取数据 JSON 路径，默认 data/output_3/transparency_products.json
            dry_run: True=演练模式，上传页选中文件即停（不点击 Upload、不写状态、不发飞书）
        """
        print(f"\n{'='*60}")
        print("开始执行: 开启 OPR（阶段三）")
        print(f"ASIN+日期: {asin_dates}")
        print(f"{'='*60}")

        items = self.load_transparency_data(data_path)
        if not items:
            print("[中止] 无抓取数据，请先运行 scripts/fetch_transparency_api.py")
            return

        # 按店铺分组（store_name 给定则强制单店铺）
        if store_name:
            groups = {store_name: []}
            for item in asin_dates:
                asin = str(item.get("asin") or "").strip()
                resolved = self.resolve_gtin_and_store(asin, items)
                if not resolved:
                    continue
                if resolved["store"] != store_name:
                    print(f"[跳过] ASIN {asin} 属于 {resolved['store']}，与指定店铺 {store_name} 不一致")
                    self.state.add_error(store_name, asin, "opr_store", "ASIN 店铺与指定店铺不一致")
                    continue
                groups[store_name].append({
                    "asin": asin,
                    "gtin": resolved["gtin"],
                    "opr_date": format_opr_date(item.get("opr_date", "")),
                })
        else:
            groups = self.group_by_store(asin_dates, items)

        if not groups:
            print("[中止] 没有可开启 OPR 的 ASIN")
            return

        # 逐店铺处理：生成表格 -> 上传 -> 等待审核
        store_results = []
        for store, products in groups.items():
            if not products:
                continue
            print(f"\n{'='*60}")
            print(f"店铺: {store}（{len(products)} 个 ASIN）")
            print(f"{'='*60}")

            # 按店铺切换紫鸟浏览器：新链路每个店铺是独立调试端口，必须重连端口；
            # 仅按窗口标题切换（switch_window）只在同一端口内有效，会导致所有店铺
            # 都在首个店铺的浏览器里上传。
            port = None
            if resolve_port:
                try:
                    port = resolve_port(store)
                    if asyncio.iscoroutine(port):
                        port = await port
                except Exception as e:
                    print(f"[警告] 解析店铺 {store} 的紫鸟端口失败: {e}")
            if port:
                await self.browser.reconnect_cdp(f"http://127.0.0.1:{port}")
                self.page = self.browser.page
                print(f"[店铺] 已切换紫鸟: {store} (端口 {port})")
            else:
                await self.browser.switch_window(store)

            # 创建 OPR 表格（保存到 output_3）
            store_info = get_store_info(store)
            if not store_info:
                print(f"[错误] 未知店铺: {store}，跳过")
                store_results.append((store, False, "未知店铺"))
                continue
            file_path = self.create_opr_file(products, store, store_info["mandatory_info"])

            # 上传并等待审核
            success = await self.upload_opr_file(file_path, dry_run=dry_run)
            if dry_run:
                store_results.append((store, success, f"{len(products)} 个 ASIN 已选中文件待上传（dry-run）"))
                continue
            status = "成功" if success else "失败"
            for prod in products:
                self.state.save_sync_record(store, prod["asin"], status, detail="opr")
            self.state.set_checkpoint("opr3", store, "done" if success else "failed")
            store_results.append((store, success, f"{len(products)} 个 ASIN {status}"))

        print(f"\n[完成] 开启 OPR 流程完成")

        # 飞书通知：阶段完成统一触发（dry-run 不发送，避免误报"完成"）
        if dry_run:
            print("[演练] 跳过飞书通知")
            return
        try:
            from utils.feishu_util import FeishuNotifier
            lines = [f"- {store}: {msg}" for store, _, msg in store_results]
            all_ok = all(ok for _, ok, _ in store_results)
            FeishuNotifier().notify_stage_complete(
                "阶段三 开启OPR", all_ok,
                "\n".join(lines) or "无店铺处理",
            )
        except Exception as e:
            print(f"[飞书] 阶段通知失败: {e}")
