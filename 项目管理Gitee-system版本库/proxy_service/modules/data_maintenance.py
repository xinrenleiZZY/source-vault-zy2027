# -*- coding: utf-8 -*-
"""Background retention maintenance for the API response warehouse."""
import logging
import threading
import time

from . import config, data_store

logger = logging.getLogger(__name__)

_thread = None
_started = False


def _loop():
    global _started
    delay = max(1, config.DATA_MAINTENANCE_STARTUP_DELAY)
    while True:
        time.sleep(delay)
        try:
            schema = data_store.migrate_schema_all()
            result = data_store.purge_expired_records(
                days=config.DATA_RETENTION_DAYS,
                batch_size=config.DATA_MAINTENANCE_BATCH_SIZE,
            )
            logger.info(
                f"数据保留策略执行完成: tables={schema.get('tables', 0)}, "
                f"deleted={result.get('deleted', 0)}, "
                f"files_deleted={result.get('files_deleted', 0)}, "
                f"days={config.DATA_RETENTION_DAYS}"
            )
        except Exception:
            logger.exception("数据保留策略执行失败")
        delay = max(300, config.DATA_MAINTENANCE_INTERVAL)


def start():
    global _thread, _started
    if not config.DATA_STORE_ENABLED or not config.DATA_RETENTION_ENABLED:
        logger.info("数据保留后台任务未启用")
        return
    if _thread and _thread.is_alive():
        return
    if _started:
        return
    _started = True
    _thread = threading.Thread(
        target=_loop,
        name="lx-data-retention",
        daemon=True,
    )
    _thread.start()
    logger.info(
        f"数据保留后台任务已启动: retain={config.DATA_RETENTION_DAYS} days, "
        f"startup_delay={config.DATA_MAINTENANCE_STARTUP_DELAY}s, "
        f"interval={config.DATA_MAINTENANCE_INTERVAL}s"
    )
