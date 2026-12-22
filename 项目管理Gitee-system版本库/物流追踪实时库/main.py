"""兼容入口：uvicorn `main:app` 仍可用；真正的装配在 `app.server`。"""

from __future__ import annotations

from app.server import create_app

app = create_app()

__all__ = ["app"]

if __name__ == "__main__":  # pragma: no cover - 手工入口
    from app.server import main

    raise SystemExit(main())
