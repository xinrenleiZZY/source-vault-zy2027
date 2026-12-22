"""路径与运行参数。

core（本项目功能代码）在这里被当成**外部程序 + 外部产物目录**使用：
通过子进程调 `main.py`，并读它写出的 `_work/logs`。

因此本模块**不 import core 的任何模块**，避免与 core 的顶层绝对导入（`from config import …`）
互相干扰。路径都做成函数，便于测试用环境变量把 `_work` 指到临时目录。

配置取值顺序：**进程环境变量 > 项目根的 `.env` > 默认值** ——
与 pydantic-settings 一致，所以 `KFW_*` 开关既能临时用环境变量覆盖，也能写进 `.env` 长期生效。
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import jxspace_storage

PROJECT_ROOT: Path = Path(__file__).resolve().parent.parent
"""本项目根目录（`main.py` / `config.py` 所在处）。"""

CORE_ENTRY: Path = PROJECT_ROOT / "main.py"
CORE_ENV_FILE: Path = PROJECT_ROOT / ".env"

DEFAULT_WORK_SUBDIR: str = "_work"
DEFAULT_TIMEOUT: float = 120.0
DEFAULT_PREFIX: str = "/api/kfw"
TRUE_TEXTS: frozenset[str] = frozenset({"1", "true", "yes", "on"})


def _env(name: str, default: str = "") -> str:
    """取配置：**进程环境变量优先，其次 `.env`**。

    与 pydantic-settings 的优先级一致，所以 `KFW_*` 开关既能用环境变量临时覆盖，
    也能像 `RUN_*` 一样写进 `.env` 长期生效。

    Args:
        name: 变量名。
        default: 缺省值。

    Returns:
        变量值或默认值。
    """
    raw = (os.environ.get(name) or "").strip()
    return raw or read_core_env().get(name, "").strip() or default


def _flag(name: str, default: bool = False) -> bool:
    """取布尔型环境变量。

    Args:
        name: 变量名。
        default: 未设置时的取值。

    Returns:
        解析后的布尔值。
    """
    raw = _env(name)
    return default if not raw else raw.lower() in TRUE_TEXTS


def work_dir() -> Path:
    """`_work` 根目录（可用 `KFW_WORK_DIR` 覆盖）。

    Note:
        生产环境**不要**设置 `KFW_WORK_DIR`：core 的 `_work` 是写死在项目根下的，
        这里改了会让两边对不上。该变量主要给**测试隔离**用；
        容器部署请把项目根的 `_work` 挂成 volume。

    Returns:
        运行态产物根目录。
    """
    raw = _env("KFW_WORK_DIR")
    local_root = Path(raw).expanduser() if raw else PROJECT_ROOT / DEFAULT_WORK_SUBDIR
    return jxspace_storage.path("kfw", ".", local_root=local_root)


def log_dir() -> Path:
    """core 的日志目录。

    Returns:
        `_work/logs`。
    """
    raw = _env("KFW_WORK_DIR")
    local_root = Path(raw).expanduser() if raw else PROJECT_ROOT / DEFAULT_WORK_SUBDIR
    return jxspace_storage.path("kfw", "logs", local_root=local_root)


def schedules_file() -> Path:
    """调度配置持久化文件（重启后从这里恢复）。

    Returns:
        `_work/schedules.json`。
    """
    raw = _env("KFW_WORK_DIR")
    local_root = Path(raw).expanduser() if raw else PROJECT_ROOT / DEFAULT_WORK_SUBDIR
    return jxspace_storage.path("kfw", "schedules.json", local_root=local_root)


def python_executable() -> str:
    """子进程要用的解释器（可用 `KFW_PYTHON` 指定）。

    Returns:
        解释器路径。
    """
    return _env("KFW_PYTHON") or sys.executable


def run_timeout() -> float:
    """单次 core 调用超时（秒）。

    Returns:
        超时秒数。
    """
    try:
        return float(_env("KFW_RUN_TIMEOUT") or DEFAULT_TIMEOUT)
    except ValueError:
        return DEFAULT_TIMEOUT


def api_prefix() -> str:
    """HTTP 前缀。

    Returns:
        形如 `/api/kfw`。
    """
    return _env("KFW_API_PREFIX", DEFAULT_PREFIX)


def api_token() -> str:
    """可选的接口令牌；**默认为空 = 不校验**（仅内网部署）。

    Returns:
        令牌明文；未配置时为空串。
    """
    return _env("KFW_API_TOKEN")


def scheduler_enabled() -> bool:
    """是否启用自带调度器。

    Returns:
        `KFW_SCHEDULER_ENABLED` 为真时返回 True（默认 True）。
    """
    return _flag("KFW_SCHEDULER_ENABLED", True)


def read_core_env() -> dict[str, str]:
    """读 core 的 `.env`（只做展示用，不参与业务判断）。

    忽略空行与 `#` 注释；值两侧引号会被剥掉。

    Returns:
        `{键: 值}`；文件不存在时返回空字典。
    """
    try:
        text = CORE_ENV_FILE.read_text(encoding="utf-8-sig")
    except OSError:
        return {}
    result: dict[str, str] = {}
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, _, value = stripped.partition("=")
        result[key.strip()] = value.strip().strip("'\"")
    return result


def core_setting(name: str, default: str = "") -> str:
    """取 core 的配置项：**进程环境变量优先，其次 `.env`**。

    与 pydantic-settings 的优先级一致，所以这里读到的值与 core 实际使用的值相同。

    Args:
        name: 配置项名（如 `RUN_DRY_RUN`）。
        default: 都取不到时的缺省值。

    Returns:
        配置项取值。
    """
    return _env(name) or read_core_env().get(name, "") or default


def core_dry_run() -> bool:
    """core 当前的 DRY_RUN 状态（`.env` 默认 true）。

    Returns:
        True 表示只读演练、不发消息不写表。
    """
    return core_setting("RUN_DRY_RUN", "true").lower() in TRUE_TEXTS
