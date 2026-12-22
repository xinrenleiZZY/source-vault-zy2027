"""PostgreSQL-backed object storage for JXSpace runtime data.

The production services use this module through ``JXSPACE_STORAGE_DATABASE_URL``.
When the variable is absent, :func:`path` returns a normal ``Path`` so unit
tests and first-time local development keep their existing filesystem
behaviour.

Objects are isolated by namespace:

* ``monitor``: monitor logs, product cache, heartbeat and stop controls
* ``kfw``: development-team schedules, roster cache, logs and evidence
* ``framework``: system tasks, settings and dated JSON backups
* ``product``: product daily snapshots and analysis results
"""

from __future__ import annotations

import fnmatch
import io
import os
import threading
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path, PurePosixPath
from typing import Any, Iterator

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS storage_objects (
    namespace TEXT NOT NULL,
    path TEXT NOT NULL,
    content BYTEA NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (namespace, path)
)
"""

_local = threading.local()


def database_url() -> str:
    """Return the configured storage database URL."""
    return (
        os.getenv("JXSPACE_STORAGE_DATABASE_URL", "").strip()
        or os.getenv("STORAGE_DATABASE_URL", "").strip()
    )


def database_enabled() -> bool:
    """Whether PostgreSQL object storage is enabled."""
    return bool(database_url())


def _connect():
    """Return a thread-local PostgreSQL connection and ensure the schema."""
    url = database_url()
    if not url:
        raise RuntimeError(
            "未配置 JXSPACE_STORAGE_DATABASE_URL，PostgreSQL 对象存储未启用"
        )
    connection = getattr(_local, "connection", None)
    if connection is not None and connection.closed == 0:
        return connection
    try:
        import psycopg2
    except ImportError as exc:  # pragma: no cover - production image has it
        raise RuntimeError(
            "PostgreSQL 对象存储需要 psycopg2-binary"
        ) from exc
    connection = psycopg2.connect(url, connect_timeout=5)
    with connection.cursor() as cursor:
        cursor.execute(SCHEMA_SQL)
    connection.commit()
    _local.connection = connection
    return connection


def _normalize(namespace: str, path: str | os.PathLike[str]) -> tuple[str, str]:
    namespace = str(namespace or "").strip()
    if not namespace:
        raise ValueError("storage namespace 不能为空")
    raw = str(path).replace("\\", "/").strip("/")
    if not raw:
        raise ValueError("storage path 不能为空")
    parsed = PurePosixPath(raw)
    if parsed.is_absolute() or ".." in parsed.parts:
        raise ValueError(f"非法 storage path: {path}")
    return namespace, parsed.as_posix()


def exists(namespace: str, path: str | os.PathLike[str]) -> bool:
    """Return whether one object exists."""
    namespace, key = _normalize(namespace, path)
    with _connect() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT 1 FROM storage_objects WHERE namespace=%s AND path=%s",
                (namespace, key),
            )
            return cursor.fetchone() is not None


def read_bytes(namespace: str, path: str | os.PathLike[str]) -> bytes:
    """Read one object, raising ``FileNotFoundError`` when absent."""
    namespace, key = _normalize(namespace, path)
    with _connect() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT content FROM storage_objects WHERE namespace=%s AND path=%s",
                (namespace, key),
            )
            row = cursor.fetchone()
    if row is None:
        raise FileNotFoundError(f"db://{namespace}/{key}")
    return bytes(row[0])


def read_text(
    namespace: str,
    path: str | os.PathLike[str],
    encoding: str = "utf-8",
    errors: str = "strict",
) -> str:
    """Read an object as text."""
    return read_bytes(namespace, path).decode(encoding, errors=errors)


def write_bytes(
    namespace: str,
    path: str | os.PathLike[str],
    content: bytes,
    *,
    updated_at: float | datetime | None = None,
) -> None:
    """Create or replace one object."""
    namespace, key = _normalize(namespace, path)
    payload = bytes(content)
    if isinstance(updated_at, datetime):
        timestamp: datetime | None = updated_at
    elif updated_at is not None:
        timestamp = datetime.fromtimestamp(float(updated_at))
    else:
        timestamp = None
    with _connect() as connection:
        with connection.cursor() as cursor:
            if timestamp is None:
                cursor.execute(
                    """
                    INSERT INTO storage_objects(namespace, path, content)
                    VALUES (%s, %s, %s)
                    ON CONFLICT (namespace, path) DO UPDATE
                    SET content=EXCLUDED.content, updated_at=NOW()
                    """,
                    (namespace, key, payload),
                )
            else:
                cursor.execute(
                    """
                    INSERT INTO storage_objects(
                        namespace, path, content, created_at, updated_at
                    )
                    VALUES (%s, %s, %s, %s, %s)
                    ON CONFLICT (namespace, path) DO UPDATE
                    SET content=EXCLUDED.content, updated_at=EXCLUDED.updated_at
                    """,
                    (namespace, key, payload, timestamp, timestamp),
                )
        connection.commit()


def write_text(
    namespace: str,
    path: str | os.PathLike[str],
    content: str,
    *,
    encoding: str = "utf-8",
    updated_at: float | datetime | None = None,
) -> None:
    """Create or replace one text object."""
    write_bytes(namespace, path, content.encode(encoding), updated_at=updated_at)


def append_bytes(
    namespace: str,
    path: str | os.PathLike[str],
    content: bytes,
) -> None:
    """Atomically append bytes to an object, creating it when needed."""
    namespace, key = _normalize(namespace, path)
    payload = bytes(content)
    with _connect() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                INSERT INTO storage_objects(namespace, path, content)
                VALUES (%s, %s, %s)
                ON CONFLICT (namespace, path) DO UPDATE
                SET content=storage_objects.content || EXCLUDED.content,
                    updated_at=NOW()
                """,
                (namespace, key, payload),
            )
        connection.commit()


