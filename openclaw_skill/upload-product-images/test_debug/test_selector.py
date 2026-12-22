# -*- coding: utf-8 -*-
"""
测试图片选取规则引擎
用途：用模拟数据测试 7 张图片的选取逻辑和 ABCD 规则
支持多种测试场景
"""
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from core.namer import classify_image
from core.validator import validate_images
from core.image_selector import ImageSelector
from utils.logger import setup_logger, log_info


def run_test_case(name, test_images):
    """运行一个测试用例"""
    print(f"\n{'='*60}")
    print(f"测试场景: {name}")
    print(f"{'='*60}")
    print(f"图片列表:")
    for img in test_images:
        cls = classify_image(img["filename_stem"])
        info = []
        if cls["is_chinese"]:
            info.append(f"中文(优先级={cls['priority']}, 关键词={cls['priority_keyword']})")
        if cls["is_digit"]:
            info.append(f"数字(编号={cls['digit_number']}, 格式={'带横杠' if cls['digit_has_dash'] else '纯数字'})")
        print(f"  {img['filename']:<20} -> {', '.join(info)}")

    # 校验
    validation = validate_images(test_images)
    if validation["valid"]:
        print(f"\n校验结果: 通过")
    else:
        print(f"\n校验结果: 不通过 - {validation['reason']}")
    if not validation["valid"]:
        return

    # 选取
    selector = ImageSelector(test_images)
    result = selector.select()

    if result["success"]:
        print(f"\n选取结果: 成功")
        for slot in range(1, 8):
            fname = result["position_files"].get(slot, "（空）")
            print(f"  位置{slot} -> {fname}")
    else:
        print(f"\n选取结果: 失败 - {result['summary']}")
        return

    print()
    for line in result["detail_log"]:
        print(f"  {line}")


def main():
    setup_logger()

    # ========== 测试用例1: 标准场景（需求文档示例） ==========
    test1 = [
        {"filename": "主图.jpg", "filename_stem": "主图", "filepath": "mock/主图.jpg", "ext": ".jpg"},
        {"filename": "详情图.jpg", "filename_stem": "详情图", "filepath": "mock/详情图.jpg", "ext": ".jpg"},
        {"filename": "细节图.jpg", "filename_stem": "细节图", "filepath": "mock/细节图.jpg", "ext": ".jpg"},
        {"filename": "拼图1.jpg", "filename_stem": "拼图1", "filepath": "mock/拼图1.jpg", "ext": ".jpg"},
        {"filename": "拼图2.jpg", "filename_stem": "拼图2", "filepath": "mock/拼图2.jpg", "ext": ".jpg"},
        {"filename": "1-.jpg", "filename_stem": "1-", "filepath": "mock/1-.jpg", "ext": ".jpg"},
        {"filename": "2-.jpg", "filename_stem": "2-", "filepath": "mock/2-.jpg", "ext": ".jpg"},
        {"filename": "3.jpg", "filename_stem": "3", "filepath": "mock/3.jpg", "ext": ".jpg"},
    ]
    run_test_case("标准场景（4张中文图+4张数字图=8张）", test1)

    # ========== 测试用例2: 只有1张中文命名图（情况A） ==========
    test2 = [
        {"filename": "主图.jpg", "filename_stem": "主图", "filepath": "mock/主图.jpg", "ext": ".jpg"},
        {"filename": "拼图1.jpg", "filename_stem": "拼图1", "filepath": "mock/拼图1.jpg", "ext": ".jpg"},
        {"filename": "1-.jpg", "filename_stem": "1-", "filepath": "mock/1-.jpg", "ext": ".jpg"},
        {"filename": "2-.jpg", "filename_stem": "2-", "filepath": "mock/2-.jpg", "ext": ".jpg"},
        {"filename": "3-.jpg", "filename_stem": "3-", "filepath": "mock/3-.jpg", "ext": ".jpg"},
        {"filename": "4-.jpg", "filename_stem": "4-", "filepath": "mock/4-.jpg", "ext": ".jpg"},
        {"filename": "5-.jpg", "filename_stem": "5-", "filepath": "mock/5-.jpg", "ext": ".jpg"},
    ]
    run_test_case("情况A：1张中文图（不含主图）→ 位置3", test2)

    # ========== 测试用例3: 3张中文命名图（情况C） ==========
    test3 = [
        {"filename": "主图.jpg", "filename_stem": "主图", "filepath": "mock/主图.jpg", "ext": ".jpg"},
        {"filename": "详情图.jpg", "filename_stem": "详情图", "filepath": "mock/详情图.jpg", "ext": ".jpg"},
        {"filename": "细节图.jpg", "filename_stem": "细节图", "filepath": "mock/细节图.jpg", "ext": ".jpg"},
        {"filename": "拼图1.jpg", "filename_stem": "拼图1", "filepath": "mock/拼图1.jpg", "ext": ".jpg"},
        {"filename": "1-.jpg", "filename_stem": "1-", "filepath": "mock/1-.jpg", "ext": ".jpg"},
        {"filename": "2-.jpg", "filename_stem": "2-", "filepath": "mock/2-.jpg", "ext": ".jpg"},
        {"filename": "3-.jpg", "filename_stem": "3-", "filepath": "mock/3-.jpg", "ext": ".jpg"},
    ]
    run_test_case("情况C：3张中文图（不含主图）→ 位置4,5,6", test3)

    # ========== 测试用例4: 验证不通过（不足5张） ==========
    test4 = [
        {"filename": "主图.jpg", "filename_stem": "主图", "filepath": "mock/主图.jpg", "ext": ".jpg"},
        {"filename": "详情图.jpg", "filename_stem": "详情图", "filepath": "mock/详情图.jpg", "ext": ".jpg"},
        {"filename": "1-.jpg", "filename_stem": "1-", "filepath": "mock/1-.jpg", "ext": ".jpg"},
    ]
    run_test_case("条件不满足：仅3张图片（<5）", test4)

    # ========== 测试用例5: 无主图 ==========
    test5 = [
        {"filename": "详情图.jpg", "filename_stem": "详情图", "filepath": "mock/详情图.jpg", "ext": ".jpg"},
        {"filename": "细节图.jpg", "filename_stem": "细节图", "filepath": "mock/细节图.jpg", "ext": ".jpg"},
        {"filename": "1-.jpg", "filename_stem": "1-", "filepath": "mock/1-.jpg", "ext": ".jpg"},
        {"filename": "2-.jpg", "filename_stem": "2-", "filepath": "mock/2-.jpg", "ext": ".jpg"},
        {"filename": "3-.jpg", "filename_stem": "3-", "filepath": "mock/3-.jpg", "ext": ".jpg"},
        {"filename": "4-.jpg", "filename_stem": "4-", "filepath": "mock/4-.jpg", "ext": ".jpg"},
        {"filename": "5-.jpg", "filename_stem": "5-", "filepath": "mock/5-.jpg", "ext": ".jpg"},
    ]
    run_test_case("无主图 -> 选取失败", test5)


if __name__ == "__main__":
    main()
