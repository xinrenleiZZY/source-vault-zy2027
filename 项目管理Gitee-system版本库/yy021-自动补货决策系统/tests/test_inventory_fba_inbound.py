"""FBA在途取值口径：产品表优先，仅当天快照可兜底。"""

from datetime import date
from types import SimpleNamespace

from app.services.calc.inventory import (
    FBA_INBOUND_MISSING_MSG,
    _resolve_fba_inbound,
)


TODAY = date(2026, 10, 20)


def _prod(*, shipped=None, working=None, receiving=None):
    return SimpleNamespace(
        afn_inbound_shipped_quantity=shipped,
        afn_inbound_working_quantity=working,
        afn_inbound_receiving_quantity=receiving,
    )


def _snap(snapshot_date, *, inbound=None, shipped=None):
    return SimpleNamespace(
        snapshot_date=snapshot_date,
        fba_inbound=inbound,
        fba_inbound_shipped=shipped,
    )


def test_product_values_take_priority_over_today_snapshot():
    value, source, error = _resolve_fba_inbound(
        _prod(shipped=10, working=2, receiving=1),
        _snap(TODAY, inbound=99, shipped=99),
        TODAY,
    )

    assert value == 13
    assert source == "product"
    assert error is None


def test_today_snapshot_is_used_when_product_fields_are_missing():
    value, source, error = _resolve_fba_inbound(
        _prod(),
        _snap(TODAY, inbound=8, shipped=3),
        TODAY,
    )

    assert value == 11
    assert source == "snapshot_today"
    assert error is None


def test_old_snapshot_is_not_used_as_fallback():
    value, source, error = _resolve_fba_inbound(
        _prod(),
        _snap(date(2026, 10, 19), inbound=8, shipped=3),
        TODAY,
    )

    assert value is None
    assert source == "none"
    assert error == FBA_INBOUND_MISSING_MSG


def test_missing_product_and_snapshot_returns_empty_with_error():
    value, source, error = _resolve_fba_inbound(_prod(), None, TODAY)

    assert value is None
    assert source == "none"
    assert error == "FBA在途未识别到，当前为空"


def test_explicit_product_zero_is_valid_data():
    value, source, error = _resolve_fba_inbound(
        _prod(shipped=0),
        _snap(TODAY, inbound=8),
        TODAY,
    )

    assert value == 0
    assert source == "product"
    assert error is None