def append_text(
    namespace: str,
    path: str | os.PathLike[str],
    content: str,
    *,
    encoding: str = "utf-8",
) -> None:
    """Atomically append text to an object."""
    append_bytes(namespace, path, content.encode(encoding))


def unlink(namespace: str, path: str | os.PathLike[str], missing_ok: bool = False) -> None:
    """Delete one object."""
    namespace, key = _normalize(namespace, path)
    with _connect() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                "DELETE FROM storage_objects WHERE namespace=%s AND path=%s",
                (namespace, key),
            )
            deleted = cursor.rowcount
        connection.commit()
    if not deleted and not missing_ok:
        raise FileNotFoundError(f"db://{namespace}/{key}")


@dataclass(frozen=True)
class ObjectStat:
    """Small ``Path.stat`` compatible result."""

    st_size: int
    st_mtime: float


@dataclass(frozen=True)
class StoredObject:
    """Object metadata used by directory listings."""

    path: str
    size: int
    updated_at: datetime

    @property
    def st_mtime(self) -> float:
        return self.updated_at.timestamp()


def list_objects(namespace: str, prefix: str = "") -> list[StoredObject]:
    """List object metadata below a prefix."""
    namespace, _ = _normalize(namespace, ".placeholder")
    clean = str(prefix).replace("\\", "/").strip("/")
    if clean == ".":
        clean = ""
    with _connect() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT path, octet_length(content), updated_at
                FROM storage_objects
                WHERE namespace=%s AND (%s='' OR path=%s OR path LIKE %s)
                ORDER BY path
                """,
                (namespace, clean, clean, f"{clean}/%"),
            )
            rows = cursor.fetchall()
    return [
        StoredObject(path=row[0], size=int(row[1]), updated_at=row[2])
        for row in rows
    ]


def stat(namespace: str, path: str | os.PathLike[str]) -> ObjectStat:
    """Return size and mtime for one object."""
    namespace, key = _normalize(namespace, path)
    with _connect() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT octet_length(content), updated_at
                FROM storage_objects
                WHERE namespace=%s AND path=%s
                """,
                (namespace, key),
            )
            row = cursor.fetchone()
    if row is None:
        raise FileNotFoundError(f"db://{namespace}/{key}")
    return ObjectStat(st_size=int(row[0]), st_mtime=row[1].timestamp())


def is_dir(namespace: str, path: str | os.PathLike[str]) -> bool:
    """Return whether a directory-like prefix has at least one object."""
    _, key = _normalize(namespace, path or ".")
    clean = key.strip("/")
    if clean == ".":
        clean = ""
    return bool(list_objects(namespace, clean) if clean else list_objects(namespace))


