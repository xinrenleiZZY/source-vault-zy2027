# -*- coding: utf-8 -*-
"""
测试图片复制功能：从 NAS 选取 → 复制到本地 /images/{ASIN}/

用法:
    python test_image_copy.py
    python test_image_copy.py --asin B0H1BYW6XB
"""
import sys
import os
import argparse

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from utils.logger import setup_logger, log_info, log_error
from core.image_copier import copy_selected_images, LOCAL_IMAGE_ROOT
from main import select_images_for_asin


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--asin", default="B0H1BYW6XB", help="ASIN")
    args = parser.parse_args()

    setup_logger()

    asin = args.asin.upper()
    log_info(f"测试 ASIN: {asin}")

    # 阶段1: NAS 选取图片
    log_info("阶段1: NAS 选取图片...")
    select_result = select_images_for_asin(asin)
    if not select_result["success"]:
        log_error(f"选取失败: {select_result['summary']}")
        return

    log_info(f"选取成功，文件夹: {select_result.get('folder', '?')}")

    # 打印所有路径
    positions = select_result["positions"]
    log_info("\n本地图片路径:")
    for slot in sorted(positions.keys()):
        path = positions[slot]
        fname = os.path.basename(path)
        exists = os.path.exists(path)
        size = os.path.getsize(path) if exists else 0
        log_info(f"  位置{slot}: {fname} ({size} bytes) {'✅' if exists else '❌'}")

    # 检查本地目录
    local_dir = os.path.join(LOCAL_IMAGE_ROOT, asin)
    if os.path.isdir(local_dir):
        files = os.listdir(local_dir)
        log_info(f"\n本地图片目录: {local_dir}")
        log_info(f"  文件数: {len(files)}")
        for f in files:
            fpath = os.path.join(local_dir, f)
            log_info(f"    {f} ({os.path.getsize(fpath)} bytes)")
    else:
        log_info(f"\n本地目录不存在: {local_dir}")

    log_info("\n测试完成")


if __name__ == "__main__":
    main()
