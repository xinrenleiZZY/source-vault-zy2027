"""领域实体与对外响应模型。"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class RejectedRecord(BaseModel):
    """被拒绝的记录：必须带上原因，禁止静默丢弃（CR-5.6）。"""

    index: int = Field(description="记录在请求中的下标（从 0 开始）")
    reason: str = Field(description="拒绝原因（面向使用者）")


class IngestCounts(BaseModel):
    inserted: int = 0
    updated: int = 0
    skipped: int = 0


class PushApplyRequest(BaseModel):
    """推送落库请求对象（参数超过 5 个一律用对象承载，CR-4）。"""

    source: str
    push_id: str
    table_name: str | None = None
    records: list[NormalizedRecord] = Field(default_factory=list)
    rejected: int = 0
    total: int = 0
    capture_at: str = ""
    run_id: str = ""
    logic_version: str = ""


class ImportBatchStart(BaseModel):
    batch_id: str
    directory: str
    run_id: str
    logic_version: str


class ImportBatchFinish(BaseModel):
    status: str
    total: int = 0
    inserted: int = 0
    updated: int = 0
    skipped: int = 0
    warnings: int = 0
    error: str | None = None


class HistoryQuery(BaseModel):
    conditions: list[str] = Field(default_factory=list)
    params: list[Any] = Field(default_factory=list)
    page: int = 1
    page_size: int = 50


class RecordsFilter(BaseModel):
    asin: str = ""
    shipment_id: str = ""
    keyword: str = ""
    has_eta: bool | None = None
    eta_from: str = ""
    eta_to: str = ""
    source_file: str = ""
    page: int = 1
    page_size: int = 50


class NormalizedRecord(BaseModel):
    """已归一化、可入库的物流记录。"""

    shipment_id: str
    asin: str
    product_name: str = ""
    quantity: str = ""
    channel: str = ""
    tracking_numbers: str = ""
    sailing_date: str | None = None
    eta_date: str | None = None
    inspection: str = ""


class StoredItem(BaseModel):
    """数据库中的一条快照/历史记录。"""

    shipment_id: str = ""
    asin: str = ""
    product_name: str = ""
    quantity: str = ""
    channel: str = ""
    tracking_numbers: str = ""
    sailing_date: str | None = None
    eta_date: str | None = None
    inspection: str = ""
    source_file: str = ""
    first_seen_at: str | None = None
    last_updated_at: str | None = None
    capture_at: str | None = None
    created_at: str | None = None
    run_id: str | None = None


class ArrivalItem(BaseModel):
    """查询结果明细：物流字段 + 计算出的到货时间（含审计信息）。"""

    asin: str = ""
    shipment_id: str = ""
    product_name: str = ""
    quantity: str = ""
    channel: str = ""
    tracking_numbers: str = ""
    sailing_date: str | None = None
    eta_date: str | None = None
    arrival_date: str | None = None
    inspection: str = ""
    source_file: str = ""
    last_updated_at: str | None = None
    run_id: str | None = None


class ArrivalPair(BaseModel):
    """对外全量同步用的一条货件到货记录。"""

    model_config = ConfigDict(populate_by_name=True)

    asin: str = Field(alias="ASIN")
    product_name: str = Field(default="", alias="品名")
    shipment_id: str
    quantity: str = Field(default="", alias="发货量")
    time: str


class ArrivalQueryResult(BaseModel):
    items: list[ArrivalItem] = Field(default_factory=list)
    total: int = 0
    arrival_offset_days: int = 0


class ExportResult(BaseModel):
    items: list[ArrivalPair] = Field(default_factory=list)
    total: int = 0
    earliest_only: bool = False
    generated_at: str = ""
    run_id: str = ""
    logic_version: str = ""


class DataRequestCreate(BaseModel):
    """一次成功的数据请求（供审计落库）。"""

    kind: str = "arrival_export"
    endpoint: str
    client_ip: str = ""
    user_agent: str = ""
    earliest_only: bool = False
    start_date: str | None = None
    end_date: str | None = None
    upcoming_only: bool = False
    total: int = 0
    status: str = "success"
    run_id: str = ""
    logic_version: str = ""


class DataRequestLog(DataRequestCreate):
    id: int = 0
    requested_at: str | None = None


class PushStats(BaseModel):
    inserted: int = 0
    updated: int = 0
    rejected: int = 0


class PushOutcome(BaseModel):
    """推送结果。`status` 与 `rejected` 让"失败"永远看得见。"""

    push_id: str
    source: str
    duplicated: bool = False
    status: str = ""
    accepted: int = 0
    inserted: int = 0
    updated: int = 0
    rejected: list[RejectedRecord] = Field(default_factory=list)
    run_id: str = ""
    logic_version: str = ""


class ImportFileResult(BaseModel):
    file: str
    rows: int = 0
    inserted: int = 0
    updated: int = 0
    skipped: int = 0
    status: str = ""
    error: str | None = None
    warnings: list[str] = Field(default_factory=list)
    export_time: str | None = None


class ImportBatchResult(BaseModel):
    batch_id: str
    import_batch_id: int | None = None
    directory: str = ""
    status: str = ""
    files: int = 0
    total_rows: int = 0
    inserted: int = 0
    updated: int = 0
    skipped: int = 0
    dry_run: bool = False
    run_id: str = ""
    logic_version: str = ""
    per_file: list[ImportFileResult] = Field(default_factory=list)


class ImportBatch(BaseModel):
    id: int = 0
    kind: str = ""
    batch_id: str | None = None
    source: str | None = None
    started_at: str | None = None
    finished_at: str | None = None
    status: str = ""
    total: int = 0
    inserted: int = 0
    updated: int = 0
    skipped: int = 0
    error: str | None = None
    run_id: str | None = None
    logic_version: str | None = None


class PushBatch(BaseModel):
    id: int = 0
    push_id: str = ""
    source: str = ""
    received_at: str | None = None
    total: int = 0
    accepted: int = 0
    inserted: int = 0
    updated: int = 0
    rejected: int = 0
    status: str = ""
    run_id: str | None = None
    logic_version: str | None = None


class Counts(BaseModel):
    total_file_rows: int = 0
    total_records: int = 0
    records_with_eta: int = 0
    distinct_asins: int = 0


class Summary(BaseModel):
    total_file_rows: int = 0
    total_records: int = 0
    records_with_eta: int = 0
    distinct_asins: int = 0
    arrival_offset_days: int = 0
    schema_version: int = 0
    logic_version: str = ""
    last_import: ImportBatch | None = None
    last_push: PushBatch | None = None
    last_data_request: DataRequestLog | None = None


class BatchPage(BaseModel):
    items: list[dict[str, Any]] = Field(default_factory=list)
    total: int = 0
    page: int = 1
    page_size: int = 50


class RecordsPage(BaseModel):
    items: list[ArrivalItem] = Field(default_factory=list)
    total: int = 0
    page: int = 1
    page_size: int = 50


class BitableField(BaseModel):
    """飞书多维表格字段元数据。"""

    field_name: str
    field_type: int = 0
    ui_type: str = ""
    property: dict[str, Any] = Field(default_factory=dict)
    field_order: int = 0


class BitableRecord(BaseModel):
    """飞书多维表格原始记录（不丢字段、不改值）。"""

    record_id: str
    fields: dict[str, Any] = Field(default_factory=dict)
    raw: dict[str, Any] = Field(default_factory=dict)


class CostRecordItem(BaseModel):
    record_id: str
    fields: dict[str, Any] = Field(default_factory=dict)
    normalized_fields: dict[str, Any] = Field(
        default_factory=dict,
        description="按稳定业务字段名返回的成本与包装参数，原值类型不变",
    )
    first_seen_at: str | None = None
    last_updated_at: str | None = None
    synced_at: str | None = None


class CostQuery(BaseModel):
    filters: dict[str, str] = Field(default_factory=dict)
    match_mode: str = "contains"
    page: int = 1
    page_size: int = 50


class CostPage(BaseModel):
    items: list[CostRecordItem] = Field(default_factory=list)
    total: int = 0
    page: int = 1
    page_size: int = 50
    filters: dict[str, str] = Field(default_factory=dict)
    match_mode: str = "contains"


class CostSyncRun(BaseModel):
    id: int = 0
    trigger_type: str = "scheduled"
    status: str = ""
    started_at: str | None = None
    finished_at: str | None = None
    source_total: int = 0
    stored_total: int = 0
    inserted: int = 0
    updated: int = 0
    unchanged: int = 0
    removed: int = 0
    error: str | None = None
    run_id: str = ""


class CostSyncResult(BaseModel):
    status: str = ""
    trigger_type: str = "manual"
    source_total: int = 0
    stored_total: int = 0
    inserted: int = 0
    updated: int = 0
    unchanged: int = 0
    removed: int = 0
    started_at: str | None = None
    finished_at: str | None = None
    run_id: str = ""


class CostMeta(BaseModel):
    fields: list[BitableField] = Field(default_factory=list)
    total_records: int = 0
    last_sync: CostSyncRun | None = None
    sync_enabled: bool = False
    sync_configured: bool = False
    interval_minutes: int = 60
    next_sync_at: str | None = None
