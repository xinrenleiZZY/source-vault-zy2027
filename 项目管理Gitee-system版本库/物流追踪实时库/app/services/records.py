"""物流表原始数据查询、数据概览、批次记录查询。"""

from __future__ import annotations

from typing import Any

from app.constants import LOGIC_VERSION
from app.dates import DateParseError, to_iso
from app.exceptions import InvalidInputError
from app.logging_setup import get_logger
from app.models.entities import (
    BatchPage,
    DataRequestCreate,
    HistoryQuery,
    RecordsFilter,
    RecordsPage,
    Summary,
)
from app.services.arrival import ArrivalService, to_arrival_item
from app.services.ports import Repository

_MAX_PAGE_SIZE = 500
logger = get_logger("logistics.records")


class RecordsService:
    def __init__(
        self,
        repository: Repository,
        *,
        arrival: ArrivalService,
        schema_version: int,
        max_page_size: int = _MAX_PAGE_SIZE,
    ) -> None:
        self._repo = repository
        self._arrival = arrival
        self._schema_version = schema_version
        self._max_page_size = max_page_size

    @property
    def logic_version(self) -> str:
        return LOGIC_VERSION

    def summary(self) -> Summary:
        counts = self._repo.counts()
        return Summary(
            total_file_rows=counts.total_file_rows,
            total_records=counts.total_records,
            records_with_eta=counts.records_with_eta,
            distinct_asins=counts.distinct_asins,
            arrival_offset_days=self._arrival.offset_days,
            schema_version=self._schema_version,
            logic_version=LOGIC_VERSION,
            last_import=self._repo.last_import_batch(),
            last_push=self._repo.last_push_batch(),
            last_data_request=self._repo.last_data_request(),
        )

    def import_batches(self, *, page: int = 1, page_size: int = 50) -> BatchPage:
        safe_page, safe_size = self._page(page, page_size)
        items, total = self._repo.list_import_batches(page=safe_page, page_size=safe_size)
        return BatchPage(
            items=[item.model_dump() for item in items],
            total=total,
            page=safe_page,
            page_size=safe_size,
        )

    def push_batches(self, *, page: int = 1, page_size: int = 50) -> BatchPage:
        safe_page, safe_size = self._page(page, page_size)
        items, total = self._repo.list_push_batches(page=safe_page, page_size=safe_size)
        return BatchPage(
            items=[item.model_dump() for item in items],
            total=total,
            page=safe_page,
            page_size=safe_size,
        )

    def record_data_request(self, request: DataRequestCreate) -> int:
        request_id = self._repo.record_data_request(request)
        logger.info(
            "数据请求完成：kind=%s endpoint=%s client=%s total=%d request_log_id=%d",
            request.kind,
            request.endpoint,
            request.client_ip or "-",
            request.total,
            request_id,
        )
        return request_id

    def data_requests(self, *, page: int = 1, page_size: int = 50) -> BatchPage:
        safe_page, safe_size = self._page(page, page_size)
        items, total = self._repo.list_data_requests(
            page=safe_page, page_size=safe_size
        )
        return BatchPage(
            items=[item.model_dump() for item in items],
            total=total,
            page=safe_page,
            page_size=safe_size,
        )

    def query(self, filters: RecordsFilter) -> RecordsPage:
        safe_page, safe_size = self._page(filters.page, filters.page_size)
        conditions, params = self._conditions(filters)
        rows, total = self._repo.query_history(
            HistoryQuery(
                conditions=conditions, params=params, page=safe_page, page_size=safe_size
            )
        )
        items = [to_arrival_item(row, self._arrival.offset_days) for row in rows]
        return RecordsPage(items=items, total=total, page=safe_page, page_size=safe_size)

    def _page(self, page: int, page_size: int) -> tuple[int, int]:
        return max(int(page), 1), min(max(int(page_size), 1), self._max_page_size)

    @staticmethod
    def _conditions(filters: RecordsFilter) -> tuple[list[str], list[Any]]:
        conditions: list[str] = []
        params: list[Any] = []
        asin_text = str(filters.asin or "").strip().upper()
        if asin_text:
            conditions.append("asin = ?")
            params.append(asin_text)
        shipment_text = str(filters.shipment_id or "").strip()
        if shipment_text:
            conditions.append("shipment_id LIKE ?")
            params.append(f"%{shipment_text}%")
        keyword_text = str(filters.keyword or "").strip()
        if keyword_text:
            like = f"%{keyword_text}%"
            conditions.append(
                "(product_name LIKE ? OR channel LIKE ? OR tracking_numbers LIKE ? OR shipment_id LIKE ?)"
            )
            params.extend([like, like, like, like])
        if filters.has_eta is True:
            conditions.append("eta_date IS NOT NULL AND eta_date <> ''")
        elif filters.has_eta is False:
            conditions.append("(eta_date IS NULL OR eta_date = '')")
        for value, operator in ((filters.eta_from, ">="), (filters.eta_to, "<=")):
            text = str(value or "").strip()
            if not text:
                continue
            try:
                conditions.append(f"eta_date {operator} ?")
                params.append(to_iso(text))
            except DateParseError as exc:
                raise InvalidInputError(f"日期参数无法解析：{text[:32]}") from exc
        source_text = str(filters.source_file or "").strip()
        if source_text:
            conditions.append("source_file LIKE ?")
            params.append(f"%{source_text}%")
        return conditions, params

__all__ = ["RecordsService"]
