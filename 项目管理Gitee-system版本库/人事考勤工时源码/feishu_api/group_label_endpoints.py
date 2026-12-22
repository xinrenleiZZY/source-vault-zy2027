"""飞书 · 企业自定义群标签 API 端点（自动生成，勿手工修改）。

来源：https://open.feishu.cn/document/server-docs/api-call-guide/server-api-list
"""

from __future__ import annotations

from ._base import ApiSpec, EndpointGroup


API_INDEX: dict[str, ApiSpec] = {
    "get_im_v2_biz_entity_tag_relation": ApiSpec(
        title='查询实体与标签的绑定关系',
        method="GET",
        path="/open-apis/im/v2/biz_entity_tag_relation",
        scopes=('im:biz_entity_tag_relation:read', 'im:tag:read',),
        doc_url="https://open.feishu.cn/document/tenant-tag/get.md",
    ),
    "post_im_v2_biz_entity_tag_relation": ApiSpec(
        title='绑定标签到群',
        method="POST",
        path="/open-apis/im/v2/biz_entity_tag_relation",
        scopes=('im:biz_entity_tag_relation:write',),
        doc_url="https://open.feishu.cn/document/tenant-tag/create-2.md",
    ),
    "put_im_v2_biz_entity_tag_relation": ApiSpec(
        title='解绑标签与群',
        method="PUT",
        path="/open-apis/im/v2/biz_entity_tag_relation",
        scopes=('im:biz_entity_tag_relation:write',),
        doc_url="https://open.feishu.cn/document/tenant-tag/update.md",
    ),
    "get_im_v2_tags": ApiSpec(
        title='查询标签',
        method="GET",
        path="/open-apis/im/v2/tags",
        scopes=('im:tag:read',),
        doc_url="https://open.feishu.cn/document/tenant-tag/list.md",
    ),
    "post_im_v2_tags": ApiSpec(
        title='创建标签',
        method="POST",
        path="/open-apis/im/v2/tags",
        scopes=('im:tag:write',),
        doc_url="https://open.feishu.cn/document/tenant-tag/create.md",
    ),
    "patch_im_v2_tags_by_tag_id": ApiSpec(
        title='修改标签',
        method="PATCH",
        path="/open-apis/im/v2/tags/:tag_id",
        scopes=('im:tag:write',),
        doc_url="https://open.feishu.cn/document/tenant-tag/patch.md",
    ),
}


class GroupLabelEndpoints(EndpointGroup):
    module = "企业自定义群标签"
    api_index = API_INDEX

    def get_im_v2_biz_entity_tag_relation(self, *, path_params=None, query=None, body=None):
        """查询实体与标签的绑定关系 · GET /open-apis/im/v2/biz_entity_tag_relation"""
        return self._call("get_im_v2_biz_entity_tag_relation", path_params=path_params, query=query, body=body)

    def post_im_v2_biz_entity_tag_relation(self, *, path_params=None, query=None, body=None):
        """绑定标签到群 · POST /open-apis/im/v2/biz_entity_tag_relation"""
        return self._call("post_im_v2_biz_entity_tag_relation", path_params=path_params, query=query, body=body)

    def put_im_v2_biz_entity_tag_relation(self, *, path_params=None, query=None, body=None):
        """解绑标签与群 · PUT /open-apis/im/v2/biz_entity_tag_relation"""
        return self._call("put_im_v2_biz_entity_tag_relation", path_params=path_params, query=query, body=body)

    def get_im_v2_tags(self, *, path_params=None, query=None, body=None):
        """查询标签 · GET /open-apis/im/v2/tags"""
        return self._call("get_im_v2_tags", path_params=path_params, query=query, body=body)

    def post_im_v2_tags(self, *, path_params=None, query=None, body=None):
        """创建标签 · POST /open-apis/im/v2/tags"""
        return self._call("post_im_v2_tags", path_params=path_params, query=query, body=body)

    def patch_im_v2_tags_by_tag_id(self, *, path_params=None, query=None, body=None):
        """修改标签 · PATCH /open-apis/im/v2/tags/:tag_id"""
        return self._call("patch_im_v2_tags_by_tag_id", path_params=path_params, query=query, body=body)
