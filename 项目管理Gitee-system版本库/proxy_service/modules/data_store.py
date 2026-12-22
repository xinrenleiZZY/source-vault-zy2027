# -*- coding: utf-8 -*-
"""
数据仓库 — 获取的领星数据按账号入库

设计：
  - 每个领星账号一张数据表，表名 = {DATA_TABLE_PREFIX}_{账号后缀}（如 lx_data_90136117059997696）
  - 账号后缀取领星 company_id；缺失时用领星登录用户名规范化
  - 表结构通用（存储原始 JSON），适配任意领星 API 返回
  - 自动建表（幂等）；写入失败不影响主流程（记录日志，数据不丢于内存）
  - 支持 SQLite / PostgreSQL（通过 DATABASE_URL 配置）
"""
import json
import gzip
import hashlib
import logging
import os
import re
import tempfile
import threading
import time
import uuid
from collections import Counter
from datetime import datetime, timezone
from datetime import timedelta

import requests

from . import config

logger = logging.getLogger(__name__)

_engine = None
_lock = threading.Lock()
_tables_created = set()
_EXTERNAL_MARKER = "__lx_external_data__"


def _get_engine():
    """懒加载数据库引擎（sqlite 首次建库目录）"""
    global _engine
    if _engine is not None:
        return _engine
    try:
        from sqlalchemy import create_engine
    except ImportError:
        logger.warning("未安装 sqlalchemy，数据入库不可用")
        return None

    url = config.DATABASE_URL
    if url.startswith("sqlite://"):
        # 确保 data 目录存在
        db_path = url.replace("sqlite:///", "")
        if db_path and not db_path.startswith(":"):
            data_dir = os.path.dirname(db_path)
            if data_dir:
                os.makedirs(data_dir, exist_ok=True)
        kwargs = {"connect_args": {"check_same_thread": False}}
    else:
        kwargs = {"pool_pre_ping": True, "pool_recycle": 3600}
    _engine = create_engine(url, **kwargs)
    return _engine


def normalize_account_suffix(account: str) -> str:
    """规范化账号后缀（仅保留字母数字下划线，保证 SQL 安全）"""
    suffix = re.sub(r"[^0-9a-zA-Z_]", "_", str(account))
    return suffix or "default"


def get_account_suffix(user_id: str) -> str:
    """获取领星账号后缀：优先 company_id，其次领星登录用户名，最后 user_id"""
    from . import token_manager, browser_auth

    # 1) 领星身份 company_id（纯数字，最安全）
    user_data = token_manager.get_user_identity(user_id)
    company_id = (user_data or {}).get("company_id", "")
    if company_id:
        return normalize_account_suffix(company_id)

    # 2) 领星登录用户名
    cred = browser_auth.get_credentials(user_id)
    if cred and cred.get("username"):
        return normalize_account_suffix(cred["username"])

    # 3) 兜底代理用户
    return normalize_account_suffix(user_id)


def _table_name(suffix: str) -> str:
    return f"{config.DATA_TABLE_PREFIX}_{suffix}"


def _ensure_table(suffix: str):
    """按账号幂等建表"""
    table = _table_name(suffix)
    with _lock:
        if table in _tables_created:
            return table
        engine = _get_engine()
        if engine is None:
            return table
        from sqlalchemy import text
        quoted = f'"{table}"'
        ddl = f"""
        CREATE TABLE IF NOT EXISTS {quoted} (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            fetch_time  TEXT NOT NULL,
            api_url     TEXT NOT NULL,
            body        TEXT,
            total       INTEGER,
            data        TEXT,
            status      TEXT,
            extra       TEXT,
            data_file   TEXT,
            data_hash   TEXT,
            data_size   BIGINT,
            request_hash TEXT,
            last_seen_at TEXT,
            seen_count  BIGINT DEFAULT 1
        )
        """
        # PostgreSQL 用 BIGSERIAL；SQLite 用 INTEGER PRIMARY KEY AUTOINCREMENT
        if engine.dialect.name != "sqlite":
            ddl = ddl.replace("INTEGER PRIMARY KEY AUTOINCREMENT", "BIGSERIAL PRIMARY KEY")
        try:
            with engine.begin() as conn:
                conn.execute(text(ddl))
                existing_columns = set()
                if engine.dialect.name == "sqlite":
                    existing_columns = {
                        row[1]
                        for row in conn.execute(text(f"PRAGMA table_info({quoted})")).fetchall()
                    }
                else:
                    existing_columns = {
                        row[0]
                        for row in conn.execute(
                            text(
                                "SELECT column_name FROM information_schema.columns "
                                "WHERE table_schema=current_schema() AND table_name=:table"
                            ),
                            {"table": table},
                        ).fetchall()
                    }
            additions = {
                "data_file": "TEXT",
                "data_hash": "TEXT",
                "data_size": "BIGINT",
                "request_hash": "TEXT",
                "last_seen_at": "TEXT",
                "seen_count": "BIGINT DEFAULT 1",
            }
            for column, column_type in additions.items():
                if column in existing_columns:
                    continue
                try:
                    with engine.begin() as conn:
                        conn.execute(text(
                            f"ALTER TABLE {quoted} ADD COLUMN {column} {column_type}"
                        ))
                except Exception as add_error:
                    # 并发进程可能已补上同一列。
                    if "already exists" not in str(add_error).lower() and "duplicate column" not in str(add_error).lower():
                        raise
            with engine.begin() as conn:
                try:
                    conn.execute(text(
                        f'CREATE INDEX IF NOT EXISTS "{table}_fetch_time_idx" '
                        f'ON {quoted} (fetch_time)'
                    ))
                    conn.execute(text(
                        f'CREATE INDEX IF NOT EXISTS "{table}_api_url_idx" '
                        f'ON {quoted} (api_url)'
                    ))
                    conn.execute(text(
                        f'CREATE INDEX IF NOT EXISTS "{table}_request_hash_idx" '
                        f'ON {quoted} (request_hash, data_hash)'
                    ))
                except Exception as index_error:
                    logger.warning(f"创建数据表索引失败 {table}: {index_error}")
            _tables_created.add(table)
            logger.info(f"数据表已就绪: {table}")
        except Exception as e:
            logger.error(f"建表失败 {table}: {e}")
    return table


