"""让测试能直接 import 项目根下的模块（无需安装包）。"""

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


@pytest.fixture(autouse=True)
def isolated_work_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """把集成层的 `_work` 指到临时目录。

    集成层所有路径都走 `KFW_WORK_DIR`，所以这一条就能保证测试**绝不写进真实 `_work`**，
    也不会碰到 core 的日志、证据与名单缓存。对 core 自身的测试无影响。

    Args:
        tmp_path: pytest 提供的临时目录。
        monkeypatch: pytest 的打桩工具。

    Returns:
        本次测试用的 `_work` 目录。
    """
    work = tmp_path / "work"
    monkeypatch.setenv("KFW_WORK_DIR", str(work))
    from api import paths

    env_file = tmp_path / ".env"
    env_file.write_text("", encoding="utf-8")
    monkeypatch.setattr(paths, "CORE_ENV_FILE", env_file)
    return work


@pytest.fixture(autouse=True)
def force_scheduler_on(monkeypatch: pytest.MonkeyPatch) -> None:
    """测试里固定启用自带调度器。

    `KFW_*` 开关会回落读项目根的 `.env`（开发者可能把它设成 `false` 关掉调度），
    若不管，调度相关断言的成败就取决于本机 `.env` —— 所以这里用环境变量钉死为 `true`。

    Args:
        monkeypatch: pytest 的打桩工具。
    """
    monkeypatch.setenv("KFW_SCHEDULER_ENABLED", "true")
