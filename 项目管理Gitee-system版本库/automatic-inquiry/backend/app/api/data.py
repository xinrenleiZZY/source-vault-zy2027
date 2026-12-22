"""数据查询：比价表 / 报价台账 / 客户 / 聊天记录 / 统计 / 导出。

全部是只读 SQL（repo.py），不经队列、不碰浏览器，前端随便刷。
"""

import csv
import io
import re
import time

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from openpyxl import Workbook
from openpyxl.formatting.rule import FormulaRule
from openpyxl.styles import Alignment, Font, PatternFill

from .. import rbac, repo, store
from ..security import get_current_user

router = APIRouter(prefix="/api/data", tags=["data"])

_CUSTOMER_READ_CACHE: dict[str, tuple[float, list[dict]]] = {}
_CUSTOMER_CACHE_TTL_SEC = 10.0
_CUSTOMER_CACHE_MAX_ENTRIES = 32


def _campaign_scope(user: dict) -> list[int] | None:
    visible = rbac.visible_campaign_ids(user)
    return None if visible is None else sorted(visible)


def _require_campaign_scope(user: dict, campaign_id: int | None) -> None:
    if campaign_id is None:
        return
    visible = rbac.visible_campaign_ids(user)
    if visible is not None and int(campaign_id) not in visible:
        raise HTTPException(status_code=404, detail="Not Found")


def _ts(value: str | None) -> int | None:
    """把 2026-09-01 / 1790000000000 统一成毫秒时间戳。"""
    if not value:
        return None
    v = value.strip()
    if v.isdigit():
        n = int(v)
        return n if n > 1e11 else n * 1000
    from datetime import datetime

    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d", "%Y/%m/%d"):
        try:
            return int(datetime.strptime(v, fmt).timestamp() * 1000)
        except ValueError:
            continue
    raise HTTPException(status_code=400, detail=f"无法解析时间：{value}")


def _ts_end(value: str | None) -> int | None:
    """区间终点用：只给日期（2026-10-12）时补到当天 23:59:59.999，避免把当天的消息漏掉。"""
    if not value:
        return None
    v = value.strip()
    if v.isdigit():
        return _ts(v)
    ms = _ts(v)
    return None if ms is None else ms + 86_399_999


def _creator_scope(created_by: str | None) -> tuple[
    dict[int, dict[str, str]], list[int] | None
]:
    creators = store.get_campaign_creators()
    owner = str(created_by or "").strip()
    if not owner:
        return creators, None
    return creators, [
        cid for cid, item in creators.items()
        if item.get("created_by") == owner
    ]


def _attach_compare_creators(
    rows: list[dict], creators: dict[int, dict[str, str]]
) -> None:
    for row in rows:
        creator = creators.get(int(row.get("campaign_id") or 0), {})
        row["created_by"] = creator.get("created_by", "")
        row["created_by_name"] = creator.get("created_by_name", "")


@router.get("/stats")
async def stats(user: dict = Depends(get_current_user)) -> dict:
    scope_ids = _campaign_scope(user)
    data = repo.stats(campaign_ids=scope_ids)
    if scope_ids is not None:
        counts = data.setdefault("counts", {})
        owner = str(user.get("username") or "").strip().casefold()
        for resource_type, count_key in (
            ("image", "image_library"),
            ("phrase", "phrase_library"),
        ):
            counts[count_key] = sum(
                1 for item in store.get_library_creators(resource_type).values()
                if str(item.get("created_by") or "").strip().casefold() == owner
            )
    return data


