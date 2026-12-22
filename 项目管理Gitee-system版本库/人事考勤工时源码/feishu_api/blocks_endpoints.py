"""飞书 · 工作台小组件 API 端点（自动生成，勿手工修改）。

来源：https://open.feishu.cn/document/server-docs/api-call-guide/server-api-list
"""

from __future__ import annotations

from ._base import ApiSpec, EndpointGroup


API_INDEX: dict[str, ApiSpec] = {
    "post_block_v2_entities": ApiSpec(
        title='创建 BlockEntity',
        method="POST",
        path="/open-apis/block/v2/entities",
        scopes=('block:entity',),
        doc_url="https://open.feishu.cn/document/client-docs/block/api/block-v2/create.md",
    ),
    "put_block_v2_entities_by_block_id": ApiSpec(
        title='更新 BlockEntity',
        method="PUT",
        path="/open-apis/block/v2/entities/:block_id",
        scopes=('block:entity',),
        doc_url="https://open.feishu.cn/document/client-docs/block/api/block-v2/update.md",
    ),
    "post_block_v2_message": ApiSpec(
        title='Block消息推送',
        method="POST",
        path="/open-apis/block/v2/message",
        scopes=('block:message',),
        doc_url="https://open.feishu.cn/document/client-docs/block/api/block-v2/create-2.md",
    ),
}


class BlocksEndpoints(EndpointGroup):
    module = "工作台小组件"
    api_index = API_INDEX

    def post_block_v2_entities(self, *, path_params=None, query=None, body=None):
        """创建 BlockEntity · POST /open-apis/block/v2/entities"""
        return self._call("post_block_v2_entities", path_params=path_params, query=query, body=body)

    def put_block_v2_entities_by_block_id(self, *, path_params=None, query=None, body=None):
        """更新 BlockEntity · PUT /open-apis/block/v2/entities/:block_id"""
        return self._call("put_block_v2_entities_by_block_id", path_params=path_params, query=query, body=body)

    def post_block_v2_message(self, *, path_params=None, query=None, body=None):
        """Block消息推送 · POST /open-apis/block/v2/message"""
        return self._call("post_block_v2_message", path_params=path_params, query=query, body=body)
