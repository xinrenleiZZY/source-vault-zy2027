"""飞书 · 审批 API 端点（自动生成，勿手工修改）。

来源：https://open.feishu.cn/document/server-docs/api-call-guide/server-api-list
"""

from __future__ import annotations

from ._base import ApiSpec, EndpointGroup


API_INDEX: dict[str, ApiSpec] = {
    "post_approval_v1_message_send": ApiSpec(
        title='发送审批 Bot 消息',
        method="POST",
        path="/open-apis/approval/v1/message/send",
        scopes=('approval:approval:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/approval-v4/message/send-bot-messages.md",
    ),
    "post_approval_v1_message_update": ApiSpec(
        title='更新审批 Bot 消息',
        method="POST",
        path="/open-apis/approval/v1/message/update",
        scopes=('approval:approval:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/approval-v4/message/update-bot-messages.md",
    ),
    "post_approval_v4_approvals": ApiSpec(
        title='创建审批定义',
        method="POST",
        path="/open-apis/approval/v4/approvals",
        scopes=('approval:approval', 'approval:definition',),
        doc_url="https://open.feishu.cn/document/server-docs/approval-v4/approval/create.md",
    ),
    "get_approval_v4_approvals_by_approval_code": ApiSpec(
        title='查看指定审批定义',
        method="GET",
        path="/open-apis/approval/v4/approvals/:approval_code",
        scopes=('approval:approval', 'approval:approval:readonly', 'approval:definition',),
        doc_url="https://open.feishu.cn/document/server-docs/approval-v4/approval/get.md",
    ),
    "post_approval_v4_approvals_by_approval_code_subscribe": ApiSpec(
        title='订阅审批事件',
        method="POST",
        path="/open-apis/approval/v4/approvals/:approval_code/subscribe",
        scopes=('approval:approval', 'approval:definition',),
        doc_url="https://open.feishu.cn/document/server-docs/approval-v4/event/event-interface/subscribe.md",
    ),
    "post_approval_v4_approvals_by_approval_code_unsubscribe": ApiSpec(
        title='取消订阅审批事件',
        method="POST",
        path="/open-apis/approval/v4/approvals/:approval_code/unsubscribe",
        scopes=('approval:approval', 'approval:definition',),
        doc_url="https://open.feishu.cn/document/server-docs/approval-v4/event/event-interface/unsubscribe.md",
    ),
    "post_approval_v4_external_approvals": ApiSpec(
        title='创建三方审批定义',
        method="POST",
        path="/open-apis/approval/v4/external_approvals",
        scopes=('approval:approval', 'approval:external_approval',),
        doc_url="https://open.feishu.cn/document/server-docs/approval-v4/external_approval/create.md",
    ),
    "get_approval_v4_external_approvals_by_approval_code": ApiSpec(
        title='查看指定三方审批定义',
        method="GET",
        path="/open-apis/approval/v4/external_approvals/:approval_code",
        scopes=('approval:approval', 'approval:external_approval',),
        doc_url="https://open.feishu.cn/document/approval-v4/external_approval/get.md",
    ),
    "post_approval_v4_external_instances": ApiSpec(
        title='同步三方审批实例',
        method="POST",
        path="/open-apis/approval/v4/external_instances",
        scopes=('approval:approval', 'approval:external_instance',),
        doc_url="https://open.feishu.cn/document/server-docs/approval-v4/external_instance/create.md",
    ),
    "post_approval_v4_external_instances_check": ApiSpec(
        title='校验三方审批实例',
        method="POST",
        path="/open-apis/approval/v4/external_instances/check",
        scopes=('approval:approval', 'approval:approval:readonly', 'approval:external_instance',),
        doc_url="https://open.feishu.cn/document/server-docs/approval-v4/external_instance/check.md",
    ),
    "get_approval_v4_external_tasks": ApiSpec(
        title='获取三方审批任务状态',
        method="GET",
        path="/open-apis/approval/v4/external_tasks",
        scopes=('approval:approval', 'approval:approval:readonly', 'approval:external_task',),
        doc_url="https://open.feishu.cn/document/server-docs/approval-v4/external_task/list.md",
    ),
    "get_approval_v4_instances": ApiSpec(
        title='批量获取审批实例 ID',
        method="GET",
        path="/open-apis/approval/v4/instances",
        scopes=('approval:approval', 'approval:approval:readonly', 'approval:instance',),
        doc_url="https://open.feishu.cn/document/server-docs/approval-v4/instance/list.md",
    ),
    "post_approval_v4_instances": ApiSpec(
        title='创建审批实例',
        method="POST",
        path="/open-apis/approval/v4/instances",
        scopes=('approval:approval', 'approval:instance',),
        doc_url="https://open.feishu.cn/document/server-docs/approval-v4/instance/create.md",
    ),
    "get_approval_v4_instances_by_instance_id": ApiSpec(
        title='获取单个审批实例详情',
        method="GET",
        path="/open-apis/approval/v4/instances/:instance_id",
        scopes=('approval:approval', 'approval:approval:readonly', 'approval:instance',),
        doc_url="https://open.feishu.cn/document/server-docs/approval-v4/instance/get.md",
    ),
    "get_approval_v4_instances_by_instance_id_comments": ApiSpec(
        title='获取评论',
        method="GET",
        path="/open-apis/approval/v4/instances/:instance_id/comments",
        scopes=('approval:approval', 'approval:approval:readonly', 'approval:instance.comment',),
        doc_url="https://open.feishu.cn/document/server-docs/approval-v4/instance-comment/list.md",
    ),
    "post_approval_v4_instances_by_instance_id_comments": ApiSpec(
        title='创建评论',
        method="POST",
        path="/open-apis/approval/v4/instances/:instance_id/comments",
        scopes=('approval:approval', 'approval:instance.comment',),
        doc_url="https://open.feishu.cn/document/server-docs/approval-v4/instance-comment/create.md",
    ),
    "delete_approval_v4_instances_by_instance_id_comments_by_comment_id": ApiSpec(
        title='删除评论',
        method="DELETE",
        path="/open-apis/approval/v4/instances/:instance_id/comments/:comment_id",
        scopes=('approval:approval', 'approval:instance.comment',),
        doc_url="https://open.feishu.cn/document/server-docs/approval-v4/instance-comment/delete.md",
    ),
    "post_approval_v4_instances_by_instance_id_comments_remove": ApiSpec(
        title='清空评论',
        method="POST",
        path="/open-apis/approval/v4/instances/:instance_id/comments/remove",
        scopes=('approval:approval', 'approval:instance.comment',),
        doc_url="https://open.feishu.cn/document/server-docs/approval-v4/instance-comment/remove.md",
    ),
    "post_approval_v4_instances_add_sign": ApiSpec(
        title='审批任务加签',
        method="POST",
        path="/open-apis/approval/v4/instances/add_sign",
        scopes=('approval:approval:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/approval-v4/task/approval-task-addsign.md",
    ),
    "post_approval_v4_instances_cancel": ApiSpec(
        title='撤回审批实例',
        method="POST",
        path="/open-apis/approval/v4/instances/cancel",
        scopes=('approval:approval', 'approval:approval:readonly', 'approval:instance',),
        doc_url="https://open.feishu.cn/document/server-docs/approval-v4/instance/cancel.md",
    ),
    "post_approval_v4_instances_cc": ApiSpec(
        title='抄送审批实例',
        method="POST",
        path="/open-apis/approval/v4/instances/cc",
        scopes=('approval:approval', 'approval:approval:readonly', 'approval:instance',),
        doc_url="https://open.feishu.cn/document/server-docs/approval-v4/instance/cc.md",
    ),
    "post_approval_v4_instances_preview": ApiSpec(
        title='预览审批流程',
        method="POST",
        path="/open-apis/approval/v4/instances/preview",
        scopes=('approval:approval:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/approval-v4/instance/approval-preview.md",
    ),
    "post_approval_v4_instances_query": ApiSpec(
        title='查询实例列表',
        method="POST",
        path="/open-apis/approval/v4/instances/query",
        scopes=('approval:approval.list:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/approval-v4/approval-search/query-2.md",
    ),
    "post_approval_v4_instances_search_cc": ApiSpec(
        title='查询抄送列表',
        method="POST",
        path="/open-apis/approval/v4/instances/search_cc",
        scopes=('approval:approval.list:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/approval-v4/approval-search/search_cc.md",
    ),
    "post_approval_v4_instances_specified_rollback": ApiSpec(
        title='退回审批任务',
        method="POST",
        path="/open-apis/approval/v4/instances/specified_rollback",
        scopes=('approval:approval', 'approval:approval:readonly', 'approval:task',),
        doc_url="https://open.feishu.cn/document/server-docs/approval-v4/task/specified_rollback.md",
    ),
    "post_approval_v4_tasks_approve": ApiSpec(
        title='同意审批任务',
        method="POST",
        path="/open-apis/approval/v4/tasks/approve",
        scopes=('approval:approval', 'approval:approval:readonly', 'approval:task',),
        doc_url="https://open.feishu.cn/document/server-docs/approval-v4/task/approve.md",
    ),
    "get_approval_v4_tasks_query": ApiSpec(
        title='查询用户的任务列表',
        method="GET",
        path="/open-apis/approval/v4/tasks/query",
        scopes=('approval:approval:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/approval-v4/approval-search/query.md",
    ),
    "post_approval_v4_tasks_reject": ApiSpec(
        title='拒绝审批任务',
        method="POST",
        path="/open-apis/approval/v4/tasks/reject",
        scopes=('approval:approval', 'approval:approval:readonly', 'approval:task',),
        doc_url="https://open.feishu.cn/document/server-docs/approval-v4/task/reject.md",
    ),
    "post_approval_v4_tasks_resubmit": ApiSpec(
        title='重新提交审批任务',
        method="POST",
        path="/open-apis/approval/v4/tasks/resubmit",
        scopes=('approval:approval', 'approval:approval:readonly', 'approval:task',),
        doc_url="https://open.feishu.cn/document/server-docs/approval-v4/task/resubmit.md",
    ),
    "post_approval_v4_tasks_search": ApiSpec(
        title='查询任务列表',
        method="POST",
        path="/open-apis/approval/v4/tasks/search",
        scopes=('approval:approval.list:readonly', 'approval:approval:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/approval-v4/approval-search/search.md",
    ),
    "post_approval_v4_tasks_transfer": ApiSpec(
        title='转交审批任务',
        method="POST",
        path="/open-apis/approval/v4/tasks/transfer",
        scopes=('approval:approval', 'approval:approval:readonly', 'approval:task',),
        doc_url="https://open.feishu.cn/document/server-docs/approval-v4/task/transfer.md",
    ),
}


class ApprovalEndpoints(EndpointGroup):
    module = "审批"
    api_index = API_INDEX

    def post_approval_v1_message_send(self, *, path_params=None, query=None, body=None):
        """发送审批 Bot 消息 · POST /open-apis/approval/v1/message/send"""
        return self._call("post_approval_v1_message_send", path_params=path_params, query=query, body=body)

    def post_approval_v1_message_update(self, *, path_params=None, query=None, body=None):
        """更新审批 Bot 消息 · POST /open-apis/approval/v1/message/update"""
        return self._call("post_approval_v1_message_update", path_params=path_params, query=query, body=body)

    def post_approval_v4_approvals(self, *, path_params=None, query=None, body=None):
        """创建审批定义 · POST /open-apis/approval/v4/approvals"""
        return self._call("post_approval_v4_approvals", path_params=path_params, query=query, body=body)

    def get_approval_v4_approvals_by_approval_code(self, *, path_params=None, query=None, body=None):
        """查看指定审批定义 · GET /open-apis/approval/v4/approvals/:approval_code"""
        return self._call("get_approval_v4_approvals_by_approval_code", path_params=path_params, query=query, body=body)

    def post_approval_v4_approvals_by_approval_code_subscribe(self, *, path_params=None, query=None, body=None):
        """订阅审批事件 · POST /open-apis/approval/v4/approvals/:approval_code/subscribe"""
        return self._call("post_approval_v4_approvals_by_approval_code_subscribe", path_params=path_params, query=query, body=body)

    def post_approval_v4_approvals_by_approval_code_unsubscribe(self, *, path_params=None, query=None, body=None):
        """取消订阅审批事件 · POST /open-apis/approval/v4/approvals/:approval_code/unsubscribe"""
        return self._call("post_approval_v4_approvals_by_approval_code_unsubscribe", path_params=path_params, query=query, body=body)

    def post_approval_v4_external_approvals(self, *, path_params=None, query=None, body=None):
        """创建三方审批定义 · POST /open-apis/approval/v4/external_approvals"""
        return self._call("post_approval_v4_external_approvals", path_params=path_params, query=query, body=body)

    def get_approval_v4_external_approvals_by_approval_code(self, *, path_params=None, query=None, body=None):
        """查看指定三方审批定义 · GET /open-apis/approval/v4/external_approvals/:approval_code"""
        return self._call("get_approval_v4_external_approvals_by_approval_code", path_params=path_params, query=query, body=body)

    def post_approval_v4_external_instances(self, *, path_params=None, query=None, body=None):
        """同步三方审批实例 · POST /open-apis/approval/v4/external_instances"""
        return self._call("post_approval_v4_external_instances", path_params=path_params, query=query, body=body)

    def post_approval_v4_external_instances_check(self, *, path_params=None, query=None, body=None):
        """校验三方审批实例 · POST /open-apis/approval/v4/external_instances/check"""
        return self._call("post_approval_v4_external_instances_check", path_params=path_params, query=query, body=body)

    def get_approval_v4_external_tasks(self, *, path_params=None, query=None, body=None):
        """获取三方审批任务状态 · GET /open-apis/approval/v4/external_tasks"""
        return self._call("get_approval_v4_external_tasks", path_params=path_params, query=query, body=body)

    def get_approval_v4_instances(self, *, path_params=None, query=None, body=None):
        """批量获取审批实例 ID · GET /open-apis/approval/v4/instances"""
        return self._call("get_approval_v4_instances", path_params=path_params, query=query, body=body)

    def post_approval_v4_instances(self, *, path_params=None, query=None, body=None):
        """创建审批实例 · POST /open-apis/approval/v4/instances"""
        return self._call("post_approval_v4_instances", path_params=path_params, query=query, body=body)

    def get_approval_v4_instances_by_instance_id(self, *, path_params=None, query=None, body=None):
        """获取单个审批实例详情 · GET /open-apis/approval/v4/instances/:instance_id"""
        return self._call("get_approval_v4_instances_by_instance_id", path_params=path_params, query=query, body=body)

    def get_approval_v4_instances_by_instance_id_comments(self, *, path_params=None, query=None, body=None):
        """获取评论 · GET /open-apis/approval/v4/instances/:instance_id/comments"""
        return self._call("get_approval_v4_instances_by_instance_id_comments", path_params=path_params, query=query, body=body)

    def post_approval_v4_instances_by_instance_id_comments(self, *, path_params=None, query=None, body=None):
        """创建评论 · POST /open-apis/approval/v4/instances/:instance_id/comments"""
        return self._call("post_approval_v4_instances_by_instance_id_comments", path_params=path_params, query=query, body=body)

    def delete_approval_v4_instances_by_instance_id_comments_by_comment_id(self, *, path_params=None, query=None, body=None):
        """删除评论 · DELETE /open-apis/approval/v4/instances/:instance_id/comments/:comment_id"""
        return self._call("delete_approval_v4_instances_by_instance_id_comments_by_comment_id", path_params=path_params, query=query, body=body)

    def post_approval_v4_instances_by_instance_id_comments_remove(self, *, path_params=None, query=None, body=None):
        """清空评论 · POST /open-apis/approval/v4/instances/:instance_id/comments/remove"""
        return self._call("post_approval_v4_instances_by_instance_id_comments_remove", path_params=path_params, query=query, body=body)

    def post_approval_v4_instances_add_sign(self, *, path_params=None, query=None, body=None):
        """审批任务加签 · POST /open-apis/approval/v4/instances/add_sign"""
        return self._call("post_approval_v4_instances_add_sign", path_params=path_params, query=query, body=body)

    def post_approval_v4_instances_cancel(self, *, path_params=None, query=None, body=None):
        """撤回审批实例 · POST /open-apis/approval/v4/instances/cancel"""
        return self._call("post_approval_v4_instances_cancel", path_params=path_params, query=query, body=body)

    def post_approval_v4_instances_cc(self, *, path_params=None, query=None, body=None):
        """抄送审批实例 · POST /open-apis/approval/v4/instances/cc"""
        return self._call("post_approval_v4_instances_cc", path_params=path_params, query=query, body=body)

    def post_approval_v4_instances_preview(self, *, path_params=None, query=None, body=None):
        """预览审批流程 · POST /open-apis/approval/v4/instances/preview"""
        return self._call("post_approval_v4_instances_preview", path_params=path_params, query=query, body=body)

    def post_approval_v4_instances_query(self, *, path_params=None, query=None, body=None):
        """查询实例列表 · POST /open-apis/approval/v4/instances/query"""
        return self._call("post_approval_v4_instances_query", path_params=path_params, query=query, body=body)

    def post_approval_v4_instances_search_cc(self, *, path_params=None, query=None, body=None):
        """查询抄送列表 · POST /open-apis/approval/v4/instances/search_cc"""
        return self._call("post_approval_v4_instances_search_cc", path_params=path_params, query=query, body=body)

    def post_approval_v4_instances_specified_rollback(self, *, path_params=None, query=None, body=None):
        """退回审批任务 · POST /open-apis/approval/v4/instances/specified_rollback"""
        return self._call("post_approval_v4_instances_specified_rollback", path_params=path_params, query=query, body=body)

    def post_approval_v4_tasks_approve(self, *, path_params=None, query=None, body=None):
        """同意审批任务 · POST /open-apis/approval/v4/tasks/approve"""
        return self._call("post_approval_v4_tasks_approve", path_params=path_params, query=query, body=body)

    def get_approval_v4_tasks_query(self, *, path_params=None, query=None, body=None):
        """查询用户的任务列表 · GET /open-apis/approval/v4/tasks/query"""
        return self._call("get_approval_v4_tasks_query", path_params=path_params, query=query, body=body)

    def post_approval_v4_tasks_reject(self, *, path_params=None, query=None, body=None):
        """拒绝审批任务 · POST /open-apis/approval/v4/tasks/reject"""
        return self._call("post_approval_v4_tasks_reject", path_params=path_params, query=query, body=body)

    def post_approval_v4_tasks_resubmit(self, *, path_params=None, query=None, body=None):
        """重新提交审批任务 · POST /open-apis/approval/v4/tasks/resubmit"""
        return self._call("post_approval_v4_tasks_resubmit", path_params=path_params, query=query, body=body)

    def post_approval_v4_tasks_search(self, *, path_params=None, query=None, body=None):
        """查询任务列表 · POST /open-apis/approval/v4/tasks/search"""
        return self._call("post_approval_v4_tasks_search", path_params=path_params, query=query, body=body)

    def post_approval_v4_tasks_transfer(self, *, path_params=None, query=None, body=None):
        """转交审批任务 · POST /open-apis/approval/v4/tasks/transfer"""
        return self._call("post_approval_v4_tasks_transfer", path_params=path_params, query=query, body=body)
