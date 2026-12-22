"""飞书 · 消息 API 端点（自动生成，勿手工修改）。

来源：https://open.feishu.cn/document/server-docs/api-call-guide/server-api-list
"""

from __future__ import annotations

from ._base import ApiSpec, EndpointGroup


API_INDEX: dict[str, ApiSpec] = {
    "post_ephemeral_v1_delete": ApiSpec(
        title='删除仅特定人可见的消息卡片',
        method="POST",
        path="/open-apis/ephemeral/v1/delete",
        scopes=('im:message', 'im:message:send_as_bot', 'im:message:update',),
        doc_url="https://open.feishu.cn/document/server-docs/im-v1/message-card/delete-message-cards-that-are-only-visible-to-certain-people.md",
    ),
    "post_ephemeral_v1_send": ApiSpec(
        title='发送仅特定人可见的消息卡片',
        method="POST",
        path="/open-apis/ephemeral/v1/send",
        scopes=('im:message', 'im:message:send_as_bot', 'im:message:update',),
        doc_url="https://open.feishu.cn/document/server-docs/im-v1/message-card/send-message-cards-that-are-only-visible-to-certain-people.md",
    ),
    "delete_im_v1_batch_messages_by_batch_message_id": ApiSpec(
        title='批量撤回消息',
        method="DELETE",
        path="/open-apis/im/v1/batch_messages/:batch_message_id",
        scopes=('im:message:send_multi_depts', 'im:message:send_multi_users',),
        doc_url="https://open.feishu.cn/document/server-docs/im-v1/batch_message/delete.md",
    ),
    "get_im_v1_batch_messages_by_batch_message_id_get_progress": ApiSpec(
        title='查询批量消息整体进度',
        method="GET",
        path="/open-apis/im/v1/batch_messages/:batch_message_id/get_progress",
        scopes=('im:message:send_multi_depts', 'im:message:send_multi_users',),
        doc_url="https://open.feishu.cn/document/server-docs/im-v1/batch_message/get_progress.md",
    ),
    "get_im_v1_batch_messages_by_batch_message_id_read_user": ApiSpec(
        title='查询批量消息推送和阅读人数',
        method="GET",
        path="/open-apis/im/v1/batch_messages/:batch_message_id/read_user",
        scopes=('im:message:send_multi_depts', 'im:message:send_multi_users',),
        doc_url="https://open.feishu.cn/document/server-docs/im-v1/batch_message/read_user.md",
    ),
    "post_im_v1_files": ApiSpec(
        title='上传文件',
        method="POST",
        path="/open-apis/im/v1/files",
        scopes=('im:resource', 'im:resource:upload',),
        doc_url="https://open.feishu.cn/document/server-docs/im-v1/file/create.md",
    ),
    "get_im_v1_files_by_file_key": ApiSpec(
        title='下载文件',
        method="GET",
        path="/open-apis/im/v1/files/:file_key",
        scopes=(),
        doc_url="https://open.feishu.cn/document/server-docs/im-v1/file/get.md",
    ),
    "post_im_v1_images": ApiSpec(
        title='上传图片',
        method="POST",
        path="/open-apis/im/v1/images",
        scopes=('im:resource', 'im:resource:upload',),
        doc_url="https://open.feishu.cn/document/server-docs/im-v1/image/create.md",
    ),
    "get_im_v1_images_by_image_key": ApiSpec(
        title='下载图片',
        method="GET",
        path="/open-apis/im/v1/images/:image_key",
        scopes=(),
        doc_url="https://open.feishu.cn/document/server-docs/im-v1/image/get.md",
    ),
    "get_im_v1_messages": ApiSpec(
        title='获取会话历史消息',
        method="GET",
        path="/open-apis/im/v1/messages",
        scopes=('im:message', 'im:message.history:readonly', 'im:message:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/im-v1/message/list.md",
    ),
    "post_im_v1_messages": ApiSpec(
        title='发送消息',
        method="POST",
        path="/open-apis/im/v1/messages",
        scopes=('im:message', 'im:message:send', 'im:message:send_as_bot',),
        doc_url="https://open.feishu.cn/document/server-docs/im-v1/message/create.md",
    ),
    "delete_im_v1_messages_by_message_id": ApiSpec(
        title='撤回消息',
        method="DELETE",
        path="/open-apis/im/v1/messages/:message_id",
        scopes=('im:message', 'im:message:recall', 'im:message:send_as_bot',),
        doc_url="https://open.feishu.cn/document/server-docs/im-v1/message/delete.md",
    ),
    "get_im_v1_messages_by_message_id": ApiSpec(
        title='获取指定消息的内容',
        method="GET",
        path="/open-apis/im/v1/messages/:message_id",
        scopes=('im:message', 'im:message:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/im-v1/message/get.md",
    ),
    "patch_im_v1_messages_by_message_id": ApiSpec(
        title='更新已发送的消息卡片',
        method="PATCH",
        path="/open-apis/im/v1/messages/:message_id",
        scopes=('im:message', 'im:message:send_as_bot', 'im:message:update',),
        doc_url="https://open.feishu.cn/document/server-docs/im-v1/message-card/patch.md",
    ),
    "put_im_v1_messages_by_message_id": ApiSpec(
        title='编辑消息',
        method="PUT",
        path="/open-apis/im/v1/messages/:message_id",
        scopes=('im:message', 'im:message:send_as_bot', 'im:message:update',),
        doc_url="https://open.feishu.cn/document/server-docs/im-v1/message/update.md",
    ),
    "post_im_v1_messages_by_message_id_forward": ApiSpec(
        title='转发消息',
        method="POST",
        path="/open-apis/im/v1/messages/:message_id/forward",
        scopes=('im:message', 'im:message:send_as_bot',),
        doc_url="https://open.feishu.cn/document/server-docs/im-v1/message/forward.md",
    ),
    "post_im_v1_messages_by_message_id_push_follow_up": ApiSpec(
        title='添加跟随气泡',
        method="POST",
        path="/open-apis/im/v1/messages/:message_id/push_follow_up",
        scopes=('im:message', 'im:message:send_as_bot',),
        doc_url="https://open.feishu.cn/document/im-v1/message/push_follow_up.md",
    ),
    "get_im_v1_messages_by_message_id_reactions": ApiSpec(
        title='获取消息表情回复',
        method="GET",
        path="/open-apis/im/v1/messages/:message_id/reactions",
        scopes=('im:message.reactions:read', 'im:message:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/im-v1/message-reaction/list.md",
    ),
    "post_im_v1_messages_by_message_id_reactions": ApiSpec(
        title='添加消息表情回复',
        method="POST",
        path="/open-apis/im/v1/messages/:message_id/reactions",
        scopes=('im:message', 'im:message.reactions:write_only',),
        doc_url="https://open.feishu.cn/document/server-docs/im-v1/message-reaction/create.md",
    ),
    "delete_im_v1_messages_by_message_id_reactions_by_reaction_id": ApiSpec(
        title='删除消息表情回复',
        method="DELETE",
        path="/open-apis/im/v1/messages/:message_id/reactions/:reaction_id",
        scopes=('im:message', 'im:message.reactions:write_only',),
        doc_url="https://open.feishu.cn/document/server-docs/im-v1/message-reaction/delete.md",
    ),
    "get_im_v1_messages_by_message_id_read_users": ApiSpec(
        title='查询消息已读信息',
        method="GET",
        path="/open-apis/im/v1/messages/:message_id/read_users",
        scopes=('im:message', 'im:message:basic', 'im:message:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/im-v1/message/read_users.md",
    ),
    "post_im_v1_messages_by_message_id_reply": ApiSpec(
        title='回复消息',
        method="POST",
        path="/open-apis/im/v1/messages/:message_id/reply",
        scopes=('im:message', 'im:message:send', 'im:message:send_as_bot',),
        doc_url="https://open.feishu.cn/document/server-docs/im-v1/message/reply.md",
    ),
    "get_im_v1_messages_by_message_id_resources_by_file_key": ApiSpec(
        title='获取消息中的资源文件',
        method="GET",
        path="/open-apis/im/v1/messages/:message_id/resources/:file_key",
        scopes=('im:message', 'im:message.history:readonly', 'im:message:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/im-v1/message/get-2.md",
    ),
    "patch_im_v1_messages_by_message_id_urgent_app": ApiSpec(
        title='发送应用内加急',
        method="PATCH",
        path="/open-apis/im/v1/messages/:message_id/urgent_app",
        scopes=('im:message.urgent', 'im:message.urgent:app_send',),
        doc_url="https://open.feishu.cn/document/server-docs/im-v1/buzz-messages/urgent_app.md",
    ),
    "patch_im_v1_messages_by_message_id_urgent_phone": ApiSpec(
        title='发送电话加急',
        method="PATCH",
        path="/open-apis/im/v1/messages/:message_id/urgent_phone",
        scopes=('im:message.urgent:phone', 'im:message.urgent:phone_send',),
        doc_url="https://open.feishu.cn/document/server-docs/im-v1/buzz-messages/urgent_phone.md",
    ),
    "patch_im_v1_messages_by_message_id_urgent_sms": ApiSpec(
        title='发送短信加急',
        method="PATCH",
        path="/open-apis/im/v1/messages/:message_id/urgent_sms",
        scopes=('im:message.urgent:sms', 'im:message.urgent:sms_send',),
        doc_url="https://open.feishu.cn/document/server-docs/im-v1/buzz-messages/urgent_sms.md",
    ),
    "post_im_v1_messages_merge_forward": ApiSpec(
        title='合并转发消息',
        method="POST",
        path="/open-apis/im/v1/messages/merge_forward",
        scopes=('im:message', 'im:message:send_as_bot',),
        doc_url="https://open.feishu.cn/document/server-docs/im-v1/message/merge_forward.md",
    ),
    "get_im_v1_pins": ApiSpec(
        title='获取群内 Pin 消息',
        method="GET",
        path="/open-apis/im/v1/pins",
        scopes=('im:message', 'im:message.pins:read', 'im:message:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/im-v1/pin/list.md",
    ),
    "post_im_v1_pins": ApiSpec(
        title='Pin 消息',
        method="POST",
        path="/open-apis/im/v1/pins",
        scopes=('im:message', 'im:message.pins:write_only', 'im:message:send_as_bot',),
        doc_url="https://open.feishu.cn/document/server-docs/im-v1/pin/create.md",
    ),
    "delete_im_v1_pins_by_message_id": ApiSpec(
        title='移除 Pin 消息',
        method="DELETE",
        path="/open-apis/im/v1/pins/:message_id",
        scopes=('im:message', 'im:message.pins:write_only', 'im:message:send_as_bot',),
        doc_url="https://open.feishu.cn/document/server-docs/im-v1/pin/delete.md",
    ),
    "post_im_v1_threads_by_thread_id_forward": ApiSpec(
        title='转发话题',
        method="POST",
        path="/open-apis/im/v1/threads/:thread_id/forward",
        scopes=('im:message', 'im:message:send_as_bot',),
        doc_url="https://open.feishu.cn/document/im-v1/message/forward-2.md",
    ),
    "post_im_v2_url_previews_batch_update": ApiSpec(
        title='更新 URL 预览',
        method="POST",
        path="/open-apis/im/v2/url_previews/batch_update",
        scopes=('im:url_preview.update',),
        doc_url="https://open.feishu.cn/document/im-v1/url_preview/batch_update.md",
    ),
    "post_interactive_v1_card_update": ApiSpec(
        title='延时更新消息卡片',
        method="POST",
        path="/open-apis/interactive/v1/card/update",
        scopes=('im:message', 'im:message:send_as_bot', 'im:message:update',),
        doc_url="https://open.feishu.cn/document/server-docs/im-v1/message-card/delay-update-message-card.md",
    ),
    "post_message_v4_batch_send": ApiSpec(
        title='批量发送消息',
        method="POST",
        path="/open-apis/message/v4/batch_send/",
        scopes=('im:message', 'im:message:send_as_bot', 'im:message:send_multi_depts', 'im:message:send_multi_users',),
        doc_url="https://open.feishu.cn/document/server-docs/im-v1/batch_message/send-messages-in-batches.md",
    ),
}


class ImEndpoints(EndpointGroup):
    module = "消息"
    api_index = API_INDEX

    def post_ephemeral_v1_delete(self, *, path_params=None, query=None, body=None):
        """删除仅特定人可见的消息卡片 · POST /open-apis/ephemeral/v1/delete"""
        return self._call("post_ephemeral_v1_delete", path_params=path_params, query=query, body=body)

    def post_ephemeral_v1_send(self, *, path_params=None, query=None, body=None):
        """发送仅特定人可见的消息卡片 · POST /open-apis/ephemeral/v1/send"""
        return self._call("post_ephemeral_v1_send", path_params=path_params, query=query, body=body)

    def delete_im_v1_batch_messages_by_batch_message_id(self, *, path_params=None, query=None, body=None):
        """批量撤回消息 · DELETE /open-apis/im/v1/batch_messages/:batch_message_id"""
        return self._call("delete_im_v1_batch_messages_by_batch_message_id", path_params=path_params, query=query, body=body)

    def get_im_v1_batch_messages_by_batch_message_id_get_progress(self, *, path_params=None, query=None, body=None):
        """查询批量消息整体进度 · GET /open-apis/im/v1/batch_messages/:batch_message_id/get_progress"""
        return self._call("get_im_v1_batch_messages_by_batch_message_id_get_progress", path_params=path_params, query=query, body=body)

    def get_im_v1_batch_messages_by_batch_message_id_read_user(self, *, path_params=None, query=None, body=None):
        """查询批量消息推送和阅读人数 · GET /open-apis/im/v1/batch_messages/:batch_message_id/read_user"""
        return self._call("get_im_v1_batch_messages_by_batch_message_id_read_user", path_params=path_params, query=query, body=body)

    def post_im_v1_files(self, *, path_params=None, query=None, body=None):
        """上传文件 · POST /open-apis/im/v1/files"""
        return self._call("post_im_v1_files", path_params=path_params, query=query, body=body)

    def get_im_v1_files_by_file_key(self, *, path_params=None, query=None, body=None):
        """下载文件 · GET /open-apis/im/v1/files/:file_key"""
        return self._call("get_im_v1_files_by_file_key", path_params=path_params, query=query, body=body)

    def post_im_v1_images(self, *, path_params=None, query=None, body=None):
        """上传图片 · POST /open-apis/im/v1/images"""
        return self._call("post_im_v1_images", path_params=path_params, query=query, body=body)

    def get_im_v1_images_by_image_key(self, *, path_params=None, query=None, body=None):
        """下载图片 · GET /open-apis/im/v1/images/:image_key"""
        return self._call("get_im_v1_images_by_image_key", path_params=path_params, query=query, body=body)

    def get_im_v1_messages(self, *, path_params=None, query=None, body=None):
        """获取会话历史消息 · GET /open-apis/im/v1/messages"""
        return self._call("get_im_v1_messages", path_params=path_params, query=query, body=body)

    def post_im_v1_messages(self, *, path_params=None, query=None, body=None):
        """发送消息 · POST /open-apis/im/v1/messages"""
        return self._call("post_im_v1_messages", path_params=path_params, query=query, body=body)

    def delete_im_v1_messages_by_message_id(self, *, path_params=None, query=None, body=None):
        """撤回消息 · DELETE /open-apis/im/v1/messages/:message_id"""
        return self._call("delete_im_v1_messages_by_message_id", path_params=path_params, query=query, body=body)

    def get_im_v1_messages_by_message_id(self, *, path_params=None, query=None, body=None):
        """获取指定消息的内容 · GET /open-apis/im/v1/messages/:message_id"""
        return self._call("get_im_v1_messages_by_message_id", path_params=path_params, query=query, body=body)

    def patch_im_v1_messages_by_message_id(self, *, path_params=None, query=None, body=None):
        """更新已发送的消息卡片 · PATCH /open-apis/im/v1/messages/:message_id"""
        return self._call("patch_im_v1_messages_by_message_id", path_params=path_params, query=query, body=body)

    def put_im_v1_messages_by_message_id(self, *, path_params=None, query=None, body=None):
        """编辑消息 · PUT /open-apis/im/v1/messages/:message_id"""
        return self._call("put_im_v1_messages_by_message_id", path_params=path_params, query=query, body=body)

    def post_im_v1_messages_by_message_id_forward(self, *, path_params=None, query=None, body=None):
        """转发消息 · POST /open-apis/im/v1/messages/:message_id/forward"""
        return self._call("post_im_v1_messages_by_message_id_forward", path_params=path_params, query=query, body=body)

    def post_im_v1_messages_by_message_id_push_follow_up(self, *, path_params=None, query=None, body=None):
        """添加跟随气泡 · POST /open-apis/im/v1/messages/:message_id/push_follow_up"""
        return self._call("post_im_v1_messages_by_message_id_push_follow_up", path_params=path_params, query=query, body=body)

    def get_im_v1_messages_by_message_id_reactions(self, *, path_params=None, query=None, body=None):
        """获取消息表情回复 · GET /open-apis/im/v1/messages/:message_id/reactions"""
        return self._call("get_im_v1_messages_by_message_id_reactions", path_params=path_params, query=query, body=body)

    def post_im_v1_messages_by_message_id_reactions(self, *, path_params=None, query=None, body=None):
        """添加消息表情回复 · POST /open-apis/im/v1/messages/:message_id/reactions"""
        return self._call("post_im_v1_messages_by_message_id_reactions", path_params=path_params, query=query, body=body)

    def delete_im_v1_messages_by_message_id_reactions_by_reaction_id(self, *, path_params=None, query=None, body=None):
        """删除消息表情回复 · DELETE /open-apis/im/v1/messages/:message_id/reactions/:reaction_id"""
        return self._call("delete_im_v1_messages_by_message_id_reactions_by_reaction_id", path_params=path_params, query=query, body=body)

    def get_im_v1_messages_by_message_id_read_users(self, *, path_params=None, query=None, body=None):
        """查询消息已读信息 · GET /open-apis/im/v1/messages/:message_id/read_users"""
        return self._call("get_im_v1_messages_by_message_id_read_users", path_params=path_params, query=query, body=body)

    def post_im_v1_messages_by_message_id_reply(self, *, path_params=None, query=None, body=None):
        """回复消息 · POST /open-apis/im/v1/messages/:message_id/reply"""
        return self._call("post_im_v1_messages_by_message_id_reply", path_params=path_params, query=query, body=body)

    def get_im_v1_messages_by_message_id_resources_by_file_key(self, *, path_params=None, query=None, body=None):
        """获取消息中的资源文件 · GET /open-apis/im/v1/messages/:message_id/resources/:file_key"""
        return self._call("get_im_v1_messages_by_message_id_resources_by_file_key", path_params=path_params, query=query, body=body)

    def patch_im_v1_messages_by_message_id_urgent_app(self, *, path_params=None, query=None, body=None):
        """发送应用内加急 · PATCH /open-apis/im/v1/messages/:message_id/urgent_app"""
        return self._call("patch_im_v1_messages_by_message_id_urgent_app", path_params=path_params, query=query, body=body)

    def patch_im_v1_messages_by_message_id_urgent_phone(self, *, path_params=None, query=None, body=None):
        """发送电话加急 · PATCH /open-apis/im/v1/messages/:message_id/urgent_phone"""
        return self._call("patch_im_v1_messages_by_message_id_urgent_phone", path_params=path_params, query=query, body=body)

    def patch_im_v1_messages_by_message_id_urgent_sms(self, *, path_params=None, query=None, body=None):
        """发送短信加急 · PATCH /open-apis/im/v1/messages/:message_id/urgent_sms"""
        return self._call("patch_im_v1_messages_by_message_id_urgent_sms", path_params=path_params, query=query, body=body)

    def post_im_v1_messages_merge_forward(self, *, path_params=None, query=None, body=None):
        """合并转发消息 · POST /open-apis/im/v1/messages/merge_forward"""
        return self._call("post_im_v1_messages_merge_forward", path_params=path_params, query=query, body=body)

    def get_im_v1_pins(self, *, path_params=None, query=None, body=None):
        """获取群内 Pin 消息 · GET /open-apis/im/v1/pins"""
        return self._call("get_im_v1_pins", path_params=path_params, query=query, body=body)

    def post_im_v1_pins(self, *, path_params=None, query=None, body=None):
        """Pin 消息 · POST /open-apis/im/v1/pins"""
        return self._call("post_im_v1_pins", path_params=path_params, query=query, body=body)

    def delete_im_v1_pins_by_message_id(self, *, path_params=None, query=None, body=None):
        """移除 Pin 消息 · DELETE /open-apis/im/v1/pins/:message_id"""
        return self._call("delete_im_v1_pins_by_message_id", path_params=path_params, query=query, body=body)

    def post_im_v1_threads_by_thread_id_forward(self, *, path_params=None, query=None, body=None):
        """转发话题 · POST /open-apis/im/v1/threads/:thread_id/forward"""
        return self._call("post_im_v1_threads_by_thread_id_forward", path_params=path_params, query=query, body=body)

    def post_im_v2_url_previews_batch_update(self, *, path_params=None, query=None, body=None):
        """更新 URL 预览 · POST /open-apis/im/v2/url_previews/batch_update"""
        return self._call("post_im_v2_url_previews_batch_update", path_params=path_params, query=query, body=body)

    def post_interactive_v1_card_update(self, *, path_params=None, query=None, body=None):
        """延时更新消息卡片 · POST /open-apis/interactive/v1/card/update"""
        return self._call("post_interactive_v1_card_update", path_params=path_params, query=query, body=body)

    def post_message_v4_batch_send(self, *, path_params=None, query=None, body=None):
        """批量发送消息 · POST /open-apis/message/v4/batch_send/"""
        return self._call("post_message_v4_batch_send", path_params=path_params, query=query, body=body)
