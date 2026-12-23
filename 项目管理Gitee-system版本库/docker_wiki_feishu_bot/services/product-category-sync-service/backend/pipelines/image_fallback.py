"""采购对接表没解出产品图时，用分类表「产品效果图」列的图兜底。

只有 `not draft.has_image` 的草稿才会去下载，每个产品最多 1 张；按 `fileToken`
命名，同名文件已存在就不再重复下载。
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Mapping

from automation_portal_common.errors import FeishuError

from ..models import ProductDraft
from .taxonomy_index import TaxonomySnapshot

__all__ = ["apply_fallback_images"]

_PREFIX = "fallback_"
_SUFFIX = ".png"


def _token_by_name(snapshot: TaxonomySnapshot) -> dict[str, str]:
    """产品名 → 备用图 fileToken（只保留有图的待处理行）。"""
    return {
        group.product_name: group.image_token
        for group in snapshot.pending_groups
        if group.product_name and group.image_token
    }


def _download(media: Any, token: str, image_dir: Path) -> Path | None:
    """把备用图下载到 `image_dir`；同 token 文件已在就跳过下载。

    Args:
        media: `MediaClient`。
        token: 「产品效果图」的 fileToken。
        image_dir: 图片落盘目录。

    Returns:
        本地路径；下载失败返回 None。
    """
    dest = image_dir / f"{_PREFIX}{token}{_SUFFIX}"
    if dest.is_file():
        return dest
    try:
        media.download_to(token, dest)
    except (FeishuError, OSError):
        return None
    return dest


def apply_fallback_images(
    drafts: Mapping[str, ProductDraft],
    snapshot: TaxonomySnapshot,
    *,
    media: Any,
    image_dir: Path,
    logger: Any = None,
) -> dict[str, ProductDraft]:
    """给没有产品图的草稿补上「产品效果图」列的图。

    Args:
        drafts: 产品名 → 采购表草稿。
        snapshot: 类目快照（取 `pending_groups[].image_token`）。
        media: 提供 `download_to(file_token, dest)` 的客户端。
        image_dir: 备用图落盘目录。
        logger: 日志器；None 时不记日志。

    Returns:
        新草稿字典：补上图的条目 `image_paths` 变为 `(备用图路径,)`。
    """
    tokens = _token_by_name(snapshot)
    out: dict[str, ProductDraft] = {}
    for name, draft in drafts.items():
        token = "" if draft.has_image else tokens.get(name, "")
        if not token:
            out[name] = draft
            continue
        path = _download(media, token, image_dir)
        if path is None:
            if logger is not None:
                logger.error(f"{name}：产品效果图下载失败 token={token}")
            out[name] = draft
            continue
        if logger is not None:
            logger.info(f"{name}：采购表没图，已用产品效果图兜底 {path.name}")
        out[name] = draft.model_copy(update={"image_paths": (str(path),)})
    return out
