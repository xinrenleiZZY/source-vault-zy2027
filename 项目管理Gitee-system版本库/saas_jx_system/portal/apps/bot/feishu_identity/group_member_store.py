"""飞书群成员快照存储与导出。"""
from __future__ import annotations

import csv
import io
import json
import os
import secrets
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

SHANGHAI = timezone(timedelta(hours=8))


class GroupMemberStore:
    def __init__(self, path: str) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()

    def _load(self) -> dict:
        if not self.path.exists():
            return {"schema_version": "1.0", "collections": []}
        with self.path.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
        if not isinstance(data, dict):
            raise RuntimeError("群成员文件格式错误")
        data.setdefault("collections", [])
        return data

    def _save(self, data: dict) -> None:
        temp = self.path.with_suffix(self.path.suffix + ".tmp")
        with temp.open("w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp, self.path)

    def append(self, record: dict) -> dict:
        with self._lock:
            data = self._load()
            row = {
                **record,
                "id": (
                    f"group-members-{datetime.now(SHANGHAI):%Y%m%d%H%M%S}-"
                    f"{secrets.token_hex(3)}"
                ),
                "collected_at": datetime.now(SHANGHAI).isoformat(
                    timespec="seconds"
                ),
            }
            data["collections"].append(row)
            self._save(data)
            return dict(row)

    def collections(self) -> list[dict]:
        with self._lock:
            return list(self._load()["collections"])


def build_group_member_export(
    record: dict,
    export_format: str,
) -> tuple[str, str, str]:
    export_format = export_format.strip().lower()
    if export_format not in ("txt", "json", "csv"):
        raise ValueError("群成员导出格式只支持 txt、json、csv")
    timestamp = datetime.now(SHANGHAI)
    filename = (
        f"group_members_{record.get('bot_name', 'bot')}_"
        f"{record.get('chat_id', 'chat')}_{timestamp:%Y%m%d_%H%M%S}."
        f"{export_format}"
    )
    members = record.get("members") or []
    columns = ["open_id", "name", "tenant_key"]
    if export_format == "json":
        return (
            filename,
            json.dumps(record, ensure_ascii=False, indent=2) + "\n",
            "application/json; charset=utf-8",
        )
    if export_format == "csv":
        buffer = io.StringIO()
        writer = csv.DictWriter(buffer, fieldnames=columns)
        writer.writeheader()
        for member in members:
            writer.writerow({key: member.get(key) or "" for key in columns})
        return filename, buffer.getvalue(), "text/csv; charset=utf-8"
    lines = ["\t".join(columns)]
    for member in members:
        lines.append("\t".join(str(member.get(key) or "") for key in columns))
    return filename, "\n".join(lines) + "\n", "text/plain; charset=utf-8"