def _dedup_key(user_id: str, url: str, body: dict) -> str:
    """同账号+同URL+同Body 的落库去重 key（窗口内不重复写）"""
    raw = f"{get_account_suffix(user_id)}|{url}|{json.dumps(body or {}, sort_keys=True)}"
    return "lx:dedup:" + hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _external_root():
    root = str(getattr(config, "DATA_EXTERNAL_ROOT", "") or "").strip()
    return os.path.normpath(root) if root else ""


def _external_abs_path(relative_path: str) -> str:
    root = _external_root()
    if not root:
        raise RuntimeError("DATA_EXTERNAL_ROOT 未配置")
    relative = str(relative_path or "").replace("/", os.sep).lstrip("\\/")
    full = os.path.abspath(os.path.join(root, relative))
    root_abs = os.path.abspath(root)
    if os.path.commonpath([root_abs, full]) != root_abs:
        raise ValueError("非法的 NAS 数据路径")
    return full


def _external_relative_path(table: str, fetch_time: str, content_hash: str) -> str:
    day = str(fetch_time or "")[:10].replace("-", "/")
    if not re.match(r"^\d{4}/\d{2}/\d{2}$", day):
        day = datetime.now(timezone.utc).strftime("%Y/%m/%d")
    return f"{table}/{day}/{content_hash}.json.gz"


def _external_backend() -> str:
    return str(getattr(config, "DATA_EXTERNAL_BACKEND", "filesystem") or "filesystem").lower()


def _external_http_headers() -> dict:
    return {
        "X-NAS-Token": str(config.DATA_EXTERNAL_HTTP_TOKEN or ""),
    }


def _http_external_url(relative_path: str) -> str:
    base = str(config.DATA_EXTERNAL_HTTP_URL or "").rstrip("/")
    if not base:
        raise RuntimeError("DATA_EXTERNAL_HTTP_URL 未配置")
    return base + "/file?" + "path=" + requests.utils.quote(relative_path, safe="")


def _http_external_request(method: str, relative_path: str, **kwargs):
    last_error = None
    for attempt in range(3):
        try:
            response = requests.request(
                method,
                _http_external_url(relative_path),
                headers=_external_http_headers(),
                timeout=config.DATA_EXTERNAL_HTTP_TIMEOUT,
                **kwargs,
            )
            if response.status_code == 429 or response.status_code >= 500:
                raise requests.HTTPError(
                    f"NAS gateway HTTP {response.status_code}",
                    response=response,
                )
            if response.status_code >= 400 and not (
                method == "DELETE" and response.status_code == 404
            ):
                response.raise_for_status()
            return response
        except requests.RequestException as exc:
            last_error = exc
            if attempt < 2:
                time.sleep(1 + attempt)
    raise last_error


def _read_external_bytes(relative_path: str) -> bytes:
    if _external_backend() == "http":
        response = _http_external_request("GET", relative_path)
        return response.content
    with open(_external_abs_path(relative_path), "rb") as handle:
        return handle.read()


def _delete_external_bytes(relative_path: str):
    if _external_backend() == "http":
        response = _http_external_request("DELETE", relative_path)
        if response.status_code not in (200, 404):
            response.raise_for_status()
        return
    full_path = _external_abs_path(relative_path)
    if os.path.exists(full_path):
        os.unlink(full_path)


def _store_external_payload(table: str, fetch_time: str, data_bytes: bytes,
                           content_hash: str, verify: bool = False) -> str:
    relative = _external_relative_path(table, fetch_time, content_hash)
    compressed = gzip.compress(data_bytes, compresslevel=6, mtime=0)
    if _external_backend() == "http":
        _http_external_request("PUT", relative, data=compressed)
        if verify:
            last_error = None
            for attempt in range(3):
                try:
                    restored = gzip.decompress(_read_external_bytes(relative))
                    if hashlib.sha256(restored).hexdigest() != content_hash:
                        raise IOError("内容哈希不一致")
                    return relative
                except Exception as exc:
                    last_error = exc
                    if attempt < 2:
                        time.sleep(1 + attempt)
                        _http_external_request("PUT", relative, data=compressed)
            raise RuntimeError(
                f"NAS 网关大字段校验失败({relative}): {last_error}"
            ) from last_error
        return relative

    full_path = _external_abs_path(relative)
    os.makedirs(os.path.dirname(full_path), exist_ok=True)
    if os.path.exists(full_path):
        if not verify:
            return relative
        existing = gzip.decompress(_read_external_bytes(relative))
        if hashlib.sha256(existing).hexdigest() == content_hash:
            return relative

    temp_path = f"{full_path}.tmp-{uuid.uuid4().hex}"
    try:
        with open(temp_path, "wb") as handle:
            handle.write(compressed)
            handle.flush()
            try:
                os.fsync(handle.fileno())
            except OSError:
                pass
        os.replace(temp_path, full_path)
        if verify:
            restored = gzip.decompress(_read_external_bytes(relative))
            if hashlib.sha256(restored).hexdigest() != content_hash:
                raise IOError("NAS 大字段校验失败")
        return relative
    finally:
        try:
            if os.path.exists(temp_path):
                os.unlink(temp_path)
        except OSError:
            pass


