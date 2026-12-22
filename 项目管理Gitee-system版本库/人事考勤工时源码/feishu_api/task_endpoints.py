"""飞书 · 任务 API 端点（自动生成，勿手工修改）。

来源：https://open.feishu.cn/document/server-docs/api-call-guide/server-api-list
"""

from __future__ import annotations

from ._base import ApiSpec, EndpointGroup


API_INDEX: dict[str, ApiSpec] = {
    "get_task_v2_attachments": ApiSpec(
        title='列取附件',
        method="GET",
        path="/open-apis/task/v2/attachments",
        scopes=('task:attachment:read', 'task:attachment:write',),
        doc_url="https://open.feishu.cn/document/task-v2/attachment/list.md",
    ),
    "delete_task_v2_attachments_by_attachment_guid": ApiSpec(
        title='删除附件',
        method="DELETE",
        path="/open-apis/task/v2/attachments/:attachment_guid",
        scopes=('task:attachment:delete', 'task:attachment:write',),
        doc_url="https://open.feishu.cn/document/task-v2/attachment/delete.md",
    ),
    "get_task_v2_attachments_by_attachment_guid": ApiSpec(
        title='获取附件',
        method="GET",
        path="/open-apis/task/v2/attachments/:attachment_guid",
        scopes=('task:attachment:read', 'task:attachment:write',),
        doc_url="https://open.feishu.cn/document/task-v2/attachment/get.md",
    ),
    "post_task_v2_attachments_upload": ApiSpec(
        title='上传附件',
        method="POST",
        path="/open-apis/task/v2/attachments/upload",
        scopes=('task:attachment:write',),
        doc_url="https://open.feishu.cn/document/task-v2/attachment/upload.md",
    ),
    "get_task_v2_comments": ApiSpec(
        title='获取评论列表',
        method="GET",
        path="/open-apis/task/v2/comments",
        scopes=('task:comment:read', 'task:comment:write',),
        doc_url="https://open.feishu.cn/document/task-v2/comment/list.md",
    ),
    "post_task_v2_comments": ApiSpec(
        title='创建评论',
        method="POST",
        path="/open-apis/task/v2/comments",
        scopes=('task:comment:write', 'task:comment:writeonly',),
        doc_url="https://open.feishu.cn/document/task-v2/comment/create.md",
    ),
    "delete_task_v2_comments_by_comment_id": ApiSpec(
        title='删除评论',
        method="DELETE",
        path="/open-apis/task/v2/comments/:comment_id",
        scopes=('task:comment:delete', 'task:comment:write',),
        doc_url="https://open.feishu.cn/document/task-v2/comment/delete.md",
    ),
    "get_task_v2_comments_by_comment_id": ApiSpec(
        title='获取评论详情',
        method="GET",
        path="/open-apis/task/v2/comments/:comment_id",
        scopes=('task:comment:read', 'task:comment:write',),
        doc_url="https://open.feishu.cn/document/task-v2/comment/get.md",
    ),
    "patch_task_v2_comments_by_comment_id": ApiSpec(
        title='更新评论',
        method="PATCH",
        path="/open-apis/task/v2/comments/:comment_id",
        scopes=('task:comment:write', 'task:comment:writeonly',),
        doc_url="https://open.feishu.cn/document/task-v2/comment/patch.md",
    ),
    "get_task_v2_custom_fields": ApiSpec(
        title='列取自定义字段',
        method="GET",
        path="/open-apis/task/v2/custom_fields",
        scopes=('task:custom_field:read', 'task:custom_field:write',),
        doc_url="https://open.feishu.cn/document/task-v2/custom_field/list.md",
    ),
    "post_task_v2_custom_fields": ApiSpec(
        title='创建自定义字段',
        method="POST",
        path="/open-apis/task/v2/custom_fields",
        scopes=('task:custom_field:write', 'task:custom_field:writeonly',),
        doc_url="https://open.feishu.cn/document/task-v2/custom_field/create.md",
    ),
    "get_task_v2_custom_fields_by_custom_field_guid": ApiSpec(
        title='获取自定义字段',
        method="GET",
        path="/open-apis/task/v2/custom_fields/:custom_field_guid",
        scopes=('task:custom_field:read', 'task:custom_field:write',),
        doc_url="https://open.feishu.cn/document/task-v2/custom_field/get.md",
    ),
    "patch_task_v2_custom_fields_by_custom_field_guid": ApiSpec(
        title='更新自定义字段',
        method="PATCH",
        path="/open-apis/task/v2/custom_fields/:custom_field_guid",
        scopes=('task:custom_field:write', 'task:custom_field:writeonly',),
        doc_url="https://open.feishu.cn/document/task-v2/custom_field/patch.md",
    ),
    "post_task_v2_custom_fields_by_custom_field_guid_add": ApiSpec(
        title='将自定义字段加入资源',
        method="POST",
        path="/open-apis/task/v2/custom_fields/:custom_field_guid/add",
        scopes=('task:custom_field:write', 'task:custom_field:writeonly',),
        doc_url="https://open.feishu.cn/document/task-v2/custom_field/add.md",
    ),
    "post_task_v2_custom_fields_by_custom_field_guid_options": ApiSpec(
        title='创建自定义任务选项',
        method="POST",
        path="/open-apis/task/v2/custom_fields/:custom_field_guid/options",
        scopes=('task:custom_field:writeonly', 'task:tasklist:read', 'task:tasklist:write',),
        doc_url="https://open.feishu.cn/document/task-v2/custom_field-option/create.md",
    ),
    "patch_task_v2_custom_fields_by_custom_field_guid_options_by_option_guid": ApiSpec(
        title='更新自定义字段选项',
        method="PATCH",
        path="/open-apis/task/v2/custom_fields/:custom_field_guid/options/:option_guid",
        scopes=('task:custom_field:writeonly', 'task:tasklist:write',),
        doc_url="https://open.feishu.cn/document/task-v2/custom_field-option/patch.md",
    ),
    "post_task_v2_custom_fields_by_custom_field_guid_remove": ApiSpec(
        title='将自定义字段移出资源',
        method="POST",
        path="/open-apis/task/v2/custom_fields/:custom_field_guid/remove",
        scopes=('task:custom_field:write', 'task:custom_field:writeonly',),
        doc_url="https://open.feishu.cn/document/task-v2/custom_field/remove.md",
    ),
    "get_task_v2_sections": ApiSpec(
        title='获取自定义分组列表',
        method="GET",
        path="/open-apis/task/v2/sections",
        scopes=('task:section:read', 'task:section:write',),
        doc_url="https://open.feishu.cn/document/task-v2/section/list.md",
    ),
    "post_task_v2_sections": ApiSpec(
        title='创建自定义分组',
        method="POST",
        path="/open-apis/task/v2/sections",
        scopes=('task:section:write', 'task:section:writeonly',),
        doc_url="https://open.feishu.cn/document/task-v2/section/create.md",
    ),
    "delete_task_v2_sections_by_section_guid": ApiSpec(
        title='删除自定义分组',
        method="DELETE",
        path="/open-apis/task/v2/sections/:section_guid",
        scopes=('task:section:delete', 'task:section:write',),
        doc_url="https://open.feishu.cn/document/task-v2/section/delete.md",
    ),
    "get_task_v2_sections_by_section_guid": ApiSpec(
        title='获取自定义分组详情',
        method="GET",
        path="/open-apis/task/v2/sections/:section_guid",
        scopes=('task:section:read', 'task:section:write',),
        doc_url="https://open.feishu.cn/document/task-v2/section/get.md",
    ),
    "patch_task_v2_sections_by_section_guid": ApiSpec(
        title='更新自定义分组',
        method="PATCH",
        path="/open-apis/task/v2/sections/:section_guid",
        scopes=('task:section:write', 'task:section:writeonly',),
        doc_url="https://open.feishu.cn/document/task-v2/section/patch.md",
    ),
    "get_task_v2_sections_by_section_guid_tasks": ApiSpec(
        title='获取自定义分组任务列表',
        method="GET",
        path="/open-apis/task/v2/sections/:section_guid/tasks",
        scopes=('task:section:read', 'task:section:write',),
        doc_url="https://open.feishu.cn/document/task-v2/section/tasks.md",
    ),
    "get_task_v2_tasklists": ApiSpec(
        title='获取清单列表',
        method="GET",
        path="/open-apis/task/v2/tasklists",
        scopes=('task:tasklist:read', 'task:tasklist:write',),
        doc_url="https://open.feishu.cn/document/task-v2/tasklist/list.md",
    ),
    "post_task_v2_tasklists": ApiSpec(
        title='创建清单',
        method="POST",
        path="/open-apis/task/v2/tasklists",
        scopes=('task:tasklist:write', 'task:tasklist:writeonly',),
        doc_url="https://open.feishu.cn/document/task-v2/tasklist/create.md",
    ),
    "delete_task_v2_tasklists_by_tasklist_guid": ApiSpec(
        title='删除清单',
        method="DELETE",
        path="/open-apis/task/v2/tasklists/:tasklist_guid",
        scopes=('task:tasklist:delete', 'task:tasklist:write',),
        doc_url="https://open.feishu.cn/document/task-v2/tasklist/delete.md",
    ),
    "get_task_v2_tasklists_by_tasklist_guid": ApiSpec(
        title='获取清单详情',
        method="GET",
        path="/open-apis/task/v2/tasklists/:tasklist_guid",
        scopes=('task:tasklist:read', 'task:tasklist:write',),
        doc_url="https://open.feishu.cn/document/task-v2/tasklist/get.md",
    ),
    "patch_task_v2_tasklists_by_tasklist_guid": ApiSpec(
        title='更新清单',
        method="PATCH",
        path="/open-apis/task/v2/tasklists/:tasklist_guid",
        scopes=('task:tasklist:write', 'task:tasklist:writeonly',),
        doc_url="https://open.feishu.cn/document/task-v2/tasklist/patch.md",
    ),
    "get_task_v2_tasklists_by_tasklist_guid_activity_subscriptions": ApiSpec(
        title='列取动态订阅',
        method="GET",
        path="/open-apis/task/v2/tasklists/:tasklist_guid/activity_subscriptions",
        scopes=('task:tasklist:read', 'task:tasklist:write',),
        doc_url="https://open.feishu.cn/document/task-v2/tasklist-activity_subscription/list.md",
    ),
    "post_task_v2_tasklists_by_tasklist_guid_activity_subscriptions": ApiSpec(
        title='创建动态订阅',
        method="POST",
        path="/open-apis/task/v2/tasklists/:tasklist_guid/activity_subscriptions",
        scopes=('task:tasklist:write', 'task:tasklist:writeonly',),
        doc_url="https://open.feishu.cn/document/task-v2/tasklist-activity_subscription/create.md",
    ),
    "delete_task_v2_tasklists_by_tasklist_guid_activity_subscriptions_by_activity_subscription_guid": ApiSpec(
        title='删除动态订阅',
        method="DELETE",
        path="/open-apis/task/v2/tasklists/:tasklist_guid/activity_subscriptions/:activity_subscription_guid",
        scopes=('task:tasklist:delete', 'task:tasklist:write',),
        doc_url="https://open.feishu.cn/document/task-v2/tasklist-activity_subscription/delete.md",
    ),
    "get_task_v2_tasklists_by_tasklist_guid_activity_subscriptions_by_activity_subscription_guid": ApiSpec(
        title='获取动态订阅',
        method="GET",
        path="/open-apis/task/v2/tasklists/:tasklist_guid/activity_subscriptions/:activity_subscription_guid",
        scopes=('task:tasklist:read', 'task:tasklist:write',),
        doc_url="https://open.feishu.cn/document/task-v2/tasklist-activity_subscription/get.md",
    ),
    "patch_task_v2_tasklists_by_tasklist_guid_activity_subscriptions_by_activity_subscription_guid": ApiSpec(
        title='更新动态订阅',
        method="PATCH",
        path="/open-apis/task/v2/tasklists/:tasklist_guid/activity_subscriptions/:activity_subscription_guid",
        scopes=('task:tasklist:write', 'task:tasklist:writeonly',),
        doc_url="https://open.feishu.cn/document/task-v2/tasklist-activity_subscription/patch.md",
    ),
    "post_task_v2_tasklists_by_tasklist_guid_add_members": ApiSpec(
        title='添加清单成员',
        method="POST",
        path="/open-apis/task/v2/tasklists/:tasklist_guid/add_members",
        scopes=('task:tasklist:write', 'task:tasklist:writeonly',),
        doc_url="https://open.feishu.cn/document/task-v2/tasklist/add_members.md",
    ),
    "post_task_v2_tasklists_by_tasklist_guid_remove_members": ApiSpec(
        title='移除清单成员',
        method="POST",
        path="/open-apis/task/v2/tasklists/:tasklist_guid/remove_members",
        scopes=('task:tasklist:write', 'task:tasklist:writeonly',),
        doc_url="https://open.feishu.cn/document/task-v2/tasklist/remove_members.md",
    ),
    "get_task_v2_tasklists_by_tasklist_guid_tasks": ApiSpec(
        title='获取清单任务列表',
        method="GET",
        path="/open-apis/task/v2/tasklists/:tasklist_guid/tasks",
        scopes=('task:tasklist:read', 'task:tasklist:write',),
        doc_url="https://open.feishu.cn/document/task-v2/tasklist/tasks.md",
    ),
    "get_task_v2_tasks": ApiSpec(
        title='列取任务列表',
        method="GET",
        path="/open-apis/task/v2/tasks",
        scopes=('task:task:read', 'task:task:write',),
        doc_url="https://open.feishu.cn/document/task-v2/task/list.md",
    ),
    "post_task_v2_tasks": ApiSpec(
        title='创建任务',
        method="POST",
        path="/open-apis/task/v2/tasks",
        scopes=('task:task:write', 'task:task:writeonly',),
        doc_url="https://open.feishu.cn/document/task-v2/task/create.md",
    ),
    "delete_task_v2_tasks_by_task_guid": ApiSpec(
        title='删除任务',
        method="DELETE",
        path="/open-apis/task/v2/tasks/:task_guid",
        scopes=('task:task:delete', 'task:task:write',),
        doc_url="https://open.feishu.cn/document/task-v2/task/delete.md",
    ),
    "get_task_v2_tasks_by_task_guid": ApiSpec(
        title='获取任务详情',
        method="GET",
        path="/open-apis/task/v2/tasks/:task_guid",
        scopes=('task:task:read', 'task:task:write',),
        doc_url="https://open.feishu.cn/document/task-v2/task/get.md",
    ),
    "patch_task_v2_tasks_by_task_guid": ApiSpec(
        title='更新任务',
        method="PATCH",
        path="/open-apis/task/v2/tasks/:task_guid",
        scopes=('task:task:write', 'task:task:writeonly',),
        doc_url="https://open.feishu.cn/document/task-v2/task/patch.md",
    ),
    "post_task_v2_tasks_by_task_guid_add_dependencies": ApiSpec(
        title='添加依赖',
        method="POST",
        path="/open-apis/task/v2/tasks/:task_guid/add_dependencies",
        scopes=('task:task:write', 'task:task:writeonly',),
        doc_url="https://open.feishu.cn/document/task-v2/task/add_dependencies.md",
    ),
    "post_task_v2_tasks_by_task_guid_add_members": ApiSpec(
        title='添加任务成员',
        method="POST",
        path="/open-apis/task/v2/tasks/:task_guid/add_members",
        scopes=('task:personnel:writeonly', 'task:task:write',),
        doc_url="https://open.feishu.cn/document/task-v2/task/add_members.md",
    ),
    "post_task_v2_tasks_by_task_guid_add_reminders": ApiSpec(
        title='添加任务提醒',
        method="POST",
        path="/open-apis/task/v2/tasks/:task_guid/add_reminders",
        scopes=('task:task:write', 'task:task:writeonly',),
        doc_url="https://open.feishu.cn/document/task-v2/task/add_reminders.md",
    ),
    "post_task_v2_tasks_by_task_guid_add_tasklist": ApiSpec(
        title='任务加入清单',
        method="POST",
        path="/open-apis/task/v2/tasks/:task_guid/add_tasklist",
        scopes=('task:task:write',),
        doc_url="https://open.feishu.cn/document/task-v2/task/add_tasklist.md",
    ),
    "post_task_v2_tasks_by_task_guid_remove_dependencies": ApiSpec(
        title='移除依赖',
        method="POST",
        path="/open-apis/task/v2/tasks/:task_guid/remove_dependencies",
        scopes=('task:task:write',),
        doc_url="https://open.feishu.cn/document/task-v2/task/remove_dependencies.md",
    ),
    "post_task_v2_tasks_by_task_guid_remove_members": ApiSpec(
        title='移除任务成员',
        method="POST",
        path="/open-apis/task/v2/tasks/:task_guid/remove_members",
        scopes=('task:personnel:writeonly', 'task:task:write',),
        doc_url="https://open.feishu.cn/document/task-v2/task/remove_members.md",
    ),
    "post_task_v2_tasks_by_task_guid_remove_reminders": ApiSpec(
        title='移除任务提醒',
        method="POST",
        path="/open-apis/task/v2/tasks/:task_guid/remove_reminders",
        scopes=('task:task:write', 'task:task:writeonly',),
        doc_url="https://open.feishu.cn/document/task-v2/task/remove_reminders.md",
    ),
    "post_task_v2_tasks_by_task_guid_remove_tasklist": ApiSpec(
        title='任务移出清单',
        method="POST",
        path="/open-apis/task/v2/tasks/:task_guid/remove_tasklist",
        scopes=('task:task:write', 'task:task:writeonly',),
        doc_url="https://open.feishu.cn/document/task-v2/task/remove_tasklist.md",
    ),
    "get_task_v2_tasks_by_task_guid_subtasks": ApiSpec(
        title='获取任务的子任务列表',
        method="GET",
        path="/open-apis/task/v2/tasks/:task_guid/subtasks",
        scopes=('task:task:read', 'task:task:write',),
        doc_url="https://open.feishu.cn/document/task-v2/task-subtask/list.md",
    ),
    "post_task_v2_tasks_by_task_guid_subtasks": ApiSpec(
        title='创建子任务',
        method="POST",
        path="/open-apis/task/v2/tasks/:task_guid/subtasks",
        scopes=('task:task:write', 'task:task:writeonly',),
        doc_url="https://open.feishu.cn/document/task-v2/task-subtask/create.md",
    ),
    "get_task_v2_tasks_by_task_guid_tasklists": ApiSpec(
        title='列取任务所在清单',
        method="GET",
        path="/open-apis/task/v2/tasks/:task_guid/tasklists",
        scopes=('task:task:read', 'task:task:write',),
        doc_url="https://open.feishu.cn/document/task-v2/task/tasklists.md",
    ),
}


