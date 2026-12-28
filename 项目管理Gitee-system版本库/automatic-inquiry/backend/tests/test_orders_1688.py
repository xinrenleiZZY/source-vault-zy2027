"""1688 待付款订单服务端接入测试。"""

from datetime import datetime
import json

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from starlette.requests import Request

from app import config, orders_1688, orders_1688_maintenance
from app.api import orders_1688 as orders_api
from app.api.orders_1688 import require_orders_api_key


def _request(headers: dict[str, str] | None = None) -> Request:
    raw_headers = [
        (key.lower().encode("latin-1"), value.encode("latin-1"))
        for key, value in (headers or {}).items()
    ]
    return Request({
        "type": "http",
        "method": "GET",
        "path": "/api/1688/waitpay-orders",
        "headers": raw_headers,
    })


def _success(orders: list[dict]) -> orders_1688.UpstreamResponse:
    result = json.dumps({"data": {"data": orders}}, ensure_ascii=False)
    return orders_1688.UpstreamResponse(
        status_code=200,
        payload={
            "ret": ["SUCCESS::调用成功"],
            "data": {"data": {"result": result}},
        },
        set_cookies=[],
    )


def _cookies() -> list[dict]:
    return [
        {
            "name": "unb",
            "value": "123",
            "domain": ".1688.com",
            "path": "/",
            "expires": -1,
        },
        {
            "name": "cookie2",
            "value": "session-value",
            "domain": ".1688.com",
            "path": "/",
            "expires": -1,
        },
    ]


@pytest.mark.asyncio
async def test_order_request_refreshes_token_once_and_maps_fields(monkeypatch):
    orders_1688.clear_runtime_caches()
    feedback = "第一行买家留言\n第二行也要完整保留，不能截断。"
    raw_order = {
        "idStr": "3317235384181000275",
        "status": "waitbuyerpay",
        "statusLabel": "待付款",
        "gmtCreate": "2026-12-21 19:38:11",
        "buyerFeedBack": feedback,
        "buyerInfo": {"orderPlaceName": "playworld152:hys"},
        "sellerInfo": {
            "companyName": "测试供应商",
            "companyUrl": "https://example.1688.com/",
        },
        "sumPayment": "90.00",
        "carriage": "0.00",
        "orderEntries": [{
            "productTitle": "测试商品",
            "skuDesc": "颜色:红色；尺码:L",
            "quantity": 2,
            "productPrice": "45.00",
        }],
    }
    calls = []

    async def fake_load(_account_id):
        return _cookies()

    async def fake_post(token, cookies, *, page, page_size):
        calls.append((token, list(cookies), page, page_size))
        if len(calls) == 1:
            return orders_1688.UpstreamResponse(
                status_code=200,
                payload={"ret": ["FAIL_SYS_TOKEN_EXOIRED::令牌过期"]},
                set_cookies=[
                    "_m_h5_tk=freshtoken0123456789abcdefghijklmn_999; "
                    "Domain=.1688.com; Path=/; HttpOnly",
                ],
            )
        return _success([raw_order])

    monkeypatch.setattr(orders_1688, "_load_browser_cookies", fake_load)
    monkeypatch.setattr(orders_1688, "_post_order_request", fake_post)

    items = await orders_1688.fetch_waitpay_orders(
        account_id="no1",
        days=3,
        page=1,
        page_size=50,
        now=datetime.fromisoformat("2026-12-22T12:00:00+08:00"),
    )

    assert [call[0] for call in calls] == [
        "",
        "freshtoken0123456789abcdefghijklmn",
    ]
    assert calls[0][2:] == (1, 50)
    assert any(
        cookie["name"] == "_m_h5_tk"
        and cookie["value"] == "freshtoken0123456789abcdefghijklmn_999"
        for cookie in calls[1][1]
    )
    assert items == [{
        "order_id": "3317235384181000275",
        "status": "waitbuyerpay",
        "status_label": "待付款",
        "gmt_create": "2026-12-21 19:38:11",
        "buyer_feedback": feedback,
        "order_place_name": "playworld152:hys",
        "seller_name": "测试供应商",
        "seller_url": "https://example.1688.com/",
        "sum_payment": "90.00",
        "carriage": "0.00",
        "items": [{
            "title": "测试商品",
            "spec": "颜色:红色；尺码:L",
            "qty": 2,
            "price": "45.00",
        }],
    }]


@pytest.mark.asyncio
async def test_existing_token_keeps_full_cookie_value(monkeypatch):
    orders_1688.clear_runtime_caches()
    captured = {}

    async def fake_load(_account_id):
        return [
            *_cookies(),
            {
                "name": "_m_h5_tk",
                "value": "signingtoken_1797998718549",
                "domain": ".1688.com",
                "path": "/",
                "expires": -1,
            },
        ]

    async def fake_post(token, cookies, *, page, page_size):
        captured["token"] = token
        captured["cookie"] = next(
            cookie["value"] for cookie in cookies
            if cookie["name"] == "_m_h5_tk"
        )
        return _success([])

    monkeypatch.setattr(orders_1688, "_load_browser_cookies", fake_load)
    monkeypatch.setattr(orders_1688, "_post_order_request", fake_post)

    await orders_1688.fetch_waitpay_orders(account_id="no1")

    assert captured == {
        "token": "signingtoken",
        "cookie": "signingtoken_1797998718549",
    }