def _sha256_file(path: str) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        while True:
            chunk = handle.read(1024 * 1024)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def _compress_file(source_path: str, destination_path: str):
    with open(source_path, "rb") as source, open(destination_path, "wb") as target:
        with gzip.GzipFile(
            filename="",
            mode="wb",
            compresslevel=6,
            fileobj=target,
            mtime=0,
        ) as compressed:
            while True:
                chunk = source.read(1024 * 1024)
                if not chunk:
                    break
                compressed.write(chunk)


def _http_external_put_file(relative_path: str, file_path: str):
    last_error = None
    file_size = os.path.getsize(file_path)
    headers = _external_http_headers()
    headers["Content-Length"] = str(file_size)
    for attempt in range(3):
        try:
            with open(file_path, "rb") as handle:
                response = requests.put(
                    _http_external_url(relative_path),
                    headers=headers,
                    data=handle,
                    timeout=config.DATA_EXTERNAL_HTTP_TIMEOUT,
                )
            if response.status_code == 429 or response.status_code >= 500:
                raise requests.HTTPError(
                    f"NAS gateway HTTP {response.status_code}",
                    response=response,
                )
            response.raise_for_status()
            return response
        except requests.RequestException as exc:
            last_error = exc
            if attempt < 2:
                time.sleep(1 + attempt)
    raise last_error


def _verify_external_file(relative_path: str, expected_hash: str):
    digest = hashlib.sha256()
    if _external_backend() == "http":
        response = _http_external_request("GET", relative_path, stream=True)
        try:
            with gzip.GzipFile(fileobj=response.raw, mode="rb") as handle:
                while True:
                    chunk = handle.read(1024 * 1024)
                    if not chunk:
                        break
                    digest.update(chunk)
        finally:
            response.close()
    else:
        with open(_external_abs_path(relative_path), "rb") as raw:
            with gzip.GzipFile(fileobj=raw, mode="rb") as handle:
                while True:
                    chunk = handle.read(1024 * 1024)
                    if not chunk:
                        break
                    digest.update(chunk)
    actual = digest.hexdigest()
    if actual != expected_hash:
        raise IOError("NAS 大字段内容哈希不一致")


def _store_external_file(table: str, fetch_time: str, source_path: str,
                         content_hash: str, verify: bool = True) -> str:
    """Stream-compress a JSON file to NAS without loading it all into memory."""
    relative = _external_relative_path(table, fetch_time, content_hash)
    fd, compressed_path = tempfile.mkstemp(prefix="lx_external_", suffix=".json.gz")
    os.close(fd)
    target_temp = ""
    try:
        _compress_file(source_path, compressed_path)
        if _external_backend() == "http":
            last_error = None
            for attempt in range(3):
                try:
                    _http_external_put_file(relative, compressed_path)
                    if verify:
                        _verify_external_file(relative, content_hash)
                    return relative
                except Exception as exc:
                    last_error = exc
                    if attempt < 2:
                        time.sleep(1 + attempt)
            raise RuntimeError(f"NAS 文件写入或校验失败: {last_error}") from last_error

        full_path = _external_abs_path(relative)
        os.makedirs(os.path.dirname(full_path), exist_ok=True)
        if os.path.isfile(full_path):
            try:
                _verify_external_file(relative, content_hash)
                return relative
            except Exception:
                pass
        target_temp = f"{full_path}.tmp-{uuid.uuid4().hex}"
        with open(compressed_path, "rb") as source, open(target_temp, "wb") as target:
            while True:
                chunk = source.read(1024 * 1024)
                if not chunk:
                    break
                target.write(chunk)
            target.flush()
            try:
                os.fsync(target.fileno())
            except OSError:
                pass
        os.replace(target_temp, full_path)
        target_temp = ""
        if verify:
            _verify_external_file(relative, content_hash)
        return relative
    finally:
        for path in (compressed_path, target_temp):
            if path:
                try:
                    os.unlink(path)
                except OSError:
                    pass


def _marker_for(relative_path: str, content_hash: str, size: int) -> str:
    return json.dumps({
        _EXTERNAL_MARKER: True,
        "file": relative_path,
        "sha256": content_hash,
        "bytes": size,
    }, ensure_ascii=False, separators=(",", ":"))


def _load_external_payload(relative_path: str, expected_hash: str = "") -> str:
    raw = gzip.decompress(_read_external_bytes(relative_path))
    digest = hashlib.sha256(raw).hexdigest()
    if expected_hash and digest != expected_hash:
        raise ValueError(f"NAS 大字段校验失败: {relative_path}")
    return raw.decode("utf-8")


def _resolve_data_text(data_value, data_file="", data_hash=""):
    if data_file:
        return _load_external_payload(str(data_file), str(data_hash or ""))
    if isinstance(data_value, str) and data_value.startswith('{"' + _EXTERNAL_MARKER):
        try:
            marker = json.loads(data_value)
            relative = marker.get("file", "")
            if relative:
                return _load_external_payload(
                    relative,
                    str(marker.get("sha256") or ""),
                )
        except (ValueError, json.JSONDecodeError):
            return data_value
    return data_value


