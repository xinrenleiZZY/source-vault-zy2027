"""飞书 · 认证及授权 API 端点（自动生成，勿手工修改）。

来源：https://open.feishu.cn/document/server-docs/api-call-guide/server-api-list
"""

from __future__ import annotations

from ._base import ApiSpec, EndpointGroup


API_INDEX: dict[str, ApiSpec] = {
    "post_auth_v3_app_access_token": ApiSpec(
        title='商店应用获取 app_access_token',
        method="POST",
        path="/open-apis/auth/v3/app_access_token",
        scopes=(),
        doc_url="https://open.feishu.cn/document/server-docs/authentication-management/access-token/app_access_token.md",
    ),
    "post_auth_v3_app_access_token_internal": ApiSpec(
        title='自建应用获取 app_access_token',
        method="POST",
        path="/open-apis/auth/v3/app_access_token/internal",
        scopes=(),
        doc_url="https://open.feishu.cn/document/server-docs/authentication-management/access-token/app_access_token_internal.md",
    ),
    "post_auth_v3_app_ticket_resend": ApiSpec(
        title='重新获取 app_ticket',
        method="POST",
        path="/open-apis/auth/v3/app_ticket/resend",
        scopes=(),
        doc_url="https://open.feishu.cn/document/server-docs/authentication-management/access-token/app_ticket_resend.md",
    ),
    "post_auth_v3_tenant_access_token": ApiSpec(
        title='商店应用获取 tenant_access_token',
        method="POST",
        path="/open-apis/auth/v3/tenant_access_token",
        scopes=(),
        doc_url="https://open.feishu.cn/document/server-docs/authentication-management/access-token/tenant_access_token.md",
    ),
    "post_auth_v3_tenant_access_token_internal": ApiSpec(
        title='自建应用获取 tenant_access_token',
        method="POST",
        path="/open-apis/auth/v3/tenant_access_token/internal",
        scopes=(),
        doc_url="https://open.feishu.cn/document/server-docs/authentication-management/access-token/tenant_access_token_internal.md",
    ),
    "get_authen_v1_user_info": ApiSpec(
        title='获取用户信息',
        method="GET",
        path="/open-apis/authen/v1/user_info",
        scopes=('contact:contact:access_as_app', 'contact:contact:readonly', 'contact:contact:readonly_as_app', 'contact:user.email:readonly', 'contact:user.employee:readonly', 'contact:user.employee_id:readonly', 'contact:user.phone:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/authentication-management/login-state-management/get.md",
    ),
    "post_authen_v2_oauth_token": ApiSpec(
        title='获取 user_access_token',
        method="POST",
        path="/open-apis/authen/v2/oauth/token",
        scopes=(),
        doc_url="https://open.feishu.cn/document/authentication-management/access-token/get-user-access-token.md",
    ),
    "post_authen_v2_oauth_token_2": ApiSpec(
        title='刷新 user_access_token',
        method="POST",
        path="/open-apis/authen/v2/oauth/token",
        scopes=(),
        doc_url="https://open.feishu.cn/document/authentication-management/access-token/refresh-user-access-token.md",
    ),
    "post_jssdk_ticket_get": ApiSpec(
        title='获取 JSAPI 临时授权凭证',
        method="POST",
        path="/open-apis/jssdk/ticket/get",
        scopes=(),
        doc_url="https://open.feishu.cn/document/authentication-management/access-token/authorization.md",
    ),
    "post_passport_v1_sessions_logout": ApiSpec(
        title='退出登录',
        method="POST",
        path="/open-apis/passport/v1/sessions/logout",
        scopes=('passport:session:logout',),
        doc_url="https://open.feishu.cn/document/authentication-management/login-state-management/logout.md",
    ),
    "post_passport_v1_sessions_query": ApiSpec(
        title='批量获取脱敏的用户登录信息',
        method="POST",
        path="/open-apis/passport/v1/sessions/query",
        scopes=('passport:session_mask:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/authentication-management/login-state-management/query.md",
    ),
}


class AuthEndpoints(EndpointGroup):
    module = "认证及授权"
    api_index = API_INDEX

    def post_auth_v3_app_access_token(self, *, path_params=None, query=None, body=None):
        """商店应用获取 app_access_token · POST /open-apis/auth/v3/app_access_token"""
        return self._call("post_auth_v3_app_access_token", path_params=path_params, query=query, body=body)

    def post_auth_v3_app_access_token_internal(self, *, path_params=None, query=None, body=None):
        """自建应用获取 app_access_token · POST /open-apis/auth/v3/app_access_token/internal"""
        return self._call("post_auth_v3_app_access_token_internal", path_params=path_params, query=query, body=body)

    def post_auth_v3_app_ticket_resend(self, *, path_params=None, query=None, body=None):
        """重新获取 app_ticket · POST /open-apis/auth/v3/app_ticket/resend"""
        return self._call("post_auth_v3_app_ticket_resend", path_params=path_params, query=query, body=body)

    def post_auth_v3_tenant_access_token(self, *, path_params=None, query=None, body=None):
        """商店应用获取 tenant_access_token · POST /open-apis/auth/v3/tenant_access_token"""
        return self._call("post_auth_v3_tenant_access_token", path_params=path_params, query=query, body=body)

    def post_auth_v3_tenant_access_token_internal(self, *, path_params=None, query=None, body=None):
        """自建应用获取 tenant_access_token · POST /open-apis/auth/v3/tenant_access_token/internal"""
        return self._call("post_auth_v3_tenant_access_token_internal", path_params=path_params, query=query, body=body)

    def get_authen_v1_user_info(self, *, path_params=None, query=None, body=None):
        """获取用户信息 · GET /open-apis/authen/v1/user_info"""
        return self._call("get_authen_v1_user_info", path_params=path_params, query=query, body=body)

    def post_authen_v2_oauth_token(self, *, path_params=None, query=None, body=None):
        """获取 user_access_token · POST /open-apis/authen/v2/oauth/token"""
        return self._call("post_authen_v2_oauth_token", path_params=path_params, query=query, body=body)

    def post_authen_v2_oauth_token_2(self, *, path_params=None, query=None, body=None):
        """刷新 user_access_token · POST /open-apis/authen/v2/oauth/token"""
        return self._call("post_authen_v2_oauth_token_2", path_params=path_params, query=query, body=body)

    def post_jssdk_ticket_get(self, *, path_params=None, query=None, body=None):
        """获取 JSAPI 临时授权凭证 · POST /open-apis/jssdk/ticket/get"""
        return self._call("post_jssdk_ticket_get", path_params=path_params, query=query, body=body)

    def post_passport_v1_sessions_logout(self, *, path_params=None, query=None, body=None):
        """退出登录 · POST /open-apis/passport/v1/sessions/logout"""
        return self._call("post_passport_v1_sessions_logout", path_params=path_params, query=query, body=body)

    def post_passport_v1_sessions_query(self, *, path_params=None, query=None, body=None):
        """批量获取脱敏的用户登录信息 · POST /open-apis/passport/v1/sessions/query"""
        return self._call("post_passport_v1_sessions_query", path_params=path_params, query=query, body=body)
