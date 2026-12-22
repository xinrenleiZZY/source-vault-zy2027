"""API 请求模型与校验"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

ASIN_RE = re.compile(r"^B[0-9A-Z]{9}$")


def normalize_asin(value: str) -> str:
    text = str(value or "").strip().upper()
    if not ASIN_RE.fullmatch(text):
        raise ValueError(f"ASIN 格式不正确: {value!r}（应为 10 位 B 开头）")
    return text


class AllocateRequest(BaseModel):
    """预分配请求：为每个 ASIN 从最新未使用池分配一个 UPC"""

    asins: List[str] = Field(min_length=1, max_length=200)

    @field_validator("asins")
    @classmethod
    def _norm_asins(cls, value: List[str]) -> List[str]:
        seen = set()
        out = []
        for raw in value:
            text = normalize_asin(raw)
            if text in seen:
                continue
            seen.add(text)
            out.append(text)
        if not out:
            raise ValueError("asins 不能为空")
        return out


class AuditRequest(BaseModel):
    """审核请求

    兼容两种格式：
    - 单组（原有）：pass_token + asin + upc + usage_result
    - 批量（新增）：items = [{pass_token, asin, upc, usage_result}]，
      可选 batch_token = 分配接口返回的批次号（request_id / batch_token）
    """

    model_config = ConfigDict(extra="allow")

    pass_token: Optional[str] = None
    asin: Optional[str] = None
    upc: Optional[str] = None
    items: Optional[List["AuditItem"]] = None
    batch_token: Optional[str] = None
    # 外部回传的“UPC 使用结果”，例如 {is_used_desc: 已使用, remark: B0xxx, use_time: ...}
    usage_result: Optional[Dict[str, Any]] = None

    @field_validator("asin")
    @classmethod
    def _norm_asin(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        return normalize_asin(value)

    @field_validator("upc")
    @classmethod
    def _norm_upc(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        text = str(value or "").strip()
        if not text.isdigit() or len(text) < 8:
            raise ValueError(f"UPC 格式不正确: {value!r}")
        return text

    @field_validator("pass_token")
    @classmethod
    def _norm_token(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        return str(value).strip()


class AuditItem(BaseModel):
    """批量审核中的一组 UPC-ASIN"""

    model_config = ConfigDict(extra="allow")

    pass_token: Optional[str] = None
    asin: str
    upc: str = Field(min_length=1)
    usage_result: Optional[Dict[str, Any]] = None

    @field_validator("asin")
    @classmethod
    def _norm_asin(cls, value: str) -> str:
        return normalize_asin(value)

    @field_validator("upc")
    @classmethod
    def _norm_upc(cls, value: str) -> str:
        text = str(value or "").strip()
        if not text.isdigit() or len(text) < 8:
            raise ValueError(f"UPC 格式不正确: {value!r}")
        return text

    @field_validator("pass_token")
    @classmethod
    def _norm_token(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        return str(value).strip()


AuditRequest.model_rebuild()


class ImportErrorItem(BaseModel):
    """透明计划阶段二上传失败的一行异常 ASIN"""

    model_config = ConfigDict(extra="allow")

    asin: str = ""
    fnsku: str = ""
    gtin: str = ""
    msg: str = ""
    msku: str = ""
    row: Optional[int] = None


class ImportErrorReport(BaseModel):
    """阶段二导入失败回执 JSON（接收后直接入库）"""

    model_config = ConfigDict(extra="allow", populate_by_name=True)

    request_id: str = Field(min_length=1)
    error_list: List[ImportErrorItem] = Field(default_factory=list)
    code: Optional[int] = None
    msg: str = ""
    file_url: Optional[str] = Field(default=None, alias="fileUrl")
    succ_num: Optional[int] = None
    fail_num: Optional[int] = None