def save_data(user_id: str, url: str, body: dict, data, total: int = None,
              status: str = "success", extra: dict = None,
              data_source_path: str = None, data_size: int = None) -> bool:
    """把一次代理调用的数据写入该领星账号的数据表。

    Returns:
        True=已写入，False=跳过（去重窗口内）或失败
    """
    if not config.DATA_STORE_ENABLED:
        return False
    try:
        from . import storage
        dk = _dedup_key(user_id, url, body)
        # 修正常见的“只 set 不判断”错误：窗口内已有 key 时真正跳过写入。
        if config.DATA_STORE_INTERVAL > 0 and storage.get_key(dk):
            return False

        suffix = get_account_suffix(user_id)
        table = _ensure_table(suffix)
        engine = _get_engine()
        if engine is None:
            return False

        from sqlalchemy import text
        quoted = f'"{table}"'
        body_str = json.dumps(body, ensure_ascii=False) if body is not None else None
        extra_str = json.dumps(extra, ensure_ascii=False) if extra else None
        now_iso = datetime.now(timezone.utc).isoformat()
        request_hash = hashlib.sha256((body_str or "").encode("utf-8")).hexdigest()
        data_str = None
        data_bytes = b""
        effective_size = None
        content_hash = ""

        if data_source_path:
            source_path = os.fspath(data_source_path)
            if not os.path.isfile(source_path):
                raise FileNotFoundError(f"数据临时文件不存在: {source_path}")
            actual_size = os.path.getsize(source_path)
            if data_size is not None and int(data_size) != actual_size:
                raise IOError(
                    f"数据临时文件大小变化: expected={data_size}, actual={actual_size}"
                )
            effective_size = actual_size
            content_hash = _sha256_file(source_path)
            if actual_size < config.DATA_EXTERNAL_THRESHOLD_BYTES:
                with open(source_path, "r", encoding="utf-8") as handle:
                    data_str = handle.read()
            data_db = data_str
        else:
            data_str = json.dumps(data, ensure_ascii=False) if data is not None else None
            data_bytes = (data_str or "").encode("utf-8")
            effective_size = len(data_bytes) if data is not None else None
            content_hash = hashlib.sha256(data_bytes).hexdigest() if data is not None else ""
            data_db = data_str

        if config.DATA_CONTENT_DEDUP_ENABLED and content_hash:
            cutoff = (
                datetime.now(timezone.utc)
                - timedelta(days=max(1, config.DATA_RETENTION_DAYS))
            ).isoformat()
            with engine.begin() as conn:
                duplicate = conn.execute(
                    text(
                        f"SELECT id FROM {quoted} "
                        "WHERE api_url=:u AND request_hash=:rh AND data_hash=:dh "
                        "AND COALESCE(last_seen_at, fetch_time) >= :cutoff "
                        "ORDER BY id DESC LIMIT 1"
                    ),
                    {"u": url, "rh": request_hash, "dh": content_hash, "cutoff": cutoff},
                ).scalar()
                if duplicate:
                    conn.execute(
                        text(
                            f"UPDATE {quoted} SET last_seen_at=:t, "
                            "seen_count=COALESCE(seen_count, 1)+1 WHERE id=:id"
                        ),
                        {"t": now_iso, "id": duplicate},
                    )
                    if config.DATA_STORE_INTERVAL > 0:
                        storage.set_key(dk, "1", ttl=config.DATA_STORE_INTERVAL)
                    return False

        data_file = None
        if (
            (data is not None or data_source_path)
            and config.DATA_EXTERNAL_ENABLED
            and effective_size is not None
            and effective_size >= config.DATA_EXTERNAL_THRESHOLD_BYTES
        ):
            try:
                if data_source_path:
                    data_file = _store_external_file(
                        table,
                        now_iso,
                        os.fspath(data_source_path),
                        content_hash,
                        verify=True,
                    )
                else:
                    data_file = _store_external_payload(
                        table,
                        now_iso,
                        data_bytes,
                        content_hash,
                        verify=True,
                    )
                data_db = _marker_for(data_file, content_hash, effective_size)
            except Exception as external_error:
                # 大字段不能退回数据库，否则会继续产生 TOAST 膨胀。
                logger.error(
                    f"NAS 大字段写入失败，本次不入库(user={user_id}, url={url[:80]}): "
                    f"{external_error}"
                )
                return False
        elif data_source_path and data_db is None:
            # 仅用于显式关闭外置时的兼容路径；正常配置不会走到这里。
            with open(data_source_path, "r", encoding="utf-8") as handle:
                data_db = handle.read()

        stmt = text(
            f"INSERT INTO {quoted} "
            "(fetch_time, api_url, body, total, data, status, extra, "
            "data_file, data_hash, data_size, request_hash, last_seen_at, seen_count) "
            "VALUES (:t, :u, :b, :total, :d, :s, :e, :df, :dh, :ds, :rh, :seen, 1)"
        )
        with engine.begin() as conn:
            conn.execute(stmt, {
                "t": now_iso,
                "u": url,
                "b": body_str,
                "total": total,
                "d": data_db,
                "s": status,
                "e": extra_str,
                "df": data_file,
                "dh": content_hash or None,
                "ds": effective_size,
                "rh": request_hash,
                "seen": now_iso,
            })
        if config.DATA_STORE_INTERVAL > 0:
            storage.set_key(dk, "1", ttl=config.DATA_STORE_INTERVAL)
        logger.info(f"[入库] {table} url={url[:60]} total={total} status={status}")
        return True
    except Exception as e:
        logger.warning(f"数据入库失败(user={user_id}, url={url}): {e}")
        return False


