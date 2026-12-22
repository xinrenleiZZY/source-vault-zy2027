"""飞书 · 服务台 API 端点（自动生成，勿手工修改）。

来源：https://open.feishu.cn/document/server-docs/api-call-guide/server-api-list
"""

from __future__ import annotations

from ._base import ApiSpec, EndpointGroup


API_INDEX: dict[str, ApiSpec] = {
    "get_helpdesk_v1_agent_emails": ApiSpec(
        title='获取客服邮箱',
        method="GET",
        path="/open-apis/helpdesk/v1/agent_emails",
        scopes=('helpdesk:all:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/helpdesk-v1/agent-function/agent/agent_email.md",
    ),
    "get_helpdesk_v1_agent_schedules": ApiSpec(
        title='查询全部客服工作日程',
        method="GET",
        path="/open-apis/helpdesk/v1/agent_schedules",
        scopes=('helpdesk:all:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/helpdesk-v1/agent-function/agent-schedules/list.md",
    ),
    "post_helpdesk_v1_agent_schedules": ApiSpec(
        title='创建客服工作日程',
        method="POST",
        path="/open-apis/helpdesk/v1/agent_schedules",
        scopes=('helpdesk:all',),
        doc_url="https://open.feishu.cn/document/server-docs/helpdesk-v1/agent-function/agent-schedules/create.md",
    ),
    "get_helpdesk_v1_agent_skill_rules": ApiSpec(
        title='获取客服技能列表',
        method="GET",
        path="/open-apis/helpdesk/v1/agent_skill_rules",
        scopes=('helpdesk:all:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/helpdesk-v1/agent-function/agent_skill_rule/list.md",
    ),
    "get_helpdesk_v1_agent_skills": ApiSpec(
        title='查询全部客服技能',
        method="GET",
        path="/open-apis/helpdesk/v1/agent_skills",
        scopes=('helpdesk:all:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/helpdesk-v1/agent-function/agent_skill/list.md",
    ),
    "post_helpdesk_v1_agent_skills": ApiSpec(
        title='创建客服技能',
        method="POST",
        path="/open-apis/helpdesk/v1/agent_skills",
        scopes=('helpdesk:all',),
        doc_url="https://open.feishu.cn/document/server-docs/helpdesk-v1/agent-function/agent_skill/create.md",
    ),
    "delete_helpdesk_v1_agent_skills_by_agent_skill_id": ApiSpec(
        title='删除客服技能',
        method="DELETE",
        path="/open-apis/helpdesk/v1/agent_skills/:agent_skill_id",
        scopes=('helpdesk:all',),
        doc_url="https://open.feishu.cn/document/server-docs/helpdesk-v1/agent-function/agent_skill/delete.md",
    ),
    "get_helpdesk_v1_agent_skills_by_agent_skill_id": ApiSpec(
        title='查询指定客服技能',
        method="GET",
        path="/open-apis/helpdesk/v1/agent_skills/:agent_skill_id",
        scopes=('helpdesk:all:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/helpdesk-v1/agent-function/agent_skill/get.md",
    ),
    "patch_helpdesk_v1_agent_skills_by_agent_skill_id": ApiSpec(
        title='更新客服技能',
        method="PATCH",
        path="/open-apis/helpdesk/v1/agent_skills/:agent_skill_id",
        scopes=('helpdesk:all',),
        doc_url="https://open.feishu.cn/document/server-docs/helpdesk-v1/agent-function/agent_skill/patch.md",
    ),
    "patch_helpdesk_v1_agents_by_agent_id": ApiSpec(
        title='更新客服信息',
        method="PATCH",
        path="/open-apis/helpdesk/v1/agents/:agent_id",
        scopes=('helpdesk:all',),
        doc_url="https://open.feishu.cn/document/server-docs/helpdesk-v1/agent-function/agent/patch.md",
    ),
    "delete_helpdesk_v1_agents_by_agent_id_schedules": ApiSpec(
        title='删除客服工作日程',
        method="DELETE",
        path="/open-apis/helpdesk/v1/agents/:agent_id/schedules",
        scopes=('helpdesk:all',),
        doc_url="https://open.feishu.cn/document/server-docs/helpdesk-v1/agent-function/agent-schedules/delete.md",
    ),
    "get_helpdesk_v1_agents_by_agent_id_schedules": ApiSpec(
        title='查询指定客服工作日程',
        method="GET",
        path="/open-apis/helpdesk/v1/agents/:agent_id/schedules",
        scopes=('helpdesk:all:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/helpdesk-v1/agent-function/agent-schedules/get.md",
    ),
    "patch_helpdesk_v1_agents_by_agent_id_schedules": ApiSpec(
        title='更新客服工作日程',
        method="PATCH",
        path="/open-apis/helpdesk/v1/agents/:agent_id/schedules",
        scopes=('helpdesk:all',),
        doc_url="https://open.feishu.cn/document/server-docs/helpdesk-v1/agent-function/agent-schedules/patch.md",
    ),
    "get_helpdesk_v1_categories": ApiSpec(
        title='获取全部知识库分类',
        method="GET",
        path="/open-apis/helpdesk/v1/categories",
        scopes=(),
        doc_url="https://open.feishu.cn/document/server-docs/helpdesk-v1/faq-management/category/list-categories.md",
    ),
    "post_helpdesk_v1_categories": ApiSpec(
        title='创建知识库分类',
        method="POST",
        path="/open-apis/helpdesk/v1/categories",
        scopes=('helpdesk:all',),
        doc_url="https://open.feishu.cn/document/server-docs/helpdesk-v1/faq-management/category/create.md",
    ),
    "delete_helpdesk_v1_categories_by_id": ApiSpec(
        title='删除知识库分类详情',
        method="DELETE",
        path="/open-apis/helpdesk/v1/categories/:id",
        scopes=('helpdesk:all',),
        doc_url="https://open.feishu.cn/document/server-docs/helpdesk-v1/faq-management/category/delete.md",
    ),
    "get_helpdesk_v1_categories_by_id": ApiSpec(
        title='获取知识库分类',
        method="GET",
        path="/open-apis/helpdesk/v1/categories/:id",
        scopes=('helpdesk:all:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/helpdesk-v1/faq-management/category/get.md",
    ),
    "patch_helpdesk_v1_categories_by_id": ApiSpec(
        title='更新知识库分类详情',
        method="PATCH",
        path="/open-apis/helpdesk/v1/categories/:id",
        scopes=('helpdesk:all',),
        doc_url="https://open.feishu.cn/document/server-docs/helpdesk-v1/faq-management/category/patch.md",
    ),
    "get_helpdesk_v1_customized_fields": ApiSpec(
        title='获取服务台自定义字段',
        method="GET",
        path="/open-apis/helpdesk/v1/customized_fields",
        scopes=('helpdesk:all:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/helpdesk-v1/ticket-management/ticket/customized_fields.md",
    ),
    "post_helpdesk_v1_events_subscribe": ApiSpec(
        title='订阅服务台事件',
        method="POST",
        path="/open-apis/helpdesk/v1/events/subscribe",
        scopes=('helpdesk:all:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/helpdesk-v1/event/subscribe.md",
    ),
    "post_helpdesk_v1_events_unsubscribe": ApiSpec(
        title='取消订阅服务台事件',
        method="POST",
        path="/open-apis/helpdesk/v1/events/unsubscribe",
        scopes=('helpdesk:all:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/helpdesk-v1/event/unsubscribe.md",
    ),
    "get_helpdesk_v1_faqs": ApiSpec(
        title='获取全部知识库详情',
        method="GET",
        path="/open-apis/helpdesk/v1/faqs",
        scopes=('helpdesk:all:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/helpdesk-v1/faq-management/faq/list.md",
    ),
    "post_helpdesk_v1_faqs": ApiSpec(
        title='创建知识库',
        method="POST",
        path="/open-apis/helpdesk/v1/faqs",
        scopes=('helpdesk:all',),
        doc_url="https://open.feishu.cn/document/server-docs/helpdesk-v1/faq-management/faq/create.md",
    ),
    "delete_helpdesk_v1_faqs_by_id": ApiSpec(
        title='删除知识库',
        method="DELETE",
        path="/open-apis/helpdesk/v1/faqs/:id",
        scopes=('helpdesk:all',),
        doc_url="https://open.feishu.cn/document/server-docs/helpdesk-v1/faq-management/faq/delete.md",
    ),
    "get_helpdesk_v1_faqs_by_id": ApiSpec(
        title='获取指定知识库详情',
        method="GET",
        path="/open-apis/helpdesk/v1/faqs/:id",
        scopes=('helpdesk:all:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/helpdesk-v1/faq-management/faq/get.md",
    ),
    "patch_helpdesk_v1_faqs_by_id": ApiSpec(
        title='修改知识库',
        method="PATCH",
        path="/open-apis/helpdesk/v1/faqs/:id",
        scopes=('helpdesk:all',),
        doc_url="https://open.feishu.cn/document/server-docs/helpdesk-v1/faq-management/faq/patch.md",
    ),
    "get_helpdesk_v1_faqs_by_id_image_by_image_key": ApiSpec(
        title='获取知识库图像',
        method="GET",
        path="/open-apis/helpdesk/v1/faqs/:id/image/:image_key",
        scopes=('helpdesk:all:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/helpdesk-v1/faq-management/faq/faq_image.md",
    ),
    "get_helpdesk_v1_faqs_search": ApiSpec(
        title='搜索知识库',
        method="GET",
        path="/open-apis/helpdesk/v1/faqs/search",
        scopes=('helpdesk:all:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/helpdesk-v1/faq-management/faq/search.md",
    ),
    "post_helpdesk_v1_message": ApiSpec(
        title='服务台机器人向工单绑定的群内发送消息',
        method="POST",
        path="/open-apis/helpdesk/v1/message",
        scopes=('helpdesk:all',),
        doc_url="https://open.feishu.cn/document/server-docs/helpdesk-v1/ticket-management/ticket-message/create-2.md",
    ),
    "post_helpdesk_v1_notifications": ApiSpec(
        title='创建推送',
        method="POST",
        path="/open-apis/helpdesk/v1/notifications",
        scopes=('helpdesk:all',),
        doc_url="https://open.feishu.cn/document/server-docs/helpdesk-v1/notification/create.md",
    ),
    "get_helpdesk_v1_notifications_by_notification_id": ApiSpec(
        title='查询推送',
        method="GET",
        path="/open-apis/helpdesk/v1/notifications/:notification_id",
        scopes=('helpdesk:all:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/helpdesk-v1/notification/get.md",
    ),
    "patch_helpdesk_v1_notifications_by_notification_id": ApiSpec(
        title='更新推送',
        method="PATCH",
        path="/open-apis/helpdesk/v1/notifications/:notification_id",
        scopes=('helpdesk:all',),
        doc_url="https://open.feishu.cn/document/server-docs/helpdesk-v1/notification/patch.md",
    ),
    "post_helpdesk_v1_notifications_by_notification_id_cancel_approve": ApiSpec(
        title='取消审核',
        method="POST",
        path="/open-apis/helpdesk/v1/notifications/:notification_id/cancel_approve",
        scopes=('helpdesk:all',),
        doc_url="https://open.feishu.cn/document/server-docs/helpdesk-v1/notification/cancel_approve.md",
    ),
    "post_helpdesk_v1_notifications_by_notification_id_cancel_send": ApiSpec(
        title='取消推送',
        method="POST",
        path="/open-apis/helpdesk/v1/notifications/:notification_id/cancel_send",
        scopes=('helpdesk:all',),
        doc_url="https://open.feishu.cn/document/server-docs/helpdesk-v1/notification/cancel_send.md",
    ),
    "post_helpdesk_v1_notifications_by_notification_id_execute_send": ApiSpec(
        title='执行推送',
        method="POST",
        path="/open-apis/helpdesk/v1/notifications/:notification_id/execute_send",
        scopes=('helpdesk:all',),
        doc_url="https://open.feishu.cn/document/server-docs/helpdesk-v1/notification/execute_send.md",
    ),
    "post_helpdesk_v1_notifications_by_notification_id_preview": ApiSpec(
        title='预览推送',
        method="POST",
        path="/open-apis/helpdesk/v1/notifications/:notification_id/preview",
        scopes=('helpdesk:all:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/helpdesk-v1/notification/preview.md",
    ),
    "post_helpdesk_v1_notifications_by_notification_id_submit_approve": ApiSpec(
        title='提交审核',
        method="POST",
        path="/open-apis/helpdesk/v1/notifications/:notification_id/submit_approve",
        scopes=('helpdesk:all',),
        doc_url="https://open.feishu.cn/document/server-docs/helpdesk-v1/notification/submit_approve.md",
    ),
    "post_helpdesk_v1_start_service": ApiSpec(
        title='创建服务台对话',
        method="POST",
        path="/open-apis/helpdesk/v1/start_service",
        scopes=('helpdesk:helpdesk:access',),
        doc_url="https://open.feishu.cn/document/server-docs/helpdesk-v1/ticket-management/ticket/start_service.md",
    ),
    "get_helpdesk_v1_ticket_customized_fields": ApiSpec(
        title='获取全部工单自定义字段',
        method="GET",
        path="/open-apis/helpdesk/v1/ticket_customized_fields",
        scopes=('helpdesk:all:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/helpdesk-v1/ticket-management/ticket_customized_field/list-ticket-customized-fields.md",
    ),
    "post_helpdesk_v1_ticket_customized_fields": ApiSpec(
        title='创建工单自定义字段',
        method="POST",
        path="/open-apis/helpdesk/v1/ticket_customized_fields",
        scopes=('helpdesk:all',),
        doc_url="https://open.feishu.cn/document/server-docs/helpdesk-v1/ticket-management/ticket_customized_field/create-ticket-customized-field.md",
    ),
    "delete_helpdesk_v1_ticket_customized_fields_by_ticket_customized_field_id": ApiSpec(
        title='删除工单自定义字段',
        method="DELETE",
        path="/open-apis/helpdesk/v1/ticket_customized_fields/:ticket_customized_field_id",
        scopes=('helpdesk:all',),
        doc_url="https://open.feishu.cn/document/server-docs/helpdesk-v1/ticket-management/ticket_customized_field/delete.md",
    ),
    "get_helpdesk_v1_ticket_customized_fields_by_ticket_customized_field_id": ApiSpec(
        title='获取指定工单自定义字段',
        method="GET",
        path="/open-apis/helpdesk/v1/ticket_customized_fields/:ticket_customized_field_id",
        scopes=('helpdesk:all:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/helpdesk-v1/ticket-management/ticket_customized_field/get-ticket-customized-field.md",
    ),
    "patch_helpdesk_v1_ticket_customized_fields_by_ticket_customized_field_id": ApiSpec(
        title='更新工单自定义字段',
        method="PATCH",
        path="/open-apis/helpdesk/v1/ticket_customized_fields/:ticket_customized_field_id",
        scopes=('helpdesk:all',),
        doc_url="https://open.feishu.cn/document/server-docs/helpdesk-v1/ticket-management/ticket_customized_field/update-ticket-customized-field.md",
    ),
    "get_helpdesk_v1_ticket_images": ApiSpec(
        title='获取工单内图像',
        method="GET",
        path="/open-apis/helpdesk/v1/ticket_images",
        scopes=('helpdesk:all:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/helpdesk-v1/ticket-management/ticket/ticket_image.md",
    ),
    "get_helpdesk_v1_tickets": ApiSpec(
        title='查询全部工单详情',
        method="GET",
        path="/open-apis/helpdesk/v1/tickets",
        scopes=('helpdesk:all:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/helpdesk-v1/ticket-management/ticket/list.md",
    ),
    "get_helpdesk_v1_tickets_by_ticket_id": ApiSpec(
        title='查询指定工单详情',
        method="GET",
        path="/open-apis/helpdesk/v1/tickets/:ticket_id",
        scopes=('helpdesk:all:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/helpdesk-v1/ticket-management/ticket/get.md",
    ),
    "put_helpdesk_v1_tickets_by_ticket_id": ApiSpec(
        title='更新工单详情',
        method="PUT",
        path="/open-apis/helpdesk/v1/tickets/:ticket_id",
        scopes=('helpdesk:all',),
        doc_url="https://open.feishu.cn/document/server-docs/helpdesk-v1/ticket-management/ticket/update.md",
    ),
    "post_helpdesk_v1_tickets_by_ticket_id_answer_user_query": ApiSpec(
        title='回复用户在工单里的提问',
        method="POST",
        path="/open-apis/helpdesk/v1/tickets/:ticket_id/answer_user_query",
        scopes=('helpdesk:all',),
        doc_url="https://open.feishu.cn/document/server-docs/helpdesk-v1/ticket-management/ticket/answer_user_query.md",
    ),
    "get_helpdesk_v1_tickets_by_ticket_id_messages": ApiSpec(
        title='获取工单消息详情',
        method="GET",
        path="/open-apis/helpdesk/v1/tickets/:ticket_id/messages",
        scopes=('helpdesk:all:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/helpdesk-v1/ticket-management/ticket-message/list.md",
    ),
    "post_helpdesk_v1_tickets_by_ticket_id_messages": ApiSpec(
        title='发送工单消息',
        method="POST",
        path="/open-apis/helpdesk/v1/tickets/:ticket_id/messages",
        scopes=('helpdesk:all',),
        doc_url="https://open.feishu.cn/document/server-docs/helpdesk-v1/ticket-management/ticket-message/create.md",
    ),
}


class HelpdeskEndpoints(EndpointGroup):
    module = "服务台"
    api_index = API_INDEX

    def get_helpdesk_v1_agent_emails(self, *, path_params=None, query=None, body=None):
        """获取客服邮箱 · GET /open-apis/helpdesk/v1/agent_emails"""
        return self._call("get_helpdesk_v1_agent_emails", path_params=path_params, query=query, body=body)

    def get_helpdesk_v1_agent_schedules(self, *, path_params=None, query=None, body=None):
        """查询全部客服工作日程 · GET /open-apis/helpdesk/v1/agent_schedules"""
        return self._call("get_helpdesk_v1_agent_schedules", path_params=path_params, query=query, body=body)

    def post_helpdesk_v1_agent_schedules(self, *, path_params=None, query=None, body=None):
        """创建客服工作日程 · POST /open-apis/helpdesk/v1/agent_schedules"""
        return self._call("post_helpdesk_v1_agent_schedules", path_params=path_params, query=query, body=body)

    def get_helpdesk_v1_agent_skill_rules(self, *, path_params=None, query=None, body=None):
        """获取客服技能列表 · GET /open-apis/helpdesk/v1/agent_skill_rules"""
        return self._call("get_helpdesk_v1_agent_skill_rules", path_params=path_params, query=query, body=body)

    def get_helpdesk_v1_agent_skills(self, *, path_params=None, query=None, body=None):
        """查询全部客服技能 · GET /open-apis/helpdesk/v1/agent_skills"""
        return self._call("get_helpdesk_v1_agent_skills", path_params=path_params, query=query, body=body)

    def post_helpdesk_v1_agent_skills(self, *, path_params=None, query=None, body=None):
        """创建客服技能 · POST /open-apis/helpdesk/v1/agent_skills"""
        return self._call("post_helpdesk_v1_agent_skills", path_params=path_params, query=query, body=body)

    def delete_helpdesk_v1_agent_skills_by_agent_skill_id(self, *, path_params=None, query=None, body=None):
        """删除客服技能 · DELETE /open-apis/helpdesk/v1/agent_skills/:agent_skill_id"""
        return self._call("delete_helpdesk_v1_agent_skills_by_agent_skill_id", path_params=path_params, query=query, body=body)

    def get_helpdesk_v1_agent_skills_by_agent_skill_id(self, *, path_params=None, query=None, body=None):
        """查询指定客服技能 · GET /open-apis/helpdesk/v1/agent_skills/:agent_skill_id"""
        return self._call("get_helpdesk_v1_agent_skills_by_agent_skill_id", path_params=path_params, query=query, body=body)

    def patch_helpdesk_v1_agent_skills_by_agent_skill_id(self, *, path_params=None, query=None, body=None):
        """更新客服技能 · PATCH /open-apis/helpdesk/v1/agent_skills/:agent_skill_id"""
        return self._call("patch_helpdesk_v1_agent_skills_by_agent_skill_id", path_params=path_params, query=query, body=body)

    def patch_helpdesk_v1_agents_by_agent_id(self, *, path_params=None, query=None, body=None):
        """更新客服信息 · PATCH /open-apis/helpdesk/v1/agents/:agent_id"""
        return self._call("patch_helpdesk_v1_agents_by_agent_id", path_params=path_params, query=query, body=body)

    def delete_helpdesk_v1_agents_by_agent_id_schedules(self, *, path_params=None, query=None, body=None):
        """删除客服工作日程 · DELETE /open-apis/helpdesk/v1/agents/:agent_id/schedules"""
        return self._call("delete_helpdesk_v1_agents_by_agent_id_schedules", path_params=path_params, query=query, body=body)

    def get_helpdesk_v1_agents_by_agent_id_schedules(self, *, path_params=None, query=None, body=None):
        """查询指定客服工作日程 · GET /open-apis/helpdesk/v1/agents/:agent_id/schedules"""
        return self._call("get_helpdesk_v1_agents_by_agent_id_schedules", path_params=path_params, query=query, body=body)

    def patch_helpdesk_v1_agents_by_agent_id_schedules(self, *, path_params=None, query=None, body=None):
        """更新客服工作日程 · PATCH /open-apis/helpdesk/v1/agents/:agent_id/schedules"""
        return self._call("patch_helpdesk_v1_agents_by_agent_id_schedules", path_params=path_params, query=query, body=body)

    def get_helpdesk_v1_categories(self, *, path_params=None, query=None, body=None):
        """获取全部知识库分类 · GET /open-apis/helpdesk/v1/categories"""
        return self._call("get_helpdesk_v1_categories", path_params=path_params, query=query, body=body)

    def post_helpdesk_v1_categories(self, *, path_params=None, query=None, body=None):
        """创建知识库分类 · POST /open-apis/helpdesk/v1/categories"""
        return self._call("post_helpdesk_v1_categories", path_params=path_params, query=query, body=body)

    def delete_helpdesk_v1_categories_by_id(self, *, path_params=None, query=None, body=None):
        """删除知识库分类详情 · DELETE /open-apis/helpdesk/v1/categories/:id"""
        return self._call("delete_helpdesk_v1_categories_by_id", path_params=path_params, query=query, body=body)

    def get_helpdesk_v1_categories_by_id(self, *, path_params=None, query=None, body=None):
        """获取知识库分类 · GET /open-apis/helpdesk/v1/categories/:id"""
        return self._call("get_helpdesk_v1_categories_by_id", path_params=path_params, query=query, body=body)

    def patch_helpdesk_v1_categories_by_id(self, *, path_params=None, query=None, body=None):
        """更新知识库分类详情 · PATCH /open-apis/helpdesk/v1/categories/:id"""
        return self._call("patch_helpdesk_v1_categories_by_id", path_params=path_params, query=query, body=body)

    def get_helpdesk_v1_customized_fields(self, *, path_params=None, query=None, body=None):
        """获取服务台自定义字段 · GET /open-apis/helpdesk/v1/customized_fields"""
        return self._call("get_helpdesk_v1_customized_fields", path_params=path_params, query=query, body=body)

    def post_helpdesk_v1_events_subscribe(self, *, path_params=None, query=None, body=None):
        """订阅服务台事件 · POST /open-apis/helpdesk/v1/events/subscribe"""
        return self._call("post_helpdesk_v1_events_subscribe", path_params=path_params, query=query, body=body)

    def post_helpdesk_v1_events_unsubscribe(self, *, path_params=None, query=None, body=None):
        """取消订阅服务台事件 · POST /open-apis/helpdesk/v1/events/unsubscribe"""
        return self._call("post_helpdesk_v1_events_unsubscribe", path_params=path_params, query=query, body=body)

    def get_helpdesk_v1_faqs(self, *, path_params=None, query=None, body=None):
        """获取全部知识库详情 · GET /open-apis/helpdesk/v1/faqs"""
        return self._call("get_helpdesk_v1_faqs", path_params=path_params, query=query, body=body)

    def post_helpdesk_v1_faqs(self, *, path_params=None, query=None, body=None):
        """创建知识库 · POST /open-apis/helpdesk/v1/faqs"""
        return self._call("post_helpdesk_v1_faqs", path_params=path_params, query=query, body=body)

    def delete_helpdesk_v1_faqs_by_id(self, *, path_params=None, query=None, body=None):
        """删除知识库 · DELETE /open-apis/helpdesk/v1/faqs/:id"""
        return self._call("delete_helpdesk_v1_faqs_by_id", path_params=path_params, query=query, body=body)

    def get_helpdesk_v1_faqs_by_id(self, *, path_params=None, query=None, body=None):
        """获取指定知识库详情 · GET /open-apis/helpdesk/v1/faqs/:id"""
        return self._call("get_helpdesk_v1_faqs_by_id", path_params=path_params, query=query, body=body)

    def patch_helpdesk_v1_faqs_by_id(self, *, path_params=None, query=None, body=None):
        """修改知识库 · PATCH /open-apis/helpdesk/v1/faqs/:id"""
        return self._call("patch_helpdesk_v1_faqs_by_id", path_params=path_params, query=query, body=body)

    def get_helpdesk_v1_faqs_by_id_image_by_image_key(self, *, path_params=None, query=None, body=None):
        """获取知识库图像 · GET /open-apis/helpdesk/v1/faqs/:id/image/:image_key"""
        return self._call("get_helpdesk_v1_faqs_by_id_image_by_image_key", path_params=path_params, query=query, body=body)

    def get_helpdesk_v1_faqs_search(self, *, path_params=None, query=None, body=None):
        """搜索知识库 · GET /open-apis/helpdesk/v1/faqs/search"""
        return self._call("get_helpdesk_v1_faqs_search", path_params=path_params, query=query, body=body)

    def post_helpdesk_v1_message(self, *, path_params=None, query=None, body=None):
        """服务台机器人向工单绑定的群内发送消息 · POST /open-apis/helpdesk/v1/message"""
        return self._call("post_helpdesk_v1_message", path_params=path_params, query=query, body=body)

    def post_helpdesk_v1_notifications(self, *, path_params=None, query=None, body=None):
        """创建推送 · POST /open-apis/helpdesk/v1/notifications"""
        return self._call("post_helpdesk_v1_notifications", path_params=path_params, query=query, body=body)

    def get_helpdesk_v1_notifications_by_notification_id(self, *, path_params=None, query=None, body=None):
        """查询推送 · GET /open-apis/helpdesk/v1/notifications/:notification_id"""
        return self._call("get_helpdesk_v1_notifications_by_notification_id", path_params=path_params, query=query, body=body)

    def patch_helpdesk_v1_notifications_by_notification_id(self, *, path_params=None, query=None, body=None):
        """更新推送 · PATCH /open-apis/helpdesk/v1/notifications/:notification_id"""
        return self._call("patch_helpdesk_v1_notifications_by_notification_id", path_params=path_params, query=query, body=body)

    def post_helpdesk_v1_notifications_by_notification_id_cancel_approve(self, *, path_params=None, query=None, body=None):
        """取消审核 · POST /open-apis/helpdesk/v1/notifications/:notification_id/cancel_approve"""
        return self._call("post_helpdesk_v1_notifications_by_notification_id_cancel_approve", path_params=path_params, query=query, body=body)

    def post_helpdesk_v1_notifications_by_notification_id_cancel_send(self, *, path_params=None, query=None, body=None):
        """取消推送 · POST /open-apis/helpdesk/v1/notifications/:notification_id/cancel_send"""
        return self._call("post_helpdesk_v1_notifications_by_notification_id_cancel_send", path_params=path_params, query=query, body=body)

    def post_helpdesk_v1_notifications_by_notification_id_execute_send(self, *, path_params=None, query=None, body=None):
        """执行推送 · POST /open-apis/helpdesk/v1/notifications/:notification_id/execute_send"""
        return self._call("post_helpdesk_v1_notifications_by_notification_id_execute_send", path_params=path_params, query=query, body=body)

    def post_helpdesk_v1_notifications_by_notification_id_preview(self, *, path_params=None, query=None, body=None):
        """预览推送 · POST /open-apis/helpdesk/v1/notifications/:notification_id/preview"""
        return self._call("post_helpdesk_v1_notifications_by_notification_id_preview", path_params=path_params, query=query, body=body)

    def post_helpdesk_v1_notifications_by_notification_id_submit_approve(self, *, path_params=None, query=None, body=None):
        """提交审核 · POST /open-apis/helpdesk/v1/notifications/:notification_id/submit_approve"""
        return self._call("post_helpdesk_v1_notifications_by_notification_id_submit_approve", path_params=path_params, query=query, body=body)

    def post_helpdesk_v1_start_service(self, *, path_params=None, query=None, body=None):
        """创建服务台对话 · POST /open-apis/helpdesk/v1/start_service"""
        return self._call("post_helpdesk_v1_start_service", path_params=path_params, query=query, body=body)

    def get_helpdesk_v1_ticket_customized_fields(self, *, path_params=None, query=None, body=None):
        """获取全部工单自定义字段 · GET /open-apis/helpdesk/v1/ticket_customized_fields"""
        return self._call("get_helpdesk_v1_ticket_customized_fields", path_params=path_params, query=query, body=body)

    def post_helpdesk_v1_ticket_customized_fields(self, *, path_params=None, query=None, body=None):
        """创建工单自定义字段 · POST /open-apis/helpdesk/v1/ticket_customized_fields"""
        return self._call("post_helpdesk_v1_ticket_customized_fields", path_params=path_params, query=query, body=body)

    def delete_helpdesk_v1_ticket_customized_fields_by_ticket_customized_field_id(self, *, path_params=None, query=None, body=None):
        """删除工单自定义字段 · DELETE /open-apis/helpdesk/v1/ticket_customized_fields/:ticket_customized_field_id"""
        return self._call("delete_helpdesk_v1_ticket_customized_fields_by_ticket_customized_field_id", path_params=path_params, query=query, body=body)

    def get_helpdesk_v1_ticket_customized_fields_by_ticket_customized_field_id(self, *, path_params=None, query=None, body=None):
        """获取指定工单自定义字段 · GET /open-apis/helpdesk/v1/ticket_customized_fields/:ticket_customized_field_id"""
        return self._call("get_helpdesk_v1_ticket_customized_fields_by_ticket_customized_field_id", path_params=path_params, query=query, body=body)

    def patch_helpdesk_v1_ticket_customized_fields_by_ticket_customized_field_id(self, *, path_params=None, query=None, body=None):
        """更新工单自定义字段 · PATCH /open-apis/helpdesk/v1/ticket_customized_fields/:ticket_customized_field_id"""
        return self._call("patch_helpdesk_v1_ticket_customized_fields_by_ticket_customized_field_id", path_params=path_params, query=query, body=body)

    def get_helpdesk_v1_ticket_images(self, *, path_params=None, query=None, body=None):
        """获取工单内图像 · GET /open-apis/helpdesk/v1/ticket_images"""
        return self._call("get_helpdesk_v1_ticket_images", path_params=path_params, query=query, body=body)

    def get_helpdesk_v1_tickets(self, *, path_params=None, query=None, body=None):
        """查询全部工单详情 · GET /open-apis/helpdesk/v1/tickets"""
        return self._call("get_helpdesk_v1_tickets", path_params=path_params, query=query, body=body)

    def get_helpdesk_v1_tickets_by_ticket_id(self, *, path_params=None, query=None, body=None):
        """查询指定工单详情 · GET /open-apis/helpdesk/v1/tickets/:ticket_id"""
        return self._call("get_helpdesk_v1_tickets_by_ticket_id", path_params=path_params, query=query, body=body)

    def put_helpdesk_v1_tickets_by_ticket_id(self, *, path_params=None, query=None, body=None):
        """更新工单详情 · PUT /open-apis/helpdesk/v1/tickets/:ticket_id"""
        return self._call("put_helpdesk_v1_tickets_by_ticket_id", path_params=path_params, query=query, body=body)

    def post_helpdesk_v1_tickets_by_ticket_id_answer_user_query(self, *, path_params=None, query=None, body=None):
        """回复用户在工单里的提问 · POST /open-apis/helpdesk/v1/tickets/:ticket_id/answer_user_query"""
        return self._call("post_helpdesk_v1_tickets_by_ticket_id_answer_user_query", path_params=path_params, query=query, body=body)

    def get_helpdesk_v1_tickets_by_ticket_id_messages(self, *, path_params=None, query=None, body=None):
        """获取工单消息详情 · GET /open-apis/helpdesk/v1/tickets/:ticket_id/messages"""
        return self._call("get_helpdesk_v1_tickets_by_ticket_id_messages", path_params=path_params, query=query, body=body)

    def post_helpdesk_v1_tickets_by_ticket_id_messages(self, *, path_params=None, query=None, body=None):
        """发送工单消息 · POST /open-apis/helpdesk/v1/tickets/:ticket_id/messages"""
        return self._call("post_helpdesk_v1_tickets_by_ticket_id_messages", path_params=path_params, query=query, body=body)
