"""飞书 API 端点公共基类。

* ``client=None`` 时只构造 :class:`ApiRequest`（dry-run，不联网），便于核对参数；
* 传入 :class:`feishu_api.client.FeishuClient` 时真实调用并返回 ``data``。

路径中的 ``:param`` 通过 ``path_params`` 替换。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any
from urllib.parse import quote

if TYPE_CHECKING:  # pragma: no cover
    from .client import FeishuClient


@dataclass(frozen=True)
class ApiSpec:
    title: str
    method: str
    path: str
    scopes: tuple[str, ...] = ()
    doc_url: str = ""


@dataclass(frozen=True)
class ApiRequest:
    method: str
    path: str
    query: dict[str, Any] = field(default_factory=dict)
    body: Any = None
    scopes: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "method": self.method,
            "path": self.path,
            "query": self.query,
            "body": self.body,
            "scopes": list(self.scopes),
        }


class EndpointGroup:
    """一组同模块 API 的调用入口。"""

    module: str = ""
    api_index: dict[str, ApiSpec] = {}

    def __init__(self, client: "FeishuClient | None" = None):
        self.client = client

    # -- 构造 ------------------------------------------------------------
    def build(
        self,
        key: str,
        *,
        path_params: dict[str, Any] | None = None,
        query: dict[str, Any] | None = None,
        body: Any = None,
    ) -> ApiRequest:
        spec = self.api_index[key]
        path = spec.path
        for name, value in (path_params or {}).items():
            path = path.replace(f":{name}", quote(str(value), safe=""))
        if ":" in path:
            raise ValueError(f"missing path_params for {path}")
        clean_query = {k: v for k, v in (query or {}).items() if v is not None}
        return ApiRequest(
            method=spec.method,
            path=path,
            query=clean_query,
            body=body,
            scopes=spec.scopes,
        )

    def _call(
        self,
        key: str,
        *,
        path_params: dict[str, Any] | None = None,
        query: dict[str, Any] | None = None,
        body: Any = None,
    ):
        request = self.build(key, path_params=path_params, query=query, body=body)
        if self.client is None:
            return request
        payload = self.client.request(
            request.method,
            request.path,
            query=request.query or None,
            body=request.body,
        )
        code = payload.get("code")
        if code != 0:
            raise RuntimeError(
                f"Feishu {self.module} API failed: {code} {payload.get('msg')}"
            )
        return payload.get("data")

    def methods(self) -> list[str]:
        return list(self.api_index)

    def describe(self, key: str) -> ApiSpec:
        return self.api_index[key]
