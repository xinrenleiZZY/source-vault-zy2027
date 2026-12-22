"""生成 ProductOnboardingTemplate 表格（板块 A 第 3 步）

流程：
    复制官方 ProductOnboardingTemplate 模板 → 在 Enroll your products 数据区填入
    Brand Name / Product Title / GTIN(UPC) / ASIN → 命名 ProductOnboardingTemplate-店铺-日期
    → 保存到 data/output

数据来源优先级：
    UPC   : --upcs 参数 > StateStore 已配对记录 > 领星 UPC API（需 --pair 才真实配对）
    Brand : --brand 参数 > 信息匹配表(STORE_MAPPING) > 留空
    Title : --titles 参数 > data/listing_cache.json > 留空（Listing API 确认后自动填充）

用法：
    python scripts/build_onboarding.py --store Seagoodbye --asins B0FR99SCSP,B0GXVTYSKJ \
        --upcs B0FR99SCSP=730198720076,B0GXVTYSKJ=730198720069
"""

import argparse
import json
import os
import sys
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config.settings import OUTPUT_DIR
from config.store_mapping import get_store_info
from core.state_store import StateStore
from utils.excel_util import create_onboarding_excel, verify_onboarding_excel


def load_listing_cache() -> dict:
    """读取 listing.json（由 scripts/fetch_data.py 落盘到 data/output），返回 {asin: {title, brand, ...}}"""
    cache_path = OUTPUT_DIR / "listing.json"
    if not cache_path.exists():
        cache_path = OUTPUT_DIR.parent / "cache" / "listing.json"  # 旧位置兜底
    if cache_path.exists():
        try:
            data = json.loads(cache_path.read_text(encoding="utf-8"))
            items = data.get("items", [])
            result = {}
            for it in items:
                asin = it.get("asin")
                if asin:
                    result[asin] = {
                        "title": it.get("item_name", ""),
                        "brand": it.get("seller_brand", ""),
                        "shop": it.get("shop", ""),
                        "msku": it.get("msku", ""),
                        "fnsku": it.get("fnsku", ""),
                    }
            return result
        except Exception:
            return {}
    return {}


def main() -> int:
    parser = argparse.ArgumentParser(description="生成 ProductOnboardingTemplate 表格")
    parser.add_argument("--store", required=True, help="紫鸟店铺名")
    parser.add_argument("--asins", required=True, help="ASIN 列表，逗号分隔")
    parser.add_argument("--upcs", default="", help="ASIN=UPC 映射，逗号分隔（缺省读 StateStore/领星）")
    parser.add_argument("--titles", default="", help="ASIN=标题 映射，逗号分隔（可选）")
    parser.add_argument("--brand", default="", help="品牌名（缺省读信息匹配表）")
    args = parser.parse_args()

    asins = [a.strip() for a in args.asins.split(",") if a.strip()]
    upc_map = dict(
        item.split("=", 1) for item in args.upcs.split(",") if "=" in item
    )
    title_map = dict(
        item.split("=", 1) for item in args.titles.split(",") if "=" in item
    )
    cache = load_listing_cache()

    store_info = get_store_info(args.store)
    if not store_info:
        print(f"[错误] 未知店铺: {args.store}")
        return 1
    brand = args.brand or store_info["brand"]

    state = StateStore()
    products = []
    for asin in asins:
        upc = upc_map.get(asin) or (state.get_upc_binding(asin) or {}).get("upc", "")
        if not upc:
            print(f"[跳过] ASIN {asin} 无 UPC（可先用 scripts/upc_edit_remark.py 配对，或传 --upcs）")
            continue
        title = title_map.get(asin) or (cache.get(asin) or {}).get("title", "")
        products.append({
            "asin": asin,
            "gtin": upc,
            "product-title": title,
            "brand-name": brand,
        })

    if not products:
        print("[中止] 没有可写入的产品数据")
        return 1

    # 生成文件：ProductOnboardingTemplate-店铺-日期.xlsm
    date_str = datetime.now().strftime("%Y%m%d")
    output_path = str(OUTPUT_DIR / f"ProductOnboardingTemplate-{args.store}-{date_str}.xlsm")
    create_onboarding_excel(products, output_path, brand)

    # R7 交付校验：读回逐字段断言（GTIN/UPC 唯一、Label=4、Identifier=GTIN）
    ok_verify, errs = verify_onboarding_excel(output_path, products)
    if not ok_verify:
        print("\n[失败] 模板未通过交付校验：")
        for e in errs:
            print(f"  第{e['row']}行 {e['field']}: {e['msg']}")
        print(f"文件保留待人工检查: {output_path}")
        return 1
    print("[校验] 交付校验通过（GTIN/UPC 无重复）")

    print(f"\n[完成] 已生成: {output_path}")
    print("填充内容：")
    for p in products:
        print(f"  ASIN={p['asin']} | Brand={p['brand-name']} | GTIN={p['gtin']} | Title={p['product-title'] or '(待Listing)'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
