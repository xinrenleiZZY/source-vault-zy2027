"""单实例文件锁（CR-8.1）。

本项目的并发保护（进程内 `threading.RLock` + 幂等判定）在 `workers > 1` 或多实例下会失效
（stacks/python-stdlib-sync.md §2.2），因此运行期持有一把跨进程文件锁：
拿不到锁 = 已有实例在跑，直接拒绝启动，避免"两个实例各写一半"。
"""

from __future__ import annotations

import os
import threading
from pathlib import Path
from types import TracebackType

from app.logging_setup import get_logger

logger = get_logger("logistics.lock")

# 进程内已持有的锁（Windows 的字节区间锁对同进程的其它句柄不设限，需自行兜住）
_held_keys: set[str] = set()
_held_guard = threading.Lock()


class LockUnavailableError(RuntimeError):
    """锁已被其它进程持有。"""


class SingleInstanceLock:
    """基于 OS 文件锁的单实例锁（Windows: msvcrt，POSIX: fcntl）。"""

    def __init__(self, path: Path) -> None:
        self._path = path
        self._handle: object | None = None
        self._key = ""

    @property
    def path(self) -> Path:
        return self._path

    def acquire(self) -> None:
        key = str(self._path.resolve())
        with _held_guard:
            if key in _held_keys:
                raise LockUnavailableError(f"本项目进程已持有该锁：{self._path}")
        self._path.parent.mkdir(parents=True, exist_ok=True)
        handle = self._path.open("a+b")
        try:
            if self._path.stat().st_size == 0:
                # 至少 1 字节，保证锁区间存在（锁文件不承载业务内容）
                handle.write(b"\0")
                handle.flush()
            handle.seek(0)
            self._lock(handle.fileno())
        except OSError as exc:
            handle.close()
            raise LockUnavailableError(
                f"已有实例正在运行（锁文件 {self._path}），请先停止再启动"
            ) from exc
        with _held_guard:
            _held_keys.add(key)
        self._handle = handle
        self._key = key
        logger.info("已获取单实例锁：%s（pid=%s）", self._path, os.getpid())

    def release(self) -> None:
        handle = self._handle
        if handle is None:
            return
        try:
            # Windows 要求解锁区间与加锁区间一致，先回到加锁时的偏移量 0
            handle.seek(0)  # type: ignore[attr-defined]
            self._unlock(handle.fileno())  # type: ignore[attr-defined]
            handle.close()  # type: ignore[attr-defined]
        except OSError:
            logger.warning("释放单实例锁失败", exc_info=True)
        finally:
            self._handle = None
            with _held_guard:
                _held_keys.discard(self._key)
            self._key = ""

    @staticmethod
    def _lock(fd: int) -> None:
        if os.name == "nt":
            import msvcrt

            msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            # fcntl 在 Windows 下无类型存根，且只在 POSIX 分支执行
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)  # type: ignore[attr-defined]

    @staticmethod
    def _unlock(fd: int) -> None:
        if os.name == "nt":
            import msvcrt

            msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
        else:
            import fcntl

            fcntl.flock(fd, fcntl.LOCK_UN)  # type: ignore[attr-defined]

    def __enter__(self) -> SingleInstanceLock:
        self.acquire()
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.release()


__all__ = ["LockUnavailableError", "SingleInstanceLock"]
