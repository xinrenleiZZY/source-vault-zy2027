import time
import logging
from typing import Callable

from . import config

logger = logging.getLogger(__name__)


def _detect_pagination_mode(body: dict) -> str:
    if not isinstance(body, dict):
        return "none"
    if "offset" in body and "length" in body:
        return "offset_length"
    if "page" in body and "pageSize" in body:
        return "page_pagesize"
    return "none"


def auto_paginate(request_fn: Callable, url: str, body: dict,
                   headers: dict, max_pages: int = 0) -> dict:
    mode = _detect_pagination_mode(body)
    if mode == "none":
        return request_fn(url, body, headers)

    if max_pages <= 0:
        max_pages = config.MAX_AUTO_PAGINATION_PAGES

    all_items = []
    total = 0
    page_count = 0

    if mode == "offset_length":
        per_page = body.get("length", config.DEFAULT_PAGE_SIZE)
        offset = body.get("offset", 0)
        original_offset = offset

        while page_count < max_pages:
            current_body = dict(body)
            current_body["offset"] = offset
            current_body["length"] = per_page

            result = request_fn(url, current_body, headers)

            if not result.get("success"):
                return result

            data = result.get("data", {})
            if isinstance(data, dict):
                items = data.get("list", data.get("items", []))
                total = data.get("total", data.get("totalCount", 0))
            elif isinstance(data, list):
                items = data
                total = len(data)
            else:
                items = []
                total = 0

            if not items:
                break

            all_items.extend(items)
            page_count += 1

            if total and len(all_items) >= total:
                break

            offset += per_page

            if len(items) < per_page:
                break

            time.sleep(0.2)

        return {
            "success": True,
            "data": all_items,
            "total": total or len(all_items),
            "pages": page_count,
            "message": f"Auto-paginated: {len(all_items)} items from {page_count} pages",
        }

    elif mode == "page_pagesize":
        page = body.get("page", 1)
        page_size = body.get("pageSize", config.DEFAULT_PAGE_SIZE)

        while page_count < max_pages:
            current_body = dict(body)
            current_body["page"] = page
            current_body["pageSize"] = page_size

            result = request_fn(url, current_body, headers)

            if not result.get("success"):
                return result

            data = result.get("data", {})
            if isinstance(data, dict):
                items = data.get("list", data.get("items", []))
                total = data.get("total", data.get("totalCount", 0))
            elif isinstance(data, list):
                items = data
                total = len(data)
            else:
                items = []
                total = 0

            if not items:
                break

            all_items.extend(items)
            page_count += 1

            if total and len(all_items) >= total:
                break

            page += 1

            if len(items) < page_size:
                break

            time.sleep(0.2)

        return {
            "success": True,
            "data": all_items,
            "total": total or len(all_items),
            "pages": page_count,
            "message": f"Auto-paginated: {len(all_items)} items from {page_count} pages",
        }

    return {"success": True, "data": [], "message": "No pagination detected"}