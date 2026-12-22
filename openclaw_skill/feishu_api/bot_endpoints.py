"""飞书 · 机器人 API 端点（自动生成，勿手工修改）。

来源：https://open.feishu.cn/document/server-docs/api-call-guide/server-api-list
"""

from __future__ import annotations

from ._base import ApiSpec, EndpointGroup


API_INDEX: dict[str, ApiSpec] = {
    "get_bot_v3_info": ApiSpec(
        title='获取机器人信息',
        method="GET",
        path="/open-apis/bot/v3/info",
        scopes=(),
        doc_url="https://open.feishu.cn/document/client-docs/bot-v3/obtain-bot-info.md",
    ),
}


class BotEndpoints(EndpointGroup):
    module = "机器人"
    api_index = API_INDEX

    def get_bot_v3_info(self, *, path_params=None, query=None, body=None):
        """获取机器人信息 · GET /open-apis/bot/v3/info"""
        return self._call("get_bot_v3_info", path_params=path_params, query=query, body=body)
