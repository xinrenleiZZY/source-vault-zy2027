"""Migrate the four file-backed JXSpace data sets into PostgreSQL objects.

Usage (PowerShell):

    $env:JXSPACE_STORAGE_DATABASE_URL = "postgresql://jxspace:...@localhost:7502/hzx_manage"
    python scripts/migrate_files_to_postgres.py

The script is idempotent and verifies every copied object byte-for-byte.
"""

from __future__ import annotations

import argparse
import hashlib
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import jxspace_storage  # noqa: E402


@dataclass(frozen=True)
class Source:
    namespace: str
    root: Path
    pattern: str = "*"
    recursive: bool = True


SOURCES = (
    Source("monitor", ROOT / "monitor-data"),
    Source("kfw", ROOT / "开发部日常问题记录表汇总自动化" / "_work"),
    Source("framework", ROOT / "jxspace-framework", pattern="*.json", recursive=False),
    Source("product", ROOT / "services" / "product-service" / "data", pattern="*.json"),
)


def _digest(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def _files(source: Source) -> list[Path]:
    if not source.root.exists():
        return []
    iterator = source.root.rglob(source.pattern) if source.recursive else source.root.glob(source.pattern)
    return sorted(path for path in iterator if path.is_file())


def migrate(
    *, dry_run: bool = False, overwrite: bool = False
) -> tuple[list[tuple[str, str, int]], int]:
    """Copy files and return ``((namespace, path, bytes), skipped_count)``."""
    if not dry_run and not jxspace_storage.database_enabled():
        raise RuntimeError(
            "请先设置 JXSPACE_STORAGE_DATABASE_URL，例如 "
            "postgresql://jxspace:密码@localhost:7502/hzx_manage"
        )
    copied: list[tuple[str, str, int]] = []
    skipped = 0
    for source in SOURCES:
        for file_path in _files(source):
            relative = file_path.relative_to(source.root).as_posix()
            content = file_path.read_bytes()
            source_mtime = file_path.stat().st_mtime
            if not dry_run:
                if not overwrite and jxspace_storage.exists(source.namespace, relative):
                    stored_stat = jxspace_storage.stat(source.namespace, relative)
                    # Never replace a newer database object with a stale local file.
                    if stored_stat.st_mtime + 0.001 >= source_mtime:
                        skipped += 1
                        continue
                jxspace_storage.write_bytes(
                    source.namespace,
                    relative,
                    content,
                    updated_at=source_mtime,
                )
                stored = jxspace_storage.read_bytes(source.namespace, relative)
                if _digest(stored) != _digest(content):
                    raise RuntimeError(
                        f"迁移校验失败: db://{source.namespace}/{relative}"
                    )
            copied.append((source.namespace, relative, len(content)))
    return copied, skipped


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="只统计，不写入数据库")
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="强制用本地文件覆盖数据库，即使数据库对象更新",
    )
    args = parser.parse_args()
    rows, skipped = migrate(dry_run=args.dry_run, overwrite=args.overwrite)
    total = sum(row[2] for row in rows)
    namespaces: dict[str, int] = {}
    for namespace, _, _ in rows:
        namespaces[namespace] = namespaces.get(namespace, 0) + 1
    print(
        f"{'发现' if args.dry_run else '迁移并校验完成'} "
        f"{len(rows)} 个对象，{total / 1024:.1f} KiB；跳过较新的库对象 {skipped} 个"
    )
    for namespace in ("monitor", "kfw", "framework", "product"):
        print(f"  {namespace}: {namespaces.get(namespace, 0)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
