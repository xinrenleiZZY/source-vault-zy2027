"""飞书 · 认证信息 API 端点（自动生成，勿手工修改）。

来源：https://open.feishu.cn/document/server-docs/api-call-guide/server-api-list
"""

from __future__ import annotations

from ._base import ApiSpec, EndpointGroup


API_INDEX: dict[str, ApiSpec] = {
    "get_verification_v1_verification": ApiSpec(
        title='获取认证信息',
        method="GET",
        path="/open-apis/verification/v1/verification",
        scopes=('verification:verification_information:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/verification-v1/get.md",
    ),
}


class VerificationEndpoints(EndpointGroup):
    module = "认证信息"
    api_index = API_INDEX

    def get_verification_v1_verification(self, *, path_params=None, query=None, body=None):
        """获取认证信息 · GET /open-apis/verification/v1/verification"""
        return self._call("get_verification_v1_verification", path_params=path_params, query=query, body=body)
