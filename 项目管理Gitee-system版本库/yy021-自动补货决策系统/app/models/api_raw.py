# -*- coding: utf-8 -*-
"""领星/SIF API 请求原始数据归档（完整原始响应入库）

记录所有领星网页 API / MCP / SIF 请求的完整原始响应，作为数据留存与排查依据。
"""

from datetime import date, datetime

from sqlalchemy import JSON, BigInteger, Boolean, Date, DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class ApiRawResponse(Base):
    __tablename__ = "api_raw_responses"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    source: Mapped[str] = mapped_column(String(80), index=True, comment="接口/来源标识")
    asin: Mapped[str | None] = mapped_column(String(20), index=True, comment="ASIN（按ASIN调用时）")
    request_url: Mapped[str | None] = mapped_column(Text, comment="请求地址")
    request_method: Mapped[str | None] = mapped_column(String(10), comment="请求方法")
    request_params: Mapped[dict | None] = mapped_column(JSON, comment="请求参数")
    response_raw: Mapped[dict | None] = mapped_column(
        JSON(none_as_null=True), comment="完整原始响应；大正文外置到 NAS 后置空"
    )
    status_code: Mapped[int | None] = mapped_column(Integer, comment="HTTP状态码")
    error: Mapped[str | None] = mapped_column(Text, comment="错误信息")
    capture_reason: Mapped[str] = mapped_column(
        String(32), default="legacy", index=True, comment="failure/success_sample/success_full/success_metadata"
    )
    body_bytes: Mapped[int | None] = mapped_column(BigInteger, comment="原始响应规范化后字节数")
    content_hash: Mapped[str | None] = mapped_column(
        String(64), index=True, comment="请求与响应内容 SHA-256"
    )
    archive_path: Mapped[str | None] = mapped_column(Text, comment="大响应未压缩 JSON 的 NAS 完整路径")
    is_truncated: Mapped[bool] = mapped_column(
        default=False, comment="是否仅保存元数据或归档描述"
    )
    fetch_date: Mapped[date] = mapped_column(Date, index=True, comment="抓取日期")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, comment="入库时间")
