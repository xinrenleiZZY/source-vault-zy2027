"""飞书多维表格客户端：分页、原文保留和鉴权请求。"""

from __future__ import annotations

import io
import json
import urllib.parse
import urllib.request

import pytest

from app.clients.feishu import FeishuBitableClient, FeishuClientConfig
from app.exceptions import UpstreamRejectedError


def _response(payload: dict[str, object]) -> io.BytesIO:
    return io.BytesIO(json.dumps(payload, ensure_ascii=False).encode("utf-8"))


def test_fetch_snapshot_paginates_and_preserves_fields() -> None:
    requests: list[urllib.request.Request] = []

    def transport(request: urllib.request.Request, timeout: float) -> io.BytesIO:
        assert timeout == 30
        requests.append(request)
        url = urllib.parse.urlparse(request.full_url)
        query = urllib.parse.parse_qs(url.query)
        if url.path.endswith("/tenant_access_token/internal"):
            return _response({"code": 0, "tenant_access_token": "tenant-token"})
        assert request.headers["Authorization"] == "Bearer tenant-token"
        if url.path.endswith("/fields"):
            return _response(
                {
                    "code": 0,
                    "data": {
                        "has_more": False,
                        "items": [
                            {
                                "field_name": "SKU",
                                "type": 1,
                                "ui_type": "Text",
                                "property": None,
                            },
                            {
                                "field_name": "品名",
                                "type": 1,
                                "ui_type": "Text",
                                "property": {},
                            },
                        ],
                    },
                }
            )
        if url.path.endswith("/records") and not query.get("page_token"):
            return _response(
                {
                    "code": 0,
                    "data": {
                        "has_more": True,
                        "page_token": "next-page",
                        "items": [
                            {
                                "record_id": "rec-1",
                                "fields": {"SKU": "A-1", "品名": "商品一", "数量": 0},
                                "extra": {"keep": True},
                            }
                        ],
                    },
                }
            )
        assert query["page_token"] == ["next-page"]
        return _response(
            {
                "code": 0,
                "data": {
                    "has_more": False,
                    "items": [
                        {
                            "record_id": "rec-2",
                            "fields": {"SKU": "B-1", "品名": "商品二", "启用": False},
                        }
                    ],
                },
            }
        )

    client = FeishuBitableClient(
        FeishuClientConfig(
            app_id="app-id",
            app_secret="app-secret",
            app_token="app-token",
            table_id="table-id",
            view_id="view-id",
            transport=transport,
        )
    )
    snapshot = client.fetch_snapshot()

    assert [field.field_name for field in snapshot.fields] == ["SKU", "品名"]
    assert [record.record_id for record in snapshot.records] == ["rec-1", "rec-2"]
    assert snapshot.records[0].fields["数量"] == 0
    assert snapshot.records[1].fields["启用"] is False
    assert snapshot.records[0].raw["extra"] == {"keep": True}
    assert len(requests) == 4


def test_feishu_error_does_not_echo_app_secret() -> None:
    secret = "must-not-appear"

    def transport(request: urllib.request.Request, timeout: float) -> io.BytesIO:
        return _response({"code": 10003, "msg": "invalid credential"})

    client = FeishuBitableClient(
        FeishuClientConfig(
            app_id="app-id",
            app_secret=secret,
            app_token="app-token",
            table_id="table-id",
            transport=transport,
        )
    )
    with pytest.raises(UpstreamRejectedError) as excinfo:
        client.fetch_snapshot()
    assert "10003" in str(excinfo.value)
    assert secret not in str(excinfo.value)
