"""飞书 · 飞书主数据 API 端点（自动生成，勿手工修改）。

来源：https://open.feishu.cn/document/server-docs/api-call-guide/server-api-list
"""

from __future__ import annotations

from ._base import ApiSpec, EndpointGroup


API_INDEX: dict[str, ApiSpec] = {
    "post_mdm_v1_user_auth_data_relations_bind": ApiSpec(
        title='用户数据维度绑定',
        method="POST",
        path="/open-apis/mdm/v1/user_auth_data_relations/bind",
        scopes=('mdm:user_auth',),
        doc_url="https://open.feishu.cn/document/server-docs/mdm-v1/user_auth_data_relation/bind.md",
    ),
    "post_mdm_v1_user_auth_data_relations_unbind": ApiSpec(
        title='用户数据维度解绑',
        method="POST",
        path="/open-apis/mdm/v1/user_auth_data_relations/unbind",
        scopes=('mdm:user_auth',),
        doc_url="https://open.feishu.cn/document/server-docs/mdm-v1/user_auth_data_relation/unbind.md",
    ),
    "get_mdm_v3_batch_country_region": ApiSpec(
        title='根据主数据编码批量查询国家/地区',
        method="GET",
        path="/open-apis/mdm/v3/batch_country_region",
        scopes=('mdm:country_region:read',),
        doc_url="https://open.feishu.cn/document/mdm-v1/mdm-v3/country_region/get.md",
    ),
    "get_mdm_v3_country_regions": ApiSpec(
        title='分页批量查询国家/地区',
        method="GET",
        path="/open-apis/mdm/v3/country_regions",
        scopes=('mdm:country_region:read',),
        doc_url="https://open.feishu.cn/document/mdm-v1/mdm-v3/country_region/list.md",
    ),
}


class MdmEndpoints(EndpointGroup):
    module = "飞书主数据"
    api_index = API_INDEX

    def post_mdm_v1_user_auth_data_relations_bind(self, *, path_params=None, query=None, body=None):
        """用户数据维度绑定 · POST /open-apis/mdm/v1/user_auth_data_relations/bind"""
        return self._call("post_mdm_v1_user_auth_data_relations_bind", path_params=path_params, query=query, body=body)

    def post_mdm_v1_user_auth_data_relations_unbind(self, *, path_params=None, query=None, body=None):
        """用户数据维度解绑 · POST /open-apis/mdm/v1/user_auth_data_relations/unbind"""
        return self._call("post_mdm_v1_user_auth_data_relations_unbind", path_params=path_params, query=query, body=body)

    def get_mdm_v3_batch_country_region(self, *, path_params=None, query=None, body=None):
        """根据主数据编码批量查询国家/地区 · GET /open-apis/mdm/v3/batch_country_region"""
        return self._call("get_mdm_v3_batch_country_region", path_params=path_params, query=query, body=body)

    def get_mdm_v3_country_regions(self, *, path_params=None, query=None, body=None):
        """分页批量查询国家/地区 · GET /open-apis/mdm/v3/country_regions"""
        return self._call("get_mdm_v3_country_regions", path_params=path_params, query=query, body=body)
