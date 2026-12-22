"""飞书 · 考勤打卡 API 端点（自动生成，勿手工修改）。

来源：https://open.feishu.cn/document/server-docs/api-call-guide/server-api-list
"""

from __future__ import annotations

from ._base import ApiSpec, EndpointGroup


API_INDEX: dict[str, ApiSpec] = {
    "post_attendance_v1_approval_infos_process": ApiSpec(
        title='通知审批状态更新',
        method="POST",
        path="/open-apis/attendance/v1/approval_infos/process",
        scopes=('attendance:task',),
        doc_url="https://open.feishu.cn/document/server-docs/attendance-v1/user_approval/process.md",
    ),
    "get_attendance_v1_archive_rule": ApiSpec(
        title='查询所有归档规则',
        method="GET",
        path="/open-apis/attendance/v1/archive_rule",
        scopes=('attendance:task:readonly',),
        doc_url="https://open.feishu.cn/document/attendance-v1/archive_rule/list.md",
    ),
    "post_attendance_v1_archive_rule_del_report": ApiSpec(
        title='删除归档报表行数据',
        method="POST",
        path="/open-apis/attendance/v1/archive_rule/del_report",
        scopes=('attendance:task',),
        doc_url="https://open.feishu.cn/document/attendance-v1/archive_rule/del_report.md",
    ),
    "post_attendance_v1_archive_rule_upload_report": ApiSpec(
        title='写入归档报表结果',
        method="POST",
        path="/open-apis/attendance/v1/archive_rule/upload_report",
        scopes=('attendance:task',),
        doc_url="https://open.feishu.cn/document/attendance-v1/archive_rule/upload_report.md",
    ),
    "post_attendance_v1_archive_rule_user_stats_fields_query": ApiSpec(
        title='查询归档报表表头',
        method="POST",
        path="/open-apis/attendance/v1/archive_rule/user_stats_fields_query",
        scopes=('attendance:task',),
        doc_url="https://open.feishu.cn/document/attendance-v1/archive_rule/user_stats_fields_query.md",
    ),
    "get_attendance_v1_files_by_file_id_download": ApiSpec(
        title='下载用户人脸识别照片',
        method="GET",
        path="/open-apis/attendance/v1/files/:file_id/download",
        scopes=('attendance:rule:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/attendance-v1/user_setting/download.md",
    ),
    "post_attendance_v1_files_upload": ApiSpec(
        title='上传用户人脸识别照片',
        method="POST",
        path="/open-apis/attendance/v1/files/upload",
        scopes=('attendance:rule',),
        doc_url="https://open.feishu.cn/document/server-docs/attendance-v1/user_setting/upload.md",
    ),
    "get_attendance_v1_groups": ApiSpec(
        title='查询所有考勤组',
        method="GET",
        path="/open-apis/attendance/v1/groups",
        scopes=('attendance:rule', 'attendance:rule:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/attendance-v1/group/list.md",
    ),
    "post_attendance_v1_groups": ApiSpec(
        title='创建或修改考勤组',
        method="POST",
        path="/open-apis/attendance/v1/groups",
        scopes=('attendance:rule',),
        doc_url="https://open.feishu.cn/document/server-docs/attendance-v1/group/create.md",
    ),
    "delete_attendance_v1_groups_by_group_id": ApiSpec(
        title='删除考勤组',
        method="DELETE",
        path="/open-apis/attendance/v1/groups/:group_id",
        scopes=('attendance:rule',),
        doc_url="https://open.feishu.cn/document/server-docs/attendance-v1/group/delete.md",
    ),
    "get_attendance_v1_groups_by_group_id": ApiSpec(
        title='按 ID 查询考勤组',
        method="GET",
        path="/open-apis/attendance/v1/groups/:group_id",
        scopes=('attendance:rule', 'attendance:rule:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/attendance-v1/group/get.md",
    ),
    "get_attendance_v1_groups_by_group_id_list_user": ApiSpec(
        title='查询考勤组下所有成员',
        method="GET",
        path="/open-apis/attendance/v1/groups/:group_id/list_user",
        scopes=('attendance:rule', 'attendance:rule:readonly',),
        doc_url="https://open.feishu.cn/document/attendance-v1/group/list_user.md",
    ),
    "post_attendance_v1_groups_search": ApiSpec(
        title='按名称查询考勤组',
        method="POST",
        path="/open-apis/attendance/v1/groups/search",
        scopes=('attendance:rule', 'attendance:rule:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/attendance-v1/group/search.md",
    ),
    "patch_attendance_v1_leave_accrual_record_by_leave_id": ApiSpec(
        title='修改发放记录',
        method="PATCH",
        path="/open-apis/attendance/v1/leave_accrual_record/:leave_id",
        scopes=('attendance:rule',),
        doc_url="https://open.feishu.cn/document/server-docs/attendance-v1/leave_accrual_record/patch.md",
    ),
    "get_attendance_v1_leave_employ_expire_records_by_leave_id": ApiSpec(
        title='通过过期时间获取发放记录',
        method="GET",
        path="/open-apis/attendance/v1/leave_employ_expire_records/:leave_id",
        scopes=('attendance:rule',),
        doc_url="https://open.feishu.cn/document/server-docs/attendance-v1/leave_employ_expire_record/get.md",
    ),
    "get_attendance_v1_shifts": ApiSpec(
        title='查询所有班次',
        method="GET",
        path="/open-apis/attendance/v1/shifts",
        scopes=('attendance:rule', 'attendance:rule:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/attendance-v1/shift/list.md",
    ),
    "post_attendance_v1_shifts": ApiSpec(
        title='创建班次',
        method="POST",
        path="/open-apis/attendance/v1/shifts",
        scopes=('attendance:rule',),
        doc_url="https://open.feishu.cn/document/server-docs/attendance-v1/shift/create.md",
    ),
    "delete_attendance_v1_shifts_by_shift_id": ApiSpec(
        title='删除班次',
        method="DELETE",
        path="/open-apis/attendance/v1/shifts/:shift_id",
        scopes=('attendance:rule',),
        doc_url="https://open.feishu.cn/document/server-docs/attendance-v1/shift/delete.md",
    ),
    "get_attendance_v1_shifts_by_shift_id": ApiSpec(
        title='按 ID 查询班次',
        method="GET",
        path="/open-apis/attendance/v1/shifts/:shift_id",
        scopes=('attendance:rule', 'attendance:rule:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/attendance-v1/shift/get.md",
    ),
    "post_attendance_v1_shifts_query": ApiSpec(
        title='按名称查询班次',
        method="POST",
        path="/open-apis/attendance/v1/shifts/query",
        scopes=('attendance:task:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/attendance-v1/shift/query.md",
    ),
    "post_attendance_v1_user_approvals": ApiSpec(
        title='写入审批结果',
        method="POST",
        path="/open-apis/attendance/v1/user_approvals",
        scopes=('attendance:task',),
        doc_url="https://open.feishu.cn/document/server-docs/attendance-v1/user_approval/create.md",
    ),
    "post_attendance_v1_user_approvals_query": ApiSpec(
        title='获取审批数据',
        method="POST",
        path="/open-apis/attendance/v1/user_approvals/query",
        scopes=('attendance:task:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/attendance-v1/user_approval/query.md",
    ),
    "post_attendance_v1_user_daily_shifts_batch_create": ApiSpec(
        title='创建或修改排班表',
        method="POST",
        path="/open-apis/attendance/v1/user_daily_shifts/batch_create",
        scopes=('attendance:rule',),
        doc_url="https://open.feishu.cn/document/server-docs/attendance-v1/user_daily_shift/batch_create.md",
    ),
    "post_attendance_v1_user_daily_shifts_batch_create_temp": ApiSpec(
        title='创建或修改临时排班',
        method="POST",
        path="/open-apis/attendance/v1/user_daily_shifts/batch_create_temp",
        scopes=('attendance:rule',),
        doc_url="https://open.feishu.cn/document/attendance-v1/user_daily_shift/batch_create_temp.md",
    ),
    "post_attendance_v1_user_daily_shifts_query": ApiSpec(
        title='查询排班表',
        method="POST",
        path="/open-apis/attendance/v1/user_daily_shifts/query",
        scopes=('attendance:task:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/attendance-v1/user_daily_shift/query.md",
    ),
    "get_attendance_v1_user_flows_by_user_flow_id": ApiSpec(
        title='查询打卡流水',
        method="GET",
        path="/open-apis/attendance/v1/user_flows/:user_flow_id",
        scopes=('attendance:task', 'attendance:task:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/attendance-v1/user_task/get.md",
    ),
    "post_attendance_v1_user_flows_batch_create": ApiSpec(
        title='导入打卡流水',
        method="POST",
        path="/open-apis/attendance/v1/user_flows/batch_create",
        scopes=('attendance:task',),
        doc_url="https://open.feishu.cn/document/server-docs/attendance-v1/user_task/batch_create.md",
    ),
    "post_attendance_v1_user_flows_batch_del": ApiSpec(
        title='删除打卡流水',
        method="POST",
        path="/open-apis/attendance/v1/user_flows/batch_del",
        scopes=('attendance:task',),
        doc_url="https://open.feishu.cn/document/attendance-v1/user_task/batch_del.md",
    ),
    "post_attendance_v1_user_flows_query": ApiSpec(
        title='批量查询打卡流水',
        method="POST",
        path="/open-apis/attendance/v1/user_flows/query",
        scopes=('attendance:task:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/attendance-v1/user_task/query-2.md",
    ),
    "post_attendance_v1_user_settings_modify": ApiSpec(
        title='修改用户人脸识别信息',
        method="POST",
        path="/open-apis/attendance/v1/user_settings/modify",
        scopes=('attendance:rule',),
        doc_url="https://open.feishu.cn/document/server-docs/attendance-v1/user_setting/modify.md",
    ),
    "get_attendance_v1_user_settings_query": ApiSpec(
        title='批量查询用户人脸识别信息',
        method="GET",
        path="/open-apis/attendance/v1/user_settings/query",
        scopes=('attendance:rule:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/attendance-v1/user_setting/query.md",
    ),
    "post_attendance_v1_user_stats_datas_query": ApiSpec(
        title='查询统计数据',
        method="POST",
        path="/open-apis/attendance/v1/user_stats_datas/query",
        scopes=('attendance:task', 'attendance:task:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/attendance-v1/user_stats_data/query-3.md",
    ),
    "post_attendance_v1_user_stats_fields_query": ApiSpec(
        title='查询统计表头',
        method="POST",
        path="/open-apis/attendance/v1/user_stats_fields/query",
        scopes=('attendance:task', 'attendance:task:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/attendance-v1/user_stats_data/query-2.md",
    ),
    "put_attendance_v1_user_stats_views_by_user_stats_view_id": ApiSpec(
        title='更新统计设置',
        method="PUT",
        path="/open-apis/attendance/v1/user_stats_views/:user_stats_view_id",
        scopes=('attendance:task',),
        doc_url="https://open.feishu.cn/document/server-docs/attendance-v1/user_stats_data/update.md",
    ),
    "post_attendance_v1_user_stats_views_query": ApiSpec(
        title='查询统计设置',
        method="POST",
        path="/open-apis/attendance/v1/user_stats_views/query",
        scopes=('attendance:task', 'attendance:task:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/attendance-v1/user_stats_data/query.md",
    ),
    "post_attendance_v1_user_task_remedys": ApiSpec(
        title='通知补卡审批发起',
        method="POST",
        path="/open-apis/attendance/v1/user_task_remedys",
        scopes=('attendance:task',),
        doc_url="https://open.feishu.cn/document/server-docs/attendance-v1/user_task_remedy/create.md",
    ),
    "post_attendance_v1_user_task_remedys_query": ApiSpec(
        title='获取补卡记录',
        method="POST",
        path="/open-apis/attendance/v1/user_task_remedys/query",
        scopes=('attendance:task:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/attendance-v1/user_task_remedy/query.md",
    ),
    "post_attendance_v1_user_task_remedys_query_user_allowed_remedys": ApiSpec(
        title='获取可补卡时间',
        method="POST",
        path="/open-apis/attendance/v1/user_task_remedys/query_user_allowed_remedys",
        scopes=('attendance:task:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/attendance-v1/user_task_remedy/query_user_allowed_remedys.md",
    ),
    "post_attendance_v1_user_tasks_query": ApiSpec(
        title='查询打卡结果',
        method="POST",
        path="/open-apis/attendance/v1/user_tasks/query",
        scopes=('attendance:task:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/attendance-v1/user_task/query.md",
    ),
}


class AttendanceFullEndpoints(EndpointGroup):
    module = "考勤打卡"
    api_index = API_INDEX

    def post_attendance_v1_approval_infos_process(self, *, path_params=None, query=None, body=None):
        """通知审批状态更新 · POST /open-apis/attendance/v1/approval_infos/process"""
        return self._call("post_attendance_v1_approval_infos_process", path_params=path_params, query=query, body=body)

    def get_attendance_v1_archive_rule(self, *, path_params=None, query=None, body=None):
        """查询所有归档规则 · GET /open-apis/attendance/v1/archive_rule"""
        return self._call("get_attendance_v1_archive_rule", path_params=path_params, query=query, body=body)

    def post_attendance_v1_archive_rule_del_report(self, *, path_params=None, query=None, body=None):
        """删除归档报表行数据 · POST /open-apis/attendance/v1/archive_rule/del_report"""
        return self._call("post_attendance_v1_archive_rule_del_report", path_params=path_params, query=query, body=body)

    def post_attendance_v1_archive_rule_upload_report(self, *, path_params=None, query=None, body=None):
        """写入归档报表结果 · POST /open-apis/attendance/v1/archive_rule/upload_report"""
        return self._call("post_attendance_v1_archive_rule_upload_report", path_params=path_params, query=query, body=body)

    def post_attendance_v1_archive_rule_user_stats_fields_query(self, *, path_params=None, query=None, body=None):
        """查询归档报表表头 · POST /open-apis/attendance/v1/archive_rule/user_stats_fields_query"""
        return self._call("post_attendance_v1_archive_rule_user_stats_fields_query", path_params=path_params, query=query, body=body)

    def get_attendance_v1_files_by_file_id_download(self, *, path_params=None, query=None, body=None):
        """下载用户人脸识别照片 · GET /open-apis/attendance/v1/files/:file_id/download"""
        return self._call("get_attendance_v1_files_by_file_id_download", path_params=path_params, query=query, body=body)

    def post_attendance_v1_files_upload(self, *, path_params=None, query=None, body=None):
        """上传用户人脸识别照片 · POST /open-apis/attendance/v1/files/upload"""
        return self._call("post_attendance_v1_files_upload", path_params=path_params, query=query, body=body)

    def get_attendance_v1_groups(self, *, path_params=None, query=None, body=None):
        """查询所有考勤组 · GET /open-apis/attendance/v1/groups"""
        return self._call("get_attendance_v1_groups", path_params=path_params, query=query, body=body)

    def post_attendance_v1_groups(self, *, path_params=None, query=None, body=None):
        """创建或修改考勤组 · POST /open-apis/attendance/v1/groups"""
        return self._call("post_attendance_v1_groups", path_params=path_params, query=query, body=body)

    def delete_attendance_v1_groups_by_group_id(self, *, path_params=None, query=None, body=None):
        """删除考勤组 · DELETE /open-apis/attendance/v1/groups/:group_id"""
        return self._call("delete_attendance_v1_groups_by_group_id", path_params=path_params, query=query, body=body)

    def get_attendance_v1_groups_by_group_id(self, *, path_params=None, query=None, body=None):
        """按 ID 查询考勤组 · GET /open-apis/attendance/v1/groups/:group_id"""
        return self._call("get_attendance_v1_groups_by_group_id", path_params=path_params, query=query, body=body)

    def get_attendance_v1_groups_by_group_id_list_user(self, *, path_params=None, query=None, body=None):
        """查询考勤组下所有成员 · GET /open-apis/attendance/v1/groups/:group_id/list_user"""
        return self._call("get_attendance_v1_groups_by_group_id_list_user", path_params=path_params, query=query, body=body)

    def post_attendance_v1_groups_search(self, *, path_params=None, query=None, body=None):
        """按名称查询考勤组 · POST /open-apis/attendance/v1/groups/search"""
        return self._call("post_attendance_v1_groups_search", path_params=path_params, query=query, body=body)

    def patch_attendance_v1_leave_accrual_record_by_leave_id(self, *, path_params=None, query=None, body=None):
        """修改发放记录 · PATCH /open-apis/attendance/v1/leave_accrual_record/:leave_id"""
        return self._call("patch_attendance_v1_leave_accrual_record_by_leave_id", path_params=path_params, query=query, body=body)

    def get_attendance_v1_leave_employ_expire_records_by_leave_id(self, *, path_params=None, query=None, body=None):
        """通过过期时间获取发放记录 · GET /open-apis/attendance/v1/leave_employ_expire_records/:leave_id"""
        return self._call("get_attendance_v1_leave_employ_expire_records_by_leave_id", path_params=path_params, query=query, body=body)

    def get_attendance_v1_shifts(self, *, path_params=None, query=None, body=None):
        """查询所有班次 · GET /open-apis/attendance/v1/shifts"""
        return self._call("get_attendance_v1_shifts", path_params=path_params, query=query, body=body)

    def post_attendance_v1_shifts(self, *, path_params=None, query=None, body=None):
        """创建班次 · POST /open-apis/attendance/v1/shifts"""
        return self._call("post_attendance_v1_shifts", path_params=path_params, query=query, body=body)

    def delete_attendance_v1_shifts_by_shift_id(self, *, path_params=None, query=None, body=None):
        """删除班次 · DELETE /open-apis/attendance/v1/shifts/:shift_id"""
        return self._call("delete_attendance_v1_shifts_by_shift_id", path_params=path_params, query=query, body=body)

    def get_attendance_v1_shifts_by_shift_id(self, *, path_params=None, query=None, body=None):
        """按 ID 查询班次 · GET /open-apis/attendance/v1/shifts/:shift_id"""
        return self._call("get_attendance_v1_shifts_by_shift_id", path_params=path_params, query=query, body=body)

    def post_attendance_v1_shifts_query(self, *, path_params=None, query=None, body=None):
        """按名称查询班次 · POST /open-apis/attendance/v1/shifts/query"""
        return self._call("post_attendance_v1_shifts_query", path_params=path_params, query=query, body=body)

    def post_attendance_v1_user_approvals(self, *, path_params=None, query=None, body=None):
        """写入审批结果 · POST /open-apis/attendance/v1/user_approvals"""
        return self._call("post_attendance_v1_user_approvals", path_params=path_params, query=query, body=body)

    def post_attendance_v1_user_approvals_query(self, *, path_params=None, query=None, body=None):
        """获取审批数据 · POST /open-apis/attendance/v1/user_approvals/query"""
        return self._call("post_attendance_v1_user_approvals_query", path_params=path_params, query=query, body=body)

    def post_attendance_v1_user_daily_shifts_batch_create(self, *, path_params=None, query=None, body=None):
        """创建或修改排班表 · POST /open-apis/attendance/v1/user_daily_shifts/batch_create"""
        return self._call("post_attendance_v1_user_daily_shifts_batch_create", path_params=path_params, query=query, body=body)

    def post_attendance_v1_user_daily_shifts_batch_create_temp(self, *, path_params=None, query=None, body=None):
        """创建或修改临时排班 · POST /open-apis/attendance/v1/user_daily_shifts/batch_create_temp"""
        return self._call("post_attendance_v1_user_daily_shifts_batch_create_temp", path_params=path_params, query=query, body=body)

    def post_attendance_v1_user_daily_shifts_query(self, *, path_params=None, query=None, body=None):
        """查询排班表 · POST /open-apis/attendance/v1/user_daily_shifts/query"""
        return self._call("post_attendance_v1_user_daily_shifts_query", path_params=path_params, query=query, body=body)

    def get_attendance_v1_user_flows_by_user_flow_id(self, *, path_params=None, query=None, body=None):
        """查询打卡流水 · GET /open-apis/attendance/v1/user_flows/:user_flow_id"""
        return self._call("get_attendance_v1_user_flows_by_user_flow_id", path_params=path_params, query=query, body=body)

    def post_attendance_v1_user_flows_batch_create(self, *, path_params=None, query=None, body=None):
        """导入打卡流水 · POST /open-apis/attendance/v1/user_flows/batch_create"""
        return self._call("post_attendance_v1_user_flows_batch_create", path_params=path_params, query=query, body=body)

    def post_attendance_v1_user_flows_batch_del(self, *, path_params=None, query=None, body=None):
        """删除打卡流水 · POST /open-apis/attendance/v1/user_flows/batch_del"""
        return self._call("post_attendance_v1_user_flows_batch_del", path_params=path_params, query=query, body=body)

    def post_attendance_v1_user_flows_query(self, *, path_params=None, query=None, body=None):
        """批量查询打卡流水 · POST /open-apis/attendance/v1/user_flows/query"""
        return self._call("post_attendance_v1_user_flows_query", path_params=path_params, query=query, body=body)

    def post_attendance_v1_user_settings_modify(self, *, path_params=None, query=None, body=None):
        """修改用户人脸识别信息 · POST /open-apis/attendance/v1/user_settings/modify"""
        return self._call("post_attendance_v1_user_settings_modify", path_params=path_params, query=query, body=body)

    def get_attendance_v1_user_settings_query(self, *, path_params=None, query=None, body=None):
        """批量查询用户人脸识别信息 · GET /open-apis/attendance/v1/user_settings/query"""
        return self._call("get_attendance_v1_user_settings_query", path_params=path_params, query=query, body=body)

    def post_attendance_v1_user_stats_datas_query(self, *, path_params=None, query=None, body=None):
        """查询统计数据 · POST /open-apis/attendance/v1/user_stats_datas/query"""
        return self._call("post_attendance_v1_user_stats_datas_query", path_params=path_params, query=query, body=body)

    def post_attendance_v1_user_stats_fields_query(self, *, path_params=None, query=None, body=None):
        """查询统计表头 · POST /open-apis/attendance/v1/user_stats_fields/query"""
        return self._call("post_attendance_v1_user_stats_fields_query", path_params=path_params, query=query, body=body)

    def put_attendance_v1_user_stats_views_by_user_stats_view_id(self, *, path_params=None, query=None, body=None):
        """更新统计设置 · PUT /open-apis/attendance/v1/user_stats_views/:user_stats_view_id"""
        return self._call("put_attendance_v1_user_stats_views_by_user_stats_view_id", path_params=path_params, query=query, body=body)

    def post_attendance_v1_user_stats_views_query(self, *, path_params=None, query=None, body=None):
        """查询统计设置 · POST /open-apis/attendance/v1/user_stats_views/query"""
        return self._call("post_attendance_v1_user_stats_views_query", path_params=path_params, query=query, body=body)

    def post_attendance_v1_user_task_remedys(self, *, path_params=None, query=None, body=None):
        """通知补卡审批发起 · POST /open-apis/attendance/v1/user_task_remedys"""
        return self._call("post_attendance_v1_user_task_remedys", path_params=path_params, query=query, body=body)

    def post_attendance_v1_user_task_remedys_query(self, *, path_params=None, query=None, body=None):
        """获取补卡记录 · POST /open-apis/attendance/v1/user_task_remedys/query"""
        return self._call("post_attendance_v1_user_task_remedys_query", path_params=path_params, query=query, body=body)

    def post_attendance_v1_user_task_remedys_query_user_allowed_remedys(self, *, path_params=None, query=None, body=None):
        """获取可补卡时间 · POST /open-apis/attendance/v1/user_task_remedys/query_user_allowed_remedys"""
        return self._call("post_attendance_v1_user_task_remedys_query_user_allowed_remedys", path_params=path_params, query=query, body=body)

    def post_attendance_v1_user_tasks_query(self, *, path_params=None, query=None, body=None):
        """查询打卡结果 · POST /open-apis/attendance/v1/user_tasks/query"""
        return self._call("post_attendance_v1_user_tasks_query", path_params=path_params, query=query, body=body)
