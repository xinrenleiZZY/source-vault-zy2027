"""实时汇率开关值解析。"""

from scripts.sync_fx_rate import is_fx_realtime_enabled


def test_fx_realtime_enabled_values():
    assert is_fx_realtime_enabled(1)
    assert is_fx_realtime_enabled("1")
    assert is_fx_realtime_enabled("true")
    assert not is_fx_realtime_enabled(0)
    assert not is_fx_realtime_enabled("0")
    assert not is_fx_realtime_enabled("false")
