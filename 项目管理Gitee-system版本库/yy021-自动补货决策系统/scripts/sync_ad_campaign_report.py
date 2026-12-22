# -*- coding: utf-8 -*-
"""领星广告活动报表每日抓取（ad_report/profile/campaign/index）→ ad_campaign_stats

数据源：https://gw.lingxingerp.com/pb-newad-web/v2/ad_report/profile/campaign/index
        （经「领星 API 服务站」转发，登录态由服务端注入；本地 auth-token 直连兜底）
功能：按广告档案 profile_ids + 统计区间全量翻页抓取广告活动报表，接口字段全量原样落库
      （147 个字段 1:1 建列，见 app/models/ad_campaign_stat.py）。

接口实测特性（重要）：
  1. 分页为 page/length（offset 无效）；100 条/页时全量有两百多页，必须翻到「某页数据行不足一页」为止。
  2. 返回体 data[0] 是本页汇总行（campaign_id / name 为空），data[1:] 每行一个 ASIN 的数据；
     ASIN 编码写在 name 文本里（如 "11.7suggest-...-B07K81R16X-juan"），脚本自动提取到 asin 列。
  3. 返回体 total == 本页返回条数（含汇总行），不是全量总数，不能用于判断翻页结束。
  4. report_date 为 "YYYY-MM-DD - YYYY-MM-DD" 字符串，需随调用日期覆盖（写死会查不到数据）。
  5. acos 即广告 ACOS（接口为百分数原值，28.83 表示 28.83%），按原值落库不做换算。

落库策略：
  - 汇总行同样落库（is_summary=true，profile_id/campaign_id 用空串占位），不丢接口返回的任何一行。
  - 幂等：同一 (period_start, period_end) 先删旧数据再写入；首页无数据行时整体跳过，
    避免上游异常时把已有数据删掉。
  - 分批提交（每 BATCH_SIZE 条一次 commit），两万+ 行也不会长时间占用单个大事务。

用法:
    python -m scripts.sync_ad_campaign_report                    # 默认最近 30 天全量
    python -m scripts.sync_ad_campaign_report --days 7
    python -m scripts.sync_ad_campaign_report --start 2026-09-11 --end 2026-10-10
    python -m scripts.sync_ad_campaign_report --profile-ids 3083715427139638,119957633932180
    python -m scripts.sync_ad_campaign_report --dry-run           # 只抓取不写库
"""

import argparse
import asyncio
import json
import os
import re
import sys
import time
from datetime import date, datetime, timedelta
from typing import Callable

from dotenv import load_dotenv

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE_DIR)
load_dotenv()

from sqlalchemy import Boolean, Date, DateTime, Float, Text, delete, insert

from app.database import async_session_factory
from app.models.ad_campaign_stat import AdCampaignStat
from app.services.lx_station import station_proxy
from app.services.station_registry import ROUTE_AD_CAMPAIGN
from app.services.raw_store import collect_raw, flush_raw

API_URL = "https://gw.lingxingerp.com/pb-newad-web/v2/ad_report/profile/campaign/index"
PAGE_SIZE = 100          # 接口每页条数（实测 100 条/页，全量两百多页）
BATCH_SIZE = 150         # 单次批量写入条数（147 列 × 150 ≈ 2.2 万参数，避开驱动参数上限）
MAX_PAGES = 1000         # 翻页上限（防死循环）
DEFAULT_DAYS = int(os.getenv("LX_AD_CAMPAIGN_DAYS", "30"))  # 默认统计区间：最近 30 天（可用环境变量覆盖）
LOG_EVERY = 20           # 每 N 页打印一次进度
FETCH_RETRIES = 3        # 单页抓取重试次数（服务站偶发超时/抖动）
RETRY_SLEEP = 5.0        # 重试间隔秒

# 默认广告档案（广告账号/店铺）ID；可用 .env 的 LX_AD_PROFILE_IDS（逗号分隔）或 --profile-ids 覆盖
DEFAULT_PROFILE_IDS = [
    "3083715427139638", "4062935486087199", "3744542569334897", "119957633932180",
    "1791016073349081", "3909782149300402", "4064449411593938", "1731193833201505",
    "225395658378431", "1210031584511001", "3111436977130149", "2507915815863480",
    "4117111188217132", "3055977822208588", "1929413590040105", "362667417913119",
    "77099981005881",
]

_ASIN_RE = re.compile(r"B0[A-Z0-9]{8}")

# 派生列（非接口字段），落库时单独赋值
DERIVED_COLUMNS = ("id", "asin", "period_start", "period_end", "is_summary", "raw_data", "synced_at")


