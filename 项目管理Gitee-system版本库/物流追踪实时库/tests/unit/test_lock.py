"""单实例锁测试：第二个实例必须拿不到锁（CR-8.1 / stdlib 栈 §2.2）。"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from app.clients.lock import LockUnavailableError, SingleInstanceLock


def test_second_acquire_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "instance.lock"
    first = SingleInstanceLock(path)
    first.acquire()
    try:
        second = SingleInstanceLock(path)
        with pytest.raises(LockUnavailableError):
            second.acquire()
    finally:
        first.release()


def test_lock_is_reusable_after_release(tmp_path: Path) -> None:
    path = tmp_path / "instance.lock"
    with SingleInstanceLock(path):
        assert path.exists()
    again = SingleInstanceLock(path)
    again.acquire()
    again.release()


def test_release_without_acquire_is_noop(tmp_path: Path) -> None:
    lock = SingleInstanceLock(tmp_path / "none.lock")
    lock.release()  # 不应抛异常


def test_another_process_cannot_acquire(tmp_path: Path) -> None:
    """跨进程验证：真的起了第二个进程去抢锁，必须被拒绝（不是只测同进程行为）。"""
    path = tmp_path / "instance.lock"
    script = (
        "from pathlib import Path\n"
        "from app.clients.lock import LockUnavailableError, SingleInstanceLock\n"
        f"lock = SingleInstanceLock(Path(r'{path}'))\n"
        "try:\n"
        "    lock.acquire()\n"
        "except LockUnavailableError:\n"
        "    print('REJECTED')\n"
        "else:\n"
        "    print('ACQUIRED')\n"
        "    lock.release()\n"
    )
    with SingleInstanceLock(path):
        completed = subprocess.run(
            [sys.executable, "-c", script],
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
    assert "REJECTED" in completed.stdout, completed.stderr

    after = subprocess.run(
        [sys.executable, "-c", script],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert "ACQUIRED" in after.stdout, after.stderr
