"""物流追踪实时库服务（FBA 货件到货明细 + ASIN 最早到货时间）。

数据源：GET /api/v1/arrival/export。

全量接口每条记录固定包含：
  - ASIN
  - 品名
  - shipment_id
  - 发货量
  - time

本服务先按 (ASIN, shipment_id, time) 去重并保存全部货件，再从全部明细派生
{ASIN: 今天及之后最早到货日}，供库存与采购计算使用。
"""

import logging
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

import httpx
from sqlalchemy import delete, insert

from app.config import settings
from app.database import async_session_factory
from app.models.logistics_arrival import LogisticsArrivalItem
from app.services.raw_store import collect_raw

logger = logging.getLogger(__name__)

WRITE_BATCH = 1000

# 按天缓存：{ASIN: 今天及之后最早到货时间(YYYY-MM-DD)}
_cache: dict[str, str] | None = None
_cache_date: date | None = None
# 最近一次拉取失败原因（供调用方区分接口异常和确实无记录）
_last_error: str | None = None


def _text(value) -> str:
    return "" if value is None else str(value).strip()


def _item_value(item: dict, chinese_key: str, english_key: str) -> str:
    if chinese_key in item:
        return _text(item.get(chinese_key))
    return _text(item.get(english_key))


def parse_arrival_export(data: dict) -> tuple[list[dict], dict]:
    """校验并清洗全量接口响应。

    返回 (按 ASIN/shipment_id/time 排序且去重的货件明细, 接口元信息)。
    结构或必填字段异常时抛错，调用方不会用残缺批次覆盖已有数据。
    """
    if not isinstance(data, dict):
        raise RuntimeError("物流到货接口响应不是JSON对象")
    if data.get("code") != 0:
        raise RuntimeError(f"物流到货接口返回错误: {data.get('message')}，code={data.get('code')}")

    payload = data.get("data") or {}
    raw_items = payload.get("items") or []
    if not isinstance(raw_items, list):
        raise RuntimeError("物流到货接口 data.items 不是数组")

    records: dict[tuple[str, str, date], dict] = {}
    for index, raw in enumerate(raw_items):
        if not isinstance(raw, dict):
            raise RuntimeError(f"物流到货接口 items[{index}] 不是对象")
        asin = _item_value(raw, "ASIN", "asin").upper()
        shipment_id = _text(raw.get("shipment_id"))
        arrival_text = _text(raw.get("time"))
        if not asin:
            raise RuntimeError(f"物流到货接口 items[{index}] 缺少ASIN")
        if not shipment_id:
            raise RuntimeError(f"物流到货接口 items[{index}] 缺少shipment_id")
        if not arrival_text:
            raise RuntimeError(f"物流到货接口 items[{index}] 缺少time")
        try:
            arrival_date = date.fromisoformat(arrival_text)
        except ValueError as exc:
            raise RuntimeError(
                f"物流到货接口 items[{index}] time格式无效: {arrival_text}"
            ) from exc

        key = (asin, shipment_id, arrival_date)
        if key in records:
            continue
        records[key] = {
            "asin": asin,
            "product_name": _item_value(raw, "品名", "product_name"),
            "shipment_id": shipment_id,
            "quantity": _item_value(raw, "发货量", "quantity"),
            "arrival_date": arrival_date,
        }

    items = sorted(
        records.values(),
        key=lambda item: (item["asin"], item["arrival_date"], item["shipment_id"]),
    )
    meta = data.get("meta") or {}
    info = {
        "run_id": _text(payload.get("run_id") or meta.get("run_id")),
        "logic_version": _text(payload.get("logic_version")),
        "generated_at": _text(payload.get("generated_at")),
        "source_total": payload.get("total"),
    }
    return items, info


def build_earliest_arrival_map(
    items: list[dict],
    today: date | None = None,
) -> dict[str, str]:
    """从全量货件明细派生每个 ASIN 今天及之后的最早到货日。"""
    boundary = today or date.today()
    mapping: dict[str, str] = {}
    for item in items:
        asin = item["asin"]
        arrival_date = item["arrival_date"]
        if arrival_date < boundary:
            continue
        value = arrival_date.isoformat()
        if asin not in mapping or value < mapping[asin]:
            mapping[asin] = value
    return mapping


def _quantity_text(value: Decimal) -> str:
    if value == value.to_integral_value():
        return str(int(value))
    return format(value.normalize(), "f")