# ──────────────────────────── 取值/类型转换 ────────────────────────────

def _f(v) -> float | None:
    """数值：兼容字符串、千分位、百分号（"1,234.56" → 1234.56，"28.83%" → 28.83）"""
    if v is None or v == "" or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    text = str(v).replace(",", "").replace("%", "").strip()
    if text in ("", "--", "-", "null", "None"):
        return None
    try:
        return float(text)
    except ValueError:
        return None


def _bool(v) -> bool | None:
    """布尔：兼容真实布尔、0/1、true/false 字符串"""
    if v is None or v == "":
        return None
    if isinstance(v, bool):
        return v
    if isinstance(v, (int, float)):
        return bool(v)
    text = str(v).strip().lower()
    if text in ("true", "1", "yes", "y"):
        return True
    if text in ("false", "0", "no", "n"):
        return False
    return None


def _d(v) -> date | None:
    """日期：'2025-11-06' → date"""
    if not v:
        return None
    try:
        return date.fromisoformat(str(v).strip()[:10])
    except ValueError:
        return None


def _dt(v) -> datetime | None:
    """日期时间：'2026-10-10 17:07:37' / ISO → datetime"""
    if not v:
        return None
    text = str(v).strip()
    for parser in (datetime.fromisoformat, lambda s: datetime.strptime(s, "%Y-%m-%d %H:%M:%S")):
        try:
            return parser(text)
        except ValueError:
            continue
    return None


def _text(v) -> str | None:
    """文本：数组/对象存 JSON 原文，其余原样转字符串"""
    if v is None or v == "":
        return None
    if isinstance(v, (list, dict)):
        return json.dumps(v, ensure_ascii=False, default=str)
    if isinstance(v, bool):
        return "true" if v else "false"
    return str(v)


def extract_asin(name: str | None) -> str | None:
    """从广告活动名称文本里提取 ASIN（如 '...-B07K81R16X-juan' → B07K81R16X）"""
    if not name:
        return None
    m = _ASIN_RE.search(str(name))
    return m.group(0) if m else None


def _column_converters() -> dict[str, Callable]:
    """按模型列类型生成取值函数：接口字段名 == 列名，逐列自动映射，保证不漏字段"""
    conv: dict[str, Callable] = {}
    for col in AdCampaignStat.__table__.columns:
        if col.name in DERIVED_COLUMNS:
            continue
        if isinstance(col.type, Boolean):
            conv[col.name] = _bool
        elif isinstance(col.type, Float):
            conv[col.name] = _f
        elif isinstance(col.type, DateTime):
            conv[col.name] = _dt
        elif isinstance(col.type, Date):
            conv[col.name] = _d
        else:  # Text / String
            conv[col.name] = _text
    return conv


CONVERTERS = _column_converters()
API_FIELDS = tuple(CONVERTERS)


def _extract(item: dict, start: date, end: date, is_summary: bool = False) -> dict:
    """单条接口数据 → 落库字典（接口字段全量 + 派生列）"""
    rec = {name: fn(item.get(name)) for name, fn in CONVERTERS.items()}
    rec["asin"] = None if is_summary else extract_asin(item.get("name"))
    rec["period_start"] = start
    rec["period_end"] = end
    rec["is_summary"] = bool(is_summary)
    rec["raw_data"] = json.dumps(item, ensure_ascii=False, default=str)
    if is_summary:
        # 汇总行没有 profile_id/campaign_id，用空串占位以适配唯一键
        rec["profile_id"] = rec.get("profile_id") or ""
        rec["campaign_id"] = rec.get("campaign_id") or ""
    return rec


# ──────────────────────────── 请求构造与抓取 ────────────────────────────

def resolve_profile_ids(raw: str | list | None = None) -> list[str]:
    """解析广告档案ID列表：入参 > 环境变量 LX_AD_PROFILE_IDS > 内置默认"""
    if isinstance(raw, list):
        ids = [str(x).strip() for x in raw if str(x).strip()]
    else:
        text = (raw or os.getenv("LX_AD_PROFILE_IDS") or "").strip()
        ids = [s.strip() for s in text.split(",") if s.strip()]
    return ids or list(DEFAULT_PROFILE_IDS)


def _report_date(start: date, end: date) -> str:
    """接口要求 "YYYY-MM-DD - YYYY-MM-DD"（空格 连字符 空格）"""
    return f"{start.isoformat()} - {end.isoformat()}"


