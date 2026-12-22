"""飞书 · 应用信息 API 端点（自动生成，勿手工修改）。

来源：https://open.feishu.cn/document/server-docs/api-call-guide/server-api-list
"""

from __future__ import annotations

from ._base import ApiSpec, EndpointGroup


API_INDEX: dict[str, ApiSpec] = {
    "get_application_v1_user_visible_apps": ApiSpec(
        title='获取用户可用的应用',
        method="GET",
        path="/open-apis/application/v1/user/visible_apps",
        scopes=(),
        doc_url="https://open.feishu.cn/document/server-docs/application-v6/admin/obtain-the-apps-available-to-a-user.md",
    ),
    "get_application_v2_app_visibility": ApiSpec(
        title='获取应用在企业内的可用范围',
        method="GET",
        path="/open-apis/application/v2/app/visibility",
        scopes=('admin:app.info:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/application-v6/admin/obtain-the-app-availability-in-an-organization.md",
    ),
    "get_application_v3_is_user_admin": ApiSpec(
        title='校验应用管理员',
        method="GET",
        path="/open-apis/application/v3/is_user_admin",
        scopes=('admin:app.admin:check', 'admin:app.admin:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/application-v6/admin/verify-app-admin.md",
    ),
    "post_application_v6_app_badge_set": ApiSpec(
        title='更新应用红点',
        method="POST",
        path="/open-apis/application/v6/app_badge/set",
        scopes=('contact:user.employee_id:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/application-v6/app_badge/set.md",
    ),
    "get_application_v6_applications": ApiSpec(
        title='获取企业安装的应用',
        method="GET",
        path="/open-apis/application/v6/applications",
        scopes=('admin:app.info:readonly',),
        doc_url="https://open.feishu.cn/document/application-v6/admin/list.md",
    ),
    "get_application_v6_applications_by_app_id": ApiSpec(
        title='获取应用信息',
        method="GET",
        path="/open-apis/application/v6/applications/:app_id",
        scopes=('admin:app.info:readonly', 'application:application:self_manage',),
        doc_url="https://open.feishu.cn/document/server-docs/application-v6/application/get.md",
    ),
    "patch_application_v6_applications_by_app_id": ApiSpec(
        title='更新应用分组信息',
        method="PATCH",
        path="/open-apis/application/v6/applications/:app_id",
        scopes=('admin:app.category:update', 'application:application',),
        doc_url="https://open.feishu.cn/document/server-docs/application-v6/application/patch.md",
    ),
    "post_application_v6_applications_by_app_id_app_usage_department_overview": ApiSpec(
        title='获取多部门应用使用概览',
        method="POST",
        path="/open-apis/application/v6/applications/:app_id/app_usage/department_overview",
        scopes=('application:application.app_usage_stats.overview:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/application-v6/app-usage/department_overview.md",
    ),
    "post_application_v6_applications_by_app_id_app_usage_message_push_overview": ApiSpec(
        title='获取消息推送概览',
        method="POST",
        path="/open-apis/application/v6/applications/:app_id/app_usage/message_push_overview",
        scopes=('application:application.app_message_stats.overview:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/application-v6/app-usage/message_push_overview.md",
    ),
    "post_application_v6_applications_by_app_id_app_usage_overview": ApiSpec(
        title='获取应用使用概览',
        method="POST",
        path="/open-apis/application/v6/applications/:app_id/app_usage/overview",
        scopes=('application:application.app_usage_stats.overview:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/application-v6/app-usage/overview.md",
    ),
    "get_application_v6_applications_by_app_id_app_versions": ApiSpec(
        title='获取应用版本列表',
        method="GET",
        path="/open-apis/application/v6/applications/:app_id/app_versions",
        scopes=('application:application.app_version:readonly', 'application:application:self_manage',),
        doc_url="https://open.feishu.cn/document/server-docs/application-v6/application/list.md",
    ),
    "get_application_v6_applications_by_app_id_app_versions_by_version_id": ApiSpec(
        title='获取应用版本信息',
        method="GET",
        path="/open-apis/application/v6/applications/:app_id/app_versions/:version_id",
        scopes=('application:application.app_version:readonly', 'application:application:self_manage',),
        doc_url="https://open.feishu.cn/document/server-docs/application-v6/application/get-2.md",
    ),
    "patch_application_v6_applications_by_app_id_app_versions_by_version_id": ApiSpec(
        title='更新应用审核状态',
        method="PATCH",
        path="/open-apis/application/v6/applications/:app_id/app_versions/:version_id",
        scopes=('application:application.app_version',),
        doc_url="https://open.feishu.cn/document/server-docs/application-v6/application/patch-2.md",
    ),
    "get_application_v6_applications_by_app_id_app_versions_by_version_id_contacts_range_suggest": ApiSpec(
        title='获取应用版本中开发者申请的通讯录权限范围',
        method="GET",
        path="/open-apis/application/v6/applications/:app_id/app_versions/:version_id/contacts_range_suggest",
        scopes=('application:application.app_version:readonly', 'application:application:self_manage',),
        doc_url="https://open.feishu.cn/document/server-docs/application-v6/application/contacts_range_suggest.md",
    ),
    "get_application_v6_applications_by_app_id_collaborators": ApiSpec(
        title='获取应用协作者列表',
        method="GET",
        path="/open-apis/application/v6/applications/:app_id/collaborators",
        scopes=('admin:app.info:readonly', 'application:application:self_manage',),
        doc_url="https://open.feishu.cn/document/application-v6/application/get-3.md",
    ),
    "put_application_v6_applications_by_app_id_collaborators": ApiSpec(
        title='更新应用协作者',
        method="PUT",
        path="/open-apis/application/v6/applications/:app_id/collaborators",
        scopes=('application:application.collaborators:write',),
        doc_url="https://open.feishu.cn/document/application-v6/application/update.md",
    ),
    "patch_application_v6_applications_by_app_id_contacts_range": ApiSpec(
        title='更新应用通讯录权限范围配置',
        method="PATCH",
        path="/open-apis/application/v6/applications/:app_id/contacts_range",
        scopes=('application:application.contacts_range:write',),
        doc_url="https://open.feishu.cn/document/application-v6/admin/patch-4.md",
    ),
    "get_application_v6_applications_by_app_id_contacts_range_configuration": ApiSpec(
        title='获取应用通讯录权限范围配置',
        method="GET",
        path="/open-apis/application/v6/applications/:app_id/contacts_range_configuration",
        scopes=('admin:app.info:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/application-v6/admin/contacts_range_configuration.md",
    ),
    "get_application_v6_applications_by_app_id_feedbacks": ApiSpec(
        title='获取应用反馈列表',
        method="GET",
        path="/open-apis/application/v6/applications/:app_id/feedbacks",
        scopes=('application:application.feedback.feedback_info',),
        doc_url="https://open.feishu.cn/document/server-docs/application-v6/application-feedback/list.md",
    ),
    "patch_application_v6_applications_by_app_id_feedbacks_by_feedback_id": ApiSpec(
        title='更新应用反馈',
        method="PATCH",
        path="/open-apis/application/v6/applications/:app_id/feedbacks/:feedback_id",
        scopes=('application:application.feedback.feedback_info',),
        doc_url="https://open.feishu.cn/document/server-docs/application-v6/application-feedback/patch.md",
    ),
    "put_application_v6_applications_by_app_id_management": ApiSpec(
        title='启停用应用',
        method="PUT",
        path="/open-apis/application/v6/applications/:app_id/management",
        scopes=('admin:app.enable:write',),
        doc_url="https://open.feishu.cn/document/application-v6/admin/update.md",
    ),
    "put_application_v6_applications_by_app_id_owner": ApiSpec(
        title='转移应用所有者',
        method="PUT",
        path="/open-apis/application/v6/applications/:app_id/owner",
        scopes=('application:application.collaborators:write',),
        doc_url="https://open.feishu.cn/document/application-v6/application/update-2.md",
    ),
    "patch_application_v6_applications_by_app_id_visibility": ApiSpec(
        title='更新应用可用范围',
        method="PATCH",
        path="/open-apis/application/v6/applications/:app_id/visibility",
        scopes=('admin:app.visibility',),
        doc_url="https://open.feishu.cn/document/application-v6/admin/patch-5.md",
    ),
    "post_application_v6_applications_by_app_id_visibility_check_white_black_list": ApiSpec(
        title='查询用户或部门是否在应用的可用或禁用名单',
        method="POST",
        path="/open-apis/application/v6/applications/:app_id/visibility/check_white_black_list",
        scopes=('admin:app.info:readonly', 'application:application:self_manage',),
        doc_url="https://open.feishu.cn/document/server-docs/application-v6/admin/check_white_black_list.md",
    ),
    "get_application_v6_applications_underauditlist": ApiSpec(
        title='查看待审核的应用列表',
        method="GET",
        path="/open-apis/application/v6/applications/underauditlist",
        scopes=('admin:app.info:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/application-v6/application/underauditlist.md",
    ),
    "get_application_v6_scopes": ApiSpec(
        title='查询租户授权状态',
        method="GET",
        path="/open-apis/application/v6/scopes",
        scopes=(),
        doc_url="https://open.feishu.cn/document/application-v6/scope/list.md",
    ),
    "post_application_v6_scopes_apply": ApiSpec(
        title='向管理员申请授权',
        method="POST",
        path="/open-apis/application/v6/scopes/apply",
        scopes=(),
        doc_url="https://open.feishu.cn/document/application-v6/scope/apply.md",
    ),
    "get_pay_v1_order_get": ApiSpec(
        title='查询订单详情',
        method="GET",
        path="/open-apis/pay/v1/order/get",
        scopes=(),
        doc_url="https://open.feishu.cn/document/server-docs/application-v6/appstore-paid-info/query-order-information.md",
    ),
    "get_user_v4_app_admin_user_list": ApiSpec(
        title='查询应用管理员列表',
        method="GET",
        path="/open-apis/user/v4/app_admin_user/list",
        scopes=('admin:app.admin:readonly', 'admin:app.admin_id:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/application-v6/admin/query-app-administrator-list.md",
    ),
}


class AppInfoEndpoints(EndpointGroup):
    module = "应用信息"
    api_index = API_INDEX

    def get_application_v1_user_visible_apps(self, *, path_params=None, query=None, body=None):
        """获取用户可用的应用 · GET /open-apis/application/v1/user/visible_apps"""
        return self._call("get_application_v1_user_visible_apps", path_params=path_params, query=query, body=body)

    def get_application_v2_app_visibility(self, *, path_params=None, query=None, body=None):
        """获取应用在企业内的可用范围 · GET /open-apis/application/v2/app/visibility"""
        return self._call("get_application_v2_app_visibility", path_params=path_params, query=query, body=body)

    def get_application_v3_is_user_admin(self, *, path_params=None, query=None, body=None):
        """校验应用管理员 · GET /open-apis/application/v3/is_user_admin"""
        return self._call("get_application_v3_is_user_admin", path_params=path_params, query=query, body=body)

    def post_application_v6_app_badge_set(self, *, path_params=None, query=None, body=None):
        """更新应用红点 · POST /open-apis/application/v6/app_badge/set"""
        return self._call("post_application_v6_app_badge_set", path_params=path_params, query=query, body=body)

    def get_application_v6_applications(self, *, path_params=None, query=None, body=None):
        """获取企业安装的应用 · GET /open-apis/application/v6/applications"""
        return self._call("get_application_v6_applications", path_params=path_params, query=query, body=body)

    def get_application_v6_applications_by_app_id(self, *, path_params=None, query=None, body=None):
        """获取应用信息 · GET /open-apis/application/v6/applications/:app_id"""
        return self._call("get_application_v6_applications_by_app_id", path_params=path_params, query=query, body=body)

    def patch_application_v6_applications_by_app_id(self, *, path_params=None, query=None, body=None):
        """更新应用分组信息 · PATCH /open-apis/application/v6/applications/:app_id"""
        return self._call("patch_application_v6_applications_by_app_id", path_params=path_params, query=query, body=body)

    def post_application_v6_applications_by_app_id_app_usage_department_overview(self, *, path_params=None, query=None, body=None):
        """获取多部门应用使用概览 · POST /open-apis/application/v6/applications/:app_id/app_usage/department_overview"""
        return self._call("post_application_v6_applications_by_app_id_app_usage_department_overview", path_params=path_params, query=query, body=body)

    def post_application_v6_applications_by_app_id_app_usage_message_push_overview(self, *, path_params=None, query=None, body=None):
        """获取消息推送概览 · POST /open-apis/application/v6/applications/:app_id/app_usage/message_push_overview"""
        return self._call("post_application_v6_applications_by_app_id_app_usage_message_push_overview", path_params=path_params, query=query, body=body)

    def post_application_v6_applications_by_app_id_app_usage_overview(self, *, path_params=None, query=None, body=None):
        """获取应用使用概览 · POST /open-apis/application/v6/applications/:app_id/app_usage/overview"""
        return self._call("post_application_v6_applications_by_app_id_app_usage_overview", path_params=path_params, query=query, body=body)

    def get_application_v6_applications_by_app_id_app_versions(self, *, path_params=None, query=None, body=None):
        """获取应用版本列表 · GET /open-apis/application/v6/applications/:app_id/app_versions"""
        return self._call("get_application_v6_applications_by_app_id_app_versions", path_params=path_params, query=query, body=body)

    def get_application_v6_applications_by_app_id_app_versions_by_version_id(self, *, path_params=None, query=None, body=None):
        """获取应用版本信息 · GET /open-apis/application/v6/applications/:app_id/app_versions/:version_id"""
        return self._call("get_application_v6_applications_by_app_id_app_versions_by_version_id", path_params=path_params, query=query, body=body)

    def patch_application_v6_applications_by_app_id_app_versions_by_version_id(self, *, path_params=None, query=None, body=None):
        """更新应用审核状态 · PATCH /open-apis/application/v6/applications/:app_id/app_versions/:version_id"""
        return self._call("patch_application_v6_applications_by_app_id_app_versions_by_version_id", path_params=path_params, query=query, body=body)

    def get_application_v6_applications_by_app_id_app_versions_by_version_id_contacts_range_suggest(self, *, path_params=None, query=None, body=None):
        """获取应用版本中开发者申请的通讯录权限范围 · GET /open-apis/application/v6/applications/:app_id/app_versions/:version_id/contacts_range_suggest"""
        return self._call("get_application_v6_applications_by_app_id_app_versions_by_version_id_contacts_range_suggest", path_params=path_params, query=query, body=body)

    def get_application_v6_applications_by_app_id_collaborators(self, *, path_params=None, query=None, body=None):
        """获取应用协作者列表 · GET /open-apis/application/v6/applications/:app_id/collaborators"""
        return self._call("get_application_v6_applications_by_app_id_collaborators", path_params=path_params, query=query, body=body)

    def put_application_v6_applications_by_app_id_collaborators(self, *, path_params=None, query=None, body=None):
        """更新应用协作者 · PUT /open-apis/application/v6/applications/:app_id/collaborators"""
        return self._call("put_application_v6_applications_by_app_id_collaborators", path_params=path_params, query=query, body=body)

    def patch_application_v6_applications_by_app_id_contacts_range(self, *, path_params=None, query=None, body=None):
        """更新应用通讯录权限范围配置 · PATCH /open-apis/application/v6/applications/:app_id/contacts_range"""
        return self._call("patch_application_v6_applications_by_app_id_contacts_range", path_params=path_params, query=query, body=body)

    def get_application_v6_applications_by_app_id_contacts_range_configuration(self, *, path_params=None, query=None, body=None):
        """获取应用通讯录权限范围配置 · GET /open-apis/application/v6/applications/:app_id/contacts_range_configuration"""
        return self._call("get_application_v6_applications_by_app_id_contacts_range_configuration", path_params=path_params, query=query, body=body)

    def get_application_v6_applications_by_app_id_feedbacks(self, *, path_params=None, query=None, body=None):
        """获取应用反馈列表 · GET /open-apis/application/v6/applications/:app_id/feedbacks"""
        return self._call("get_application_v6_applications_by_app_id_feedbacks", path_params=path_params, query=query, body=body)

    def patch_application_v6_applications_by_app_id_feedbacks_by_feedback_id(self, *, path_params=None, query=None, body=None):
        """更新应用反馈 · PATCH /open-apis/application/v6/applications/:app_id/feedbacks/:feedback_id"""
        return self._call("patch_application_v6_applications_by_app_id_feedbacks_by_feedback_id", path_params=path_params, query=query, body=body)

    def put_application_v6_applications_by_app_id_management(self, *, path_params=None, query=None, body=None):
        """启停用应用 · PUT /open-apis/application/v6/applications/:app_id/management"""
        return self._call("put_application_v6_applications_by_app_id_management", path_params=path_params, query=query, body=body)

    def put_application_v6_applications_by_app_id_owner(self, *, path_params=None, query=None, body=None):
        """转移应用所有者 · PUT /open-apis/application/v6/applications/:app_id/owner"""
        return self._call("put_application_v6_applications_by_app_id_owner", path_params=path_params, query=query, body=body)

    def patch_application_v6_applications_by_app_id_visibility(self, *, path_params=None, query=None, body=None):
        """更新应用可用范围 · PATCH /open-apis/application/v6/applications/:app_id/visibility"""
        return self._call("patch_application_v6_applications_by_app_id_visibility", path_params=path_params, query=query, body=body)

    def post_application_v6_applications_by_app_id_visibility_check_white_black_list(self, *, path_params=None, query=None, body=None):
        """查询用户或部门是否在应用的可用或禁用名单 · POST /open-apis/application/v6/applications/:app_id/visibility/check_white_black_list"""
        return self._call("post_application_v6_applications_by_app_id_visibility_check_white_black_list", path_params=path_params, query=query, body=body)

    def get_application_v6_applications_underauditlist(self, *, path_params=None, query=None, body=None):
        """查看待审核的应用列表 · GET /open-apis/application/v6/applications/underauditlist"""
        return self._call("get_application_v6_applications_underauditlist", path_params=path_params, query=query, body=body)

    def get_application_v6_scopes(self, *, path_params=None, query=None, body=None):
        """查询租户授权状态 · GET /open-apis/application/v6/scopes"""
        return self._call("get_application_v6_scopes", path_params=path_params, query=query, body=body)

    def post_application_v6_scopes_apply(self, *, path_params=None, query=None, body=None):
        """向管理员申请授权 · POST /open-apis/application/v6/scopes/apply"""
        return self._call("post_application_v6_scopes_apply", path_params=path_params, query=query, body=body)

    def get_pay_v1_order_get(self, *, path_params=None, query=None, body=None):
        """查询订单详情 · GET /open-apis/pay/v1/order/get"""
        return self._call("get_pay_v1_order_get", path_params=path_params, query=query, body=body)

    def get_user_v4_app_admin_user_list(self, *, path_params=None, query=None, body=None):
        """查询应用管理员列表 · GET /open-apis/user/v4/app_admin_user/list"""
        return self._call("get_user_v4_app_admin_user_list", path_params=path_params, query=query, body=body)
