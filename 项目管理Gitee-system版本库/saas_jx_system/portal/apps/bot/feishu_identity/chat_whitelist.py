"""身份采集群白名单的运行时持久化。"""
from __future__ import annotations

import json
import os
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

SHANGHAI = timezone(timedelta(hours=8))


class ChatWhitelistStore:
    def __init__(self, path: str, env_chat_ids: set[str]) -> None:
        self.path = Path(path)
        self.env_chat_ids = set(env_chat_ids)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()

    def _load(self) -> dict:
        if not self.path.exists():
            return {"schema_version": "1.0", "entries": []}
        with self.path.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
        if not isinstance(data, dict) or not isinstance(data.get("entries"), list):
            raise RuntimeError("白名单文件格式错误")
        return data

    def _save(self, data: dict) -> None:
        temp = self.path.with_suffix(self.path.suffix + ".tmp")
        with temp.open("w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp, self.path)

    def list_entries(self) -> list[dict]:
        with self._lock:
            runtime = self._load()["entries"]
        env_entries = {
            chat_id: {
                "chat_id": chat_id,
                "label": "",
                "source": "environment",
                "removable": False,
            }
            for chat_id in self.env_chat_ids
        }
        runtime_entries: list[dict] = []
        for row in runtime:
            chat_id = str(row.get("chat_id") or "")
            if chat_id in env_entries:
                if row.get("label"):
                    env_entries[chat_id]["label"] = str(row["label"])
                continue
            runtime_entries.append({
                **row,
                "source": "runtime",
                "removable": True,
            })
        return [
            env_entries[chat_id] for chat_id in sorted(env_entries)
        ] + runtime_entries

    def chat_ids(self) -> set[str]:
        return {str(row.get("chat_id") or "") for row in self.list_entries()}

    def add(self, chat_ids: list[str], label: str = "") -> dict:
        valid: list[str] = []
        invalid: list[str] = []
        for value in chat_ids:
            value = str(value or "").strip()
            if not value:
                continue
            if value.startswith("oc_"):
                if value not in valid:
                    valid.append(value)
            else:
                invalid.append(value)
        if not valid and not invalid:
            raise ValueError("缺少 chat_id")

        with self._lock:
            data = self._load()
            rows = data["entries"]
            by_chat_id = {
                str(row.get("chat_id") or ""): row
                for row in rows
            }
            added = 0
            updated = 0
            now = datetime.now(SHANGHAI).isoformat(timespec="seconds")
            for chat_id in valid:
                row = by_chat_id.get(chat_id)
                if row is None and chat_id in self.env_chat_ids:
                    row = {
                        "chat_id": chat_id,
                        "label": "",
                        "source": "runtime",
                        "added_at": now,
                    }
                    rows.append(row)
                    by_chat_id[chat_id] = row
                if row is not None:
                    if label and row.get("label") != label:
                        row["label"] = label[:200]
                        row["updated_at"] = now
                        updated += 1
                    continue
                rows.append({
                    "chat_id": chat_id,
                    "label": label[:200],
                    "source": "runtime",
                    "added_at": now,
                })
                by_chat_id[chat_id] = rows[-1]
                added += 1
            if added or updated:
                self._save(data)
            return {
                "received": len(valid),
                "added": added,
                "updated": updated,
                "existing": len(valid) - added - updated,
                "invalid": invalid,
            }

    def remove(self, chat_ids: list[str]) -> dict:
        targets = {str(item or "").strip() for item in chat_ids if str(item).strip()}
        if not targets:
            raise ValueError("缺少 chat_id")
        locked = sorted(targets & self.env_chat_ids)
        if locked:
            raise ValueError(
                "环境变量中的白名单不能在线删除："
                + ", ".join(locked)
            )
        with self._lock:
            data = self._load()
            rows = data["entries"]
            kept = [
                row for row in rows
                if str(row.get("chat_id") or "") not in targets
            ]
            removed = len(rows) - len(kept)
            if removed:
                data["entries"] = kept
                self._save(data)
            return {
                "requested": len(targets),
                "removed": removed,
                "missing": sorted(
                    targets - {
                        str(row.get("chat_id") or "") for row in rows
                    }
                ),
            }
