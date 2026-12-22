# -*- coding: utf-8 -*-
"""透明计划 Skill 工具：管理项目 .env 配置（账号/密码/领星 Cookie）

OpenClaw AI 可通过本脚本查看或修改透明计划项目的环境配置，避免手改文件出错。

用法：
    python scripts/update_env.py list                    # 列出全部键（隐藏敏感值）
    python scripts/update_env.py get KEY                 # 查看某个键
    python scripts/update_env.py set KEY VALUE           # 设置/新增某个键
    python scripts/update_env.py set-cookie VALUE        # 快捷更新 AK_FULL_COOKIE（领星登录态）
    python scripts/update_env.py file                    # 打印 .env 文件路径

常用键：
    AK_FULL_COOKIE      领星完整 Cookie（fetch API 用，可运行领星自动登录后自动更新）
    ZINIAO_USERNAME     紫鸟/领星账号
    ZINIAO_PASSWORD     紫鸟/领星密码
"""
import os
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
ENV_FILE = PROJECT_ROOT / ".env"

# 需要脱敏显示的键（只显示前 8 个字符 + 长度）
SENSITIVE = ("AK_FULL_COOKIE", "PASSWORD", "SECRET", "TOKEN")


def load_lines() -> list:
    if not ENV_FILE.exists():
        return []
    return ENV_FILE.read_text(encoding="utf-8").splitlines()


def save_lines(lines: list):
    ENV_FILE.parent.mkdir(parents=True, exist_ok=True)
    ENV_FILE.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"[env] 已保存: {ENV_FILE}")


def get_key_value(lines: list, key: str) -> tuple:
    """返回 (index, value)；不存在返回 (-1, "")"""
    for i, line in enumerate(lines):
        if line.strip().startswith(f"{key}="):
            return i, line.split("=", 1)[1].strip().strip("'\"")
    return -1, ""


def mask(key: str, value: str) -> str:
    if not value:
        return "(空)"
    if any(s in key.upper() for s in SENSITIVE):
        return f"{value[:8]}...（共{len(value)}字符）"
    return value


def cmd_list(lines: list):
    print(f".env 文件: {ENV_FILE}")
    if not lines:
        print("（空）")
        return
    for line in lines:
        s = line.strip()
        if not s or s.startswith("#") or "=" not in s:
            print(s)
            continue
        k, v = s.split("=", 1)
        print(f"  {k} = {mask(k, v.strip().strip(chr(39)+chr(34)))}")


def cmd_get(lines: list, key: str):
    _, v = get_key_value(lines, key)
    print(f"{key} = {mask(key, v)}")


def cmd_set(lines: list, key: str, value: str):
    if not key or "=" in key or " " in key:
        print(f"[错误] 非法键名: {key!r}")
        sys.exit(1)
    idx, _ = get_key_value(lines, key)
    new_line = f"{key}={value}"
    if idx >= 0:
        lines[idx] = new_line
    else:
        lines.append(new_line)
    save_lines(lines)
    print(f"[env] {key} 已更新 = {mask(key, value)}")


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 1
    lines = load_lines()
    action = sys.argv[1]
    if action == "list":
        cmd_list(lines)
    elif action == "file":
        print(ENV_FILE)
    elif action == "get" and len(sys.argv) >= 3:
        cmd_get(lines, sys.argv[2])
    elif action == "set" and len(sys.argv) >= 4:
        cmd_set(lines, sys.argv[2], sys.argv[3])
    elif action == "set-cookie" and len(sys.argv) >= 3:
        cmd_set(lines, "AK_FULL_COOKIE", sys.argv[2])
    else:
        print(__doc__)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
