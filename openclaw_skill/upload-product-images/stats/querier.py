# -*- coding: utf-8 -*-
"""
统计查询模块
"""
import csv
import os
from datetime import datetime, timedelta

from stats.models import get_connection, init_db


class StatsQuerier:
    """统计查询器"""

    def __init__(self, db_path: str = None):
        self.db_path = db_path
        init_db(db_path)

    def _get_conn(self):
        return get_connection(self.db_path)

    def get_today_stats(self) -> dict:
        """获取今日统计"""
        today = datetime.now().strftime("%Y-%m-%d")
        return self._query_date_stats(today)

    def get_range_stats(self, start_date: str, end_date: str) -> dict:
        """获取日期范围统计"""
        conn = self._get_conn()
        cursor = conn.cursor()

        cursor.execute("""
            SELECT
                COUNT(*) as total_tasks,
                SUM(CASE WHEN status='success' THEN 1 ELSE 0 END) as success_count,
                SUM(CASE WHEN status='fail' THEN 1 ELSE 0 END) as fail_count,
                SUM(CASE WHEN status='manual' THEN 1 ELSE 0 END) as manual_count,
                COALESCE(SUM(image_count), 0) as total_images,
                COALESCE(AVG(CASE WHEN duration_ms > 0 THEN duration_ms ELSE NULL END), 0) as avg_duration_ms,
                COUNT(DISTINCT asin) as unique_asins
            FROM task_log
            WHERE date(start_time) >= ? AND date(start_time) <= ?
        """, (start_date, end_date))

        row = cursor.fetchone()
        conn.close()

        return dict(row) if row else self._empty_stats()

    def get_asin_history(self, asin: str) -> list[dict]:
        """查询指定 ASIN 的历史记录"""
        conn = self._get_conn()
        cursor = conn.cursor()
        cursor.execute("""
            SELECT * FROM task_log
            WHERE asin = ?
            ORDER BY start_time DESC
            LIMIT 50
        """, (asin,))
        rows = [dict(r) for r in cursor.fetchall()]
        conn.close()
        return rows

    def get_success_rate(self, days: int = 30) -> float:
        """获取成功率"""
        start_date = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")
        today = datetime.now().strftime("%Y-%m-%d")
        stats = self.get_range_stats(start_date, today)
        total = stats["success_count"] + stats["fail_count"]
        if total == 0:
            return 0.0
        return round(stats["success_count"] / total * 100, 1)

    def export_to_csv(self, export_dir: str = "data/exports") -> str:
        """导出任务日志到 CSV 文件"""
        from utils.path_utils import ensure_dir

        export_dir = ensure_dir(export_dir)
        filename = f"stats_export_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
        filepath = os.path.join(export_dir, filename)

        conn = self._get_conn()
        cursor = conn.cursor()
        cursor.execute("""
            SELECT asin, status, image_count, start_time, duration_ms, error_msg
            FROM task_log
            ORDER BY start_time DESC
        """)

        with open(filepath, "w", newline="", encoding="utf-8-sig") as f:
            writer = csv.writer(f)
            writer.writerow(["ASIN", "状态", "图片数", "开始时间", "耗时(ms)", "错误信息"])
            for row in cursor.fetchall():
                status_map = {"success": "成功", "fail": "失败", "manual": "转人工"}
                writer.writerow([
                    row["asin"],
                    status_map.get(row["status"], row["status"]),
                    row["image_count"],
                    row["start_time"],
                    row["duration_ms"],
                    row["error_msg"] or "",
                ])

        conn.close()
        return filepath

    def print_stats(self, stats: dict = None):
        """打印统计信息到控制台"""
        if stats is None:
            stats = self.get_today_stats()

        total = stats["success_count"] + stats["fail_count"]
        rate = round(stats["success_count"] / total * 100, 1) if total > 0 else 0

        print("━" * 40)
        print(f"  统计 ({stats.get('date', datetime.now().strftime('%Y-%m-%d'))})")
        print("━" * 40)
        print(f"  总执行:      {stats['total_tasks']} 次")
        print(f"  成功:        {stats['success_count']} 次 ({rate}%)")
        print(f"  失败:        {stats['fail_count']} 次")
        print(f"  转人工:      {stats['manual_count']} 次")
        print(f"  上传图片:    {stats['total_images']} 张")
        print(f"  处理 ASIN:   {stats['unique_asins']} 个")
        if stats["avg_duration_ms"]:
            print(f"  平均耗时:    {int(stats['avg_duration_ms'])}ms")
        print("━" * 40)

    @staticmethod
    def _empty_stats() -> dict:
        return {
            "total_tasks": 0,
            "success_count": 0,
            "fail_count": 0,
            "manual_count": 0,
            "total_images": 0,
            "avg_duration_ms": 0,
            "unique_asins": 0,
        }

    def _query_date_stats(self, date_str: str) -> dict:
        """查询指定日期的统计"""
        conn = self._get_conn()
        cursor = conn.cursor()

        cursor.execute("""
            SELECT
                ? as date,
                COUNT(*) as total_tasks,
                SUM(CASE WHEN status='success' THEN 1 ELSE 0 END) as success_count,
                SUM(CASE WHEN status='fail' THEN 1 ELSE 0 END) as fail_count,
                SUM(CASE WHEN status='manual' THEN 1 ELSE 0 END) as manual_count,
                COALESCE(SUM(image_count), 0) as total_images,
                COALESCE(AVG(CASE WHEN duration_ms > 0 THEN duration_ms ELSE NULL END), 0) as avg_duration_ms,
                COUNT(DISTINCT asin) as unique_asins
            FROM task_log
            WHERE date(start_time) = ?
        """, (date_str, date_str))

        row = cursor.fetchone()
        conn.close()

        return dict(row) if row and row["total_tasks"] else {
            "date": date_str,
            **self._empty_stats(),
        }
