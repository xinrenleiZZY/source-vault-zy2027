"""领星透明计划商品数据拉取（阶段三：纯 API 数据源，无需浏览器）

调用领星内部接口 getTransparencyProductList（见 data/api_h/ 抓包记录），
用于：
  - 按 ASIN 反查 GTIN / seller_sku / fnsku / product_status 等（OPR 表格所需）
  - 按账号（ta_id）或状态筛选
  - 全量拉取落盘到 data/cache/transparency_products.json

认证走 lingxing_common.create_client()：由包负责「附着本机 Chrome(16600) → 确认/完成登录 →
抓取最新鉴权头」，并在接口判定登录态失效时自动刷新重发一次（旧实现直接吃 .env 里的
AK_FULL_COOKIE 静态快照，过期即 8003）。因此运行前需保证 Chrome 已在 16600 端口就绪
（流程中由 ensure_lx_browser_ready 负责）。

用法：
    python scripts/fetch_transparency_api.py                          # 全量拉取并落盘
    python scripts/fetch_transparency_api.py --asins B0FR99SCSP,B0GXVTYSKJ  # 按 ASIN 查询
    python scripts/fetch_transparency_api.py --ta-id 2342             # 按领星账号 id 筛选
    python scripts/fetch_transparency_api.py --dry-run                # 只拉第一页，不落盘
"""

import argparse
import json
import os
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dependency_guard import retry_after_upgrade

from config.settings import OUTPUT_3_DIR  # 阶段三产物目录 data/output_3
from utils.log_util import enable_file_logging, record_feishu_trigger

# 领星透明计划商品列表接口（已抓包确认 2026-08-10）
LIST_URL = "https://gw.lingxingerp.com/shipment-service/api/v1/transparencyProduct/getTransparencyProductList"

# 鉴权头由 lingxing_common 统一注入，这里只声明透明计划页面的 referer
TRANSPARENCY_REFERER = "https://huizhixin.lingxing.com/erp/transparencyManage"


# ────────────────────────────────────────────────
# 接口调用
# ────────────────────────────────────────────────
def fetch_page(client, asins: list = None, ta_ids: list = None,
               product_status: str = "all", offset: int = 0, length: int = 20) -> dict:
    """拉取一页透明计划商品数据，返回接口原始 JSON"""
    # 接口的 search_value 只接受「单个」搜索值：逗号拼接多个 ASIN 会被当成一个整体，
    # 结果必为 0 条（2026-11-18 虚拟机实测）。故多 ASIN 场景由 fetch_all 逐个查询。
    search_value = asins[0] if asins else ""
    payload = {
        "product_status": product_status,
        "offset": offset,
        "length": length,
        "ta_id": ta_ids or [],
        "search_value": search_value,
        "search_field": "asin",
        "senior_search_list": [],
        "is_relate_msku": "",
        "req_time_sequence": "/shipment-service/api/v1/transparencyProduct/getTransparencyProductList$$4",
    }
    resp = client.post(LIST_URL, json_body=payload, headers={"referer": TRANSPARENCY_REFERER})
    return resp.body if isinstance(resp.body, dict) else {"code": resp.status_code, "msg": str(resp.body)}


def extract_items(data: dict) -> list:
    """容错提取列表项（data.page_list / data.list）"""
    d = data.get("data") or {}
    if isinstance(d, dict):
        for key in ("page_list", "list", "records", "rows", "items"):
            if isinstance(d.get(key), list):
                return d[key]
    if isinstance(d, list):
        return d
    return []


def _fetch_loop(client, asins: list = None, ta_ids: list = None,
                max_items: int = 5000, page_size: int = 100) -> list:
    """按单页接口循环拉到底（asins 为 None 时拉全量）"""
    items_all = []
    offset = 0
    while offset < max_items:
        data = fetch_page(client, asins=asins, ta_ids=ta_ids, offset=offset, length=page_size)
        if str(data.get("code")) not in ("0", "1"):
            print(f"[API] 接口异常: code={data.get('code')} msg={data.get('msg')}")
            break
        items = extract_items(data)
        items_all.extend(items)
        total = (data.get("data") or {}).get("total") or 0
        print(f"[API] 已拉取 {len(items_all)} / {total}")
        if len(items) < page_size or len(items_all) >= total:
            break
        offset += page_size
    return items_all


def _asin_of(item: dict) -> str:
    return (item.get("asin") or "").upper()


