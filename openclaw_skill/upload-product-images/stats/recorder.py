# -*- coding: utf-8 -*-
"""
执行记录写入模块
"""
import json
from datetime import datetime

from stats.models import get_connection, init_db, TASK_STATUS_SUCCESS, TASK_STATUS_FAIL, TASK_STATUS_MANUAL
from utils.logger import log_info


class TaskRecorder:
    """执行记录写入器"""

    def __init__(self, db_path: str = None):
        self.db_path = db_path
        init_db(db_path)

    def record_start(self, asin: str) -> int:
        """
        记录任务开始
        返回: task_id
        """
        now = datetime.now().isoformat()
        conn = get_connection(self.db_path)
        cursor = conn.cursor()
        cursor.execute(
            "INSERT INTO task_log (asin, status, start_time, created_at) VALUES (?, ?, ?, ?)",
            (asin, "running", now, now),
        )
        conn.commit()
        task_id = cursor.lastrowid
        conn.close()
        log_info(f"[计数] 任务开始: ASIN={asin}, task_id={task_id}")
        return task_id

    def record_success(self, task_id: int, result: dict):
        """
        记录任务成功
        result: {"positions": {...}, "summary": str, ...}
        """
        now = datetime.now().isoformat()
        conn = get_connection(self.db_path)
        conn.execute(
            """UPDATE task_log SET
                status=?, end_time=?, image_count=?,
                positions_json=?, image_detail=?
                WHERE id=?""",
            (
                TASK_STATUS_SUCCESS,
                now,
                len(result.get("positions", {})),
                json.dumps(result.get("positions", {}), ensure_ascii=False),
                json.dumps(result.get("position_files", {}), ensure_ascii=False),
                task_id,
            ),
        )
        conn.commit()
        conn.close()
        log_info(f"[计数] 任务成功: task_id={task_id}")

    def record_fail(self, task_id: int, error: str):
        """记录任务失败"""
        now = datetime.now().isoformat()
        conn = get_connection(self.db_path)
        conn.execute(
            """UPDATE task_log SET
                status=?, end_time=?, error_msg=?, error_type=?
                WHERE id=?""",
            (TASK_STATUS_FAIL, now, error, "upload_error", task_id),
        )
        conn.commit()
        conn.close()
        log_info(f"[计数] 任务失败: task_id={task_id}, error={error}")

    def record_manual(self, task_id: int, reason: str):
        """记录转人工"""
        now = datetime.now().isoformat()
        conn = get_connection(self.db_path)
        conn.execute(
            """UPDATE task_log SET
                status=?, end_time=?, error_msg=?, error_type=?
                WHERE id=?""",
            (TASK_STATUS_MANUAL, now, reason, "manual", task_id),
        )
        conn.commit()
        conn.close()
        log_info(f"[计数] 转人工: task_id={task_id}, reason={reason}")
