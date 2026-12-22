# -*- coding: utf-8 -*-
"""
NAS 图片文件夹读取模块
职责：读取 NAS 指定路径下的图片文件列表，返回图片文件名和路径信息
"""
import os

from config import IMAGE_EXTENSIONS, FOLDER_PROCESS_KEYWORD
from utils.logger import log_info, log_warn


def list_images_in_folder(folder_path: str) -> list[dict]:
    """
    读取指定文件夹下的所有图片文件

    返回: list[dict]，每个元素:
        {
            "filename": "1.jpg",
            "filename_stem": "1",
            "filepath": "C:/.../1.jpg",
            "ext": ".jpg",
        }
    """
    if not os.path.exists(folder_path):
        raise FileNotFoundError(f"文件夹不存在: {folder_path}")
    if not os.path.isdir(folder_path):
        raise NotADirectoryError(f"路径不是文件夹: {folder_path}")

    images = []
    for fname in os.listdir(folder_path):
        filepath = os.path.join(folder_path, fname)
        if not os.path.isfile(filepath):
            continue
        ext = os.path.splitext(fname)[1].lower()
        if ext not in IMAGE_EXTENSIONS:
            continue
        images.append({
            "filename": fname,
            "filename_stem": os.path.splitext(fname)[0],
            "filepath": filepath,
            "ext": ext,
        })

    images.sort(key=lambda x: x["filename"])
    return images


def find_asin_folder(nas_base_path: str, asin: str) -> str | None:
    """
    在 NAS 根目录下查找包含 ASIN 的文件夹
    匹配规则（来自 config.FOLDER_PROCESS_KEYWORD）：
      1. 优先选择同时包含 ASIN 和 FOLDER_PROCESS_KEYWORD 的文件夹
      2. 如果多个满足条件，默认选择第一个（按文件名排序）

    返回: 匹配到的文件夹完整路径，没找到返回 None
    """
    if not os.path.exists(nas_base_path):
        raise FileNotFoundError(f"NAS 路径不存在: {nas_base_path}")

    all_asin_folders = []
    asin_and_process_folders = []

    for entry in os.listdir(nas_base_path):
        entry_path = os.path.join(nas_base_path, entry)
        if not os.path.isdir(entry_path):
            continue
        if asin in entry:
            all_asin_folders.append(entry_path)
            if FOLDER_PROCESS_KEYWORD in entry:
                asin_and_process_folders.append(entry_path)

    log_info(f"NAS 搜索 ASIN={asin}，根目录={nas_base_path}")
    log_info(f"  包含 ASIN 的文件夹共 {len(all_asin_folders)} 个:")
    for f in all_asin_folders:
        tag = f" Y 含'{FOLDER_PROCESS_KEYWORD}'" if FOLDER_PROCESS_KEYWORD in f else ""
        log_info(f"    - {os.path.basename(f)}{tag}")

    if asin_and_process_folders:
        selected = asin_and_process_folders[0]
        if len(asin_and_process_folders) > 1:
            log_warn(f"  同时含'{FOLDER_PROCESS_KEYWORD}'的文件夹有 {len(asin_and_process_folders)} 个，默认选择第一个")
        log_info(f"  选择结果: {os.path.basename(selected)}")
        return selected

    if all_asin_folders:
        selected = all_asin_folders[0]
        log_info(f"  选择结果: {os.path.basename(selected)}（不含'{FOLDER_PROCESS_KEYWORD}'关键词）")
        return selected

    log_info(f"  未找到匹配 ASIN={asin} 的文件夹")
    return None


def find_asin_folder_flexible(nas_base_path: str, asin: str) -> str | None:
    """
    灵活匹配 ASIN 文件夹（宽松版）
    只需文件夹名包含 ASIN 即可，不强制要求 FOLDER_PROCESS_KEYWORD
    """
    if not os.path.exists(nas_base_path):
        raise FileNotFoundError(f"NAS 路径不存在: {nas_base_path}")

    for entry in os.listdir(nas_base_path):
        entry_path = os.path.join(nas_base_path, entry)
        if not os.path.isdir(entry_path):
            continue
        if asin in entry:
            return entry_path

    return None
