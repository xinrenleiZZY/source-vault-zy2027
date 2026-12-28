"""对外提供的 1688 待付款订单读取接口。"""

from __future__ import annotations

import asyncio
import hmac
import time

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response

from .. import accounts, config
from ..orders_1688 import (
    Orders1688Error,
    fetch_waitpay_orders,
    get_realtime_account_credentials,
    refresh_account_1688_page,
)


router = APIRouter(prefix="/api/1688", tags=["1688-orders"])


async def require_orders_api_key(request: Request) -> None:
    expected = str(config.ORDERS_1688_API_KEY or "")
    if not expected:
        raise HTTPException(
            status_code=503,
            detail={
                "code": "API_KEY_NOT_CONFIGURED",
                "message": "服务端尚未配置 ORDERS_1688_API_KEY",
            },
        )
    provided = request.headers.get("X-API-Key", "")
    if not provided or not hmac.compare_digest(provided, expected):
        raise HTTPException(
            status_code=401,
            detail={"code": "INVALID_API_KEY", "message": "X-API-Key 无效"},
        )


@router.get(
    "/waitpay-orders",
    dependencies=[Depends(require_orders_api_key)],
)
async def waitpay_orders(
    response: Response,
    account: str = "no1",
    days: int = Query(3, ge=1, le=365),
    page: int = Query(1, ge=1, le=500),
    page_size: int = Query(50, alias="pageSize", ge=1, le=100),
    start: str | None = None,
    end: str | None = None,
) -> list[dict]:
    """读取 1688 待付款订单，返回 JSON 数组。

    传入 start/end 时替代 days；只传日期时，end 按当天结束处理。
    """
    try:
        items = await fetch_waitpay_orders(
            account_id=account,
            days=days,
            start=start,
            end=end,
            page=page,
            page_size=page_size,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Orders1688Error as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": str(exc)},
        ) from exc
    response.headers["Cache-Control"] = "no-store"
    return items


def _credentials_http_error(exc: Orders1688Error) -> HTTPException:
    return HTTPException(
        status_code=exc.status_code,
        detail={"code": exc.code, "message": str(exc)},
    )


@router.get(
    "/account-credentials",
    dependencies=[Depends(require_orders_api_key)],
)
async def account_credentials(
    response: Response,
    account: str = "all",
) -> dict:
    """即时读取指定账户或全部账户的 1688 token 和 Cookie。

    account=all（默认）返回全部已启用账户；也可指定 no1/no2/no3。
    """
    requested = str(account or "all").strip().lower()
    batch = requested in {"", "all"}
    if batch:
        account_ids = [item.id for item in accounts.list_accounts()]
    else:
        try:
            account_ids = [accounts.get_account(requested).id]
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    results = await asyncio.gather(
        *(get_realtime_account_credentials(account_id) for account_id in account_ids),
        return_exceptions=True,
    )
    items: list[dict] = []
    first_error: Orders1688Error | None = None
    for account_id, result in zip(account_ids, results):
        if isinstance(result, Orders1688Error):
            if first_error is None:
                first_error = result
            items.append({
                "ok": False,
                "account": account_id,
                "error": {"code": result.code, "message": str(result)},
            })
        elif isinstance(result, BaseException):
            wrapped = Orders1688Error(
                f"{account_id} 读取实时凭证失败：{result}",
                code="BROWSER_CREDENTIALS_FAILED",
                status_code=503,
            )
            if first_error is None:
                first_error = wrapped
            items.append({
                "ok": False,
                "account": account_id,
                "error": {"code": wrapped.code, "message": str(wrapped)},
            })
        else:
            items.append(result)

    if not batch and first_error is not None:
        raise _credentials_http_error(first_error)

    response.headers["Cache-Control"] = "no-store"
    response.headers["Pragma"] = "no-cache"
    return {
        "captured_at": int(time.time() * 1000),
        "items": items,
    }


@router.post(
    "/refresh-pages",
    dependencies=[Depends(require_orders_api_key)],
)
async def refresh_pages(
    response: Response,
    account: str = "all",
    wait_ms: int = Query(6000, alias="waitMs", ge=0, le=15000),
) -> dict:
    """刷新指定账户或全部账户的一个正常 1688 页面，尝试生成 _m_h5_tk。"""
    requested = str(account or "all").strip().lower()
    batch = requested in {"", "all"}
    if batch:
        account_ids = [item.id for item in accounts.list_accounts()]
    else:
        try:
            account_ids = [accounts.get_account(requested).id]
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    results = await asyncio.gather(
        *(
            refresh_account_1688_page(account_id, wait_ms=wait_ms)
            for account_id in account_ids
        ),
        return_exceptions=True,
    )
    items: list[dict] = []
    first_error: Orders1688Error | None = None
    for account_id, result in zip(account_ids, results):
        if isinstance(result, Orders1688Error):
            if first_error is None:
                first_error = result
            items.append({
                "ok": False,
                "account": account_id,
                "error": {"code": result.code, "message": str(result)},
            })
        elif isinstance(result, BaseException):
            wrapped = Orders1688Error(
                f"{account_id} 刷新 1688 页面失败：{result}",
                code="BROWSER_REFRESH_FAILED",
                status_code=503,
            )
            if first_error is None:
                first_error = wrapped
            items.append({
                "ok": False,
                "account": account_id,
                "error": {"code": wrapped.code, "message": str(wrapped)},
            })
        else:
            items.append(result)

    if not batch and first_error is not None:
        raise _credentials_http_error(first_error)

    response.headers["Cache-Control"] = "no-store"
    response.headers["Pragma"] = "no-cache"
    return {
        "captured_at": int(time.time() * 1000),
        "items": items,
    }
