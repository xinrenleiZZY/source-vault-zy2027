"""导出工单（导出中心）

每次在页面点「导出」提交一条工单，后台异步生成 CSV 落盘；
工单记录来源页面、筛选条件、字段、进度、行数与文件信息，供导出中心展示与下载。
"""

from datetime import datetime

from sqlalchemy import BigInteger, DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class ExportJob(Base):
    __tablename__ = "export_jobs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    job_id: Mapped[str] = mapped_column(String(32), unique=True, index=True, comment="工单号")
    source: Mapped[str] = mapped_column(String(32), comment="数据来源标识：products/calculation")
    source_label: Mapped[str] = mapped_column(String(64), comment="来源名称：产品列表/计算结果")
    source_path: Mapped[str | None] = mapped_column(String(255), comment="发起导出的页面路径")
    params_json: Mapped[str | None] = mapped_column(Text, comment="筛选条件原始参数（JSON）")
    params_summary: Mapped[str | None] = mapped_column(Text, comment="筛选条件摘要（页面展示）")
    fields_json: Mapped[str | None] = mapped_column(Text, comment="导出字段（JSON 数组）")
    status: Mapped[str] = mapped_column(String(16), default="pending", comment="pending/running/done/failed")
    progress: Mapped[int] = mapped_column(Integer, default=0, comment="进度百分比 0-100")
    stage: Mapped[str | None] = mapped_column(String(64), comment="当前阶段说明")
    total_rows: Mapped[int | None] = mapped_column(Integer, comment="导出行数")
    file_name: Mapped[str | None] = mapped_column(String(160), comment="下载文件名")
    file_path: Mapped[str | None] = mapped_column(String(255), comment="落盘路径")
    file_size: Mapped[int | None] = mapped_column(BigInteger, comment="文件字节数")
    error_message: Mapped[str | None] = mapped_column(Text, comment="失败原因")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, comment="创建时间")
    started_at: Mapped[datetime | None] = mapped_column(DateTime, comment="开始生成时间")
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, comment="完成时间")
