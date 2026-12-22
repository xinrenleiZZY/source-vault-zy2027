"""正例：run_id + 结构化日志 + 脱敏 + 轮转 + 产出可追溯（CR-7 / CR-9 / 能力 5、7）。
"""
from __future__ import annotations

import json
import logging
import uuid
from contextvars import ContextVar
from datetime import datetime, timezone
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any

_run_id: ContextVar[str] = ContextVar("run_id", default="-")


def new_run_id() -> str:
    """每次运行生成一个 run_id，贯穿日志与产出数据。"""
    value = uuid.uuid4().hex[:12]
    _run_id.set(value)
    return value


class RunIdFilter(logging.Filter):
    """把 run_id 注入每条日志记录。"""

    def filter(self, record: logging.LogRecord) -> bool:
        record.run_id = _run_id.get()
        return True


SENSITIVE_KEYS = {"password", "token", "secret", "authorization", "cookie", "api_key"}


def redact(payload: dict[str, Any]) -> dict[str, Any]:
    """递归脱敏：敏感字段一律替换为 ***。"""
    safe: dict[str, Any] = {}
    for key, value in payload.items():
        if key.lower() in SENSITIVE_KEYS:
            safe[key] = "***"
        elif isinstance(value, dict):
            safe[key] = redact(value)
        else:
            safe[key] = value
    return safe


def setup_logging(log_dir: Path, level: int = logging.INFO) -> Path:
    """控制台 + 轮转文件；文件必须设置保留策略（禁止无限增长）。"""
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / "app.log"
    handler = RotatingFileHandler(log_file, maxBytes=10 * 1024 * 1024, backupCount=7, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)s | run_id=%(run_id)s | %(message)s"))
    handler.addFilter(RunIdFilter())

    stream = logging.StreamHandler()
    stream.setFormatter(logging.Formatter("%(asctime)s | %(levelname)s | run_id=%(run_id)s | %(message)s"))
    stream.addFilter(RunIdFilter())

    root = logging.getLogger()
    root.setLevel(level)
    root.handlers[:] = [handler, stream]
    return log_file


def audit_record(product_id: str, check_result: str, logic_version: str = "rules-2026.10") -> dict[str, str]:
    """产出记录必须自带审计信息：谁、何时、按哪版规则。"""
    return {
        "产品ID": product_id,
        "校验结果": check_result,
        "run_id": _run_id.get(),
        "生成时间": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
        "logic_version": logic_version,
    }


def main() -> None:
    log_file = setup_logging(Path("./logs"))
    run_id = new_run_id()
    logger = logging.getLogger(__name__)
    logger.info("任务开始 payload=%s", json.dumps(redact({"user": "ops01", "token": "abc123"}), ensure_ascii=False))
    row = audit_record("B0TEST0001", "正常")
    logger.info("产出 1 行: %s", json.dumps(row, ensure_ascii=False))
    logger.error("演示失败日志（必须带 exc_info）", exc_info=ValueError("示例错误"))
    print(f"run_id={run_id} 日志={log_file}")


if __name__ == "__main__":
    main()
