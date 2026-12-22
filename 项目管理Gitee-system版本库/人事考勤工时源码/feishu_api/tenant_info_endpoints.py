"""飞书 · 企业信息 API 端点（自动生成，勿手工修改）。

来源：https://open.feishu.cn/document/server-docs/api-call-guide/server-api-list
"""

from __future__ import annotations

from ._base import ApiSpec, EndpointGroup


API_INDEX: dict[str, ApiSpec] = {
    "get_tenant_v2_tenant_assign_info_list_query": ApiSpec(
        title='获取企业席位信息接口',
        method="GET",
        path="/open-apis/tenant/v2/tenant/assign_info_list/query",
        scopes=('tenant:tenant.product_assign_info:read',),
        doc_url="https://open.feishu.cn/document/server-docs/tenant-v2/tenant-product_assign_info/query.md",
    ),
    "get_tenant_v2_tenant_query": ApiSpec(
        title='获取企业信息',
        method="GET",
        path="/open-apis/tenant/v2/tenant/query",
        scopes=('tenant:tenant:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/tenant-v2/query.md",
    ),
}


class TenantInfoEndpoints(EndpointGroup):
    module = "企业信息"
    api_index = API_INDEX

    def get_tenant_v2_tenant_assign_info_list_query(self, *, path_params=None, query=None, body=None):
        """获取企业席位信息接口 · GET /open-apis/tenant/v2/tenant/assign_info_list/query"""
        return self._call("get_tenant_v2_tenant_assign_info_list_query", path_params=path_params, query=query, body=body)

    def get_tenant_v2_tenant_query(self, *, path_params=None, query=None, body=None):
        """获取企业信息 · GET /open-apis/tenant/v2/tenant/query"""
        return self._call("get_tenant_v2_tenant_query", path_params=path_params, query=query, body=body)
