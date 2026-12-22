"""通用工具（兼容原项目 common_utils 的 import 需求）"""

import random
import time


def log_info(message: str) -> None:
    print(f"[info] {message}", flush=True)


def log_error(message: str) -> None:
    print(f"[error] {message}", flush=True)


def rand_sleep(low: float, high: float) -> None:
    time.sleep(random.uniform(low, high))
