import json
import logging
import os
import sqlite3
import threading
import time
from typing import Optional

logger = logging.getLogger(__name__)

_lock = threading.Lock()
_fallback_lock = threading.RLock()
_memory_store = {}
_memory_ttl = {}

_redis_client = None
_redis_available = False
_redis_last_try = 0.0
_redis_last_ok = 0.0
_redis_error = ""
_redis_retry_interval = 30

_fallback_conn = None
_fallback_error = ""


def _fallback_enabled() -> bool:
    from . import config
    return bool(getattr(config, "STORAGE_FALLBACK_ENABLED", True))


def get_fallback_path() -> str:
    from . import config
    configured = str(getattr(config, "STORAGE_FALLBACK_PATH", "data/storage_fallback.db"))
    if not os.path.isabs(configured):
        project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        configured = os.path.join(project_root, configured)
    return os.path.abspath(configured)


def _get_fallback_conn():
    global _fallback_conn, _fallback_error
    if not _fallback_enabled():
        return None
    if _fallback_conn is not None:
        return _fallback_conn
    with _fallback_lock:
        if _fallback_conn is not None:
            return _fallback_conn
        try:
            path = get_fallback_path()
            os.makedirs(os.path.dirname(path), exist_ok=True)
            conn = sqlite3.connect(path, timeout=10, check_same_thread=False)
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA synchronous=NORMAL")
            conn.execute("PRAGMA busy_timeout=5000")
            conn.execute(
                "CREATE TABLE IF NOT EXISTS storage_kv ("
                "key TEXT PRIMARY KEY, value TEXT NOT NULL, expires_at REAL)"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_storage_kv_expires "
                "ON storage_kv(expires_at)"
            )
            conn.commit()
            _fallback_conn = conn
            _fallback_error = ""
        except Exception as exc:
            _fallback_error = str(exc)
            logger.error(f"Persistent storage fallback unavailable: {exc}")
            return None
    return _fallback_conn


def _fallback_cleanup_expired(conn):
    conn.execute(
        "DELETE FROM storage_kv WHERE expires_at IS NOT NULL AND expires_at <= ?",
        (time.time(),),
    )


def _fallback_set(key: str, value: str, ttl: int = 0) -> bool:
    conn = _get_fallback_conn()
    if conn is None:
        return False
    expires_at = time.time() + ttl if ttl > 0 else None
    try:
        with _fallback_lock:
            conn.execute(
                "INSERT INTO storage_kv(key, value, expires_at) VALUES(?, ?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value, "
                "expires_at=excluded.expires_at",
                (key, str(value), expires_at),
            )
            conn.commit()
        return True
    except Exception as exc:
        logger.error(f"Persistent storage fallback write failed: {exc}")
        return False


def _fallback_get(key: str) -> Optional[str]:
    conn = _get_fallback_conn()
    if conn is None:
        return None
    try:
        with _fallback_lock:
            _fallback_cleanup_expired(conn)
            row = conn.execute(
                "SELECT value FROM storage_kv "
                "WHERE key=? AND (expires_at IS NULL OR expires_at > ?)",
                (key, time.time()),
            ).fetchone()
            conn.commit()
        return str(row[0]) if row else None
    except Exception as exc:
        logger.error(f"Persistent storage fallback read failed: {exc}")
        return None


def _fallback_delete(key: str) -> bool:
    conn = _get_fallback_conn()
    if conn is None:
        return False
    try:
        with _fallback_lock:
            conn.execute("DELETE FROM storage_kv WHERE key=?", (key,))
            conn.commit()
        return True
    except Exception as exc:
        logger.error(f"Persistent storage fallback delete failed: {exc}")
        return False


def _fallback_scan(pattern: str) -> list:
    import fnmatch
    conn = _get_fallback_conn()
    if conn is None:
        with _lock:
            return [k for k in list(_memory_store.keys()) if fnmatch.fnmatchcase(str(k), pattern)]
    try:
        with _fallback_lock:
            _fallback_cleanup_expired(conn)
            rows = conn.execute(
                "SELECT key FROM storage_kv "
                "WHERE expires_at IS NULL OR expires_at > ?",
                (time.time(),),
            ).fetchall()
            conn.commit()
        return [str(row[0]) for row in rows if fnmatch.fnmatchcase(str(row[0]), pattern)]
    except Exception as exc:
        logger.error(f"Persistent storage fallback scan failed: {exc}")
        return []


