# -*- coding: utf-8 -*-
"""3.7.1 T1 维护脚本：修复「已绑定 + 姓名空」脏绑定（A 方案）。

用法（先由管理员备份数据库，再执行）：
    python -m server.repair_dirty_bindings --db server/data/hcc.db --dry-run
    python -m server.repair_dirty_bindings --db server/data/hcc.db --apply

处理规则（幂等，可重复执行）：
    binding_status='已绑定' 且 TRIM(employee_name)='' 的机器
    -> binding_status='设备回收'，清空 return_state/return_kind/unbound_at，
       并写 pushes(kind='repair') 审计记录；托盘下次轮询会进入「重新登录」。

注意：本脚本不会在 init_db 中自动执行；默认 dry-run，只有 --apply 才写库。
"""
from __future__ import annotations

import argparse
import datetime as dt
import os
import sqlite3
import sys
from pathlib import Path


def _default_db() -> str:
    data_dir = (os.environ.get("HCC_DATA_DIR") or "").strip()
    if data_dir:
        return str(Path(data_dir) / "hcc.db")
    return str(Path(__file__).resolve().parent / "data" / "hcc.db")


def _now() -> str:
    return dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def find_dirty_bindings(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    return conn.execute(
        """
        SELECT fingerprint, hostname, os, department, last_seen
        FROM machines
        WHERE binding_status='已绑定' AND TRIM(COALESCE(employee_name, ''))=''
        ORDER BY hostname, fingerprint
        """
    ).fetchall()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="修复 HCC 脏绑定：已绑定 + 姓名空 -> 设备回收（3.7.1 T1）"
    )
    parser.add_argument("--db", default=_default_db(),
                        help="SQLite 数据库路径（默认 HCC_DATA_DIR/hcc.db 或 server/data/hcc.db）")
    parser.add_argument("--apply", action="store_true",
                        help="实际写库（不传则为 dry-run 只输出明细）")
    parser.add_argument("--dry-run", action="store_true",
                        help="只扫描并输出明细，不写库（默认行为）")
    parser.add_argument("--operator", default="repair_dirty_bindings",
                        help="写 pushes 审计记录时的操作人标识")
    args = parser.parse_args(argv)

    db_path = Path(args.db).expanduser()
    if not db_path.is_file():
        print("[repair] 数据库不存在：%s" % db_path, file=sys.stderr)
        return 2
    apply_changes = bool(args.apply) and not args.dry_run
    operator = (args.operator or "repair_dirty_bindings").strip()

    try:
        conn = sqlite3.connect(str(db_path), timeout=20)
    except sqlite3.Error as exc:  # pragma: no cover - 环境异常
        print("[repair] 打开数据库失败：%s" % exc, file=sys.stderr)
        return 2
    conn.row_factory = sqlite3.Row
    try:
        tables = {row[0] for row in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        ).fetchall()}
        if "machines" not in tables:
            print("[repair] 数据库中不存在 machines 表：%s" % db_path, file=sys.stderr)
            return 2
        dirty = find_dirty_bindings(conn)
        print("[repair] 数据库：%s" % db_path)
        print("[repair] 扫描到「已绑定 + 姓名空」脏绑定 %d 台" % len(dirty))
        for row in dirty:
            print("  - %s  主机名=%s  部门=%s  最近在线=%s" % (
                row["fingerprint"] or "", row["hostname"] or "",
                row["department"] or "", row["last_seen"] or "",
            ))
        if not dirty:
            print("[repair] 无需修正（幂等：可重复执行）")
            return 0
        if not apply_changes:
            print("[repair] DRY-RUN：以上 %d 台将被修正为「设备回收」，未写库。" % len(dirty))
            print("[repair] 备份数据库后，使用 --apply 正式执行。")
            return 0
        now = _now()
        fixed = 0
        for row in dirty:
            fingerprint = str(row["fingerprint"] or "")
            cursor = conn.execute(
                """
                UPDATE machines SET binding_status='设备回收', return_state='',
                    return_kind='', unbound_at='', updated_at=?
                WHERE fingerprint=? AND binding_status='已绑定'
                  AND TRIM(COALESCE(employee_name, ''))=''
                """,
                (now, fingerprint),
            )
            if cursor.rowcount <= 0:
                continue
            conn.execute(
                """
                INSERT INTO pushes(fingerprint, kind, result, message, received_at)
                VALUES (?,?,?,?,?)
                """,
                (fingerprint, "repair", "fixed",
                 "脏绑定修复：已绑定+姓名空 -> 设备回收（操作人：%s）" % operator,
                 now),
            )
            fixed += 1
        conn.commit()
        print("[repair] 已修正 %d 台为「设备回收」，写 pushes(kind=repair) 审计记录。" % fixed)
        print("[repair] 幂等：再次执行将扫描到 0 台。")
        return 0
    except sqlite3.Error as exc:
        conn.rollback()
        print("[repair] 执行失败已回滚：%s" % exc, file=sys.stderr)
        return 1
    finally:
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
