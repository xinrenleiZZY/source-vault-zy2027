"""到货时间用例：查询与全量同步。

口径唯一事实源：到货时间 = 预计到港时间 + `settings.arrival_offset_days`（由参数注入，
用例本身不读全局配置）。
"""

from __future__ import annotations

import datetime as dt

from app.constants import LOGIC_VERSION
from app.dates import arrival_date
from app.logging_setup import get_run_id
from app.models.entities import (
    ArrivalItem,
    ArrivalPair,
    ArrivalQueryResult,
    ExportResult,
    StoredItem,
)
from app.services.ports import Repository


def to_arrival_item(row: StoredItem, offset_days: int) -> ArrivalItem:
    """把一条存储记录映射成对外的到货明细（含审计字段）。"""
    return ArrivalItem(
        asin=row.asin,
        shipment_id=row.shipment_id,
        product_name=row.product_name,
        quantity=row.quantity,
        channel=row.channel,
        tracking_numbers=row.tracking_numbers,
        sailing_date=row.sailing_date,
        eta_date=row.eta_date,
        arrival_date=arrival_date(row.eta_date, offset_days),
        inspection=row.inspection,
        source_file=row.source_file,
        last_updated_at=row.last_updated_at or row.capture_at or row.created_at,
        run_id=row.run_id,
    )


class ArrivalService:
    def __init__(self, repository: Repository, *, offset_days: int) -> None:
        self._repo = repository
        self._offset_days = offset_days

    @property
    def offset_days(self) -> int:
        return self._offset_days

    def query(
        self,
        asins: list[str] | None = None,
        *,
        start_date: str | None = None,
        end_date: str | None = None,
        upcoming_only: bool = False,
        today: dt.date | None = None,
    ) -> ArrivalQueryResult:
        eta_from, eta_to = self._eta_window(
            start_date=start_date, end_date=end_date, upcoming_only=upcoming_only, today=today
        )
        rows = self._repo.query_snapshot(
            asins=list(asins or []), eta_from=eta_from, eta_to=eta_to
        )
        items = [to_arrival_item(row, self._offset_days) for row in rows]
        return ArrivalQueryResult(
            items=items, total=len(items), arrival_offset_days=self._offset_days
        )

    def export(
        self,
        *,
        earliest_only: bool = False,
        start_date: str | None = None,
        end_date: str | None = None,
        upcoming_only: bool = False,
        today: dt.date | None = None,
    ) -> ExportResult:
        result = self.query(
            None,
            start_date=start_date,
            end_date=end_date,
            upcoming_only=upcoming_only,
            today=today,
        )
        pairs: list[ArrivalPair] = []
        seen_records: set[tuple[str, str, str]] = set()
        seen_asin: set[str] = set()
        for item in result.items:
            if not item.arrival_date:
                continue
            record_key = (item.asin, item.shipment_id, item.arrival_date)
            if record_key in seen_records:
                continue
            seen_records.add(record_key)
            if earliest_only and item.asin in seen_asin:
                continue
            seen_asin.add(item.asin)
            pairs.append(
                ArrivalPair(
                    asin=item.asin,
                    product_name=item.product_name,
                    shipment_id=item.shipment_id,
                    quantity=item.quantity,
                    time=item.arrival_date,
                )
            )
        pairs.sort(key=lambda pair: (pair.asin, pair.time, pair.shipment_id))
        return ExportResult(
            items=pairs,
            total=len(pairs),
            earliest_only=earliest_only,
            generated_at=dt.datetime.now().astimezone().isoformat(timespec="seconds"),
            run_id=get_run_id(),
            logic_version=LOGIC_VERSION,
        )

    def _eta_window(
        self,
        *,
        start_date: str | None,
        end_date: str | None,
        upcoming_only: bool,
        today: dt.date | None,
    ) -> tuple[str | None, str | None]:
        """把"到货时间"窗口换算成"预计到港时间"窗口，让过滤在 SQL 里完成。"""
        offset = dt.timedelta(days=self._offset_days)
        eta_from = (dt.date.fromisoformat(start_date) - offset).isoformat() if start_date else None
        eta_to = (dt.date.fromisoformat(end_date) - offset).isoformat() if end_date else None
        if upcoming_only:
            current = (today or dt.datetime.now().astimezone().date()) - offset
            boundary = current.isoformat()
            eta_from = max(eta_from, boundary) if eta_from else boundary
        return eta_from, eta_to

__all__ = ["ArrivalService", "to_arrival_item"]
