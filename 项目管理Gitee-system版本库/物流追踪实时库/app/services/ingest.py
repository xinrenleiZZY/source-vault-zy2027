"""入库用例：JSON 推送与 Excel 一次性导入。

本模块承载三条 P0 修复：
1. 整批全部被拒 → 抛 `AllRecordsRejectedError`（HTTP 422、非 0 错误码），**禁止报成功**；
2. 导入批次状态按实际结果落库（success/partial/failed），失败原因写入 `error` 并落日志；
3. 日期"缺失"与"解析失败"分离——缺失允许为空，解析失败进 `rejected` 并告警。
"""

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from app.clients.excel import ExcelReadError, ExcelWorkbookReader
from app.config import Settings
from app.constants import (
    LOGIC_VERSION,
    STATUS_FAILED,
    STATUS_PARTIAL,
    STATUS_SUCCESS,
)
from app.dates import DateParseError, to_iso
from app.exceptions import AllRecordsRejectedError, InvalidInputError
from app.logging_setup import get_logger
from app.models.entities import (
    ImportBatchFinish,
    ImportBatchResult,
    ImportBatchStart,
    ImportFileResult,
    IngestCounts,
    NormalizedRecord,
    PushApplyRequest,
    PushOutcome,
    RejectedRecord,
)
from app.models.requests import PushBatchRequest, normalize_asin
from app.services.ports import Repository

logger = get_logger("logistics.ingest")


