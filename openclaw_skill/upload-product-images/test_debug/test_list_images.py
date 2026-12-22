# -*- coding: utf-8 -*-
"""
测试读取 ASIN 文件夹内所有图片
用途：按顺序展示所有图片的分类结果（中文命名/数字命名/主图/优先级）
"""
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from config import NAS_BASE_PATH, NAS_USERNAME, NAS_PASSWORD
from utils.logger import setup_logger, log_info
from utils.nas_connector import ensure_nas_connected
from core.image_reader import list_images_in_folder, find_asin_folder
from core.namer import classify_image
from core.validator import validate_images
from core.image_selector import ImageSelector


def main():
    if len(sys.argv) < 2:
        print("用法: python test_list_images.py B0XXXXX")
        sys.exit(1)

    asin = sys.argv[1].strip().upper()
    setup_logger()

    # 连接 NAS 并找文件夹
    ensure_nas_connected(NAS_BASE_PATH, NAS_USERNAME, NAS_PASSWORD)
    folder = find_asin_folder(NAS_BASE_PATH, asin)

    if not folder:
        print(f"[失败] 未找到 ASIN={asin} 的文件夹")
        return

    # 读取图片
    images = list_images_in_folder(folder)

    print("=" * 70)
    print(f"文件夹: {os.path.basename(folder)}")
    print(f"图片总数: {len(images)} 张")
    print("=" * 70)

    if not images:
        print("（空）")
        return

    # 对每张图片进行分类并输出
    print(f"{'序号':<4} {'文件名':<30} {'类型':<8} {'主图':<5} {'数字':<6} {'优先级':<6} {'关键词'}")
    print("-" * 70)

    chinese_count = 0
    digit_count = 0
    main_count = 0

    for idx, img in enumerate(images, 1):
        cls = classify_image(img["filename_stem"])
        is_main = "Y" if cls["is_main"] else ""

        type_str = ""
        digit_str = ""
        priority_str = ""
        keyword_str = ""

        if cls["is_chinese"]:
            type_str = "中文"
            chinese_count += 1
            priority_str = str(cls["priority"])
            keyword_str = cls["priority_keyword"]
            if cls["is_main"]:
                main_count += 1
                is_main = "Y"

        if cls["is_digit"]:
            digit_str = f"{cls['digit_number']}{'-' if cls['digit_has_dash'] else ''}"
            type_str += "+数字" if cls["is_chinese"] else "数字"
            digit_count += 1

        print(f"{idx:<4} {img['filename']:<30} {type_str:<8} {is_main:<5} {digit_str:<6} {priority_str:<6} {keyword_str}")

    print("-" * 70)
    print(f"汇总: 共{len(images)}张 | 中文命名{chinese_count}张（含主图{main_count}）| 数字命名{digit_count}张")

    # ========== 校验 + 选取 ==========
    print(f"\n{'='*70}")
    print(f"图片选取规则验证")
    print(f"{'='*70}")

    validation = validate_images(images)
    if not validation["valid"]:
        print(f"\n[不通过] 启动条件校验失败: {validation['reason']}")
        return

    print(f"[通过] 启动条件校验（中文命名{chinese_count}张, 数字命名{digit_count}张, 含主图{main_count}张）")

    selector = ImageSelector(images)
    result = selector.select()

    if not result["success"]:
        print(f"\n[失败] 图片选取失败: {result['summary']}")
        return

    print(f"\n[成功] 7 张图片选取结果（按上传顺序）:")
    print("-" * 70)
    print(f"{'上传位置':<10} {'文件名':<30} {'来源说明'}")
    print("-" * 70)
    for slot in range(1, 8):
        fname = result["position_files"].get(slot, "（空）")
        # 从 detail_log 里提取该位置的说明
        source = ""
        for line in result["detail_log"]:
            if line.startswith(f"位置{slot} "):
                source = line.split(" ", 2)[-1] if len(line.split(" ", 2)) > 2 else ""
                break
        print(f"位置{slot:<6} {fname:<30} {source}")

    print("-" * 70)
    print(f"\n详细选取过程日志:")
    for line in result["detail_log"]:
        print(f"  {line}")

    print(f"\n{'='*70}")


if __name__ == "__main__":
    main()
