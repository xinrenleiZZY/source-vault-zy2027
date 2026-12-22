"""飞书 · 飞书 aPaaS API 端点（自动生成，勿手工修改）。

来源：https://open.feishu.cn/document/server-docs/api-call-guide/server-api-list
"""

from __future__ import annotations

from ._base import ApiSpec, EndpointGroup


API_INDEX: dict[str, ApiSpec] = {
    "get_apaas_v1_applications_by_namespace_audit_log": ApiSpec(
        title='查询审计日志详情',
        method="GET",
        path="/open-apis/apaas/v1/applications/:namespace/audit_log",
        scopes=('app_engine:security.audit_log:read',),
        doc_url="https://open.feishu.cn/document/apaas-v1/application-audit_log/get.md",
    ),
    "get_apaas_v1_applications_by_namespace_audit_log_audit_log_list": ApiSpec(
        title='查询审计日志列表',
        method="GET",
        path="/open-apis/apaas/v1/applications/:namespace/audit_log/audit_log_list",
        scopes=('app_engine:security.audit_log:read',),
        doc_url="https://open.feishu.cn/document/apaas-v1/application-audit_log/audit_log_list.md",
    ),
    "get_apaas_v1_applications_by_namespace_audit_log_data_change_log_detail": ApiSpec(
        title='查询数据变更日志详情',
        method="GET",
        path="/open-apis/apaas/v1/applications/:namespace/audit_log/data_change_log_detail",
        scopes=('app_engine:security.audit_log:read',),
        doc_url="https://open.feishu.cn/document/apaas-v1/application-audit_log/data_change_log_detail.md",
    ),
    "get_apaas_v1_applications_by_namespace_audit_log_data_change_logs_list": ApiSpec(
        title='查询数据变更日志列表',
        method="GET",
        path="/open-apis/apaas/v1/applications/:namespace/audit_log/data_change_logs_list",
        scopes=('app_engine:security.audit_log:read',),
        doc_url="https://open.feishu.cn/document/apaas-v1/application-audit_log/data_change_logs_list.md",
    ),
    "get_apaas_v1_applications_by_namespace_environment_variables_by_environment_variable_api_name": ApiSpec(
        title='查询环境变量详情',
        method="GET",
        path="/open-apis/apaas/v1/applications/:namespace/environment_variables/:environment_variable_api_name",
        scopes=('app_engine:application.environment_variable:read',),
        doc_url="https://open.feishu.cn/document/apaas-v1/application-environment_variable/get.md",
    ),
    "post_apaas_v1_applications_by_namespace_environment_variables_query": ApiSpec(
        title='查询环境变量列表',
        method="POST",
        path="/open-apis/apaas/v1/applications/:namespace/environment_variables/query",
        scopes=('app_engine:application.environment_variable:read',),
        doc_url="https://open.feishu.cn/document/apaas-v1/application-environment_variable/query.md",
    ),
    "post_apaas_v1_applications_by_namespace_flows_by_flow_id_execute": ApiSpec(
        title='发起流程',
        method="POST",
        path="/open-apis/apaas/v1/applications/:namespace/flows/:flow_id/execute",
        scopes=('app_engine:flow:write',),
        doc_url="https://open.feishu.cn/document/apaas-v1/flow/application-flow/execute.md",
    ),
    "post_apaas_v1_applications_by_namespace_functions_by_function_api_name_invoke": ApiSpec(
        title='执行函数',
        method="POST",
        path="/open-apis/apaas/v1/applications/:namespace/functions/:function_api_name/invoke",
        scopes=('app_engine:application.function:write',),
        doc_url="https://open.feishu.cn/document/apaas-v1/application-function/invoke.md",
    ),
    "post_apaas_v1_applications_by_namespace_objects_by_object_api_name_records": ApiSpec(
        title='新建记录',
        method="POST",
        path="/open-apis/apaas/v1/applications/:namespace/objects/:object_api_name/records",
        scopes=('app_engine:object.record:write',),
        doc_url="https://open.feishu.cn/document/apaas-v1/application-object-record/create.md",
    ),
    "delete_apaas_v1_applications_by_namespace_objects_by_object_api_name_records_by_id": ApiSpec(
        title='删除记录',
        method="DELETE",
        path="/open-apis/apaas/v1/applications/:namespace/objects/:object_api_name/records/:id",
        scopes=('app_engine:object.record:write',),
        doc_url="https://open.feishu.cn/document/apaas-v1/application-object-record/delete.md",
    ),
    "patch_apaas_v1_applications_by_namespace_objects_by_object_api_name_records_by_id": ApiSpec(
        title='编辑记录',
        method="PATCH",
        path="/open-apis/apaas/v1/applications/:namespace/objects/:object_api_name/records/:id",
        scopes=('app_engine:object.record:write',),
        doc_url="https://open.feishu.cn/document/apaas-v1/application-object-record/patch.md",
    ),
    "post_apaas_v1_applications_by_namespace_objects_by_object_api_name_records_by_id_query": ApiSpec(
        title='获取记录详情',
        method="POST",
        path="/open-apis/apaas/v1/applications/:namespace/objects/:object_api_name/records/:id/query",
        scopes=('app_engine:object.record:read',),
        doc_url="https://open.feishu.cn/document/apaas-v1/application-object-record/query.md",
    ),
    "post_apaas_v1_applications_by_namespace_objects_by_object_api_name_records_batch_create": ApiSpec(
        title='批量新建记录',
        method="POST",
        path="/open-apis/apaas/v1/applications/:namespace/objects/:object_api_name/records/batch_create",
        scopes=('app_engine:object.record:write',),
        doc_url="https://open.feishu.cn/document/apaas-v1/application-object-record/batch_create.md",
    ),
    "delete_apaas_v1_applications_by_namespace_objects_by_object_api_name_records_batch_delete": ApiSpec(
        title='批量删除记录',
        method="DELETE",
        path="/open-apis/apaas/v1/applications/:namespace/objects/:object_api_name/records/batch_delete",
        scopes=('app_engine:object.record:write',),
        doc_url="https://open.feishu.cn/document/apaas-v1/application-object-record/batch_delete.md",
    ),
    "post_apaas_v1_applications_by_namespace_objects_by_object_api_name_records_batch_query": ApiSpec(
        title='查询记录列表',
        method="POST",
        path="/open-apis/apaas/v1/applications/:namespace/objects/:object_api_name/records/batch_query",
        scopes=('app_engine:object.record:read',),
        doc_url="https://open.feishu.cn/document/apaas-v1/application-object-record/batch_query.md",
    ),
    "patch_apaas_v1_applications_by_namespace_objects_by_object_api_name_records_batch_update": ApiSpec(
        title='批量编辑记录',
        method="PATCH",
        path="/open-apis/apaas/v1/applications/:namespace/objects/:object_api_name/records/batch_update",
        scopes=('app_engine:object.record:write',),
        doc_url="https://open.feishu.cn/document/apaas-v1/application-object-record/batch_update.md",
    ),
    "post_apaas_v1_applications_by_namespace_objects_oql_query": ApiSpec(
        title='执行 OQL',
        method="POST",
        path="/open-apis/apaas/v1/applications/:namespace/objects/oql_query",
        scopes=('app_engine:object.record:read', 'app_engine:object.record:write',),
        doc_url="https://open.feishu.cn/document/apaas-v1/application-object-record/oql_query.md",
    ),
    "post_apaas_v1_applications_by_namespace_objects_search": ApiSpec(
        title='搜索记录',
        method="POST",
        path="/open-apis/apaas/v1/applications/:namespace/objects/search",
        scopes=('app_engine:object.record:read',),
        doc_url="https://open.feishu.cn/document/apaas-v1/application-object-record/search.md",
    ),
    "post_apaas_v1_applications_by_namespace_record_permissions_by_record_permission_api_name_member_batch_create_authorization": ApiSpec(
        title='批量创建记录权限用户授权',
        method="POST",
        path="/open-apis/apaas/v1/applications/:namespace/record_permissions/:record_permission_api_name/member/batch_create_authorization",
        scopes=('app_engine:record_permission.member:write',),
        doc_url="https://open.feishu.cn/document/apaas-v1/permission/application-record_permission-member/batch_create_authorization.md",
    ),
    "post_apaas_v1_applications_by_namespace_record_permissions_by_record_permission_api_name_member_batch_remove_authorization": ApiSpec(
        title='批量删除记录权限用户授权',
        method="POST",
        path="/open-apis/apaas/v1/applications/:namespace/record_permissions/:record_permission_api_name/member/batch_remove_authorization",
        scopes=('app_engine:record_permission.member:write',),
        doc_url="https://open.feishu.cn/document/apaas-v1/permission/application-record_permission-member/batch_remove_authorization.md",
    ),
    "get_apaas_v1_applications_by_namespace_roles_by_role_api_name_member": ApiSpec(
        title='查询角色成员信息',
        method="GET",
        path="/open-apis/apaas/v1/applications/:namespace/roles/:role_api_name/member",
        scopes=('app_engine:role:read',),
        doc_url="https://open.feishu.cn/document/apaas-v1/permission/application-role-member/get.md",
    ),
    "post_apaas_v1_applications_by_namespace_roles_by_role_api_name_member_batch_create_authorization": ApiSpec(
        title='批量创建角色成员授权',
        method="POST",
        path="/open-apis/apaas/v1/applications/:namespace/roles/:role_api_name/member/batch_create_authorization",
        scopes=('app_engine:role.member:write',),
        doc_url="https://open.feishu.cn/document/apaas-v1/permission/application-role-member/batch_create_authorization.md",
    ),
    "post_apaas_v1_applications_by_namespace_roles_by_role_api_name_member_batch_remove_authorization": ApiSpec(
        title='批量删除角色成员授权',
        method="POST",
        path="/open-apis/apaas/v1/applications/:namespace/roles/:role_api_name/member/batch_remove_authorization",
        scopes=('app_engine:role.member:write',),
        doc_url="https://open.feishu.cn/document/apaas-v1/permission/application-role-member/batch_remove_authorization.md",
    ),
    "post_apaas_v1_approval_instances_by_approval_instance_id_cancel": ApiSpec(
        title='撤销人工任务',
        method="POST",
        path="/open-apis/apaas/v1/approval_instances/:approval_instance_id/cancel",
        scopes=(),
        doc_url="https://open.feishu.cn/document/apaas-v1/flow/user-task/cancel.md",
    ),
    "post_apaas_v1_approval_tasks_by_approval_task_id_add_assignee": ApiSpec(
        title='人工任务加签',
        method="POST",
        path="/open-apis/apaas/v1/approval_tasks/:approval_task_id/add_assignee",
        scopes=(),
        doc_url="https://open.feishu.cn/document/apaas-v1/flow/user-task/add_assignee.md",
    ),
    "post_apaas_v1_approval_tasks_by_approval_task_id_agree": ApiSpec(
        title='同意人工任务',
        method="POST",
        path="/open-apis/apaas/v1/approval_tasks/:approval_task_id/agree",
        scopes=(),
        doc_url="https://open.feishu.cn/document/apaas-v1/flow/user-task/agree.md",
    ),
    "post_apaas_v1_approval_tasks_by_approval_task_id_reject": ApiSpec(
        title='拒绝人工任务',
        method="POST",
        path="/open-apis/apaas/v1/approval_tasks/:approval_task_id/reject",
        scopes=(),
        doc_url="https://open.feishu.cn/document/apaas-v1/flow/user-task/reject.md",
    ),
    "post_apaas_v1_approval_tasks_by_approval_task_id_transfer": ApiSpec(
        title='转交人工任务',
        method="POST",
        path="/open-apis/apaas/v1/approval_tasks/:approval_task_id/transfer",
        scopes=(),
        doc_url="https://open.feishu.cn/document/apaas-v1/flow/user-task/transfer.md",
    ),
    "get_apaas_v1_apps": ApiSpec(
        title='查看应用基本信息',
        method="GET",
        path="/open-apis/apaas/v1/apps",
        scopes=('app_engine:apps:read',),
        doc_url="https://open.feishu.cn/document/apaas-v1/app/list.md",
    ),
    "get_apaas_v1_seat_activities": ApiSpec(
        title='查询席位活跃详情',
        method="GET",
        path="/open-apis/apaas/v1/seat_activities",
        scopes=('app_engine:seat_activities:read',),
        doc_url="https://open.feishu.cn/document/apaas-v1/seat_activity/list.md",
    ),
    "get_apaas_v1_seat_assignments": ApiSpec(
        title='查询席位分配详情',
        method="GET",
        path="/open-apis/apaas/v1/seat_assignments",
        scopes=('app_engine:seat_assignments:read',),
        doc_url="https://open.feishu.cn/document/apaas-v1/seat_assignment/list.md",
    ),
    "post_apaas_v1_user_task_query": ApiSpec(
        title='查询人工任务',
        method="POST",
        path="/open-apis/apaas/v1/user_task/query",
        scopes=(),
        doc_url="https://open.feishu.cn/document/apaas-v1/flow/user-task/query.md",
    ),
    "post_apaas_v1_user_tasks_by_task_id_cc": ApiSpec(
        title='抄送人工任务',
        method="POST",
        path="/open-apis/apaas/v1/user_tasks/:task_id/cc",
        scopes=(),
        doc_url="https://open.feishu.cn/document/apaas-v1/flow/user-task/cc.md",
    ),
    "post_apaas_v1_user_tasks_by_task_id_chat_group": ApiSpec(
        title='基于人工任务发起群聊',
        method="POST",
        path="/open-apis/apaas/v1/user_tasks/:task_id/chat_group",
        scopes=(),
        doc_url="https://open.feishu.cn/document/apaas-v1/flow/user-task/chat_group.md",
    ),
    "post_apaas_v1_user_tasks_by_task_id_expediting": ApiSpec(
        title='催办人工任务',
        method="POST",
        path="/open-apis/apaas/v1/user_tasks/:task_id/expediting",
        scopes=(),
        doc_url="https://open.feishu.cn/document/apaas-v1/flow/user-task/expediting.md",
    ),
    "post_apaas_v1_user_tasks_by_task_id_rollback": ApiSpec(
        title='退回人工任务',
        method="POST",
        path="/open-apis/apaas/v1/user_tasks/:task_id/rollback",
        scopes=(),
        doc_url="https://open.feishu.cn/document/apaas-v1/flow/user-task/rollback.md",
    ),
    "post_apaas_v1_user_tasks_by_task_id_rollback_points": ApiSpec(
        title='查询人工任务可退回的位置',
        method="POST",
        path="/open-apis/apaas/v1/user_tasks/:task_id/rollback_points",
        scopes=(),
        doc_url="https://open.feishu.cn/document/apaas-v1/flow/user-task/rollback_points.md",
    ),
}


