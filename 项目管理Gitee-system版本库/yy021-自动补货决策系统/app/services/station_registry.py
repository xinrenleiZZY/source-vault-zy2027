# -*- coding: utf-8 -*-
"""领星 API 服务站路由注册表。

一个同步请求先选择路由键（例如 ``product``），路由键再指向服务站档案
（例如 ``P1``）。服务站档案统一保存地址、账号、密码、超时和并发上限，
因此同一服务站负责多个接口时无需重复账号配置，不同服务站之间也不会
共用登录 Token。

兼容旧配置：
    LX_STATION_BASE_URL / LX_STATION_USER_ID / LX_STATION_PASSWORD
    会被视为默认档案 P1。
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path

from dotenv import dotenv_values

from app.config import settings


PROJECT_ROOT = Path(__file__).resolve().parents[2]

ROUTE_PRODUCT = "product"
ROUTE_PRODUCT_TAGS = "product_tags"
ROUTE_SALES = "sales"
ROUTE_INVENTORY = "inventory"
ROUTE_PURCHASE_ORDERS = "purchase_orders"
ROUTE_PENDING_STOCK = "pending_stock"
ROUTE_BOX_QUANTITY = "box_quantity"
ROUTE_SALES_STATISTICS = "sales_statistics"
ROUTE_PROFIT_REPORT = "profit_report"
ROUTE_DAILY_SALES = "daily_sales"
ROUTE_PURCHASE_PLAN = "purchase_plan"
ROUTE_PURCHASE_BOARD = "purchase_board"
ROUTE_PURCHASE_ORDER_ITEMS = "purchase_order_items"
ROUTE_AD_CAMPAIGN = "ad_campaign"


@dataclass(frozen=True)
class StationRoute:
    key: str
    env_key: str
    label: str
    endpoint: str


@dataclass(frozen=True, repr=False)
class StationProfile:
    key: str
    base_url: str
    user_id: str
    password: str
    account: str
    timeout: float
    max_concurrency: int

    @property
    def configured(self) -> bool:
        return bool(self.base_url and self.user_id and self.password)


STATION_ROUTES: tuple[StationRoute, ...] = (
    StationRoute(ROUTE_PRODUCT, "LX_SYNC_STATION_PRODUCT", "产品同步",
                 "listing-api/api/product/showOnline"),
    StationRoute(ROUTE_PRODUCT_TAGS, "LX_SYNC_STATION_PRODUCT_TAGS", "产品标签同步",
                 "global-tag/global/tag/relation/getRelationTagList"),
    StationRoute(ROUTE_SALES, "LX_SYNC_STATION_SALES", "销量同步",
                 "listing-api/api/product/showOnline"),
    StationRoute(ROUTE_INVENTORY, "LX_SYNC_STATION_INVENTORY", "库存同步",
                 "listing-api/api/product/showOnline"),
    StationRoute(ROUTE_PURCHASE_ORDERS, "LX_SYNC_STATION_PURCHASE_ORDERS", "采购待到货",
                 "api/purchase/orderListsV2"),
    StationRoute(ROUTE_PENDING_STOCK, "LX_SYNC_STATION_PENDING_STOCK", "库存明细兜底",
                 "api/storage/lists"),
    StationRoute(ROUTE_BOX_QUANTITY, "LX_SYNC_STATION_BOX_QUANTITY", "箱规同步",
                 "api/product/lists"),
    StationRoute(ROUTE_SALES_STATISTICS, "LX_SYNC_STATION_SALES_STATISTICS", "销售统计",
                 "sales-statistics/report/list"),
    StationRoute(ROUTE_PROFIT_REPORT, "LX_SYNC_STATION_PROFIT_REPORT", "经营利润报表",
                 "bd/profit/report/report/asin/list"),
    StationRoute(ROUTE_DAILY_SALES, "LX_SYNC_STATION_DAILY_SALES", "逐日销量",
                 "sales-statistics/report/list"),
    StationRoute(ROUTE_PURCHASE_PLAN, "LX_SYNC_STATION_PURCHASE_PLAN", "采购计划",
                 "api/module/purchase/plan/listNew"),
    StationRoute(ROUTE_PURCHASE_BOARD, "LX_SYNC_STATION_PURCHASE_BOARD", "采购单看板",
                 "api/purchase_report/purchaseOrderBoard"),
    StationRoute(ROUTE_PURCHASE_ORDER_ITEMS, "LX_SYNC_STATION_PURCHASE_ORDER_ITEMS",
                 "采购单产品明细", "api/purchase/orderListsV2"),
    StationRoute(ROUTE_AD_CAMPAIGN, "LX_SYNC_STATION_AD_CAMPAIGN", "广告活动报表",
                 "pb-newad-web/v2/ad_report/profile/campaign/index"),
)

_ROUTES_BY_KEY = {route.key: route for route in STATION_ROUTES}
_PROFILE_URL_RE = re.compile(r"^LX_STATION_([A-Za-z][A-Za-z0-9_]*)_BASE_URL$")
_ENV_REF_RE = re.compile(r"^\$\{([A-Za-z_][A-Za-z0-9_]*)(?::-([^}]*))?\}$")
_DOTENV_PATH = PROJECT_ROOT / ".env"


def _dotenv_values() -> dict[str, str]:
    try:
        return {k: str(v or "") for k, v in dotenv_values(_DOTENV_PATH).items()}
    except Exception:
        return {}


def _env_value(name: str, default: str = "", _seen: tuple[str, ...] = ()) -> str:
    if name in _seen:
        raise ValueError(f"环境变量循环引用: {' -> '.join((*_seen, name))}")
    seen = (*_seen, name)
    value = os.getenv(name)
    if value is not None and value != "":
        value = value.strip()
        ref = _ENV_REF_RE.fullmatch(value)
        if ref:
            return _env_value(ref.group(1), ref.group(2) or default, seen)
        return value
    value = _dotenv_values().get(name, "")
    if not value:
        return default
    value = value.strip()
    ref = _ENV_REF_RE.fullmatch(value)
    if ref:
        return _env_value(ref.group(1), ref.group(2) or default, seen)
    return value


def default_profile_key() -> str:
    return (_env_value("LX_STATION_DEFAULT_PROFILE", "P1") or "P1").upper()


def _profile_keys() -> set[str]:
    keys: set[str] = set()
    for name in os.environ:
        match = _PROFILE_URL_RE.match(name)
        if match:
            keys.add(match.group(1).upper())
    for name in _dotenv_values():
        match = _PROFILE_URL_RE.match(name)
        if match:
            keys.add(match.group(1).upper())
    keys.add(default_profile_key())
    return keys


def _as_float(value: str, default: float) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _as_int(value: str, default: int) -> int:
    try:
        return max(1, int(value))
    except (TypeError, ValueError):
        return max(1, default)


def get_station_profile(profile_key: str) -> StationProfile:
    key = (profile_key or default_profile_key()).strip().upper()
    prefix = f"LX_STATION_{key}_"
    base_url = _env_value(f"{prefix}BASE_URL")
    user_id = _env_value(f"{prefix}USER_ID")
    password = _env_value(f"{prefix}PASSWORD")
    account = _env_value(f"{prefix}ACCOUNT")

    # 旧全局配置只映射到默认档案，避免多个服务站误用同一租户身份。
    if key == default_profile_key() and not any((base_url, user_id, password)):
        base_url = settings.LX_STATION_BASE_URL or _env_value("LX_STATION_BASE_URL")
        user_id = settings.LX_STATION_USER_ID or _env_value("LX_STATION_USER_ID")
        password = settings.LX_STATION_PASSWORD or _env_value("LX_STATION_PASSWORD")

    timeout = _as_float(
        _env_value(f"{prefix}TIMEOUT", str(settings.LX_STATION_TIMEOUT)),
        settings.LX_STATION_TIMEOUT,
    )
    max_concurrency = _as_int(
        _env_value(
            f"{prefix}MAX_CONCURRENCY",
            str(getattr(settings, "LX_STATION_DEFAULT_MAX_CONCURRENCY", 17)),
        ),
        int(getattr(settings, "LX_STATION_DEFAULT_MAX_CONCURRENCY", 17)),
    )
    return StationProfile(
        key=key,
        base_url=base_url.rstrip("/"),
        user_id=user_id,
        password=password,
        account=account,
        timeout=timeout,
        max_concurrency=max_concurrency,
    )


def get_station_route(route_key: str) -> StationRoute:
    route = _ROUTES_BY_KEY.get(route_key)
    if route is None:
        raise KeyError(f"未知服务站路由: {route_key}")
    return route


def route_profile_keys(route_key: str) -> tuple[str, ...]:
    """返回路由的档案池；逗号/分号分隔，按配置顺序轮询。"""
    route = get_station_route(route_key)
    raw = _env_value(route.env_key, default_profile_key()) or default_profile_key()
    keys = [
        item.strip().upper()
        for item in re.split(r"[,;，；\s]+", raw)
        if item.strip()
    ]
    return tuple(dict.fromkeys(keys)) or (default_profile_key(),)


def route_profile_key(route_key: str) -> str:
    """兼容单档案调用方：返回路由池中的主档案。"""
    return route_profile_keys(route_key)[0]


def route_profile(route_key: str) -> StationProfile:
    return get_station_profile(route_profile_key(route_key))


def route_profiles(route_key: str) -> tuple[StationProfile, ...]:
    return tuple(get_station_profile(key) for key in route_profile_keys(route_key))


def configured_profile_keys() -> tuple[str, ...]:
    def sort_key(key: str) -> tuple[int, str]:
        match = re.fullmatch(r"P(\d+)", key)
        return (int(match.group(1)), "") if match else (10_000, key)

    return tuple(sorted(_profile_keys(), key=sort_key))


def station_configuration_errors() -> list[str]:
    """返回全部路由配置错误；错误信息不包含密码。"""
    errors: list[str] = []
    known = _profile_keys()
    for route in STATION_ROUTES:
        try:
            profile_keys = route_profile_keys(route.key)
        except (KeyError, ValueError) as exc:
            errors.append(str(exc))
            continue
        for profile_key in profile_keys:
            if profile_key not in known:
                errors.append(
                    f"{route.env_key}={profile_key} 引用了不存在的服务站档案；"
                    f"请配置 LX_STATION_{profile_key}_BASE_URL / USER_ID / PASSWORD"
                )
                continue
            try:
                profile = get_station_profile(profile_key)
            except ValueError as exc:
                errors.append(f"服务站 {profile_key} 配置无效: {exc}")
                continue
            missing = [
                name
                for name, value in (
                    ("BASE_URL", profile.base_url),
                    ("USER_ID", profile.user_id),
                    ("PASSWORD", profile.password),
                )
                if not value
            ]
            if missing:
                errors.append(
                    f"服务站 {profile_key} 缺少 " +
                    " / ".join(f"LX_STATION_{profile_key}_{name}" for name in missing)
                )
            elif not profile.base_url.startswith(("http://", "https://")):
                errors.append(
                    f"服务站 {profile_key} 地址必须以 http:// 或 https:// 开头: {profile.base_url}"
                )
    return list(dict.fromkeys(errors))


def describe_station_routes() -> list[dict]:
    """给 API、日志和文档使用；不返回账号或密码。"""
    rows: list[dict] = []
    for route in STATION_ROUTES:
        try:
            profile_keys = route_profile_keys(route.key)
            profiles = [get_station_profile(key) for key in profile_keys]
            base_urls = [profile.base_url for profile in profiles]
            accounts = [profile.account for profile in profiles]
            max_concurrency = sum(profile.max_concurrency for profile in profiles)
        except (KeyError, ValueError):
            profile_keys = ("INVALID",)
            base_urls = []
            accounts = []
            max_concurrency = 0
        rows.append({
            "route": route.key,
            "env_key": route.env_key,
            "label": route.label,
            "endpoint": route.endpoint,
            "profile": ",".join(profile_keys),
            "profiles": list(profile_keys),
            "base_url": " | ".join(base_urls),
            "base_urls": base_urls,
            "account": " | ".join(item for item in accounts if item),
            "max_concurrency": max_concurrency,
        })
    return rows
