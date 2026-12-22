"""飞书 · 管理后台 API 端点（自动生成，勿手工修改）。

来源：https://open.feishu.cn/document/server-docs/api-call-guide/server-api-list
"""

from __future__ import annotations

from ._base import ApiSpec, EndpointGroup


API_INDEX: dict[str, ApiSpec] = {
    "get_admin_v1_admin_dept_stats": ApiSpec(
        title='获取部门维度的用户活跃和功能使用数据',
        method="GET",
        path="/open-apis/admin/v1/admin_dept_stats",
        scopes=('admin:admin_dept_stat:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/admin-v1/data-report-management/list.md",
    ),
    "get_admin_v1_admin_user_stats": ApiSpec(
        title='获取用户维度的用户活跃和功能使用数据',
        method="GET",
        path="/open-apis/admin/v1/admin_user_stats",
        scopes=('admin:admin_user_stat:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/admin-v1/data-report-management/list-2.md",
    ),
    "post_admin_v1_badge_images": ApiSpec(
        title='上传勋章图片',
        method="POST",
        path="/open-apis/admin/v1/badge_images",
        scopes=('admin:badge',),
        doc_url="https://open.feishu.cn/document/server-docs/admin-v1/badge/badge/create.md",
    ),
    "get_admin_v1_badges": ApiSpec(
        title='获取勋章列表',
        method="GET",
        path="/open-apis/admin/v1/badges",
        scopes=('admin:badge',),
        doc_url="https://open.feishu.cn/document/server-docs/admin-v1/badge/badge/list.md",
    ),
    "post_admin_v1_badges": ApiSpec(
        title='创建勋章',
        method="POST",
        path="/open-apis/admin/v1/badges",
        scopes=('admin:badge',),
        doc_url="https://open.feishu.cn/document/server-docs/admin-v1/badge/badge/create-2.md",
    ),
    "get_admin_v1_badges_by_badge_id": ApiSpec(
        title='获取勋章详情',
        method="GET",
        path="/open-apis/admin/v1/badges/:badge_id",
        scopes=('admin:badge',),
        doc_url="https://open.feishu.cn/document/server-docs/admin-v1/badge/badge/get.md",
    ),
    "put_admin_v1_badges_by_badge_id": ApiSpec(
        title='修改勋章信息',
        method="PUT",
        path="/open-apis/admin/v1/badges/:badge_id",
        scopes=('admin:badge',),
        doc_url="https://open.feishu.cn/document/server-docs/admin-v1/badge/badge/update.md",
    ),
    "get_admin_v1_badges_by_badge_id_grants": ApiSpec(
        title='获取授予名单列表',
        method="GET",
        path="/open-apis/admin/v1/badges/:badge_id/grants",
        scopes=('admin:badge.grant',),
        doc_url="https://open.feishu.cn/document/server-docs/admin-v1/badge/badge-grant/list.md",
    ),
    "post_admin_v1_badges_by_badge_id_grants": ApiSpec(
        title='创建授予名单',
        method="POST",
        path="/open-apis/admin/v1/badges/:badge_id/grants",
        scopes=('admin:badge.grant',),
        doc_url="https://open.feishu.cn/document/server-docs/admin-v1/badge/badge-grant/create.md",
    ),
    "delete_admin_v1_badges_by_badge_id_grants_by_grant_id": ApiSpec(
        title='删除授予名单',
        method="DELETE",
        path="/open-apis/admin/v1/badges/:badge_id/grants/:grant_id",
        scopes=('admin:badge.grant',),
        doc_url="https://open.feishu.cn/document/server-docs/admin-v1/badge/badge-grant/delete.md",
    ),
    "get_admin_v1_badges_by_badge_id_grants_by_grant_id": ApiSpec(
        title='获取授予名单详情',
        method="GET",
        path="/open-apis/admin/v1/badges/:badge_id/grants/:grant_id",
        scopes=('admin:badge.grant',),
        doc_url="https://open.feishu.cn/document/server-docs/admin-v1/badge/badge-grant/get.md",
    ),
    "put_admin_v1_badges_by_badge_id_grants_by_grant_id": ApiSpec(
        title='修改授予名单',
        method="PUT",
        path="/open-apis/admin/v1/badges/:badge_id/grants/:grant_id",
        scopes=('admin:badge.grant',),
        doc_url="https://open.feishu.cn/document/server-docs/admin-v1/badge/badge-grant/update.md",
    ),
    "post_admin_v1_password_reset": ApiSpec(
        title='重置用户的企业邮箱密码',
        method="POST",
        path="/open-apis/admin/v1/password/reset",
        scopes=('admin:ent_email_password',),
        doc_url="https://open.feishu.cn/document/server-docs/admin-v1/password/reset.md",
    ),
}


class AdminEndpoints(EndpointGroup):
    module = "管理后台"
    api_index = API_INDEX

    def get_admin_v1_admin_dept_stats(self, *, path_params=None, query=None, body=None):
        """获取部门维度的用户活跃和功能使用数据 · GET /open-apis/admin/v1/admin_dept_stats"""
        return self._call("get_admin_v1_admin_dept_stats", path_params=path_params, query=query, body=body)

    def get_admin_v1_admin_user_stats(self, *, path_params=None, query=None, body=None):
        """获取用户维度的用户活跃和功能使用数据 · GET /open-apis/admin/v1/admin_user_stats"""
        return self._call("get_admin_v1_admin_user_stats", path_params=path_params, query=query, body=body)

    def post_admin_v1_badge_images(self, *, path_params=None, query=None, body=None):
        """上传勋章图片 · POST /open-apis/admin/v1/badge_images"""
        return self._call("post_admin_v1_badge_images", path_params=path_params, query=query, body=body)

    def get_admin_v1_badges(self, *, path_params=None, query=None, body=None):
        """获取勋章列表 · GET /open-apis/admin/v1/badges"""
        return self._call("get_admin_v1_badges", path_params=path_params, query=query, body=body)

    def post_admin_v1_badges(self, *, path_params=None, query=None, body=None):
        """创建勋章 · POST /open-apis/admin/v1/badges"""
        return self._call("post_admin_v1_badges", path_params=path_params, query=query, body=body)

    def get_admin_v1_badges_by_badge_id(self, *, path_params=None, query=None, body=None):
        """获取勋章详情 · GET /open-apis/admin/v1/badges/:badge_id"""
        return self._call("get_admin_v1_badges_by_badge_id", path_params=path_params, query=query, body=body)

    def put_admin_v1_badges_by_badge_id(self, *, path_params=None, query=None, body=None):
        """修改勋章信息 · PUT /open-apis/admin/v1/badges/:badge_id"""
        return self._call("put_admin_v1_badges_by_badge_id", path_params=path_params, query=query, body=body)

    def get_admin_v1_badges_by_badge_id_grants(self, *, path_params=None, query=None, body=None):
        """获取授予名单列表 · GET /open-apis/admin/v1/badges/:badge_id/grants"""
        return self._call("get_admin_v1_badges_by_badge_id_grants", path_params=path_params, query=query, body=body)

    def post_admin_v1_badges_by_badge_id_grants(self, *, path_params=None, query=None, body=None):
        """创建授予名单 · POST /open-apis/admin/v1/badges/:badge_id/grants"""
        return self._call("post_admin_v1_badges_by_badge_id_grants", path_params=path_params, query=query, body=body)

    def delete_admin_v1_badges_by_badge_id_grants_by_grant_id(self, *, path_params=None, query=None, body=None):
        """删除授予名单 · DELETE /open-apis/admin/v1/badges/:badge_id/grants/:grant_id"""
        return self._call("delete_admin_v1_badges_by_badge_id_grants_by_grant_id", path_params=path_params, query=query, body=body)

    def get_admin_v1_badges_by_badge_id_grants_by_grant_id(self, *, path_params=None, query=None, body=None):
        """获取授予名单详情 · GET /open-apis/admin/v1/badges/:badge_id/grants/:grant_id"""
        return self._call("get_admin_v1_badges_by_badge_id_grants_by_grant_id", path_params=path_params, query=query, body=body)

    def put_admin_v1_badges_by_badge_id_grants_by_grant_id(self, *, path_params=None, query=None, body=None):
        """修改授予名单 · PUT /open-apis/admin/v1/badges/:badge_id/grants/:grant_id"""
        return self._call("put_admin_v1_badges_by_badge_id_grants_by_grant_id", path_params=path_params, query=query, body=body)

    def post_admin_v1_password_reset(self, *, path_params=None, query=None, body=None):
        """重置用户的企业邮箱密码 · POST /open-apis/admin/v1/password/reset"""
        return self._call("post_admin_v1_password_reset", path_params=path_params, query=query, body=body)
