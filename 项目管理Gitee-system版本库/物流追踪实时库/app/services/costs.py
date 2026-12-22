"""飞书成本表同步、动态字段筛选与元数据。"""

from __future__ import annotations

import threading
from collections.abc import Mapping
from typing import Any

from app.clients.feishu import FeishuBitableClient, FeishuClientConfig
from app.config import Settings
from app.exceptions import InvalidInputError
from app.logging_setup import get_logger, new_run_id
from app.models.entities import (
    CostMeta,
    CostPage,
    CostQuery,
    CostSyncResult,
)
from app.services.ports import Repository

logger = get_logger("logistics.costs")

_PRODUCT_ALIASES = {
    "品名",
    "商品名称",
    "产品名称",
    "productname",
    "product",
    "name",
}
_SKU_ALIASES = {
    "sku",
    "×sku",
    "商品sku",
    "产品sku",
    "sellersku",
}
_MAX_PAGE_SIZE = 500
_COST_OUTPUT_ALIASES: dict[str, tuple[str, ...]] = {
    "采购成本": ("采购成本", "采购总成本"),
    "包装规格长": ("包装规格长",),
    "包装规格宽": ("包装规格宽",),
    "包装规格高": ("包装规格高",),
    "单箱重量": ("单箱重量",),
    "单箱计重单位": ("单箱计重单位", "单箱重量单位"),
    "单箱数量": ("单箱数量", "单箱数量(pcs)", "单箱数量（pcs）"),
}


def _normalized_name(value: str) -> str:
    return (
        value.strip()
        .casefold()
        .replace("_", "")
        .replace("-", "")
        .replace(" ", "")
    )


def normalize_cost_fields(fields: Mapping[str, Any]) -> dict[str, Any]:
    """按稳定业务名投影成本与包装参数，保持飞书原值类型。"""
    normalized: dict[str, Any] = {}
    for output_name, aliases in _COST_OUTPUT_ALIASES.items():
        normalized[output_name] = next(
            (fields[alias] for alias in aliases if alias in fields),
            None,
        )
    return normalized


class CostService:
    def __init__(
        self,
        repository: Repository,
        *,
        settings: Settings,
        client: FeishuBitableClient | None = None,
    ) -> None:
        self._repo = repository
        self._settings = settings
        self._client = client
        self._sync_lock = threading.Lock()

    def _make_client(self) -> FeishuBitableClient:
        if self._client is not None:
            return self._client
        if not self._settings.feishu_sync_configured:
            raise InvalidInputError("未配置飞书 App ID、Secret、多维表格 Token 或 Table ID")
        self._client = FeishuBitableClient(
            FeishuClientConfig(
                app_id=self._settings.feishu_app_id,
                app_secret=self._settings.feishu_app_secret_value,
                app_token=self._settings.feishu_bitable_app_token,
                table_id=self._settings.feishu_bitable_table_id,
                view_id=self._settings.feishu_bitable_view_id,
                page_size=self._settings.feishu_page_size,
                timeout_seconds=self._settings.feishu_request_timeout_seconds,
            )
        )
        return self._client

    def sync(self, *, trigger_type: str = "manual", run_id: str | None = None) -> CostSyncResult:
        actual_run_id = run_id or new_run_id()
        with self._sync_lock:
            logger.info("开始同步飞书成本表：trigger=%s", trigger_type)
            try:
                snapshot = self._make_client().fetch_snapshot()
                result = self._repo.sync_cost_snapshot(
                    snapshot.fields,
                    snapshot.records,
                    trigger_type=trigger_type,
                    run_id=actual_run_id,
                )
            except Exception as exc:
                try:
                    self._repo.record_cost_sync_failure(
                        trigger_type=trigger_type,
                        run_id=actual_run_id,
                        error=str(exc),
                    )
                except Exception:
                    logger.error("记录飞书同步失败状态时再次出错", exc_info=True)
                logger.error("飞书成本表同步失败：%s", exc, exc_info=True)
                raise
        logger.info(
            "飞书成本表同步完成：来源=%d 新增=%d 更新=%d 未变=%d 删除=%d",
            result.source_total,
            result.inserted,
            result.updated,
            result.unchanged,
            result.removed,
        )
        return result

    def query(self, filters: Mapping[str, Any] | None = None, *, match_mode: str = "contains",
              page: int = 1, page_size: int = 50) -> CostPage:
        safe_page = max(int(page), 1)
        safe_size = min(max(int(page_size), 1), _MAX_PAGE_SIZE)
        safe_mode = (match_mode or "contains").strip().lower()
        if safe_mode not in {"contains", "exact"}:
            raise InvalidInputError("match_mode 只能是 contains 或 exact")
        resolved = self._resolve_filters(filters or {})
        result = self._repo.query_costs(
            CostQuery(
                filters=resolved,
                match_mode=safe_mode,
                page=safe_page,
                page_size=safe_size,
            )
        )
        return result.model_copy(
            update={
                "items": [
                    item.model_copy(
                        update={"normalized_fields": normalize_cost_fields(item.fields)}
                    )
                    for item in result.items
                ]
            }
        )

    def meta(self) -> CostMeta:
        return CostMeta(
            fields=self._repo.cost_fields(),
            total_records=self._repo.cost_record_count(),
            last_sync=self._repo.last_cost_sync(),
            sync_enabled=self._settings.feishu_sync_enabled,
            sync_configured=self._settings.feishu_sync_configured,
            interval_minutes=self._settings.feishu_sync_interval_minutes,
            next_sync_at=self._repo.get_meta("cost_next_sync_at"),
        )

    def _resolve_filters(self, filters: Mapping[str, Any]) -> dict[str, str]:
        available = self._repo.cost_fields()
        field_names = [field.field_name for field in available]
        if not field_names:
            return {
                str(key): str(value).strip()
                for key, value in filters.items()
                if str(value or "").strip()
            }
        by_normalized = {_normalized_name(name): name for name in field_names}
        product_field = self._alias_field(by_normalized, _PRODUCT_ALIASES)
        sku_field = self._alias_field(by_normalized, _SKU_ALIASES)
        resolved: dict[str, str] = {}
        for raw_key, raw_value in filters.items():
            value = str(raw_value or "").strip()
            if not value:
                continue
            key = str(raw_key or "").strip()
            normalized = _normalized_name(key)
            if normalized in {"productname", "name", "品名", "商品名称", "产品名称"}:
                if not product_field:
                    raise InvalidInputError("成本表中未识别到品名字段")
                resolved[product_field] = value
            elif normalized in {"sku", "×sku", "商品sku", "产品sku", "sellersku"}:
                if not sku_field:
                    raise InvalidInputError("成本表中未识别到 SKU 字段")
                resolved[sku_field] = value
            elif key in field_names:
                resolved[key] = value
            else:
                matched = by_normalized.get(normalized)
                if matched:
                    resolved[matched] = value
                else:
                    raise InvalidInputError(f"成本表不存在字段：{key[:100]}")
        return resolved

    @staticmethod
    def _alias_field(
        by_normalized: dict[str, str], aliases: set[str]
    ) -> str | None:
        for alias in aliases:
            matched = by_normalized.get(_normalized_name(alias))
            if matched:
                return matched
        for normalized, original in by_normalized.items():
            if normalized in {_normalized_name(alias) for alias in aliases}:
                return original
        return None


__all__ = ["CostService", "normalize_cost_fields"]
