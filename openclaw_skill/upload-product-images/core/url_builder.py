# -*- coding: utf-8 -*-
"""
URL 构建模块
通过 ASIN + FNSKU 在 msku_id_clean_full.json 中匹配 msku 和 store_id，
拼接领星编辑商品页面 URL：https://huizhixin.lingxing.com/erp/editListing?msku={msku}&store_id={store_id}
"""
import json
import os
import subprocess
import sys

from utils.logger import log_info, log_error, log_warn
from config import AUTO_REFRESH_SCRAPER


BASE_DIR = os.path.dirname(os.path.dirname(__file__))
P_ID_DIR = os.path.join(BASE_DIR, "p_id")
CLEAN_JSON_PATH = os.path.join(P_ID_DIR, "msku_id_clean_full.json")
SCRAPER_PATH = os.path.join(BASE_DIR, "scraper", "lingxing_product_scraper.py")

EDIT_LISTING_URL = "https://huizhixin.lingxing.com/erp/editListing"


def load_product_data() -> list[dict]:
    """加载 msku_id_clean_full.json"""
    if not os.path.exists(CLEAN_JSON_PATH):
        raise FileNotFoundError(
            f"产品数据文件不存在: {CLEAN_JSON_PATH}\n"
            f"请先运行: python scraper/lingxing_product_scraper.py"
        )
    with open(CLEAN_JSON_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


_refresh_done = False  # 防重复刷新标记


def refresh_product_data() -> bool:
    """运行 scraper 刷新产品数据（全局只刷新一次）"""
    global _refresh_done
    if _refresh_done:
        log_info("scraper 已刷新过，跳过")
        return True

    log_info("运行 scraper 获取最新产品数据...")
    try:
        result = subprocess.run(
            [sys.executable, SCRAPER_PATH],
            cwd=BASE_DIR,
            capture_output=True,
            text=True,
            timeout=300,
        )
        # 打印 scraper 输出
        if result.stdout:
            for line in result.stdout.strip().split("\n")[-5:]:
                log_info(f"  [scraper] {line}")
        if result.returncode != 0:
            log_error(f"scraper 运行失败: {result.stderr[:500]}")
            return False
        _refresh_done = True
        log_info("scraper 运行完成")
        return True
    except Exception as e:
        log_error(f"scraper 运行异常: {e}")
        return False


def match_product(asin: str, fnsku: str = "", auto_refresh: bool = True) -> dict | None:
    """
    根据 ASIN + FNSKU 匹配产品数据

    参数:
        asin: ASIN
        fnsku: FNSKU（可选，用于进一步精确匹配）
        auto_refresh: 匹配失败时是否自动刷新数据

    返回:
        {"msku": "...", "store_id": ..., "asin": "...", "fnsku": "..."} | None
    """
    try:
        products = load_product_data()
    except FileNotFoundError:
        log_info("产品数据 JSON 不存在，先运行 scraper...")
        if auto_refresh and AUTO_REFRESH_SCRAPER:
            if refresh_product_data():
                try:
                    products = load_product_data()
                except FileNotFoundError:
                    return None
            else:
                return None
        else:
            log_warn("自动刷新已关闭，请手动运行 scraper")
            return None

    asin = asin.strip().upper()
    fnsku = fnsku.strip().upper()

    # 第一轮：ASIN + FNSKU 精确匹配
    for p in products:
        p_asin = (p.get("asin") or "").strip().upper()
        p_fnsku = (p.get("fnsku") or "").strip().upper()
        if p_asin == asin and fnsku and p_fnsku == fnsku:
            return {
                "msku": p.get("msku", ""),
                "store_id": p.get("store_id"),
                "asin": p_asin,
                "fnsku": p_fnsku,
            }

    # 第二轮：只用 ASIN 匹配
    for p in products:
        p_asin = (p.get("asin") or "").strip().upper()
        if p_asin == asin:
            log_warn(f"  ASIN={asin} 匹配成功，但 FNSKU 不匹配（期望: {fnsku}, 实际: {p.get('fnsku', '')}）")
            return {
                "msku": p.get("msku", ""),
                "store_id": p.get("store_id"),
                "asin": p_asin,
                "fnsku": p.get("fnsku", ""),
            }

    # 第三轮：FNSKU 匹配
    if fnsku:
        for p in products:
            p_fnsku = (p.get("fnsku") or "").strip().upper()
            if p_fnsku == fnsku:
                log_warn(f"  FNSKU={fnsku} 匹配成功，但 ASIN 不匹配")
                return {
                    "msku": p.get("msku", ""),
                    "store_id": p.get("store_id"),
                    "asin": p.get("asin", ""),
                    "fnsku": p_fnsku,
                }

    # 没匹配到，尝试刷新数据再匹配一次
    if auto_refresh and AUTO_REFRESH_SCRAPER:
        log_info(f"  未匹配到 ASIN={asin}，刷新产品数据后重试...")
        if refresh_product_data():
            # 递归调用，但关闭 auto_refresh 防止死循环
            return match_product(asin, fnsku, auto_refresh=False)
    elif auto_refresh and not AUTO_REFRESH_SCRAPER:
        log_warn(f"  未匹配到 ASIN={asin}，自动刷新已关闭（AUTO_REFRESH_SCRAPER=false）")

    return None


def build_edit_url(asin: str, fnsku: str = "") -> tuple[str | None, dict | None]:
    """
    构建领星编辑商品页面 URL

    参数:
        asin: ASIN
        fnsku: FNSKU

    返回:
        (url, product_info) 或 (None, None)
    """
    product = match_product(asin, fnsku)
    if not product or not product.get("msku") or not product.get("store_id"):
        log_error(f"  无法为 ASIN={asin} FNSKU={fnsku} 构建编辑 URL")
        return None, None

    msku = product["msku"]
    store_id = product["store_id"]

    # URL 编码 msku（空格等特殊字符）
    from urllib.parse import quote
    url = f"{EDIT_LISTING_URL}?msku={quote(msku)}&store_id={store_id}"
    log_info(f"  编辑URL: {url}")
    return url, product
