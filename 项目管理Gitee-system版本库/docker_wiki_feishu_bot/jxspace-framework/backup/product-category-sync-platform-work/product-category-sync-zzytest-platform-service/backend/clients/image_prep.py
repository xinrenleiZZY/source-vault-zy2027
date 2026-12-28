"""上传前把产品图压到长边 1024 / JPEG 80。

契约 §2 要求 `product_image` 传压缩图，但 `draft_loader` 解出来的是 WPS 原始图
（实测一张 4000×4000 PNG = 11.7 MB），直传会撞 Dify 的请求体上限：

    AiClientError: Dify 请求失败 HTTP 413

压缩本身对识别没有损失 —— 视觉节点看的是「有几个纸球、有没有独立配件」，
不是印刷网点。反而原图会让模型响应变慢、token 变多。
"""

from __future__ import annotations

import tempfile
from pathlib import Path

from PIL import Image

__all__ = ["PREP_DIR", "prepare_image"]

# 压缩产物放系统临时目录：不进 output（那是给用户下载的）、也不污染源图目录
PREP_DIR = Path(tempfile.gettempdir()) / "hzx_catv3_ai"

MAX_SIDE = 1024
JPEG_QUALITY = 80


class ImagePrepError(RuntimeError):
    """图片无法读取或压缩（损坏、格式不支持）。"""


def prepare_image(
    source: Path,
    *,
    max_side: int = MAX_SIDE,
    quality: int = JPEG_QUALITY,
) -> Path:
    """把图片压成长边 `max_side` 的 JPEG，返回压缩后的路径。

    同一张图重复调用会复用已有产物（按修改时间判断），批量跑 12 个产品时
    不会反复压同一份。

    Args:
        source: 原始图片路径。
        max_side: 长边上限（像素）。
        quality: JPEG 质量，80 足够看清部件，体积约为原图 1/50。

    Returns:
        压缩后的图片路径（`.jpg`）。

    Raises:
        ImagePrepError: 源文件不存在或 PIL 打不开。
    """
    if not source.is_file():
        raise ImagePrepError(f"图片不存在：{source}")
    target = PREP_DIR / f"{source.stem}_{max_side}.jpg"
    if target.is_file() and target.stat().st_mtime >= source.stat().st_mtime:
        return target
    try:
        with Image.open(source) as image:
            # JPEG 不支持透明通道；带 alpha 的图先铺白底，否则透明区会变黑
            if image.mode in ("RGBA", "LA", "P"):
                rgba = image.convert("RGBA")
                canvas = Image.new("RGB", rgba.size, (255, 255, 255))
                canvas.paste(rgba, mask=rgba.split()[-1])
                flattened = canvas
            else:
                flattened = image.convert("RGB")
            flattened.thumbnail((max_side, max_side), Image.LANCZOS)
            target.parent.mkdir(parents=True, exist_ok=True)
            flattened.save(target, "JPEG", quality=quality, optimize=True)
    except OSError as exc:
        raise ImagePrepError(f"图片无法读取或压缩：{source}；{exc}") from exc
    return target
