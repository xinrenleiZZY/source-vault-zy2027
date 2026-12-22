"""端口（Ports）：用例对基础设施的抽象。组合根负责注入具体实现。"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol

from app.clients.sqlite import PushApplyResult
from app.models.entities import (
    BitableField,
    BitableRecord,
    CostPage,
    CostQuery,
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


class Repository(Protocol):
    """仓储端口。"""

    def schema_version(self) -> int: ...

    def reset_all(self) -> None: ...

    def upsert_records(
        self,
        records: Sequence[NormalizedRecord],
        *,
        source_file: str,
        capture_at: str,
        run_id: str,
    ) -> IngestCounts: ...

    def apply_push(self, request: PushApplyRequest) -> PushApplyResult: ...

    def begin_import_batch(self, request: ImportBatchStart) -> int: ...

    def finish_import_batch(self, batch_id: int, result: ImportBatchFinish) -> None: ...

    def query_snapshot(
        self,
        *,
        asins: Sequence[str] = (),
        eta_from: str | None = None,
        eta_to: str | None = None,
    ) -> list[StoredItem]: ...

    def query_history(self, query: HistoryQuery) -> tuple[list[StoredItem], int]: ...

    def counts(self) -> Counts: ...

    def last_import_batch(self) -> ImportBatch | None: ...

    def last_push_batch(self) -> PushBatch | None: ...

    def list_import_batches(self, *, page: int, page_size: int) -> tuple[list[ImportBatch], int]: ...

    def list_push_batches(self, *, page: int, page_size: int) -> tuple[list[PushBatch], int]: ...

    def record_data_request(self, request: DataRequestCreate) -> int: ...

    def last_data_request(self) -> DataRequestLog | None: ...

    def list_data_requests(
        self, *, page: int, page_size: int
    ) -> tuple[list[DataRequestLog], int]: ...

    def find_push(self, source: str, push_id: str) -> PushBatch | None: ...

    def set_meta(self, key: str, value: str) -> None: ...

    def get_meta(self, key: str) -> str | None: ...

    def sync_cost_snapshot(
        self,
        fields: Sequence[BitableField],
        records: Sequence[BitableRecord],
        *,
        trigger_type: str,
        run_id: str,
    ) -> CostSyncResult: ...

    def record_cost_sync_failure(
        self, *, trigger_type: str, run_id: str, error: str
    ) -> None: ...

    def query_costs(self, query: CostQuery) -> CostPage: ...

    def cost_fields(self) -> list[BitableField]: ...

    def cost_record_count(self) -> int: ...

    def last_cost_sync(self) -> CostSyncRun | None: ...


__all__ = ["Repository"]
