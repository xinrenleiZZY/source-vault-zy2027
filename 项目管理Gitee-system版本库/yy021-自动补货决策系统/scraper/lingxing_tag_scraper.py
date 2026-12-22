# -*- coding: utf-8 -*-
"""
领星标签数据爬虫 — getRelationTagList API
流程:
  1. 全量请求 → 写入 msku_tags_raw.jsonl (原始响应, 每行一个batch)
  2. 清洗: msku_tags_raw.jsonl → tags_full.json (ASIN→tagInfos 映射)
  3. 导入数据库: tags_full.json → products.tags 字段

正确 API (2026-07 验证):
  POST https://gw.lingxingerp.com/global-tag/global/tag/relation/getRelationTagList
  body: {"bindDetail": [{"sid": store_id, "relationId": msku}, ...]}
  response.data: [{relationId, sid, sku, tagInfos: [...]}, ...]
  匹配方式: response[].relationId == msku → ASIN
"""

import json
import os
import sys
import time
import logging

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P_ID_DIR = os.path.join(BASE_DIR, "p_id")
RAW_JSONL_PATH = os.path.join(P_ID_DIR, "msku_tags_raw.jsonl")
TAGS_JSON_PATH = os.path.join(P_ID_DIR, "tags_full.json")
BATCH_SIZE = 50

# 仅保留这些状态的产品（1=在售, 0=停售），剔除 2=已删除
KEEP_STATUS = {1, 0}
KEEP_STATUS_TEXT = {"在售", "停售"}

API_URL = "https://gw.lingxingerp.com/global-tag/global/tag/relation/getRelationTagList"

from dotenv import load_dotenv
load_dotenv()

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)


