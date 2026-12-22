# -*- coding: utf-8 -*-
"""依赖包版本守护：失败时检测紫鸟/领星依赖包版本，与 requirements.txt 不符则自动升级并重试

为什么需要：ziniao-common / lingxing-common 迭代较快，机器上残留旧版时，
表现往往是「导入就报错 / 缺方法 / 接口行为不一致」这类一眼看不出是版本问题的故障。
这里把「失败 → 查版本 → pip 升级 → 重载模块 → 重试一次」收敛到一处。

用法：
    from dependency_guard import retry_after_upgrade
    port = retry_after_upgrade(get_store_debug_port_via_common, shop_name, packages=["ziniao-common"])

说明：升级命令直接取 requirements.txt 里的完整声明行（含私有源凭据），
代码里不出现任何 token；版本比较以 requirements.txt 声明为准，不依赖网络探测。
"""
from __future__ import annotations

import importlib.metadata
import logging
import re
import subprocess
import sys
from pathlib import Path

logger = logging.getLogger("dependency_guard")

REQUIREMENTS_FILE = Path(__file__).resolve().parent / "requirements.txt"

# 包名 -> 顶层模块名，升级后需要清掉这些模块再重试才能生效
_MODULE_PREFIX = {
    "ziniao-common": "ziniao_common",
    "lingxing-common": "lingxing_common",
}

_VERSION_RE = re.compile(r"@[vV]?(\d+(?:\.\d+)*)$")


def _declared_specs() -> dict[str, str]:
    """解析 requirements.txt 中的 VCS 依赖，返回 {包名: 完整声明行}"""
    specs: dict[str, str] = {}
    if not REQUIREMENTS_FILE.exists():
        return specs
    for raw in REQUIREMENTS_FILE.read_text(encoding="utf-8-sig").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or " @ git+" not in line:
            continue
        specs[line.split(" @ ", 1)[0].strip()] = line
    return specs


def _declared_version(spec: str) -> str:
    match = _VERSION_RE.search(spec)
    return match.group(1) if match else ""


def _installed_version(dist_name: str) -> str:
    try:
        return importlib.metadata.version(dist_name)
    except importlib.metadata.PackageNotFoundError:
        return ""


def outdated(packages: list[str] | None = None) -> dict[str, tuple[str, str]]:
    """返回版本不符的包：{包名: (已装版本, 声明版本)}，未安装也算不符"""
    specs = _declared_specs()
    names = packages or list(specs)
    result: dict[str, tuple[str, str]] = {}
    for name in names:
        spec = specs.get(name)
        if not spec:
            continue
        want = _declared_version(spec)
        have = _installed_version(name)
        if want and have != want:
            result[name] = (have, want)
    return result


def ensure_latest(packages: list[str] | None = None) -> list[str]:
    """按 requirements.txt 升级版本不符的包，返回实际升级成功的包名"""
    stale = outdated(packages)
    if not stale:
        return []

    specs = _declared_specs()
    upgraded: list[str] = []
    for name, (have, want) in stale.items():
        logger.warning("依赖包 %s 版本不符（已装 %s，声明 %s），尝试自动升级",
                       name, have or "未安装", want)
        cmd = [sys.executable, "-m", "pip", "install", "--upgrade", "--no-input", specs[name]]
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True,
                                  encoding="utf-8", errors="ignore", timeout=600)
        except Exception as e:
            logger.error("升级 %s 失败：%s", name, e)
            continue
        if proc.returncode != 0:
            tail = (proc.stderr or proc.stdout or "").strip().splitlines()[-3:]
            logger.error("升级 %s 失败：%s", name, " | ".join(tail))
            continue
        upgraded.append(name)
        logger.info("依赖包 %s 已升级（当前 %s）", name, _installed_version(name) or want)
    return upgraded


def _purge_modules(packages: list[str]) -> None:
    """清掉已加载的旧模块，让重试时重新导入新版本"""
    prefixes = [_MODULE_PREFIX[p] for p in packages if p in _MODULE_PREFIX]
    for name in list(sys.modules):
        if any(name == p or name.startswith(f"{p}.") for p in prefixes):
            del sys.modules[name]


def retry_after_upgrade(func, *args, packages: list[str] | None = None, **kwargs):
    """执行 func；失败时检测并升级依赖包，升级过则重载模块后重试一次，否则原样抛出"""
    try:
        return func(*args, **kwargs)
    except Exception:
        upgraded = ensure_latest(packages)
        if not upgraded:
            raise
        _purge_modules(upgraded)
        logger.warning("已自动升级 %s，重试一次", "、".join(upgraded))
        return func(*args, **kwargs)