def query_data(account: str, limit: int = 100, offset: int = 0) -> list:
    """按账号后缀查询入库数据（管理/审计用）"""
    suffix = normalize_account_suffix(account)
    table = _table_name(suffix)
    engine = _get_engine()
    if engine is None:
        return []
    from sqlalchemy import text
    quoted = f'"{table}"'
    try:
        with engine.connect() as conn:
            rows = conn.execute(
                text(f"SELECT id, fetch_time, api_url, total, status, data, data_file, data_hash FROM {quoted} "
                     f"ORDER BY id DESC LIMIT :l OFFSET :o"),
                {"l": limit, "o": offset},
            ).mappings().all()
        result = []
        for row in rows:
            item = dict(row)
            try:
                item["data"] = _resolve_data_text(
                    item.get("data"),
                    item.get("data_file"),
                    item.get("data_hash"),
                )
            except Exception as exc:
                logger.warning(f"读取 NAS 大字段失败({table}, id={item.get('id')}): {exc}")
                item["data"] = None
                item["data_error"] = str(exc)
            result.append(item)
        return result
    except Exception as e:
        logger.warning(f"查询数据失败({table}): {e}")
        return []


def _date_bound(value: str, end_exclusive: bool = False) -> str:
    """Convert YYYY-MM-DD or ISO timestamp into a UTC ISO string."""
    value = (value or "").strip()
    if not value:
        return ""
    try:
        if len(value) == 10:
            dt = datetime.fromisoformat(value).replace(tzinfo=timezone.utc)
            if end_exclusive:
                dt += timedelta(days=1)
        else:
            dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            dt = dt.astimezone(timezone.utc)
        return dt.isoformat()
    except ValueError:
        return ""


def _where_clause(quoted: str, filters: dict = None) -> tuple:
    filters = filters or {}
    parts = []
    params = {}
    status = str(filters.get("status") or "").strip()
    if status and status != "all":
        parts.append("status = :status")
        params["status"] = status
    url = str(filters.get("url") or "").strip()
    if url:
        parts.append("LOWER(COALESCE(api_url, '')) LIKE :url")
        params["url"] = f"%{url.lower()}%"
    keyword = str(filters.get("keyword") or "").strip()
    if keyword:
        parts.append(
            "(LOWER(COALESCE(api_url, '')) LIKE :keyword "
            "OR LOWER(COALESCE(body, '')) LIKE :keyword "
            "OR LOWER(COALESCE(data, '')) LIKE :keyword)"
        )
        params["keyword"] = f"%{keyword.lower()}%"
    start = _date_bound(str(filters.get("start") or ""))
    if start:
        parts.append("fetch_time >= :start")
        params["start"] = start
    end = _date_bound(str(filters.get("end") or ""), end_exclusive=True)
    if end:
        parts.append("fetch_time < :end")
        params["end"] = end
    return (" WHERE " + " AND ".join(parts) if parts else ""), params


def _parse_json(value, default=None):
    if value is None or value == "":
        return default
    try:
        return json.loads(value)
    except (TypeError, json.JSONDecodeError):
        return default


def _record_preview(row: dict) -> dict:
    try:
        resolved_data = _resolve_data_text(
            row.get("data"),
            row.get("data_file"),
            row.get("data_hash"),
        )
        data = _parse_json(resolved_data, None)
    except Exception as exc:
        data = None
        data_error = str(exc)
    else:
        data_error = ""
    body = _parse_json(row.get("body"), None)
    extra = _parse_json(row.get("extra"), None)
    if isinstance(data, list):
        item_count = len(data)
        preview_data = data[:2]
    elif isinstance(data, dict):
        item_count = 1
        preview_data = data
    else:
        item_count = 0 if data is None else 1
        preview_data = data
    return {
        "id": row.get("id"),
        "fetch_time": row.get("fetch_time"),
        "api_url": row.get("api_url"),
        "total": row.get("total"),
        "status": row.get("status"),
        "item_count": item_count,
        "body": body,
        "extra": extra,
        "data_preview": preview_data,
        "data_truncated": isinstance(data, list) and len(data) > 2,
        "data_file": row.get("data_file") or "",
        "data_error": data_error,
    }


