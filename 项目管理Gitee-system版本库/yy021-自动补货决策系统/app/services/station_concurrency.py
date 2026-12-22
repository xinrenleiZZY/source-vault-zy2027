"""领星服务站路由池并发连通性自检。"""

from __future__ import annotations

import asyncio
import time

from app.services.lx_station import station_proxy
from app.services.station_registry import (
    ROUTE_PRODUCT,
    STATION_ROUTES,
    configured_profile_keys,
    route_profile_keys,
)
URL = "https://gw.lingxingerp.com/listing-api/api/product/showOnline"


def _probe(profile_key: str, route: str, index: int) -> dict:
    started = time.monotonic()
    try:
        response = station_proxy(
            url=URL,
            body={
                "offset": 0,
                "length": 1,
                "search_field": "msku",
                "pvi_ids": "",
                "exact_search": 1,
                "sids": "",
                "status": "",
                "is_pair": "",
                "fulfillment_channel_type": "",
                "global_tag_ids": "",
                "req_time_sequence": f"/listing-api/api/product/showOnline$preflight${index}",
            },
            station_route=route,
            profile_key=profile_key,
        )
        return {
            "profile": profile_key,
            "route": route,
            "ok": bool(response.get("success")),
            "total": response.get("total"),
            "duration_ms": int((time.monotonic() - started) * 1000),
            "station": response.get("_station"),
            "error": None if response.get("success") else str(response.get("message") or "")[:300],
        }
    except Exception as exc:  # noqa: BLE001
        return {
            "profile": profile_key,
            "route": route,
            "ok": False,
            "total": None,
            "duration_ms": int((time.monotonic() - started) * 1000),
            "station": None,
            "error": f"{type(exc).__name__}: {exc}"[:500],
        }


def _concurrency_targets() -> list[tuple[str, str]]:
    """每个已配置档案取一个代表路由，确保每台服务站都能被独立探活。"""
    route_keys = {route.key: route_profile_keys(route.key) for route in STATION_ROUTES}
    targets: list[tuple[str, str]] = []
    for profile_key in configured_profile_keys():
        route = next(
            (key for key, profiles in route_keys.items() if profile_key in profiles),
            ROUTE_PRODUCT,
        )
        targets.append((profile_key, route))
    return targets


async def check_station_concurrency() -> dict:
    started = time.monotonic()
    targets = _concurrency_targets()
    results = await asyncio.gather(*[
        asyncio.to_thread(_probe, profile_key, route, index)
        for index, (profile_key, route) in enumerate(targets)
    ])
    elapsed = int((time.monotonic() - started) * 1000)
    ok_count = sum(1 for row in results if row["ok"])
    return {
        "ok": ok_count == len(results),
        "success_count": ok_count,
        "total": len(results),
        "elapsed_ms": elapsed,
        "results": results,
    }