def summarize_arrival_by_asin_time(items: list[dict]) -> list[dict]:
    """按 (ASIN,time) 汇总发货量和货件数，保留全部到货日期。"""
    grouped: dict[tuple[str, date], dict] = {}
    for item in items:
        key = (item["asin"], item["arrival_date"])
        group = grouped.setdefault(
            key,
            {"asin": key[0], "arrival_date": key[1], "quantity": Decimal("0"), "shipments": set()},
        )
        quantity = _text(item.get("quantity"))
        if quantity:
            try:
                group["quantity"] += Decimal(quantity.replace(",", ""))
            except InvalidOperation as exc:
                raise RuntimeError(
                    f"物流到货发货量无效: {key[0]} / {item.get('shipment_id')} / {quantity}"
                ) from exc
        group["shipments"].add(item["shipment_id"])

    result = [
        {
            "asin": key[0],
            "arrival_date": key[1],
            "quantity": _quantity_text(group["quantity"]),
            "shipment_count": len(group["shipments"]),
        }
        for key, group in grouped.items()
    ]
    return sorted(result, key=lambda item: (item["asin"], item["arrival_date"]))


async def _replace_arrival_items(items: list[dict], info: dict) -> None:
    """原子替换全量表：同一批次要么完整写入，要么保留旧数据。"""
    now = datetime.now()
    records = [
        {
            **item,
            "source_run_id": info.get("run_id") or None,
            "logic_version": info.get("logic_version") or None,
            "synced_at": now,
        }
        for item in items
    ]
    async with async_session_factory() as session:
        await session.execute(delete(LogisticsArrivalItem))
        for start in range(0, len(records), WRITE_BATCH):
            await session.execute(insert(LogisticsArrivalItem), records[start:start + WRITE_BATCH])
        await session.commit()


async def _fetch_arrival_export() -> tuple[list[dict], dict]:
    """请求并清洗物流实时库全量货件数据。"""
    if not settings.LOGISTICS_API_URL:
        raise RuntimeError("物流实时库未配置 LOGISTICS_API_URL")
    url = f"{settings.LOGISTICS_API_URL.rstrip('/')}/api/v1/arrival/export"
    params: dict = {}
    headers = {"Content-Type": "application/json"}
    if settings.LOGISTICS_API_TOKEN:
        headers["X-API-Token"] = settings.LOGISTICS_API_TOKEN
    async with httpx.AsyncClient(timeout=settings.LOGISTICS_API_TIMEOUT) as client:
        resp = await client.get(url, params=params, headers=headers)
        resp.raise_for_status()
        data = resp.json()
    collect_raw(
        "logistics_arrival",
        data,
        url=url,
        method="GET",
        params=params,
        status_code=resp.status_code,
    )
    return parse_arrival_export(data)


async def _fetch_arrival_map() -> dict[str, str]:
    """兼容旧调用：抓取全量明细后派生最早到货映射。"""
    items, _info = await _fetch_arrival_export()
    return build_earliest_arrival_map(items)


async def refresh_arrival_data() -> dict:
    """强制刷新全量货件表并更新最早到货映射缓存。"""
    global _cache, _cache_date, _last_error
    items, info = await _fetch_arrival_export()
    await _replace_arrival_items(items, info)
    mapping = build_earliest_arrival_map(items)
    _cache, _cache_date, _last_error = mapping, date.today(), None
    return {"items": items, "map": mapping, "meta": info}


async def refresh_arrival_map() -> dict[str, str]:
    """强制请求物流实时库；失败时抛错，供同步任务记录 failed 终态。"""
    mapping = await get_arrival_map(force=True)
    error = get_last_error()
    if error:
        raise RuntimeError(error)
    return mapping


async def get_arrival_map(force: bool = False) -> dict[str, str]:
    """获取 {ASIN: 今天及之后最早到货日} 映射（按天缓存）。

    force=True 强制刷新；接口失败时返回上次缓存或空映射，并记录错误原因。
    成功响应（含空结果）同样按天缓存，避免每个 ASIN 重复请求。
    """
    global _cache, _cache_date, _last_error
    today = date.today()
    if not force and _cache is not None and _cache_date == today:
        return _cache
    try:
        result = await refresh_arrival_data()
    except Exception as exc:  # noqa: BLE001
        _last_error = str(exc)
        logger.warning("物流到货接口请求失败，回退缓存: %s", exc)
        return _cache or {}
    return result["map"]


def get_last_error() -> str | None:
    """最近一次拉取物流到货接口的失败原因；成功或无请求时为 None。"""
    return _last_error


async def get_inbound_arrival_date(asin: str) -> str | None:
    """获取指定 ASIN 今天及之后最早的 FBA 到货时间；无记录返回 None。"""
    if not settings.LOGISTICS_API_URL:
        return None
    asin = (asin or "").strip().upper()
    if not asin:
        return None
    mapping = await get_arrival_map()
    return mapping.get(asin)
