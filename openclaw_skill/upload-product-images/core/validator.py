# -*- coding: utf-8 -*-
"""
启动条件校验模块
职责：校验图片文件夹是否满足自动化上传的启动条件
所有阈值参数来自 config.IMAGE_RULES
"""
from config import IMAGE_RULES
from .namer import classify_image


def validate_images(images: list[dict]) -> dict:
    """
    校验启动条件

    参数:
        images: 图片文件信息列表（来自 image_reader.list_images_in_folder）

    返回:
        {
            "valid": bool,          # 是否满足启动条件
            "manual": bool,         # 是否需要转人工
            "reason": str,          # 转人工原因（如满足条件则为空）
            "details": {            # 详细统计信息
                "total_count": int,
                "chinese_count": int,
                "digit_count": int,
                "main_count": int,
                "chinese_no_main_count": int,
                "has_chinese": bool,
                "has_digit": bool,
                "all_classified": list,
            }
        }
    """
    min_count = IMAGE_RULES["min_count"]
    max_chinese = IMAGE_RULES["max_chinese_count"]

    total_count = len(images)
    all_classified = []
    chinese_count = 0
    digit_count = 0
    main_count = 0

    for img in images:
        cls = classify_image(img["filename_stem"])
        all_classified.append(cls)

        if cls["is_chinese"]:
            chinese_count += 1
            if cls["is_main"]:
                main_count += 1
        if cls["is_digit"]:
            digit_count += 1

    chinese_no_main = chinese_count - main_count
    has_chinese = chinese_count > 0
    has_digit = digit_count > 0

    details = {
        "total_count": total_count,
        "chinese_count": chinese_count,
        "digit_count": digit_count,
        "main_count": main_count,
        "chinese_no_main_count": chinese_no_main,
        "has_chinese": has_chinese,
        "has_digit": has_digit,
        "all_classified": all_classified,
    }

    # 条件1: 图片总数 >= min_count
    if total_count < min_count:
        return {
            "valid": False,
            "manual": True,
            "reason": f"图片总数不足{min_count}张（当前{total_count}张），转人工处理",
            "details": details,
        }

    # 条件2: 必须同时包含中文命名和数字命名
    if not has_chinese:
        return {
            "valid": False,
            "manual": True,
            "reason": "文件夹中没有中文命名的图片，转人工处理",
            "details": details,
        }
    if not has_digit:
        return {
            "valid": False,
            "manual": True,
            "reason": "文件夹中没有数字命名的图片，转人工处理",
            "details": details,
        }

    # 条件3: 中文命名图（含主图）> max_chinese 张，转人工
    if chinese_count > max_chinese:
        return {
            "valid": False,
            "manual": True,
            "reason": f"中文命名图（含主图）超过{max_chinese}张（当前{chinese_count}张），转人工处理",
            "details": details,
        }

    # 所有条件满足
    return {
        "valid": True,
        "manual": False,
        "reason": "",
        "details": details,
    }