class ObjectPath:
    """A small DB-backed path facade used by the existing services."""

    __slots__ = ("namespace", "key", "_local_root")

    def __init__(
        self,
        namespace: str,
        key: str,
        local_root: Path | str | None = None,
    ) -> None:
        self.namespace, self.key = _normalize(namespace, key)
        self._local_root = Path(local_root) if local_root is not None else None

    def __str__(self) -> str:
        return f"db://{self.namespace}/{self.key}"

    def __repr__(self) -> str:
        return f"ObjectPath({self.namespace!r}, {self.key!r})"

    def __eq__(self, other: object) -> bool:
        return (
            isinstance(other, ObjectPath)
            and self.namespace == other.namespace
            and self.key == other.key
        )

    def __hash__(self) -> int:
        return hash((self.namespace, self.key))

    def __truediv__(self, child: str | os.PathLike[str]) -> ObjectPath:
        child_key = str(child).replace("\\", "/").strip("/")
        if not child_key:
            return self
        base = "" if self.key == "." else self.key
        return ObjectPath(
            self.namespace,
            f"{base}/{child_key}".strip("/"),
            self._local_root,
        )

    @property
    def name(self) -> str:
        return PurePosixPath(self.key).name

    @property
    def suffix(self) -> str:
        return PurePosixPath(self.key).suffix

    @property
    def stem(self) -> str:
        return PurePosixPath(self.key).stem

    @property
    def parent(self) -> ObjectPath:
        parent = str(PurePosixPath(self.key).parent)
        if parent == ".":
            parent = ""
        return ObjectPath(self.namespace, parent or ".", self._local_root)

    def with_name(self, name: str) -> ObjectPath:
        return ObjectPath(
            self.namespace,
            str(PurePosixPath(self.key).with_name(name)),
            self._local_root,
        )

    def with_suffix(self, suffix: str) -> ObjectPath:
        return ObjectPath(
            self.namespace,
            str(PurePosixPath(self.key).with_suffix(suffix)),
            self._local_root,
        )

    def resolve(self) -> ObjectPath:
        return self

    def exists(self) -> bool:
        return exists(self.namespace, self.key)

    def is_file(self) -> bool:
        return self.exists()

    def is_dir(self) -> bool:
        return is_dir(self.namespace, self.key)

    def read_bytes(self) -> bytes:
        return read_bytes(self.namespace, self.key)

    def read_text(self, encoding: str = "utf-8", errors: str = "strict") -> str:
        return read_text(self.namespace, self.key, encoding=encoding, errors=errors)

    def write_bytes(self, content: bytes) -> int:
        write_bytes(self.namespace, self.key, content)
        return len(content)

    def write_text(self, content: str, encoding: str = "utf-8") -> int:
        write_text(self.namespace, self.key, content, encoding=encoding)
        return len(content)

    def stat(self) -> ObjectStat:
        return stat(self.namespace, self.key)

    def mkdir(self, *_: Any, **__: Any) -> None:
        """Directories are implicit in object storage."""

    def unlink(self, missing_ok: bool = False) -> None:
        unlink(self.namespace, self.key, missing_ok=missing_ok)

    def replace(self, target: ObjectPath | Path | str) -> None:
        if isinstance(target, ObjectPath):
            write_bytes(target.namespace, target.key, self.read_bytes())
            self.unlink(missing_ok=True)
            return
        if not isinstance(target, Path):
            target = Path(target)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(self.read_bytes())
        self.unlink(missing_ok=True)

    @contextmanager
    def open(
        self,
        mode: str = "r",
        encoding: str | None = "utf-8",
        errors: str = "strict",
    ) -> Iterator[Any]:
        """Open an in-memory text/binary stream and persist it on close."""
        binary = "b" in mode
        encoding = encoding or "utf-8"
        if "r" in mode:
            content = self.read_bytes()
            stream = io.BytesIO(content) if binary else io.StringIO(
                content.decode(encoding, errors=errors)
            )
            yield stream
            return
        if "w" in mode:
            stream = io.BytesIO() if binary else io.StringIO()
            yield stream
            content = stream.getvalue()
            if binary:
                self.write_bytes(content)
            else:
                self.write_text(content, encoding=encoding)
            return
        if "a" in mode:
            stream = io.BytesIO() if binary else io.StringIO()
            yield stream
            content = stream.getvalue()
            if binary:
                append_bytes(self.namespace, self.key, content)
            else:
                append_text(self.namespace, self.key, content, encoding=encoding)
            return
        raise ValueError(f"不支持的 ObjectPath 打开模式: {mode}")

    def glob(self, pattern: str) -> list[ObjectPath]:
        prefix = "" if self.key in {"", "."} else self.key
        results = []
        for item in list_objects(self.namespace, prefix):
            relative = item.path[len(prefix) :].lstrip("/") if prefix else item.path
            if fnmatch.fnmatch(relative, pattern):
                results.append(ObjectPath(self.namespace, item.path, self._local_root))
        return results

    def iterdir(self) -> list[ObjectPath]:
        prefix = "" if self.key in {"", "."} else self.key
        children: dict[str, ObjectPath] = {}
        for item in list_objects(self.namespace, prefix):
            relative = item.path[len(prefix) :].lstrip("/") if prefix else item.path
            child = relative.split("/", 1)[0]
            child_key = f"{prefix}/{child}".lstrip("/")
            children[child] = ObjectPath(self.namespace, child_key, self._local_root)
        return sorted(children.values(), key=lambda candidate: candidate.name)


def path(
    namespace: str,
    *parts: str | os.PathLike[str],
    local_root: Path | str | None = None,
    use_database: bool | None = None,
) -> Path | ObjectPath:
    """Build a configured storage path.

    PostgreSQL is selected explicitly by configuration. Tests without that
    configuration continue to receive a normal filesystem ``Path``.
    """
    relative = "/".join(str(part).replace("\\", "/").strip("/") for part in parts if str(part))
    enabled = database_enabled() if use_database is None else use_database
    if enabled:
        return ObjectPath(namespace, relative or ".", local_root)
    root = Path(local_root) if local_root is not None else Path.cwd()
    return root / Path(*PurePosixPath(relative).parts) if relative else root


__all__ = [
    "ObjectPath",
    "ObjectStat",
    "StoredObject",
    "append_bytes",
    "append_text",
    "database_enabled",
    "database_url",
    "exists",
    "is_dir",
    "list_objects",
    "path",
    "read_bytes",
    "read_text",
    "stat",
    "unlink",
    "write_bytes",
    "write_text",
]
