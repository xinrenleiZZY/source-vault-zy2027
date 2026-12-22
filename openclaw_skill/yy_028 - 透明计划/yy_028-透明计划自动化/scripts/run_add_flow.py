"""板块A 加入透明标签 - 分步执行脚本（带检查点 + 日志落盘）

每步：
1. 执行前写 checkpoint（state.db job_checkpoints 表）
2. 输出状态 + 写入 data/logs/run_*.log
3. 失败时可从上次断点续跑

用法：
    python scripts/run_add_flow.py --asins B0GXVTYSKJ,B0FR99SCSP          # 全流程
    python scripts/run_add_flow.py --asins ... --step fetch              # 从某步开始
    python scripts/run_add_flow.py --asins ... --only fetch,pair,build    # 只跑指定步

步骤编号：
    fetch   步骤1 获取数据（UPC全量 + Listing）→ 落盘 data/cache/*.json
    pair    步骤2 配对 UPC（选未使用且备注空 → 写备注 ASIN → 回读验证）
    build   步骤3 生成 ProductOnboardingTemplate（拷贝模板填 Brand/Title/GTIN/ASIN）
    upload  步骤4 上传透明计划网站（需紫鸟浏览器 + 对应店铺）
    sync    步骤5 同步到领星 transparencyManage（导入透明计划商品模板）
"""

import argparse
import asyncio
import json
import os
import requests
import subprocess
import sys
import time
import traceback
from datetime import datetime
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.state_store import StateStore
from config.settings import PROJECT_ROOT, DATA_DIR, OUTPUT_DIR, CACHE_DIR, LOG_DIR, LINGXING
from config.store_mapping import get_store_info, get_lingxing_account, normalize_shop_name, resolve_store_key
from utils.log_util import (
    enable_file_logging,
    log_info,
    log_error,
    log_warn,
    update_progress,
    record_feishu_trigger,
)

# UPC getList 接口（实时分页拉取，R1：配对不再依赖 fetch 落盘快照）
from scripts.upc_verify_api import BASE as UPC_LIST_URL

STEPS = ["fetch", "pair", "build", "upload", "sync"]


