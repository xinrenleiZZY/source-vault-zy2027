"""showOnline 共享抓取缓存测试。"""

from __future__ import annotations

from scripts import show_online_shared


def test_shared_show_online_cache_fetches_once(tmp_path, monkeypatch):
    monkeypatch.setattr(show_online_shared, "_memory_result", None)
    monkeypatch.setattr(show_online_shared, "_memory_mtime_ns", 0)
    cache_file = tmp_path / "show_online.json.gz"
    lock_file = tmp_path / "show_online.lock"
    calls: list[str] = []

    def fake_fetch(route: str):
        calls.append(route)
        return ([{"asin": "B0TEST0001", "afn_inbound_working_quantity": 0}], 1)

    first = show_online_shared.get_shared_show_online_items(
        cache_file=cache_file,
        lock_file=lock_file,
        ttl_seconds=60,
        fetch_fn=fake_fetch,
    )
    second = show_online_shared.get_shared_show_online_items(
        cache_file=cache_file,
        lock_file=lock_file,
        ttl_seconds=60,
        fetch_fn=fake_fetch,
    )

    assert calls == ["inventory"]
    assert first["cache_hit"] is False
    assert second["cache_hit"] is True
    assert second["items"] == first["items"]
    assert second["station_route"] == "inventory"


def test_shared_show_online_falls_back_to_sales_route(tmp_path, monkeypatch):
    monkeypatch.setattr(show_online_shared, "_memory_result", None)
    monkeypatch.setattr(show_online_shared, "_memory_mtime_ns", 0)
    calls: list[str] = []

    def fake_fetch(route: str):
        calls.append(route)
        if route == "inventory":
            raise RuntimeError("inventory station unavailable")
        return ([{"asin": "B0TEST0002"}], 1)

    result = show_online_shared.get_shared_show_online_items(
        cache_file=tmp_path / "show_online.json.gz",
        lock_file=tmp_path / "show_online.lock",
        ttl_seconds=60,
        fetch_fn=fake_fetch,
    )

    assert calls == ["inventory", "sales"]
    assert result["station_route"] == "sales"
    assert result["items"][0]["asin"] == "B0TEST0002"
