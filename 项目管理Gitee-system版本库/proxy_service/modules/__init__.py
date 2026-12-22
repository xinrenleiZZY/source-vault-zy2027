# -*- coding: utf-8 -*-
"""proxy_service 模块包。

vendor 目录可能包含由某个 Python 小版本编译的扩展模块，例如
psycopg2._psycopg.cp314-win_amd64.pyd。只有 vendor 中的编译扩展与当前
Python ABI 匹配时才加入 sys.path，避免在 Python 3.12 环境中误加载
Python 3.14 的 .pyd 文件。
"""
import importlib.machinery
import os
import sys


def _vendor_has_compatible_extensions(vendor_dir: str) -> bool:
    required = (
        ("psycopg2", "_psycopg"),
        ("greenlet", "_greenlet"),
    )
    for package, module in required:
        base = os.path.join(vendor_dir, package, module)
        if not any(os.path.isfile(base + suffix)
                   for suffix in importlib.machinery.EXTENSION_SUFFIXES):
            return False
    return True


# vendor 目录存放 --target 安装的第三方依赖。
# LX_VENDOR_MODE=auto：仅 ABI 匹配时启用。
# LX_VENDOR_MODE=always / never：用于特殊环境强制开启或关闭。
_vendor = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "vendor")
_vendor_mode = os.getenv("LX_VENDOR_MODE", "auto").strip().lower()
_use_vendor = (
    os.path.isdir(_vendor)
    and (
        _vendor_mode == "always"
        or (_vendor_mode == "auto" and _vendor_has_compatible_extensions(_vendor))
    )
    and _vendor_mode != "never"
)

if _use_vendor and _vendor not in sys.path:
    sys.path.insert(0, _vendor)