def _build_payload(profile_ids: list[str], start: date, end: date,
                   page: int = 1, length: int = PAGE_SIZE) -> dict:
    """按抓包参数构造请求体（page/length 分页，sort_field=spends 倒序）"""
    return {
        "ads_strategy": [],
        "length": length,
        "only_over_budget": 0,
        "page": page,
        "profile_id": profile_ids[0],
        "profile_ids": list(profile_ids),
        "report_date": _report_date(start, end),
        "search_type": "campaign_name",
        "sort_field": "spends",
        "sort_type": "desc",
    }


def fetch_page(profile_ids: list[str], start: date, end: date,
               page: int = 1, length: int = PAGE_SIZE) -> list[dict]:
    """抓取单页（经服务站，本地直连兜底）；返回原始 item 列表（含首条汇总行）"""
    payload = _build_payload(profile_ids, start, end, page, length)
    resp = station_proxy(
        url=API_URL,
        body=payload,
        station_route=ROUTE_AD_CAMPAIGN,
    )
    collect_raw("ad_campaign_report", resp, url=API_URL, method="POST", params=payload)
    if not resp.get("success"):
        raise RuntimeError(f"服务站[广告活动报表]调用失败: {resp.get('message')}")
    data = resp.get("data")
    if isinstance(data, dict):
        for key in ("list", "data", "items", "rows", "records"):
            if isinstance(data.get(key), list):
                data = data[key]
                break
    return [it for it in (data or []) if isinstance(it, dict)]


def fetch_page_with_retry(profile_ids: list[str], start: date, end: date,
                          page: int = 1, length: int = PAGE_SIZE,
                          retries: int = FETCH_RETRIES, sleep_sec: float = RETRY_SLEEP) -> list[dict]:
    """单页抓取带重试：全量两百多页，服务站偶发超时不重试会半途中断"""
    last_error: Exception | None = None
    for attempt in range(1, max(retries, 1) + 1):
        try:
            return fetch_page(profile_ids, start, end, page, length)
        except Exception as e:  # noqa: BLE001
            from app.services.lx_station import is_station_rate_limit_error

            if is_station_rate_limit_error(e):
                raise
            last_error = e
            if attempt < retries:
                print(f"  [WARN] 第 {page} 页第 {attempt} 次失败，{sleep_sec:.0f}s 后重试: {str(e)[:160]}")
                time.sleep(sleep_sec)
    raise last_error  # type: ignore[misc]


def split_page(items: list[dict]) -> tuple[dict | None, list[dict]]:
    """拆分单页 → (汇总行, 数据行)；汇总行 = campaign_id 为空的那条（每页首条）"""
    summary = next((it for it in items if not it.get("campaign_id")), None)
    rows = [it for it in items if it.get("campaign_id")]
    return summary, rows


def page_records(items: list[dict], start: date, end: date,
                 seen: set[str], summary_saved: bool) -> tuple[list[dict], bool]:
    """单页接口数据 → 落库记录；汇总行只在首屏落一次，数据行按 campaign_id 去重

    接口每页都返回同一条汇总行，若每页都落库会与唯一键
    (profile_id, campaign_id, period_start, period_end) 冲突，因此只保留首屏那条。
    """
    summary, rows = split_page(items)
    records: list[dict] = []
    if summary and not summary_saved:
        records.append(_extract(summary, start, end, is_summary=True))
        summary_saved = True
    for it in rows:
        cid = str(it.get("campaign_id"))
        if cid in seen:      # 翻页期间数据变动可能重复，按 campaign_id 去重
            continue
        seen.add(cid)
        records.append(_extract(it, start, end))
    return records, summary_saved


async def _write_batch(session, records: list[dict]) -> int:
    """批量写入（分批 commit），返回写入条数"""
    written = 0
    for i in range(0, len(records), BATCH_SIZE):
        chunk = records[i:i + BATCH_SIZE]
        await session.execute(insert(AdCampaignStat), chunk)
        await session.commit()
        written += len(chunk)
    return written