@pytest.mark.asyncio
async def test_user_validate_is_returned_without_retry(monkeypatch):
    orders_1688.clear_runtime_caches()
    calls = 0

    async def fake_load(_account_id):
        return _cookies()

    async def fake_post(_token, _cookies, *, page, page_size):
        nonlocal calls
        calls += 1
        return orders_1688.UpstreamResponse(
            status_code=200,
            payload={"ret": ["FAIL_SYS_USER_VALIDATE::请完成验证"]},
            set_cookies=[],
        )

    monkeypatch.setattr(orders_1688, "_load_browser_cookies", fake_load)
    monkeypatch.setattr(orders_1688, "_post_order_request", fake_post)

    with pytest.raises(orders_1688.Orders1688Error) as exc:
        await orders_1688.fetch_waitpay_orders(account_id="no1")

    assert calls == 1
    assert exc.value.code == "1688_USER_VALIDATE"
    assert exc.value.status_code == 429


@pytest.mark.asyncio
async def test_days_window_filters_raw_orders(monkeypatch):
    orders_1688.clear_runtime_caches()
    recent = {
        "idStr": "new",
        "gmtCreate": "2026-12-22 10:00:00",
        "buyerFeedBack": "",
    }
    old = {
        "idStr": "old",
        "gmtCreate": "2026-12-10 10:00:00",
        "buyerFeedBack": "",
    }

    async def fake_load(_account_id):
        return _cookies()

    async def fake_post(_token, _cookies, *, page, page_size):
        return _success([recent, old])

    monkeypatch.setattr(orders_1688, "_load_browser_cookies", fake_load)
    monkeypatch.setattr(orders_1688, "_post_order_request", fake_post)

    items = await orders_1688.fetch_waitpay_orders(
        account_id="no1",
        days=3,
        now=datetime.fromisoformat("2026-12-22T12:00:00+08:00"),
    )

    assert [item["order_id"] for item in items] == ["new"]


@pytest.mark.asyncio
async def test_api_key_guard_rejects_missing_or_wrong_key(monkeypatch):
    monkeypatch.setattr(config, "ORDERS_1688_API_KEY", "long-random-test-key")

    with pytest.raises(HTTPException) as exc:
        await require_orders_api_key(_request())
    assert exc.value.status_code == 401

    with pytest.raises(HTTPException) as exc:
        await require_orders_api_key(_request({"X-API-Key": "wrong"}))
    assert exc.value.status_code == 401

    await require_orders_api_key(_request({"X-API-Key": "long-random-test-key"}))


@pytest.mark.asyncio
async def test_api_key_guard_reports_unconfigured_key(monkeypatch):
    monkeypatch.setattr(config, "ORDERS_1688_API_KEY", "")

    with pytest.raises(HTTPException) as exc:
        await require_orders_api_key(_request({"X-API-Key": "anything"}))

    assert exc.value.status_code == 503
    assert exc.value.detail["code"] == "API_KEY_NOT_CONFIGURED"


def test_route_requires_header_and_passes_camelcase_pagination(monkeypatch):
    monkeypatch.setattr(config, "ORDERS_1688_API_KEY", "external-key")
    seen = {}

    async def fake_fetch(**kwargs):
        seen.update(kwargs)
        return [{"order_id": "1"}]

    monkeypatch.setattr(orders_api, "fetch_waitpay_orders", fake_fetch)
    app = FastAPI()
    app.include_router(orders_api.router)
    client = TestClient(app)

    assert client.get(
        "/api/1688/waitpay-orders?account=no2&pageSize=25",
    ).status_code == 401
    response = client.get(
        "/api/1688/waitpay-orders?account=no2&days=5&page=2&pageSize=25",
        headers={"X-API-Key": "external-key"},
    )

    assert response.status_code == 200
    assert response.json() == [{"order_id": "1"}]
    assert response.headers["cache-control"] == "no-store"
    assert seen == {
        "account_id": "no2",
        "days": 5,
        "start": None,
        "end": None,
        "page": 2,
        "page_size": 25,
    }


