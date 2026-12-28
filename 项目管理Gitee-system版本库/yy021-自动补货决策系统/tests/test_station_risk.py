"""服务站账号级 429 风控冷却。"""

from datetime import datetime, timezone

import pytest

from app.services import lx_station
from app.services.station_registry import StationProfile
from app.services.station_risk import (
    effective_cooldown_seconds,
    parse_retry_after_seconds,
    sync_keys_for_profile,
)


def test_parse_retry_after_numeric_seconds():
    assert parse_retry_after_seconds("120") == 120
    assert parse_retry_after_seconds("0") == 0
    assert parse_retry_after_seconds("-3") == 0
    assert parse_retry_after_seconds("invalid") is None
    assert parse_retry_after_seconds(None) is None


def test_parse_retry_after_http_date():
    now = datetime(2026, 11, 4, 0, 0, tzinfo=timezone.utc)
    assert parse_retry_after_seconds(
        "Wed, 04 Nov 2026 00:05:30 GMT", now=now
    ) == 330


def test_default_cooldown_is_two_hours_and_honors_longer_retry_after(monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings, "LX_STATION_RISK_COOLDOWN_SECONDS", 7200)
    assert effective_cooldown_seconds() == 7200
    assert effective_cooldown_seconds(900) == 7200
    assert effective_cooldown_seconds(9000) == 9000


def test_profile_cooldown_pauses_all_routes_for_that_account():
    assert set(sync_keys_for_profile("P1")) == {"product", "purchase_order_items"}
    assert set(sync_keys_for_profile("P2")) == {"product_tags", "box_quantity"}
    assert set(sync_keys_for_profile("P3")) == {"sales", "sales_statistics"}
    assert set(sync_keys_for_profile("P4")) == {"inventory", "purchase_orders"}
    assert set(sync_keys_for_profile("P5")) == {"purchase_orders", "purchase_sources"}
    assert set(sync_keys_for_profile("P6")) == {"daily_sales", "purchase_sources"}
    assert set(sync_keys_for_profile("P7")) == {"profit_report", "ad_campaign"}


def test_http_429_raises_account_rate_limit_error(monkeypatch):
    profile = StationProfile(
        key="P7",
        base_url="http://station.test",
        user_id="user",
        password="password",
        account="account",
        timeout=30,
        max_concurrency=3,
    )

    class Response:
        status_code = 429
        headers = {"Retry-After": "9000"}
        text = "rate limited"

        def json(self):
            return {"success": False}

    class Session:
        def post(self, *_args, **_kwargs):
            return Response()

    monkeypatch.setattr(lx_station, "_login", lambda *_args, **_kwargs: "token")
    monkeypatch.setattr(lx_station, "_station_slot", lambda _profile: _null_context())
    monkeypatch.setattr(lx_station, "_session_for", lambda _profile: Session())
    monkeypatch.setattr(
        lx_station,
        "_activate_profile_cooldown",
        lambda *_args, **_kwargs: 9_999_999_999.0,
    )

    with pytest.raises(lx_station.StationRateLimitError) as exc:
        lx_station._station_call(
            profile, None, "https://lingxing.test/api", {}, None, False, 30,
            "ad_campaign",
        )

    assert exc.value.profile_key == "P7"
    assert exc.value.status_code == 429
    assert exc.value.route == "ad_campaign"
    assert exc.value.retry_after_seconds == 9000


def test_wrapped_rate_limit_is_detected_through_exception_chain():
    root = lx_station.StationRateLimitError(
        "429",
        profile_key="P2",
        route="product_tags",
        endpoint="https://lingxing.test/tags",
        retry_after_seconds=7200,
        cooldown_until=9_999_999_999.0,
    )
    try:
        try:
            raise root
        except Exception as exc:
            raise RuntimeError("wrapper") from exc
    except RuntimeError as wrapped:
        assert lx_station.is_station_rate_limit_error(wrapped) is True


def test_token_expired_fast_fails_and_temporarily_circuits_profile(monkeypatch):
    profile = StationProfile(
        key="P18",
        base_url="http://station.test",
        user_id="user",
        password="password",
        account="account",
        timeout=30,
        max_concurrency=3,
    )
    lx_station._profile_transient_until.clear()
    lx_station._profile_transient_reason.clear()

    class Response:
        status_code = 400
        headers = {}
        text = '{"error":"token_expired","message":"token expired"}'

        def json(self):
            return {"success": False, "error": "token_expired"}

    class Session:
        def post(self, *_args, **_kwargs):
            return Response()

    monkeypatch.setattr(lx_station, "_login", lambda *_args, **_kwargs: "token")
    monkeypatch.setattr(lx_station, "_station_slot", lambda _profile: _null_context())
    monkeypatch.setattr(lx_station, "_session_for", lambda _profile: Session())

    with pytest.raises(lx_station.StationError, match="token_expired"):
        lx_station._station_call(
            profile, None, "https://lingxing.test/api", {}, None, False, 30,
            "inventory",
        )
    assert ("P18", "inventory") in lx_station._profile_transient_until
    with pytest.raises(lx_station.StationError, match="快速切换"):
        lx_station._station_call(
            profile, None, "https://lingxing.test/api", {}, None, False, 30,
            "inventory",
        )
    lx_station._profile_transient_until.clear()
    lx_station._profile_transient_reason.clear()


class _null_context:
    def __enter__(self):
        return None

    def __exit__(self, *_args):
        return False