def fetch_all(client, asins: list = None, ta_ids: list = None,
              max_items: int = 5000, page_size: int = 100) -> list:
    """拉取透明计划商品；指定 asins 时逐个查询，全部未命中则回退全量 + 本地过滤

    接口不支持一次传多个 ASIN（见 fetch_page 注释），故按 ASIN 逐个请求；
    若逐个查询也都是 0 条，无法区分「接口搜索不生效」与「ASIN 不在库」，
    此时回退到已验证可用的全量拉取后本地过滤，并打印缺失 ASIN。
    """
    if not asins:
        return _fetch_loop(client, None, ta_ids, max_items, page_size)

    items_all, seen = [], set()
    for asin in asins:
        for it in _fetch_loop(client, [asin], ta_ids, max_items, page_size):
            key = (_asin_of(it), it.get("ta_id"), it.get("gtin"))
            if key not in seen:
                seen.add(key)
                items_all.append(it)
    if items_all:
        missing = sorted({a.strip().upper() for a in asins if a.strip()} - {_asin_of(it) for it in items_all})
        if missing:
            print(f"[API] 未查到以下 ASIN（不在透明计划库或不在当前账号范围）: {', '.join(missing)}")
        return items_all

    print(f"[API] 服务端按 ASIN 查询均未命中（{len(asins)} 个），回退全量拉取后本地过滤...")
    everything = _fetch_loop(client, None, ta_ids, max_items, page_size)
    wanted = {a.strip().upper() for a in asins if a.strip()}
    hits = [it for it in everything if _asin_of(it) in wanted]
    missing = sorted(wanted - {_asin_of(it) for it in hits})
    if missing:
        print(f"[API] 以下 ASIN 不在透明计划库（或不在当前账号范围）: {', '.join(missing)}")
    if hits:
        print(f"[API] 全量 {len(everything)} 条中本地命中 {len(hits)} 条")
    return hits


# ────────────────────────────────────────────────
# 主流程
# ────────────────────────────────────────────────
def main() -> int:
    # 审计留痕：本脚本独立于 main.py 运行，同样把输出落到 data/logs/run_*.log
    enable_file_logging()

    parser = argparse.ArgumentParser(description="领星透明计划商品数据拉取（纯 API）")
    parser.add_argument("--asins", default="", help="指定 ASIN（逗号分隔）")
    parser.add_argument("--ta-id", type=int, default=None, help="领星透明计划账号 id 筛选（如 2342）")
    parser.add_argument("--status", default="all", help="product_status 筛选（默认 all）")
    parser.add_argument("--dry-run", action="store_true", help="只拉第一页预览，不落盘")
    # 飞书触发上下文（仅审计，不参与业务）；SUPPRESS 保证未传时不产生默认空值
    parser.add_argument("--sender", default=argparse.SUPPRESS, help="飞书消息发送人，姓名(open_id)")
    parser.add_argument("--message", default=argparse.SUPPRESS, help="飞书消息原文，仅记录")
    parser.add_argument("--message_id", default=argparse.SUPPRESS, help="飞书消息 ID，形如 om_xxx")
    parser.add_argument("--task_id", default=argparse.SUPPRESS, help="任务 ID（可选），仅记录")
    args = parser.parse_args()

    record_feishu_trigger(args)

    asins = [a.strip() for a in args.asins.split(",") if a.strip()] if args.asins else None
    ta_ids = [args.ta_id] if args.ta_id else None
    label = f"ASIN={asins}" if asins else (f"ta_id={ta_ids}" if ta_ids else "全部")

    return retry_after_upgrade(
        _run, args, asins, ta_ids, label, packages=["lingxing-common"]
    )


def _run(args, asins, ta_ids, label) -> int:
    """执行体：延迟导入 lingxing_common，版本不符升级后重试可重新导入新版本"""
    from lingxing_common.api import (
        AuthExpiredError,
        ConfigError,
        LingxingApiError,
        create_client,
    )

    try:
        client = create_client()
    except ConfigError as e:
        print(f"领星配置缺失：{e}")
        print("  请在项目根目录 .env 中补齐 LINGXING_USERNAME / LINGXING_PASSWORD / LINGXING_BROWSER_PORT")
        return 1

    try:
        if args.dry_run:
            print(f"\n===== 预览第一页（{label}）=====")
            data = fetch_page(client, asins=asins, ta_ids=ta_ids, product_status=args.status)
            items = extract_items(data)
            total = (data.get("data") or {}).get("total") or 0
            print(f"[API] total={total}, 本页 {len(items)} 条")
            for it in items[:5]:
                print("  ", json.dumps({
                    "asin": it.get("asin"), "gtin": it.get("gtin"),
                    "seller_sku": it.get("seller_sku"), "sku": it.get("sku"),
                    "fnsku": it.get("fnsku"), "product_status": it.get("product_status"),
                    "label_type": it.get("label_type"), "brand_name": it.get("brand_name"),
                    "account_name": it.get("account_name"),
                    "tcode_total": it.get("tcode_total"), "tcode_not_used_total": it.get("tcode_not_used_total"),
                }, ensure_ascii=False))
            return 0

        print(f"\n===== 拉取透明计划商品（{label}）=====")
        items = fetch_all(client, asins=asins, ta_ids=ta_ids)
        if not items:
            print("[API] 无数据")
            return 1
    except AuthExpiredError:
        print("[API] 领星登录态失效且自动刷新未成功：请先执行登录保障（ensure_lx_browser_ready）后重试")
        return 1
    except LingxingApiError as e:
        print(f"[API] 领星接口调用失败：{e}")
        return 1
    finally:
        client.close()

    OUTPUT_3_DIR.mkdir(parents=True, exist_ok=True)
    path = OUTPUT_3_DIR / "transparency_products.json"
    path.write_text(json.dumps({
        "fetched_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "asins_filter": asins or [],
        "ta_ids_filter": ta_ids or [],
        "total": len(items),
        "items": items,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[保存] {path} ({len(items)} 条)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