@pytest.mark.asyncio
async def test_realtime_credentials_read_current_browser_cookie(monkeypatch):
    cookies = [
        *_cookies(),
        {
            "name": "_m_h5_tk",
            "value": "realtimetoken_1797998718549",
            "domain": ".1688.com",
            "path": "/",
            "expires": 2147483647,
            "secure": False,
            "httpOnly": True,
            "session": False,
        },
    ]

    async def fake_bag(_account_id):
        return cookies, "browser"

    monkeypatch.setattr(
        orders_1688, "_read_browser_cookie_bag", fake_bag,
    )
    result = await orders_1688.get_realtime_account_credentials("no1")

    assert result["ok"] is True
    assert result["token"] == "realtimetoken"
    assert result["token_cookie"] == (
        "_m_h5_tk=realtimetoken_1797998718549"
    )
    assert "_m_h5_tk=realtimetoken_1797998718549" in result["cookie"]
    assert result["token_cookie_expires_at"] == 2147483647000
    assert result["cookie_count"] == len(cookies)


def test_realtime_credentials_route_returns_all_accounts(monkeypatch):
    monkeypatch.setattr(config, "ORDERS_1688_API_KEY", "external-key")
    monkeypatch.setattr(
        orders_api.accounts,
        "list_accounts",
        lambda: [
            type("Account", (), {"id": "no1"})(),
            type("Account", (), {"id": "no2"})(),
            type("Account", (), {"id": "no3"})(),
        ],
    )

    async def fake_credentials(account_id):
        return {
            "ok": True,
            "account": account_id,
            "token": f"token-{account_id}",
            "cookie": f"cookie-{account_id}",
        }

    monkeypatch.setattr(
        orders_api, "get_realtime_account_credentials", fake_credentials,
    )
    app = FastAPI()
    app.include_router(orders_api.router)
    client = TestClient(app)

    response = client.get(
        "/api/1688/account-credentials",
        headers={"X-API-Key": "external-key"},
    )

    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert [item["account"] for item in response.json()["items"]] == [
        "no1", "no2", "no3",
    ]


@pytest.mark.asyncio
async def test_refresh_account_page_reports_generated_token(monkeypatch):
    orders_1688.clear_runtime_caches()
    states = iter([
        {"token_status": "missing", "captured_at": 1},
        {"token_status": "present", "captured_at": 2},
    ])

    async def fake_credentials(_account_id):
        return next(states)

    async def fake_refresh(_account_id, *, wait_ms):
        assert wait_ms == 6000
        return {
            "ok": True,
            "url": "https://work.1688.com/",
            "title": "工作台",
            "reloaded": True,
            "opened": False,
        }

    monkeypatch.setattr(
        orders_1688, "get_realtime_account_credentials", fake_credentials,
    )
    monkeypatch.setattr(
        orders_1688, "_refresh_browser_1688_page", fake_refresh,
    )

    result = await orders_1688.refresh_account_1688_page("no1")

    assert result["ok"] is True
    assert result["token_before"] == "missing"
    assert result["token_after"] == "present"
    assert result["token_generated"] is True
    assert result["page_url"] == "https://work.1688.com/"


@pytest.mark.asyncio
async def test_hourly_check_refreshes_only_missing_token(monkeypatch):
    monkeypatch.setattr(
        orders_1688_maintenance.accounts,
        "list_accounts",
        lambda: [
            type("Account", (), {"id": "no1"})(),
            type("Account", (), {"id": "no2"})(),
        ],
    )

    async def fake_credentials(account_id):
        return {
            "token_status": "missing" if account_id == "no1" else "present",
        }

    refreshed = []

    async def fake_refresh(account_id, *, wait_ms):
        refreshed.append((account_id, wait_ms))
        return {
            "token_before": "missing",
            "token_after": "present",
            "page_url": "https://work.1688.com/",
        }

    monkeypatch.setattr(
        orders_1688_maintenance,
        "get_realtime_account_credentials",
        fake_credentials,
    )
    monkeypatch.setattr(
        orders_1688_maintenance,
        "refresh_account_1688_page",
        fake_refresh,
    )
    monkeypatch.setattr(config, "ORDERS_1688_REFRESH_WAIT_MS", 6000)

    result = await orders_1688_maintenance.run_once()

    assert refreshed == [("no1", 6000)]
    assert [item["action"] for item in result["items"]] == [
        "refreshed", "skipped",
    ]


def test_refresh_pages_route_accepts_account_and_wait_ms(monkeypatch):
    monkeypatch.setattr(config, "ORDERS_1688_API_KEY", "external-key")
    captured = {}

    async def fake_refresh(account_id, *, wait_ms):
        captured["account_id"] = account_id
        captured["wait_ms"] = wait_ms
        return {
            "ok": True,
            "account": account_id,
            "token_after": "present",
        }

    monkeypatch.setattr(
        orders_api, "refresh_account_1688_page", fake_refresh,
    )
    app = FastAPI()
    app.include_router(orders_api.router)
    client = TestClient(app)

    response = client.post(
        "/api/1688/refresh-pages?account=no3&waitMs=7000",
        headers={"X-API-Key": "external-key"},
    )

    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert captured == {"account_id": "no3", "wait_ms": 7000}
