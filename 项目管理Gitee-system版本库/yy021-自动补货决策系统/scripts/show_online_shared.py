# -*- coding: utf-8 -*-
"""sales / inventory 共享的 showOnline 全量响应抓取。

两个任务原本各自调用同一个 51MB 的 showOnline 全量接口。这里以共享卷中的
gzip 文件作为短期缓存（默认 285 秒），并用跨进程文件锁保证同一周期只有一个
任务真正访问上游；另一个任务直接复用同一份数据。
"""

from __future__ import annotations

import gzip
import json
import os
import threading
import time
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from app.config import settings
from app.services.lx_station import StationError
from app.services.station_registry import ROUTE_INVENTORY, ROUTE_SALES

BASE_DIR = Path(__file__).resolve().parents[1]
CACHE_DIR = BASE_DIR / "p_id" / "cache"
CACHE_FILE = CACHE_DIR / "show_online_latest.json.gz"
LOCK_FILE = CACHE_DIR / "show_online_latest.lock"

_process_lock = threading.Lock()
_memory_result: dict | None = None
_memory_mtime_ns: int = 0


def _ttl_seconds() -> int:
    return max(60, int(getattr(settings, "SHOW_ONLINE_CACHE_SECONDS", 285) or 285))


def _read_cache(cache_file: Path, ttl: int) -> dict | None:
    global _memory_result, _memory_mtime_ns
    try:
        stat = cache_file.stat()
    except FileNotFoundError:
        return None
    if time.time() - stat.st_mtime > ttl:
        return None
    if _memory_result is not None and _memory_mtime_ns == stat.st_mtime_ns:
        return {**_memory_result, "cache_hit": True}
    try:
        with gzip.open(cache_file, "rt", encoding="utf-8") as handle:
            data = json.load(handle)
        if not isinstance(data, dict) or not isinstance(data.get("items"), list):
            return None
        if not data["items"]:
            return None
        _memory_result = data
        _memory_mtime_ns = stat.st_mtime_ns
        return {**data, "cache_hit": True}
    except (OSError, ValueError, TypeError):
        return None


def _write_cache(cache_file: Path, payload: dict) -> None:
    cache_file.parent.mkdir(parents=True, exist_ok=True)
    temp_path = cache_file.with_name(f"{cache_file.name}.{os.getpid()}.tmp")
    with gzip.open(temp_path, "wt", encoding="utf-8", compresslevel=6) as handle:
        json.dump(payload, handle, ensure_ascii=False, separators=(",", ":"))
    os.replace(temp_path, cache_file)


@contextmanager
def _cross_process_lock(lock_file: Path, timeout_seconds: float = 240.0):
    lock_file.parent.mkdir(parents=True, exist_ok=True)
    deadline = time.monotonic() + timeout_seconds
    acquired = False
    while time.monotonic() < deadline:
        try:
            fd = os.open(str(lock_file), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, f"{os.getpid()} {time.time():.3f}".encode())
            os.close(fd)
            acquired = True
            break
        except FileExistsError:
            try:
                age = time.time() - lock_file.stat().st_mtime
                if age > 600:
                    lock_file.unlink(missing_ok=True)
                    continue
            except FileNotFoundError:
                continue
            time.sleep(0.5)
    if not acquired:
        raise StationError("等待 showOnline 共享抓取锁超时")
    try:
        yield
    finally:
        try:
            lock_file.unlink(missing_ok=True)
        except OSError:
            pass


def _default_fetch(route: str) -> tuple[list[dict], int]:
    from scripts.daily_sales_snapshot import fetch_all

    return fetch_all(1, station_route=route)


def get_shared_show_online_items(
    *,
    cache_file: Path | None = None,
    lock_file: Path | None = None,
    ttl_seconds: int | None = None,
    fetch_fn=None,
    preferred_route: str | None = None,
) -> dict:
    """返回 {items,total,fetched_at,station_route,cache_hit}。

    缓存有效期内的第二次调用不访问领星；无缓存时依次使用 inventory、sales
    服务站池抓取一次，抓取成功后原子写入共享缓存。
    """
    global _memory_result, _memory_mtime_ns
    cache_path = Path(cache_file or CACHE_FILE)
    lock_path = Path(lock_file or LOCK_FILE)
    ttl = max(1, int(ttl_seconds or _ttl_seconds()))
    fetcher = fetch_fn or _default_fetch

    cached = _read_cache(cache_path, ttl)
    if cached is not None:
        return cached

    with _process_lock:
        cached = _read_cache(cache_path, ttl)
        if cached is not None:
            return cached
        with _cross_process_lock(lock_path):
            cached = _read_cache(cache_path, ttl)
            if cached is not None:
                return cached
            errors: list[str] = []
            preferred = preferred_route or ROUTE_INVENTORY
            routes = [preferred] + [
                route for route in (ROUTE_INVENTORY, ROUTE_SALES) if route != preferred
            ]
            for route in routes:
                try:
                    items, total = fetcher(route)
                    if not items:
                        errors.append(f"{route}: 返回 0 条")
                        continue
                    payload = {
                        "fetched_at": datetime.now().isoformat(timespec="seconds"),
                        "station_route": route,
                        "total": int(total or len(items)),
                        "items": items,
                    }
                    _write_cache(cache_path, payload)
                    _memory_result = payload
                    _memory_mtime_ns = cache_path.stat().st_mtime_ns
                    return {**payload, "cache_hit": False}
                except Exception as exc:  # noqa: BLE001
                    errors.append(f"{route}: {exc}")
            raise StationError("showOnline 共享抓取失败: " + "；".join(errors)[:1200])
