"""身份名单 TXT 导出。"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

SHANGHAI = timezone(timedelta(hours=8))


def build_identity_txt(rows: list[dict], chat_id: str = "") -> tuple[str, str]:
    filename, content, _ = build_identity_export(rows, chat_id, "txt")
    return filename, content


def build_identity_export(
    rows: list[dict],
    chat_id: str = "",
    export_format: str = "txt",
) -> tuple[str, str, str]:
    export_format = export_format.lower().strip() or "txt"
    if export_format not in ("txt", "json"):
        raise ValueError("导出格式只支持 txt 或 json")
    timestamp = datetime.now(SHANGHAI)
    scope = chat_id or "all"
    filename = (
        f"feishu_identities_{scope}_{timestamp:%Y%m%d_%H%M%S}.{export_format}"
    )
    if export_format == "json":
        payload = {
            "schema_version": "1.0",
            "exported_at": timestamp.isoformat(timespec="seconds"),
            "chat_id": chat_id or None,
            "count": len(rows),
            "identities": rows,
        }
        return (
            filename,
            json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
            "application/json; charset=utf-8",
        )

    columns = [
        "bot_name",
        "employee_name",
        "open_id",
        "employee_id",
        "status",
        "chat_id",
        "campaign_id",
        "verified_at",
        "name_lookup_source",
        "source_event_id",
    ]
    lines = [
        "飞书员工身份名单",
        f"导出时间：{timestamp.isoformat(timespec='seconds')}",
        f"记录数量：{len(rows)}",
        "",
        "\t".join(columns),
    ]
    for row in rows:
        values = []
        for column in columns:
            value = str(row.get(column) or "")
            values.append(value.replace("\t", " ").replace("\r", " ").replace("\n", " "))
        lines.append("\t".join(values))
    return (
        filename,
        "\n".join(lines) + "\n",
        "text/plain; charset=utf-8",
    )
