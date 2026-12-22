"""飞书 · 飞书卡片 API 端点（自动生成，勿手工修改）。

来源：https://open.feishu.cn/document/server-docs/api-call-guide/server-api-list
"""

from __future__ import annotations

from ._base import ApiSpec, EndpointGroup


API_INDEX: dict[str, ApiSpec] = {
    "post_cardkit_v1_cards": ApiSpec(
        title='创建卡片实体',
        method="POST",
        path="/open-apis/cardkit/v1/cards",
        scopes=('cardkit:card:write',),
        doc_url="https://open.feishu.cn/document/cardkit-v1/card/create.md",
    ),
    "put_cardkit_v1_cards_by_card_id": ApiSpec(
        title='全量更新卡片实体',
        method="PUT",
        path="/open-apis/cardkit/v1/cards/:card_id",
        scopes=('cardkit:card:write',),
        doc_url="https://open.feishu.cn/document/cardkit-v1/card/update.md",
    ),
    "post_cardkit_v1_cards_by_card_id_batch_update": ApiSpec(
        title='局部更新卡片实体',
        method="POST",
        path="/open-apis/cardkit/v1/cards/:card_id/batch_update",
        scopes=('cardkit:card:write',),
        doc_url="https://open.feishu.cn/document/cardkit-v1/card/batch_update.md",
    ),
    "post_cardkit_v1_cards_by_card_id_elements": ApiSpec(
        title='新增组件',
        method="POST",
        path="/open-apis/cardkit/v1/cards/:card_id/elements",
        scopes=('cardkit:card:write',),
        doc_url="https://open.feishu.cn/document/cardkit-v1/card-element/create.md",
    ),
    "delete_cardkit_v1_cards_by_card_id_elements_by_element_id": ApiSpec(
        title='删除组件',
        method="DELETE",
        path="/open-apis/cardkit/v1/cards/:card_id/elements/:element_id",
        scopes=('cardkit:card:write',),
        doc_url="https://open.feishu.cn/document/cardkit-v1/card-element/delete.md",
    ),
    "patch_cardkit_v1_cards_by_card_id_elements_by_element_id": ApiSpec(
        title='更新组件属性',
        method="PATCH",
        path="/open-apis/cardkit/v1/cards/:card_id/elements/:element_id",
        scopes=('cardkit:card:write',),
        doc_url="https://open.feishu.cn/document/cardkit-v1/card-element/patch.md",
    ),
    "put_cardkit_v1_cards_by_card_id_elements_by_element_id": ApiSpec(
        title='更新组件',
        method="PUT",
        path="/open-apis/cardkit/v1/cards/:card_id/elements/:element_id",
        scopes=('cardkit:card:write',),
        doc_url="https://open.feishu.cn/document/cardkit-v1/card-element/update.md",
    ),
    "put_cardkit_v1_cards_by_card_id_elements_by_element_id_content": ApiSpec(
        title='流式更新文本',
        method="PUT",
        path="/open-apis/cardkit/v1/cards/:card_id/elements/:element_id/content",
        scopes=('cardkit:card:write',),
        doc_url="https://open.feishu.cn/document/cardkit-v1/card-element/content.md",
    ),
    "patch_cardkit_v1_cards_by_card_id_settings": ApiSpec(
        title='更新卡片实体配置',
        method="PATCH",
        path="/open-apis/cardkit/v1/cards/:card_id/settings",
        scopes=('cardkit:card:write',),
        doc_url="https://open.feishu.cn/document/cardkit-v1/card/settings.md",
    ),
}


class CardkitEndpoints(EndpointGroup):
    module = "飞书卡片"
    api_index = API_INDEX

    def post_cardkit_v1_cards(self, *, path_params=None, query=None, body=None):
        """创建卡片实体 · POST /open-apis/cardkit/v1/cards"""
        return self._call("post_cardkit_v1_cards", path_params=path_params, query=query, body=body)

    def put_cardkit_v1_cards_by_card_id(self, *, path_params=None, query=None, body=None):
        """全量更新卡片实体 · PUT /open-apis/cardkit/v1/cards/:card_id"""
        return self._call("put_cardkit_v1_cards_by_card_id", path_params=path_params, query=query, body=body)

    def post_cardkit_v1_cards_by_card_id_batch_update(self, *, path_params=None, query=None, body=None):
        """局部更新卡片实体 · POST /open-apis/cardkit/v1/cards/:card_id/batch_update"""
        return self._call("post_cardkit_v1_cards_by_card_id_batch_update", path_params=path_params, query=query, body=body)

    def post_cardkit_v1_cards_by_card_id_elements(self, *, path_params=None, query=None, body=None):
        """新增组件 · POST /open-apis/cardkit/v1/cards/:card_id/elements"""
        return self._call("post_cardkit_v1_cards_by_card_id_elements", path_params=path_params, query=query, body=body)

    def delete_cardkit_v1_cards_by_card_id_elements_by_element_id(self, *, path_params=None, query=None, body=None):
        """删除组件 · DELETE /open-apis/cardkit/v1/cards/:card_id/elements/:element_id"""
        return self._call("delete_cardkit_v1_cards_by_card_id_elements_by_element_id", path_params=path_params, query=query, body=body)

    def patch_cardkit_v1_cards_by_card_id_elements_by_element_id(self, *, path_params=None, query=None, body=None):
        """更新组件属性 · PATCH /open-apis/cardkit/v1/cards/:card_id/elements/:element_id"""
        return self._call("patch_cardkit_v1_cards_by_card_id_elements_by_element_id", path_params=path_params, query=query, body=body)

    def put_cardkit_v1_cards_by_card_id_elements_by_element_id(self, *, path_params=None, query=None, body=None):
        """更新组件 · PUT /open-apis/cardkit/v1/cards/:card_id/elements/:element_id"""
        return self._call("put_cardkit_v1_cards_by_card_id_elements_by_element_id", path_params=path_params, query=query, body=body)

    def put_cardkit_v1_cards_by_card_id_elements_by_element_id_content(self, *, path_params=None, query=None, body=None):
        """流式更新文本 · PUT /open-apis/cardkit/v1/cards/:card_id/elements/:element_id/content"""
        return self._call("put_cardkit_v1_cards_by_card_id_elements_by_element_id_content", path_params=path_params, query=query, body=body)

    def patch_cardkit_v1_cards_by_card_id_settings(self, *, path_params=None, query=None, body=None):
        """更新卡片实体配置 · PATCH /open-apis/cardkit/v1/cards/:card_id/settings"""
        return self._call("patch_cardkit_v1_cards_by_card_id_settings", path_params=path_params, query=query, body=body)
