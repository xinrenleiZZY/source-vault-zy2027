#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""按「已下单」月份清理历史采购记录。

规则：
1. 只删除「已下单」有值、且该值所属月份早于当月的**整条记录**；
2. 「已下单」为空的记录一律保留（在途数据，不参与清理）；
3. 删除前先把待删记录完整落盘备份（JSON），删除后不可恢复；
4. 删除完成后在群里发一条纯文本通知（不 @ 人）。
"""
import datetime
import json
import logging
import pathlib
import time

log = logging.getLogger("proc-reminder")

BATCH_SIZE = 100          # 单次批量删除条数（飞书上限 500，留余量）
BATCH_INTERVAL = 0.5      # 批次间隔秒数，避免触发写接口限流


def month_of(value):
    """把多维表日期值解析成 (年, 月)；空值或无法解析返回 None。"""
    if value in (None, "", [], {}):
        return None
    ts = value
    if isinstance(ts, str):
        text = ts.strip()
        if not text:
            return None
        try:
            ts = float(text)
        except ValueError:
            try:
                day = datetime.date.fromisoformat(text[:10])
            except ValueError:
                return None
            return (day.year, day.month)
    if isinstance(ts, bool) or not isinstance(ts, (int, float)):
        return None
    seconds = ts / 1000 if abs(ts) > 10 ** 11 else ts
    try:
        day = datetime.datetime.fromtimestamp(seconds)
    except (OverflowError, OSError, ValueError):
        return None
    return (day.year, day.month)


def collect_expired(records, field, today):
    """挑出「已下单」月份早于 today 所在月份的记录；已下单为空的不挑。"""
    current = (today.year, today.month)
    expired = []
    for rec in records:
        ym = month_of((rec.get("fields") or {}).get(field))
        if ym and ym < current:
            expired.append(rec)
    return expired


def describe(rec, field, product_field, seq_field="采购序号"):
    """单条记录的一行摘要，用于日志与预览清单。"""
    fields = rec.get("fields") or {}
    ym = month_of(fields.get(field))
    month = f"{ym[0]}-{ym[1]:02d}" if ym else "-"
    product = fields.get(product_field)
    if isinstance(product, list):
        product = "".join(str(p.get("text", "")) if isinstance(p, dict) else str(p)
                          for p in product)
    return f"已下单={month} 序号={fields.get(seq_field, '')} 产品名={product or ''}"


def write_backup(records, backup_dir, field, product_field, now=None):
    """把待删记录完整落盘备份，返回备份文件路径。"""
    now = now or datetime.datetime.now()
    folder = pathlib.Path(backup_dir)
    if not folder.is_absolute():
        folder = pathlib.Path(__file__).resolve().parent / folder
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"deleted_{now.strftime('%Y%m%d_%H%M%S')}.json"
    payload = {
        "deleted_at": now.isoformat(timespec="seconds"),
        "count": len(records),
        "field": field,
        "records": [{"record_id": rec.get("record_id"),
                     "summary": describe(rec, field, product_field),
                     "fields": rec.get("fields") or {}} for rec in records],
    }
    with open(path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    return path


def delete_records(client, app_token, table_id, record_ids):
    """分批调用飞书 batch_delete 删除记录，返回已删除条数。"""
    deleted = 0
    for start in range(0, len(record_ids), BATCH_SIZE):
        chunk = record_ids[start:start + BATCH_SIZE]
        client.delete_bitable_records(app_token, table_id, chunk)
        deleted += len(chunk)
        log.info("  已删除 %d/%d 条", deleted, len(record_ids))
        if start + BATCH_SIZE < len(record_ids):
            time.sleep(BATCH_INTERVAL)
    return deleted


def notify(client, cfg, text):
    """群发一条纯文本通知（受 feishu.enabled 控制，不 @ 任何人）。"""
    if not cfg["feishu"].get("enabled", True):
        log.info("[已关闭发送 enabled=False] 清理通知：%s", text)
        return
    client.send_text(cfg["feishu"]["group_chat_id"], "chat_id", text)


def run_cleanup(cfg, client, records, meta, preview=False):
    """执行一次历史数据清理并返回结果摘要；preview=True 只打印清单不动数据。"""
    opt = cfg.get("clean_ordered", {})
    field = cfg["fields"].get("ordered_field", "已下单")
    product_field = cfg["fields"].get("product_field", "产品名")
    seq_field = cfg["fields"].get("seq_field", "采购序号")
    today = datetime.date.today()

    expired = collect_expired(records, field, today)
    log.info("已下单清理：共 %d 条记录，待清理 %d 条（保留 %d-%02d 及以后的已下单记录）",
             len(records), len(expired), today.year, today.month)
    for i, rec in enumerate(expired, 1):
        log.info("  [待删 %d] %s", i, describe(rec, field, product_field, seq_field))

    result = {"count": len(expired), "deleted": 0, "backup": None, "preview": preview}
    if not expired:
        log.info("已下单清理：没有需要清理的历史记录")
        return result
    if preview:
        log.info("preview 模式：仅打印清单，未备份、未删除")
        return result

    backup = write_backup(expired, opt.get("backup_dir", "backup"), field, product_field)
    log.info("备份完成：%s（%d 条）", backup, len(expired))
    result["backup"] = str(backup)

    ids = [rec.get("record_id") for rec in expired if rec.get("record_id")]
    result["deleted"] = delete_records(client, meta["app_token"], meta["table_id"], ids)

    template = opt.get("notice_text") or (
        "产品采购进度表：已清理本月之前的历史采购数据 {count} 条，"
        "保留 {month} 月的数据")
    text = template.format(count=result["deleted"], month=today.month)
    try:
        notify(client, cfg, text)
    except Exception as exc:  # noqa: BLE001
        log.warning("清理通知发送失败：%s", exc)
    return result