@router.get("/compare")
async def compare(
    campaign_id: int | None = None,
    product: str | None = None,
    date_from: str | None = Query(None, alias="from"),
    date_to: str | None = Query(None, alias="to"),
    only_priced: bool = False,
    # 页面默认保留"不做此款"的行（标注结论、能看到对方原话/依据）；导出走 csv_rows，那边强制隐藏
    include_dropped: bool = True,
    limit: int = 1000,
    offset: int = 0,
    account_id: str | None = None,
    created_by: str | None = None,
    user: dict = Depends(get_current_user),
) -> dict:
    settings = store.get_settings()
    expected = settings.get("expected_price")
    scoped_ids = _campaign_scope(user)
    _require_campaign_scope(user, campaign_id)
    if scoped_ids is not None:
        creators = store.get_campaign_creators()
        campaign_ids = scoped_ids
        created_by = str(user.get("username") or "")
    else:
        creators, campaign_ids = _creator_scope(created_by)
    account_id = account_id or (
        store.get_campaign_account(campaign_id) if campaign_id else None
    )
    page_limit = max(1, min(int(limit), 5000))
    page_offset = max(0, int(offset))
    rows = repo.compare(
        campaign_id=campaign_id,
        product=product,
        frm=_ts(date_from),
        to=_ts(date_to),
        only_priced=only_priced,
        expected_price=float(expected) if expected not in (None, "") else None,
        include_dropped=include_dropped,
        limit=page_limit,
        offset=page_offset,
        campaign_ids=campaign_ids,
        account_id=account_id,
    )
    _attach_compare_creators(rows, creators)
    summary = repo.compare_summary(
        campaign_id=campaign_id,
        product=product,
        frm=_ts(date_from),
        to=_ts(date_to),
        only_priced=only_priced,
        expected_price=float(expected) if expected not in (None, "") else None,
        include_dropped=include_dropped,
        campaign_ids=campaign_ids,
        account_id=account_id,
    )
    return {
        "items": rows,
        "summary": summary,
        "limit": page_limit,
        "offset": page_offset,
    }


@router.get("/quotes")
async def quotes(limit: int = 200, campaign_id: int | None = None,
                 account_id: str | None = None,
                 user: dict = Depends(get_current_user)) -> dict:
    _require_campaign_scope(user, campaign_id)
    return {"items": repo.quotes(
        limit, campaign_id,
        account_id or (
            store.get_campaign_account(campaign_id) if campaign_id else None
        ),
        campaign_ids=_campaign_scope(user),
    )}