async def sync_ad_campaign_report(start: str | None = None, end: str | None = None,
                                  days: int = DEFAULT_DAYS, profile_ids: str | list | None = None,
                                  dry_run: bool = False, page_size: int = PAGE_SIZE,
                                  max_pages: int = MAX_PAGES) -> dict:
    """全量抓取广告活动报表并落库（幂等：同一统计区间先删后写）

    start/end: YYYY-MM-DD；缺省 end=今天、start=end-(days-1)
    """
    end_d = _d(end) or date.today()
    start_d = _d(start) or (end_d - timedelta(days=max(days, 1) - 1))
    if start_d > end_d:
        start_d, end_d = end_d, start_d
    ids = resolve_profile_ids(profile_ids)

    stats: dict = {
        "period_start": start_d.isoformat(), "period_end": end_d.isoformat(),
        "profiles": len(ids), "pages": 0, "total": 0, "written": 0,
        "with_asin": 0, "summary_spends": None, "summary_sales": None, "summary_acos": None,
        "errors": [],
    }
    started = time.time()
    print(f"广告活动报表抓取: {start_d} ~ {end_d}, 档案 {len(ids)} 个, page_size={page_size}")

    session = async_session_factory()
    seen: set[str] = set()
    page = 1
    wiped = False
    summary_saved = False
    try:
        while page <= max_pages:
            try:
                items = await asyncio.to_thread(
                    fetch_page_with_retry, ids, start_d, end_d, page, page_size,
                )
            except Exception as e:  # noqa: BLE001
                msg = f"第 {page} 页抓取失败: {e}"
                print(f"[ERROR] {msg}")
                stats["errors"].append(msg)
                break

            summary, rows = split_page(items)
            if page == 1 and not rows:
                # 首页无数据行：上游异常或无投放，保留既有数据不动
                print("[WARN] 首页无数据行，跳过落库（保留既有数据）")
                break

            if summary and stats["summary_spends"] is None:
                # 汇总行（data[0]）同样落库，标记 is_summary（每页都返回，只落首屏那条）
                stats["summary_spends"] = _f(summary.get("spends"))
                stats["summary_sales"] = _f(summary.get("sales"))
                stats["summary_acos"] = _f(summary.get("acos"))
            records, summary_saved = page_records(items, start_d, end_d, seen, summary_saved)
            stats["with_asin"] += sum(1 for r in records if r.get("asin"))

            stats["pages"] = page
            stats["total"] += len(items)

            if not dry_run:
                if not wiped:
                    # 首页确认有数据后，先清空该统计区间的旧数据（幂等）
                    await session.execute(delete(AdCampaignStat).where(
                        AdCampaignStat.period_start == start_d,
                        AdCampaignStat.period_end == end_d,
                    ))
                    await session.commit()
                    wiped = True
                stats["written"] += await _write_batch(session, records)

            if page == 1 or page % LOG_EVERY == 0:
                done = stats["written"] or stats["total"]
                print(f"  page {page}: 返回 {len(items)} 条（数据行 {len(rows)}）"
                      f" | 累计 {done} 条 | 用时 {time.time() - started:.0f}s")
            if len(rows) < page_size:
                break
            page += 1
    finally:
        await session.close()

    if not dry_run:
        await flush_raw()
    stats["elapsed_sec"] = round(time.time() - started, 1)
    print(f"\n{'[dry-run] ' if dry_run else ''}完成: {stats['pages']} 页 | 接口行 {stats['total']} "
          f"| 入库 {stats['written']} | 含ASIN {stats['with_asin']} | 失败 {len(stats['errors'])} "
          f"| 用时 {stats['elapsed_sec']}s")
    if stats["summary_spends"] is not None:
        print(f"汇总行: 花费={stats['summary_spends']} 销售额={stats['summary_sales']} "
              f"ACOS={stats['summary_acos']}")
    return stats


def main():
    parser = argparse.ArgumentParser(description="领星广告活动报表抓取（ad_campaign_stats）")
    parser.add_argument("--start", type=str, default="", help="统计区间起 YYYY-MM-DD")
    parser.add_argument("--end", type=str, default="", help="统计区间止 YYYY-MM-DD（默认今天）")
    parser.add_argument("--days", type=int, default=DEFAULT_DAYS,
                        help=f"最近N天（未给 start 时生效，默认{DEFAULT_DAYS}）")
    parser.add_argument("--profile-ids", type=str, default="", help="广告档案ID，逗号分隔（默认取 .env/内置）")
    parser.add_argument("--page-size", type=int, default=PAGE_SIZE, help=f"每页条数（默认{PAGE_SIZE}）")
    parser.add_argument("--max-pages", type=int, default=MAX_PAGES, help=f"翻页上限（默认{MAX_PAGES}）")
    parser.add_argument("--dry-run", action="store_true", help="只抓取不写库")
    args = parser.parse_args()

    stats = asyncio.run(sync_ad_campaign_report(
        start=args.start or None, end=args.end or None, days=args.days,
        profile_ids=args.profile_ids or None, dry_run=args.dry_run,
        page_size=args.page_size, max_pages=args.max_pages,
    ))
    for err in stats["errors"][:5]:
        print("  ERROR:", err)


if __name__ == "__main__":
    main()
