"""账户级 SQLite 存储初始化与安全迁移。

旧版所有 Bridge/Monitor 共用一个 im.db。升级时只把旧库复制给 NO1，
其他账户复制空 schema；旧库原文件不移动、不删除，便于回滚。
"""

from __future__ import annotations

import shutil
import sqlite3
import time
from pathlib import Path

from . import accounts, config


def _tables(conn: sqlite3.Connection) -> list[str]:
    return [
        str(row[0])
        for row in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' "
            "AND name NOT LIKE 'sqlite_%' ORDER BY name"
        )
    ]


def _clear_copy(path: Path) -> None:
    with sqlite3.connect(str(path), timeout=30) as conn:
        conn.execute("PRAGMA busy_timeout=30000")
        for table in _tables(conn):
            conn.execute(f'DELETE FROM "{table}"')
        try:
            conn.execute("DELETE FROM sqlite_sequence")
        except sqlite3.OperationalError:
            pass
        conn.commit()


def _set_campaign_sequence(path: Path, floor: int) -> None:
    if floor <= 0:
        return
    with sqlite3.connect(str(path), timeout=30) as conn:
        conn.execute("PRAGMA busy_timeout=30000")
        exists = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='sqlite_sequence'"
        ).fetchone()
        if not exists:
            return
        current = conn.execute(
            "SELECT seq FROM sqlite_sequence WHERE name='campaigns'"
        ).fetchone()
        if current is None:
            conn.execute(
                "INSERT INTO sqlite_sequence(name,seq) VALUES('campaigns',?)",
                (int(floor),),
            )
        elif int(current[0] or 0) < floor:
            conn.execute(
                "UPDATE sqlite_sequence SET seq=? WHERE name='campaigns'",
                (int(floor),),
            )
        conn.commit()


def ensure_account_databases(legacy_db: Path | None = None) -> dict[str, dict]:
    """初始化各账户独立数据库；已存在的账户库永不覆盖。"""
    source = Path(legacy_db or config.IM_DB)
    config.ACCOUNT_DATA_DIR.mkdir(parents=True, exist_ok=True)
    results: dict[str, dict] = {}
    template: Path | None = None

    for account in accounts.list_accounts():
        account.data_dir.mkdir(parents=True, exist_ok=True)
        target = account.im_db
        if target.is_file():
            if account.id == accounts.default_account_id():
                template = target
            _set_campaign_sequence(target, account.campaign_id_floor)
            results[account.id] = {
                "ok": True,
                "path": str(target),
                "created": False,
            }
            continue

        if account.id == accounts.default_account_id() and source.is_file():
            shutil.copy2(source, target)
            created_from = "legacy-copy"
        elif template and template.is_file():
            shutil.copy2(template, target)
            _clear_copy(target)
            created_from = f"schema-copy:{accounts.default_account_id()}"
        elif source.is_file():
            shutil.copy2(source, target)
            _clear_copy(target)
            created_from = "legacy-schema-copy"
        else:
            results[account.id] = {
                "ok": False,
                "path": str(target),
                "error": f"缺少可复制的 schema 源库：{source}",
            }
            continue

        _set_campaign_sequence(target, account.campaign_id_floor)
        template = template or target
        results[account.id] = {
            "ok": True,
            "path": str(target),
            "created": True,
            "created_from": created_from,
            "at": int(time.time() * 1000),
        }
    return results


_CAMPAIGN_TABLES = {
    "ai_calls": "campaign_id",
    "ai_reviews": "campaign_id",
    "ai_sessions": "campaign_id",
    "auto_replies": "campaign_id",
    "blocked_identities": "campaign_id",
    "campaign_collect_cursor": "campaign_id",
    "campaigns": "id",
    "image_contacts": "campaign_id",
    "offer_prices": "campaign_id",
    "phrase_sends": "campaign_id",
    "shop_locks": "campaign_id",
    "supplier_quote_tiers": "campaign_id",
    "supplier_quotes": "campaign_id",
    "task_contacts": "campaign_id",
}


def _columns(conn: sqlite3.Connection, schema: str, table: str) -> list[str]:
    return [
        str(row[1])
        for row in conn.execute(f'PRAGMA "{schema}".table_info("{table}")')
    ]


def import_legacy_campaign_subset(
    legacy_db: Path,
    mappings: dict[str, list[int]],
) -> dict[str, dict]:
    """按任务归属把旧共享库中的历史记录复制到各账户库。

    NO1 保留完整旧库；NO2/NO3 只导入其任务及任务涉及的会话、消息、事件。
    函数幂等，重复执行依赖各表主键去重。
    """
    source = Path(legacy_db)
    if not source.is_file():
        return {}
    results: dict[str, dict] = {}
    for account_id, campaign_ids in mappings.items():
        account = accounts.get_account(account_id)
        if account.id == accounts.default_account_id() or not campaign_ids:
            continue
        ids = ",".join(str(int(x)) for x in campaign_ids)
        counts: dict[str, int] = {}
        with sqlite3.connect(str(account.im_db), timeout=30) as conn:
            conn.execute("PRAGMA busy_timeout=30000")
            conn.execute("ATTACH DATABASE ? AS legacy", (str(source),))
            try:
                for table, campaign_col in _CAMPAIGN_TABLES.items():
                    if not _columns(conn, "main", table):
                        continue
                    common = [
                        name for name in _columns(conn, "main", table)
                        if name in _columns(conn, "legacy", table)
                    ]
                    if not common:
                        continue
                    cols = ", ".join(f'"{name}"' for name in common)
                    cursor = conn.execute(
                        f'INSERT OR IGNORE INTO main."{table}" ({cols}) '
                        f'SELECT {cols} FROM legacy."{table}" '
                        f'WHERE "{campaign_col}" IN ({ids})'
                    )
                    counts[table] = int(cursor.rowcount or 0)

                conv_where = (
                    f'SELECT conv_key FROM legacy.supplier_quotes '
                    f'WHERE campaign_id IN ({ids}) AND conv_key<>"" '
                    f'UNION SELECT conv_key FROM legacy.task_contacts '
                    f'WHERE campaign_id IN ({ids}) AND conv_key<>"" '
                    f'UNION SELECT conv_key FROM legacy.phrase_sends '
                    f'WHERE campaign_id IN ({ids}) AND conv_key<>""'
                )
                for table in ("conversations", "messages", "events", "replies"):
                    if not _columns(conn, "main", table):
                        continue
                    common = [
                        name for name in _columns(conn, "main", table)
                        if name in _columns(conn, "legacy", table)
                    ]
                    if "conv_key" not in common:
                        continue
                    cols = ", ".join(f'"{name}"' for name in common)
                    cursor = conn.execute(
                        f'INSERT OR IGNORE INTO main."{table}" ({cols}) '
                        f'SELECT {cols} FROM legacy."{table}" '
                        f'WHERE conv_key IN ({conv_where})'
                    )
                    counts[table] = int(cursor.rowcount or 0)

                for table in ("phrase_library", "image_library"):
                    if not _columns(conn, "main", table):
                        continue
                    common = [
                        name for name in _columns(conn, "main", table)
                        if name in _columns(conn, "legacy", table)
                    ]
                    if not common:
                        continue
                    cols = ", ".join(f'"{name}"' for name in common)
                    cursor = conn.execute(
                        f'INSERT OR IGNORE INTO main."{table}" ({cols}) '
                        f'SELECT {cols} FROM legacy."{table}"'
                    )
                    counts[table] = int(cursor.rowcount or 0)
                conn.commit()
            finally:
                conn.execute("DETACH DATABASE legacy")
        results[account.id] = counts
    return results
