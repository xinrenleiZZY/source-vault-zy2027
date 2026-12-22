"""物流实时库全量货件到货记录。"""

from datetime import date, datetime

from sqlalchemy import BigInteger, Date, DateTime, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class LogisticsArrivalItem(Base):
    __tablename__ = "logistics_arrival_items"
    __table_args__ = (
        UniqueConstraint(
            "asin",
            "shipment_id",
            "arrival_date",
            name="uq_logistics_arrival_asin_shipment_date",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    asin: Mapped[str] = mapped_column(String(20), index=True, comment="ASIN")
    product_name: Mapped[str | None] = mapped_column(Text, comment="品名")
    shipment_id: Mapped[str] = mapped_column(String(128), index=True, comment="货件单号")
    quantity: Mapped[str | None] = mapped_column(String(64), comment="发货量")
    arrival_date: Mapped[date] = mapped_column(Date, index=True, comment="到货日期(time)")
    source_run_id: Mapped[str | None] = mapped_column(String(64), index=True, comment="物流库run_id")
    logic_version: Mapped[str | None] = mapped_column(String(255), comment="物流库计算口径版本")
    synced_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, comment="同步时间")