class ApaasEndpoints(EndpointGroup):
    module = "飞书 aPaaS"
    api_index = API_INDEX

    def get_apaas_v1_applications_by_namespace_audit_log(self, *, path_params=None, query=None, body=None):
        """查询审计日志详情 · GET /open-apis/apaas/v1/applications/:namespace/audit_log"""
        return self._call("get_apaas_v1_applications_by_namespace_audit_log", path_params=path_params, query=query, body=body)

    def get_apaas_v1_applications_by_namespace_audit_log_audit_log_list(self, *, path_params=None, query=None, body=None):
        """查询审计日志列表 · GET /open-apis/apaas/v1/applications/:namespace/audit_log/audit_log_list"""
        return self._call("get_apaas_v1_applications_by_namespace_audit_log_audit_log_list", path_params=path_params, query=query, body=body)

    def get_apaas_v1_applications_by_namespace_audit_log_data_change_log_detail(self, *, path_params=None, query=None, body=None):
        """查询数据变更日志详情 · GET /open-apis/apaas/v1/applications/:namespace/audit_log/data_change_log_detail"""
        return self._call("get_apaas_v1_applications_by_namespace_audit_log_data_change_log_detail", path_params=path_params, query=query, body=body)

    def get_apaas_v1_applications_by_namespace_audit_log_data_change_logs_list(self, *, path_params=None, query=None, body=None):
        """查询数据变更日志列表 · GET /open-apis/apaas/v1/applications/:namespace/audit_log/data_change_logs_list"""
        return self._call("get_apaas_v1_applications_by_namespace_audit_log_data_change_logs_list", path_params=path_params, query=query, body=body)

    def get_apaas_v1_applications_by_namespace_environment_variables_by_environment_variable_api_name(self, *, path_params=None, query=None, body=None):
        """查询环境变量详情 · GET /open-apis/apaas/v1/applications/:namespace/environment_variables/:environment_variable_api_name"""
        return self._call("get_apaas_v1_applications_by_namespace_environment_variables_by_environment_variable_api_name", path_params=path_params, query=query, body=body)

    def post_apaas_v1_applications_by_namespace_environment_variables_query(self, *, path_params=None, query=None, body=None):
        """查询环境变量列表 · POST /open-apis/apaas/v1/applications/:namespace/environment_variables/query"""
        return self._call("post_apaas_v1_applications_by_namespace_environment_variables_query", path_params=path_params, query=query, body=body)

    def post_apaas_v1_applications_by_namespace_flows_by_flow_id_execute(self, *, path_params=None, query=None, body=None):
        """发起流程 · POST /open-apis/apaas/v1/applications/:namespace/flows/:flow_id/execute"""
        return self._call("post_apaas_v1_applications_by_namespace_flows_by_flow_id_execute", path_params=path_params, query=query, body=body)

    def post_apaas_v1_applications_by_namespace_functions_by_function_api_name_invoke(self, *, path_params=None, query=None, body=None):
        """执行函数 · POST /open-apis/apaas/v1/applications/:namespace/functions/:function_api_name/invoke"""
        return self._call("post_apaas_v1_applications_by_namespace_functions_by_function_api_name_invoke", path_params=path_params, query=query, body=body)

    def post_apaas_v1_applications_by_namespace_objects_by_object_api_name_records(self, *, path_params=None, query=None, body=None):
        """新建记录 · POST /open-apis/apaas/v1/applications/:namespace/objects/:object_api_name/records"""
        return self._call("post_apaas_v1_applications_by_namespace_objects_by_object_api_name_records", path_params=path_params, query=query, body=body)

    def delete_apaas_v1_applications_by_namespace_objects_by_object_api_name_records_by_id(self, *, path_params=None, query=None, body=None):
        """删除记录 · DELETE /open-apis/apaas/v1/applications/:namespace/objects/:object_api_name/records/:id"""
        return self._call("delete_apaas_v1_applications_by_namespace_objects_by_object_api_name_records_by_id", path_params=path_params, query=query, body=body)

    def patch_apaas_v1_applications_by_namespace_objects_by_object_api_name_records_by_id(self, *, path_params=None, query=None, body=None):
        """编辑记录 · PATCH /open-apis/apaas/v1/applications/:namespace/objects/:object_api_name/records/:id"""
        return self._call("patch_apaas_v1_applications_by_namespace_objects_by_object_api_name_records_by_id", path_params=path_params, query=query, body=body)

    def post_apaas_v1_applications_by_namespace_objects_by_object_api_name_records_by_id_query(self, *, path_params=None, query=None, body=None):
        """获取记录详情 · POST /open-apis/apaas/v1/applications/:namespace/objects/:object_api_name/records/:id/query"""
        return self._call("post_apaas_v1_applications_by_namespace_objects_by_object_api_name_records_by_id_query", path_params=path_params, query=query, body=body)

    def post_apaas_v1_applications_by_namespace_objects_by_object_api_name_records_batch_create(self, *, path_params=None, query=None, body=None):
        """批量新建记录 · POST /open-apis/apaas/v1/applications/:namespace/objects/:object_api_name/records/batch_create"""
        return self._call("post_apaas_v1_applications_by_namespace_objects_by_object_api_name_records_batch_create", path_params=path_params, query=query, body=body)

    def delete_apaas_v1_applications_by_namespace_objects_by_object_api_name_records_batch_delete(self, *, path_params=None, query=None, body=None):
        """批量删除记录 · DELETE /open-apis/apaas/v1/applications/:namespace/objects/:object_api_name/records/batch_delete"""
        return self._call("delete_apaas_v1_applications_by_namespace_objects_by_object_api_name_records_batch_delete", path_params=path_params, query=query, body=body)

    def post_apaas_v1_applications_by_namespace_objects_by_object_api_name_records_batch_query(self, *, path_params=None, query=None, body=None):
        """查询记录列表 · POST /open-apis/apaas/v1/applications/:namespace/objects/:object_api_name/records/batch_query"""
        return self._call("post_apaas_v1_applications_by_namespace_objects_by_object_api_name_records_batch_query", path_params=path_params, query=query, body=body)

    def patch_apaas_v1_applications_by_namespace_objects_by_object_api_name_records_batch_update(self, *, path_params=None, query=None, body=None):
        """批量编辑记录 · PATCH /open-apis/apaas/v1/applications/:namespace/objects/:object_api_name/records/batch_update"""
        return self._call("patch_apaas_v1_applications_by_namespace_objects_by_object_api_name_records_batch_update", path_params=path_params, query=query, body=body)

    def post_apaas_v1_applications_by_namespace_objects_oql_query(self, *, path_params=None, query=None, body=None):
        """执行 OQL · POST /open-apis/apaas/v1/applications/:namespace/objects/oql_query"""
        return self._call("post_apaas_v1_applications_by_namespace_objects_oql_query", path_params=path_params, query=query, body=body)

    def post_apaas_v1_applications_by_namespace_objects_search(self, *, path_params=None, query=None, body=None):
        """搜索记录 · POST /open-apis/apaas/v1/applications/:namespace/objects/search"""
        return self._call("post_apaas_v1_applications_by_namespace_objects_search", path_params=path_params, query=query, body=body)

    def post_apaas_v1_applications_by_namespace_record_permissions_by_record_permission_api_name_member_batch_create_authorization(self, *, path_params=None, query=None, body=None):
        """批量创建记录权限用户授权 · POST /open-apis/apaas/v1/applications/:namespace/record_permissions/:record_permission_api_name/member/batch_create_authorization"""
        return self._call("post_apaas_v1_applications_by_namespace_record_permissions_by_record_permission_api_name_member_batch_create_authorization", path_params=path_params, query=query, body=body)

    def post_apaas_v1_applications_by_namespace_record_permissions_by_record_permission_api_name_member_batch_remove_authorization(self, *, path_params=None, query=None, body=None):
        """批量删除记录权限用户授权 · POST /open-apis/apaas/v1/applications/:namespace/record_permissions/:record_permission_api_name/member/batch_remove_authorization"""
        return self._call("post_apaas_v1_applications_by_namespace_record_permissions_by_record_permission_api_name_member_batch_remove_authorization", path_params=path_params, query=query, body=body)

    def get_apaas_v1_applications_by_namespace_roles_by_role_api_name_member(self, *, path_params=None, query=None, body=None):
        """查询角色成员信息 · GET /open-apis/apaas/v1/applications/:namespace/roles/:role_api_name/member"""
        return self._call("get_apaas_v1_applications_by_namespace_roles_by_role_api_name_member", path_params=path_params, query=query, body=body)

    def post_apaas_v1_applications_by_namespace_roles_by_role_api_name_member_batch_create_authorization(self, *, path_params=None, query=None, body=None):
        """批量创建角色成员授权 · POST /open-apis/apaas/v1/applications/:namespace/roles/:role_api_name/member/batch_create_authorization"""
        return self._call("post_apaas_v1_applications_by_namespace_roles_by_role_api_name_member_batch_create_authorization", path_params=path_params, query=query, body=body)

    def post_apaas_v1_applications_by_namespace_roles_by_role_api_name_member_batch_remove_authorization(self, *, path_params=None, query=None, body=None):
        """批量删除角色成员授权 · POST /open-apis/apaas/v1/applications/:namespace/roles/:role_api_name/member/batch_remove_authorization"""
        return self._call("post_apaas_v1_applications_by_namespace_roles_by_role_api_name_member_batch_remove_authorization", path_params=path_params, query=query, body=body)

    def post_apaas_v1_approval_instances_by_approval_instance_id_cancel(self, *, path_params=None, query=None, body=None):
        """撤销人工任务 · POST /open-apis/apaas/v1/approval_instances/:approval_instance_id/cancel"""
        return self._call("post_apaas_v1_approval_instances_by_approval_instance_id_cancel", path_params=path_params, query=query, body=body)

    def post_apaas_v1_approval_tasks_by_approval_task_id_add_assignee(self, *, path_params=None, query=None, body=None):
        """人工任务加签 · POST /open-apis/apaas/v1/approval_tasks/:approval_task_id/add_assignee"""
        return self._call("post_apaas_v1_approval_tasks_by_approval_task_id_add_assignee", path_params=path_params, query=query, body=body)

    def post_apaas_v1_approval_tasks_by_approval_task_id_agree(self, *, path_params=None, query=None, body=None):
        """同意人工任务 · POST /open-apis/apaas/v1/approval_tasks/:approval_task_id/agree"""
        return self._call("post_apaas_v1_approval_tasks_by_approval_task_id_agree", path_params=path_params, query=query, body=body)

    def post_apaas_v1_approval_tasks_by_approval_task_id_reject(self, *, path_params=None, query=None, body=None):
        """拒绝人工任务 · POST /open-apis/apaas/v1/approval_tasks/:approval_task_id/reject"""
        return self._call("post_apaas_v1_approval_tasks_by_approval_task_id_reject", path_params=path_params, query=query, body=body)

    def post_apaas_v1_approval_tasks_by_approval_task_id_transfer(self, *, path_params=None, query=None, body=None):
        """转交人工任务 · POST /open-apis/apaas/v1/approval_tasks/:approval_task_id/transfer"""
        return self._call("post_apaas_v1_approval_tasks_by_approval_task_id_transfer", path_params=path_params, query=query, body=body)

    def get_apaas_v1_apps(self, *, path_params=None, query=None, body=None):
        """查看应用基本信息 · GET /open-apis/apaas/v1/apps"""
        return self._call("get_apaas_v1_apps", path_params=path_params, query=query, body=body)

    def get_apaas_v1_seat_activities(self, *, path_params=None, query=None, body=None):
        """查询席位活跃详情 · GET /open-apis/apaas/v1/seat_activities"""
        return self._call("get_apaas_v1_seat_activities", path_params=path_params, query=query, body=body)

    def get_apaas_v1_seat_assignments(self, *, path_params=None, query=None, body=None):
        """查询席位分配详情 · GET /open-apis/apaas/v1/seat_assignments"""
        return self._call("get_apaas_v1_seat_assignments", path_params=path_params, query=query, body=body)

    def post_apaas_v1_user_task_query(self, *, path_params=None, query=None, body=None):
        """查询人工任务 · POST /open-apis/apaas/v1/user_task/query"""
        return self._call("post_apaas_v1_user_task_query", path_params=path_params, query=query, body=body)

    def post_apaas_v1_user_tasks_by_task_id_cc(self, *, path_params=None, query=None, body=None):
        """抄送人工任务 · POST /open-apis/apaas/v1/user_tasks/:task_id/cc"""
        return self._call("post_apaas_v1_user_tasks_by_task_id_cc", path_params=path_params, query=query, body=body)

    def post_apaas_v1_user_tasks_by_task_id_chat_group(self, *, path_params=None, query=None, body=None):
        """基于人工任务发起群聊 · POST /open-apis/apaas/v1/user_tasks/:task_id/chat_group"""
        return self._call("post_apaas_v1_user_tasks_by_task_id_chat_group", path_params=path_params, query=query, body=body)

    def post_apaas_v1_user_tasks_by_task_id_expediting(self, *, path_params=None, query=None, body=None):
        """催办人工任务 · POST /open-apis/apaas/v1/user_tasks/:task_id/expediting"""
        return self._call("post_apaas_v1_user_tasks_by_task_id_expediting", path_params=path_params, query=query, body=body)

    def post_apaas_v1_user_tasks_by_task_id_rollback(self, *, path_params=None, query=None, body=None):
        """退回人工任务 · POST /open-apis/apaas/v1/user_tasks/:task_id/rollback"""
        return self._call("post_apaas_v1_user_tasks_by_task_id_rollback", path_params=path_params, query=query, body=body)

    def post_apaas_v1_user_tasks_by_task_id_rollback_points(self, *, path_params=None, query=None, body=None):
        """查询人工任务可退回的位置 · POST /open-apis/apaas/v1/user_tasks/:task_id/rollback_points"""
        return self._call("post_apaas_v1_user_tasks_by_task_id_rollback_points", path_params=path_params, query=query, body=body)
