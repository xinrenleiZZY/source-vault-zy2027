"""反例：相对导入 + CWD 相对路径 + sys.path 注入（违反 CR-2 / CR-1 / N-4）。

真实场景：某项目包内 27 个文件共 83 处相对导入、0 处包内绝对导入，且入口依赖
"脚本所在目录自动进入 sys.path"，导致换入口/换工作目录/打包时行为不一致。
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))   # ❌ N-4：靠注入路径让 import 生效

from .helpers import load_rows                            # noqa: E402  ❌ 相对导入：移动文件即失效
from ..config import Settings                             # noqa: E402  ❌ 三层相对导入，层级耦合


def read_output() -> str:
    """❌ 用相对路径读文件：结果取决于运行时工作目录（CWD）。"""
    path = Path("excel/产品数据.csv")                      # ❌ 从别的目录启动就找不到
    return path.read_text(encoding="utf-8")


def read_log() -> str:
    """❌ 相对路径 + 未做存在性判断，异常直接冒泡为 FileNotFoundError。"""
    with open("logs/app.log", encoding="utf-8") as handle:  # ❌ 同上
        return handle.read()


SETTINGS = Settings()          # ❌ 模块级副作用：import 时即读配置，测试无法注入


# ── 正确做法 ─────────────────────────────────────────────────────────
# 1) 用 pyproject + src-layout，使包可安装，import 一律写绝对导入：
#      from mypkg.services.collect import CollectService
# 2) 路径锚定到代码位置或显式传入，不依赖 CWD：
#      ROOT = Path(__file__).resolve().parent.parent
#      path = ROOT / "excel" / "产品数据.csv"
# 3) 需要"打包后以 exe 目录为根"时，在组合根/运行时适配层统一改写，
#    而不是在每个业务函数里写相对路径。
