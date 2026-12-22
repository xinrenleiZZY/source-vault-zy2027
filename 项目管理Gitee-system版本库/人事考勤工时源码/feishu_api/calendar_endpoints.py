"""飞书 · 日历 API 端点（自动生成，勿手工修改）。

来源：https://open.feishu.cn/document/server-docs/api-call-guide/server-api-list
"""

from __future__ import annotations

from ._base import ApiSpec, EndpointGroup


API_INDEX: dict[str, ApiSpec] = {
    "get_calendar_v4_calendars": ApiSpec(
        title='查询日历列表',
        method="GET",
        path="/open-apis/calendar/v4/calendars",
        scopes=('calendar:calendar', 'calendar:calendar:read', 'calendar:calendar:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/calendar-v4/calendar/list-2.md",
    ),
    "post_calendar_v4_calendars": ApiSpec(
        title='创建共享日历',
        method="POST",
        path="/open-apis/calendar/v4/calendars",
        scopes=('calendar:calendar', 'calendar:calendar:create',),
        doc_url="https://open.feishu.cn/document/server-docs/calendar-v4/calendar/create.md",
    ),
    "delete_calendar_v4_calendars_by_calendar_id": ApiSpec(
        title='删除共享日历',
        method="DELETE",
        path="/open-apis/calendar/v4/calendars/:calendar_id",
        scopes=('calendar:calendar', 'calendar:calendar:delete',),
        doc_url="https://open.feishu.cn/document/server-docs/calendar-v4/calendar/delete.md",
    ),
    "get_calendar_v4_calendars_by_calendar_id": ApiSpec(
        title='查询日历信息',
        method="GET",
        path="/open-apis/calendar/v4/calendars/:calendar_id",
        scopes=('calendar:calendar', 'calendar:calendar:read', 'calendar:calendar:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/calendar-v4/calendar/get.md",
    ),
    "patch_calendar_v4_calendars_by_calendar_id": ApiSpec(
        title='更新日历信息',
        method="PATCH",
        path="/open-apis/calendar/v4/calendars/:calendar_id",
        scopes=('calendar:calendar', 'calendar:calendar:update',),
        doc_url="https://open.feishu.cn/document/server-docs/calendar-v4/calendar/patch.md",
    ),
    "get_calendar_v4_calendars_by_calendar_id_acls": ApiSpec(
        title='获取访问控制列表',
        method="GET",
        path="/open-apis/calendar/v4/calendars/:calendar_id/acls",
        scopes=('calendar:calendar', 'calendar:calendar.acl:read', 'calendar:calendar:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/calendar-v4/calendar-acl/list.md",
    ),
    "post_calendar_v4_calendars_by_calendar_id_acls": ApiSpec(
        title='创建访问控制',
        method="POST",
        path="/open-apis/calendar/v4/calendars/:calendar_id/acls",
        scopes=('calendar:calendar', 'calendar:calendar.acl:create',),
        doc_url="https://open.feishu.cn/document/server-docs/calendar-v4/calendar-acl/create.md",
    ),
    "delete_calendar_v4_calendars_by_calendar_id_acls_by_acl_id": ApiSpec(
        title='删除访问控制',
        method="DELETE",
        path="/open-apis/calendar/v4/calendars/:calendar_id/acls/:acl_id",
        scopes=('calendar:calendar', 'calendar:calendar.acl:delete',),
        doc_url="https://open.feishu.cn/document/server-docs/calendar-v4/calendar-acl/delete.md",
    ),
    "post_calendar_v4_calendars_by_calendar_id_acls_subscription": ApiSpec(
        title='订阅日历访问控制变更事件',
        method="POST",
        path="/open-apis/calendar/v4/calendars/:calendar_id/acls/subscription",
        scopes=('calendar:calendar', 'calendar:calendar.acl:read', 'calendar:calendar:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/calendar-v4/calendar-acl/subscription.md",
    ),
    "post_calendar_v4_calendars_by_calendar_id_acls_unsubscription": ApiSpec(
        title='取消订阅日历访问控制变更事件',
        method="POST",
        path="/open-apis/calendar/v4/calendars/:calendar_id/acls/unsubscription",
        scopes=('calendar:calendar', 'calendar:calendar.acl:read', 'calendar:calendar:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/calendar-v4/calendar-acl/unsubscription.md",
    ),
    "get_calendar_v4_calendars_by_calendar_id_events": ApiSpec(
        title='获取日程列表',
        method="GET",
        path="/open-apis/calendar/v4/calendars/:calendar_id/events",
        scopes=('calendar:calendar', 'calendar:calendar.event:read', 'calendar:calendar:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/calendar-v4/calendar-event/list.md",
    ),
    "post_calendar_v4_calendars_by_calendar_id_events": ApiSpec(
        title='创建日程',
        method="POST",
        path="/open-apis/calendar/v4/calendars/:calendar_id/events",
        scopes=('calendar:calendar', 'calendar:calendar.event:create',),
        doc_url="https://open.feishu.cn/document/server-docs/calendar-v4/calendar-event/create.md",
    ),
    "delete_calendar_v4_calendars_by_calendar_id_events_by_event_id": ApiSpec(
        title='删除日程',
        method="DELETE",
        path="/open-apis/calendar/v4/calendars/:calendar_id/events/:event_id",
        scopes=('calendar:calendar', 'calendar:calendar.event:delete',),
        doc_url="https://open.feishu.cn/document/server-docs/calendar-v4/calendar-event/delete.md",
    ),
    "get_calendar_v4_calendars_by_calendar_id_events_by_event_id": ApiSpec(
        title='获取日程',
        method="GET",
        path="/open-apis/calendar/v4/calendars/:calendar_id/events/:event_id",
        scopes=('calendar:calendar', 'calendar:calendar.event:read', 'calendar:calendar:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/calendar-v4/calendar-event/get.md",
    ),
    "patch_calendar_v4_calendars_by_calendar_id_events_by_event_id": ApiSpec(
        title='更新日程',
        method="PATCH",
        path="/open-apis/calendar/v4/calendars/:calendar_id/events/:event_id",
        scopes=('calendar:calendar', 'calendar:calendar.event:update',),
        doc_url="https://open.feishu.cn/document/server-docs/calendar-v4/calendar-event/patch.md",
    ),
    "get_calendar_v4_calendars_by_calendar_id_events_by_event_id_attendees": ApiSpec(
        title='获取日程参与人列表',
        method="GET",
        path="/open-apis/calendar/v4/calendars/:calendar_id/events/:event_id/attendees",
        scopes=('calendar:calendar', 'calendar:calendar.event:read', 'calendar:calendar:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/calendar-v4/calendar-event-attendee/list-2.md",
    ),
    "post_calendar_v4_calendars_by_calendar_id_events_by_event_id_attendees": ApiSpec(
        title='添加日程参与人',
        method="POST",
        path="/open-apis/calendar/v4/calendars/:calendar_id/events/:event_id/attendees",
        scopes=('calendar:calendar', 'calendar:calendar.event:update',),
        doc_url="https://open.feishu.cn/document/server-docs/calendar-v4/calendar-event-attendee/create.md",
    ),
    "get_calendar_v4_calendars_by_calendar_id_events_by_event_id_attendees_by_attendee_id_chat_members": ApiSpec(
        title='获取日程参与群成员列表',
        method="GET",
        path="/open-apis/calendar/v4/calendars/:calendar_id/events/:event_id/attendees/:attendee_id/chat_members",
        scopes=('calendar:calendar', 'calendar:calendar.event:read', 'calendar:calendar:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/calendar-v4/calendar-event-attendee/list.md",
    ),
    "post_calendar_v4_calendars_by_calendar_id_events_by_event_id_attendees_batch_delete": ApiSpec(
        title='删除日程参与人',
        method="POST",
        path="/open-apis/calendar/v4/calendars/:calendar_id/events/:event_id/attendees/batch_delete",
        scopes=('calendar:calendar', 'calendar:calendar.event:update',),
        doc_url="https://open.feishu.cn/document/server-docs/calendar-v4/calendar-event-attendee/batch_delete.md",
    ),
    "get_calendar_v4_calendars_by_calendar_id_events_by_event_id_instances": ApiSpec(
        title='获取重复日程实例',
        method="GET",
        path="/open-apis/calendar/v4/calendars/:calendar_id/events/:event_id/instances",
        scopes=('calendar:calendar', 'calendar:calendar.event:read', 'calendar:calendar:readonly',),
        doc_url="https://open.feishu.cn/document/calendar-v4/calendar-event/instances.md",
    ),
    "delete_calendar_v4_calendars_by_calendar_id_events_by_event_id_meeting_chat": ApiSpec(
        title='解绑会议群',
        method="DELETE",
        path="/open-apis/calendar/v4/calendars/:calendar_id/events/:event_id/meeting_chat",
        scopes=('calendar:calendar', 'calendar:calendar.event:update',),
        doc_url="https://open.feishu.cn/document/calendar-v4/calendar-event-meeting_chat/delete.md",
    ),
    "post_calendar_v4_calendars_by_calendar_id_events_by_event_id_meeting_chat": ApiSpec(
        title='创建会议群',
        method="POST",
        path="/open-apis/calendar/v4/calendars/:calendar_id/events/:event_id/meeting_chat",
        scopes=('calendar:calendar', 'calendar:calendar.event:update',),
        doc_url="https://open.feishu.cn/document/calendar-v4/calendar-event-meeting_chat/create.md",
    ),
    "post_calendar_v4_calendars_by_calendar_id_events_by_event_id_meeting_minute": ApiSpec(
        title='创建会议纪要',
        method="POST",
        path="/open-apis/calendar/v4/calendars/:calendar_id/events/:event_id/meeting_minute",
        scopes=('calendar:calendar', 'calendar:calendar.event:update',),
        doc_url="https://open.feishu.cn/document/calendar-v4/calendar-event-meeting_minute/create.md",
    ),
    "post_calendar_v4_calendars_by_calendar_id_events_by_event_id_reply": ApiSpec(
        title='回复日程',
        method="POST",
        path="/open-apis/calendar/v4/calendars/:calendar_id/events/:event_id/reply",
        scopes=('calendar:calendar', 'calendar:calendar.event:reply', 'calendar:calendar.event:writeonly',),
        doc_url="https://open.feishu.cn/document/calendar-v4/calendar-event/reply.md",
    ),
    "get_calendar_v4_calendars_by_calendar_id_events_instance_view": ApiSpec(
        title='查询日程视图',
        method="GET",
        path="/open-apis/calendar/v4/calendars/:calendar_id/events/instance_view",
        scopes=('calendar:calendar', 'calendar:calendar.event:read', 'calendar:calendar:readonly',),
        doc_url="https://open.feishu.cn/document/calendar-v4/calendar-event/instance_view.md",
    ),
    "post_calendar_v4_calendars_by_calendar_id_events_search": ApiSpec(
        title='搜索日程',
        method="POST",
        path="/open-apis/calendar/v4/calendars/:calendar_id/events/search",
        scopes=('calendar:calendar', 'calendar:calendar.event:read', 'calendar:calendar:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/calendar-v4/calendar-event/search.md",
    ),
    "post_calendar_v4_calendars_by_calendar_id_events_subscription": ApiSpec(
        title='订阅日程变更事件',
        method="POST",
        path="/open-apis/calendar/v4/calendars/:calendar_id/events/subscription",
        scopes=('calendar:calendar', 'calendar:calendar.event:read', 'calendar:calendar:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/calendar-v4/calendar-event/subscription.md",
    ),
    "post_calendar_v4_calendars_by_calendar_id_events_unsubscription": ApiSpec(
        title='取消订阅日程变更事件',
        method="POST",
        path="/open-apis/calendar/v4/calendars/:calendar_id/events/unsubscription",
        scopes=('calendar:calendar', 'calendar:calendar.event:read', 'calendar:calendar:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/calendar-v4/calendar-event/unsubscription.md",
    ),
    "post_calendar_v4_calendars_by_calendar_id_subscribe": ApiSpec(
        title='订阅日历',
        method="POST",
        path="/open-apis/calendar/v4/calendars/:calendar_id/subscribe",
        scopes=('calendar:calendar', 'calendar:calendar:subscribe',),
        doc_url="https://open.feishu.cn/document/server-docs/calendar-v4/calendar/subscribe.md",
    ),
    "post_calendar_v4_calendars_by_calendar_id_unsubscribe": ApiSpec(
        title='取消订阅日历',
        method="POST",
        path="/open-apis/calendar/v4/calendars/:calendar_id/unsubscribe",
        scopes=('calendar:calendar', 'calendar:calendar:subscribe',),
        doc_url="https://open.feishu.cn/document/server-docs/calendar-v4/calendar/unsubscribe.md",
    ),
    "post_calendar_v4_calendars_mget": ApiSpec(
        title='批量查询日历信息',
        method="POST",
        path="/open-apis/calendar/v4/calendars/mget",
        scopes=('calendar:calendar:read', 'calendar:calendar:readonly',),
        doc_url="https://open.feishu.cn/document/calendar-v4/calendar/mget-3.md",
    ),
    "post_calendar_v4_calendars_primary": ApiSpec(
        title='查询主日历信息',
        method="POST",
        path="/open-apis/calendar/v4/calendars/primary",
        scopes=('calendar:calendar:read', 'calendar:calendar:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/calendar-v4/calendar/primary.md",
    ),
    "post_calendar_v4_calendars_primarys": ApiSpec(
        title='批量获取主日历信息',
        method="POST",
        path="/open-apis/calendar/v4/calendars/primarys",
        scopes=('calendar:calendar:read', 'calendar:calendar:readonly',),
        doc_url="https://open.feishu.cn/document/calendar-v4/calendar/primarys.md",
    ),
    "post_calendar_v4_calendars_search": ApiSpec(
        title='搜索日历',
        method="POST",
        path="/open-apis/calendar/v4/calendars/search",
        scopes=('calendar:calendar', 'calendar:calendar:read', 'calendar:calendar:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/calendar-v4/calendar/search.md",
    ),
    "post_calendar_v4_calendars_subscription": ApiSpec(
        title='订阅日历变更事件',
        method="POST",
        path="/open-apis/calendar/v4/calendars/subscription",
        scopes=('calendar:calendar', 'calendar:calendar:read', 'calendar:calendar:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/calendar-v4/calendar/subscription.md",
    ),
    "post_calendar_v4_calendars_unsubscription": ApiSpec(
        title='取消订阅日历变更事件',
        method="POST",
        path="/open-apis/calendar/v4/calendars/unsubscription",
        scopes=('calendar:calendar', 'calendar:calendar:read', 'calendar:calendar:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/calendar-v4/calendar/unsubscription.md",
    ),
    "post_calendar_v4_exchange_bindings": ApiSpec(
        title='将 Exchange 账户绑定到飞书账户',
        method="POST",
        path="/open-apis/calendar/v4/exchange_bindings",
        scopes=('calendar:calendar', 'calendar:calendar:readonly', 'calendar:exchange.bindings:create',),
        doc_url="https://open.feishu.cn/document/server-docs/calendar-v4/exchange_binding/create.md",
    ),
    "delete_calendar_v4_exchange_bindings_by_exchange_binding_id": ApiSpec(
        title='解除 Exchange 账户绑定',
        method="DELETE",
        path="/open-apis/calendar/v4/exchange_bindings/:exchange_binding_id",
        scopes=('calendar:calendar', 'calendar:exchange.bindings:delete',),
        doc_url="https://open.feishu.cn/document/server-docs/calendar-v4/exchange_binding/delete.md",
    ),
    "get_calendar_v4_exchange_bindings_by_exchange_binding_id": ApiSpec(
        title='查询 Exchange 账户的绑定状态',
        method="GET",
        path="/open-apis/calendar/v4/exchange_bindings/:exchange_binding_id",
        scopes=('calendar:calendar:readonly', 'calendar:exchange.bindings:read',),
        doc_url="https://open.feishu.cn/document/server-docs/calendar-v4/exchange_binding/get.md",
    ),
    "post_calendar_v4_freebusy_batch": ApiSpec(
        title='批量查询主日历日程忙闲信息',
        method="POST",
        path="/open-apis/calendar/v4/freebusy/batch",
        scopes=('calendar:calendar', 'calendar:calendar.free_busy:read', 'calendar:calendar:readonly',),
        doc_url="https://open.feishu.cn/document/calendar-v4/calendar/batch.md",
    ),
    "post_calendar_v4_freebusy_list": ApiSpec(
        title='查询主日历日程忙闲信息',
        method="POST",
        path="/open-apis/calendar/v4/freebusy/list",
        scopes=('calendar:calendar', 'calendar:calendar.free_busy:read', 'calendar:calendar:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/calendar-v4/calendar/list.md",
    ),
    "post_calendar_v4_settings_generate_caldav_conf": ApiSpec(
        title='生成 CalDAV 配置',
        method="POST",
        path="/open-apis/calendar/v4/settings/generate_caldav_conf",
        scopes=('calendar:calendar', 'calendar:settings.caldav:create',),
        doc_url="https://open.feishu.cn/document/server-docs/calendar-v4/setting/generate_caldav_conf.md",
    ),
    "post_calendar_v4_timeoff_events": ApiSpec(
        title='创建请假日程',
        method="POST",
        path="/open-apis/calendar/v4/timeoff_events",
        scopes=('calendar:time_off:create', 'calendar:timeoff',),
        doc_url="https://open.feishu.cn/document/server-docs/calendar-v4/timeoff_event/create.md",
    ),
    "delete_calendar_v4_timeoff_events_by_timeoff_event_id": ApiSpec(
        title='删除请假日程',
        method="DELETE",
        path="/open-apis/calendar/v4/timeoff_events/:timeoff_event_id",
        scopes=('calendar:time_off:delete', 'calendar:timeoff',),
        doc_url="https://open.feishu.cn/document/server-docs/calendar-v4/timeoff_event/delete.md",
    ),
    "get_meeting_room_freebusy_batch_get": ApiSpec(
        title='查询会议室忙闲',
        method="GET",
        path="/open-apis/meeting_room/freebusy/batch_get",
        scopes=('calendar:room:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/calendar-v4/meeting-room-event/query-room-availability.md",
    ),
    "post_meeting_room_instance_reply": ApiSpec(
        title='回复会议室日程实例',
        method="POST",
        path="/open-apis/meeting_room/instance/reply",
        scopes=('calendar:room:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/calendar-v4/meeting-room-event/reply-meeting-room-event-instance.md",
    ),
    "post_meeting_room_summary_batch_get": ApiSpec(
        title='查询会议室日程主题和会议详情',
        method="POST",
        path="/open-apis/meeting_room/summary/batch_get",
        scopes=('calendar:room',),
        doc_url="https://open.feishu.cn/document/server-docs/calendar-v4/meeting-room-event/.md",
    ),
}


class CalendarEndpoints(EndpointGroup):
    module = "日历"
    api_index = API_INDEX

    def get_calendar_v4_calendars(self, *, path_params=None, query=None, body=None):
        """查询日历列表 · GET /open-apis/calendar/v4/calendars"""
        return self._call("get_calendar_v4_calendars", path_params=path_params, query=query, body=body)

    def post_calendar_v4_calendars(self, *, path_params=None, query=None, body=None):
        """创建共享日历 · POST /open-apis/calendar/v4/calendars"""
        return self._call("post_calendar_v4_calendars", path_params=path_params, query=query, body=body)

    def delete_calendar_v4_calendars_by_calendar_id(self, *, path_params=None, query=None, body=None):
        """删除共享日历 · DELETE /open-apis/calendar/v4/calendars/:calendar_id"""
        return self._call("delete_calendar_v4_calendars_by_calendar_id", path_params=path_params, query=query, body=body)

    def get_calendar_v4_calendars_by_calendar_id(self, *, path_params=None, query=None, body=None):
        """查询日历信息 · GET /open-apis/calendar/v4/calendars/:calendar_id"""
        return self._call("get_calendar_v4_calendars_by_calendar_id", path_params=path_params, query=query, body=body)

    def patch_calendar_v4_calendars_by_calendar_id(self, *, path_params=None, query=None, body=None):
        """更新日历信息 · PATCH /open-apis/calendar/v4/calendars/:calendar_id"""
        return self._call("patch_calendar_v4_calendars_by_calendar_id", path_params=path_params, query=query, body=body)

    def get_calendar_v4_calendars_by_calendar_id_acls(self, *, path_params=None, query=None, body=None):
        """获取访问控制列表 · GET /open-apis/calendar/v4/calendars/:calendar_id/acls"""
        return self._call("get_calendar_v4_calendars_by_calendar_id_acls", path_params=path_params, query=query, body=body)

    def post_calendar_v4_calendars_by_calendar_id_acls(self, *, path_params=None, query=None, body=None):
        """创建访问控制 · POST /open-apis/calendar/v4/calendars/:calendar_id/acls"""
        return self._call("post_calendar_v4_calendars_by_calendar_id_acls", path_params=path_params, query=query, body=body)

    def delete_calendar_v4_calendars_by_calendar_id_acls_by_acl_id(self, *, path_params=None, query=None, body=None):
        """删除访问控制 · DELETE /open-apis/calendar/v4/calendars/:calendar_id/acls/:acl_id"""
        return self._call("delete_calendar_v4_calendars_by_calendar_id_acls_by_acl_id", path_params=path_params, query=query, body=body)

    def post_calendar_v4_calendars_by_calendar_id_acls_subscription(self, *, path_params=None, query=None, body=None):
        """订阅日历访问控制变更事件 · POST /open-apis/calendar/v4/calendars/:calendar_id/acls/subscription"""
        return self._call("post_calendar_v4_calendars_by_calendar_id_acls_subscription", path_params=path_params, query=query, body=body)

    def post_calendar_v4_calendars_by_calendar_id_acls_unsubscription(self, *, path_params=None, query=None, body=None):
        """取消订阅日历访问控制变更事件 · POST /open-apis/calendar/v4/calendars/:calendar_id/acls/unsubscription"""
        return self._call("post_calendar_v4_calendars_by_calendar_id_acls_unsubscription", path_params=path_params, query=query, body=body)

    def get_calendar_v4_calendars_by_calendar_id_events(self, *, path_params=None, query=None, body=None):
        """获取日程列表 · GET /open-apis/calendar/v4/calendars/:calendar_id/events"""
        return self._call("get_calendar_v4_calendars_by_calendar_id_events", path_params=path_params, query=query, body=body)

    def post_calendar_v4_calendars_by_calendar_id_events(self, *, path_params=None, query=None, body=None):
        """创建日程 · POST /open-apis/calendar/v4/calendars/:calendar_id/events"""
        return self._call("post_calendar_v4_calendars_by_calendar_id_events", path_params=path_params, query=query, body=body)

    def delete_calendar_v4_calendars_by_calendar_id_events_by_event_id(self, *, path_params=None, query=None, body=None):
        """删除日程 · DELETE /open-apis/calendar/v4/calendars/:calendar_id/events/:event_id"""
        return self._call("delete_calendar_v4_calendars_by_calendar_id_events_by_event_id", path_params=path_params, query=query, body=body)

    def get_calendar_v4_calendars_by_calendar_id_events_by_event_id(self, *, path_params=None, query=None, body=None):
        """获取日程 · GET /open-apis/calendar/v4/calendars/:calendar_id/events/:event_id"""
        return self._call("get_calendar_v4_calendars_by_calendar_id_events_by_event_id", path_params=path_params, query=query, body=body)

    def patch_calendar_v4_calendars_by_calendar_id_events_by_event_id(self, *, path_params=None, query=None, body=None):
        """更新日程 · PATCH /open-apis/calendar/v4/calendars/:calendar_id/events/:event_id"""
        return self._call("patch_calendar_v4_calendars_by_calendar_id_events_by_event_id", path_params=path_params, query=query, body=body)

    def get_calendar_v4_calendars_by_calendar_id_events_by_event_id_attendees(self, *, path_params=None, query=None, body=None):
        """获取日程参与人列表 · GET /open-apis/calendar/v4/calendars/:calendar_id/events/:event_id/attendees"""
        return self._call("get_calendar_v4_calendars_by_calendar_id_events_by_event_id_attendees", path_params=path_params, query=query, body=body)

    def post_calendar_v4_calendars_by_calendar_id_events_by_event_id_attendees(self, *, path_params=None, query=None, body=None):
        """添加日程参与人 · POST /open-apis/calendar/v4/calendars/:calendar_id/events/:event_id/attendees"""
        return self._call("post_calendar_v4_calendars_by_calendar_id_events_by_event_id_attendees", path_params=path_params, query=query, body=body)

    def get_calendar_v4_calendars_by_calendar_id_events_by_event_id_attendees_by_attendee_id_chat_members(self, *, path_params=None, query=None, body=None):
        """获取日程参与群成员列表 · GET /open-apis/calendar/v4/calendars/:calendar_id/events/:event_id/attendees/:attendee_id/chat_members"""
        return self._call("get_calendar_v4_calendars_by_calendar_id_events_by_event_id_attendees_by_attendee_id_chat_members", path_params=path_params, query=query, body=body)

    def post_calendar_v4_calendars_by_calendar_id_events_by_event_id_attendees_batch_delete(self, *, path_params=None, query=None, body=None):
        """删除日程参与人 · POST /open-apis/calendar/v4/calendars/:calendar_id/events/:event_id/attendees/batch_delete"""
        return self._call("post_calendar_v4_calendars_by_calendar_id_events_by_event_id_attendees_batch_delete", path_params=path_params, query=query, body=body)

    def get_calendar_v4_calendars_by_calendar_id_events_by_event_id_instances(self, *, path_params=None, query=None, body=None):
        """获取重复日程实例 · GET /open-apis/calendar/v4/calendars/:calendar_id/events/:event_id/instances"""
        return self._call("get_calendar_v4_calendars_by_calendar_id_events_by_event_id_instances", path_params=path_params, query=query, body=body)

    def delete_calendar_v4_calendars_by_calendar_id_events_by_event_id_meeting_chat(self, *, path_params=None, query=None, body=None):
        """解绑会议群 · DELETE /open-apis/calendar/v4/calendars/:calendar_id/events/:event_id/meeting_chat"""
        return self._call("delete_calendar_v4_calendars_by_calendar_id_events_by_event_id_meeting_chat", path_params=path_params, query=query, body=body)

    def post_calendar_v4_calendars_by_calendar_id_events_by_event_id_meeting_chat(self, *, path_params=None, query=None, body=None):
        """创建会议群 · POST /open-apis/calendar/v4/calendars/:calendar_id/events/:event_id/meeting_chat"""
        return self._call("post_calendar_v4_calendars_by_calendar_id_events_by_event_id_meeting_chat", path_params=path_params, query=query, body=body)

    def post_calendar_v4_calendars_by_calendar_id_events_by_event_id_meeting_minute(self, *, path_params=None, query=None, body=None):
        """创建会议纪要 · POST /open-apis/calendar/v4/calendars/:calendar_id/events/:event_id/meeting_minute"""
        return self._call("post_calendar_v4_calendars_by_calendar_id_events_by_event_id_meeting_minute", path_params=path_params, query=query, body=body)

    def post_calendar_v4_calendars_by_calendar_id_events_by_event_id_reply(self, *, path_params=None, query=None, body=None):
        """回复日程 · POST /open-apis/calendar/v4/calendars/:calendar_id/events/:event_id/reply"""
        return self._call("post_calendar_v4_calendars_by_calendar_id_events_by_event_id_reply", path_params=path_params, query=query, body=body)

    def get_calendar_v4_calendars_by_calendar_id_events_instance_view(self, *, path_params=None, query=None, body=None):
        """查询日程视图 · GET /open-apis/calendar/v4/calendars/:calendar_id/events/instance_view"""
        return self._call("get_calendar_v4_calendars_by_calendar_id_events_instance_view", path_params=path_params, query=query, body=body)

    def post_calendar_v4_calendars_by_calendar_id_events_search(self, *, path_params=None, query=None, body=None):
        """搜索日程 · POST /open-apis/calendar/v4/calendars/:calendar_id/events/search"""
        return self._call("post_calendar_v4_calendars_by_calendar_id_events_search", path_params=path_params, query=query, body=body)

    def post_calendar_v4_calendars_by_calendar_id_events_subscription(self, *, path_params=None, query=None, body=None):
        """订阅日程变更事件 · POST /open-apis/calendar/v4/calendars/:calendar_id/events/subscription"""
        return self._call("post_calendar_v4_calendars_by_calendar_id_events_subscription", path_params=path_params, query=query, body=body)

    def post_calendar_v4_calendars_by_calendar_id_events_unsubscription(self, *, path_params=None, query=None, body=None):
        """取消订阅日程变更事件 · POST /open-apis/calendar/v4/calendars/:calendar_id/events/unsubscription"""
        return self._call("post_calendar_v4_calendars_by_calendar_id_events_unsubscription", path_params=path_params, query=query, body=body)

    def post_calendar_v4_calendars_by_calendar_id_subscribe(self, *, path_params=None, query=None, body=None):
        """订阅日历 · POST /open-apis/calendar/v4/calendars/:calendar_id/subscribe"""
        return self._call("post_calendar_v4_calendars_by_calendar_id_subscribe", path_params=path_params, query=query, body=body)

    def post_calendar_v4_calendars_by_calendar_id_unsubscribe(self, *, path_params=None, query=None, body=None):
        """取消订阅日历 · POST /open-apis/calendar/v4/calendars/:calendar_id/unsubscribe"""
        return self._call("post_calendar_v4_calendars_by_calendar_id_unsubscribe", path_params=path_params, query=query, body=body)

    def post_calendar_v4_calendars_mget(self, *, path_params=None, query=None, body=None):
        """批量查询日历信息 · POST /open-apis/calendar/v4/calendars/mget"""
        return self._call("post_calendar_v4_calendars_mget", path_params=path_params, query=query, body=body)

    def post_calendar_v4_calendars_primary(self, *, path_params=None, query=None, body=None):
        """查询主日历信息 · POST /open-apis/calendar/v4/calendars/primary"""
        return self._call("post_calendar_v4_calendars_primary", path_params=path_params, query=query, body=body)

    def post_calendar_v4_calendars_primarys(self, *, path_params=None, query=None, body=None):
        """批量获取主日历信息 · POST /open-apis/calendar/v4/calendars/primarys"""
        return self._call("post_calendar_v4_calendars_primarys", path_params=path_params, query=query, body=body)

    def post_calendar_v4_calendars_search(self, *, path_params=None, query=None, body=None):
        """搜索日历 · POST /open-apis/calendar/v4/calendars/search"""
        return self._call("post_calendar_v4_calendars_search", path_params=path_params, query=query, body=body)

    def post_calendar_v4_calendars_subscription(self, *, path_params=None, query=None, body=None):
        """订阅日历变更事件 · POST /open-apis/calendar/v4/calendars/subscription"""
        return self._call("post_calendar_v4_calendars_subscription", path_params=path_params, query=query, body=body)

    def post_calendar_v4_calendars_unsubscription(self, *, path_params=None, query=None, body=None):
        """取消订阅日历变更事件 · POST /open-apis/calendar/v4/calendars/unsubscription"""
        return self._call("post_calendar_v4_calendars_unsubscription", path_params=path_params, query=query, body=body)

    def post_calendar_v4_exchange_bindings(self, *, path_params=None, query=None, body=None):
        """将 Exchange 账户绑定到飞书账户 · POST /open-apis/calendar/v4/exchange_bindings"""
        return self._call("post_calendar_v4_exchange_bindings", path_params=path_params, query=query, body=body)

    def delete_calendar_v4_exchange_bindings_by_exchange_binding_id(self, *, path_params=None, query=None, body=None):
        """解除 Exchange 账户绑定 · DELETE /open-apis/calendar/v4/exchange_bindings/:exchange_binding_id"""
        return self._call("delete_calendar_v4_exchange_bindings_by_exchange_binding_id", path_params=path_params, query=query, body=body)

    def get_calendar_v4_exchange_bindings_by_exchange_binding_id(self, *, path_params=None, query=None, body=None):
        """查询 Exchange 账户的绑定状态 · GET /open-apis/calendar/v4/exchange_bindings/:exchange_binding_id"""
        return self._call("get_calendar_v4_exchange_bindings_by_exchange_binding_id", path_params=path_params, query=query, body=body)

    def post_calendar_v4_freebusy_batch(self, *, path_params=None, query=None, body=None):
        """批量查询主日历日程忙闲信息 · POST /open-apis/calendar/v4/freebusy/batch"""
        return self._call("post_calendar_v4_freebusy_batch", path_params=path_params, query=query, body=body)

    def post_calendar_v4_freebusy_list(self, *, path_params=None, query=None, body=None):
        """查询主日历日程忙闲信息 · POST /open-apis/calendar/v4/freebusy/list"""
        return self._call("post_calendar_v4_freebusy_list", path_params=path_params, query=query, body=body)

    def post_calendar_v4_settings_generate_caldav_conf(self, *, path_params=None, query=None, body=None):
        """生成 CalDAV 配置 · POST /open-apis/calendar/v4/settings/generate_caldav_conf"""
        return self._call("post_calendar_v4_settings_generate_caldav_conf", path_params=path_params, query=query, body=body)

    def post_calendar_v4_timeoff_events(self, *, path_params=None, query=None, body=None):
        """创建请假日程 · POST /open-apis/calendar/v4/timeoff_events"""
        return self._call("post_calendar_v4_timeoff_events", path_params=path_params, query=query, body=body)

    def delete_calendar_v4_timeoff_events_by_timeoff_event_id(self, *, path_params=None, query=None, body=None):
        """删除请假日程 · DELETE /open-apis/calendar/v4/timeoff_events/:timeoff_event_id"""
        return self._call("delete_calendar_v4_timeoff_events_by_timeoff_event_id", path_params=path_params, query=query, body=body)

    def get_meeting_room_freebusy_batch_get(self, *, path_params=None, query=None, body=None):
        """查询会议室忙闲 · GET /open-apis/meeting_room/freebusy/batch_get"""
        return self._call("get_meeting_room_freebusy_batch_get", path_params=path_params, query=query, body=body)

    def post_meeting_room_instance_reply(self, *, path_params=None, query=None, body=None):
        """回复会议室日程实例 · POST /open-apis/meeting_room/instance/reply"""
        return self._call("post_meeting_room_instance_reply", path_params=path_params, query=query, body=body)

    def post_meeting_room_summary_batch_get(self, *, path_params=None, query=None, body=None):
        """查询会议室日程主题和会议详情 · POST /open-apis/meeting_room/summary/batch_get"""
        return self._call("post_meeting_room_summary_batch_get", path_params=path_params, query=query, body=body)