def _fallback_append_to_list(key: str, value: str, max_items: int = 1000) -> bool:
    raw = _fallback_get(key)
    try:
        values = json.loads(raw) if raw else []
    except (TypeError, json.JSONDecodeError):
        values = []
    values.insert(0, value)
    return _fallback_set(key, json.dumps(values[:max_items], ensure_ascii=False))


def _fallback_get_list(key: str) -> list:
    raw = _fallback_get(key)
    if not raw:
        return []
    try:
        value = json.loads(raw)
        return value if isinstance(value, list) else []
    except (TypeError, json.JSONDecodeError):
        return []


def _set_memory(key: str, value: str, ttl: int = 0):
    with _lock:
        _memory_store[key] = value
        if ttl > 0:
            _memory_ttl[key] = time.time() + ttl
        else:
            _memory_ttl.pop(key, None)


def _get_memory(key: str) -> Optional[str]:
    with _lock:
        if key in _memory_ttl and time.time() > _memory_ttl[key]:
            _memory_store.pop(key, None)
            _memory_ttl.pop(key, None)
            return None
        return _memory_store.get(key)


def _delete_memory(key: str):
    with _lock:
        _memory_store.pop(key, None)
        _memory_ttl.pop(key, None)


def _mark_redis_down(exc=None):
    global _redis_client, _redis_available, _redis_last_try, _redis_error
    _redis_client = None
    _redis_available = False
    _redis_last_try = time.time()
    if exc is not None:
        message = str(exc)
        if message != _redis_error:
            logger.warning(f"Redis unavailable, using persistent fallback: {message}")
        _redis_error = message


def _try_init_redis(force_check: bool = False):
    global _redis_client, _redis_available, _redis_last_try
    global _redis_last_ok, _redis_error
    if _redis_available:
        if force_check:
            try:
                _redis_client.ping()
                _redis_last_ok = time.time()
            except Exception as exc:
                _mark_redis_down(exc)
                return False
        return True
    if time.time() - _redis_last_try < _redis_retry_interval:
        return False
    try:
        import redis
        from . import config
        kwargs = {
            "host": config.REDIS_HOST,
            "port": config.REDIS_PORT,
            "db": config.REDIS_DB,
            "socket_connect_timeout": 2,
            "socket_timeout": 2,
        }
        if config.REDIS_PASSWORD:
            kwargs["password"] = config.REDIS_PASSWORD
        client = redis.Redis(**kwargs)
        client.ping()
        _redis_client = client
        _redis_available = True
        _redis_last_ok = time.time()
        _redis_error = ""
        logger.info("Redis connected successfully")
    except Exception as exc:
        _mark_redis_down(exc)
    return _redis_available


def is_redis_available():
    return _try_init_redis(force_check=True)


def storage_status() -> dict:
    redis_ok = is_redis_available()
    fallback_ok = _get_fallback_conn() is not None
    return {
        "redis": {
            "available": redis_ok,
            "last_ok": _redis_last_ok,
            "last_check": time.time(),
            "error": _redis_error,
        },
        "fallback": {
            "enabled": _fallback_enabled(),
            "available": fallback_ok,
            "path": get_fallback_path() if _fallback_enabled() else "",
            "error": _fallback_error,
        },
        "backend": "redis" if redis_ok else ("sqlite_fallback" if fallback_ok else "memory"),
    }


def set_key(key: str, value: str, ttl: int = 0) -> bool:
    redis_ok = False
    if _try_init_redis():
        try:
            if ttl > 0:
                _redis_client.setex(key, ttl, value)
            else:
                _redis_client.set(key, value)
            redis_ok = True
        except Exception as exc:
            _mark_redis_down(exc)
    fallback_ok = _fallback_set(key, value, ttl)
    if not fallback_ok:
        _set_memory(key, value, ttl)
    return redis_ok or fallback_ok


def get_key(key: str) -> Optional[str]:
    value = _fallback_get(key)
    if value is not None:
        return value
    if _try_init_redis():
        try:
            value = _redis_client.get(key)
            if value is not None:
                return value.decode("utf-8")
        except Exception as exc:
            _mark_redis_down(exc)
    return _get_memory(key)