class TaskEndpoints(EndpointGroup):
    module = "任务"
    api_index = API_INDEX

    def get_task_v2_attachments(self, *, path_params=None, query=None, body=None):
        """列取附件 · GET /open-apis/task/v2/attachments"""
        return self._call("get_task_v2_attachments", path_params=path_params, query=query, body=body)

    def delete_task_v2_attachments_by_attachment_guid(self, *, path_params=None, query=None, body=None):
        """删除附件 · DELETE /open-apis/task/v2/attachments/:attachment_guid"""
        return self._call("delete_task_v2_attachments_by_attachment_guid", path_params=path_params, query=query, body=body)

    def get_task_v2_attachments_by_attachment_guid(self, *, path_params=None, query=None, body=None):
        """获取附件 · GET /open-apis/task/v2/attachments/:attachment_guid"""
        return self._call("get_task_v2_attachments_by_attachment_guid", path_params=path_params, query=query, body=body)

    def post_task_v2_attachments_upload(self, *, path_params=None, query=None, body=None):
        """上传附件 · POST /open-apis/task/v2/attachments/upload"""
        return self._call("post_task_v2_attachments_upload", path_params=path_params, query=query, body=body)

    def get_task_v2_comments(self, *, path_params=None, query=None, body=None):
        """获取评论列表 · GET /open-apis/task/v2/comments"""
        return self._call("get_task_v2_comments", path_params=path_params, query=query, body=body)

    def post_task_v2_comments(self, *, path_params=None, query=None, body=None):
        """创建评论 · POST /open-apis/task/v2/comments"""
        return self._call("post_task_v2_comments", path_params=path_params, query=query, body=body)

    def delete_task_v2_comments_by_comment_id(self, *, path_params=None, query=None, body=None):
        """删除评论 · DELETE /open-apis/task/v2/comments/:comment_id"""
        return self._call("delete_task_v2_comments_by_comment_id", path_params=path_params, query=query, body=body)

    def get_task_v2_comments_by_comment_id(self, *, path_params=None, query=None, body=None):
        """获取评论详情 · GET /open-apis/task/v2/comments/:comment_id"""
        return self._call("get_task_v2_comments_by_comment_id", path_params=path_params, query=query, body=body)

    def patch_task_v2_comments_by_comment_id(self, *, path_params=None, query=None, body=None):
        """更新评论 · PATCH /open-apis/task/v2/comments/:comment_id"""
        return self._call("patch_task_v2_comments_by_comment_id", path_params=path_params, query=query, body=body)

    def get_task_v2_custom_fields(self, *, path_params=None, query=None, body=None):
        """列取自定义字段 · GET /open-apis/task/v2/custom_fields"""
        return self._call("get_task_v2_custom_fields", path_params=path_params, query=query, body=body)

    def post_task_v2_custom_fields(self, *, path_params=None, query=None, body=None):
        """创建自定义字段 · POST /open-apis/task/v2/custom_fields"""
        return self._call("post_task_v2_custom_fields", path_params=path_params, query=query, body=body)

    def get_task_v2_custom_fields_by_custom_field_guid(self, *, path_params=None, query=None, body=None):
        """获取自定义字段 · GET /open-apis/task/v2/custom_fields/:custom_field_guid"""
        return self._call("get_task_v2_custom_fields_by_custom_field_guid", path_params=path_params, query=query, body=body)

    def patch_task_v2_custom_fields_by_custom_field_guid(self, *, path_params=None, query=None, body=None):
        """更新自定义字段 · PATCH /open-apis/task/v2/custom_fields/:custom_field_guid"""
        return self._call("patch_task_v2_custom_fields_by_custom_field_guid", path_params=path_params, query=query, body=body)

    def post_task_v2_custom_fields_by_custom_field_guid_add(self, *, path_params=None, query=None, body=None):
        """将自定义字段加入资源 · POST /open-apis/task/v2/custom_fields/:custom_field_guid/add"""
        return self._call("post_task_v2_custom_fields_by_custom_field_guid_add", path_params=path_params, query=query, body=body)

    def post_task_v2_custom_fields_by_custom_field_guid_options(self, *, path_params=None, query=None, body=None):
        """创建自定义任务选项 · POST /open-apis/task/v2/custom_fields/:custom_field_guid/options"""
        return self._call("post_task_v2_custom_fields_by_custom_field_guid_options", path_params=path_params, query=query, body=body)

    def patch_task_v2_custom_fields_by_custom_field_guid_options_by_option_guid(self, *, path_params=None, query=None, body=None):
        """更新自定义字段选项 · PATCH /open-apis/task/v2/custom_fields/:custom_field_guid/options/:option_guid"""
        return self._call("patch_task_v2_custom_fields_by_custom_field_guid_options_by_option_guid", path_params=path_params, query=query, body=body)

    def post_task_v2_custom_fields_by_custom_field_guid_remove(self, *, path_params=None, query=None, body=None):
        """将自定义字段移出资源 · POST /open-apis/task/v2/custom_fields/:custom_field_guid/remove"""
        return self._call("post_task_v2_custom_fields_by_custom_field_guid_remove", path_params=path_params, query=query, body=body)

    def get_task_v2_sections(self, *, path_params=None, query=None, body=None):
        """获取自定义分组列表 · GET /open-apis/task/v2/sections"""
        return self._call("get_task_v2_sections", path_params=path_params, query=query, body=body)

    def post_task_v2_sections(self, *, path_params=None, query=None, body=None):
        """创建自定义分组 · POST /open-apis/task/v2/sections"""
        return self._call("post_task_v2_sections", path_params=path_params, query=query, body=body)

    def delete_task_v2_sections_by_section_guid(self, *, path_params=None, query=None, body=None):
        """删除自定义分组 · DELETE /open-apis/task/v2/sections/:section_guid"""
        return self._call("delete_task_v2_sections_by_section_guid", path_params=path_params, query=query, body=body)

    def get_task_v2_sections_by_section_guid(self, *, path_params=None, query=None, body=None):
        """获取自定义分组详情 · GET /open-apis/task/v2/sections/:section_guid"""
        return self._call("get_task_v2_sections_by_section_guid", path_params=path_params, query=query, body=body)

    def patch_task_v2_sections_by_section_guid(self, *, path_params=None, query=None, body=None):
        """更新自定义分组 · PATCH /open-apis/task/v2/sections/:section_guid"""
        return self._call("patch_task_v2_sections_by_section_guid", path_params=path_params, query=query, body=body)

    def get_task_v2_sections_by_section_guid_tasks(self, *, path_params=None, query=None, body=None):
        """获取自定义分组任务列表 · GET /open-apis/task/v2/sections/:section_guid/tasks"""
        return self._call("get_task_v2_sections_by_section_guid_tasks", path_params=path_params, query=query, body=body)

    def get_task_v2_tasklists(self, *, path_params=None, query=None, body=None):
        """获取清单列表 · GET /open-apis/task/v2/tasklists"""
        return self._call("get_task_v2_tasklists", path_params=path_params, query=query, body=body)

    def post_task_v2_tasklists(self, *, path_params=None, query=None, body=None):
        """创建清单 · POST /open-apis/task/v2/tasklists"""
        return self._call("post_task_v2_tasklists", path_params=path_params, query=query, body=body)

    def delete_task_v2_tasklists_by_tasklist_guid(self, *, path_params=None, query=None, body=None):
        """删除清单 · DELETE /open-apis/task/v2/tasklists/:tasklist_guid"""
        return self._call("delete_task_v2_tasklists_by_tasklist_guid", path_params=path_params, query=query, body=body)

    def get_task_v2_tasklists_by_tasklist_guid(self, *, path_params=None, query=None, body=None):
        """获取清单详情 · GET /open-apis/task/v2/tasklists/:tasklist_guid"""
        return self._call("get_task_v2_tasklists_by_tasklist_guid", path_params=path_params, query=query, body=body)

    def patch_task_v2_tasklists_by_tasklist_guid(self, *, path_params=None, query=None, body=None):
        """更新清单 · PATCH /open-apis/task/v2/tasklists/:tasklist_guid"""
        return self._call("patch_task_v2_tasklists_by_tasklist_guid", path_params=path_params, query=query, body=body)

    def get_task_v2_tasklists_by_tasklist_guid_activity_subscriptions(self, *, path_params=None, query=None, body=None):
        """列取动态订阅 · GET /open-apis/task/v2/tasklists/:tasklist_guid/activity_subscriptions"""
        return self._call("get_task_v2_tasklists_by_tasklist_guid_activity_subscriptions", path_params=path_params, query=query, body=body)

    def post_task_v2_tasklists_by_tasklist_guid_activity_subscriptions(self, *, path_params=None, query=None, body=None):
        """创建动态订阅 · POST /open-apis/task/v2/tasklists/:tasklist_guid/activity_subscriptions"""
        return self._call("post_task_v2_tasklists_by_tasklist_guid_activity_subscriptions", path_params=path_params, query=query, body=body)

    def delete_task_v2_tasklists_by_tasklist_guid_activity_subscriptions_by_activity_subscription_guid(self, *, path_params=None, query=None, body=None):
        """删除动态订阅 · DELETE /open-apis/task/v2/tasklists/:tasklist_guid/activity_subscriptions/:activity_subscription_guid"""
        return self._call("delete_task_v2_tasklists_by_tasklist_guid_activity_subscriptions_by_activity_subscription_guid", path_params=path_params, query=query, body=body)

    def get_task_v2_tasklists_by_tasklist_guid_activity_subscriptions_by_activity_subscription_guid(self, *, path_params=None, query=None, body=None):
        """获取动态订阅 · GET /open-apis/task/v2/tasklists/:tasklist_guid/activity_subscriptions/:activity_subscription_guid"""
        return self._call("get_task_v2_tasklists_by_tasklist_guid_activity_subscriptions_by_activity_subscription_guid", path_params=path_params, query=query, body=body)

    def patch_task_v2_tasklists_by_tasklist_guid_activity_subscriptions_by_activity_subscription_guid(self, *, path_params=None, query=None, body=None):
        """更新动态订阅 · PATCH /open-apis/task/v2/tasklists/:tasklist_guid/activity_subscriptions/:activity_subscription_guid"""
        return self._call("patch_task_v2_tasklists_by_tasklist_guid_activity_subscriptions_by_activity_subscription_guid", path_params=path_params, query=query, body=body)

    def post_task_v2_tasklists_by_tasklist_guid_add_members(self, *, path_params=None, query=None, body=None):
        """添加清单成员 · POST /open-apis/task/v2/tasklists/:tasklist_guid/add_members"""
        return self._call("post_task_v2_tasklists_by_tasklist_guid_add_members", path_params=path_params, query=query, body=body)

    def post_task_v2_tasklists_by_tasklist_guid_remove_members(self, *, path_params=None, query=None, body=None):
        """移除清单成员 · POST /open-apis/task/v2/tasklists/:tasklist_guid/remove_members"""
        return self._call("post_task_v2_tasklists_by_tasklist_guid_remove_members", path_params=path_params, query=query, body=body)

    def get_task_v2_tasklists_by_tasklist_guid_tasks(self, *, path_params=None, query=None, body=None):
        """获取清单任务列表 · GET /open-apis/task/v2/tasklists/:tasklist_guid/tasks"""
        return self._call("get_task_v2_tasklists_by_tasklist_guid_tasks", path_params=path_params, query=query, body=body)

    def get_task_v2_tasks(self, *, path_params=None, query=None, body=None):
        """列取任务列表 · GET /open-apis/task/v2/tasks"""
        return self._call("get_task_v2_tasks", path_params=path_params, query=query, body=body)

    def post_task_v2_tasks(self, *, path_params=None, query=None, body=None):
        """创建任务 · POST /open-apis/task/v2/tasks"""
        return self._call("post_task_v2_tasks", path_params=path_params, query=query, body=body)

    def delete_task_v2_tasks_by_task_guid(self, *, path_params=None, query=None, body=None):
        """删除任务 · DELETE /open-apis/task/v2/tasks/:task_guid"""
        return self._call("delete_task_v2_tasks_by_task_guid", path_params=path_params, query=query, body=body)

    def get_task_v2_tasks_by_task_guid(self, *, path_params=None, query=None, body=None):
        """获取任务详情 · GET /open-apis/task/v2/tasks/:task_guid"""
        return self._call("get_task_v2_tasks_by_task_guid", path_params=path_params, query=query, body=body)

    def patch_task_v2_tasks_by_task_guid(self, *, path_params=None, query=None, body=None):
        """更新任务 · PATCH /open-apis/task/v2/tasks/:task_guid"""
        return self._call("patch_task_v2_tasks_by_task_guid", path_params=path_params, query=query, body=body)

    def post_task_v2_tasks_by_task_guid_add_dependencies(self, *, path_params=None, query=None, body=None):
        """添加依赖 · POST /open-apis/task/v2/tasks/:task_guid/add_dependencies"""
        return self._call("post_task_v2_tasks_by_task_guid_add_dependencies", path_params=path_params, query=query, body=body)

    def post_task_v2_tasks_by_task_guid_add_members(self, *, path_params=None, query=None, body=None):
        """添加任务成员 · POST /open-apis/task/v2/tasks/:task_guid/add_members"""
        return self._call("post_task_v2_tasks_by_task_guid_add_members", path_params=path_params, query=query, body=body)

    def post_task_v2_tasks_by_task_guid_add_reminders(self, *, path_params=None, query=None, body=None):
        """添加任务提醒 · POST /open-apis/task/v2/tasks/:task_guid/add_reminders"""
        return self._call("post_task_v2_tasks_by_task_guid_add_reminders", path_params=path_params, query=query, body=body)

    def post_task_v2_tasks_by_task_guid_add_tasklist(self, *, path_params=None, query=None, body=None):
        """任务加入清单 · POST /open-apis/task/v2/tasks/:task_guid/add_tasklist"""
        return self._call("post_task_v2_tasks_by_task_guid_add_tasklist", path_params=path_params, query=query, body=body)

    def post_task_v2_tasks_by_task_guid_remove_dependencies(self, *, path_params=None, query=None, body=None):
        """移除依赖 · POST /open-apis/task/v2/tasks/:task_guid/remove_dependencies"""
        return self._call("post_task_v2_tasks_by_task_guid_remove_dependencies", path_params=path_params, query=query, body=body)

    def post_task_v2_tasks_by_task_guid_remove_members(self, *, path_params=None, query=None, body=None):
        """移除任务成员 · POST /open-apis/task/v2/tasks/:task_guid/remove_members"""
        return self._call("post_task_v2_tasks_by_task_guid_remove_members", path_params=path_params, query=query, body=body)

    def post_task_v2_tasks_by_task_guid_remove_reminders(self, *, path_params=None, query=None, body=None):
        """移除任务提醒 · POST /open-apis/task/v2/tasks/:task_guid/remove_reminders"""
        return self._call("post_task_v2_tasks_by_task_guid_remove_reminders", path_params=path_params, query=query, body=body)

    def post_task_v2_tasks_by_task_guid_remove_tasklist(self, *, path_params=None, query=None, body=None):
        """任务移出清单 · POST /open-apis/task/v2/tasks/:task_guid/remove_tasklist"""
        return self._call("post_task_v2_tasks_by_task_guid_remove_tasklist", path_params=path_params, query=query, body=body)

    def get_task_v2_tasks_by_task_guid_subtasks(self, *, path_params=None, query=None, body=None):
        """获取任务的子任务列表 · GET /open-apis/task/v2/tasks/:task_guid/subtasks"""
        return self._call("get_task_v2_tasks_by_task_guid_subtasks", path_params=path_params, query=query, body=body)

    def post_task_v2_tasks_by_task_guid_subtasks(self, *, path_params=None, query=None, body=None):
        """创建子任务 · POST /open-apis/task/v2/tasks/:task_guid/subtasks"""
        return self._call("post_task_v2_tasks_by_task_guid_subtasks", path_params=path_params, query=query, body=body)

    def get_task_v2_tasks_by_task_guid_tasklists(self, *, path_params=None, query=None, body=None):
        """列取任务所在清单 · GET /open-apis/task/v2/tasks/:task_guid/tasklists"""
        return self._call("get_task_v2_tasks_by_task_guid_tasklists", path_params=path_params, query=query, body=body)