class FlowRunner:
    """板块A 分步执行器"""

    def __init__(self, asins: list, store_name: str = "", lx_port: int = 16600, dry_run: bool = False):
        self.asins = asins
        # 店铺名统一归一化为映射键：兼容 --store 传 Listing / 亚马逊后台店铺名
        # （如 Jollylife Direct -> Jollylife、Jollylife2 -> Jollylife）
        resolved = resolve_store_key(store_name) if store_name else None
        if resolved and resolved != store_name:
            log_info(f"[店铺] 归一化: {store_name} -> {resolved}")
        self.store = resolved or store_name
        self.lx_port = lx_port   # 步骤5 返回领星时连接的浏览器 CDP 端口（谷歌一开始启动的端口）
        self.dry_run = dry_run   # True=只演练不真实导入（步骤5 到导入弹窗即停）
        self.state = StateStore()
        # 执行期间共享的中间数据
        self.upc_map = {}          # {asin: upc}
        self.listing_map = {}      # {asin: {title, brand, shop, msku, fnsku}}
        self.onboarding_file = ""
        self.import_file = ""
        self._lx_ready = False     # 本次执行是否已完成领星保障（避免每步重复 auto_login）

    # ───────────── 检查点 ─────────────
    def _checkpoint(self, step: str, payload: str = ""):
        self.state.set_checkpoint("add_flow", self.store or "default", step, payload)
        log_info(f"[检查点] 步骤[{step}] 完成 | payload={payload[:100]}")

    def _mark_done(self, step: str, payload: str = ""):
        self.state.set_checkpoint("add_flow", self.store or "default", f"{step}:done", payload)

    def get_resume_step(self) -> str:
        """获取上次断点，返回下一步骤名"""
        cp = self.state.get_checkpoint("add_flow", self.store or "default")
        if not cp:
            return "fetch"
        step = cp.get("step", "")
        if step.endswith(":done"):
            step = step.split(":")[0]
        return step

    # ───────────── 领星登录保障（阶段一前置：确保 16600 浏览器在线 + 自动登录） ─────────────

    def _cookie_valid(self) -> bool:
        """用 .env 的 AK_FULL_COOKIE 试调 UPC getList（1 条）判断登录态是否有效"""
        from scripts.upc_verify_api import load_cookie, build_headers
        try:
            cookie = load_cookie()
            if not cookie:
                return False
            headers = build_headers(cookie)
            resp = requests.get(
                UPC_LIST_URL,
                params={"offset": 0, "length": 1, "search_date_type": 1,
                        "sort_field": "gmt_create", "sort_type": "desc",
                        "req_time_sequence": "/api/module/listingPublish/upc.manager/getList$$7"},
                headers=headers, timeout=15,
            )
            return str(resp.json().get("code")) in ("0", "1")
        except Exception:
            return False

    def _ensure_lx_session(self) -> bool:
        """阶段一领星登录保障：确保 16600 浏览器在线（自动启动）+ 登录态有效

        - 统一入口 ensure_lx_browser_ready 先强杀 16600 占用再启动，并完成多用户登录态管理
          （自动登录 + 捕获登录态 + 保存 + 刷新 .env 的 AK_FULL_COOKIE）；
        - 即使 .env Cookie 有效也必须确保浏览器在线：fetch/pair 走 HTTP 接口，
          但 sync 需按 CDP 连接 16600，浏览器未启动会 ECONNREFUSED；
        - 登录后浏览器保持打开（本项目需求）；
        - 无法自动登录（验证码/MFA）时提示人工在有头浏览器完成。
        """
        if self._lx_ready:
            return True
        if self._cookie_valid():
            log_info("[登录] 领星 Cookie 有效；仍确保 16600 浏览器在线（供后续 CDP 连接）")
        else:
            log_warn(f"[登录] 领星 Cookie 缺失或已失效，准备通过 {self.lx_port} 端口自动登录...")
        try:
            from login_logic.lingxing_api.browser_guard import ensure_lx_browser_ready
            state = ensure_lx_browser_ready(self.lx_port)
        except Exception as e:
            raise RuntimeError(f"领星浏览器/登录保障失败: {e}（浏览器保持打开，可在其中人工完成登录后重跑）") from e
        if not (state and state.get("token")):
            raise RuntimeError("领星自动登录未捕获到登录态（请人工在打开的浏览器完成登录后重跑）")
        self._lx_ready = True
        log_info(f"[登录] ✅ 领星浏览器就绪（端口 {self.lx_port}，uid={state.get('uid')}），保持打开")
        return True

    # ───────────── 步骤1：获取数据 ─────────────
    async def step_fetch(self):
        # 注：UPC 选池已改由"UPC 使用情况实时库"（allocate）管理，本步只拉 Listing
        log_info("===== 步骤1: 获取数据（Listing） =====")
        # 领星登录保障：Cookie 失效则打开 16600 浏览器自动登录并刷新 .env，浏览器保持打开
        await asyncio.to_thread(self._ensure_lx_session)
        from scripts.fetch_data import fetch_listing_all, save_json
        from scripts.upc_verify_api import load_cookie, build_headers

        cookie = load_cookie()
        if not cookie:
            raise RuntimeError("未找到 Cookie，请先填写 .env 的 AK_FULL_COOKIE")
        headers = build_headers(cookie)
        headers["referer"] = "https://huizhixin.lingxing.com/erp/listing"

        # Listing（按 ASIN）
        log_info(f"[获取] 拉取 Listing（{len(self.asins)} 个 ASIN）...")
        listing_items = await asyncio.to_thread(fetch_listing_all, headers, asins=self.asins)
        save_json("listing.json", {"fetched_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                                   "total": len(listing_items), "asins_filter": self.asins,
                                   "items": listing_items})

        # 解析为映射
        for it in listing_items:
            asin = it.get("asin")
            if asin:
                self.listing_map[asin] = {
                    "title": it.get("item_name", ""),
                    "brand": it.get("seller_brand", ""),
                    "shop": it.get("shop", ""),
                    "msku": it.get("msku", ""),
                    "fnsku": it.get("fnsku", ""),
                }
        for asin in self.asins:
            info = self.listing_map.get(asin)
            if info:
                log_info(f"[获取] {asin} | 品牌={info['brand']} | 标题={info['title'][:40]} | 店铺={info['shop']}")
            else:
                log_warn(f"[获取] {asin} 未在 Listing 中查到")
        self._mark_done("fetch")

    def _locate_data_file(self, filename: str) -> Path:
        """定位抓取数据文件：优先 data/output（阶段一产物），回退旧 data/cache"""
        p = OUTPUT_DIR / filename
        if p.exists():
            return p
        return CACHE_DIR / filename

    # ───────────── UPC 实时库 分配状态落盘（pair 产 → build 审核用，跨进程可读） ─────────────
    def _allocations_file(self) -> Path:
        return CACHE_DIR / "upc_allocations.json"

    def _load_allocations(self) -> dict:
        if self._allocations_file().exists():
            try:
                return json.loads(self._allocations_file().read_text(encoding="utf-8"))
            except Exception as e:
                log_warn(f"[分配] 读取分配状态失败: {e}")
        return {}

    def _save_allocations(self, data: dict):
        self._allocations_file().parent.mkdir(parents=True, exist_ok=True)
        self._allocations_file().write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        log_info(f"[分配] 已保存分配状态: {self._allocations_file()}")

    # ───────────── 步骤2：配对 UPC（UPC 实时库预分配 → 领星写备注 → 回读） ─────────────
    async def step_pair(self):
        log_info("===== 步骤2: 预分配 UPC（allocate）→ 写备注 ASIN → 回读验证 =====")
        # 领星登录保障：写备注/回读需要领星会话，失效则自动登录刷新（浏览器保持打开）
        await asyncio.to_thread(self._ensure_lx_session)
        from scripts.upc_verify_api import load_cookie, build_headers
        from api.upc_repo import allocate, UPCRepoError

        cookie = load_cookie()
        if not cookie:
            raise RuntimeError("未找到 Cookie，请先填写 .env 的 AK_FULL_COOKIE")
        headers = build_headers(cookie)

        # 1) 全部 ASIN 调 UPC 实时库预分配（服务端原子锁定池内 UPC；每批 ≤200）
        all_results = []
        batch_token = ""
        for i in range(0, len(self.asins), 200):
            chunk = self.asins[i:i + 200]
            log_info(f"[分配] 预分配 {len(chunk)} 个 ASIN（第 {i // 200 + 1} 批）...")
            try:
                body = await asyncio.to_thread(allocate, chunk, "板块A-阶段一")
            except UPCRepoError as e:
                log_error(f"[分配] 预分配失败: {e}")
                for asin in chunk:
                    self.state.add_error(self.store, asin, "pair", f"预分配失败: {e}")
                continue
            data = body.get("data") or {}
            cbatch = str(data.get("batch_token") or "").strip()
            batch_token = cbatch or batch_token
            for r in (data.get("results") or []):
                if not r.get("asin"):
                    continue
                item = dict(r)
                item["_batch_token"] = cbatch
                all_results.append(item)

        alloc_state = {
            "allocate_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "batch_token": batch_token,
            "items": {},
        }
        result_by_asin = {str(r.get("asin") or "").strip(): r for r in all_results}

        # 2) 逐 ASIN 处理预分配结果
        for asin in self.asins:
            r = result_by_asin.get(asin)
            if not r:
                log_warn(f"[配对] {asin} 预分配无返回结果，跳过")
                self.state.add_error(self.store, asin, "pair", "预分配无返回结果")
                continue
            status = r.get("status")
            upc = str(r.get("upc") or "").strip()
            pass_token = str(r.get("pass_token") or "").strip()

            if status == "no_available_upc":
                log_error(f"[配对] {asin} 池内无可分配 UPC（no_available_upc）")
                self.state.add_error(self.store, asin, "pair", "池内无可分配 UPC")
                continue

            if status == "confirmed":
                # 已完成审核：复用本地绑定/领星反查的 UPC，无需再写备注与审核
                upc = upc or self._resolve_existing_upc(headers, asin)
                if not upc:
                    log_error(f"[配对] {asin} 服务端已确认但本地/领星找不到其 UPC，需人工处理")
                    self.state.add_error(self.store, asin, "pair", "confirmed 但找不到 UPC")
                    continue
                log_info(f"[配对] {asin} 已审核确认 UPC={upc}（复用，跳过写备注与审核）")
                self.upc_map[asin] = upc
                self.state.save_upc_binding(asin, upc, self.store or "unknown")
                alloc_state["items"][asin] = {"upc": upc, "pass_token": pass_token,
                                              "status": status, "need_audit": False,
                                              "batch_token": r.get("_batch_token") or batch_token}
                continue

            if status != "allocated" or not upc:
                log_error(f"[配对] {asin} 分配异常状态: {status} upc={upc!r}")
                self.state.add_error(self.store, asin, "pair", f"分配异常状态: {status}")
                continue

            # 3) allocated：在领星把该 UPC 备注写成 ASIN → 回读验证
            verified = await self._write_remark_verify(headers, asin, upc)
            if not verified:
                self.state.add_error(self.store, asin, "pair", f"备注写入未生效: {upc}")
                continue
            self.upc_map[asin] = upc
            self.state.save_upc_binding(asin, upc, self.store or "unknown")
            alloc_state["items"][asin] = {
                "upc": upc,
                "pass_token": pass_token,
                "batch_token": r.get("_batch_token") or batch_token,
                "status": status,
                "need_audit": True,
                "reused": bool(r.get("reused")),
                "usage_result": {
                    "is_used_desc": str(verified.get("is_used_desc") or ""),
                    "remark": asin,
                    "use_time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    "use_user_name": "板块A自动化",
                },
            }
            log_info(f"[配对] {asin} -> UPC {upc}（已写备注，待审核）")

        self._save_allocations(alloc_state)
        log_info(f"[配对] 结果: {json.dumps(self.upc_map, ensure_ascii=False)}")
        self._mark_done("pair")

    async def _write_remark_verify(self, headers: dict, asin: str, upc: str):
        """在领星把 UPC 备注写为 ASIN 并回读确认（幂等：备注已相等则跳过写入）

        Returns:
            回读到的 UPC 条目 dict（含 id/is_used_desc），失败返回 None
        """
        from scripts.upc_pair_test import get_upc_item, write_remark

        item = None
        for _ in range(3):
            item = await asyncio.to_thread(get_upc_item, headers, upc)
            if item:
                break
            await asyncio.sleep(1)
        if not item:
            log_error(f"[配对] {asin} 按 UPC 查询失败: {upc}")
            return None

        remark = str(item.get("remark") or "").strip()
        if remark != asin:
            resp = await asyncio.to_thread(write_remark, headers, item.get("id"), asin)
            code = resp.get("code")
            log_info(f"[配对] {upc} -> {asin} | 写入 code={code} msg={str(resp.get('msg'))[:60]}")
            if str(code) not in ("0", "1"):
                log_error(f"[配对] {upc} 写备注接口异常: code={code}")
                return None
            await asyncio.sleep(1)

        # 回读验证：实时 getList 按 UPC 反查，确认备注已填写成功（重试 3 次应对接口延迟）
        for _ in range(3):
            verified = await asyncio.to_thread(get_upc_item, headers, upc)
            r_remark = str((verified or {}).get("remark") or "").strip()
            if r_remark == asin:
                log_info(f"[配对] 回读验证: UPC={upc} id={(verified or {}).get('id')} "
                         f"备注={r_remark!r} 状态={(verified or {}).get('is_used_desc')} -> ✅ 成功")
                return verified
            await asyncio.sleep(1)
        log_error(f"[配对] 回读验证失败: UPC={upc} 期望备注={asin}")
        return None

    def _resolve_existing_upc(self, headers: dict, asin: str) -> str:
        """已审核确认(confirmed)的 ASIN：本地绑定优先，其次领星按 remark==ASIN 反查"""
        binding = self.state.get_upc_binding(asin)
        if binding and binding.get("upc"):
            return binding["upc"]
        return self._find_binding_by_asin(headers, asin)

    def _fetch_upc_page(self, headers: dict, offset: int = 0, length: int = 100) -> list:
        """实时拉取一页 UPC 列表（getList）"""
        params = {
            "offset": offset, "length": length, "search_date_type": 1,
            "sort_field": "gmt_create", "sort_type": "desc",
            "req_time_sequence": "/api/module/listingPublish/upc.manager/getList$$7",
        }
        resp = requests.get(UPC_LIST_URL, params=params, headers=headers, timeout=20)
        return (resp.json().get("data") or {}).get("list") or []

    def _find_binding_by_asin(self, headers: dict, asin: str, max_items: int = 5000) -> str:
        """实时分页 getList，反查备注 == ASIN 的 UPC"""
        offset = 0
        while offset < max_items:
            items = self._fetch_upc_page(headers, offset=offset)
            for item in items:
                if isinstance(item, dict) and str(item.get("remark") or "").strip() == asin:
                    return str(item.get("commodity_code") or "")
            if len(items) < 100:
                break
            offset += 100
        return ""

    def _scan_bound_upcs_by_asin(self, headers: dict, max_items: int = 5000) -> dict:
        """实时分页 getList，聚合 {ASIN(备注): [UPC 条目, ...]}（仅备注非空）

        用于识别「同一个 ASIN 的备注挂在多个 UPC 上」的重复绑定：
        除本次新分配的 UPC 外，其余都是被取代、进入弃用列表的旧 UPC。
        """
        mapping: dict = {}
        offset = 0
        while offset < max_items:
            items = self._fetch_upc_page(headers, offset=offset)
            for item in items:
                if not isinstance(item, dict):
                    continue
                remark = str(item.get("remark") or "").strip()
                if remark:
                    mapping.setdefault(remark, []).append(item)
            if len(items) < 100:
                break
            offset += 100
        return mapping

    def _load_listing_from_cache(self):
        """从 data/output/listing.json 加载 listing_map（供单独跑 build 步骤时使用）"""
        cache_file = self._locate_data_file("listing.json")
        if not cache_file.exists():
            return
        try:
            data = json.loads(cache_file.read_text(encoding="utf-8"))
            for it in data.get("items", []):
                asin = it.get("asin")
                if asin:
                    self.listing_map[asin] = {
                        "title": it.get("item_name", ""),
                        "brand": it.get("seller_brand", ""),
                        "shop": it.get("shop", ""),
                        "msku": it.get("msku", ""),
                        "fnsku": it.get("fnsku", ""),
                    }
            log_info(f"[模板] 从缓存加载 Listing {len(self.listing_map)} 条")
        except Exception as e:
            log_warn(f"[模板] 读取 listing 缓存失败: {e}")

    def _discover_latest_onboarding_file(self):
        """自动发现 data/output 目录最新生成的 ProductOnboardingTemplate 文件"""
        if not OUTPUT_DIR.exists():
            return
        candidates = sorted(
            OUTPUT_DIR.glob("ProductOnboardingTemplate-*.xlsm"),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        if candidates:
            self.onboarding_file = str(candidates[0])
            log_info(f"[上传] 自动发现模板文件: {self.onboarding_file}")

    # ───────────── 步骤3：生成 ProductOnboardingTemplate ─────────────
    async def step_build(self):
        log_info("===== 步骤3: 生成 ProductOnboardingTemplate =====")
        # 确保 listing_map 有数据：若本进程未 fetch，从落盘 JSON 加载
        if not self.listing_map:
            self._load_listing_from_cache()
        # 确保 upc_map 有数据：若本进程未 pair，从 state.db 加载
        if not self.upc_map:
            for asin in self.asins:
                binding = self.state.get_upc_binding(asin)
                if binding:
                    self.upc_map[asin] = binding["upc"]

        # R2：目标店铺推断——优先显式 --store；否则取第一个能匹配店铺映射的 ASIN
        store_info = get_store_info(self.store) if self.store else None
        if not store_info:
            for asin in self.asins:
                shop = self.listing_map.get(asin, {}).get("shop", "") or ""
                key = resolve_store_key(shop)
                if key:
                    self.store = key
                    store_info = get_store_info(key)
                    break
            if store_info:
                log_info(f"[模板] 按 Listing 店铺推断: {self.store}")
        map_brand = (store_info or {}).get("brand", "")

        products = []
        skipped = []
        for asin in self.asins:
            upc = self.upc_map.get(asin)
            if not upc:
                log_warn(f"[模板] {asin} 无 UPC，跳过")
                skipped.append((asin, "无 UPC"))
                continue
            info = self.listing_map.get(asin, {})

            # R2a 店铺一致性：Listing 店铺与目标店铺解析到同一映射键才允许写入同一文件
            shop = (info.get("shop", "") or "")
            actual_store = resolve_store_key(shop) or normalize_shop_name(shop) or shop
            if self.store and actual_store and actual_store != self.store:
                log_error(f"[模板] {asin} 店铺不一致: 目标={self.store} 实际={actual_store}（Listing shop={shop}），拒绝写入")
                self.state.add_error(self.store, asin, "build",
                                     f"店铺不一致: 目标={self.store} 实际={actual_store}")
                skipped.append((asin, "店铺不一致"))
                continue

            # R2b 品牌一致性：映射表品牌与 Listing 品牌不一致时拒绝（宁缺勿错，保证文件 100% 精准）
            listing_brand = info.get("brand", "")
            brand_name = map_brand or listing_brand
            if map_brand and listing_brand and map_brand != listing_brand:
                log_error(f"[模板] {asin} 品牌不一致: 映射表={map_brand} Listing={listing_brand}，拒绝写入")
                self.state.add_error(self.store or shop or "", asin, "build",
                                     f"品牌不一致: 映射表={map_brand} Listing={listing_brand}")
                skipped.append((asin, "品牌不一致"))
                continue

            # 配套校验：Listing 数据缺失（品牌/标题为空）的 ASIN 不带病写入
            title = info.get("title", "")
            if not brand_name or not title:
                log_error(f"[模板] {asin} Listing 数据缺失（brand={brand_name!r} title={title!r}），拒绝写入")
                self.state.add_error(self.store or shop or "", asin, "build", "Listing 数据缺失")
                skipped.append((asin, "Listing 数据缺失"))
                continue

            products.append({
                "asin": asin,
                "gtin": upc,
                "product-title": title,
                "brand-name": brand_name,
                "sku": info.get("msku", ""),
                "fnsku": info.get("fnsku", ""),
            })

        if skipped:
            log_warn(f"[模板] 本次跳过 {len(skipped)} 个 ASIN: {skipped}")
        if not products:
            raise RuntimeError("没有可写入模板的产品数据（全部 ASIN 被跳过，详见上方日志）")

        from utils.excel_util import create_onboarding_excel, verify_onboarding_excel

        date_str = datetime.now().strftime("%Y%m%d")
        output_path = str(OUTPUT_DIR / f"ProductOnboardingTemplate-{self.store or 'Unknown'}-{date_str}.xlsm")
        create_onboarding_excel(products, output_path, map_brand)
        log_info(f"[模板] 已生成: {output_path}")
        for p in products:
            log_info(f"[模板] {p['asin']} | Brand={p['brand-name']} | GTIN={p['gtin']} | Title={(p['product-title'] or '')[:40]}")

        # R7 交付校验：读回逐字段断言（GTIN/UPC 唯一、Label=4、Identifier=GTIN、逐 ASIN 比对）
        ok_verify, errors = verify_onboarding_excel(output_path, products)
        if not ok_verify:
            detail = "\n".join(f"  第{e['row']}行 {e['field']}: {e['msg']}" for e in errors[:20])
            raise RuntimeError(f"模板文件未通过交付校验，已拒绝进入上传:\n{detail}\n文件保留待人工检查: {output_path}")
        log_info(f"[模板] 交付校验通过（{len(products)} 行，GTIN/UPC 无重复）")
        self.onboarding_file = output_path

        # UPC 实时库审核：读表格 GTIN/ASIN 列 → 调 audit；失败等 60s 重试，最多 3 次，仍失败结束阶段一
        await self._audit_onboarding(output_path, products)
        self._mark_done("build")

    async def _audit_onboarding(self, output_path: str, products: list):
        """生成文件后的 UPC 审核（读表格列值，与预分配通行证配对后调 audit）

        失败策略：等待 60 秒重试，最多 3 次；3 次仍失败则抛出 RuntimeError
        （含失败报告），由主流程终止阶段一（不再 upload / sync）。
        """
        from api.upc_repo import audit, UPCRepoError
        from utils.excel_util import read_onboarding_rows

        alloc = self._load_allocations()
        alloc_items = alloc.get("items") or {}

        # 读表格 GTIN/ASIN 列（GTIN=UPC、ASIN 原样）
        file_rows = read_onboarding_rows(output_path)
        row_map = {r["asin"]: r["gtin"] for r in file_rows}

        # 只审本批 allocated 且有通行证的 ASIN（confirmed/历史复用项已在 pair 标 need_audit=False）
        to_audit = []
        for p in products:
            asin = str(p.get("asin") or "").strip()
            it = alloc_items.get(asin) or {}
            if not it.get("need_audit") or not it.get("pass_token"):
                continue
            gtin = str(row_map.get(asin) or p.get("gtin") or it.get("upc") or "").strip()
            to_audit.append({
                "pass_token": it["pass_token"],
                "asin": asin,
                "upc": gtin,
                "usage_result": it.get("usage_result") or {"remark": asin},
            })
        if not to_audit:
            log_info("[审核] 文件内无可审项（全部为已确认/历史复用），跳过 UPC 审核")
            return

        # 提醒（只告警，不拦截）：确认使用前，检测本批 ASIN 是否已有旧 UPC 绑定其 ASIN 备注
        await self._warn_replaced_upc(to_audit)

        # 每组显式带 pass_token 独立核验，不传 batch_token：
        # pass_token 可能属于历史 allocate 批次（reused 复用），与本次批次不符会 batch_mismatch。
        log_info(f"[审核] 待审核 {len(to_audit)} 个 ASIN（按 pass_token 独立核验）")

        failures = None
        for attempt in range(1, 4):
            payload = {"items": to_audit}
            try:
                body = await asyncio.to_thread(audit, payload)
            except UPCRepoError as e:
                log_error(f"[审核] 第 {attempt} 次调用失败: {e}")
                failures = [{"asin": "-", "upc": "-", "result": "failed", "reasons": [str(e)]}]
            else:
                res = (body.get("data") or {}).get("results") or []
                failed_all = [x for x in res if x.get("result") != "passed"]
                # 通过的组回写审核凭证到分配状态
                for x in res:
                    if x.get("result") == "passed":
                        it = alloc_items.setdefault(str(x.get("asin") or ""), {})
                        it["audited"] = True
                        it["audit_token"] = x.get("audit_token")
                        it["audit_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                self._save_allocations(alloc)
                if not failed_all:
                    log_info(f"[审核] ✅ 全部通过（{len(res)} 个），audit_token 已签发并回写分配状态")
                    return
                failures = failed_all
                reasons_txt = "; ".join(
                    f"{x.get('asin')}:{','.join(x.get('reasons') or [])}" for x in failed_all)
                if attempt < 3:
                    log_warn(f"[审核] 第 {attempt} 次未通过（{len(failed_all)} 个失败），等待 60 秒后重试 | {reasons_txt}")
                    await asyncio.sleep(60)

        # 3 次仍失败：输出失败报告并结束阶段一
        detail_lines = []
        for x in (failures or []):
            detail_lines.append(
                f"  ASIN={x.get('asin')} UPC={x.get('upc')} result={x.get('result')} "
                f"reasons={','.join(x.get('reasons') or [])}")
        for p in products:
            self.state.add_error(self.store or "", str(p.get("asin") or ""), "audit", "UPC 审核连续 3 次未通过")
        raise RuntimeError(
            "UPC 审核连续 3 次未通过，阶段一终止（不进入上传）：\n" + "\n".join(detail_lines) + "\n"
            "提示：服务端默认只校验 remark==ASIN（UPC 未使用也通过）；若你方开启了 AUDIT_REQUIRE_USED=true "
            "才会因 UPC 未标记'已使用'被拒，需在实时库 .env 改回 false 后重建。")

    async def _warn_replaced_upc(self, to_audit: list):
        """确认使用(审核)前的提醒：本批 ASIN 若已有旧 UPC 绑定了相同备注，说明该 ASIN
        已被分配了新 UPC、旧 UPC 进入系统弃用列表（备注非空），仅告警提示人工清理。

        范围：只检测本次「确认使用」这批 ASIN（当天操作），不做历史全库回扫。
        仅输出提醒日志，不改变任何分配/审核行为。
        """
        try:
            from scripts.upc_verify_api import load_cookie, build_headers
            cookie = load_cookie()
            if not cookie:
                return
            headers = build_headers(cookie)
            bound = await asyncio.to_thread(self._scan_bound_upcs_by_asin, headers)
        except Exception as e:
            log_warn(f"[提醒] 旧 UPC 弃用检测跳过（查询失败: {e}）")
            return

        for it in to_audit:
            asin = str(it.get("asin") or "").strip()
            new_upc = str(it.get("upc") or "").strip()
            olds = [str(x.get("commodity_code") or "") for x in bound.get(asin, [])
                    if str(x.get("commodity_code") or "").strip() != new_upc]
            if olds:
                log_warn(
                    f"[提醒] 确认使用 ASIN={asin} 新UPC={new_upc} 原UPC={','.join(olds)}："
                    f"该UPC原绑定的ASIN已使用新的UPC，原UPC进入系统弃用列表（备注非空），"
                    f"如需要重新启用，请手动清空原UPC备注。"
                )

    # ───────────── 步骤4：上传透明计划网站（需紫鸟） ─────────────
    async def step_upload(self):
        log_info("===== 步骤4: 上传透明计划网站（紫鸟店铺 → enrollment/upload） =====")
        # 模板文件：优先内存中的，否则自动发现 data/output 最新生成的
        if not self.onboarding_file:
            self._discover_latest_onboarding_file()
        if not self.onboarding_file:
            raise RuntimeError("未找到已生成的 ProductOnboardingTemplate 文件（先跑 build 步骤）")
        log_info(f"[上传] 使用模板: {self.onboarding_file}")

        # 确保 listing_map 有数据（单独跑 upload 时从缓存加载）
        if not self.listing_map:
            self._load_listing_from_cache()
        # 确保 upc_map 有数据（单独跑 upload 时从 state.db 加载）
        if not self.upc_map:
            for asin in self.asins:
                binding = self.state.get_upc_binding(asin)
                if binding:
                    self.upc_map[asin] = binding["upc"]

        # 按 Listing 店铺分组（需求：不可跨店铺上传到同一表格/店铺）
        # 分组键统一为映射键，避免 "Jollylife" 与 "Jollylife Direct" 被当成两个店铺
        groups = {}  # 店铺名 -> [(asin, upc, title, brand)]
        for asin in self.asins:
            info = self.listing_map.get(asin, {})
            shop = info.get("shop", "")
            store = (resolve_store_key(shop) or resolve_store_key(self.store)
                     or normalize_shop_name(shop) or self.store or "unknown")
            groups.setdefault(store, []).append({
                "asin": asin,
                "upc": self.upc_map.get(asin, ""),
                "title": info.get("title", ""),
                "brand": info.get("brand", ""),
            })
        log_info(f"[上传] 按店铺分组: { {k: len(v) for k, v in groups.items()} }")

        # 生成各店铺的模板文件（与当前 store 不同，或本进程未跑 build 时现生成）
        uploaded_files = {}
        for store, prods in groups.items():
            file_path = self.onboarding_file
            if store != self.store or not file_path or not os.path.exists(file_path):
                from utils.excel_util import create_onboarding_excel, verify_onboarding_excel
                date_str = datetime.now().strftime("%Y%m%d")
                file_path = str(OUTPUT_DIR / f"ProductOnboardingTemplate-{store}-{date_str}.xlsm")
                create_onboarding_excel(prods, file_path, prods[0].get("brand", ""))
                ok_v, errs = verify_onboarding_excel(file_path, prods)
                if not ok_v:
                    detail = "\n".join(f"  第{e['row']}行 {e['field']}: {e['msg']}" for e in errs[:10])
                    log_error(f"[上传] 店铺 {store} 专属模板未通过交付校验，中止上传该店:\n{detail}")
                    self.state.add_error(store, "", "upload", "专属模板交付校验失败")
                    continue
                log_info(f"[上传] 店铺 {store} 专属模板已生成并通过校验: {file_path}")
            uploaded_files[store] = file_path

        # 连接紫鸟并逐个店铺上传（整个流程在单线程内执行，避免 Playwright sync API 跨线程）
        for store, file_path in uploaded_files.items():
            log_info(f"[上传] ==== 店铺 {store} ====")
            ok = await asyncio.to_thread(self._upload_to_transparency, store, file_path)
            if not ok:
                self.state.add_error(store, "", "upload", "上传透明计划失败")
        self._mark_done("upload")

    def _upload_to_transparency(self, store: str, file_path: str) -> bool:
        """单线程内完成：连接紫鸟 → 跳转上传页 → 弹窗处理 → 上传文件 → 等预览 → 点击确认按钮提交"""
        from login_logic.ziniao_client import connect_ziniu_and_get_page
        # 业务别名 -> 紫鸟真实子账号店铺名（如 Climber2021 -> 刘建峰new）
        from config.store_mapping import get_ziniao_store_name
        ziniao_store = get_ziniao_store_name(store) or store
        try:
            pw, page = connect_ziniu_and_get_page(ziniao_store)
        except Exception as e:
            log_error(f"[上传] 紫鸟启动店铺 {store}({ziniao_store}) 失败: {e}")
            return False
        try:
            # 跳转上传页（直接进入 spreadsheet 上传视图）
            url = "https://transparency.amazon.com/v2/products/enrollment/upload"
            log_info(f"[上传] 打开: {url}")
            page.goto(url, wait_until="domcontentloaded", timeout=60000)
            time.sleep(5)

            # 处理 Acknowledge 弹窗（Updated Transparency Labeling Standards 等提示）
            try:
                ack = page.get_by_text("Acknowledge", exact=True)
                if ack.count() > 0:
                    ack.first.click(timeout=5000)
                    log_info("[上传] 已点击 Acknowledge 弹窗确认")
                    time.sleep(2)
            except Exception as e:
                log_warn(f"[上传] Acknowledge 弹窗处理失败: {e}")

            # 上传文件（file input / shadow DOM #select-file）
            ok = self._upload_via_page(page, file_path)
            if not ok:
                log_error(f"[上传] {store} 文件上传失败")
                return False

            # 等待文件出现在预览/校验结果表格，随后点击确认按钮完成提交
            previewed = self._wait_upload_preview(page, timeout=180)
            if not previewed:
                log_error(f"[上传] {store} 未捕获到预览结果，无法提交")
                return False
            time.sleep(2)
            if not self._click_submit(page):
                log_error(f"[上传] {store} 预览已出现但未点到确认按钮")
                return False
            log_info(f"[上传] {store} 文件已提交（预览 → 确认按钮已点击）")
            time.sleep(5)  # 留出提交回执/页面跳转时间
            return True
        finally:
            # 断开 Playwright 驱动，但不关闭浏览器窗口（店铺窗口保留可复用）。
            # 必须 stop：sync 会话的事件循环会一直“运行中”并残留在
            # asyncio.to_thread 的复用线程里，后续步骤再调
            # sync_playwright().start() 会抛
            # "It looks like you are using Playwright Sync API inside the asyncio loop"。
            try:
                pw.stop()
            except Exception:
                pass

    def _upload_via_page(self, page, file_path: str) -> bool:
        """在页面上传文件：优先 file input，其次 #select-file shadow DOM"""
        try:
            file_input = page.locator('input[type="file"]')
            if file_input.count() > 0:
                file_input.first.set_input_files(file_path)
                log_info("[上传] 已通过 file input 直接赋值")
                return True
        except Exception as e:
            log_warn(f"[上传] file input 失败: {e}")
        try:
            with page.expect_file_chooser(timeout=10000) as fc_info:
                page.locator("#select-file button").first.click(timeout=5000)
            fc = fc_info.value
            fc.set_files(file_path)
            log_info("[上传] 已通过 #select-file + file_chooser 上传")
            return True
        except Exception as e:
            log_warn(f"[上传] #select-file 上传失败: {e}")
        return False

    def _click_submit(self, page, timeout: int = 20) -> bool:
        """预览出现后点击“确认/提交”按钮，真正提交本次 enrollment 作业。

        真实按钮为 <kat-button data-tp-metric="submit-upload">（kat-* Web Component，
        非原生 button，Playwright 的 is_enabled 检测不到其 disabled 属性，故用 JS 读取）。
        解析完成前按钮处于 disabled 属正常，此时继续等待；超时则打印页面按钮文案便于定位。
        """
        candidates = (
            'kat-button[data-tp-metric="submit-upload"]',
            '[data-tp-metric="submit-upload"]',
            "kat-button:has-text('Submit')",
        )
        deadline = time.time() + timeout
        while time.time() < deadline:
            for sel in candidates:
                try:
                    loc = page.locator(sel).first
                    if loc.count() == 0 or not loc.is_visible():
                        continue
                    if loc.evaluate(
                        "el => el.disabled === true || el.hasAttribute('disabled')"
                        " || el.getAttribute('aria-disabled') === 'true'"
                    ):
                        continue
                    loc.evaluate("el => el.click()")
                    log_info(f"[上传] 已点击确认按钮（命中: {sel}）")
                    return True
                except Exception:
                    continue
            time.sleep(2)
        try:
            labels = page.evaluate("""() => Array.from(
                document.querySelectorAll('button, kat-button, [role=button]')
            ).map(el => (el.innerText || el.textContent || '').trim()).filter(Boolean)""")
            log_warn(f"[上传] 未定位到确认按钮，页面可见按钮文案: {labels}")
        except Exception:
            pass
        return False

    def _wait_upload_preview(self, page, timeout: int = 180) -> bool:
        """上传文件后等待预览：等待文件行的解析/校验结果出现在预览表格

        亚马逊透明度 enrollment/upload 页面在选中文件后，会在下方 kat-table 生成对应行，
        展示文件的解析/预览状态。此处仅监测预览是否出现，提交动作交给 _click_submit。
        """
        elapsed = 0
        while elapsed < timeout:
            time.sleep(5)
            elapsed += 5
            try:
                data = page.evaluate("""() => {
                    const row = document.querySelector(
                        "#root > main > section > kat-table > kat-table-body > kat-table-row"
                    );
                    return {
                        has_row: !!row,
                        text: (document.body ? document.body.innerText : "")
                    };
                }""")
                if data.get("has_row"):
                    log_info(f"[上传] 预览表格已出现文件行（{elapsed}s 后）")
                    body = data.get("text") or ""
                    if any(k in body for k in ("Completed", "In Progress", "Failed")):
                        log_info("[上传] 预览区已展示解析状态")
                    return True
            except Exception:
                pass
        log_warn("[上传] 等待预览超时（文件可能仍在解析），已停止在预览阶段")
        return False

    # ───────────── 步骤5：同步到领星 ─────────────
    async def step_sync(self):
        log_info("===== 步骤5: 同步到领星 transparencyManage =====")
        # 领星保障：确保 16600 浏览器在线 + 登录态有效（单独跑 sync 时尤其需要）
        await asyncio.to_thread(self._ensure_lx_session)
        # 确保 listing_map 有数据（单独跑 sync 时从缓存加载）
        if not self.listing_map:
            self._load_listing_from_cache()
        # 确保 upc_map 有数据（单独跑 sync 时从 state.db 加载）
        if not self.upc_map:
            for asin in self.asins:
                binding = self.state.get_upc_binding(asin)
                if binding:
                    self.upc_map[asin] = binding["upc"]
        # 从 Listing 店铺推断 store（若未显式指定），按本次 ASIN 逐个匹配，保证同步到对应店铺
        if not self.store:
            for asin in self.asins:
                info = self.listing_map.get(asin, {})
                shop = info.get("shop", "") or ""
                store = resolve_store_key(shop) or normalize_shop_name(shop)
                if store:
                    self.store = store
                    break
            if self.store:
                log_info(f"[同步] 按 Listing 店铺推断: {self.store}")

        # 生成导入透明计划商品模板
        products = []
        for asin in self.asins:
            info = self.listing_map.get(asin, {})
            products.append({
                "asin": asin,
                "gtin": self.upc_map.get(asin, ""),
                "msku": info.get("msku", ""),
                "fnsku": info.get("fnsku", ""),
                "title": info.get("title", ""),
                "brand": info.get("brand", ""),
            })
        from utils.excel_util import create_import_excel
        store_info = get_store_info(self.store) if self.store else None
        account = (store_info or {}).get("lingxing_account", "") or self.store or ""
        date_str = datetime.now().strftime("%Y%m%d")
        import_file = str(OUTPUT_DIR / f"导入透明计划商品-{self.store}-{date_str}.xlsx")
        create_import_excel(products, import_file, account)
        self.import_file = import_file
        log_info(f"[同步] 已生成导入模板: {import_file}")

        # 连接紫鸟 → 领星 transparencyManage 导入（单线程执行，避免跨线程）
        await asyncio.to_thread(self._sync_to_lingxing, import_file, self.dry_run)
        self._mark_done("sync")

    def _sync_to_lingxing(self, import_file: str, dry_run: bool = False) -> bool:
        """单线程内完成：连接已启动的谷歌浏览器（CDP）→ 注入领星 Cookie → transparencyManage → 导入商品/产品 → 上传模板

        dry_run=True 时只演练：连接/注入/打开页面/点击导入按钮/确认弹窗出现，不真实上传导入文件。
        """
        try:
            pw, page = self._connect_browser_by_port(self.lx_port)
        except Exception as e:
            log_error(f"[同步] 连接浏览器(端口 {self.lx_port})失败: {e}")
            self.state.add_error(self.store, "", "sync", f"连接浏览器失败: {e}")
            return False
        try:
            # 注入领星 Cookie，免密登录
            try:
                from scripts.upc_verify_api import load_cookie
                cookie_str = load_cookie()
                if cookie_str:
                    page.context.add_cookies(self._cookie_str_to_list(cookie_str))
                    log_info("[同步] 已注入领星 Cookie")
                else:
                    log_warn("[同步] 未读取到 AK_FULL_COOKIE，领星可能未登录")
            except Exception as e:
                log_warn(f"[同步] 注入 Cookie 失败: {e}")

            page.goto("https://huizhixin.lingxing.com/erp/transparencyManage",
                      wait_until="domcontentloaded", timeout=60000)
            # 等待 SPA 加载稳定（避免导航期间 evaluate 上下文被销毁）
            try:
                page.wait_for_load_state("networkidle", timeout=30000)
            except Exception:
                pass
            time.sleep(3)
            # 登录态检查（重试容错导航）
            body = ""
            for _ in range(3):
                try:
                    body = page.evaluate("document.body ? document.body.innerText : ''")
                    if body:
                        break
                except Exception:
                    time.sleep(2)
            if "账号登录" in body[:200] or "登录" in page.url.lower():
                log_error("[同步] 领星未登录，无法同步")
                self.state.add_error(self.store, "", "sync", "领星未登录")
                return False
            # 点击导入商品（第一次：页面主按钮）
            btn1 = ("#root-app > div > div.transparency-product.ak-relevance-order-table.tab-container "
                    "> div.ak-operate-wrapper > div.ak-operate-section.el-row "
                    "> button.el-button.import-product.el-button--default.el-button--small.is-round")
            if page.locator(btn1).count() > 0:
                page.locator(btn1).first.click(timeout=8000)
                log_info("[同步] 已点击页面'导入商品'按钮")
            else:
                page.locator("button:has-text('导入商品')").first.click(timeout=8000)
                log_info("[同步] 已点击'导入商品'（文本匹配）")
            time.sleep(1)
            # 弹窗内导入商品（第二次）：仅在上传组件未出现时才点击
            if page.locator("input[type=file]").count() == 0:
                btn2 = "#import-wrapper > div.basic-btn > div > div > button"
                if page.locator(btn2).count() > 0:
                    page.locator(btn2).first.click(timeout=8000)
                    log_info("[同步] 已点击弹窗'导入商品'按钮")
                else:
                    page.locator("#import-wrapper button").first.click(timeout=8000)
                    log_info("[同步] 已点击弹窗按钮（回退）")
            else:
                log_info("[同步] 已检测到上传组件，跳过弹窗第二次按钮")
            time.sleep(1)
            # dry-run：已验证到导入弹窗，跳过真实上传（导入文件）
            if dry_run:
                log_info("[同步] dry-run: 已到达导入弹窗，跳过真实上传（不导入）")
                self._close_sync_dialog(page, log_warn)
                return True
            # 上传文件
            ok = self._upload_via_page(page, import_file)
            log_info(f"[同步] 导入模板上传: {'成功' if ok else '失败'}")
            if ok:
                time.sleep(5)  # 等待导入结果返回
            # 检查失败原因按钮
            try:
                if page.locator("text=下载失败原因").count() > 0:
                    page.locator("text=下载失败原因").first.click()
                    log_warn("[同步] 存在失败记录，已下载失败原因")
            except Exception:
                pass
            # 关闭导入弹窗：先按 ESC（若有效），未关闭则点击右上角关闭按钮
            self._close_sync_dialog(page, log_warn)
            return ok
        finally:
            # 断开 Playwright 驱动，但不关闭浏览器窗口（浏览器窗口保留可复用）。
            # 必须 stop：否则该 sync 会话的事件循环会残留在 asyncio.to_thread
            # 的复用线程里，后续再次 sync_playwright().start() 会抛
            # "It looks like you are using Playwright Sync API inside the asyncio loop"。
            try:
                pw.stop()
            except Exception:
                pass

    def _close_sync_dialog(self, page, log_warn_fn):
        """关闭导入弹窗：先按 ESC（若有效），未关闭则点击右上角关闭按钮"""
        import time as _t

        def _dialog_open():
            try:
                return page.locator(".el-dialog:visible, [role=dialog]:visible").count() > 0
            except Exception:
                return False
        try:
            page.keyboard.press("Escape")
            _t.sleep(1)
        except Exception:
            pass
        if _dialog_open():
            log_warn_fn("[同步] ESC 未关闭弹窗，改用关闭按钮")
            try:
                close_sel = (".el-dialog:visible .el-dialog__headerbtn, "
                             "[role=dialog]:visible .el-dialog__headerbtn")
                if page.locator(close_sel).count() > 0:
                    page.locator(close_sel).first.click(timeout=5000)
                    log_info("[同步] 已点击关闭按钮关闭导入弹窗")
                else:
                    log_warn_fn("[同步] 未找到弹窗关闭按钮")
            except Exception as e:
                log_warn_fn(f"[同步] 关闭导入弹窗失败: {e}")
        else:
            log_info("[同步] 已按 ESC 关闭导入弹窗")

    @staticmethod
    def _cookie_str_to_list(cookie_str: str, domain: str = "huizhixin.lingxing.com") -> list:
        """把 "k=v; k2=v2" Cookie 串解析为 Playwright add_cookies 所需的列表"""
        out = []
        for part in cookie_str.split(";"):
            part = part.strip()
            if not part or "=" not in part:
                continue
            name, _, value = part.partition("=")
            name = name.strip()
            value = value.strip()
            if not name:
                continue
            out.append({"name": name, "value": value, "domain": domain, "path": "/"})
        return out

    @staticmethod
    def _connect_browser_by_port(port: int):
        """连接已启动的浏览器 CDP 端口（谷歌一开始启动的端口），返回 (pw, page)

        优先复用非扩展、非空白的普通标签页；无可用标签页则新建。
        注意：Playwright sync API 绑定线程，调用方需确保后续操作在同一线程内。
        """
        from playwright.sync_api import sync_playwright
        pw = sync_playwright().start()
        try:
            browser = pw.chromium.connect_over_cdp(f"http://127.0.0.1:{port}")
            ctx = browser.contexts[0] if browser.contexts else None
            if not ctx:
                raise RuntimeError("浏览器无上下文（可能未正常开启调试端口）")
            page = None
            for p in ctx.pages:
                if not p.url.startswith("chrome-extension://") and p.url != "about:blank":
                    page = p
                    break
            if not page:
                page = ctx.new_page()
            return pw, page
        except Exception:
            pw.stop()
            raise


async def run_add_flow(asins: list, store: str = "", lx_port: int = 16600,
                       dry_run: bool = False, step: str = "", only: str = "") -> int:
    """阶段一（加入透明标签）新逻辑：fetch → pair(allocate 预分配→写备注→回读) → build(生成模板后 audit) → upload → sync

    返回 0=成功，1=失败。供 main.py add 直接调用，也可由本脚本 CLI 调用。
    """
    runner = FlowRunner(asins, store, lx_port=lx_port, dry_run=dry_run)

    # 需要执行的步骤
    if only:
        todo = [s.strip() for s in only.split(",") if s.strip() in STEPS]
    else:
        start = step or runner.get_resume_step()
        start_idx = STEPS.index(start) if start in STEPS else 0
        todo = STEPS[start_idx:]

    log_info(f"[开始] 执行步骤: {todo}")
    update_progress(step="start", msg=f"执行步骤 {todo}（ASIN: {len(asins)} 个）", ok=None)
    for step_name in todo:
        fn = getattr(runner, f"step_{step_name}", None)
        if not fn:
            log_error(f"[错误] 未知步骤: {step_name}")
            update_progress(step=step_name, msg=f"未知步骤: {step_name}", ok=False)
            return 1
        runner._checkpoint(step_name)
        update_progress(step=step_name, msg=f"步骤[{step_name}] 执行中...", ok=None)
        try:
            await fn()
        except Exception as e:
            log_error(f"[失败] 步骤[{step_name}] 异常: {e}")
            traceback.print_exc()
            update_progress(step=step_name, msg=f"步骤[{step_name}] 失败: {e}", ok=False)
            return 1
        update_progress(step=step_name, msg=f"步骤[{step_name}] 完成", ok=True)
    log_info("[完成] 全部步骤执行完毕")
    update_progress(step="done", msg="全部步骤执行完毕", ok=True)
    return 0


async def main() -> int:
    parser = argparse.ArgumentParser(description="板块A 分步执行")
    parser.add_argument("--asins", required=True, help="ASIN 列表，逗号分隔")
    parser.add_argument("--store", default="", help="紫鸟店铺名（可选）")
    parser.add_argument("--step", default="", help="从指定步骤开始（fetch/pair/build/upload/sync）")
    parser.add_argument("--only", default="", help="只跑指定步骤，逗号分隔")
    parser.add_argument("--lx-port", type=int, default=16600, help="步骤5返回领星时连接的浏览器 CDP 端口（默认 16600）")
    parser.add_argument("--dry-run", action="store_true", help="演练模式：步骤5 到导入弹窗即停，不真实导入")
    # 飞书触发上下文（仅审计，不参与业务）；SUPPRESS 保证未传时不产生默认空值
    parser.add_argument("--sender", default=argparse.SUPPRESS, help="飞书消息发送人，姓名(open_id)")
    parser.add_argument("--message", default=argparse.SUPPRESS, help="飞书消息原文，仅记录")
    parser.add_argument("--message_id", default=argparse.SUPPRESS, help="飞书消息 ID，形如 om_xxx")
    parser.add_argument("--task_id", default=argparse.SUPPRESS, help="任务 ID（可选），仅记录")
    args = parser.parse_args()

    record_feishu_trigger(args)

    asins = [a.strip() for a in args.asins.split(",") if a.strip()]
    return await run_add_flow(asins, args.store, lx_port=args.lx_port,
                              dry_run=args.dry_run, step=args.step, only=args.only)


if __name__ == "__main__":
    log_file = enable_file_logging()
    if log_file:
        print(f"[日志] 本次运行日志: {log_file}")
    raise SystemExit(asyncio.run(main()))
