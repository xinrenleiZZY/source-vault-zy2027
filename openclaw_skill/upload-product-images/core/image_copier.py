# -*- coding: utf-8 -*-
"""
图片复制模块
职责：从 NAS 选取图片后，复制到本地项目 /images/{ASIN}/ 目录下
     避免 NAS 网络波动导致上传失败
"""
import os
import shutil
import time

from utils.logger import log_info, log_error


# 本地图片根目录
LOCAL_IMAGE_ROOT = os.path.join(os.path.dirname(os.path.dirname(__file__)), "images")


def copy_selected_images(asin: str, positions: dict) -> dict:
    """
    将选取的 7 张图片从 NAS 复制到本地 /images/{ASIN}/

    参数:
        asin: ASIN
        positions: {1: "\\192.168.40.3\\00运营美工组\\...\\主图.jpg", 2: "\\192.168.40.3\\00运营美工组\\...\\1.jpg", ...}

    返回:
        {1: "E:\\...\\images\\B0XXXXX\\主图.jpg", 2: "E:\\...\\images\\B0XXXXX\\1.jpg", ...}
    """
    local_dir = os.path.join(LOCAL_IMAGE_ROOT, asin)
    os.makedirs(local_dir, exist_ok=True)

    local_positions = {}
    for slot, nas_path in positions.items():
        filename = os.path.basename(nas_path)
        local_path = os.path.join(local_dir, filename)

        # 如果本地已有且大小一致就跳过
        if os.path.exists(local_path):
            try:
                if os.path.getsize(local_path) == os.path.getsize(nas_path):
                    log_info(f"  [{slot}] 本地已存在，跳过: {filename}")
                    local_positions[slot] = local_path
                    continue
            except Exception:
                pass

        log_info(f"  [{slot}] 复制中: {filename}")
        try:
            shutil.copy2(nas_path, local_path)
            local_positions[slot] = local_path
        except Exception as e:
            log_error(f"  [{slot}] 复制失败: {e}")
            # 复制失败就还用 NAS 路径，让上传时再尝试
            local_positions[slot] = nas_path

    return local_positions
