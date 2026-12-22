"""飞书 · 安全合规 API 端点（自动生成，勿手工修改）。

来源：https://open.feishu.cn/document/server-docs/api-call-guide/server-api-list
"""

from __future__ import annotations

from ._base import ApiSpec, EndpointGroup


API_INDEX: dict[str, ApiSpec] = {
    "get_admin_v1_audit_infos": ApiSpec(
        title='获取行为审计日志数据',
        method="GET",
        path="/open-apis/admin/v1/audit_infos",
        scopes=('admin:audit_info:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/security_and_compliance-v1/audit_log/audit_data_get.md",
    ),
    "post_security_and_compliance_v1_openapi_logs_list_data": ApiSpec(
        title='获取OpenAPI审计日志数据',
        method="POST",
        path="/open-apis/security_and_compliance/v1/openapi_logs/list_data",
        scopes=('security_and_compliance:audit_log.openapi_log:readonly',),
        doc_url="https://open.feishu.cn/document/security_and_compliance-v1/openapi_log/list_data.md",
    ),
}


class SecurityEndpoints(EndpointGroup):
    module = "安全合规"
    api_index = API_INDEX

    def get_admin_v1_audit_infos(self, *, path_params=None, query=None, body=None):
        """获取行为审计日志数据 · GET /open-apis/admin/v1/audit_infos"""
        return self._call("get_admin_v1_audit_infos", path_params=path_params, query=query, body=body)

    def post_security_and_compliance_v1_openapi_logs_list_data(self, *, path_params=None, query=None, body=None):
        """获取OpenAPI审计日志数据 · POST /open-apis/security_and_compliance/v1/openapi_logs/list_data"""
        return self._call("post_security_and_compliance_v1_openapi_logs_list_data", path_params=path_params, query=query, body=body)
