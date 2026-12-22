"""透明计划自动化 — 启动器（OpenClaw skill 入口）

职责：进入核心目录 → 用核心目录内置的 Python 运行对应命令 → 输出脱敏 → 透传退出码。
本文件不含任何业务逻辑；业务代码全部在核心目录内，因此本启动器几乎永不需要重新打包。

用法（通常由同目录的 ta_*.bat 转发）：
    runner.exe add    --store Easyplay --asins B0GXVTYSKJ,B0FR99SCSP
    runner.exe sync   [--store jilmart] [--dry-run]
    runner.exe opr    --asins B076P3NM8N --date 2026-08-21 [--dry-run]
    runner.exe script scripts\\fetch_transparency_api.py --asins B076P3NM8N
    runner.exe script scripts\\run_add_flow.py --asins B0FR99SCSP
    runner.exe                                           # 无参数 → main.py 交互菜单
"""

import os
import re
import subprocess
import sys
from pathlib import Path

# 核心目录（编译时写入；部署到别处可用环境变量 TA_CORE_DIR 覆盖）
CORE_DIR = r"C:\TA_Runtime\yy_028-透明计划自动化"
# 模板/需求目录（与核心目录同级，用于输出脱敏）
REQUIREMENTS_DIR = r"C:\TA_Runtime\yy_028-透明计划板块自动化需求，含3个独立板块"

# 运行期填充：[(真实路径, 占位符)]，长路径优先替换
_PLACEHOLDERS = []


def _mask(text):
    """把输出里的项目绝对路径替换为占位符，避免暴露核心目录位置。

    忽略大小写与斜杠方向，避免因盘符大小写或路径分隔符差异而漏替换。
    """
    for raw, placeholder in _PLACEHOLDERS:
        if not raw:
            continue
        for variant in {raw, raw.replace("\\", "/"), raw.replace("\\", "\\\\")}:
            text = re.sub(re.escape(variant), lambda _m: placeholder, text, flags=re.IGNORECASE)
    return text


def _resolve_core():
    """定位核心目录：环境变量 TA_CORE_DIR 优先，其次编译时内置路径"""
    for candidate in ((os.getenv("TA_CORE_DIR") or "").strip(), CORE_DIR):
        if candidate and (Path(candidate) / "main.py").exists():
            return Path(candidate)
    print("[错误] 未找到核心目录，请设置环境变量 TA_CORE_DIR 指向核心目录")
    sys.exit(1)


def _resolve_python(core):
    """定位 Python：核心目录内置便携版优先，其次 TA_PYTHON，最后系统 python"""
    exe = core / "python" / "python.exe"
    if exe.exists():
        return str(exe)
    return os.getenv("TA_PYTHON") or "python"


def _build_command(core, argv):
    """把启动器参数翻译成实际命令（等价于开发态「cd 进核心目录再执行」）"""
    python = _resolve_python(core)
    if not argv:
        return [python, "main.py"]  # 无参数 → 交互菜单
    if argv[0] == "script":
        if len(argv) < 2:
            print("[错误] 用法: runner.exe script <相对脚本路径> [参数...]")
            sys.exit(2)
        return [python, argv[1], *argv[2:]]  # 运行核心目录内的脚本
    return [python, "main.py", *argv]  # add / sync / opr ...


def main():
    # 输出统一走 UTF-8：即使 stdout 被重定向成管道（被上层捕获）也不受本地代码页影响
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass

    core = _resolve_core()
    # 长路径优先：需求目录 → 核心目录 → 其父目录
    _PLACEHOLDERS.extend([
        (REQUIREMENTS_DIR, "<templates>"),
        (str(core), "<app>"),
        (str(core.parent), "<app>"),
    ])

    cmd = _build_command(core, sys.argv[1:])
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
    try:
        proc = subprocess.Popen(
            cmd, cwd=str(core), env=env,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, encoding="utf-8", errors="replace", bufsize=1,
        )
    except FileNotFoundError:
        print(f"[错误] 未找到 Python 解释器: {cmd[0]}")
        return 1

    for line in proc.stdout:
        sys.stdout.write(_mask(line))
        sys.stdout.flush()
    return proc.wait()


if __name__ == "__main__":
    sys.exit(main())
