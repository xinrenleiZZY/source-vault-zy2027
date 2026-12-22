"""飞书 · 公司圈 API 端点（自动生成，勿手工修改）。

来源：https://open.feishu.cn/document/server-docs/api-call-guide/server-api-list
"""

from __future__ import annotations

from ._base import ApiSpec, EndpointGroup


API_INDEX: dict[str, ApiSpec] = {
    "get_moments_v1_posts_by_post_id": ApiSpec(
        title='查询帖子信息',
        method="GET",
        path="/open-apis/moments/v1/posts/:post_id",
        scopes=('moments:moments:access_all', 'moments:moments:readonly',),
        doc_url="https://open.feishu.cn/document/moments-v1/post/get.md",
    ),
}


class MomentsEndpoints(EndpointGroup):
    module = "公司圈"
    api_index = API_INDEX

    def get_moments_v1_posts_by_post_id(self, *, path_params=None, query=None, body=None):
        """查询帖子信息 · GET /open-apis/moments/v1/posts/:post_id"""
        return self._call("get_moments_v1_posts_by_post_id", path_params=path_params, query=query, body=body)
