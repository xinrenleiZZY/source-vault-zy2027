"""独立周期调度、账号隔离和增量刷新约束。"""

from app.services.station_registry import get_station_profile
from app.services.sync_refresh import REFRESH_BLOCKING_SOURCES, REFRESH_DEBOUNCE_SECONDS
from app.services.sync_scheduler import RESOURCE_KEYS
from app.tasks import sync_sequence


def test_default_periods_are_independently_configurable():
    steps = {s.key: s for s in sync_sequence.daily_sync_steps()}
    expected = {
        "product": 5,
        "purchase_order_items": 10,
        "product_tags": 10,
        "box_quantity": 10,
        "sales": 5,
        "sales_statistics": 10,
        "inventory": 5,
        "purchase_orders": 5,
        "purchase_sources": 10,
        "daily_sales": 10,
        "profit_report": 10,
        "fx_rate": 30,
        "monthly_lingxing": 60,
        "logistics_arrival": 5,
    }
    for key, interval in expected.items():
        assert steps[key].interval_minutes == interval
        assert steps[key].auto_enabled is True

    assert steps["ad_campaign"].interval_minutes == 60
    assert steps["ad_campaign"].auto_enabled is False
    assert steps["base_analysis"].auto_enabled is True
    assert steps["base_analysis"].interval_minutes == 30
    assert steps["acos"].auto_enabled is False
    assert steps["acos"].include_in_full is False


def test_shared_write_resources_are_declared():
    assert "products.base" in sync_sequence.step_by_key("product").resources
    assert "products.base" in sync_sequence.step_by_key("box_quantity").resources
    assert "product.snapshot" in sync_sequence.step_by_key("product").resources
    assert "product.snapshot" in sync_sequence.step_by_key("product_tags").resources
    assert "inventory.snapshots" in sync_sequence.step_by_key("inventory").resources
    assert "inventory.snapshots" in sync_sequence.step_by_key("purchase_sources").resources
    assert "products.acos" in sync_sequence.step_by_key("ad_campaign").resources


def test_purchase_order_final_authority_is_purchase_sources():
    purchase_orders = sync_sequence.step_by_key("purchase_orders")
    purchase_sources = sync_sequence.step_by_key("purchase_sources")
    assert "products.purchase_orders_pending" in purchase_orders.resources
    assert "products.purchase_on_order" in purchase_orders.resources
    assert "products.purchase_on_order" in purchase_sources.resources


def test_station_profiles_use_their_own_lingxing_accounts(monkeypatch):
    expected = [
        "xiazhanggui-1",
        "xiazhanggui-2",
        "xiazhanggui-3",
        "xiazhanggui-4",
        "xiazhanggui5",
        "xiazhanggui-6",
    ]
    for index, account in enumerate(expected, start=2):
        monkeypatch.setenv(f"LX_STATION_P{index}_BASE_URL", "http://127.0.0.1:7788")
        monkeypatch.setenv(f"LX_STATION_P{index}_USER_ID", account)
        monkeypatch.setenv(f"LX_STATION_P{index}_PASSWORD", "test")
        monkeypatch.setenv(f"LX_STATION_P{index}_ACCOUNT", account)
    profiles = [get_station_profile(f"P{i}") for i in range(2, 8)]
    assert [p.account for p in profiles] == expected
    assert len({p.account for p in profiles}) == 6


def test_refresh_is_debounced_for_one_minute():
    assert REFRESH_DEBOUNCE_SECONDS == 60
    assert "product" in REFRESH_BLOCKING_SOURCES
    assert "box_quantity" in REFRESH_BLOCKING_SOURCES
    assert "inventory" in REFRESH_BLOCKING_SOURCES
    assert RESOURCE_KEYS["purchase_sources"] == (
        "inventory.snapshots", "products.purchase_on_order"
    )
