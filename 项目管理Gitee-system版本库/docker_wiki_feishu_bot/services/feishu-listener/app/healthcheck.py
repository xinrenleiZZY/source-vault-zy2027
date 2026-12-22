"""Docker 健康检查：确认调度器心跳未过期。"""
from __future__ import annotations

import json
import sys
from datetime import datetime

from .config import load_config


def main() -> int:
    config = load_config()
    try:
        payload = json.loads(config.heartbeat_file.read_text(encoding="utf-8"))
        updated_at = datetime.fromisoformat(payload["updated_at"])
        age = (datetime.now(updated_at.tzinfo) - updated_at).total_seconds()
    except Exception:
        return 1
    return 0 if age <= max(45, config.poll_seconds * 3) else 1


if __name__ == "__main__":
    sys.exit(main())