@router.get("/customers")
async def customers(keyword: str | None = None, limit: int = 500,
                    offset: int = 0,
                    campaign_id: int | None = None,
                    date_from: str | None = Query(None, alias="from"),
                    date_to: str | None = Query(None, alias="to"),
                    account_id: str | None = None,
                    created_by: str | None = None,
                    result_filter: str | None = None,
                    user: dict = Depends(get_current_user)) -> dict:
    """客户台账。

    - `campaign_id`：只看该任务联系过的客户
    - `from` / `to`：按"该会话最后一条消息的时间"（台账里「最近消息」那列）过滤
    """
    scope_ids = _campaign_scope(user)
    _require_campaign_scope(user, campaign_id)
    account_id = account_id or (
        store.get_campaign_account(campaign_id) if campaign_id else None
    )
    page_limit = max(1, min(int(limit), 5000))
    page_offset = max(0, int(offset))
    cache_key = "|".join(str(v or "") for v in (
        keyword, campaign_id, date_from, date_to, account_id,
        ",".join(map(str, scope_ids or [])),
        created_by, result_filter,
    ))
    cached = _CUSTOMER_READ_CACHE.get(cache_key)
    now = time.monotonic()
    if cached and now - cached[0] < _CUSTOMER_CACHE_TTL_SEC:
        rows = cached[1]
    else:
        # 创建人和跟进结果由任务元数据/名单联表后再派生，统一在服务端完成
        # 筛选和分页。这里最多扫描 5,000 个候选，避免继续把整表传给浏览器。
        rows = repo.customers(
            keyword, 5000, frm=_ts(date_from), to=_ts_end(date_to),
            campaign_id=campaign_id, account_id=account_id,
            campaign_ids=scope_ids,
        )
        flags = store.flags_map(campaign_id or 0)
        creators = store.get_campaign_creators()
        campaign_links = repo.customer_campaign_ids(
            [str(r.get("conv_key") or "") for r in rows], account_id
        )
        for r in rows:
            f = flags.get(r["conv_key"])
            r["list_type"] = (f or {}).get("list_type")
            r["flag_note"] = (f or {}).get("note")
            r["flag_scope"] = int((f or {}).get("campaign_id") or 0)
            linked_ids = campaign_links.get(str(r.get("conv_key") or ""), [])
            if scope_ids is not None:
                linked_ids = [
                    cid for cid in linked_ids if int(cid) in set(scope_ids)
                ]
            r["campaign_ids"] = ",".join(str(cid) for cid in linked_ids)
            owner_ids = [
                int(cid) for cid in linked_ids
                if creators.get(int(cid), {}).get("created_by")
            ]
            usernames = list(dict.fromkeys(
                creators[cid]["created_by"] for cid in owner_ids
            ))
            names = list(dict.fromkeys(
                creators[cid].get("created_by_name") or creators[cid]["created_by"]
                for cid in owner_ids
            ))
            r["created_by_list"] = usernames
            r["created_by"] = usernames[0] if len(usernames) == 1 else ""
            r["created_by_name"] = "、".join(names)
        for stale_key, (cached_at, _cached_rows) in list(_CUSTOMER_READ_CACHE.items()):
            if now - cached_at >= _CUSTOMER_CACHE_TTL_SEC:
                _CUSTOMER_READ_CACHE.pop(stale_key, None)
        if len(_CUSTOMER_READ_CACHE) >= _CUSTOMER_CACHE_MAX_ENTRIES:
            oldest_key = min(
                _CUSTOMER_READ_CACHE,
                key=lambda key: _CUSTOMER_READ_CACHE[key][0],
            )
            _CUSTOMER_READ_CACHE.pop(oldest_key, None)
        _CUSTOMER_READ_CACHE[cache_key] = (now, rows)

    owner_filter = (
        str(user.get("username") or "")
        if scope_ids is not None
        else str(created_by or "").strip()
    )
    filtered = [
        row for row in rows
        if (
            not owner_filter
            or owner_filter in (row.get("created_by_list") or [])
            or row.get("created_by") == owner_filter
        )
        and (
            not result_filter
            or row.get("result_status") == result_filter
        )
    ]
    return {
        "items": filtered[page_offset:page_offset + page_limit],
        "total": len(filtered),
        "limit": page_limit,
        "offset": page_offset,
    }


def _chat_payload(
    conv_key: str,
    limit: int,
    campaign_id: int = 0,
    account_id: str | None = None,
    user: dict | None = None,
) -> dict:
    user = user or {}
    _require_campaign_scope(user, campaign_id or None)
    scope_ids = _campaign_scope(user)
    if scope_ids is not None:
        linked_ids = repo.customer_campaign_ids([conv_key], account_id).get(
            conv_key,
            [],
        )
        accessible_ids = [
            int(cid) for cid in linked_ids if int(cid) in set(scope_ids)
        ]
        if campaign_id and int(campaign_id) not in accessible_ids:
            raise HTTPException(status_code=404, detail="Not Found")
        if not campaign_id:
            if not accessible_ids:
                raise HTTPException(status_code=404, detail="Not Found")
            campaign_id = accessible_ids[0]
    account_id = account_id or (
        store.get_campaign_account(campaign_id) if campaign_id else None
    )
    data = repo.chat(
        conv_key, limit, campaign_id=campaign_id, account_id=account_id
    )
    if data is None:
        raise HTTPException(status_code=404, detail="找不到该会话")
    flag = store.flags_map(campaign_id or 0).get(conv_key)
    data["flag"] = flag
    return data


