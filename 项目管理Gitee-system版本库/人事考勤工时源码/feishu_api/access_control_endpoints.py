"""飞书 · 智能门禁 API 端点（自动生成，勿手工修改）。

来源：https://open.feishu.cn/document/server-docs/api-call-guide/server-api-list
"""

from __future__ import annotations

from ._base import ApiSpec, EndpointGroup


API_INDEX: dict[str, ApiSpec] = {
    "get_acs_v1_access_records": ApiSpec(
        title='获取门禁记录列表',
        method="GET",
        path="/open-apis/acs/v1/access_records",
        scopes=('acs:access_record:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/acs-v1/access_record/list.md",
    ),
    "get_acs_v1_access_records_by_access_record_id_access_photo": ApiSpec(
        title='下载开门时的人脸识别图片',
        method="GET",
        path="/open-apis/acs/v1/access_records/:access_record_id/access_photo",
        scopes=('acs:users',),
        doc_url="https://open.feishu.cn/document/server-docs/acs-v1/access_record/get.md",
    ),
    "get_acs_v1_devices": ApiSpec(
        title='获取门禁设备列表',
        method="GET",
        path="/open-apis/acs/v1/devices",
        scopes=('acs:devices:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/acs-v1/device/list.md",
    ),
    "delete_acs_v1_rule_external": ApiSpec(
        title='删除权限组',
        method="DELETE",
        path="/open-apis/acs/v1/rule_external",
        scopes=('acs:device:write', 'acs:users',),
        doc_url="https://open.feishu.cn/document/acs-v1/rule_external/delete.md",
    ),
    "get_acs_v1_rule_external": ApiSpec(
        title='获取权限组信息',
        method="GET",
        path="/open-apis/acs/v1/rule_external",
        scopes=('acs:devices:readonly', 'acs:users',),
        doc_url="https://open.feishu.cn/document/acs-v1/rule_external/get.md",
    ),
    "post_acs_v1_rule_external": ApiSpec(
        title='创建或更新权限组',
        method="POST",
        path="/open-apis/acs/v1/rule_external",
        scopes=('acs:device:write', 'acs:users',),
        doc_url="https://open.feishu.cn/document/acs-v1/rule_external/create.md",
    ),
    "post_acs_v1_rule_external_device_bind": ApiSpec(
        title='设备绑定权限组',
        method="POST",
        path="/open-apis/acs/v1/rule_external/device_bind",
        scopes=('acs:device:write', 'acs:users',),
        doc_url="https://open.feishu.cn/document/acs-v1/rule_external/device_bind.md",
    ),
    "get_acs_v1_users": ApiSpec(
        title='获取用户列表',
        method="GET",
        path="/open-apis/acs/v1/users",
        scopes=('acs:users',),
        doc_url="https://open.feishu.cn/document/server-docs/acs-v1/user/list.md",
    ),
    "get_acs_v1_users_by_user_id": ApiSpec(
        title='获取单个用户信息',
        method="GET",
        path="/open-apis/acs/v1/users/:user_id",
        scopes=('acs:users',),
        doc_url="https://open.feishu.cn/document/server-docs/acs-v1/user/get.md",
    ),
    "patch_acs_v1_users_by_user_id": ApiSpec(
        title='修改用户部分信息',
        method="PATCH",
        path="/open-apis/acs/v1/users/:user_id",
        scopes=('acs:users',),
        doc_url="https://open.feishu.cn/document/server-docs/acs-v1/user/patch.md",
    ),
    "get_acs_v1_users_by_user_id_face": ApiSpec(
        title='下载人脸图片',
        method="GET",
        path="/open-apis/acs/v1/users/:user_id/face",
        scopes=('acs:users',),
        doc_url="https://open.feishu.cn/document/server-docs/acs-v1/user/get-2.md",
    ),
    "put_acs_v1_users_by_user_id_face": ApiSpec(
        title='上传人脸图片',
        method="PUT",
        path="/open-apis/acs/v1/users/:user_id/face",
        scopes=('acs:users',),
        doc_url="https://open.feishu.cn/document/server-docs/acs-v1/user/update.md",
    ),
    "post_acs_v1_visitors": ApiSpec(
        title='添加访客',
        method="POST",
        path="/open-apis/acs/v1/visitors",
        scopes=('acs:users',),
        doc_url="https://open.feishu.cn/document/acs-v1/visitor/create.md",
    ),
    "delete_acs_v1_visitors_by_visitor_id": ApiSpec(
        title='删除访客',
        method="DELETE",
        path="/open-apis/acs/v1/visitors/:visitor_id",
        scopes=('acs:users',),
        doc_url="https://open.feishu.cn/document/acs-v1/visitor/delete.md",
    ),
}


class AccessControlEndpoints(EndpointGroup):
    module = "智能门禁"
    api_index = API_INDEX

    def get_acs_v1_access_records(self, *, path_params=None, query=None, body=None):
        """获取门禁记录列表 · GET /open-apis/acs/v1/access_records"""
        return self._call("get_acs_v1_access_records", path_params=path_params, query=query, body=body)

    def get_acs_v1_access_records_by_access_record_id_access_photo(self, *, path_params=None, query=None, body=None):
        """下载开门时的人脸识别图片 · GET /open-apis/acs/v1/access_records/:access_record_id/access_photo"""
        return self._call("get_acs_v1_access_records_by_access_record_id_access_photo", path_params=path_params, query=query, body=body)

    def get_acs_v1_devices(self, *, path_params=None, query=None, body=None):
        """获取门禁设备列表 · GET /open-apis/acs/v1/devices"""
        return self._call("get_acs_v1_devices", path_params=path_params, query=query, body=body)

    def delete_acs_v1_rule_external(self, *, path_params=None, query=None, body=None):
        """删除权限组 · DELETE /open-apis/acs/v1/rule_external"""
        return self._call("delete_acs_v1_rule_external", path_params=path_params, query=query, body=body)

    def get_acs_v1_rule_external(self, *, path_params=None, query=None, body=None):
        """获取权限组信息 · GET /open-apis/acs/v1/rule_external"""
        return self._call("get_acs_v1_rule_external", path_params=path_params, query=query, body=body)

    def post_acs_v1_rule_external(self, *, path_params=None, query=None, body=None):
        """创建或更新权限组 · POST /open-apis/acs/v1/rule_external"""
        return self._call("post_acs_v1_rule_external", path_params=path_params, query=query, body=body)

    def post_acs_v1_rule_external_device_bind(self, *, path_params=None, query=None, body=None):
        """设备绑定权限组 · POST /open-apis/acs/v1/rule_external/device_bind"""
        return self._call("post_acs_v1_rule_external_device_bind", path_params=path_params, query=query, body=body)

    def get_acs_v1_users(self, *, path_params=None, query=None, body=None):
        """获取用户列表 · GET /open-apis/acs/v1/users"""
        return self._call("get_acs_v1_users", path_params=path_params, query=query, body=body)

    def get_acs_v1_users_by_user_id(self, *, path_params=None, query=None, body=None):
        """获取单个用户信息 · GET /open-apis/acs/v1/users/:user_id"""
        return self._call("get_acs_v1_users_by_user_id", path_params=path_params, query=query, body=body)

    def patch_acs_v1_users_by_user_id(self, *, path_params=None, query=None, body=None):
        """修改用户部分信息 · PATCH /open-apis/acs/v1/users/:user_id"""
        return self._call("patch_acs_v1_users_by_user_id", path_params=path_params, query=query, body=body)

    def get_acs_v1_users_by_user_id_face(self, *, path_params=None, query=None, body=None):
        """下载人脸图片 · GET /open-apis/acs/v1/users/:user_id/face"""
        return self._call("get_acs_v1_users_by_user_id_face", path_params=path_params, query=query, body=body)

    def put_acs_v1_users_by_user_id_face(self, *, path_params=None, query=None, body=None):
        """上传人脸图片 · PUT /open-apis/acs/v1/users/:user_id/face"""
        return self._call("put_acs_v1_users_by_user_id_face", path_params=path_params, query=query, body=body)

    def post_acs_v1_visitors(self, *, path_params=None, query=None, body=None):
        """添加访客 · POST /open-apis/acs/v1/visitors"""
        return self._call("post_acs_v1_visitors", path_params=path_params, query=query, body=body)

    def delete_acs_v1_visitors_by_visitor_id(self, *, path_params=None, query=None, body=None):
        """删除访客 · DELETE /open-apis/acs/v1/visitors/:visitor_id"""
        return self._call("delete_acs_v1_visitors_by_visitor_id", path_params=path_params, query=query, body=body)
