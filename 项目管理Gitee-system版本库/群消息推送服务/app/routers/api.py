"""对外 API：接收列表数据 → 发送群消息 → 返回已发送响应。

handlers 层职责（CR-2.2）：收参数 → 校验 → 调 services → 结构化响应。
具体发送实现通过端口注入（`Depends(get_sender)`），本层不 import 具体客户端。
"""

from __future__ import annotations

import logging
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request

from app import catalog
from app.bootstrap import get_sender
from app.config import settings
from app.exceptions import ServiceError
from app.observability import current_run_id
from app.ports import FeishuSender
from app.security import guard_token
from app.schemas import CouponSendRequest, SendRequest
from app.services import (
    get_record,
    list_records,
    preview_coupon,
    preview_message,
    send_coupon_message,
    send_message,
    summary,
)

logger = logging.getLogger("app.api")

router = APIRouter(prefix="/api/v1", tags=["open-api"])


# ───────────────────────── 响应信封 ─────────────────────────


def envelope(
    code: int = 0,
    message: str = "ok",
    data: Optional[Dict[str, Any]] = None,
    meta: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    body: Dict[str, Any] = {
        "code": code,
        "message": message,
        "data": data if data is not None else {},
        "meta": meta if meta is not None else {},
    }
    body["meta"].setdefault("run_id", current_run_id())
    return body


async def _read_payload(request: Request) -> Dict[str, Any]:
    """兼容三种入参写法：

    1) 直接是二维列表：`[["店铺", ...], ...]`
    2) `{"rows": [...]}`
    3) `{"data": [...]}`
    """
    try:
        body = await request.json()
    except Exception as exc:  # noqa: BLE001 - 边界兜底，转成 4xx
        raise HTTPException(status_code=400, detail=f"请求体不是合法 JSON: {exc}") from exc

    if isinstance(body, list):
        return {"rows": body}
    if isinstance(body, dict):
        payload = dict(body)
        if "rows" not in payload and "data" in payload:
            payload["rows"] = payload.pop("data")
        return payload
    raise HTTPException(status_code=400, detail="请求体必须是列表或对象")


def _parse_request(payload: Dict[str, Any], model: Any = SendRequest) -> Any:
    try:
        req = model(**payload)
        if isinstance(req, SendRequest):
            req.row_limit(settings.max_rows)
    except Exception as exc:  # noqa: BLE001 - 参数校验统一转 422
        raise HTTPException(status_code=422, detail=f"参数校验失败: {exc}") from exc
    return req


# ───────────────────────── 接口 ─────────────────────────


@router.post("/send", summary="推送群消息（核心接口）")
async def api_send(
    request: Request,
    x_api_token: Optional[str] = Header(default=None, alias="X-API-Token"),
    sender: FeishuSender = Depends(get_sender),
) -> Dict[str, Any]:
    """接收列表数据，渲染成飞书消息发送到群，返回已发送的响应。"""
    guard_token(x_api_token)
    req = _parse_request(await _read_payload(request))

    try:
        result = send_message(req, sender)
    except ServiceError as exc:
        return envelope(code=1, message=str(exc), data={"status": "rejected"})
    except Exception as exc:  # noqa: BLE001 - 边界兜底并记录堆栈
        logger.exception("推送处理异常")
        return envelope(code=1, message=f"推送处理异常: {exc}", data={"status": "failed"})

    code = 0 if result.get("sent") or result.get("status") == "preview" else 1
    return envelope(
        code=code,
        message=str(result.get("message") or "ok"),
        data=result,
        meta={
            "port": settings.app_port,
            "max_rows": settings.max_rows,
            "severity": {"warn_pct": settings.warn_pct, "high_pct": settings.high_pct},
            "run_id": result.get("run_id"),
        },
    )


@router.post("/preview", summary="只渲染消息，不发送")
async def api_preview(
    request: Request,
    x_api_token: Optional[str] = Header(default=None, alias="X-API-Token"),
) -> Dict[str, Any]:
    guard_token(x_api_token)
    req = _parse_request(await _read_payload(request))
    try:
        data = preview_message(req)
    except ServiceError as exc:
        return envelope(code=1, message=str(exc), data={})
    return envelope(data=data)


@router.get("/config", summary="读取运行配置与群列表")
async def api_config(
    x_api_token: Optional[str] = Header(default=None, alias="X-API-Token"),
) -> Dict[str, Any]:
    guard_token(x_api_token)
    return envelope(data=catalog.describe_runtime())


@router.get("/services", summary="读取已配置的推送服务")
async def api_services(
    x_api_token: Optional[str] = Header(default=None, alias="X-API-Token"),
) -> Dict[str, Any]:
    guard_token(x_api_token)
    return envelope(data={"items": catalog.list_services()})


@router.get("/records", summary="查询发送记录")
async def api_records(
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    status: str = Query(default=""),
    keyword: str = Query(default=""),
    service_key: str = Query(default=""),
    x_api_token: Optional[str] = Header(default=None, alias="X-API-Token"),
) -> Dict[str, Any]:
    guard_token(x_api_token)
    data = list_records(
        limit=limit,
        offset=offset,
        status=status,
        keyword=keyword,
        service_key=service_key,
    )
    return envelope(data=data)


@router.get("/records/{batch_no}", summary="查询单条发送记录")
async def api_record_detail(
    batch_no: str,
    x_api_token: Optional[str] = Header(default=None, alias="X-API-Token"),
) -> Dict[str, Any]:
    guard_token(x_api_token)
    record = get_record(batch_no)
    if not record:
        raise HTTPException(status_code=404, detail="记录不存在")
    return envelope(data=record)


@router.get("/summary", summary="统计概览")
async def api_summary(
    service_key: str = Query(default=""),
    x_api_token: Optional[str] = Header(default=None, alias="X-API-Token"),
) -> Dict[str, Any]:
    guard_token(x_api_token)
    return envelope(data=summary(service_key=service_key))


@router.post(
    "/services/shop-performance/send",
    summary="店铺绩效群消息推送服务",
)
async def api_shop_service_send(
    request: Request,
    x_api_token: Optional[str] = Header(default=None, alias="X-API-Token"),
    sender: FeishuSender = Depends(get_sender),
) -> Dict[str, Any]:
    guard_token(x_api_token)
    req = _parse_request(await _read_payload(request))
    try:
        result = send_message(
            req, sender, service_key=catalog.SHOP_SERVICE_KEY
        )
    except ServiceError as exc:
        return envelope(code=1, message=str(exc), data={"status": "rejected"})
    except Exception as exc:  # noqa: BLE001 - 边界兜底并记录堆栈
        logger.exception("店铺绩效服务推送异常")
        return envelope(
            code=1,
            message=f"推送处理异常: {exc}",
            data={"status": "failed"},
        )
    code = 0 if result.get("sent") or result.get("status") == "preview" else 1
    return envelope(code=code, message=str(result.get("message") or "ok"), data=result)


@router.post(
    "/services/shop-performance/preview",
    summary="预览店铺绩效群消息",
)
async def api_shop_service_preview(
    request: Request,
    x_api_token: Optional[str] = Header(default=None, alias="X-API-Token"),
) -> Dict[str, Any]:
    guard_token(x_api_token)
    req = _parse_request(await _read_payload(request))
    try:
        data = preview_message(req, service_key=catalog.SHOP_SERVICE_KEY)
    except ServiceError as exc:
        return envelope(code=1, message=str(exc), data={})
    return envelope(data=data)


@router.post(
    "/services/coupon-monitor/send",
    summary="亚马逊 Coupon 预算监控与过期提醒",
)
async def api_coupon_send(
    request: Request,
    x_api_token: Optional[str] = Header(default=None, alias="X-API-Token"),
    sender: FeishuSender = Depends(get_sender),
) -> Dict[str, Any]:
    guard_token(x_api_token)
    try:
        body = await request.json()
        req = CouponSendRequest(**(body if isinstance(body, dict) else {}))
    except Exception as exc:  # noqa: BLE001 - 参数边界统一转 422
        raise HTTPException(status_code=422, detail=f"参数校验失败: {exc}") from exc
    try:
        result = send_coupon_message(req, sender)
    except ServiceError as exc:
        return envelope(code=1, message=str(exc), data={"status": "rejected"})
    except Exception as exc:  # noqa: BLE001 - 边界兜底并记录堆栈
        logger.exception("Coupon 服务推送异常")
        return envelope(
            code=1,
            message=f"推送处理异常: {exc}",
            data={"status": "failed"},
        )
    code = 0 if result.get("sent") else 1
    return envelope(code=code, message=str(result.get("message") or "ok"), data=result)


@router.post(
    "/services/coupon-monitor/preview",
    summary="预览亚马逊 Coupon 群消息",
)
async def api_coupon_preview(
    request: Request,
    x_api_token: Optional[str] = Header(default=None, alias="X-API-Token"),
) -> Dict[str, Any]:
    guard_token(x_api_token)
    try:
        body = await request.json()
        req = CouponSendRequest(**(body if isinstance(body, dict) else {}))
        data = preview_coupon(req)
    except ServiceError as exc:
        return envelope(code=1, message=str(exc), data={})
    except Exception as exc:  # noqa: BLE001 - 参数边界统一转 422
        raise HTTPException(status_code=422, detail=f"参数校验失败: {exc}") from exc
    return envelope(data=data)