@router.get("/chat")
async def chat_by_query(conv_key: str, limit: int = 500, campaign_id: int = 0,
                        account_id: str | None = None,
                        user: dict = Depends(get_current_user)) -> dict:
    """按会话取完整往来。

    注意：conv_key 里含 `#`（如 3159769358.1-...#11156@cntaobao），
    放进 URL 路径会被当成 fragment，所以**推荐用查询参数**调用。
    """
    return _chat_payload(conv_key, limit, campaign_id, account_id, user)


@router.get("/chat/{conv_key:path}")
async def chat_by_path(conv_key: str, limit: int = 500, campaign_id: int = 0,
                       account_id: str | None = None,
                       user: dict = Depends(get_current_user)) -> dict:
    return _chat_payload(conv_key, limit, campaign_id, account_id, user)


@router.get("/messages")
async def messages(limit: int = 200, offset: int = 0, conv_key: str | None = None,
                   direction: str | None = None, keyword: str | None = None,
                   account_id: str | None = None,
                   user: dict = Depends(get_current_user)) -> dict:
    scope_ids = _campaign_scope(user)
    if scope_ids is not None:
        if not conv_key:
            return {"items": [], "total": 0, "limit": limit, "offset": offset}
        linked_ids = repo.customer_campaign_ids([conv_key], account_id).get(
            conv_key,
            [],
        )
        if not set(map(int, linked_ids)) & set(scope_ids):
            raise HTTPException(status_code=404, detail="Not Found")
    return repo.messages(
        limit, offset, conv_key, direction, keyword, account_id=account_id,
        conv_keys=[conv_key] if scope_ids is not None and conv_key else None,
    )


@router.get("/offers")
async def offers(image_id: str | None = None, campaign_id: int | None = None,
                 limit: int = 200, user: dict = Depends(get_current_user)) -> dict:
    _require_campaign_scope(user, campaign_id)
    return {"items": repo.offer_prices(
        image_id, campaign_id, limit,
        campaign_ids=_campaign_scope(user),
    )}


@router.get("/image-searches")
async def image_searches(limit: int = 50, user: dict = Depends(get_current_user)) -> dict:
    if _campaign_scope(user) is not None:
        return {"items": []}
    return {"items": repo.image_searches(limit)}


@router.get("/image-contacts")
async def image_contacts(limit: int = 200, user: dict = Depends(get_current_user)) -> dict:
    return {"items": repo.image_contacts(
        limit,
        campaign_ids=_campaign_scope(user),
    )}


@router.get("/phrase-sends")
async def phrase_sends(limit: int = 200, user: dict = Depends(get_current_user)) -> dict:
    return {"items": repo.phrase_sends(
        limit,
        campaign_ids=_campaign_scope(user),
    )}


@router.get("/auto-replies")
async def auto_replies(limit: int = 100, user: dict = Depends(get_current_user)) -> dict:
    return {"items": repo.auto_replies(
        limit,
        campaign_ids=_campaign_scope(user),
    )}


@router.get("/heartbeats")
async def heartbeats(limit: int = 60, user: dict = Depends(get_current_user)) -> dict:
    return {"items": repo.heartbeats(limit)}


