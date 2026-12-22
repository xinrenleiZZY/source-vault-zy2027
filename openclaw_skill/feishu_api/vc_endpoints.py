"""飞书 · 视频会议 API 端点（自动生成，勿手工修改）。

来源：https://open.feishu.cn/document/server-docs/api-call-guide/server-api-list
"""

from __future__ import annotations

from ._base import ApiSpec, EndpointGroup


API_INDEX: dict[str, ApiSpec] = {
    "get_vc_v1_alerts": ApiSpec(
        title='获取告警记录',
        method="GET",
        path="/open-apis/vc/v1/alerts",
        scopes=('vc:alert:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/vc-v1/alert/list.md",
    ),
    "get_vc_v1_exports_by_task_id": ApiSpec(
        title='查询导出任务结果',
        method="GET",
        path="/open-apis/vc/v1/exports/:task_id",
        scopes=('vc:export',),
        doc_url="https://open.feishu.cn/document/server-docs/vc-v1/export/get.md",
    ),
    "get_vc_v1_exports_download": ApiSpec(
        title='下载导出文件',
        method="GET",
        path="/open-apis/vc/v1/exports/download",
        scopes=('vc:export',),
        doc_url="https://open.feishu.cn/document/server-docs/vc-v1/export/download.md",
    ),
    "post_vc_v1_exports_meeting_list": ApiSpec(
        title='导出会议明细',
        method="POST",
        path="/open-apis/vc/v1/exports/meeting_list",
        scopes=('vc:export',),
        doc_url="https://open.feishu.cn/document/server-docs/vc-v1/export/meeting_list.md",
    ),
    "post_vc_v1_exports_participant_list": ApiSpec(
        title='导出参会人明细',
        method="POST",
        path="/open-apis/vc/v1/exports/participant_list",
        scopes=('vc:export',),
        doc_url="https://open.feishu.cn/document/server-docs/vc-v1/export/participant_list.md",
    ),
    "post_vc_v1_exports_participant_quality_list": ApiSpec(
        title='导出参会人会议质量数据',
        method="POST",
        path="/open-apis/vc/v1/exports/participant_quality_list",
        scopes=('vc:export',),
        doc_url="https://open.feishu.cn/document/server-docs/vc-v1/export/participant_quality_list.md",
    ),
    "post_vc_v1_exports_resource_reservation_list": ApiSpec(
        title='导出会议室预定数据',
        method="POST",
        path="/open-apis/vc/v1/exports/resource_reservation_list",
        scopes=('vc:export',),
        doc_url="https://open.feishu.cn/document/server-docs/vc-v1/export/resource_reservation_list.md",
    ),
    "get_vc_v1_meeting_list": ApiSpec(
        title='查询会议明细',
        method="GET",
        path="/open-apis/vc/v1/meeting_list",
        scopes=('vc:room:readonly', 'vc:rooms.room.detailinfo:read',),
        doc_url="https://open.feishu.cn/document/server-docs/vc-v1/meeting-room-data/get.md",
    ),
    "get_vc_v1_meetings_by_meeting_id": ApiSpec(
        title='获取会议详情',
        method="GET",
        path="/open-apis/vc/v1/meetings/:meeting_id",
        scopes=('vc:meeting.meetingevent:read', 'vc:meeting:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/vc-v1/meeting/get.md",
    ),
    "patch_vc_v1_meetings_by_meeting_id_end": ApiSpec(
        title='结束会议',
        method="PATCH",
        path="/open-apis/vc/v1/meetings/:meeting_id/end",
        scopes=('vc:meeting',),
        doc_url="https://open.feishu.cn/document/server-docs/vc-v1/meeting/end.md",
    ),
    "patch_vc_v1_meetings_by_meeting_id_invite": ApiSpec(
        title='邀请参会人',
        method="PATCH",
        path="/open-apis/vc/v1/meetings/:meeting_id/invite",
        scopes=('vc:meeting',),
        doc_url="https://open.feishu.cn/document/server-docs/vc-v1/meeting/invite.md",
    ),
    "post_vc_v1_meetings_by_meeting_id_kickout": ApiSpec(
        title='移除参会人',
        method="POST",
        path="/open-apis/vc/v1/meetings/:meeting_id/kickout",
        scopes=('vc:meeting',),
        doc_url="https://open.feishu.cn/document/server-docs/vc-v1/meeting/kickout.md",
    ),
    "get_vc_v1_meetings_by_meeting_id_recording": ApiSpec(
        title='获取录制文件',
        method="GET",
        path="/open-apis/vc/v1/meetings/:meeting_id/recording",
        scopes=('vc:record:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/vc-v1/meeting-recording/get.md",
    ),
    "patch_vc_v1_meetings_by_meeting_id_recording_set_permission": ApiSpec(
        title='授权录制文件',
        method="PATCH",
        path="/open-apis/vc/v1/meetings/:meeting_id/recording/set_permission",
        scopes=('vc:record',),
        doc_url="https://open.feishu.cn/document/server-docs/vc-v1/meeting-recording/set_permission.md",
    ),
    "patch_vc_v1_meetings_by_meeting_id_recording_start": ApiSpec(
        title='开始录制',
        method="PATCH",
        path="/open-apis/vc/v1/meetings/:meeting_id/recording/start",
        scopes=('vc:record',),
        doc_url="https://open.feishu.cn/document/server-docs/vc-v1/meeting-recording/start.md",
    ),
    "patch_vc_v1_meetings_by_meeting_id_recording_stop": ApiSpec(
        title='停止录制',
        method="PATCH",
        path="/open-apis/vc/v1/meetings/:meeting_id/recording/stop",
        scopes=('vc:record',),
        doc_url="https://open.feishu.cn/document/server-docs/vc-v1/meeting-recording/stop.md",
    ),
    "patch_vc_v1_meetings_by_meeting_id_set_host": ApiSpec(
        title='设置主持人',
        method="PATCH",
        path="/open-apis/vc/v1/meetings/:meeting_id/set_host",
        scopes=('vc:meeting',),
        doc_url="https://open.feishu.cn/document/server-docs/vc-v1/meeting/set_host.md",
    ),
    "get_vc_v1_meetings_list_by_no": ApiSpec(
        title='获取与会议号关联的会议列表',
        method="GET",
        path="/open-apis/vc/v1/meetings/list_by_no",
        scopes=('vc:meeting.meetingid:read', 'vc:meeting:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/vc-v1/meeting/list_by_no.md",
    ),
    "get_vc_v1_participant_list": ApiSpec(
        title='查询参会人明细',
        method="GET",
        path="/open-apis/vc/v1/participant_list",
        scopes=('vc:room:readonly', 'vc:rooms.room.detailinfo:read',),
        doc_url="https://open.feishu.cn/document/server-docs/vc-v1/meeting-room-data/get-2.md",
    ),
    "get_vc_v1_participant_quality_list": ApiSpec(
        title='查询参会人会议质量数据',
        method="GET",
        path="/open-apis/vc/v1/participant_quality_list",
        scopes=('vc:room:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/vc-v1/meeting-room-data/get-3.md",
    ),
    "get_vc_v1_reports_get_daily": ApiSpec(
        title='获取会议报告',
        method="GET",
        path="/open-apis/vc/v1/reports/get_daily",
        scopes=('vc:report:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/vc-v1/report/get_daily.md",
    ),
    "get_vc_v1_reports_get_top_user": ApiSpec(
        title='获取 Top 用户列表',
        method="GET",
        path="/open-apis/vc/v1/reports/get_top_user",
        scopes=('vc:report:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/vc-v1/report/get_top_user.md",
    ),
    "patch_vc_v1_reserve_configs_by_reserve_config_id": ApiSpec(
        title='更新会议室预定限制',
        method="PATCH",
        path="/open-apis/vc/v1/reserve_configs/:reserve_config_id",
        scopes=('vc:room',),
        doc_url="https://open.feishu.cn/document/server-docs/vc-v1/scope_config/patch.md",
    ),
    "get_vc_v1_reserve_configs_by_reserve_config_id_admin": ApiSpec(
        title='查询会议室预定管理员',
        method="GET",
        path="/open-apis/vc/v1/reserve_configs/:reserve_config_id/admin",
        scopes=('vc:room', 'vc:room:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/vc-v1/scope_config/get-3.md",
    ),
    "patch_vc_v1_reserve_configs_by_reserve_config_id_admin": ApiSpec(
        title='更新会议室预定管理员',
        method="PATCH",
        path="/open-apis/vc/v1/reserve_configs/:reserve_config_id/admin",
        scopes=('vc:room',),
        doc_url="https://open.feishu.cn/document/server-docs/vc-v1/scope_config/patch-3.md",
    ),
    "get_vc_v1_reserve_configs_by_reserve_config_id_disable_inform": ApiSpec(
        title='查询禁用状态变更通知',
        method="GET",
        path="/open-apis/vc/v1/reserve_configs/:reserve_config_id/disable_inform",
        scopes=('vc:room', 'vc:room:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/vc-v1/scope_config/get-4.md",
    ),
    "patch_vc_v1_reserve_configs_by_reserve_config_id_disable_inform": ApiSpec(
        title='更新禁用状态变更通知',
        method="PATCH",
        path="/open-apis/vc/v1/reserve_configs/:reserve_config_id/disable_inform",
        scopes=('vc:room',),
        doc_url="https://open.feishu.cn/document/server-docs/vc-v1/scope_config/patch-4.md",
    ),
    "get_vc_v1_reserve_configs_by_reserve_config_id_form": ApiSpec(
        title='查询会议室预定表单',
        method="GET",
        path="/open-apis/vc/v1/reserve_configs/:reserve_config_id/form",
        scopes=('vc:room', 'vc:room:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/vc-v1/scope_config/get-2.md",
    ),
    "patch_vc_v1_reserve_configs_by_reserve_config_id_form": ApiSpec(
        title='更新会议室预定表单',
        method="PATCH",
        path="/open-apis/vc/v1/reserve_configs/:reserve_config_id/form",
        scopes=('vc:room',),
        doc_url="https://open.feishu.cn/document/server-docs/vc-v1/scope_config/patch-2.md",
    ),
    "get_vc_v1_reserve_configs_reserve_scope": ApiSpec(
        title='查询会议室预定限制',
        method="GET",
        path="/open-apis/vc/v1/reserve_configs/reserve_scope",
        scopes=('vc:room', 'vc:room:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/vc-v1/scope_config/reserve_scope.md",
    ),
    "delete_vc_v1_reserves_by_reserve_id": ApiSpec(
        title='删除预约',
        method="DELETE",
        path="/open-apis/vc/v1/reserves/:reserve_id",
        scopes=('vc:reserve',),
        doc_url="https://open.feishu.cn/document/server-docs/vc-v1/reserve/delete.md",
    ),
    "get_vc_v1_reserves_by_reserve_id": ApiSpec(
        title='获取预约',
        method="GET",
        path="/open-apis/vc/v1/reserves/:reserve_id",
        scopes=('vc:reserve:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/vc-v1/reserve/get.md",
    ),
    "put_vc_v1_reserves_by_reserve_id": ApiSpec(
        title='更新预约',
        method="PUT",
        path="/open-apis/vc/v1/reserves/:reserve_id",
        scopes=('vc:reserve',),
        doc_url="https://open.feishu.cn/document/server-docs/vc-v1/reserve/update.md",
    ),
    "get_vc_v1_reserves_by_reserve_id_get_active_meeting": ApiSpec(
        title='获取活跃会议',
        method="GET",
        path="/open-apis/vc/v1/reserves/:reserve_id/get_active_meeting",
        scopes=('vc:reserve:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/vc-v1/reserve/get_active_meeting.md",
    ),
    "post_vc_v1_reserves_apply": ApiSpec(
        title='预约会议',
        method="POST",
        path="/open-apis/vc/v1/reserves/apply",
        scopes=('vc:reserve',),
        doc_url="https://open.feishu.cn/document/server-docs/vc-v1/reserve/apply.md",
    ),
    "get_vc_v1_resource_reservation_list": ApiSpec(
        title='查询会议室预定数据',
        method="GET",
        path="/open-apis/vc/v1/resource_reservation_list",
        scopes=('vc:room:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/vc-v1/meeting-room-data/get-4.md",
    ),
    "get_vc_v1_room_levels": ApiSpec(
        title='查询会议室层级列表',
        method="GET",
        path="/open-apis/vc/v1/room_levels",
        scopes=('vc:room', 'vc:room:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/vc-v1/room_level/list.md",
    ),
    "post_vc_v1_room_levels": ApiSpec(
        title='创建会议室层级',
        method="POST",
        path="/open-apis/vc/v1/room_levels",
        scopes=('vc:room',),
        doc_url="https://open.feishu.cn/document/server-docs/vc-v1/room_level/create.md",
    ),
    "get_vc_v1_room_levels_by_room_level_id": ApiSpec(
        title='查询会议室层级详情',
        method="GET",
        path="/open-apis/vc/v1/room_levels/:room_level_id",
        scopes=('vc:room', 'vc:room:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/vc-v1/room_level/get.md",
    ),
    "patch_vc_v1_room_levels_by_room_level_id": ApiSpec(
        title='更新会议室层级',
        method="PATCH",
        path="/open-apis/vc/v1/room_levels/:room_level_id",
        scopes=('vc:room',),
        doc_url="https://open.feishu.cn/document/server-docs/vc-v1/room_level/patch.md",
    ),
    "post_vc_v1_room_levels_del": ApiSpec(
        title='删除会议室层级',
        method="POST",
        path="/open-apis/vc/v1/room_levels/del",
        scopes=('vc:room',),
        doc_url="https://open.feishu.cn/document/server-docs/vc-v1/room_level/del.md",
    ),
    "post_vc_v1_room_levels_mget": ApiSpec(
        title='批量查询会议室层级详情',
        method="POST",
        path="/open-apis/vc/v1/room_levels/mget",
        scopes=('vc:room', 'vc:room:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/vc-v1/room_level/mget.md",
    ),
    "get_vc_v1_room_levels_search": ApiSpec(
        title='搜索会议室层级',
        method="GET",
        path="/open-apis/vc/v1/room_levels/search",
        scopes=('vc:room', 'vc:room:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/vc-v1/room_level/search.md",
    ),
    "get_vc_v1_rooms": ApiSpec(
        title='查询会议室列表',
        method="GET",
        path="/open-apis/vc/v1/rooms",
        scopes=('vc:room', 'vc:room:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/vc-v1/room/list.md",
    ),
    "post_vc_v1_rooms": ApiSpec(
        title='创建会议室',
        method="POST",
        path="/open-apis/vc/v1/rooms",
        scopes=('vc:room',),
        doc_url="https://open.feishu.cn/document/server-docs/vc-v1/room/create.md",
    ),
    "delete_vc_v1_rooms_by_room_id": ApiSpec(
        title='删除会议室',
        method="DELETE",
        path="/open-apis/vc/v1/rooms/:room_id",
        scopes=('vc:room',),
        doc_url="https://open.feishu.cn/document/server-docs/vc-v1/room/delete.md",
    ),
    "get_vc_v1_rooms_by_room_id": ApiSpec(
        title='查询会议室详情',
        method="GET",
        path="/open-apis/vc/v1/rooms/:room_id",
        scopes=('vc:room', 'vc:room:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/vc-v1/room/get.md",
    ),
    "patch_vc_v1_rooms_by_room_id": ApiSpec(
        title='更新会议室',
        method="PATCH",
        path="/open-apis/vc/v1/rooms/:room_id",
        scopes=('vc:room',),
        doc_url="https://open.feishu.cn/document/server-docs/vc-v1/room/patch.md",
    ),
    "post_vc_v1_rooms_mget": ApiSpec(
        title='批量查询会议室详情',
        method="POST",
        path="/open-apis/vc/v1/rooms/mget",
        scopes=('vc:room', 'vc:room:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/vc-v1/room/mget.md",
    ),
    "post_vc_v1_rooms_search": ApiSpec(
        title='搜索会议室',
        method="POST",
        path="/open-apis/vc/v1/rooms/search",
        scopes=('vc:room', 'vc:room:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/vc-v1/room/search.md",
    ),
    "get_vc_v1_scope_config": ApiSpec(
        title='查询会议室配置',
        method="GET",
        path="/open-apis/vc/v1/scope_config",
        scopes=('vc:room', 'vc:room:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/vc-v1/scope_config/get.md",
    ),
    "post_vc_v1_scope_config": ApiSpec(
        title='设置会议室配置',
        method="POST",
        path="/open-apis/vc/v1/scope_config",
        scopes=('vc:room',),
        doc_url="https://open.feishu.cn/document/server-docs/vc-v1/scope_config/create.md",
    ),
}


class VcEndpoints(EndpointGroup):
    module = "视频会议"
    api_index = API_INDEX

    def get_vc_v1_alerts(self, *, path_params=None, query=None, body=None):
        """获取告警记录 · GET /open-apis/vc/v1/alerts"""
        return self._call("get_vc_v1_alerts", path_params=path_params, query=query, body=body)

    def get_vc_v1_exports_by_task_id(self, *, path_params=None, query=None, body=None):
        """查询导出任务结果 · GET /open-apis/vc/v1/exports/:task_id"""
        return self._call("get_vc_v1_exports_by_task_id", path_params=path_params, query=query, body=body)

    def get_vc_v1_exports_download(self, *, path_params=None, query=None, body=None):
        """下载导出文件 · GET /open-apis/vc/v1/exports/download"""
        return self._call("get_vc_v1_exports_download", path_params=path_params, query=query, body=body)

    def post_vc_v1_exports_meeting_list(self, *, path_params=None, query=None, body=None):
        """导出会议明细 · POST /open-apis/vc/v1/exports/meeting_list"""
        return self._call("post_vc_v1_exports_meeting_list", path_params=path_params, query=query, body=body)

    def post_vc_v1_exports_participant_list(self, *, path_params=None, query=None, body=None):
        """导出参会人明细 · POST /open-apis/vc/v1/exports/participant_list"""
        return self._call("post_vc_v1_exports_participant_list", path_params=path_params, query=query, body=body)

    def post_vc_v1_exports_participant_quality_list(self, *, path_params=None, query=None, body=None):
        """导出参会人会议质量数据 · POST /open-apis/vc/v1/exports/participant_quality_list"""
        return self._call("post_vc_v1_exports_participant_quality_list", path_params=path_params, query=query, body=body)

    def post_vc_v1_exports_resource_reservation_list(self, *, path_params=None, query=None, body=None):
        """导出会议室预定数据 · POST /open-apis/vc/v1/exports/resource_reservation_list"""
        return self._call("post_vc_v1_exports_resource_reservation_list", path_params=path_params, query=query, body=body)

    def get_vc_v1_meeting_list(self, *, path_params=None, query=None, body=None):
        """查询会议明细 · GET /open-apis/vc/v1/meeting_list"""
        return self._call("get_vc_v1_meeting_list", path_params=path_params, query=query, body=body)

    def get_vc_v1_meetings_by_meeting_id(self, *, path_params=None, query=None, body=None):
        """获取会议详情 · GET /open-apis/vc/v1/meetings/:meeting_id"""
        return self._call("get_vc_v1_meetings_by_meeting_id", path_params=path_params, query=query, body=body)

    def patch_vc_v1_meetings_by_meeting_id_end(self, *, path_params=None, query=None, body=None):
        """结束会议 · PATCH /open-apis/vc/v1/meetings/:meeting_id/end"""
        return self._call("patch_vc_v1_meetings_by_meeting_id_end", path_params=path_params, query=query, body=body)

    def patch_vc_v1_meetings_by_meeting_id_invite(self, *, path_params=None, query=None, body=None):
        """邀请参会人 · PATCH /open-apis/vc/v1/meetings/:meeting_id/invite"""
        return self._call("patch_vc_v1_meetings_by_meeting_id_invite", path_params=path_params, query=query, body=body)

    def post_vc_v1_meetings_by_meeting_id_kickout(self, *, path_params=None, query=None, body=None):
        """移除参会人 · POST /open-apis/vc/v1/meetings/:meeting_id/kickout"""
        return self._call("post_vc_v1_meetings_by_meeting_id_kickout", path_params=path_params, query=query, body=body)

    def get_vc_v1_meetings_by_meeting_id_recording(self, *, path_params=None, query=None, body=None):
        """获取录制文件 · GET /open-apis/vc/v1/meetings/:meeting_id/recording"""
        return self._call("get_vc_v1_meetings_by_meeting_id_recording", path_params=path_params, query=query, body=body)

    def patch_vc_v1_meetings_by_meeting_id_recording_set_permission(self, *, path_params=None, query=None, body=None):
        """授权录制文件 · PATCH /open-apis/vc/v1/meetings/:meeting_id/recording/set_permission"""
        return self._call("patch_vc_v1_meetings_by_meeting_id_recording_set_permission", path_params=path_params, query=query, body=body)

    def patch_vc_v1_meetings_by_meeting_id_recording_start(self, *, path_params=None, query=None, body=None):
        """开始录制 · PATCH /open-apis/vc/v1/meetings/:meeting_id/recording/start"""
        return self._call("patch_vc_v1_meetings_by_meeting_id_recording_start", path_params=path_params, query=query, body=body)

    def patch_vc_v1_meetings_by_meeting_id_recording_stop(self, *, path_params=None, query=None, body=None):
        """停止录制 · PATCH /open-apis/vc/v1/meetings/:meeting_id/recording/stop"""
        return self._call("patch_vc_v1_meetings_by_meeting_id_recording_stop", path_params=path_params, query=query, body=body)

    def patch_vc_v1_meetings_by_meeting_id_set_host(self, *, path_params=None, query=None, body=None):
        """设置主持人 · PATCH /open-apis/vc/v1/meetings/:meeting_id/set_host"""
        return self._call("patch_vc_v1_meetings_by_meeting_id_set_host", path_params=path_params, query=query, body=body)

    def get_vc_v1_meetings_list_by_no(self, *, path_params=None, query=None, body=None):
        """获取与会议号关联的会议列表 · GET /open-apis/vc/v1/meetings/list_by_no"""
        return self._call("get_vc_v1_meetings_list_by_no", path_params=path_params, query=query, body=body)

    def get_vc_v1_participant_list(self, *, path_params=None, query=None, body=None):
        """查询参会人明细 · GET /open-apis/vc/v1/participant_list"""
        return self._call("get_vc_v1_participant_list", path_params=path_params, query=query, body=body)

    def get_vc_v1_participant_quality_list(self, *, path_params=None, query=None, body=None):
        """查询参会人会议质量数据 · GET /open-apis/vc/v1/participant_quality_list"""
        return self._call("get_vc_v1_participant_quality_list", path_params=path_params, query=query, body=body)

    def get_vc_v1_reports_get_daily(self, *, path_params=None, query=None, body=None):
        """获取会议报告 · GET /open-apis/vc/v1/reports/get_daily"""
        return self._call("get_vc_v1_reports_get_daily", path_params=path_params, query=query, body=body)

    def get_vc_v1_reports_get_top_user(self, *, path_params=None, query=None, body=None):
        """获取 Top 用户列表 · GET /open-apis/vc/v1/reports/get_top_user"""
        return self._call("get_vc_v1_reports_get_top_user", path_params=path_params, query=query, body=body)

    def patch_vc_v1_reserve_configs_by_reserve_config_id(self, *, path_params=None, query=None, body=None):
        """更新会议室预定限制 · PATCH /open-apis/vc/v1/reserve_configs/:reserve_config_id"""
        return self._call("patch_vc_v1_reserve_configs_by_reserve_config_id", path_params=path_params, query=query, body=body)

    def get_vc_v1_reserve_configs_by_reserve_config_id_admin(self, *, path_params=None, query=None, body=None):
        """查询会议室预定管理员 · GET /open-apis/vc/v1/reserve_configs/:reserve_config_id/admin"""
        return self._call("get_vc_v1_reserve_configs_by_reserve_config_id_admin", path_params=path_params, query=query, body=body)

    def patch_vc_v1_reserve_configs_by_reserve_config_id_admin(self, *, path_params=None, query=None, body=None):
        """更新会议室预定管理员 · PATCH /open-apis/vc/v1/reserve_configs/:reserve_config_id/admin"""
        return self._call("patch_vc_v1_reserve_configs_by_reserve_config_id_admin", path_params=path_params, query=query, body=body)

    def get_vc_v1_reserve_configs_by_reserve_config_id_disable_inform(self, *, path_params=None, query=None, body=None):
        """查询禁用状态变更通知 · GET /open-apis/vc/v1/reserve_configs/:reserve_config_id/disable_inform"""
        return self._call("get_vc_v1_reserve_configs_by_reserve_config_id_disable_inform", path_params=path_params, query=query, body=body)

    def patch_vc_v1_reserve_configs_by_reserve_config_id_disable_inform(self, *, path_params=None, query=None, body=None):
        """更新禁用状态变更通知 · PATCH /open-apis/vc/v1/reserve_configs/:reserve_config_id/disable_inform"""
        return self._call("patch_vc_v1_reserve_configs_by_reserve_config_id_disable_inform", path_params=path_params, query=query, body=body)

    def get_vc_v1_reserve_configs_by_reserve_config_id_form(self, *, path_params=None, query=None, body=None):
        """查询会议室预定表单 · GET /open-apis/vc/v1/reserve_configs/:reserve_config_id/form"""
        return self._call("get_vc_v1_reserve_configs_by_reserve_config_id_form", path_params=path_params, query=query, body=body)

    def patch_vc_v1_reserve_configs_by_reserve_config_id_form(self, *, path_params=None, query=None, body=None):
        """更新会议室预定表单 · PATCH /open-apis/vc/v1/reserve_configs/:reserve_config_id/form"""
        return self._call("patch_vc_v1_reserve_configs_by_reserve_config_id_form", path_params=path_params, query=query, body=body)

    def get_vc_v1_reserve_configs_reserve_scope(self, *, path_params=None, query=None, body=None):
        """查询会议室预定限制 · GET /open-apis/vc/v1/reserve_configs/reserve_scope"""
        return self._call("get_vc_v1_reserve_configs_reserve_scope", path_params=path_params, query=query, body=body)

    def delete_vc_v1_reserves_by_reserve_id(self, *, path_params=None, query=None, body=None):
        """删除预约 · DELETE /open-apis/vc/v1/reserves/:reserve_id"""
        return self._call("delete_vc_v1_reserves_by_reserve_id", path_params=path_params, query=query, body=body)

    def get_vc_v1_reserves_by_reserve_id(self, *, path_params=None, query=None, body=None):
        """获取预约 · GET /open-apis/vc/v1/reserves/:reserve_id"""
        return self._call("get_vc_v1_reserves_by_reserve_id", path_params=path_params, query=query, body=body)

    def put_vc_v1_reserves_by_reserve_id(self, *, path_params=None, query=None, body=None):
        """更新预约 · PUT /open-apis/vc/v1/reserves/:reserve_id"""
        return self._call("put_vc_v1_reserves_by_reserve_id", path_params=path_params, query=query, body=body)

    def get_vc_v1_reserves_by_reserve_id_get_active_meeting(self, *, path_params=None, query=None, body=None):
        """获取活跃会议 · GET /open-apis/vc/v1/reserves/:reserve_id/get_active_meeting"""
        return self._call("get_vc_v1_reserves_by_reserve_id_get_active_meeting", path_params=path_params, query=query, body=body)

    def post_vc_v1_reserves_apply(self, *, path_params=None, query=None, body=None):
        """预约会议 · POST /open-apis/vc/v1/reserves/apply"""
        return self._call("post_vc_v1_reserves_apply", path_params=path_params, query=query, body=body)

    def get_vc_v1_resource_reservation_list(self, *, path_params=None, query=None, body=None):
        """查询会议室预定数据 · GET /open-apis/vc/v1/resource_reservation_list"""
        return self._call("get_vc_v1_resource_reservation_list", path_params=path_params, query=query, body=body)

    def get_vc_v1_room_levels(self, *, path_params=None, query=None, body=None):
        """查询会议室层级列表 · GET /open-apis/vc/v1/room_levels"""
        return self._call("get_vc_v1_room_levels", path_params=path_params, query=query, body=body)

    def post_vc_v1_room_levels(self, *, path_params=None, query=None, body=None):
        """创建会议室层级 · POST /open-apis/vc/v1/room_levels"""
        return self._call("post_vc_v1_room_levels", path_params=path_params, query=query, body=body)

    def get_vc_v1_room_levels_by_room_level_id(self, *, path_params=None, query=None, body=None):
        """查询会议室层级详情 · GET /open-apis/vc/v1/room_levels/:room_level_id"""
        return self._call("get_vc_v1_room_levels_by_room_level_id", path_params=path_params, query=query, body=body)

    def patch_vc_v1_room_levels_by_room_level_id(self, *, path_params=None, query=None, body=None):
        """更新会议室层级 · PATCH /open-apis/vc/v1/room_levels/:room_level_id"""
        return self._call("patch_vc_v1_room_levels_by_room_level_id", path_params=path_params, query=query, body=body)

    def post_vc_v1_room_levels_del(self, *, path_params=None, query=None, body=None):
        """删除会议室层级 · POST /open-apis/vc/v1/room_levels/del"""
        return self._call("post_vc_v1_room_levels_del", path_params=path_params, query=query, body=body)

    def post_vc_v1_room_levels_mget(self, *, path_params=None, query=None, body=None):
        """批量查询会议室层级详情 · POST /open-apis/vc/v1/room_levels/mget"""
        return self._call("post_vc_v1_room_levels_mget", path_params=path_params, query=query, body=body)

    def get_vc_v1_room_levels_search(self, *, path_params=None, query=None, body=None):
        """搜索会议室层级 · GET /open-apis/vc/v1/room_levels/search"""
        return self._call("get_vc_v1_room_levels_search", path_params=path_params, query=query, body=body)

    def get_vc_v1_rooms(self, *, path_params=None, query=None, body=None):
        """查询会议室列表 · GET /open-apis/vc/v1/rooms"""
        return self._call("get_vc_v1_rooms", path_params=path_params, query=query, body=body)

    def post_vc_v1_rooms(self, *, path_params=None, query=None, body=None):
        """创建会议室 · POST /open-apis/vc/v1/rooms"""
        return self._call("post_vc_v1_rooms", path_params=path_params, query=query, body=body)

    def delete_vc_v1_rooms_by_room_id(self, *, path_params=None, query=None, body=None):
        """删除会议室 · DELETE /open-apis/vc/v1/rooms/:room_id"""
        return self._call("delete_vc_v1_rooms_by_room_id", path_params=path_params, query=query, body=body)

    def get_vc_v1_rooms_by_room_id(self, *, path_params=None, query=None, body=None):
        """查询会议室详情 · GET /open-apis/vc/v1/rooms/:room_id"""
        return self._call("get_vc_v1_rooms_by_room_id", path_params=path_params, query=query, body=body)

    def patch_vc_v1_rooms_by_room_id(self, *, path_params=None, query=None, body=None):
        """更新会议室 · PATCH /open-apis/vc/v1/rooms/:room_id"""
        return self._call("patch_vc_v1_rooms_by_room_id", path_params=path_params, query=query, body=body)

    def post_vc_v1_rooms_mget(self, *, path_params=None, query=None, body=None):
        """批量查询会议室详情 · POST /open-apis/vc/v1/rooms/mget"""
        return self._call("post_vc_v1_rooms_mget", path_params=path_params, query=query, body=body)

    def post_vc_v1_rooms_search(self, *, path_params=None, query=None, body=None):
        """搜索会议室 · POST /open-apis/vc/v1/rooms/search"""
        return self._call("post_vc_v1_rooms_search", path_params=path_params, query=query, body=body)

    def get_vc_v1_scope_config(self, *, path_params=None, query=None, body=None):
        """查询会议室配置 · GET /open-apis/vc/v1/scope_config"""
        return self._call("get_vc_v1_scope_config", path_params=path_params, query=query, body=body)

    def post_vc_v1_scope_config(self, *, path_params=None, query=None, body=None):
        """设置会议室配置 · POST /open-apis/vc/v1/scope_config"""
        return self._call("post_vc_v1_scope_config", path_params=path_params, query=query, body=body)
