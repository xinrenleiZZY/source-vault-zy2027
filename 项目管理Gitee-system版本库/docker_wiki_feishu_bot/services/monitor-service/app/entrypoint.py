"""monitor-service 容器入口：FastAPI + 群监控 worker。"""
from __future__ import annotations

import uvicorn

from .main import app
from .worker import start_worker, stop_worker


def main() -> None:
    start_worker()
    try:
        uvicorn.run(app, host="0.0.0.0", port=8000)
    finally:
        stop_worker()


if __name__ == "__main__":
    main()