def delete_key(key: str) -> bool:
    ok = False
    if _try_init_redis():
        try:
            _redis_client.delete(key)
            ok = True
        except Exception as exc:
            _mark_redis_down(exc)
    fallback_ok = _fallback_delete(key)
    _delete_memory(key)
    return ok or fallback_ok


def set_json(key: str, value, ttl: int = 0) -> bool:
    return set_key(key, json.dumps(value, ensure_ascii=False), ttl)


def get_json(key: str):
    raw = get_key(key)
    if raw is None:
        return None
    try:
        return json.loads(raw)
    except (json.JSONDecodeError, TypeError):
        return None


def append_to_list(key: str, value: str, max_items: int = 1000) -> bool:
    if _try_init_redis():
        try:
            pipe = _redis_client.pipeline()
            pipe.lpush(key, value)
            pipe.ltrim(key, 0, max_items - 1)
            pipe.execute()
            _fallback_append_to_list(key, value, max_items)
            return True
        except Exception as exc:
            _mark_redis_down(exc)
    if _fallback_append_to_list(key, value, max_items):
        return True
    with _lock:
        try:
            values = json.loads(_memory_store.get(key, "[]"))
        except (TypeError, json.JSONDecodeError):
            values = []
        values.insert(0, value)
        _memory_store[key] = json.dumps(values[:max_items], ensure_ascii=False)
    return True


def set_list(key: str, values: list) -> bool:
    values = list(values or [])
    redis_ok = False
    if _try_init_redis():
        try:
            pipe = _redis_client.pipeline()
            pipe.delete(key)
            if values:
                pipe.rpush(key, *values)
            pipe.execute()
            redis_ok = True
        except Exception as exc:
            _mark_redis_down(exc)
    fallback_ok = _fallback_set(key, json.dumps(values, ensure_ascii=False))
    if not fallback_ok:
        _set_memory(key, json.dumps(values, ensure_ascii=False))
    return redis_ok or fallback_ok


def get_list(key: str, start: int = 0, end: int = -1) -> list:
    raw = _fallback_get(key)
    if raw is not None:
        try:
            fallback_values = json.loads(raw)
            if isinstance(fallback_values, list):
                if end == -1:
                    return fallback_values[start:]
                return fallback_values[start:end + 1]
        except (TypeError, json.JSONDecodeError):
            pass
    if _try_init_redis():
        try:
            items = _redis_client.lrange(key, start, end)
            values = [item.decode("utf-8") for item in items]
            if values:
                return values
        except Exception as exc:
            _mark_redis_down(exc)
    try:
        values = json.loads(_get_memory(key) or "[]")
    except (TypeError, json.JSONDecodeError):
        values = []
    if end == -1:
        return values[start:]
    return values[start:end + 1]


def scan_keys(pattern: str) -> list:
    keys = set()
    if _try_init_redis():
        try:
            for item in _redis_client.scan_iter(match=pattern, count=200):
                keys.add(item.decode("utf-8") if isinstance(item, bytes) else str(item))
        except Exception as exc:
            _mark_redis_down(exc)
    keys.update(_fallback_scan(pattern))
    import fnmatch
    with _lock:
        keys.update(k for k in list(_memory_store.keys()) if fnmatch.fnmatchcase(str(k), pattern))
    return list(keys)


def increment_counter(key: str, ttl: int = 0) -> int:
    if _try_init_redis():
        try:
            pipe = _redis_client.pipeline()
            pipe.incr(key)
            if ttl > 0:
                pipe.expire(key, ttl)
            results = pipe.execute()
            value = int(results[0])
            _fallback_set(key, str(value), ttl)
            return value
        except Exception as exc:
            _mark_redis_down(exc)
    value = get_counter(key) + 1
    if not _fallback_set(key, str(value), ttl):
        _set_memory(key, str(value), ttl)
    return value


def get_counter(key: str) -> int:
    raw = _fallback_get(key)
    if raw is not None:
        try:
            return int(raw)
        except (TypeError, ValueError):
            pass
    if _try_init_redis():
        try:
            value = int(_redis_client.get(key) or 0)
            if value:
                return value
        except Exception as exc:
            _mark_redis_down(exc)
    raw = _get_memory(key)
    try:
        return int(raw or 0)
    except (TypeError, ValueError):
        return 0


def reset_counter(key: str) -> bool:
    return delete_key(key)
