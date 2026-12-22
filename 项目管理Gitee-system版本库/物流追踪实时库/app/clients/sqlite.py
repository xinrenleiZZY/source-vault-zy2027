"""SQLite 仓储（防腐层）。

约束（stacks/python-stdlib-sync.md §2.3、§2.4）：
- 每个调用独立连接（`check_same_thread=True` 下不跨线程共享）；
- `PRAGMA busy_timeout` 必设，否则并发写会偶发 SQLITE_BUSY；
- 写操作一律在 `BEGIN IMMEDIATE` 事务内；
- SQL 100% 参数化，禁止字符串拼接外部输入。
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import sqlite3
import threading
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any, TypeVar

from app.constants import STATUS_REJECTED, STATUS_RUNNING, STATUS_SUCCESS
from app.logging_setup import get_logger
from app.models.entities import (
    BitableField,
    BitableRecord,
    CostPage,
    CostQuery,
    CostRecordItem,
    CostSyncResult,
    CostSyncRun,
    Counts,
    DataRequestCreate,
    DataRequestLog,
    HistoryQuery,
    ImportBatch,
    ImportBatchFinish,
    ImportBatchStart,
    IngestCounts,
    NormalizedRecord,
    PushApplyRequest,
    PushBatch,
    StoredItem,
)

logger = get_logger("logistics.sqlite")

_KEY_CHUNK = 400
T = TypeVar("T")


@dataclass(frozen=True)
class PushApplyResult:
    duplicated: bool
    status: str
    counts: IngestCounts


def _now_iso() -> str:
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")


def _row_get(row: sqlite3.Row, key: str, default: Any = None) -> Any:
    # sqlite3.Row 对不存在的列抛 IndexError（旧库可能缺新列，故用默认值兜底）
    try:
        return row[key]
    except (IndexError, KeyError):
        return default


def _is_integrity_violation(exc: BaseException) -> bool:
    """SQLite 与 PostgreSQL 对唯一约束冲突使用不同异常类型。"""
    return isinstance(exc, sqlite3.IntegrityError) or exc.__class__.__name__ in {
        "IntegrityError",
        "UniqueViolation",
    }


class SqliteRepository:
    """物流快照 / 历史 / 批次记录的数据访问。"""

    def __init__(self, db_path: Path, *, busy_timeout_ms: int = 30000) -> None:
        self._db_path = db_path
        self._busy_timeout_ms = busy_timeout_ms
        self._write_lock = threading.RLock()

    @property
    def db_path(self) -> Path:
        return self._db_path

    # ------------------------------------------------------------------ 连接
    def connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self._db_path, timeout=30)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute(f"PRAGMA busy_timeout={self._busy_timeout_ms:d}")
        conn.execute("PRAGMA synchronous=NORMAL")
        conn.execute("PRAGMA foreign_keys=ON")
        return conn

    @contextmanager
    def write_transaction(self) -> Iterator[sqlite3.Connection]:
        """写事务：进程内锁 + `BEGIN IMMEDIATE`，跨进程由 SQLite 写锁 + busy_timeout 串行化。"""
        with self._write_lock:
            conn = self.connect()
            conn.isolation_level = None
            conn.execute("BEGIN IMMEDIATE")
            try:
                yield conn
                conn.execute("COMMIT")
            except BaseException:
                conn.execute("ROLLBACK")
                raise
            finally:
                conn.close()

    def schema_version(self) -> int:
        conn = self.connect()
        try:
            row = conn.execute("PRAGMA user_version").fetchone()
            return int(row[0]) if row else 0
        finally:
            conn.close()

    @staticmethod
    def _insert_returning_id(
        conn: sqlite3.Connection, sql: str, params: Sequence[Any]
    ) -> int:
        cursor = conn.execute(sql, params)
        return int(cursor.lastrowid or 0)

    def reset_all(self) -> None:
        """清空业务数据（仅供 `--reset` 显式调用）。"""
        with self.write_transaction() as conn:
            for table in (
                "shipment_items",
                "logistics_history",
                "import_batches",
                "push_batches",
                "data_requests",
            ):
                conn.execute(f"DELETE FROM {table}")

    def sync_cost_snapshot(
        self,
        fields: Sequence[BitableField],
        records: Sequence[BitableRecord],
        *,
        trigger_type: str,
        run_id: str,
    ) -> CostSyncResult:
        """原子替换为飞书当前快照，同时保留每条记录的原始字段与原始 JSON。"""
        started_at = _now_iso()
        with self.write_transaction() as conn:
            run_row_id = self._insert_returning_id(
                conn,
                """
                INSERT INTO cost_sync_runs (trigger_type, status, started_at, run_id)
                VALUES (?, 'running', ?, ?)
                """,
                (trigger_type, started_at, run_id),
            )
            try:
                existing = {
                    str(row["record_id"]): str(row["content_hash"])
                    for row in conn.execute(
                        "SELECT record_id, content_hash FROM cost_records"
                    )
                }
                inserted = 0
                updated = 0
                unchanged = 0
                value_rows: list[tuple[str, str, str, str]] = []
                current_ids: set[str] = set()
                declared_fields = {field.field_name for field in fields}

                for record in records:
                    current_ids.add(record.record_id)
                    original_fields = {
                        name: record.fields.get(name) for name in declared_fields
                    }
                    original_fields.update(
                        {
                            name: value
                            for name, value in record.fields.items()
                            if name not in declared_fields
                        }
                    )
                    fields_json = json.dumps(
                        original_fields,
                        ensure_ascii=False,
                        sort_keys=True,
                        separators=(",", ":"),
                    )
                    record_json = json.dumps(
                        record.raw, ensure_ascii=False, sort_keys=True, separators=(",", ":")
                    )
                    content_hash = hashlib.sha256(fields_json.encode("utf-8")).hexdigest()
                    previous_hash = existing.get(record.record_id)
                    if previous_hash is None:
                        inserted += 1
                    elif previous_hash != content_hash:
                        updated += 1
                    else:
                        unchanged += 1
                    conn.execute(
                        """
                        INSERT INTO cost_records (
                            record_id, fields_json, record_json, content_hash,
                            first_seen_at, last_updated_at, synced_at
                        ) VALUES (?,?,?,?,?,?,?)
                        ON CONFLICT(record_id) DO UPDATE SET
                            fields_json=excluded.fields_json,
                            record_json=excluded.record_json,
                            content_hash=excluded.content_hash,
                            last_updated_at=excluded.last_updated_at,
                            synced_at=excluded.synced_at
                        """,
                        (
                            record.record_id,
                            fields_json,
                            record_json,
                            content_hash,
                            started_at,
                            started_at,
                            started_at,
                        ),
                    )
                    for field_name, value in original_fields.items():
                        value_rows.append(
                            (
                                record.record_id,
                                str(field_name),
                                self._cost_text_value(value),
                                json.dumps(
                                    value,
                                    ensure_ascii=False,
                                    sort_keys=True,
                                    separators=(",", ":"),
                                ),
                            )
                        )

                stale_ids = sorted(set(existing) - current_ids)
                for start in range(0, len(stale_ids), _KEY_CHUNK):
                    chunk = stale_ids[start : start + _KEY_CHUNK]
                    placeholders = ",".join("?" for _ in chunk)
                    conn.execute(
                        f"DELETE FROM cost_records WHERE record_id IN ({placeholders})",
                        chunk,
                    )

                conn.execute("DELETE FROM cost_field_values")
                conn.executemany(
                    """
                    INSERT INTO cost_field_values (
                        record_id, field_name, text_value, raw_value_json
                    ) VALUES (?,?,?,?)
                    """,
                    value_rows,
                )
                conn.execute("DELETE FROM cost_fields")
                now = _now_iso()
                conn.executemany(
                    """
                    INSERT INTO cost_fields (
                        field_name, field_type, ui_type, property_json,
                        field_order, updated_at
                    ) VALUES (?,?,?,?,?,?)
                    """,
                    [
                        (
                            field.field_name,
                            field.field_type,
                            field.ui_type,
                            json.dumps(
                                field.property,
                                ensure_ascii=False,
                                sort_keys=True,
                                separators=(",", ":"),
                            ),
                            field.field_order,
                            now,
                        )
                        for field in fields
                    ],
                )
                conn.execute(
                    """
                    UPDATE cost_sync_runs
                       SET status='success', finished_at=?, source_total=?,
                           stored_total=?, inserted=?, updated=?, unchanged=?, removed=?
                     WHERE id=?
                    """,
                    (
                        _now_iso(),
                        len(records),
                        len(records),
                        inserted,
                        updated,
                        unchanged,
                        len(stale_ids),
                        run_row_id,
                    ),
                )
            except Exception as exc:
                conn.execute(
                    """
                    UPDATE cost_sync_runs
                       SET status='failed', finished_at=?, error=?
                     WHERE id=?
                    """,
                    (_now_iso(), str(exc)[:1000], run_row_id),
                )
                raise

        return CostSyncResult(
            status="success",
            trigger_type=trigger_type,
            source_total=len(records),
            stored_total=len(records),
            inserted=inserted,
            updated=updated,
            unchanged=unchanged,
            removed=len(stale_ids),
            started_at=started_at,
            finished_at=_now_iso(),
            run_id=run_id,
        )

    def record_cost_sync_failure(
        self, *, trigger_type: str, run_id: str, error: str
    ) -> None:
        now = _now_iso()
        with self.write_transaction() as conn:
            conn.execute(
                """
                INSERT INTO cost_sync_runs (
                    trigger_type, status, started_at, finished_at, error, run_id
                ) VALUES (?, 'failed', ?, ?, ?, ?)
                """,
                (trigger_type, now, now, error[:1000], run_id),
            )

    @staticmethod
    def _cost_text_value(value: Any) -> str:
        if value is None:
            return ""
        if isinstance(value, str):
            return value
        if isinstance(value, (bool, int, float)):
            return str(value)
        return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))

    # ------------------------------------------------------------------ 写入
    def upsert_records(
        self,
        records: Sequence[NormalizedRecord],
        *,
        source_file: str,
        capture_at: str,
        run_id: str,
    ) -> IngestCounts:
        """单事务写入：维护快照 + 追加历史（历史只追加、不覆盖）。"""
        if not records:
            return IngestCounts()
        with self.write_transaction() as conn:
            return self._upsert_in_conn(
                conn,
                records,
                source_file=source_file,
                capture_at=capture_at,
                run_id=run_id,
            )

    def _upsert_in_conn(
        self,
        conn: sqlite3.Connection,
        records: Sequence[NormalizedRecord],
        *,
        source_file: str,
        capture_at: str,
        run_id: str,
    ) -> IngestCounts:
        now = _now_iso()
        keys = sorted({(record.shipment_id, record.asin) for record in records})
        existing = self._existing_keys(conn, keys)
        counts = IngestCounts(skipped=0, inserted=0, updated=0)
        inserted_keys: set[tuple[str, str]] = set()
        updated_keys: set[tuple[str, str]] = set()

        snapshot_sql = """
            INSERT INTO shipment_items (
                shipment_id, asin, product_name, quantity, channel, tracking_numbers,
                sailing_date, eta_date, inspection, source_file, first_seen_at, last_updated_at, run_id
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(shipment_id, asin) DO UPDATE SET
                product_name=excluded.product_name,
                quantity=excluded.quantity,
                channel=excluded.channel,
                tracking_numbers=excluded.tracking_numbers,
                sailing_date=excluded.sailing_date,
                eta_date=excluded.eta_date,
                inspection=excluded.inspection,
                source_file=excluded.source_file,
                last_updated_at=excluded.last_updated_at,
                run_id=excluded.run_id
        """
        history_sql = """
            INSERT INTO logistics_history (
                shipment_id, asin, product_name, quantity, channel, tracking_numbers,
                sailing_date, eta_date, inspection, source_file, capture_at, created_at, run_id
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)
        """
        snapshot_rows = []
        history_rows = []
        for record in records:
            key = (record.shipment_id, record.asin)
            if key in existing:
                updated_keys.add(key)
            else:
                inserted_keys.add(key)
            snapshot_rows.append(
                (
                    record.shipment_id,
                    record.asin,
                    record.product_name,
                    record.quantity,
                    record.channel,
                    record.tracking_numbers,
                    record.sailing_date,
                    record.eta_date,
                    record.inspection,
                    source_file,
                    now,
                    now,
                    run_id,
                )
            )
            history_rows.append(
                (
                    record.shipment_id,
                    record.asin,
                    record.product_name,
                    record.quantity,
                    record.channel,
                    record.tracking_numbers,
                    record.sailing_date,
                    record.eta_date,
                    record.inspection,
                    source_file,
                    capture_at,
                    now,
                    run_id,
                )
            )
        conn.executemany(snapshot_sql, snapshot_rows)
        conn.executemany(history_sql, history_rows)
        counts.inserted = len(inserted_keys)
        counts.updated = len(updated_keys)
        return counts

    @staticmethod
    def _existing_keys(
        conn: sqlite3.Connection, keys: Sequence[tuple[str, str]]
    ) -> set[tuple[str, str]]:
        found: set[tuple[str, str]] = set()
        for start in range(0, len(keys), _KEY_CHUNK):
            chunk = keys[start : start + _KEY_CHUNK]
            placeholders = ",".join("(?,?)" for _ in chunk)
            params: list[str] = []
            for shipment_id, asin in chunk:
                params.extend((shipment_id, asin))
            sql = (
                "SELECT shipment_id, asin FROM shipment_items "
                f"WHERE (shipment_id, asin) IN (VALUES {placeholders})"
            )
            for row in conn.execute(sql, params):
                found.add((row["shipment_id"], row["asin"]))
        return found

    def apply_push(self, request: PushApplyRequest) -> PushApplyResult:
        """幂等推送：查重、写快照、记账在同一事务内，靠唯一约束兜住并发竞态。"""
        source = request.source
        push_id = request.push_id
        with self.write_transaction() as conn:
            # 同一个 push_id 只能被"已落数据"的批次占用；被拒绝的批次允许修正后重推
            existing = conn.execute(
                "SELECT id, status FROM push_batches WHERE source=? AND push_id=? "
                "ORDER BY id DESC LIMIT 1",
                (source, push_id),
            ).fetchone()
            if existing is not None and str(existing["status"]) != STATUS_REJECTED:
                return PushApplyResult(True, STATUS_SUCCESS, IngestCounts())
            if existing is not None:
                # 清掉上一次的失败记录：失败详情已带 run_id 落日志，不占住幂等键
                conn.execute("DELETE FROM push_batches WHERE id=?", (int(existing["id"]),))

            counts = self._upsert_in_conn(
                conn,
                request.records,
                source_file=f"push:{source}:{push_id}",
                capture_at=request.capture_at,
                run_id=request.run_id,
            )
            accepted = counts.inserted + counts.updated
            status = STATUS_REJECTED if accepted == 0 and request.rejected > 0 else STATUS_SUCCESS
            if accepted > 0 and request.rejected > 0:
                status = "partial"
            try:
                conn.execute(
                    """
                    INSERT INTO push_batches (
                        push_id, source, received_at, total, inserted, updated, rejected,
                        run_id, logic_version, accepted, status, finished_at
                    ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
                    """,
                    (
                        push_id,
                        source,
                        request.capture_at,
                        request.total,
                        counts.inserted,
                        counts.updated,
                        request.rejected,
                        request.run_id,
                        request.logic_version,
                        accepted,
                        status,
                        _now_iso(),
                    ),
                )
            except Exception as exc:
                if not _is_integrity_violation(exc):
                    raise
                # 并发重复推送：另一个进程/线程刚插入同一 (source, push_id)
                logger.warning("并发重复推送，已按幂等处理：source=%s push_id=%s", source, push_id)
                raise
            logger.info(
                "推送入库完成：source=%s push_id=%s table=%s 新增=%s 更新=%s 拒绝=%s",
                source,
                push_id,
                request.table_name,
                counts.inserted,
                counts.updated,
                request.rejected,
            )
            return PushApplyResult(False, status, counts)

    def begin_import_batch(self, request: ImportBatchStart) -> int:
        with self.write_transaction() as conn:
            return self._insert_returning_id(
                conn,
                """
                INSERT INTO import_batches (
                    kind, batch_id, source, started_at, status, run_id, logic_version
                ) VALUES ('excel', ?, ?, ?, ?, ?, ?)
                """,
                (
                    request.batch_id,
                    request.directory,
                    _now_iso(),
                    STATUS_RUNNING,
                    request.run_id,
                    request.logic_version,
                ),
            )

    def finish_import_batch(self, batch_id: int, result: ImportBatchFinish) -> None:
        with self.write_transaction() as conn:
            conn.execute(
                """
                UPDATE import_batches
                   SET finished_at=?, status=?, total=?, inserted=?, updated=?,
                       skipped=?, warnings=?, error=?
                 WHERE id=?
                """,
                (
                    _now_iso(),
                    result.status,
                    result.total,
                    result.inserted,
                    result.updated,
                    result.skipped,
                    result.warnings,
                    result.error,
                    batch_id,
                ),
            )

    def record_data_request(self, request: DataRequestCreate) -> int:
        """记录一次成功的数据读取；审计写入失败时让请求显式失败。"""
        with self.write_transaction() as conn:
            return self._insert_returning_id(
                conn,
                """
                INSERT INTO data_requests (
                    kind, endpoint, requested_at, client_ip, user_agent,
                    earliest_only, start_date, end_date, upcoming_only,
                    total, status, run_id, logic_version
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    request.kind,
                    request.endpoint,
                    _now_iso(),
                    request.client_ip,
                    request.user_agent,
                    request.earliest_only,
                    request.start_date,
                    request.end_date,
                    request.upcoming_only,
                    request.total,
                    request.status,
                    request.run_id,
                    request.logic_version,
                ),
            )

    def set_meta(self, key: str, value: str) -> None:
        with self.write_transaction() as conn:
            conn.execute(
                "INSERT INTO meta(key, value) VALUES(?,?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (key, value),
            )

    def get_meta(self, key: str) -> str | None:
        conn = self.connect()
        try:
            row = conn.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
            return str(row["value"]) if row else None
        finally:
            conn.close()

    # ------------------------------------------------------------------ 读取
    def query_snapshot(
        self,
        *,
        asins: Sequence[str] = (),
        eta_from: str | None = None,
        eta_to: str | None = None,
    ) -> list[StoredItem]:
        conditions = ["eta_date IS NOT NULL", "eta_date <> ''"]
        params: list[Any] = []
        if asins:
            placeholders = ",".join("?" for _ in asins)
            conditions.append(f"asin IN ({placeholders})")
            params.extend(asins)
        if eta_from:
            conditions.append("eta_date >= ?")
            params.append(eta_from)
        if eta_to:
            conditions.append("eta_date <= ?")
            params.append(eta_to)
        sql = (
            "SELECT * FROM shipment_items WHERE "
            + " AND ".join(conditions)
            + " ORDER BY asin ASC, eta_date ASC, shipment_id ASC"
        )
        conn = self.connect()
        try:
            return [self._item_from_row(row) for row in conn.execute(sql, params)]
        finally:
            conn.close()

    def query_history(self, query: HistoryQuery) -> tuple[list[StoredItem], int]:
        conditions = query.conditions
        params = query.params
        where = f"WHERE {' AND '.join(conditions)}" if conditions else ""
        conn = self.connect()
        try:
            total_row = conn.execute(
                f"SELECT count(*) AS n FROM logistics_history {where}", list(params)
            ).fetchone()
            rows = conn.execute(
                f"""
                SELECT * FROM logistics_history
                  {where}
                 ORDER BY capture_at DESC, id DESC
                 LIMIT ? OFFSET ?
                """,
                [*params, query.page_size, (query.page - 1) * query.page_size],
            ).fetchall()
            return [self._item_from_row(row) for row in rows], int(total_row["n"] if total_row else 0)
        finally:
            conn.close()

    def counts(self) -> Counts:
        conn = self.connect()
        try:
            def one(sql: str) -> int:
                row = conn.execute(sql).fetchone()
                return int(row["n"]) if row else 0

            return Counts(
                total_file_rows=one("SELECT count(*) AS n FROM logistics_history"),
                total_records=one("SELECT count(*) AS n FROM shipment_items"),
                records_with_eta=one(
                    "SELECT count(*) AS n FROM shipment_items "
                    "WHERE eta_date IS NOT NULL AND eta_date <> ''"
                ),
                distinct_asins=one(
                    "SELECT count(DISTINCT asin) AS n FROM shipment_items"
                ),
            )
        finally:
            conn.close()

    def last_import_batch(self) -> ImportBatch | None:
        return self._one_batch("SELECT * FROM import_batches ORDER BY id DESC LIMIT 1", self._import_from_row)

    def last_push_batch(self) -> PushBatch | None:
        return self._one_batch("SELECT * FROM push_batches ORDER BY id DESC LIMIT 1", self._push_from_row)

    def last_data_request(self) -> DataRequestLog | None:
        return self._one_batch(
            "SELECT * FROM data_requests ORDER BY id DESC LIMIT 1",
            self._data_request_from_row,
        )

    def list_import_batches(self, *, page: int, page_size: int) -> tuple[list[ImportBatch], int]:
        return self._page_batches(
            "import_batches", self._import_from_row, page=page, page_size=page_size
        )

    def list_push_batches(self, *, page: int, page_size: int) -> tuple[list[PushBatch], int]:
        return self._page_batches("push_batches", self._push_from_row, page=page, page_size=page_size)

    def list_data_requests(
        self, *, page: int, page_size: int
    ) -> tuple[list[DataRequestLog], int]:
        return self._page_batches(
            "data_requests",
            self._data_request_from_row,
            page=page,
            page_size=page_size,
        )

    def find_push(self, source: str, push_id: str) -> PushBatch | None:
        conn = self.connect()
        try:
            row = conn.execute(
                "SELECT * FROM push_batches WHERE source=? AND push_id=? AND status <> ? "
                "ORDER BY id DESC LIMIT 1",
                (source, push_id, STATUS_REJECTED),
            ).fetchone()
            return self._push_from_row(row) if row else None
        finally:
            conn.close()

    def query_costs(self, query: CostQuery) -> CostPage:
        conditions: list[str] = []
        params: list[Any] = []
        for field_name, raw_value in query.filters.items():
            value = str(raw_value or "").strip()
            name = str(field_name or "").strip()
            if not name or not value:
                continue
            if query.match_mode == "exact":
                conditions.append(
                    "EXISTS (SELECT 1 FROM cost_field_values v "
                    "WHERE v.record_id=r.record_id AND v.field_name=? "
                    "AND v.text_value = ? COLLATE NOCASE)"
                )
                params.extend((name, value))
            else:
                conditions.append(
                    "EXISTS (SELECT 1 FROM cost_field_values v "
                    "WHERE v.record_id=r.record_id AND v.field_name=? "
                    "AND v.text_value LIKE ? ESCAPE '\\')"
                )
                escaped = value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
                params.extend((name, f"%{escaped}%"))
        where = f"WHERE {' AND '.join(conditions)}" if conditions else ""
        offset = (query.page - 1) * query.page_size
        conn = self.connect()
        try:
            total_row = conn.execute(
                f"SELECT count(*) AS n FROM cost_records r {where}", params
            ).fetchone()
            sort_row = conn.execute(
                "SELECT field_name FROM cost_fields "
                "WHERE field_name IN ('序号', '序號') "
                "ORDER BY CASE field_name WHEN '序号' THEN 0 ELSE 1 END LIMIT 1"
            ).fetchone()
            sort_field = str(sort_row["field_name"]) if sort_row else ""
            sort_join = (
                "LEFT JOIN cost_field_values sort_value "
                "ON sort_value.record_id=r.record_id AND sort_value.field_name=?"
                if sort_field
                else ""
            )
            select_params: list[Any] = [sort_field, *params] if sort_field else [*params]
            select_params.extend((query.page_size, offset))
            order_sql = (
                "CASE WHEN sort_value.text_value GLOB '[0-9]*' "
                "THEN CAST(sort_value.text_value AS INTEGER) END ASC, r.rowid ASC"
                if sort_field
                else "r.rowid ASC"
            )
            rows = conn.execute(
                f"""
                SELECT r.* FROM cost_records r
                {sort_join}
                {where}
                ORDER BY {order_sql}
                LIMIT ? OFFSET ?
                """,
                select_params,
            ).fetchall()
        finally:
            conn.close()
        items = [self._cost_item_from_row(row) for row in rows]
        return CostPage(
            items=items,
            total=int(total_row["n"] if total_row else 0),
            page=query.page,
            page_size=query.page_size,
            filters=query.filters,
            match_mode=query.match_mode,
        )

    def cost_fields(self) -> list[BitableField]:
        conn = self.connect()
        try:
            rows = conn.execute(
                "SELECT * FROM cost_fields ORDER BY field_order ASC, field_name ASC"
            ).fetchall()
        finally:
            conn.close()
        fields: list[BitableField] = []
        for row in rows:
            try:
                prop = json.loads(str(row["property_json"] or "{}"))
            except json.JSONDecodeError:
                prop = {}
            fields.append(
                BitableField(
                    field_name=str(row["field_name"]),
                    field_type=int(row["field_type"] or 0),
                    ui_type=str(row["ui_type"] or ""),
                    property=prop if isinstance(prop, dict) else {},
                    field_order=int(row["field_order"] or 0),
                )
            )
        return fields

    def cost_record_count(self) -> int:
        conn = self.connect()
        try:
            row = conn.execute("SELECT count(*) AS n FROM cost_records").fetchone()
            return int(row["n"] if row else 0)
        finally:
            conn.close()

    def last_cost_sync(self) -> CostSyncRun | None:
        conn = self.connect()
        try:
            row = conn.execute(
                "SELECT * FROM cost_sync_runs ORDER BY id DESC LIMIT 1"
            ).fetchone()
        finally:
            conn.close()
        return self._cost_sync_from_row(row) if row else None

    @staticmethod
    def _cost_item_from_row(row: sqlite3.Row) -> CostRecordItem:
        try:
            fields = json.loads(str(row["fields_json"]))
        except (TypeError, json.JSONDecodeError):
            fields = {}
        return CostRecordItem(
            record_id=str(row["record_id"]),
            fields=fields if isinstance(fields, dict) else {},
            first_seen_at=_row_get(row, "first_seen_at"),
            last_updated_at=_row_get(row, "last_updated_at"),
            synced_at=_row_get(row, "synced_at"),
        )

    @staticmethod
    def _cost_sync_from_row(row: sqlite3.Row) -> CostSyncRun:
        return CostSyncRun(
            id=int(_row_get(row, "id", 0) or 0),
            trigger_type=str(_row_get(row, "trigger_type", "") or ""),
            status=str(_row_get(row, "status", "") or ""),
            started_at=_row_get(row, "started_at"),
            finished_at=_row_get(row, "finished_at"),
            source_total=int(_row_get(row, "source_total", 0) or 0),
            stored_total=int(_row_get(row, "stored_total", 0) or 0),
            inserted=int(_row_get(row, "inserted", 0) or 0),
            updated=int(_row_get(row, "updated", 0) or 0),
            unchanged=int(_row_get(row, "unchanged", 0) or 0),
            removed=int(_row_get(row, "removed", 0) or 0),
            error=_row_get(row, "error"),
            run_id=str(_row_get(row, "run_id", "") or ""),
        )

    def _one_batch(self, sql: str, mapper: Callable[[sqlite3.Row], T]) -> T | None:
        conn = self.connect()
        try:
            row = conn.execute(sql).fetchone()
            return mapper(row) if row else None
        finally:
            conn.close()

    def _page_batches(
        self, table: str, mapper: Callable[[sqlite3.Row], T], *, page: int, page_size: int
    ) -> tuple[list[T], int]:
        conn = self.connect()
        try:
            total_row = conn.execute(f"SELECT count(*) AS n FROM {table}").fetchone()
            rows = conn.execute(
                f"SELECT * FROM {table} ORDER BY id DESC LIMIT ? OFFSET ?",
                (page_size, (page - 1) * page_size),
            ).fetchall()
            return [mapper(row) for row in rows], int(total_row["n"] if total_row else 0)
        finally:
            conn.close()

    # ------------------------------------------------------------------ 映射
    @staticmethod
    def _item_from_row(row: sqlite3.Row) -> StoredItem:
        return StoredItem(
            shipment_id=str(_row_get(row, "shipment_id", "") or ""),
            asin=str(_row_get(row, "asin", "") or ""),
            product_name=str(_row_get(row, "product_name", "") or ""),
            quantity=str(_row_get(row, "quantity", "") or ""),
            channel=str(_row_get(row, "channel", "") or ""),
            tracking_numbers=str(_row_get(row, "tracking_numbers", "") or ""),
            sailing_date=_row_get(row, "sailing_date"),
            eta_date=_row_get(row, "eta_date"),
            inspection=str(_row_get(row, "inspection", "") or ""),
            source_file=str(_row_get(row, "source_file", "") or ""),
            first_seen_at=_row_get(row, "first_seen_at"),
            last_updated_at=_row_get(row, "last_updated_at"),
            capture_at=_row_get(row, "capture_at"),
            created_at=_row_get(row, "created_at"),
            run_id=_row_get(row, "run_id"),
        )

    @staticmethod
    def _import_from_row(row: sqlite3.Row) -> ImportBatch:
        return ImportBatch(
            id=int(_row_get(row, "id", 0) or 0),
            kind=str(_row_get(row, "kind", "") or ""),
            batch_id=_row_get(row, "batch_id"),
            source=_row_get(row, "source"),
            started_at=_row_get(row, "started_at"),
            finished_at=_row_get(row, "finished_at"),
            status=str(_row_get(row, "status", "") or ""),
            total=int(_row_get(row, "total", 0) or 0),
            inserted=int(_row_get(row, "inserted", 0) or 0),
            updated=int(_row_get(row, "updated", 0) or 0),
            skipped=int(_row_get(row, "skipped", 0) or 0),
            error=_row_get(row, "error"),
            run_id=_row_get(row, "run_id"),
            logic_version=_row_get(row, "logic_version"),
        )

    @staticmethod
    def _push_from_row(row: sqlite3.Row) -> PushBatch:
        return PushBatch(
            id=int(_row_get(row, "id", 0) or 0),
            push_id=str(_row_get(row, "push_id", "") or ""),
            source=str(_row_get(row, "source", "") or ""),
            received_at=_row_get(row, "received_at"),
            total=int(_row_get(row, "total", 0) or 0),
            accepted=int(_row_get(row, "accepted", 0) or 0),
            inserted=int(_row_get(row, "inserted", 0) or 0),
            updated=int(_row_get(row, "updated", 0) or 0),
            rejected=int(_row_get(row, "rejected", 0) or 0),
            status=str(_row_get(row, "status", "") or ""),
            run_id=_row_get(row, "run_id"),
            logic_version=_row_get(row, "logic_version"),
        )

    @staticmethod
    def _data_request_from_row(row: sqlite3.Row) -> DataRequestLog:
        return DataRequestLog(
            id=int(_row_get(row, "id", 0) or 0),
            kind=str(_row_get(row, "kind", "") or ""),
            endpoint=str(_row_get(row, "endpoint", "") or ""),
            requested_at=_row_get(row, "requested_at"),
            client_ip=str(_row_get(row, "client_ip", "") or ""),
            user_agent=str(_row_get(row, "user_agent", "") or ""),
            earliest_only=bool(_row_get(row, "earliest_only", 0)),
            start_date=_row_get(row, "start_date"),
            end_date=_row_get(row, "end_date"),
            upcoming_only=bool(_row_get(row, "upcoming_only", 0)),
            total=int(_row_get(row, "total", 0) or 0),
            status=str(_row_get(row, "status", "") or ""),
            run_id=str(_row_get(row, "run_id", "") or ""),
            logic_version=str(_row_get(row, "logic_version", "") or ""),
        )


__all__ = ["PushApplyResult", "SqliteRepository"]