def read_all_products() -> list[dict]:
    """
    读取产品数据并按 ASIN 合并，返回
      [{"asin": ..., "status_text": ..., "mskus": [{"msku": ..., "store_id": ...}, ...]}, ...]

    规则:
      1. 仅保留状态为 在售 / 停售 的产品，剔除 已删除 等其它状态；
      2. 同一 ASIN 出现多次时去重合并（并集）：保留其全部在售/停售 MSKU，
         按 (msku, store_id) 去重。
    store_id 对应 API 中的 sid 字段
    """
    json_path = os.path.join(P_ID_DIR, "msku_id_full.json")
    if not os.path.exists(json_path):
        logger.error(f"产品数据文件不存在: {json_path}")
        return []
    with open(json_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    merged: dict[str, dict] = {}
    seen = set()
    skipped = 0
    for item in data:
        msku = (item.get("msku") or "").strip()
        asin = (item.get("asin") or "").strip()
        store_id = item.get("store_id")
        status = item.get("status")
        status_text = (item.get("status_text") or "").strip()
        if not (msku and asin and store_id):
            continue
        # 状态过滤：仅保留 在售 / 停售
        if status_text:
            if status_text not in KEEP_STATUS_TEXT:
                skipped += 1
                continue
        elif status not in KEEP_STATUS:
            skipped += 1
            continue
        # 去重合并（并集）：同一 ASIN 的全部在售/停售 MSKU，按 (msku, store_id) 去重
        key = (msku, store_id)
        if key in seen:
            continue
        seen.add(key)
        entry = merged.get(asin)
        if entry is None:
            entry = {"asin": asin, "status_text": status_text, "mskus": []}
            merged[asin] = entry
        entry["mskus"].append({"msku": msku, "store_id": store_id})

    products = list(merged.values())
    msku_total = sum(len(p["mskus"]) for p in products)
    logger.info(f"读取到 {len(products)} 个 ASIN（在售/停售，剔除 {skipped} 条），共 {msku_total} 个 MSKU")
    return products


def fetch_tags(bind_detail: list, req_seq: int) -> list:
    """调用 getRelationTagList API，优先走领星 API 服务站。"""
    payload = {
        "bindDetail": bind_detail,
    }

    # 首选服务站：登录态由服务站统一注入，避免本机 auth-token 被顶号或过期。
    try:
        from app.services.lx_station import direct_fallback_allowed, direct_fetch, station_proxy
        from app.services.station_registry import ROUTE_PRODUCT_TAGS

        station_resp = station_proxy(
            url=API_URL,
            body=payload,
            station_route=ROUTE_PRODUCT_TAGS,
        )
        if isinstance(station_resp, dict) and station_resp.get("success"):
            raw = station_resp.get("data")
            if not isinstance(raw, list):
                raise ValueError(f"服务站 data 类型异常: {type(raw).__name__}")
            try:
                from app.services.raw_store import collect_raw

                collect_raw("getRelationTagList", station_resp, url=API_URL, method="POST",
                            params=payload, status_code=200)
            except Exception:  # noqa: BLE001
                pass
            return raw
        logger.warning("标签服务站请求未成功: %s", str(station_resp)[:200])
        if not direct_fallback_allowed(ROUTE_PRODUCT_TAGS):
            raise RuntimeError(
                f"标签服务站请求失败，且直连兜底未启用: {str(station_resp)[:500]}"
            )
        direct_resp = direct_fetch(API_URL, payload, auto_pagination=False)
        raw = direct_resp.get("data")
        if not isinstance(raw, list):
            raise ValueError(f"直连 data 类型异常: {type(raw).__name__}")
        return raw
    except Exception as e:  # noqa: BLE001
        raise RuntimeError(f"领星标签抓取失败: {e}") from e


def scrape_all_tags():
    """全量请求标签 → 清洗缓存。

    只有所有批次均成功时才替换正式缓存文件，避免部分批次失败后
    clean_tags() 生成缺标签的 tags_full.json，造成产品标签静默丢失。
    """
    products = read_all_products()
    if not products:
        raise RuntimeError("标签同步失败：没有可请求的产品/MSKU，检查 msku_id_full.json")

    os.makedirs(P_ID_DIR, exist_ok=True)

    # 构建 bindDetail 列表（同一 ASIN 的全部在售/停售 MSKU）
    all_bind = []
    for p in products:
        for m in p["mskus"]:
            all_bind.append({"sid": m["store_id"], "relationId": m["msku"]})
    total = len(all_bind)

    # 先写临时文件；全部批次成功后再原子替换正式文件。
    raw_tmp_path = RAW_JSONL_PATH + ".tmp"
    f = open(raw_tmp_path, "w", encoding="utf-8")
    seq = 0
    failed: list[str] = []
    returned_count = 0
    try:
        for i in range(0, total, BATCH_SIZE):
            batch_bind = all_bind[i:i + BATCH_SIZE]
            batch_products = batch_bind
            seq += 1
            try:
                resp_data = fetch_tags(batch_bind, seq)
                returned_count += len(resp_data)
                # 写入原始 JSONL（每行 = 该 batch 的产品列表 + 响应数据）
                line = json.dumps({"products": batch_products, "data": resp_data}, ensure_ascii=False)
                f.write(line + "\n")
                f.flush()
                logger.info(f"[{i+1}-{min(i+len(batch_products), total)}/{total}] 成功, 返回{len(resp_data)}条")
            except Exception as e:
                from app.services.lx_station import is_station_rate_limit_error

                if is_station_rate_limit_error(e):
                    raise
                err = str(e)
                failed.append(f"[{i+1}-{min(i+len(batch_products), total)}] {err}")
                if "8003" in err or "鉴权" in err or "token" in err.lower():
                    logger.error(f"Token过期, 跳过 batch [{i+1}-{i+len(batch_products)}]")
                    line = json.dumps({"products": batch_products, "data": [], "error": str(e)}, ensure_ascii=False)
                    f.write(line + "\n")
                    f.flush()
                else:
                    logger.error(f"batch失败 [{i+1}-{i+len(batch_products)}]: {e}")
                    line = json.dumps({"products": batch_products, "data": [], "error": str(e)}, ensure_ascii=False)
                    f.write(line + "\n")
                    f.flush()
            time.sleep(0.3)
    finally:
        f.close()

    if failed:
        try:
            os.remove(raw_tmp_path)
        except OSError:
            pass
        raise RuntimeError(
            f"标签同步失败：{len(failed)}/{total} 个 MSKU 请求失败，"
            f"正式缓存未覆盖；首批错误：{failed[0][:500]}"
        )

    os.replace(raw_tmp_path, RAW_JSONL_PATH)
    logger.info("\n原始数据写入完成 → %s", RAW_JSONL_PATH)
    stats = clean_tags()
    stats.update({
        "products": len(products),
        "requested_mskus": total,
        "batches": seq,
        "returned": returned_count,
        "failed_batches": 0,
    })
    return stats


def clean_tags():
    """Step 2: JSONL → 按 relationId(msku) 匹配 ASIN → tags_full.json"""
    if not os.path.exists(RAW_JSONL_PATH):
        raise RuntimeError(f"无原始标签数据: {RAW_JSONL_PATH}")

    # 先建立 (store_id, msku) → asin 的映射；sid 参与匹配，避免跨店铺同 MSKU 串号。
    products = read_all_products()
    bind_to_asin = {}
    msku_to_asin = {}
    for p in products:
        for m in p["mskus"]:
            bind_to_asin[(str(m["store_id"]), m["msku"])] = p["asin"]
            msku_to_asin.setdefault(m["msku"], p["asin"])

    all_tags = {}
    batch_count = 0
    tag_count = 0

    with open(RAW_JSONL_PATH, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            batch_count += 1
            try:
                entry = json.loads(line)
            except json.JSONDecodeError:
                continue

            if entry.get("error"):
                continue

            resp_data = entry.get("data", [])
            if not isinstance(resp_data, list):
                continue

            for item in resp_data:
                msku = (item.get("relationId") or "").strip()
                sid = item.get("sid")
                tags = item.get("tagInfos") or []
                if not (msku and tags):
                    continue
                asin = bind_to_asin.get((str(sid), msku), "") if sid is not None else ""
                # 兼容个别不返回 sid 的代理响应。
                asin = asin or msku_to_asin.get(msku, "")
                if not asin:
                    logger.debug(f"msku '{msku}' 未匹配到 ASIN")
                    continue
                # 同一 ASIN 的多个 MSKU 标签取并集去重（按 globalTagId，fallback tagName）
                bucket = all_tags.setdefault(asin, [])
                seen_keys = {(t.get("globalTagId") or t.get("tagName")) for t in bucket}
                for t in tags:
                    tk = t.get("globalTagId") or t.get("tagName")
                    if not tk or tk in seen_keys:
                        continue
                    seen_keys.add(tk)
                    bucket.append(t)
                    tag_count += 1

    tags_tmp_path = TAGS_JSON_PATH + ".tmp"
    with open(tags_tmp_path, "w", encoding="utf-8") as f:
        json.dump(all_tags, f, ensure_ascii=False, indent=2)
    os.replace(tags_tmp_path, TAGS_JSON_PATH)

    logger.info(f"\n标签清洗完成!")
    logger.info(f"  总批次: {batch_count}")
    logger.info(f"  有标签的ASIN: {len(all_tags)}")
    logger.info(f"  标签总数: {tag_count}")
    logger.info(f"  输出: {TAGS_JSON_PATH}")
    return {
        "total": len(all_tags),
        "written": len(all_tags),
        "tagged_asins": len(all_tags),
        "tag_count": tag_count,
        "batches": batch_count,
    }


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--clean":
        clean_tags()
    else:
        scrape_all_tags()
