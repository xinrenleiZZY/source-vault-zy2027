# -*- coding: utf-8 -*-
"""
图片命名分类与优先级解析模块
职责：分析图片文件名，判断命名类型、提取编号、匹配优先级关键词
"""
import re

from config import KEYWORD_PRIORITY_MAP, UNKNOWN_PRIORITY, MAIN_IMAGE_KEYWORD


def has_chinese(text: str) -> bool:
    """判断字符串是否包含中文字符"""
    return bool(re.search(r'[\u4e00-\u9fff]', text))


def extract_digit_info(filename_stem: str) -> dict | None:
    """
    提取数字命名信息

    返回示例:
        {"number": 1, "has_dash": True}   -> "1-"
        {"number": 2, "has_dash": False}  -> "2"
        None                               -> 非数字命名
    """
    text = filename_stem.strip()

    # 纯数字： "1", "2", "3" ...
    if re.match(r'^\d+$', text):
        return {"number": int(text), "has_dash": False}

    # 数字+横杠： "1-", "2-", "3-" ...
    m = re.match(r'^(\d+)-+$', text)
    if m:
        return {"number": int(m.group(1)), "has_dash": True}

    return None


def extract_tail_number(filename_stem: str) -> int:
    """
    提取文件名末尾数字（用于同优先级多张图片排序）
    例如: "拼图1" -> 1, "拼图2" -> 2, "细节图" -> 0（无数字）
    """
    nums = re.findall(r'\d+', filename_stem)
    if nums:
        return int(nums[-1])
    return 0


def get_priority(filename_stem: str) -> tuple[int, str]:
    """
    获取中文命名图的优先级

    返回: (优先级等级, 匹配的关键词)
    - 返回优先级来自 config.KEYWORD_PRIORITY_MAP
    - 未匹配任何关键词返回 config.UNKNOWN_PRIORITY

    若单张图片同时命中多个关键词，按最高优先级（数字最小）归类
    """
    matched_priority = UNKNOWN_PRIORITY
    matched_keyword = ""

    for keyword, priority in KEYWORD_PRIORITY_MAP.items():
        if keyword in filename_stem:
            if priority < matched_priority:
                matched_priority = priority
                matched_keyword = keyword

    return matched_priority, matched_keyword


def classify_image(filename_stem: str) -> dict:
    """
    完整分析图片命名，返回分类结果

    返回:
        {
            "is_chinese": bool,         # 是否为中文命名图
            "is_digit": bool,           # 是否为数字命名图
            "digit_number": int|None,   # 数字编号（仅数字命名图）
            "digit_has_dash": bool,     # 是否带横杠（仅数字命名图）
            "priority": int,            # 中文命名优先级 (0-5 或 99)
            "priority_keyword": str,    # 匹配到的关键词
            "tail_number": int,         # 文件名末尾数字
            "is_main": bool,           # 是否为主图
        }
    """
    result = {
        "is_chinese": False,
        "is_digit": False,
        "digit_number": None,
        "digit_has_dash": False,
        "priority": UNKNOWN_PRIORITY,
        "priority_keyword": "",
        "tail_number": 0,
        "is_main": False,
    }

    has_cn = has_chinese(filename_stem)
    digit_info = extract_digit_info(filename_stem)

    if has_cn:
        result["is_chinese"] = True
        priority, keyword = get_priority(filename_stem)
        result["priority"] = priority
        result["priority_keyword"] = keyword
        result["is_main"] = (priority == 0)
        result["tail_number"] = extract_tail_number(filename_stem)

    if digit_info is not None:
        result["is_digit"] = True
        result["digit_number"] = digit_info["number"]
        result["digit_has_dash"] = digit_info["has_dash"]

    return result


def sort_by_priority_and_tail(images: list[dict]) -> list[dict]:
    """
    按优先级排序中文命名图
    规则：
        1. 优先级数字越小越靠前（主图0 > 详情1 > 尺寸2 > ...）
        2. 同一优先级，按文件名末尾数字升序排列
        3. 无末尾数字的排最前（tail_number=0）
    """
    return sorted(images, key=lambda x: (x["classify"]["priority"], x["classify"]["tail_number"]))
