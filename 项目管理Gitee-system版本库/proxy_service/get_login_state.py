# -*- coding: utf-8 -*-
"""
一键获取领星登录态脚本

自动完成：CDP 连接浏览器 → 自动登录领星（含弹窗处理）→ 捕获 auth-token/company_id/uid
→ 写入 Redis（或内存），并可选择同步写入 .env 的 LX_AUTH_TOKEN

用法:
    python get_login_state.py                          # 使用 .env 的 LX_USERNAME/LX_PASSWORD
    python get_login_state.py -u 账号 -p 密码          # 显式指定领星账号密码
    python get_login_state.py --env                    # 额外写入 .env 的 LX_AUTH_TOKEN
    python get_login_state.py --user lx_admin          # 指定代理账号（默认 admin）

前置条件:
    1. 浏览器已启动: python -m browser_api.browser_starter --port 18800（或本项目 scripts/start_browser.py）
    2. 依赖已安装: pip install playwright requests python-dotenv redis

输出:
    成功后打印 token/company_id/uid，并写入存储
"""
import argparse
import base64
import json
import os
import sys

# 确保能 import 本项目的 modules
_PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _PROJECT_ROOT)

try:
    from dotenv import load_dotenv
    load_dotenv(os.path.join(_PROJECT_ROOT, ".env"))
except ImportError:
    pass

from modules import browser_auth, storage  # noqa: E402


def _mask_token(tok: str) -> str:
    """脱敏显示 token"""
    return f"{tok[:12]}...{tok[-6:]}" if len(tok) > 20 else tok


def main():
    parser = argparse.ArgumentParser(description="一键获取领星登录态")
    parser.add_argument("-u", "--username", default=None, help="领星账号（默认读 .env 的 LX_USERNAME）")
    parser.add_argument("-p", "--password", default=None, help="领星密码（默认读 .env 的 LX_PASSWORD）")
    parser.add_argument("--user", default="admin", help="代理账号 ID（登录态绑定到该账号下，默认 admin）")
    parser.add_argument("--env", action="store_true", help="同时把 auth-token 写入 .env 的 LX_AUTH_TOKEN")
    args = parser.parse_args()

    username = args.username or os.getenv("LX_USERNAME", "")
    password = args.password or os.getenv("LX_PASSWORD", "")
    if not username:
        print("[错误] 未提供领星账号：请用 -u 指定，或配置 .env 的 LX_USERNAME")
        sys.exit(1)

    print("=" * 56)
    print("领星登录态一键获取")
    print("=" * 56)
    print(f"[1/4] 连接 CDP 浏览器 (port {browser_auth.config.LX_CDP_PORT}) ...")
    try:
        browser_auth._ensure_browser()
    except Exception as e:
        print(f"[错误] 浏览器连接失败: {e}")
        print("      请先启动浏览器，例如: python -m browser_api.browser_starter --port 18800")
        sys.exit(1)
    print("[OK] 浏览器已连接")

    print("[2/4] 自动登录领星并捕获登录态 ...")
    print(f"      账号: {username}")
    try:
        state = browser_auth.auto_login(args.user, username, password)
    except Exception as e:
        print(f"[错误] 自动登录失败: {e}")
        sys.exit(1)

    print("[3/4] 登录态已写入存储:")
    print(f"      代理账号   : {args.user}")
    print(f"      auth-token : {_mask_token(state['token'])}")
    print(f"      company_id : {state.get('company_id')}")
    print(f"      uid        : {state.get('uid')}")

    # 存储模式
    redis_ok = storage.is_redis_available()
    print(f"[4/4] 存储方式: {'Redis' if redis_ok else '内存（未启用 Redis，重启会丢失）'}")

    # 可选写入 .env
    if args.env:
        env_path = os.path.join(_PROJECT_ROOT, ".env")
        lines = []
        if os.path.exists(env_path):
            with open(env_path, "r", encoding="utf-8") as f:
                lines = f.readlines()
        found = False
        out = []
        for line in lines:
            if line.strip().startswith("LX_AUTH_TOKEN=") or line.strip().startswith("# LX_AUTH_TOKEN"):
                out.append(f"LX_AUTH_TOKEN={state['token']}\n")
                found = True
            else:
                out.append(line)
        if not found:
            out.append(f"\nLX_AUTH_TOKEN={state['token']}\n")
        with open(env_path, "w", encoding="utf-8") as f:
            f.writelines(out)
        print(f"      已写入 .env 的 LX_AUTH_TOKEN")

    print("\n" + "=" * 56)
    print(f"✅ 登录态获取成功！后续 /api/proxy 调用将自动携带该登录态")
    print("=" * 56)


if __name__ == "__main__":
    main()