@router.get("/export/{kind}.csv")
async def export_csv(kind: str, campaign_id: int | None = None, product: str | None = None,
                     date_from: str | None = Query(None, alias="from"),
                     date_to: str | None = Query(None, alias="to"),
                     mode: str = "detail", only_priced: bool = False,
                     include_dropped: bool = False,
                     account_id: str | None = None,
                     created_by: str | None = None,
                     user: dict = Depends(get_current_user)) -> StreamingResponse:
    kw: dict = {}
    scope_ids = _campaign_scope(user)
    _require_campaign_scope(user, campaign_id)
    account_id = account_id or (
        store.get_campaign_account(campaign_id) if campaign_id else None
    )
    if kind == "compare":
        _, campaign_ids = _creator_scope(
            str(user.get("username") or "") if scope_ids is not None else created_by
        )
        kw = {"campaign_id": campaign_id, "product": product,
              "frm": _ts(date_from), "to": _ts(date_to),
              "mode": mode, "only_priced": only_priced,
              "include_dropped": include_dropped, "account_id": account_id,
              "campaign_ids": campaign_ids}
    elif kind == "customers":
        kw = {"keyword": product, "campaign_id": campaign_id,
              "frm": _ts(date_from), "to": _ts_end(date_to),
              "account_id": account_id, "campaign_ids": scope_ids}
    elif kind == "quotes":
        kw = {
            "campaign_id": campaign_id, "account_id": account_id,
            "campaign_ids": scope_ids,
        }
    else:
        raise HTTPException(status_code=400, detail="导出类型只支持 compare / quotes / customers")
    try:
        headers, rows = repo.csv_rows(kind, **kw)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    buf = io.StringIO()
    buf.write("\ufeff")  # BOM，Excel 打开中文不乱码
    writer = csv.writer(buf)
    writer.writerow(headers)
    writer.writerows(rows)
    buf.seek(0)
    filename = f"{kind}-{__import__('time').strftime('%Y%m%d%H%M%S')}.csv"
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


def _excel_value(value):
    if value is None:
        return ""
    if not isinstance(value, str):
        return value
    # Excel 不接受 XML 1.0 控制字符。
    return re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", value)[:32760]


def _mark_defect_terms_risk(sheet, headers: list[str]) -> None:
    """导出文件用条件格式保持风险醒目；CSV 则在值前加“风险｜”。"""
    if "次品条款确认" not in headers or sheet.max_row < 2:
        return
    column = sheet.cell(row=1, column=headers.index("次品条款确认") + 1).column_letter
    target = f"{column}2:{column}{sheet.max_row}"
    sheet.conditional_formatting.add(
        target,
        FormulaRule(
            formula=[f'ISNUMBER(SEARCH("风险｜",{column}2))'],
            fill=PatternFill("solid", fgColor="FDE2E2"),
            font=Font(color="B42318", bold=True),
        ),
    )


@router.get("/export/compare.xlsx")
async def export_compare_xlsx(campaign_id: int | None = None, product: str | None = None,
                              date_from: str | None = Query(None, alias="from"),
                              date_to: str | None = Query(None, alias="to"),
                              only_priced: bool = False, include_dropped: bool = True,
                              created_by: str | None = None,
                              user: dict = Depends(get_current_user)) -> StreamingResponse:
    scope_ids = _campaign_scope(user)
    _require_campaign_scope(user, campaign_id)
    _, campaign_ids = _creator_scope(
        str(user.get("username") or "") if scope_ids is not None else created_by
    )
    rows = repo.compare(
        campaign_id=campaign_id, product=product,
        frm=_ts(date_from), to=_ts(date_to),
        only_priced=only_priced, include_dropped=include_dropped,
        campaign_ids=campaign_ids,
    )
    workbook = Workbook()
    workbook.remove(workbook.active)
    header_fill = PatternFill("solid", fgColor="3B6FE0")
    header_font = Font(color="FFFFFF", bold=True)

    for title, concise in (("详细", False), ("简洁", True)):
        headers, data = repo.compare_export_rows(rows, concise=concise)
        sheet = workbook.create_sheet(title)
        sheet.append(headers)
        for row in data:
            sheet.append([_excel_value(value) for value in row])
        _mark_defect_terms_risk(sheet, headers)
        for cell in sheet[1]:
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(horizontal="center", vertical="center")
        sheet.freeze_panes = "A2"
        sheet.auto_filter.ref = sheet.dimensions
        for index, header in enumerate(headers, start=1):
            width = 42 if header in ("回复原文", "询价话术", "备注") else max(12, min(28, len(header) * 2))
            sheet.column_dimensions[sheet.cell(row=1, column=index).column_letter].width = width

    buf = io.BytesIO()
    workbook.save(buf)
    buf.seek(0)
    filename = f"compare-{time.strftime('%Y%m%d%H%M%S')}.xlsx"
    return StreamingResponse(
        buf,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
