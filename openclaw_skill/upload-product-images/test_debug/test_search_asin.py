# -*- coding: utf-8 -*-
"""
测试按 ASIN 搜索文件夹
用途：测试 find_asin_folder 的搜索和选择逻辑，并输出详细日志
"""
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from config import NAS_BASE_PATH, NAS_USERNAME, NAS_PASSWORD
from utils.logger import setup_logger
from utils.nas_connector import ensure_nas_connected
from core.image_reader import find_asin_folder, find_asin_folder_flexible


def main():
    if len(sys.argv) < 2:
        print("用法: python test_search_asin.py B0XXXXX")
        print("       python test_search_asin.py B0XXXXX --flexible  (宽松匹配)")
        sys.exit(1)

    asin = sys.argv[1].strip().upper()
    use_flexible = "--flexible" in sys.argv

    setup_logger()

    print("=" * 60)
    print(f"ASIN 文件夹搜索测试")
    print("=" * 60)
    print(f"  ASIN: {asin}")
    print(f"  匹配模式: {'宽松（仅含ASIN）' if use_flexible else '标准（优先含"图片处理"）'}")
    print(f"  NAS路径: {NAS_BASE_PATH}")
    print("=" * 60)

    # 连接 NAS
    ensure_nas_connected(NAS_BASE_PATH, NAS_USERNAME, NAS_PASSWORD)

    # 选择搜索函数
    search_func = find_asin_folder_flexible if use_flexible else find_asin_folder

    # 执行搜索
    result = search_func(NAS_BASE_PATH, asin)

    print()
    if result:
        print(f"[成功] 找到文件夹:")
        print(f"  路径: {result}")
        print(f"  名称: {os.path.basename(result)}")

        # 列出文件夹内图片
        print(f"\n文件夹内容:")
        for entry in sorted(os.listdir(result)):
            full = os.path.join(result, entry)
            if os.path.isfile(full):
                ext = os.path.splitext(entry)[1].lower()
                tag = ""
                if ext in {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp"}:
                    tag = " [图片]"
                elif ext in {".mp4", ".mov", ".avi"}:
                    tag = " [视频]"
                print(f"    {entry}{tag}")
            elif os.path.isdir(full):
                print(f"    [文件夹] {entry}/")
    else:
        print("[失败] 未找到匹配的文件夹")


if __name__ == "__main__":
    main()
