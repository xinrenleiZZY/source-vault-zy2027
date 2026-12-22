"""飞书 · 消息流 API 端点（自动生成，勿手工修改）。

来源：https://open.feishu.cn/document/server-docs/api-call-guide/server-api-list
"""

from __future__ import annotations

from ._base import ApiSpec, EndpointGroup


API_INDEX: dict[str, ApiSpec] = {
    "post_im_v2_app_feed_card": ApiSpec(
        title='创建应用消息流卡片',
        method="POST",
        path="/open-apis/im/v2/app_feed_card",
        scopes=('im:app_feed_card:write',),
        doc_url="https://open.feishu.cn/document/im-v2/app_feed_card/create.md",
    ),
    "delete_im_v2_app_feed_card_batch": ApiSpec(
        title='删除应用消息流卡片',
        method="DELETE",
        path="/open-apis/im/v2/app_feed_card/batch",
        scopes=('im:app_feed_card:write',),
        doc_url="https://open.feishu.cn/document/im-v2/app_feed_card/delete.md",
    ),
    "put_im_v2_app_feed_card_batch": ApiSpec(
        title='更新应用消息流卡片',
        method="PUT",
        path="/open-apis/im/v2/app_feed_card/batch",
        scopes=('im:app_feed_card:write',),
        doc_url="https://open.feishu.cn/document/im-v2/app_feed_card/update.md",
    ),
    "put_im_v2_chat_button": ApiSpec(
        title='更新消息流卡片按钮',
        method="PUT",
        path="/open-apis/im/v2/chat_button",
        scopes=('im:app_feed_card:write',),
        doc_url="https://open.feishu.cn/document/im-v2/groups-bots/update.md",
    ),
    "patch_im_v2_feed_cards_by_feed_card_id": ApiSpec(
        title='即时提醒',
        method="PATCH",
        path="/open-apis/im/v2/feed_cards/:feed_card_id",
        scopes=('im:datasync.feed_card.time_sensitive:write',),
        doc_url="https://open.feishu.cn/document/im-v2/groups-bots/patch.md",
    ),
    "patch_im_v2_feed_cards_bot_time_sentive": ApiSpec(
        title='机器人单聊即时提醒',
        method="PATCH",
        path="/open-apis/im/v2/feed_cards/bot_time_sentive",
        scopes=('im:datasync.feed_card.time_sensitive:write',),
        doc_url="https://open.feishu.cn/document/im-v2/groups-bots/bot_time_sentive.md",
    ),
}


class FeedEndpoints(EndpointGroup):
    module = "消息流"
    api_index = API_INDEX

    def post_im_v2_app_feed_card(self, *, path_params=None, query=None, body=None):
        """创建应用消息流卡片 · POST /open-apis/im/v2/app_feed_card"""
        return self._call("post_im_v2_app_feed_card", path_params=path_params, query=query, body=body)

    def delete_im_v2_app_feed_card_batch(self, *, path_params=None, query=None, body=None):
        """删除应用消息流卡片 · DELETE /open-apis/im/v2/app_feed_card/batch"""
        return self._call("delete_im_v2_app_feed_card_batch", path_params=path_params, query=query, body=body)

    def put_im_v2_app_feed_card_batch(self, *, path_params=None, query=None, body=None):
        """更新应用消息流卡片 · PUT /open-apis/im/v2/app_feed_card/batch"""
        return self._call("put_im_v2_app_feed_card_batch", path_params=path_params, query=query, body=body)

    def put_im_v2_chat_button(self, *, path_params=None, query=None, body=None):
        """更新消息流卡片按钮 · PUT /open-apis/im/v2/chat_button"""
        return self._call("put_im_v2_chat_button", path_params=path_params, query=query, body=body)

    def patch_im_v2_feed_cards_by_feed_card_id(self, *, path_params=None, query=None, body=None):
        """即时提醒 · PATCH /open-apis/im/v2/feed_cards/:feed_card_id"""
        return self._call("patch_im_v2_feed_cards_by_feed_card_id", path_params=path_params, query=query, body=body)

    def patch_im_v2_feed_cards_bot_time_sentive(self, *, path_params=None, query=None, body=None):
        """机器人单聊即时提醒 · PATCH /open-apis/im/v2/feed_cards/bot_time_sentive"""
        return self._call("patch_im_v2_feed_cards_bot_time_sentive", path_params=path_params, query=query, body=body)
