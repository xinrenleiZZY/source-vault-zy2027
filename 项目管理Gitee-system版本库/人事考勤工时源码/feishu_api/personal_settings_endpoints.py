"""飞书 · 个人设置 API 端点（自动生成，勿手工修改）。

来源：https://open.feishu.cn/document/server-docs/api-call-guide/server-api-list
"""

from __future__ import annotations

from ._base import ApiSpec, EndpointGroup


API_INDEX: dict[str, ApiSpec] = {
    "get_personal_settings_v1_system_statuses": ApiSpec(
        title='获取系统状态',
        method="GET",
        path="/open-apis/personal_settings/v1/system_statuses",
        scopes=('personal_settings:status:system_status_update',),
        doc_url="https://open.feishu.cn/document/server-docs/personal_settings-v1/system_status/list.md",
    ),
    "post_personal_settings_v1_system_statuses": ApiSpec(
        title='创建系统状态',
        method="POST",
        path="/open-apis/personal_settings/v1/system_statuses",
        scopes=('personal_settings:status:system_status_update',),
        doc_url="https://open.feishu.cn/document/server-docs/personal_settings-v1/system_status/create.md",
    ),
    "delete_personal_settings_v1_system_statuses_by_system_status_id": ApiSpec(
        title='删除系统状态',
        method="DELETE",
        path="/open-apis/personal_settings/v1/system_statuses/:system_status_id",
        scopes=('personal_settings:status:system_status_update',),
        doc_url="https://open.feishu.cn/document/server-docs/personal_settings-v1/system_status/delete.md",
    ),
    "patch_personal_settings_v1_system_statuses_by_system_status_id": ApiSpec(
        title='修改系统状态',
        method="PATCH",
        path="/open-apis/personal_settings/v1/system_statuses/:system_status_id",
        scopes=('personal_settings:status:system_status_update',),
        doc_url="https://open.feishu.cn/document/server-docs/personal_settings-v1/system_status/patch.md",
    ),
    "post_personal_settings_v1_system_statuses_by_system_status_id_batch_close": ApiSpec(
        title='批量关闭系统状态',
        method="POST",
        path="/open-apis/personal_settings/v1/system_statuses/:system_status_id/batch_close",
        scopes=('personal_settings:status:system_status_operate',),
        doc_url="https://open.feishu.cn/document/server-docs/personal_settings-v1/system_status/batch_close.md",
    ),
    "post_personal_settings_v1_system_statuses_by_system_status_id_batch_open": ApiSpec(
        title='批量开启系统状态',
        method="POST",
        path="/open-apis/personal_settings/v1/system_statuses/:system_status_id/batch_open",
        scopes=('personal_settings:status:system_status_operate',),
        doc_url="https://open.feishu.cn/document/server-docs/personal_settings-v1/system_status/batch_open.md",
    ),
}


class PersonalSettingsEndpoints(EndpointGroup):
    module = "个人设置"
    api_index = API_INDEX

    def get_personal_settings_v1_system_statuses(self, *, path_params=None, query=None, body=None):
        """获取系统状态 · GET /open-apis/personal_settings/v1/system_statuses"""
        return self._call("get_personal_settings_v1_system_statuses", path_params=path_params, query=query, body=body)

    def post_personal_settings_v1_system_statuses(self, *, path_params=None, query=None, body=None):
        """创建系统状态 · POST /open-apis/personal_settings/v1/system_statuses"""
        return self._call("post_personal_settings_v1_system_statuses", path_params=path_params, query=query, body=body)

    def delete_personal_settings_v1_system_statuses_by_system_status_id(self, *, path_params=None, query=None, body=None):
        """删除系统状态 · DELETE /open-apis/personal_settings/v1/system_statuses/:system_status_id"""
        return self._call("delete_personal_settings_v1_system_statuses_by_system_status_id", path_params=path_params, query=query, body=body)

    def patch_personal_settings_v1_system_statuses_by_system_status_id(self, *, path_params=None, query=None, body=None):
        """修改系统状态 · PATCH /open-apis/personal_settings/v1/system_statuses/:system_status_id"""
        return self._call("patch_personal_settings_v1_system_statuses_by_system_status_id", path_params=path_params, query=query, body=body)

    def post_personal_settings_v1_system_statuses_by_system_status_id_batch_close(self, *, path_params=None, query=None, body=None):
        """批量关闭系统状态 · POST /open-apis/personal_settings/v1/system_statuses/:system_status_id/batch_close"""
        return self._call("post_personal_settings_v1_system_statuses_by_system_status_id_batch_close", path_params=path_params, query=query, body=body)

    def post_personal_settings_v1_system_statuses_by_system_status_id_batch_open(self, *, path_params=None, query=None, body=None):
        """批量开启系统状态 · POST /open-apis/personal_settings/v1/system_statuses/:system_status_id/batch_open"""
        return self._call("post_personal_settings_v1_system_statuses_by_system_status_id_batch_open", path_params=path_params, query=query, body=body)
