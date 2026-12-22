"""飞书 · 群组 API 端点（自动生成，勿手工修改）。

来源：https://open.feishu.cn/document/server-docs/api-call-guide/server-api-list
"""

from __future__ import annotations

from ._base import ApiSpec, EndpointGroup


API_INDEX: dict[str, ApiSpec] = {
    "get_docx_v1_chats_by_chat_id_announcement": ApiSpec(
        title='获取群公告基本信息',
        method="GET",
        path="/open-apis/docx/v1/chats/:chat_id/announcement",
        scopes=('im:chat.announcement:read',),
        doc_url="https://open.feishu.cn/document/group/upgraded-group-announcement/chat-announcement/get.md",
    ),
    "get_docx_v1_chats_by_chat_id_announcement_blocks": ApiSpec(
        title='获取群公告所有块',
        method="GET",
        path="/open-apis/docx/v1/chats/:chat_id/announcement/blocks",
        scopes=('im:chat.announcement:read',),
        doc_url="https://open.feishu.cn/document/group/upgraded-group-announcement/chat-announcement/list.md",
    ),
    "get_docx_v1_chats_by_chat_id_announcement_blocks_by_block_id": ApiSpec(
        title='获取群公告块的内容',
        method="GET",
        path="/open-apis/docx/v1/chats/:chat_id/announcement/blocks/:block_id",
        scopes=('im:chat.announcement:read',),
        doc_url="https://open.feishu.cn/document/group/upgraded-group-announcement/chat-announcement-block/get.md",
    ),
    "get_docx_v1_chats_by_chat_id_announcement_blocks_by_block_id_children": ApiSpec(
        title='获取所有子块',
        method="GET",
        path="/open-apis/docx/v1/chats/:chat_id/announcement/blocks/:block_id/children",
        scopes=('im:chat.announcement:read',),
        doc_url="https://open.feishu.cn/document/group/upgraded-group-announcement/chat-announcement-block/get-2.md",
    ),
    "post_docx_v1_chats_by_chat_id_announcement_blocks_by_block_id_children": ApiSpec(
        title='在群公告中创建块',
        method="POST",
        path="/open-apis/docx/v1/chats/:chat_id/announcement/blocks/:block_id/children",
        scopes=('im:chat.announcement:write_only',),
        doc_url="https://open.feishu.cn/document/group/upgraded-group-announcement/chat-announcement-block/create.md",
    ),
    "delete_docx_v1_chats_by_chat_id_announcement_blocks_by_block_id_children_batch_delete": ApiSpec(
        title='删除群公告中的块',
        method="DELETE",
        path="/open-apis/docx/v1/chats/:chat_id/announcement/blocks/:block_id/children/batch_delete",
        scopes=('im:chat.announcement:write_only',),
        doc_url="https://open.feishu.cn/document/group/upgraded-group-announcement/chat-announcement-block/batch_delete.md",
    ),
    "patch_docx_v1_chats_by_chat_id_announcement_blocks_batch_update": ApiSpec(
        title='批量更新群公告块的内容',
        method="PATCH",
        path="/open-apis/docx/v1/chats/:chat_id/announcement/blocks/batch_update",
        scopes=('im:chat.announcement:write_only',),
        doc_url="https://open.feishu.cn/document/group/upgraded-group-announcement/chat-announcement-block/batch_update.md",
    ),
    "get_im_v1_chats": ApiSpec(
        title='获取用户或机器人所在的群列表',
        method="GET",
        path="/open-apis/im/v1/chats",
        scopes=('im:chat', 'im:chat.group_info:readonly', 'im:chat:read', 'im:chat:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/group/chat/list.md",
    ),
    "post_im_v1_chats": ApiSpec(
        title='创建群',
        method="POST",
        path="/open-apis/im/v1/chats",
        scopes=('im:chat', 'im:chat:create',),
        doc_url="https://open.feishu.cn/document/server-docs/group/chat/create.md",
    ),
    "delete_im_v1_chats_by_chat_id": ApiSpec(
        title='解散群',
        method="DELETE",
        path="/open-apis/im/v1/chats/:chat_id",
        scopes=('im:chat', 'im:chat:delete',),
        doc_url="https://open.feishu.cn/document/server-docs/group/chat/delete.md",
    ),
    "get_im_v1_chats_by_chat_id": ApiSpec(
        title='获取群信息',
        method="GET",
        path="/open-apis/im/v1/chats/:chat_id",
        scopes=('im:chat', 'im:chat:read', 'im:chat:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/group/chat/get-2.md",
    ),
    "put_im_v1_chats_by_chat_id": ApiSpec(
        title='更新群信息',
        method="PUT",
        path="/open-apis/im/v1/chats/:chat_id",
        scopes=('im:chat', 'im:chat:update',),
        doc_url="https://open.feishu.cn/document/server-docs/group/chat/update-2.md",
    ),
    "get_im_v1_chats_by_chat_id_announcement": ApiSpec(
        title='获取群公告信息',
        method="GET",
        path="/open-apis/im/v1/chats/:chat_id/announcement",
        scopes=('im:chat', 'im:chat.announcement:read', 'im:chat:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/group/chat-announcement/get.md",
    ),
    "patch_im_v1_chats_by_chat_id_announcement": ApiSpec(
        title='更新群公告信息',
        method="PATCH",
        path="/open-apis/im/v1/chats/:chat_id/announcement",
        scopes=('im:chat', 'im:chat.announcement:write_only',),
        doc_url="https://open.feishu.cn/document/server-docs/group/chat-announcement/patch.md",
    ),
    "post_im_v1_chats_by_chat_id_chat_tabs": ApiSpec(
        title='添加会话标签页',
        method="POST",
        path="/open-apis/im/v1/chats/:chat_id/chat_tabs",
        scopes=('im:chat', 'im:chat.tabs:write_only',),
        doc_url="https://open.feishu.cn/document/server-docs/group/chat-tab/create.md",
    ),
    "delete_im_v1_chats_by_chat_id_chat_tabs_delete_tabs": ApiSpec(
        title='删除会话标签页',
        method="DELETE",
        path="/open-apis/im/v1/chats/:chat_id/chat_tabs/delete_tabs",
        scopes=('im:chat', 'im:chat.tabs:write_only',),
        doc_url="https://open.feishu.cn/document/server-docs/group/chat-tab/delete_tabs.md",
    ),
    "get_im_v1_chats_by_chat_id_chat_tabs_list_tabs": ApiSpec(
        title='拉取会话标签页',
        method="GET",
        path="/open-apis/im/v1/chats/:chat_id/chat_tabs/list_tabs",
        scopes=('im:chat', 'im:chat.tabs:read', 'im:chat:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/group/chat-tab/list_tabs.md",
    ),
    "post_im_v1_chats_by_chat_id_chat_tabs_sort_tabs": ApiSpec(
        title='会话标签页排序',
        method="POST",
        path="/open-apis/im/v1/chats/:chat_id/chat_tabs/sort_tabs",
        scopes=('im:chat', 'im:chat.tabs:write_only',),
        doc_url="https://open.feishu.cn/document/server-docs/group/chat-tab/sort_tabs.md",
    ),
    "post_im_v1_chats_by_chat_id_chat_tabs_update_tabs": ApiSpec(
        title='更新会话标签页',
        method="POST",
        path="/open-apis/im/v1/chats/:chat_id/chat_tabs/update_tabs",
        scopes=('im:chat', 'im:chat.tabs:write_only',),
        doc_url="https://open.feishu.cn/document/server-docs/group/chat-tab/update_tabs.md",
    ),
    "post_im_v1_chats_by_chat_id_link": ApiSpec(
        title='获取群分享链接',
        method="POST",
        path="/open-apis/im/v1/chats/:chat_id/link",
        scopes=('im:chat', 'im:chat:read', 'im:chat:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/group/chat/link.md",
    ),
    "post_im_v1_chats_by_chat_id_managers_add_managers": ApiSpec(
        title='指定群管理员',
        method="POST",
        path="/open-apis/im/v1/chats/:chat_id/managers/add_managers",
        scopes=('im:chat', 'im:chat.managers:write_only',),
        doc_url="https://open.feishu.cn/document/server-docs/group/chat-member/add_managers.md",
    ),
    "post_im_v1_chats_by_chat_id_managers_delete_managers": ApiSpec(
        title='删除群管理员',
        method="POST",
        path="/open-apis/im/v1/chats/:chat_id/managers/delete_managers",
        scopes=('im:chat', 'im:chat.managers:write_only',),
        doc_url="https://open.feishu.cn/document/server-docs/group/chat-member/delete_managers.md",
    ),
    "delete_im_v1_chats_by_chat_id_members": ApiSpec(
        title='将用户或机器人移出群聊',
        method="DELETE",
        path="/open-apis/im/v1/chats/:chat_id/members",
        scopes=('im:chat', 'im:chat.members:write_only',),
        doc_url="https://open.feishu.cn/document/server-docs/group/chat-member/delete.md",
    ),
    "get_im_v1_chats_by_chat_id_members": ApiSpec(
        title='获取群成员列表',
        method="GET",
        path="/open-apis/im/v1/chats/:chat_id/members",
        scopes=('im:chat', 'im:chat.group_info:readonly', 'im:chat.members:read', 'im:chat:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/group/chat-member/get.md",
    ),
    "post_im_v1_chats_by_chat_id_members": ApiSpec(
        title='将用户或机器人拉入群聊',
        method="POST",
        path="/open-apis/im/v1/chats/:chat_id/members",
        scopes=('im:chat', 'im:chat.members:write_only',),
        doc_url="https://open.feishu.cn/document/server-docs/group/chat-member/create.md",
    ),
    "get_im_v1_chats_by_chat_id_members_is_in_chat": ApiSpec(
        title='判断用户或机器人是否在群里',
        method="GET",
        path="/open-apis/im/v1/chats/:chat_id/members/is_in_chat",
        scopes=('im:chat', 'im:chat.group_info:readonly', 'im:chat.members:read', 'im:chat:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/group/chat-member/is_in_chat.md",
    ),
    "patch_im_v1_chats_by_chat_id_members_me_join": ApiSpec(
        title='用户或机器人主动加入群聊',
        method="PATCH",
        path="/open-apis/im/v1/chats/:chat_id/members/me_join",
        scopes=('im:chat', 'im:chat.members:write_only',),
        doc_url="https://open.feishu.cn/document/server-docs/group/chat-member/me_join.md",
    ),
    "patch_im_v1_chats_by_chat_id_menu_items_by_menu_item_id": ApiSpec(
        title='修改群菜单元信息',
        method="PATCH",
        path="/open-apis/im/v1/chats/:chat_id/menu_items/:menu_item_id",
        scopes=('im:chat', 'im:chat.menu_tree:write_only',),
        doc_url="https://open.feishu.cn/document/server-docs/group/chat-menu_tree/patch.md",
    ),
    "delete_im_v1_chats_by_chat_id_menu_tree": ApiSpec(
        title='删除群菜单',
        method="DELETE",
        path="/open-apis/im/v1/chats/:chat_id/menu_tree",
        scopes=('im:chat', 'im:chat.menu_tree:write_only',),
        doc_url="https://open.feishu.cn/document/server-docs/group/chat-menu_tree/delete.md",
    ),
    "get_im_v1_chats_by_chat_id_menu_tree": ApiSpec(
        title='获取群菜单',
        method="GET",
        path="/open-apis/im/v1/chats/:chat_id/menu_tree",
        scopes=('im:chat', 'im:chat.menu_tree:read', 'im:chat:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/group/chat-menu_tree/get.md",
    ),
    "post_im_v1_chats_by_chat_id_menu_tree": ApiSpec(
        title='添加群菜单',
        method="POST",
        path="/open-apis/im/v1/chats/:chat_id/menu_tree",
        scopes=('im:chat', 'im:chat.menu_tree:write_only',),
        doc_url="https://open.feishu.cn/document/server-docs/group/chat-menu_tree/create.md",
    ),
    "post_im_v1_chats_by_chat_id_menu_tree_sort": ApiSpec(
        title='排序群菜单',
        method="POST",
        path="/open-apis/im/v1/chats/:chat_id/menu_tree/sort",
        scopes=('im:chat', 'im:chat.menu_tree:write_only',),
        doc_url="https://open.feishu.cn/document/server-docs/group/chat-menu_tree/sort.md",
    ),
    "get_im_v1_chats_by_chat_id_moderation": ApiSpec(
        title='获取群成员发言权限',
        method="GET",
        path="/open-apis/im/v1/chats/:chat_id/moderation",
        scopes=('im:chat', 'im:chat.moderation:read', 'im:chat:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/group/chat/get.md",
    ),
    "put_im_v1_chats_by_chat_id_moderation": ApiSpec(
        title='更新群发言权限',
        method="PUT",
        path="/open-apis/im/v1/chats/:chat_id/moderation",
        scopes=('im:chat', 'im:chat:moderation:write_only',),
        doc_url="https://open.feishu.cn/document/server-docs/group/chat/update.md",
    ),
    "post_im_v1_chats_by_chat_id_top_notice_delete_top_notice": ApiSpec(
        title='撤销群置顶',
        method="POST",
        path="/open-apis/im/v1/chats/:chat_id/top_notice/delete_top_notice",
        scopes=('im:chat', 'im:chat.top_notice:write_only',),
        doc_url="https://open.feishu.cn/document/server-docs/group/chat/delete_top_notice.md",
    ),
    "post_im_v1_chats_by_chat_id_top_notice_put_top_notice": ApiSpec(
        title='更新群置顶',
        method="POST",
        path="/open-apis/im/v1/chats/:chat_id/top_notice/put_top_notice",
        scopes=('im:chat', 'im:chat.top_notice:write_only',),
        doc_url="https://open.feishu.cn/document/server-docs/group/chat/put_top_notice.md",
    ),
    "get_im_v1_chats_search": ApiSpec(
        title='搜索对用户或机器人可见的群列表',
        method="GET",
        path="/open-apis/im/v1/chats/search",
        scopes=('im:chat', 'im:chat.group_info:readonly', 'im:chat:read', 'im:chat:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/group/chat/search.md",
    ),
}


class ChatEndpoints(EndpointGroup):
    module = "群组"
    api_index = API_INDEX

    def get_docx_v1_chats_by_chat_id_announcement(self, *, path_params=None, query=None, body=None):
        """获取群公告基本信息 · GET /open-apis/docx/v1/chats/:chat_id/announcement"""
        return self._call("get_docx_v1_chats_by_chat_id_announcement", path_params=path_params, query=query, body=body)

    def get_docx_v1_chats_by_chat_id_announcement_blocks(self, *, path_params=None, query=None, body=None):
        """获取群公告所有块 · GET /open-apis/docx/v1/chats/:chat_id/announcement/blocks"""
        return self._call("get_docx_v1_chats_by_chat_id_announcement_blocks", path_params=path_params, query=query, body=body)

    def get_docx_v1_chats_by_chat_id_announcement_blocks_by_block_id(self, *, path_params=None, query=None, body=None):
        """获取群公告块的内容 · GET /open-apis/docx/v1/chats/:chat_id/announcement/blocks/:block_id"""
        return self._call("get_docx_v1_chats_by_chat_id_announcement_blocks_by_block_id", path_params=path_params, query=query, body=body)

    def get_docx_v1_chats_by_chat_id_announcement_blocks_by_block_id_children(self, *, path_params=None, query=None, body=None):
        """获取所有子块 · GET /open-apis/docx/v1/chats/:chat_id/announcement/blocks/:block_id/children"""
        return self._call("get_docx_v1_chats_by_chat_id_announcement_blocks_by_block_id_children", path_params=path_params, query=query, body=body)

    def post_docx_v1_chats_by_chat_id_announcement_blocks_by_block_id_children(self, *, path_params=None, query=None, body=None):
        """在群公告中创建块 · POST /open-apis/docx/v1/chats/:chat_id/announcement/blocks/:block_id/children"""
        return self._call("post_docx_v1_chats_by_chat_id_announcement_blocks_by_block_id_children", path_params=path_params, query=query, body=body)

    def delete_docx_v1_chats_by_chat_id_announcement_blocks_by_block_id_children_batch_delete(self, *, path_params=None, query=None, body=None):
        """删除群公告中的块 · DELETE /open-apis/docx/v1/chats/:chat_id/announcement/blocks/:block_id/children/batch_delete"""
        return self._call("delete_docx_v1_chats_by_chat_id_announcement_blocks_by_block_id_children_batch_delete", path_params=path_params, query=query, body=body)

    def patch_docx_v1_chats_by_chat_id_announcement_blocks_batch_update(self, *, path_params=None, query=None, body=None):
        """批量更新群公告块的内容 · PATCH /open-apis/docx/v1/chats/:chat_id/announcement/blocks/batch_update"""
        return self._call("patch_docx_v1_chats_by_chat_id_announcement_blocks_batch_update", path_params=path_params, query=query, body=body)

    def get_im_v1_chats(self, *, path_params=None, query=None, body=None):
        """获取用户或机器人所在的群列表 · GET /open-apis/im/v1/chats"""
        return self._call("get_im_v1_chats", path_params=path_params, query=query, body=body)

    def post_im_v1_chats(self, *, path_params=None, query=None, body=None):
        """创建群 · POST /open-apis/im/v1/chats"""
        return self._call("post_im_v1_chats", path_params=path_params, query=query, body=body)

    def delete_im_v1_chats_by_chat_id(self, *, path_params=None, query=None, body=None):
        """解散群 · DELETE /open-apis/im/v1/chats/:chat_id"""
        return self._call("delete_im_v1_chats_by_chat_id", path_params=path_params, query=query, body=body)

    def get_im_v1_chats_by_chat_id(self, *, path_params=None, query=None, body=None):
        """获取群信息 · GET /open-apis/im/v1/chats/:chat_id"""
        return self._call("get_im_v1_chats_by_chat_id", path_params=path_params, query=query, body=body)

    def put_im_v1_chats_by_chat_id(self, *, path_params=None, query=None, body=None):
        """更新群信息 · PUT /open-apis/im/v1/chats/:chat_id"""
        return self._call("put_im_v1_chats_by_chat_id", path_params=path_params, query=query, body=body)

    def get_im_v1_chats_by_chat_id_announcement(self, *, path_params=None, query=None, body=None):
        """获取群公告信息 · GET /open-apis/im/v1/chats/:chat_id/announcement"""
        return self._call("get_im_v1_chats_by_chat_id_announcement", path_params=path_params, query=query, body=body)

    def patch_im_v1_chats_by_chat_id_announcement(self, *, path_params=None, query=None, body=None):
        """更新群公告信息 · PATCH /open-apis/im/v1/chats/:chat_id/announcement"""
        return self._call("patch_im_v1_chats_by_chat_id_announcement", path_params=path_params, query=query, body=body)

    def post_im_v1_chats_by_chat_id_chat_tabs(self, *, path_params=None, query=None, body=None):
        """添加会话标签页 · POST /open-apis/im/v1/chats/:chat_id/chat_tabs"""
        return self._call("post_im_v1_chats_by_chat_id_chat_tabs", path_params=path_params, query=query, body=body)

    def delete_im_v1_chats_by_chat_id_chat_tabs_delete_tabs(self, *, path_params=None, query=None, body=None):
        """删除会话标签页 · DELETE /open-apis/im/v1/chats/:chat_id/chat_tabs/delete_tabs"""
        return self._call("delete_im_v1_chats_by_chat_id_chat_tabs_delete_tabs", path_params=path_params, query=query, body=body)

    def get_im_v1_chats_by_chat_id_chat_tabs_list_tabs(self, *, path_params=None, query=None, body=None):
        """拉取会话标签页 · GET /open-apis/im/v1/chats/:chat_id/chat_tabs/list_tabs"""
        return self._call("get_im_v1_chats_by_chat_id_chat_tabs_list_tabs", path_params=path_params, query=query, body=body)

    def post_im_v1_chats_by_chat_id_chat_tabs_sort_tabs(self, *, path_params=None, query=None, body=None):
        """会话标签页排序 · POST /open-apis/im/v1/chats/:chat_id/chat_tabs/sort_tabs"""
        return self._call("post_im_v1_chats_by_chat_id_chat_tabs_sort_tabs", path_params=path_params, query=query, body=body)

    def post_im_v1_chats_by_chat_id_chat_tabs_update_tabs(self, *, path_params=None, query=None, body=None):
        """更新会话标签页 · POST /open-apis/im/v1/chats/:chat_id/chat_tabs/update_tabs"""
        return self._call("post_im_v1_chats_by_chat_id_chat_tabs_update_tabs", path_params=path_params, query=query, body=body)

    def post_im_v1_chats_by_chat_id_link(self, *, path_params=None, query=None, body=None):
        """获取群分享链接 · POST /open-apis/im/v1/chats/:chat_id/link"""
        return self._call("post_im_v1_chats_by_chat_id_link", path_params=path_params, query=query, body=body)

    def post_im_v1_chats_by_chat_id_managers_add_managers(self, *, path_params=None, query=None, body=None):
        """指定群管理员 · POST /open-apis/im/v1/chats/:chat_id/managers/add_managers"""
        return self._call("post_im_v1_chats_by_chat_id_managers_add_managers", path_params=path_params, query=query, body=body)

    def post_im_v1_chats_by_chat_id_managers_delete_managers(self, *, path_params=None, query=None, body=None):
        """删除群管理员 · POST /open-apis/im/v1/chats/:chat_id/managers/delete_managers"""
        return self._call("post_im_v1_chats_by_chat_id_managers_delete_managers", path_params=path_params, query=query, body=body)

    def delete_im_v1_chats_by_chat_id_members(self, *, path_params=None, query=None, body=None):
        """将用户或机器人移出群聊 · DELETE /open-apis/im/v1/chats/:chat_id/members"""
        return self._call("delete_im_v1_chats_by_chat_id_members", path_params=path_params, query=query, body=body)

    def get_im_v1_chats_by_chat_id_members(self, *, path_params=None, query=None, body=None):
        """获取群成员列表 · GET /open-apis/im/v1/chats/:chat_id/members"""
        return self._call("get_im_v1_chats_by_chat_id_members", path_params=path_params, query=query, body=body)

    def post_im_v1_chats_by_chat_id_members(self, *, path_params=None, query=None, body=None):
        """将用户或机器人拉入群聊 · POST /open-apis/im/v1/chats/:chat_id/members"""
        return self._call("post_im_v1_chats_by_chat_id_members", path_params=path_params, query=query, body=body)

    def get_im_v1_chats_by_chat_id_members_is_in_chat(self, *, path_params=None, query=None, body=None):
        """判断用户或机器人是否在群里 · GET /open-apis/im/v1/chats/:chat_id/members/is_in_chat"""
        return self._call("get_im_v1_chats_by_chat_id_members_is_in_chat", path_params=path_params, query=query, body=body)

    def patch_im_v1_chats_by_chat_id_members_me_join(self, *, path_params=None, query=None, body=None):
        """用户或机器人主动加入群聊 · PATCH /open-apis/im/v1/chats/:chat_id/members/me_join"""
        return self._call("patch_im_v1_chats_by_chat_id_members_me_join", path_params=path_params, query=query, body=body)

    def patch_im_v1_chats_by_chat_id_menu_items_by_menu_item_id(self, *, path_params=None, query=None, body=None):
        """修改群菜单元信息 · PATCH /open-apis/im/v1/chats/:chat_id/menu_items/:menu_item_id"""
        return self._call("patch_im_v1_chats_by_chat_id_menu_items_by_menu_item_id", path_params=path_params, query=query, body=body)

    def delete_im_v1_chats_by_chat_id_menu_tree(self, *, path_params=None, query=None, body=None):
        """删除群菜单 · DELETE /open-apis/im/v1/chats/:chat_id/menu_tree"""
        return self._call("delete_im_v1_chats_by_chat_id_menu_tree", path_params=path_params, query=query, body=body)

    def get_im_v1_chats_by_chat_id_menu_tree(self, *, path_params=None, query=None, body=None):
        """获取群菜单 · GET /open-apis/im/v1/chats/:chat_id/menu_tree"""
        return self._call("get_im_v1_chats_by_chat_id_menu_tree", path_params=path_params, query=query, body=body)

    def post_im_v1_chats_by_chat_id_menu_tree(self, *, path_params=None, query=None, body=None):
        """添加群菜单 · POST /open-apis/im/v1/chats/:chat_id/menu_tree"""
        return self._call("post_im_v1_chats_by_chat_id_menu_tree", path_params=path_params, query=query, body=body)

    def post_im_v1_chats_by_chat_id_menu_tree_sort(self, *, path_params=None, query=None, body=None):
        """排序群菜单 · POST /open-apis/im/v1/chats/:chat_id/menu_tree/sort"""
        return self._call("post_im_v1_chats_by_chat_id_menu_tree_sort", path_params=path_params, query=query, body=body)

    def get_im_v1_chats_by_chat_id_moderation(self, *, path_params=None, query=None, body=None):
        """获取群成员发言权限 · GET /open-apis/im/v1/chats/:chat_id/moderation"""
        return self._call("get_im_v1_chats_by_chat_id_moderation", path_params=path_params, query=query, body=body)

    def put_im_v1_chats_by_chat_id_moderation(self, *, path_params=None, query=None, body=None):
        """更新群发言权限 · PUT /open-apis/im/v1/chats/:chat_id/moderation"""
        return self._call("put_im_v1_chats_by_chat_id_moderation", path_params=path_params, query=query, body=body)

    def post_im_v1_chats_by_chat_id_top_notice_delete_top_notice(self, *, path_params=None, query=None, body=None):
        """撤销群置顶 · POST /open-apis/im/v1/chats/:chat_id/top_notice/delete_top_notice"""
        return self._call("post_im_v1_chats_by_chat_id_top_notice_delete_top_notice", path_params=path_params, query=query, body=body)

    def post_im_v1_chats_by_chat_id_top_notice_put_top_notice(self, *, path_params=None, query=None, body=None):
        """更新群置顶 · POST /open-apis/im/v1/chats/:chat_id/top_notice/put_top_notice"""
        return self._call("post_im_v1_chats_by_chat_id_top_notice_put_top_notice", path_params=path_params, query=query, body=body)

    def get_im_v1_chats_search(self, *, path_params=None, query=None, body=None):
        """搜索对用户或机器人可见的群列表 · GET /open-apis/im/v1/chats/search"""
        return self._call("get_im_v1_chats_search", path_params=path_params, query=query, body=body)