def query_data_page(account: str, page: int = 1, page_size: int = 20,
                    filters: dict = None) -> dict:
    suffix = normalize_account_suffix(account)
    table = _table_name(suffix)
    engine = _get_engine()
    if engine is None:
        return {"rows": [], "total": 0, "page": 1, "page_size": page_size, "pages": 1}
    page = max(1, int(page or 1))
    page_size = max(1, min(int(page_size or 20), 200))
    from sqlalchemy import text
    quoted = f'"{table}"'
    where, params = _where_clause(quoted, filters)
    try:
        with engine.connect() as conn:
            total = conn.execute(
                text(f"SELECT COUNT(*) FROM {quoted}{where}"), params
            ).scalar() or 0
            pages = max(1, (int(total) + page_size - 1) // page_size)
            page = min(page, pages)
            offset = (page - 1) * page_size
            query_params = dict(params)
            query_params.update({"limit": page_size, "offset": offset})
            rows = conn.execute(
                text(
                    f"SELECT id, fetch_time, api_url, body, total, data, status, extra, "
                    f"data_file, data_hash, data_size, last_seen_at, seen_count "
                    f"FROM {quoted}{where} ORDER BY id DESC LIMIT :limit OFFSET :offset"
                ),
                query_params,
            ).mappings().all()
        return {
            "rows": [_record_preview(dict(r)) for r in rows],
            "total": int(total),
            "page": page,
            "page_size": page_size,
            "pages": pages,
        }
    except Exception as e:
        logger.warning(f"分页查询失败({table}): {e}")
        return {"rows": [], "total": 0, "page": 1, "page_size": page_size, "pages": 1,
                "error": str(e)}


def get_record(account: str, record_id: int) -> dict:
    suffix = normalize_account_suffix(account)
    table = _table_name(suffix)
    engine = _get_engine()
    if engine is None:
        return {}
    from sqlalchemy import text
    quoted = f'"{table}"'
    try:
        with engine.connect() as conn:
            row = conn.execute(
                text(
                    f"SELECT id, fetch_time, api_url, body, total, data, status, extra, "
                    f"data_file, data_hash, data_size, last_seen_at, seen_count "
                    f"FROM {quoted} WHERE id = :id"
                ),
                {"id": int(record_id)},
            ).mappings().first()
        if not row:
            return {}
        result = dict(row)
        result["body"] = _parse_json(result.get("body"), result.get("body"))
        resolved_data = _resolve_data_text(
            result.get("data"),
            result.get("data_file"),
            result.get("data_hash"),
        )
        result["data"] = _parse_json(resolved_data, resolved_data)
        result["extra"] = _parse_json(result.get("extra"), result.get("extra"))
        return result
    except Exception as e:
        logger.warning(f"读取数据详情失败({table}, id={record_id}): {e}")
        return {}


def get_dataset_stats(account: str, filters: dict = None) -> dict:
    suffix = normalize_account_suffix(account)
    table = _table_name(suffix)
    engine = _get_engine()
    if engine is None:
        return {}
    from sqlalchemy import text
    quoted = f'"{table}"'
    where, params = _where_clause(quoted, filters)
    try:
        with engine.connect() as conn:
            summary = conn.execute(
                text(
                    f"SELECT COUNT(*) AS records, MAX(fetch_time) AS latest, "
                    f"COUNT(DISTINCT api_url) AS interfaces FROM {quoted}{where}"
                ),
                params,
            ).mappings().first() or {}
            interfaces = conn.execute(
                text(
                    f"SELECT api_url, COUNT(*) AS records, MAX(fetch_time) AS latest "
                    f"FROM {quoted}{where} GROUP BY api_url "
                    f"ORDER BY records DESC LIMIT 12"
                ),
                params,
            ).mappings().all()
            daily = conn.execute(
                text(
                    f"SELECT SUBSTR(fetch_time, 1, 10) AS day, COUNT(*) AS records "
                    f"FROM {quoted}{where} GROUP BY SUBSTR(fetch_time, 1, 10) "
                    f"ORDER BY day DESC LIMIT 14"
                ),
                params,
            ).mappings().all()
        daily_rows = [dict(x) for x in reversed(daily)]
        return {
            "records": int(summary.get("records") or 0),
            "latest": summary.get("latest") or "",
            "interfaces": int(summary.get("interfaces") or 0),
            "interface_breakdown": [dict(x) for x in interfaces],
            "daily": daily_rows,
        }
    except Exception as e:
        logger.warning(f"数据统计失败({table}): {e}")
        return {"records": 0, "latest": "", "interfaces": 0,
                "interface_breakdown": [], "daily": [], "error": str(e)}


def analyze_fields(account: str, sample_archives: int = 500,
                   filters: dict = None) -> dict:
    suffix = normalize_account_suffix(account)
    table = _table_name(suffix)
    engine = _get_engine()
    if engine is None:
        return {"fields": [], "sample_archives": 0, "sample_records": 0}
    sample_archives = max(10, min(int(sample_archives or 500), 2000))
    from sqlalchemy import text
    quoted = f'"{table}"'
    where, params = _where_clause(quoted, filters)
    try:
        with engine.connect() as conn:
            rows = conn.execute(
                text(
                    f"SELECT data, data_file, data_hash "
                    f"FROM {quoted}{where} ORDER BY id DESC LIMIT :limit"
                ),
                {**params, "limit": sample_archives},
            ).mappings().all()
        records = []
        for raw in rows:
            try:
                resolved = _resolve_data_text(
                    raw.get("data"),
                    raw.get("data_file"),
                    raw.get("data_hash"),
                )
                value = _parse_json(resolved, None)
            except Exception as exc:
                logger.warning(f"字段分析读取 NAS 大字段失败: {exc}")
                continue
            if isinstance(value, list):
                records.extend(x for x in value if isinstance(x, dict))
            elif isinstance(value, dict):
                records.append(value)
            if len(records) >= 5000:
                break
        records = records[:5000]
        if not records:
            return {"fields": [], "sample_archives": len(rows), "sample_records": 0}
        field_counts = Counter()
        type_counts = {}
        examples = {}
        for record in records:
            for key, value in record.items():
                field_counts[key] += 1
                kind = (
                    "null" if value is None else
                    "array" if isinstance(value, list) else
                    "object" if isinstance(value, dict) else
                    "boolean" if isinstance(value, bool) else
                    "number" if isinstance(value, (int, float)) else
                    "string"
                )
                type_counts.setdefault(key, Counter())[kind] += 1
                if key not in examples and value not in (None, "", [], {}):
                    if isinstance(value, (dict, list)):
                        examples[key] = json.dumps(value, ensure_ascii=False)[:120]
                    else:
                        examples[key] = str(value)[:120]
        fields = []
        for key, count in field_counts.most_common(200):
            fields.append({
                "field": key,
                "coverage": round(count * 100.0 / len(records), 1),
                "count": count,
                "types": dict(type_counts.get(key, {})),
                "example": examples.get(key, ""),
            })
        return {
            "fields": fields,
            "sample_archives": len(rows),
            "sample_records": len(records),
        }
    except Exception as e:
        logger.warning(f"字段分析失败({table}): {e}")
        return {"fields": [], "sample_archives": 0, "sample_records": 0, "error": str(e)}


def export_records(account: str, filters: dict = None, limit: int = 10000) -> list:
    suffix = normalize_account_suffix(account)
    table = _table_name(suffix)
    engine = _get_engine()
    if engine is None:
        return []
    limit = max(1, min(int(limit or 10000), 10000))
    from sqlalchemy import text
    quoted = f'"{table}"'
    where, params = _where_clause(quoted, filters)
    try:
        with engine.connect() as conn:
            rows = conn.execute(
                text(
                    f"SELECT id, fetch_time, api_url, body, total, data, status, extra, "
                    f"data_file, data_hash, data_size, last_seen_at, seen_count "
                    f"FROM {quoted}{where} ORDER BY id DESC LIMIT :limit"
                ),
                {**params, "limit": limit},
            ).mappings().all()
        result = []
        for row in rows:
            item = dict(row)
            item["body"] = _parse_json(item.get("body"), item.get("body"))
            resolved_data = _resolve_data_text(
                item.get("data"),
                item.get("data_file"),
                item.get("data_hash"),
            )
            item["data"] = _parse_json(resolved_data, resolved_data)
            item["extra"] = _parse_json(item.get("extra"), item.get("extra"))
            result.append(item)
        return result
    except Exception as e:
        logger.warning(f"导出数据失败({table}): {e}")
        return []


def list_datasets() -> list:
    datasets = []
    for table in list_tables():
        account = table[len(config.DATA_TABLE_PREFIX) + 1:]
        stats = get_dataset_stats(account)
        datasets.append({
            "table": table,
            "account": account,
            "records": stats.get("records", 0),
            "interfaces": stats.get("interfaces", 0),
            "latest": stats.get("latest", ""),
        })
    return datasets


def list_tables() -> list:
    """列出已创建的数据表"""
    engine = _get_engine()
    if engine is None:
        return []
    from sqlalchemy import inspect
    try:
        insp = inspect(engine)
        return [t for t in insp.get_table_names() if t.startswith(config.DATA_TABLE_PREFIX)]
    except Exception as e:
        logger.warning(f"列出数据表失败: {e}")
        return []


def migrate_schema_all() -> dict:
    """Add external-file and content-dedup columns to all existing data tables."""
    tables = list_tables()
    for table in tables:
        prefix = config.DATA_TABLE_PREFIX + "_"
        suffix = table[len(prefix):] if table.startswith(prefix) else table
        _ensure_table(suffix)
    return {"tables": len(tables)}


def _delete_external_if_unused(engine, table: str, relative_path: str):
    if not relative_path:
        return False
    from sqlalchemy import text
    quoted = f'"{table}"'
    try:
        with engine.connect() as conn:
            used = conn.execute(
                text(f"SELECT 1 FROM {quoted} WHERE data_file=:f LIMIT 1"),
                {"f": relative_path},
            ).first()
        if used:
            return False
        _delete_external_bytes(relative_path)
        return True
    except Exception as exc:
        logger.warning(f"清理 NAS 大字段失败({table}, {relative_path}): {exc}")
    return False


def purge_expired_records(days: int = None, batch_size: int = None,
                          delete_files: bool = True) -> dict:
    """Delete records older than the retention window in bounded batches."""
    days = max(1, int(days or config.DATA_RETENTION_DAYS))
    batch_size = max(1, int(batch_size or config.DATA_MAINTENANCE_BATCH_SIZE))
    engine = _get_engine()
    if engine is None:
        return {"deleted": 0, "files_deleted": 0, "tables": {}}
    from sqlalchemy import text

    cutoff = (
        datetime.now(timezone.utc) - timedelta(days=days)
    ).isoformat()
    total_deleted = 0
    total_files = 0
    details = {}
    for table in list_tables():
        prefix = config.DATA_TABLE_PREFIX + "_"
        suffix = table[len(prefix):] if table.startswith(prefix) else table
        _ensure_table(suffix)
        quoted = f'"{table}"'
        table_deleted = 0
        table_files = 0
        while True:
            with engine.begin() as conn:
                rows = conn.execute(
                    text(
                        f"SELECT id, data_file FROM {quoted} "
                        "WHERE COALESCE(last_seen_at, fetch_time) < :cutoff "
                        "ORDER BY id LIMIT :limit"
                    ),
                    {"cutoff": cutoff, "limit": batch_size},
                ).mappings().all()
                if not rows:
                    break
                ids = [int(row["id"]) for row in rows]
                placeholders = ",".join(f":id{i}" for i in range(len(ids)))
                params = {f"id{i}": value for i, value in enumerate(ids)}
                conn.execute(
                    text(f"DELETE FROM {quoted} WHERE id IN ({placeholders})"),
                    params,
                )
                table_deleted += len(ids)
                files = {
                    str(row.get("data_file"))
                    for row in rows
                    if row.get("data_file")
                }
            if delete_files:
                for relative_path in files:
                    if _delete_external_if_unused(engine, table, relative_path):
                        table_files += 1
            total_deleted += len(ids)
            logger.info(
                f"[数据清理] {table}: 已删除 {table_deleted} 条，"
                f"NAS 文件 {table_files} 个"
            )
        details[table] = {
            "deleted": table_deleted,
            "files_deleted": table_files,
        }
        total_files += table_files
    return {
        "deleted": total_deleted,
        "files_deleted": total_files,
        "tables": details,
        "cutoff": cutoff,
    }


def vacuum_full_analyze() -> dict:
    """Reclaim dead TOAST/heap pages after retention cleanup and NAS migration."""
    engine = _get_engine()
    if engine is None:
        return {"supported": False, "reason": "database_unavailable"}
    if engine.dialect.name == "sqlite":
        return {"supported": False, "reason": "sqlite"}

    from sqlalchemy import text

    tables = list_tables()
    details = {}
    raw_engine = engine.execution_options(isolation_level="AUTOCOMMIT")
    for table in tables:
        quoted = f'"{table}"'
        logger.info(f"[空间回收] {table}: VACUUM FULL + ANALYZE")
        with raw_engine.connect() as conn:
            conn.execute(text(f"VACUUM (FULL, ANALYZE) {quoted}"))
        with engine.connect() as conn:
            size = conn.execute(
                text("SELECT pg_size_pretty(pg_total_relation_size(:table))"),
                {"table": table},
            ).scalar()
        details[table] = {"total_size": size}
    with engine.connect() as conn:
        db_size = conn.execute(
            text("SELECT pg_size_pretty(pg_database_size(current_database()))")
        ).scalar()
    return {
        "supported": True,
        "tables": details,
        "database_size": db_size,
    }


def migrate_recent_large_fields(days: int = None, threshold_bytes: int = None,
                                batch_size: int = 200, tables: list = None,
                                shard_count: int = 1, shard_index: int = 0) -> dict:
    """Move recent oversized data values to NAS and verify before updating DB."""
    days = max(1, int(days or config.DATA_RETENTION_DAYS))
    threshold_bytes = max(
        1,
        int(threshold_bytes or config.DATA_EXTERNAL_THRESHOLD_BYTES),
    )
    batch_size = max(1, int(batch_size or 100))
    shard_count = max(1, int(shard_count or 1))
    shard_index = int(shard_index or 0)
    if shard_index < 0 or shard_index >= shard_count:
        raise ValueError("shard_index 必须位于 0 <= shard_index < shard_count")
    engine = _get_engine()
    if engine is None:
        raise RuntimeError("数据库引擎不可用")
    from sqlalchemy import text

    cutoff = (
        datetime.now(timezone.utc) - timedelta(days=days)
    ).isoformat()
    selected_tables = list(tables or list_tables())
    result = {
        "migrated": 0,
        "bytes": 0,
        "skipped_small": 0,
        "tables": {},
        "cutoff": cutoff,
        "shard_count": shard_count,
        "shard_index": shard_index,
    }
    for table in selected_tables:
        prefix = config.DATA_TABLE_PREFIX + "_"
        suffix = table[len(prefix):] if table.startswith(prefix) else table
        _ensure_table(suffix)
        quoted = f'"{table}"'
        length_expr = (
            "octet_length(data)"
            if engine.dialect.name != "sqlite"
            else "length(CAST(data AS BLOB))"
        )
        table_migrated = 0
        table_bytes = 0
        while True:
            with engine.connect() as conn:
                rows = conn.execute(
                    text(
                        f"SELECT id, fetch_time, {length_expr} AS data_size FROM {quoted} "
                        "WHERE data_file IS NULL AND data IS NOT NULL "
                        f"AND {length_expr} >= :threshold "
                        "AND COALESCE(last_seen_at, fetch_time) >= :cutoff "
                        "AND id % :shard_count = :shard_index "
                        "ORDER BY id LIMIT :limit"
                    ),
                    {
                        "threshold": threshold_bytes,
                        "cutoff": cutoff,
                        "limit": batch_size,
                        "shard_count": shard_count,
                        "shard_index": shard_index,
                    },
                ).mappings().all()
            if not rows:
                break
            for row in rows:
                # 大字段可能单条达到几十 MB。这里先只取 ID，再逐条读取 data，
                # 避免多进程各自 fetchall 一整批大对象导致 PostgreSQL/Python OOM。
                with engine.connect() as conn:
                    payload_row = conn.execute(
                        text(
                            f"SELECT data FROM {quoted} "
                            "WHERE id=:id AND data_file IS NULL"
                        ),
                        {"id": int(row["id"])},
                    ).mappings().first()
                data_text = payload_row.get("data") if payload_row else None
                if data_text is None:
                    continue
                data_bytes = str(data_text).encode("utf-8")
                if len(data_bytes) < threshold_bytes:
                    result["skipped_small"] += 1
                    continue
                content_hash = hashlib.sha256(data_bytes).hexdigest()
                relative_path = _store_external_payload(
                    table,
                    str(row.get("fetch_time") or ""),
                    data_bytes,
                    content_hash,
                    verify=True,
                )
                marker = _marker_for(relative_path, content_hash, len(data_bytes))
                with engine.begin() as conn:
                    updated = conn.execute(
                        text(
                            f"UPDATE {quoted} SET data=:marker, data_file=:file, "
                            "data_hash=:hash, data_size=:size "
                            "WHERE id=:id AND data_file IS NULL"
                        ),
                        {
                            "marker": marker,
                            "file": relative_path,
                            "hash": content_hash,
                            "size": len(data_bytes),
                            "id": int(row["id"]),
                        },
                    ).rowcount
                if updated:
                    table_migrated += 1
                    table_bytes += len(data_bytes)
                    result["migrated"] += 1
                    result["bytes"] += len(data_bytes)
                    if table_migrated == 1 or table_migrated % 50 == 0:
                        logger.info(
                            f"[NAS迁移] {table} 已迁移 {table_migrated} 条，"
                            f"原始大小 {table_bytes / 1024 / 1024:.1f} MB"
                        )
        result["tables"][table] = {
            "migrated": table_migrated,
            "bytes": table_bytes,
        }
    return result
