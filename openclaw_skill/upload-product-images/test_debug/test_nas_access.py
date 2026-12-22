# -*- coding: utf-8 -*-
"""
测试 NAS 连接和目录访问
用途：检查 NAS 是否能访问，列出根目录下所有文件夹
"""
import sys
import os

# 将项目根目录加入路径
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from config import NAS_BASE_PATH, NAS_USERNAME, NAS_PASSWORD
from utils.logger import setup_logger
from utils.nas_connector import ensure_nas_connected


def main():
    setup_logger()

    print("=" * 60)
    print("NAS 连接与目录测试")
    print("=" * 60)
    print(f"  NAS 路径: {NAS_BASE_PATH}")
    print(f"  账号配置: {'已配置' if NAS_USERNAME else '未配置（走系统权限）'}")
    print("=" * 60)

    # 测试连接
    if ensure_nas_connected(NAS_BASE_PATH, NAS_USERNAME, NAS_PASSWORD):
        print(f"\n[成功] NAS 连接成功！")
    else:
        print(f"\n[失败] NAS 连接失败！")
        print("  可能原因: NAS 路径不可访问、账号密码错误、网络不通")
        return

    # 列出根目录
    print(f"\n{'='*60}")
    print(f"NAS 根目录内容: {NAS_BASE_PATH}")
    print(f"{'='*60}")

    try:
        entries = os.listdir(NAS_BASE_PATH)
        folders = [e for e in entries if os.path.isdir(os.path.join(NAS_BASE_PATH, e))]
        files = [e for e in entries if os.path.isfile(os.path.join(NAS_BASE_PATH, e))]

        print(f"  文件夹: {len(folders)} 个")
        for f in sorted(folders):
            size = f" ({'含' if '图片处理' in f else '不含'}'图片处理')"
            print(f"    [文件夹] {f}{size}")

        print(f"  文件: {len(files)} 个")
        for f in sorted(files)[:20]:  # 最多显示20个
            print(f"    [文件] {f}")
        if len(files) > 20:
            print(f"    ... 还有 {len(files) - 20} 个")

        print(f"\n总计: {len(folders)} 文件夹, {len(files)} 文件")

    except PermissionError:
        print("[失败] 权限不足，无法读取 NAS 目录")
    except Exception as e:
        print(f"[失败] 读取失败: {e}")


if __name__ == "__main__":
    main()
