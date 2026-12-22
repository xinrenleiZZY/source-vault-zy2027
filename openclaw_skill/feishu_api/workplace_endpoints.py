"""飞书 · 工作台 API 端点（自动生成，勿手工修改）。

来源：https://open.feishu.cn/document/server-docs/api-call-guide/server-api-list
"""

from __future__ import annotations

from ._base import ApiSpec, EndpointGroup


API_INDEX: dict[str, ApiSpec] = {
    "get_application_v5_applications_favourite": ApiSpec(
        title='获取用户自定义常用的应用',
        method="GET",
        path="/open-apis/application/v5/applications/favourite",
        scopes=('admin:app.info:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/workplace-v1/app_recommend_rule/favourite.md",
    ),
    "get_application_v5_applications_recommend": ApiSpec(
        title='获取管理员推荐的应用',
        method="GET",
        path="/open-apis/application/v5/applications/recommend",
        scopes=('admin:app.info:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/workplace-v1/app_recommend_rule/recommend.md",
    ),
    "get_application_v6_app_recommend_rules": ApiSpec(
        title='获取当前设置的推荐规则列表',
        method="GET",
        path="/open-apis/application/v6/app_recommend_rules",
        scopes=('application:app_recommend_rule:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/workplace-v1/app_recommend_rule/list.md",
    ),
    "post_workplace_v1_custom_workplace_access_data_search": ApiSpec(
        title='获取定制工作台访问数据',
        method="POST",
        path="/open-apis/workplace/v1/custom_workplace_access_data/search",
        scopes=('workplace:workplace_using_data:read',),
        doc_url="https://open.feishu.cn/document/workplace-v1/workplace_access_data/search-3.md",
    ),
    "post_workplace_v1_workplace_access_data_search": ApiSpec(
        title='获取工作台访问数据',
        method="POST",
        path="/open-apis/workplace/v1/workplace_access_data/search",
        scopes=('workplace:workplace_using_data:read',),
        doc_url="https://open.feishu.cn/document/workplace-v1/workplace_access_data/search.md",
    ),
    "post_workplace_v1_workplace_block_access_data_search": ApiSpec(
        title='获取定制工作台小组件访问数据',
        method="POST",
        path="/open-apis/workplace/v1/workplace_block_access_data/search",
        scopes=('workplace:workplace_using_data:read',),
        doc_url="https://open.feishu.cn/document/workplace-v1/workplace_access_data/search-2.md",
    ),
}


class WorkplaceEndpoints(EndpointGroup):
    module = "工作台"
    api_index = API_INDEX

    def get_application_v5_applications_favourite(self, *, path_params=None, query=None, body=None):
        """获取用户自定义常用的应用 · GET /open-apis/application/v5/applications/favourite"""
        return self._call("get_application_v5_applications_favourite", path_params=path_params, query=query, body=body)

    def get_application_v5_applications_recommend(self, *, path_params=None, query=None, body=None):
        """获取管理员推荐的应用 · GET /open-apis/application/v5/applications/recommend"""
        return self._call("get_application_v5_applications_recommend", path_params=path_params, query=query, body=body)

    def get_application_v6_app_recommend_rules(self, *, path_params=None, query=None, body=None):
        """获取当前设置的推荐规则列表 · GET /open-apis/application/v6/app_recommend_rules"""
        return self._call("get_application_v6_app_recommend_rules", path_params=path_params, query=query, body=body)

    def post_workplace_v1_custom_workplace_access_data_search(self, *, path_params=None, query=None, body=None):
        """获取定制工作台访问数据 · POST /open-apis/workplace/v1/custom_workplace_access_data/search"""
        return self._call("post_workplace_v1_custom_workplace_access_data_search", path_params=path_params, query=query, body=body)

    def post_workplace_v1_workplace_access_data_search(self, *, path_params=None, query=None, body=None):
        """获取工作台访问数据 · POST /open-apis/workplace/v1/workplace_access_data/search"""
        return self._call("post_workplace_v1_workplace_access_data_search", path_params=path_params, query=query, body=body)

    def post_workplace_v1_workplace_block_access_data_search(self, *, path_params=None, query=None, body=None):
        """获取定制工作台小组件访问数据 · POST /open-apis/workplace/v1/workplace_block_access_data/search"""
        return self._call("post_workplace_v1_workplace_block_access_data_search", path_params=path_params, query=query, body=body)