class IngestService:
    def __init__(
        self,
        repository: Repository,
        *,
        settings: Settings,
        reader: ExcelWorkbookReader | None = None,
    ) -> None:
        self._repo = repository
        self._settings = settings
        self._reader = reader or ExcelWorkbookReader()

    # ------------------------------------------------------------ JSON 推送
    def ingest_push(
        self, request: PushBatchRequest, *, run_id: str, dry_run: bool = False
    ) -> PushOutcome:
        anchor = self._anchor(request.data_date)
        source = request.source.strip()
        push_id = (request.push_id or "").strip() or uuid.uuid4().hex
        capture_at = dt.datetime.now().astimezone().isoformat(timespec="seconds")

        if not dry_run:
            previous = self._repo.find_push(source, push_id)
            if previous is not None:
                logger.info(
                    "重复推送按幂等忽略：source=%s push_id=%s 首次入库=%s",
                    source,
                    push_id,
                    previous.received_at,
                )
                return PushOutcome(
                    push_id=push_id,
                    source=source,
                    duplicated=True,
                    status=previous.status,
                    accepted=0,
                    inserted=0,
                    updated=0,
                    rejected=[],
                    run_id=run_id,
                    logic_version=LOGIC_VERSION,
                )

        normalized, rejected = self.normalize_many(
            [record.raw_fields() for record in request.records], anchor=anchor
        )

        if not normalized:
            detail = {
                "push_id": push_id,
                "source": source,
                "total": len(request.records),
                "rejected": [item.model_dump() for item in rejected],
                "run_id": run_id,
            }
            logger.error(
                "推送批次全部被拒：source=%s push_id=%s 共 %d 条，原因示例=%s",
                source,
                push_id,
                len(rejected),
                rejected[0].reason if rejected else "无",
            )
            if not dry_run:
                # 记录失败批次（status=rejected），但允许同 push_id 修正后重推
                self._repo.apply_push(
                    PushApplyRequest(
                        source=source,
                        push_id=push_id,
                        table_name=request.table_name,
                        records=[],
                        rejected=len(rejected),
                        total=len(request.records),
                        capture_at=capture_at,
                        run_id=run_id,
                        logic_version=LOGIC_VERSION,
                    )
                )
            raise AllRecordsRejectedError(
                f"本批 {len(request.records)} 条记录全部被拒绝，未入库任何数据", details=detail
            )

        if dry_run:
            logger.info(
                "dry-run：推送校验通过 source=%s push_id=%s 可入库=%d 拒绝=%d",
                source,
                push_id,
                len(normalized),
                len(rejected),
            )
            return PushOutcome(
                push_id=push_id,
                source=source,
                duplicated=False,
                status="dry-run",
                accepted=len(normalized),
                inserted=0,
                updated=0,
                rejected=rejected,
                run_id=run_id,
                logic_version=LOGIC_VERSION,
            )

        try:
            applied = self._repo.apply_push(
                PushApplyRequest(
                    source=source,
                    push_id=push_id,
                    table_name=request.table_name,
                    records=normalized,
                    rejected=len(rejected),
                    total=len(request.records),
                    capture_at=capture_at,
                    run_id=run_id,
                    logic_version=LOGIC_VERSION,
                )
            )
        except Exception as exc:
            if exc.__class__.__name__ == "IntegrityError":
                logger.warning("并发重复推送，按幂等返回：source=%s push_id=%s", source, push_id)
                return PushOutcome(
                    push_id=push_id,
                    source=source,
                    duplicated=True,
                    status=STATUS_SUCCESS,
                    run_id=run_id,
                    logic_version=LOGIC_VERSION,
                )
            raise

        return PushOutcome(
            push_id=push_id,
            source=source,
            duplicated=applied.duplicated,
            status=applied.status,
            accepted=applied.counts.inserted + applied.counts.updated,
            inserted=applied.counts.inserted,
            updated=applied.counts.updated,
            rejected=rejected,
            run_id=run_id,
            logic_version=LOGIC_VERSION,
        )

    # ------------------------------------------------------- Excel 一次性导入
    def ingest_directory(
        self,
        directory: Path,
        *,
        run_id: str,
        reset: bool = False,
        dry_run: bool = False,
        data_date: str | None = None,
    ) -> ImportBatchResult:
        if not directory.exists() or not directory.is_dir():
            raise InvalidInputError(f"导入目录不存在：{directory}")
        if reset and dry_run:
            logger.warning("--dry-run 与 --reset 同时指定：dry-run 优先，不会清空任何数据")

        files = sorted(
            (path for path in directory.glob("*.xlsx") if not path.name.startswith("~$")),
            key=lambda path: (self._reader.file_timestamp(path), path.name),
        )
        batch_id = f"excel-{dt.datetime.now():%Y%m%d_%H%M%S}"
        batch_row_id: int | None = None
        if not dry_run:
            if reset:
                logger.warning("执行 --reset：清空快照表、历史表与批次记录")
                self._repo.reset_all()
            batch_row_id = self._repo.begin_import_batch(
                ImportBatchStart(
                    batch_id=batch_id,
                    directory=str(directory),
                    run_id=run_id,
                    logic_version=LOGIC_VERSION,
                )
            )

        results: list[ImportFileResult] = []
        totals = IngestCounts()
        warning_count = 0
        errors: list[str] = []
        anchor_override = self._anchor(data_date)

        interrupted = False
        for path in files:
            try:
                file_result = self._ingest_file(
                    path, run_id=run_id, dry_run=dry_run, anchor_override=anchor_override
                )
            except KeyboardInterrupt:  # 长任务优雅退出：已完成的文件都已提交，账目照实记
                interrupted = True
                logger.warning("导入被用户中断，已完成的文件保持已提交状态")
                break
            results.append(file_result)
            totals.inserted += file_result.inserted
            totals.updated += file_result.updated
            totals.skipped += file_result.skipped
            warning_count += len(file_result.warnings)
            if file_result.error:
                errors.append(f"{file_result.file}: {file_result.error}")
        if interrupted:
            errors.append("用户中断：剩余文件未处理")

        status = (
            STATUS_PARTIAL
            if interrupted and results
            else self._overall_status(results, files_found=len(files))
        )
        if not files:
            errors.append("目录下没有可导入的 .xlsx 文件")
        error_text = " | ".join(errors)[:2000] or None

        if batch_row_id is not None:
            self._repo.finish_import_batch(
                batch_row_id,
                ImportBatchFinish(
                    status=status,
                    total=sum(item.rows for item in results),
                    inserted=totals.inserted,
                    updated=totals.updated,
                    skipped=totals.skipped,
                    warnings=warning_count,
                    error=error_text,
                ),
            )

        if status != STATUS_SUCCESS:
            logger.error(
                "导入批次结束但未完全成功：batch=%s status=%s 文件=%d 告警=%d 错误=%s",
                batch_id,
                status,
                len(files),
                warning_count,
                error_text,
            )
        else:
            logger.info("导入完成：batch=%s 文件=%d 行=%d", batch_id, len(files), sum(i.rows for i in results))

        return ImportBatchResult(
            batch_id=batch_id,
            import_batch_id=batch_row_id,
            directory=str(directory),
            status=status,
            files=len(files),
            total_rows=sum(item.rows for item in results),
            inserted=totals.inserted,
            updated=totals.updated,
            skipped=totals.skipped,
            dry_run=dry_run,
            run_id=run_id,
            logic_version=LOGIC_VERSION,
            per_file=results,
        )

    def _ingest_file(
        self,
        path: Path,
        *,
        run_id: str,
        dry_run: bool,
        anchor_override: dt.date | None,
    ) -> ImportFileResult:
        export_time = self._reader.file_timestamp(path)
        anchor = anchor_override or export_time.date()
        try:
            sheet = self._reader.read(path)
        except ExcelReadError as exc:
            logger.error("Excel 读取失败：file=%s 原因=%s", path.name, exc, exc_info=True)
            return ImportFileResult(
                file=path.name,
                status=STATUS_FAILED,
                error=str(exc),
                export_time=export_time.strftime("%Y-%m-%d %H:%M:%S"),
            )

        normalized, rejected = self.normalize_many(sheet.rows, anchor=anchor)
        warnings = list(sheet.warnings)
        if rejected:
            reasons = "；".join(f"第{item.index + 1}行:{item.reason}" for item in rejected[:5])
            warnings.append(f"{len(rejected)} 行因字段问题被拒绝（{reasons}）")

        if not normalized:
            message = "没有可入库的数据行（表头缺列或全部被拒）"
            logger.error("文件无可入库数据：file=%s 告警=%s", path.name, warnings, exc_info=False)
            return ImportFileResult(
                file=path.name,
                rows=len(sheet.rows),
                skipped=len(rejected),
                status=STATUS_FAILED,
                error=message,
                warnings=warnings,
                export_time=export_time.strftime("%Y-%m-%d %H:%M:%S"),
            )

        counts = IngestCounts()
        if not dry_run:
            counts = self._repo.upsert_records(
                normalized,
                source_file=path.name,
                capture_at=export_time.astimezone().isoformat(timespec="seconds"),
                run_id=run_id,
            )
        else:
            logger.info("dry-run：file=%s 可入库=%d 拒绝=%d", path.name, len(normalized), len(rejected))

        return ImportFileResult(
            file=path.name,
            rows=len(sheet.rows),
            inserted=counts.inserted,
            updated=counts.updated,
            skipped=len(rejected),
            status=STATUS_SUCCESS if not warnings else STATUS_PARTIAL,
            warnings=warnings,
            export_time=export_time.strftime("%Y-%m-%d %H:%M:%S"),
        )

    @staticmethod
    def _overall_status(results: Sequence[ImportFileResult], *, files_found: int) -> str:
        if not files_found:
            return STATUS_FAILED
        failed = [item for item in results if item.status == STATUS_FAILED]
        if failed and len(failed) == len(results):
            return STATUS_FAILED
        if failed or any(item.warnings for item in results):
            return STATUS_PARTIAL
        return STATUS_SUCCESS

    # -------------------------------------------------------------- 归一化
    def normalize_many(
        self, raw_records: Sequence[dict[str, Any]], *, anchor: dt.date | None
    ) -> tuple[list[NormalizedRecord], list[RejectedRecord]]:
        """逐条归一化。返回 (可入库记录, 被拒记录)，被拒记录必须带原因。"""
        normalized: list[NormalizedRecord] = []
        rejected: list[RejectedRecord] = []
        for index, raw in enumerate(raw_records):
            record, reason = self.normalize_one(raw, anchor=anchor)
            if record is None:
                rejected.append(RejectedRecord(index=index, reason=reason or "记录不合法"))
            else:
                normalized.append(record)
        return normalized, rejected

    def normalize_one(
        self, raw: dict[str, Any], *, anchor: dt.date | None
    ) -> tuple[NormalizedRecord | None, str | None]:
        shipment_id = str(raw.get("shipment_id") or "").strip()
        if not shipment_id:
            return None, "缺少货件单号"
        asin_raw = raw.get("asin")
        if asin_raw is None or not str(asin_raw).strip():
            return None, "缺少 ASIN"
        asin = normalize_asin(asin_raw)

        dates: dict[str, str | None] = {}
        for field_name in ("sailing_date", "eta_date"):
            try:
                dates[field_name] = to_iso(raw.get(field_name), anchor)
            except DateParseError as exc:
                return None, f"{field_name} 无法解析：{exc}"

        return (
            NormalizedRecord(
                shipment_id=shipment_id,
                asin=asin,
                product_name=str(raw.get("product_name") or "").strip(),
                quantity=str(raw.get("quantity") or "").strip(),
                channel=str(raw.get("channel") or "").strip(),
                tracking_numbers=str(raw.get("tracking_numbers") or "").strip(),
                sailing_date=dates["sailing_date"],
                eta_date=dates["eta_date"],
                inspection=str(raw.get("inspection") or "").strip(),
            ),
            None,
        )

    @staticmethod
    def _anchor(value: object) -> dt.date | None:
        if value is None or (isinstance(value, str) and not value.strip()):
            return None
        try:
            parsed = to_iso(value)  # type: ignore[arg-type]
        except DateParseError as exc:
            raise InvalidInputError(f"data_date 格式应为 YYYY-MM-DD：{exc}") from exc
        return dt.date.fromisoformat(parsed) if parsed else None


__all__ = ["IngestService"]
