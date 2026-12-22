# -*- coding: utf-8 -*-
"""
测试图片命名分类器
用途：输入文件名，查看分类结果
支持命令行参数测试和交互式输入
"""
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from core.namer import classify_image


def print_classify(filename):
    """打印一张图片的分类结果"""
    stem = os.path.splitext(filename)[0]
    cls = classify_image(stem)

    print(f"\n{'='*50}")
    print(f"文件名: {filename}")
    print(f"不含扩展名: {stem}")
    print(f"{'='*50}")
    print(f"  是否中文命名:    {'Y' if cls['is_chinese'] else 'N'}")
    print(f"  是否数字命名:    {'Y' if cls['is_digit'] else 'N'}")

    if cls["is_digit"]:
        print(f"  数字编号:        {cls['digit_number']}")
        print(f"  横杠格式:        {'Y' if cls['digit_has_dash'] else 'N'}")

    if cls["is_chinese"]:
        print(f"  是否主图:        {'Y' if cls['is_main'] else 'N'}")
        print(f"  优先级:          {cls['priority']}（{_priority_name(cls['priority'])}）")
        print(f"  匹配关键词:      {cls['priority_keyword']!r}")
        print(f"  末尾数字:        {cls['tail_number']}")


def _priority_name(p):
    names = {0: "主图", 1: "详情/内容", 2: "尺寸/尺寸图+数量图",
             3: "细节", 4: "拼图", 5: "使用/操作/步骤/组装"}
    return names.get(p, "未识别")


def main():
    # 命令行参数模式
    if len(sys.argv) > 1:
        for fname in sys.argv[1:]:
            print_classify(fname)
        return

    # 预设测试示例
    test_files = [
        "主图.jpg",
        "主图_产品名.jpg",
        "详情图.jpg",
        "内容图.jpg",
        "尺寸图.jpg",
        "尺寸图+数量图.jpg",
        "细节图.jpg",
        "细节图2.jpg",
        "拼图1.jpg",
        "拼图2.jpg",
        "拼图10.jpg",
        "使用图.jpg",
        "操作图.jpg",
        "步骤图.jpg",
        "组装图.jpg",
        "1-.jpg",
        "2-.jpg",
        "1.jpg",
        "2.jpg",
        "12.jpg",
        "12345.png",
    ]

    print("=" * 50)
    print("图片命名分类器测试")
    print("=" * 50)
    print(f"\n共 {len(test_files)} 个测试文件\n")

    print(f"{'文件名':<25} {'中文':<5} {'数字':<5} {'主图':<5} {'优先级':<8} {'关键词':<10} {'数字编号':<8} {'末尾数字'}")
    print("-" * 75)

    for fname in test_files:
        stem = os.path.splitext(fname)[0]
        cls = classify_image(stem)
        cn = "Y" if cls["is_chinese"] else ""
        dg = "Y" if cls["is_digit"] else ""
        mn = "Y" if cls["is_main"] else ""
        print(
            f"{fname:<25} "
            f"{cn:<5} "
            f"{dg:<5} "
            f"{mn:<5} "
            f"{_priority_name(cls['priority']):<8} "
            f"{cls['priority_keyword']:<10} "
            f"{str(cls['digit_number']) if cls['digit_number'] is not None else '':<8} "
            f"{cls['tail_number']}"
        )

    print("\n提示: 也可以传文件名参数测试，如: python test_namer.py \"拼图1.jpg\" \"1-.jpg\"")


if __name__ == "__main__":
    main()
