"""多服务站路由与凭据隔离的确定性单元测试。"""

import ast
from pathlib import Path

from app.services import lx_station
from app.services import station_registry as registry
from app.services.station_concurrency import _concurrency_targets


EXPECTED_ROUTE_ENV = {
    registry.ROUTE_PRODUCT: "LX_SYNC_STATION_PRODUCT",
    registry.ROUTE_PRODUCT_TAGS: "LX_SYNC_STATION_PRODUCT_TAGS",
    registry.ROUTE_SALES: "LX_SYNC_STATION_SALES",
    registry.ROUTE_INVENTORY: "LX_SYNC_STATION_INVENTORY",
    registry.ROUTE_PURCHASE_ORDERS: "LX_SYNC_STATION_PURCHASE_ORDERS",
    registry.ROUTE_PENDING_STOCK: "LX_SYNC_STATION_PENDING_STOCK",
    registry.ROUTE_BOX_QUANTITY: "LX_SYNC_STATION_BOX_QUANTITY",
    registry.ROUTE_SALES_STATISTICS: "LX_SYNC_STATION_SALES_STATISTICS",
    registry.ROUTE_PROFIT_REPORT: "LX_SYNC_STATION_PROFIT_REPORT",
    registry.ROUTE_DAILY_SALES: "LX_SYNC_STATION_DAILY_SALES",
    registry.ROUTE_PURCHASE_PLAN: "LX_SYNC_STATION_PURCHASE_PLAN",
    registry.ROUTE_PURCHASE_BOARD: "LX_SYNC_STATION_PURCHASE_BOARD",
    registry.ROUTE_PURCHASE_ORDER_ITEMS: "LX_SYNC_STATION_PURCHASE_ORDER_ITEMS",
    registry.ROUTE_AD_CAMPAIGN: "LX_SYNC_STATION_AD_CAMPAIGN",
}


def test_all_sync_requests_have_independent_route_variables():
    actual = {route.key: route.env_key for route in registry.STATION_ROUTES}
    assert actual == EXPECTED_ROUTE_ENV
    assert len(set(actual.values())) == len(actual) == 14


def test_two_routes_resolve_to_different_station_profiles(monkeypatch):
    monkeypatch.setenv("LX_STATION_P2_BASE_URL", "http://10.0.0.2:7788")
    monkeypatch.setenv("LX_STATION_P2_USER_ID", "user-p2")
    monkeypatch.setenv("LX_STATION_P2_PASSWORD", "pass-p2")
    monkeypatch.setenv("LX_STATION_P2_ACCOUNT", "lingxing-shared")
    monkeypatch.setenv("LX_STATION_P3_BASE_URL", "http://10.0.0.3:7788")
    monkeypatch.setenv("LX_STATION_P3_USER_ID", "user-p3")
    monkeypatch.setenv("LX_STATION_P3_PASSWORD", "pass-p3")
    monkeypatch.setenv("LX_SYNC_STATION_PRODUCT", "P2")
    monkeypatch.setenv("LX_SYNC_STATION_PRODUCT_TAGS", "P3")

    product = registry.route_profile(registry.ROUTE_PRODUCT)
    tags = registry.route_profile(registry.ROUTE_PRODUCT_TAGS)

    assert (product.key, product.base_url, product.user_id, product.account) == (
        "P2", "http://10.0.0.2:7788", "user-p2", "lingxing-shared"
    )
    assert (tags.key, tags.base_url, tags.user_id) == (
        "P3", "http://10.0.0.3:7788", "user-p3"
    )


def test_route_pool_cycles_across_three_cloned_station_profiles(monkeypatch):
    for profile, url in (
        ("P2", "http://192.168.40.194:7788"),
        ("P3", "http://192.168.40.122:7788"),
        ("P4", "http://192.168.40.123:7788"),
    ):
        monkeypatch.setenv(f"LX_STATION_{profile}_BASE_URL", url)
        monkeypatch.setenv(f"LX_STATION_{profile}_USER_ID", f"user-{profile.lower()}")
        monkeypatch.setenv(f"LX_STATION_{profile}_PASSWORD", f"pass-{profile.lower()}")
        monkeypatch.setenv(f"LX_STATION_{profile}_ACCOUNT", "shared-account")
    monkeypatch.setenv("LX_SYNC_STATION_PRODUCT", "P2, P3, P4")

    assert registry.route_profile_keys(registry.ROUTE_PRODUCT) == ("P2", "P3", "P4")
    profiles = registry.route_profiles(registry.ROUTE_PRODUCT)
    assert [profile.base_url for profile in profiles] == [
        "http://192.168.40.194:7788",
        "http://192.168.40.122:7788",
        "http://192.168.40.123:7788",
    ]


def test_every_station_proxy_callsite_declares_a_route():
    root = Path(__file__).resolve().parents[1]
    files = [
        *root.glob("scripts/*.py"),
        *root.glob("scraper/*.py"),
        root / "app/services/asin_period_performance.py",
    ]
    missing: list[str] = []
    for path in files:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            func = node.func
            if not isinstance(func, ast.Name) or func.id != "station_proxy":
                continue
            if not any(kw.arg == "station_route" for kw in node.keywords):
                missing.append(f"{path.relative_to(root)}:{node.lineno}")
    assert not missing, f"缺少 station_route 的调用点: {missing}"


def test_station_proxy_dispatches_by_route_and_does_not_expose_password(monkeypatch):
    monkeypatch.setenv("LX_STATION_P2_BASE_URL", "http://10.0.0.2:7788")
    monkeypatch.setenv("LX_STATION_P2_USER_ID", "user-p2")
    monkeypatch.setenv("LX_STATION_P2_PASSWORD", "pass-p2")
    monkeypatch.setenv("LX_STATION_P2_ACCOUNT", "lingxing-shared")
    monkeypatch.setenv("LX_SYNC_STATION_PRODUCT", "P2")
    captured: dict[str, str | None] = {}

    def fake_station_call(profile, *_args, **_kwargs):
        captured["profile"] = profile.key
        captured["account"] = _args[3]
        return {"success": True, "data": [], "total": 0}

    monkeypatch.setattr(lx_station, "_station_call", fake_station_call)
    response = lx_station.station_proxy(
        url="https://example.test/api",
        body={},
        station_route=registry.ROUTE_PRODUCT,
    )

    assert captured == {"profile": "P2", "account": "lingxing-shared"}
    assert response["_station"]["profile"] == "P2"
    assert response["_station"]["account"] == "lingxing-shared"
    assert "password" not in response["_station"]
    listed = registry.describe_station_routes()
    assert all("user_id" not in row and "password" not in row for row in listed)


def test_unknown_station_profile_is_reported_without_secret(monkeypatch):
    monkeypatch.setenv("LX_SYNC_STATION_PRODUCT", "P99")
    errors = registry.station_configuration_errors()
    assert any("LX_SYNC_STATION_PRODUCT=P99" in error for error in errors)
    assert all("pass-p" not in error for error in errors)


def test_concurrency_check_covers_every_configured_profile_once():
    targets = _concurrency_targets()
    assert [profile for profile, _route in targets] == list(registry.configured_profile_keys())
    valid_routes = {route.key for route in registry.STATION_ROUTES}
    assert all(route in valid_routes for _profile, route in targets)
