"""飞书 · 事件与回调 API 端点（自动生成，勿手工修改）。

来源：https://open.feishu.cn/document/server-docs/api-call-guide/server-api-list
"""

from __future__ import annotations

from ._base import ApiSpec, EndpointGroup


API_INDEX: dict[str, ApiSpec] = {
    "get_event_v1_outbound_ip": ApiSpec(
        title='获取事件出口 IP',
        method="GET",
        path="/open-apis/event/v1/outbound_ip",
        scopes=('event:ip_list',),
        doc_url="https://open.feishu.cn/document/server-docs/event-subscription-guide/list.md",
    ),
}


class EventEndpoints(EndpointGroup):
    module = "事件与回调"
    api_index = API_INDEX

    def get_event_v1_outbound_ip(self, *, path_params=None, query=None, body=None):
        """获取事件出口 IP · GET /open-apis/event/v1/outbound_ip"""
        return self._call("get_event_v1_outbound_ip", path_params=path_params, query=query, body=body)
