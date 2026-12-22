#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把「产品采购进度表」增量同步到汇总表。

规则：
1. 按 `采购序号` 匹配：源表有、汇总表没有 → 新增；都有但字段不同 → 覆盖更新；
2. 只跳过两个关联字段（父记录），其余字段全写；`number_fields` 里的字段按数值写入；
3. 源表被清空的字段，汇总表也清空；源表里「除采购序号外全空」的记录被删后，汇总表对应行也删除
   （有内容的历史记录即使源表已删也保留）；
4. 汇总表末尾手动新增的纯空行，按顺序用来承载源表待同步记录；
5. preview=True 只打印清单（含待删除），不写表。
"""
import logging
import time

log = logging.getLogger("proc-reminder")

BATCH_SIZE = 100          # 单次批量新增/更新条数（飞书上限 500，留余量）
BATCH_INTERVAL = 0.5      # 批次间隔秒数，避免触发写接口限流
DEFAULT_SKIP_FIELDS = ["父记录", "父记录 (1)"]


def _is_empty(value):
    """空值判定：None / 空串 / 空列表 / 空字典。"""
    if value is None:
        return True
    if isinstance(value, str):
        return value.strip() == ""
    if isinstance(value, (list, dict)):
        return len(value) == 0
    return False


def _convert(value):
    """把读回来的字段值转成可写回格式（人员字段只留 id，富文本拼成纯文本）。"""
    if isinstance(value, list):
        if all(isinstance(v, dict) and v.get("id") for v in value):
            return [{"id": v["id"]} for v in value if v.get("id")]
        if all(isinstance(v, dict) and ("text" in v or "type" in v) for v in value):
            return "".join(str(v.get("text") or "") for v in value)
        return value
    if isinstance(value, dict):
        if "id" in value:
            return [{"id": value["id"]}]
        if "text" in value:
            return str(value.get("text") or "")
        return None
    return value


def _canon(value):
    """把字段值归一成可比较的形式（人员字段只认 id，富文本只认文本）。"""
    if _is_empty(value):
        return None
    if isinstance(value, list):
        ids = [v.get("id") for v in value if isinstance(v, dict) and v.get("id")]
        if ids:
            return ("ids", tuple(sorted(ids)))
        texts = [str(v.get("text") or "") for v in value
                 if isinstance(v, dict) and ("text" in v or "type" in v)]
        if texts and len(texts) == len(value):
            return "".join(texts)
        return tuple(str(v) for v in value)
    if isinstance(value, dict):
        if "id" in value:
            return ("ids", (value["id"],))
        return str(value.get("text") or "")
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return value


def _to_number(value):
    """把字符串数字转成 int/float，供数字类型字段写回。"""
    if isinstance(value, str):
        text = value.strip()
        try:
            return int(text) if text.lstrip("-").isdigit() else float(text)
        except ValueError:
            return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return value


def _canon_num(value):
    """数字字段的归一化："694" 与 694 视为相等。"""
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return None
        try:
            return int(text) if text.lstrip("-").isdigit() else float(text)
        except ValueError:
            return value
    return _canon(value)


def _key_of(fields, key_field):
    """取匹配键（采购序号）的文本形式；缺失返回空串。"""
    return str((fields or {}).get(key_field) or "").strip()


def _writable(fields, skip_fields, number_fields):
    """源表字段 → 可写回字段（跳过只读/关联字段与空值；数字字段转数值）。"""
    payload = {}
    for name, value in (fields or {}).items():
        if name in skip_fields or _is_empty(value):
            continue
        converted = _convert(value)
        if _is_empty(converted):
            continue
        if name in number_fields:
            converted = _to_number(converted)
        payload[name] = converted
    return payload


def _diff_fields(src_payload, dst_fields, number_fields):
    """返回与汇总表不一致的字段（规范化后比较，避免类型/头像/顺序造成假差异）。"""
    changed = {}
    for name, value in src_payload.items():
        canon = _canon_num if name in number_fields else _canon
        if canon(value) != canon(dst_fields.get(name)):
            changed[name] = value
    return changed


def _cleared_fields(dst_fields, src_fields, skip_fields, key_field):
    """汇总表有值、但源表已为空（或没返回）的字段 → 写 None 清空。"""
    cleared = {}
    for name, value in (dst_fields or {}).items():
        if name == key_field or name in skip_fields or _is_empty(value):
            continue
        if _is_empty((src_fields or {}).get(name)):
            cleared[name] = None
    return cleared


def _text_of(value):
    """把字段值取成去空白文本（用于按产品名配对）。"""
    if value is None:
        return ""
    if isinstance(value, list):
        return "".join(_text_of(v) for v in value)
    if isinstance(value, dict):
        return str(value.get("text") or "").strip()
    return str(value).strip()


def _is_blank_row(fields, skip_fields, key_field):
    """除 key 与被跳过的字段外其余全为空（汇总表里手动新增的占位空行）。"""
    for name, value in (fields or {}).items():
        if name == key_field or name in skip_fields:
            continue
        if not _is_empty(value):
            return False
    return True


def _pair_empty_rows(pending, empty_rows, skip_fields, key_field):
    """源表待同步记录按顺序填进汇总表末尾的纯空行。

    返回 (配对列表, 剩下的待同步记录, 剩下未用的空行, 末尾有内容不对齐的行)。
    不要求两边数量相等：空行先用完就用完，剩下的待同步照旧新建行。
    """
    blank, filled = [], []
    for row in empty_rows:
        if _is_blank_row(row.get("fields"), skip_fields, key_field):
            blank.append(row)
        else:
            filled.append(row)
    pairs = list(zip(pending[:len(blank)], blank, strict=False))
    return pairs, pending[len(blank):], blank[len(pairs):], filled


def _trailing_empty_rows(dst_records, key_field):
    """表末尾连续的空行（采购序号为空）；中间的空行不参与对齐。

    返回 (末尾空行列表 [保持原顺序], 中间被忽略的空行数量)。
    """
    trailing = []
    for rec in reversed(dst_records):
        if _key_of(rec.get("fields"), key_field):
            break
        trailing.append(rec)
    trailing.reverse()
    ignored = sum(1 for rec in dst_records
                  if not _key_of(rec.get("fields"), key_field)) - len(trailing)
    return trailing, ignored


def _plan(records, dst_records, cfg):
    """比对源表与汇总表，产出待新增/待更新清单。"""
    opt = cfg.get("sync_archive", {})
    key_field = opt.get("key_field", "采购序号")
    skip_fields = set(opt.get("skip_fields") or DEFAULT_SKIP_FIELDS)
    number_fields = set(opt.get("number_fields") or [])
    product_field = cfg.get("fields", {}).get("product_field", "产品名")

    dst_index = {}
    for rec in dst_records:
        key = _key_of(rec.get("fields"), key_field)
        if key:
            dst_index[key] = rec

    creates, updates, unchanged, skipped = [], [], 0, 0
    pending, src_keys = [], set()
    empty_rows, ignored_empty = _trailing_empty_rows(dst_records, key_field)
    for rec in records:
        fields = rec.get("fields") or {}
        key = _key_of(fields, key_field)
        if not key:
            skipped += 1
            log.warning("  源表记录缺少 %s，跳过：%s", key_field, rec.get("record_id"))
            continue
        src_keys.add(key)
        payload = _writable(fields, skip_fields, number_fields)
        product = payload.get(product_field, "")
        dst = dst_index.get(key)
        if dst is None:
            pending.append((key, product, payload))
            continue
        dst_fields = dst.get("fields") or {}
        changed = _diff_fields(payload, dst_fields, number_fields)
        changed.update(_cleared_fields(dst_fields, fields, skip_fields, key_field))
        if changed:
            updates.append((key, product, dst["record_id"], changed))
        else:
            unchanged += 1

    pairs, pending, left_empty, filled_trailing = _pair_empty_rows(
        pending, empty_rows, skip_fields, key_field)
    for (key, product, payload), row in pairs:
        log.info("  对齐汇总表空行 采购序号=%s 产品名=%s -> %s",
                 key, product or "—", row.get("record_id"))
        updates.append((key, product, row["record_id"], payload))
    creates = pending

    deletes, kept_history = [], 0
    for key, rec in dst_index.items():
        if key in src_keys:
            continue
        if _is_blank_row(rec.get("fields"), skip_fields, key_field):
            deletes.append((key, rec["record_id"]))
        else:
            kept_history += 1
    return {"key_field": key_field, "creates": creates, "updates": updates,
            "deletes": deletes, "kept_history": kept_history,
            "unchanged": unchanged, "skipped": skipped,
            "left_empty": left_empty, "filled_trailing": filled_trailing,
            "ignored_empty": ignored_empty}


def _create_all(client, meta, items):
    """分批调用 batch_create 新增汇总表记录，返回已新增条数。"""
    created = 0
    for start in range(0, len(items), BATCH_SIZE):
        chunk = [payload for _, _, payload in items[start:start + BATCH_SIZE]]
        client.batch_create_bitable_records(meta["app_token"], meta["table_id"], chunk)
        created += len(chunk)
        log.info("  已新增 %d/%d 条", created, len(items))
        if start + BATCH_SIZE < len(items):
            time.sleep(BATCH_INTERVAL)
    return created


def _update_all(client, meta, items):
    """分批调用 batch_update 覆盖汇总表字段，返回已更新条数。"""
    updated = 0
    for start in range(0, len(items), BATCH_SIZE):
        chunk = [{"record_id": record_id, "fields": fields}
                 for _, _, record_id, fields in items[start:start + BATCH_SIZE]]
        client.batch_update_bitable_records(meta["app_token"], meta["table_id"], chunk)
        updated += len(chunk)
        log.info("  已更新 %d/%d 条", updated, len(items))
        if start + BATCH_SIZE < len(items):
            time.sleep(BATCH_INTERVAL)
    return updated


def _delete_all(client, meta, items):
    """分批调用 batch_delete 删除汇总表记录，返回已删除条数。"""
    deleted = 0
    for start in range(0, len(items), BATCH_SIZE):
        chunk = [record_id for _, record_id in items[start:start + BATCH_SIZE]]
        client.delete_bitable_records(meta["app_token"], meta["table_id"], chunk)
        deleted += len(chunk)
        log.info("  已删除 %d/%d 条", deleted, len(items))
        if start + BATCH_SIZE < len(items):
            time.sleep(BATCH_INTERVAL)
    return deleted


def run_sync(cfg, client, records, meta, preview=False):
    """执行一次增量同步并返回结果摘要；preview=True 只打印清单不写表。"""
    dst_records = client.list_bitable_records(meta["app_token"], meta["table_id"])
    plan = _plan(records, dst_records, cfg)
    log.info("汇总表同步：源表 %d 条，汇总表 %d 条 → 待新增 %d 条，待更新 %d 条，待删除 %d 条，"
             "无变化 %d 条，跳过 %d 条",
             len(records), len(dst_records), len(plan["creates"]),
             len(plan["updates"]), len(plan["deletes"]),
             plan["unchanged"], plan["skipped"])
    for i, (key, product, _) in enumerate(plan["creates"], 1):
        log.info("  [待新增 %d] 采购序号=%s 产品名=%s", i, key, product or "—")
    for i, (key, product, _, fields) in enumerate(plan["updates"], 1):
        log.info("  [待更新 %d] 采购序号=%s 产品名=%s 字段=%s",
                 i, key, product or "—", "、".join(fields.keys()))
    for i, (key, record_id) in enumerate(plan["deletes"], 1):
        log.info("  [待删除 %d] 采购序号=%s record_id=%s（源表已删且内容为空）",
                 i, key, record_id)
    if plan["kept_history"]:
        log.info("  源表已无对应记录但内容非空，保留 %d 条（历史归档）",
                 plan["kept_history"])
    product_field = cfg.get("fields", {}).get("product_field", "产品名")
    if plan["ignored_empty"]:
        log.info("  汇总表有 %d 条中间空行（后面还有记录），不参与对齐",
                 plan["ignored_empty"])
    for row in plan["filled_trailing"]:
        log.warning("  末尾行缺少%s但已填内容，不参与对齐：record_id=%s 产品名=%s",
                    plan["key_field"], row.get("record_id"),
                    _text_of((row.get("fields") or {}).get(product_field)) or "—")
    if plan["left_empty"]:
        log.info("  末尾还有 %d 个空行未使用，留空保留", len(plan["left_empty"]))

    result = {"source": len(records), "target": len(dst_records),
              "create": len(plan["creates"]), "update": len(plan["updates"]),
              "delete": len(plan["deletes"]),
              "unchanged": plan["unchanged"], "skipped": plan["skipped"],
              "left_empty": len(plan["left_empty"]),
              "created": 0, "updated": 0, "deleted": 0, "preview": preview}
    if not plan["creates"] and not plan["updates"] and not plan["deletes"]:
        log.info("汇总表同步：无需写入")
        return result
    if preview:
        log.info("preview 模式：仅打印清单，未写入汇总表")
        return result

    result["created"] = _create_all(client, meta, plan["creates"])
    result["updated"] = _update_all(client, meta, plan["updates"])
    result["deleted"] = _delete_all(client, meta, plan["deletes"])
    log.info("汇总表同步完成：新增 %d 条，更新 %d 条，删除 %d 条",
             result["created"], result["updated"], result["deleted"])
    return result
