"""飞书 · 邮箱 API 端点（自动生成，勿手工修改）。

来源：https://open.feishu.cn/document/server-docs/api-call-guide/server-api-list
"""

from __future__ import annotations

from ._base import ApiSpec, EndpointGroup


API_INDEX: dict[str, ApiSpec] = {
    "get_mail_v1_mailgroups": ApiSpec(
        title='批量获取邮件组',
        method="GET",
        path="/open-apis/mail/v1/mailgroups",
        scopes=('mail:mailgroup', 'mail:mailgroup:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/mail-v1/mail-group/mailgroup/list.md",
    ),
    "post_mail_v1_mailgroups": ApiSpec(
        title='创建邮件组',
        method="POST",
        path="/open-apis/mail/v1/mailgroups",
        scopes=('mail:mailgroup',),
        doc_url="https://open.feishu.cn/document/server-docs/mail-v1/mail-group/mailgroup/create.md",
    ),
    "delete_mail_v1_mailgroups_by_mailgroup_id": ApiSpec(
        title='删除邮件组',
        method="DELETE",
        path="/open-apis/mail/v1/mailgroups/:mailgroup_id",
        scopes=('mail:mailgroup',),
        doc_url="https://open.feishu.cn/document/server-docs/mail-v1/mail-group/mailgroup/delete.md",
    ),
    "get_mail_v1_mailgroups_by_mailgroup_id": ApiSpec(
        title='查询指定邮件组',
        method="GET",
        path="/open-apis/mail/v1/mailgroups/:mailgroup_id",
        scopes=('mail:mailgroup', 'mail:mailgroup:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/mail-v1/mail-group/mailgroup/get.md",
    ),
    "patch_mail_v1_mailgroups_by_mailgroup_id": ApiSpec(
        title='修改邮件组部分信息',
        method="PATCH",
        path="/open-apis/mail/v1/mailgroups/:mailgroup_id",
        scopes=('mail:mailgroup',),
        doc_url="https://open.feishu.cn/document/server-docs/mail-v1/mail-group/mailgroup/patch.md",
    ),
    "put_mail_v1_mailgroups_by_mailgroup_id": ApiSpec(
        title='修改邮件组全部信息',
        method="PUT",
        path="/open-apis/mail/v1/mailgroups/:mailgroup_id",
        scopes=('mail:mailgroup',),
        doc_url="https://open.feishu.cn/document/server-docs/mail-v1/mail-group/mailgroup/update.md",
    ),
    "get_mail_v1_mailgroups_by_mailgroup_id_aliases": ApiSpec(
        title='获取邮件组所有别名',
        method="GET",
        path="/open-apis/mail/v1/mailgroups/:mailgroup_id/aliases",
        scopes=('mail:mailgroup', 'mail:mailgroup:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/mail-v1/mail-group/mailgroup-alias/list.md",
    ),
    "post_mail_v1_mailgroups_by_mailgroup_id_aliases": ApiSpec(
        title='创建邮件组别名',
        method="POST",
        path="/open-apis/mail/v1/mailgroups/:mailgroup_id/aliases",
        scopes=('mail:mailgroup',),
        doc_url="https://open.feishu.cn/document/server-docs/mail-v1/mail-group/mailgroup-alias/create.md",
    ),
    "delete_mail_v1_mailgroups_by_mailgroup_id_aliases_by_alias_id": ApiSpec(
        title='删除邮件组别名',
        method="DELETE",
        path="/open-apis/mail/v1/mailgroups/:mailgroup_id/aliases/:alias_id",
        scopes=('mail:mailgroup',),
        doc_url="https://open.feishu.cn/document/server-docs/mail-v1/mail-group/mailgroup-alias/delete.md",
    ),
    "get_mail_v1_mailgroups_by_mailgroup_id_managers": ApiSpec(
        title='批量获取邮件组管理员',
        method="GET",
        path="/open-apis/mail/v1/mailgroups/:mailgroup_id/managers",
        scopes=('mail:mailgroup', 'mail:mailgroup:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/mail-v1/mail-group/mailgroup-manager/list.md",
    ),
    "post_mail_v1_mailgroups_by_mailgroup_id_managers_batch_create": ApiSpec(
        title='批量创建邮件组管理员',
        method="POST",
        path="/open-apis/mail/v1/mailgroups/:mailgroup_id/managers/batch_create",
        scopes=('mail:mailgroup',),
        doc_url="https://open.feishu.cn/document/server-docs/mail-v1/mail-group/mailgroup-manager/batch_create.md",
    ),
    "post_mail_v1_mailgroups_by_mailgroup_id_managers_batch_delete": ApiSpec(
        title='批量删除邮件组管理员',
        method="POST",
        path="/open-apis/mail/v1/mailgroups/:mailgroup_id/managers/batch_delete",
        scopes=('mail:mailgroup',),
        doc_url="https://open.feishu.cn/document/server-docs/mail-v1/mail-group/mailgroup-manager/batch_delete.md",
    ),
    "get_mail_v1_mailgroups_by_mailgroup_id_members": ApiSpec(
        title='获取所有邮件组成员',
        method="GET",
        path="/open-apis/mail/v1/mailgroups/:mailgroup_id/members",
        scopes=('mail:mailgroup', 'mail:mailgroup:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/mail-v1/mail-group/mailgroup-member/list.md",
    ),
    "post_mail_v1_mailgroups_by_mailgroup_id_members": ApiSpec(
        title='创建邮件组成员',
        method="POST",
        path="/open-apis/mail/v1/mailgroups/:mailgroup_id/members",
        scopes=('mail:mailgroup',),
        doc_url="https://open.feishu.cn/document/server-docs/mail-v1/mail-group/mailgroup-member/create.md",
    ),
    "delete_mail_v1_mailgroups_by_mailgroup_id_members_by_member_id": ApiSpec(
        title='删除邮件组成员',
        method="DELETE",
        path="/open-apis/mail/v1/mailgroups/:mailgroup_id/members/:member_id",
        scopes=('mail:mailgroup',),
        doc_url="https://open.feishu.cn/document/server-docs/mail-v1/mail-group/mailgroup-member/delete.md",
    ),
    "get_mail_v1_mailgroups_by_mailgroup_id_members_by_member_id": ApiSpec(
        title='查询指定邮件组成员',
        method="GET",
        path="/open-apis/mail/v1/mailgroups/:mailgroup_id/members/:member_id",
        scopes=('mail:mailgroup', 'mail:mailgroup:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/mail-v1/mail-group/mailgroup-member/get.md",
    ),
    "post_mail_v1_mailgroups_by_mailgroup_id_members_batch_create": ApiSpec(
        title='批量创建邮件组成员',
        method="POST",
        path="/open-apis/mail/v1/mailgroups/:mailgroup_id/members/batch_create",
        scopes=('mail:mailgroup',),
        doc_url="https://open.feishu.cn/document/server-docs/mail-v1/mail-group/mailgroup-member/batch_create.md",
    ),
    "delete_mail_v1_mailgroups_by_mailgroup_id_members_batch_delete": ApiSpec(
        title='批量删除邮件组成员',
        method="DELETE",
        path="/open-apis/mail/v1/mailgroups/:mailgroup_id/members/batch_delete",
        scopes=('mail:mailgroup',),
        doc_url="https://open.feishu.cn/document/server-docs/mail-v1/mail-group/mailgroup-member/batch_delete.md",
    ),
    "get_mail_v1_mailgroups_by_mailgroup_id_permission_members": ApiSpec(
        title='批量获取邮件组权限成员',
        method="GET",
        path="/open-apis/mail/v1/mailgroups/:mailgroup_id/permission_members",
        scopes=('mail:mailgroup', 'mail:mailgroup:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/mail-v1/mail-group/mailgroup-permission_member/list.md",
    ),
    "post_mail_v1_mailgroups_by_mailgroup_id_permission_members": ApiSpec(
        title='创建邮件组权限成员',
        method="POST",
        path="/open-apis/mail/v1/mailgroups/:mailgroup_id/permission_members",
        scopes=('mail:mailgroup',),
        doc_url="https://open.feishu.cn/document/server-docs/mail-v1/mail-group/mailgroup-permission_member/create.md",
    ),
    "delete_mail_v1_mailgroups_by_mailgroup_id_permission_members_by_permission_member_id": ApiSpec(
        title='删除邮件组权限成员',
        method="DELETE",
        path="/open-apis/mail/v1/mailgroups/:mailgroup_id/permission_members/:permission_member_id",
        scopes=('mail:mailgroup',),
        doc_url="https://open.feishu.cn/document/server-docs/mail-v1/mail-group/mailgroup-permission_member/delete.md",
    ),
    "get_mail_v1_mailgroups_by_mailgroup_id_permission_members_by_permission_member_id": ApiSpec(
        title='获取邮件组权限成员',
        method="GET",
        path="/open-apis/mail/v1/mailgroups/:mailgroup_id/permission_members/:permission_member_id",
        scopes=('mail:mailgroup', 'mail:mailgroup:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/mail-v1/mail-group/mailgroup-permission_member/get.md",
    ),
    "post_mail_v1_mailgroups_by_mailgroup_id_permission_members_batch_create": ApiSpec(
        title='批量创建邮件组权限成员',
        method="POST",
        path="/open-apis/mail/v1/mailgroups/:mailgroup_id/permission_members/batch_create",
        scopes=('mail:mailgroup',),
        doc_url="https://open.feishu.cn/document/server-docs/mail-v1/mail-group/mailgroup-permission_member/batch_create.md",
    ),
    "delete_mail_v1_mailgroups_by_mailgroup_id_permission_members_batch_delete": ApiSpec(
        title='批量删除邮件组权限成员',
        method="DELETE",
        path="/open-apis/mail/v1/mailgroups/:mailgroup_id/permission_members/batch_delete",
        scopes=('mail:mailgroup',),
        doc_url="https://open.feishu.cn/document/server-docs/mail-v1/mail-group/mailgroup-permission_member/batch_delete.md",
    ),
    "get_mail_v1_public_mailboxes": ApiSpec(
        title='查询所有公共邮箱',
        method="GET",
        path="/open-apis/mail/v1/public_mailboxes",
        scopes=('mail:public_mailbox', 'mail:public_mailbox:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/mail-v1/public-mailbox/public_mailbox/list.md",
    ),
    "post_mail_v1_public_mailboxes": ApiSpec(
        title='创建公共邮箱',
        method="POST",
        path="/open-apis/mail/v1/public_mailboxes",
        scopes=('mail:public_mailbox',),
        doc_url="https://open.feishu.cn/document/server-docs/mail-v1/public-mailbox/public_mailbox/create.md",
    ),
    "delete_mail_v1_public_mailboxes_by_public_mailbox_id": ApiSpec(
        title='永久删除公共邮箱',
        method="DELETE",
        path="/open-apis/mail/v1/public_mailboxes/:public_mailbox_id",
        scopes=('mail:public_mailbox',),
        doc_url="https://open.feishu.cn/document/server-docs/mail-v1/public-mailbox/public_mailbox/delete.md",
    ),
    "get_mail_v1_public_mailboxes_by_public_mailbox_id": ApiSpec(
        title='查询指定公共邮箱',
        method="GET",
        path="/open-apis/mail/v1/public_mailboxes/:public_mailbox_id",
        scopes=('mail:public_mailbox', 'mail:public_mailbox:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/mail-v1/public-mailbox/public_mailbox/get.md",
    ),
    "patch_mail_v1_public_mailboxes_by_public_mailbox_id": ApiSpec(
        title='修改公共邮箱部分信息',
        method="PATCH",
        path="/open-apis/mail/v1/public_mailboxes/:public_mailbox_id",
        scopes=('mail:public_mailbox',),
        doc_url="https://open.feishu.cn/document/server-docs/mail-v1/public-mailbox/public_mailbox/patch.md",
    ),
    "put_mail_v1_public_mailboxes_by_public_mailbox_id": ApiSpec(
        title='修改公共邮箱全部信息',
        method="PUT",
        path="/open-apis/mail/v1/public_mailboxes/:public_mailbox_id",
        scopes=('mail:public_mailbox',),
        doc_url="https://open.feishu.cn/document/server-docs/mail-v1/public-mailbox/public_mailbox/update.md",
    ),
    "get_mail_v1_public_mailboxes_by_public_mailbox_id_aliases": ApiSpec(
        title='查询公共邮箱的所有别名',
        method="GET",
        path="/open-apis/mail/v1/public_mailboxes/:public_mailbox_id/aliases",
        scopes=('mail:public_mailbox', 'mail:public_mailbox:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/mail-v1/public-mailbox/public_mailbox-alias/list.md",
    ),
    "post_mail_v1_public_mailboxes_by_public_mailbox_id_aliases": ApiSpec(
        title='创建公共邮箱别名',
        method="POST",
        path="/open-apis/mail/v1/public_mailboxes/:public_mailbox_id/aliases",
        scopes=('mail:public_mailbox',),
        doc_url="https://open.feishu.cn/document/server-docs/mail-v1/public-mailbox/public_mailbox-alias/create.md",
    ),
    "delete_mail_v1_public_mailboxes_by_public_mailbox_id_aliases_by_alias_id": ApiSpec(
        title='删除公共邮箱别名',
        method="DELETE",
        path="/open-apis/mail/v1/public_mailboxes/:public_mailbox_id/aliases/:alias_id",
        scopes=('mail:public_mailbox',),
        doc_url="https://open.feishu.cn/document/server-docs/mail-v1/public-mailbox/public_mailbox-alias/delete.md",
    ),
    "get_mail_v1_public_mailboxes_by_public_mailbox_id_members": ApiSpec(
        title='查询所有公共邮箱成员信息',
        method="GET",
        path="/open-apis/mail/v1/public_mailboxes/:public_mailbox_id/members",
        scopes=('mail:public_mailbox', 'mail:public_mailbox:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/mail-v1/public-mailbox/public_mailbox-member/list.md",
    ),
    "post_mail_v1_public_mailboxes_by_public_mailbox_id_members": ApiSpec(
        title='添加公共邮箱成员',
        method="POST",
        path="/open-apis/mail/v1/public_mailboxes/:public_mailbox_id/members",
        scopes=('mail:public_mailbox',),
        doc_url="https://open.feishu.cn/document/server-docs/mail-v1/public-mailbox/public_mailbox-member/create.md",
    ),
    "delete_mail_v1_public_mailboxes_by_public_mailbox_id_members_by_member_id": ApiSpec(
        title='删除公共邮箱单个成员',
        method="DELETE",
        path="/open-apis/mail/v1/public_mailboxes/:public_mailbox_id/members/:member_id",
        scopes=('mail:public_mailbox',),
        doc_url="https://open.feishu.cn/document/server-docs/mail-v1/public-mailbox/public_mailbox-member/delete.md",
    ),
    "get_mail_v1_public_mailboxes_by_public_mailbox_id_members_by_member_id": ApiSpec(
        title='查询指定公共邮箱成员信息',
        method="GET",
        path="/open-apis/mail/v1/public_mailboxes/:public_mailbox_id/members/:member_id",
        scopes=('mail:public_mailbox', 'mail:public_mailbox:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/mail-v1/public-mailbox/public_mailbox-member/get.md",
    ),
    "post_mail_v1_public_mailboxes_by_public_mailbox_id_members_batch_create": ApiSpec(
        title='批量添加公共邮箱成员',
        method="POST",
        path="/open-apis/mail/v1/public_mailboxes/:public_mailbox_id/members/batch_create",
        scopes=('mail:public_mailbox',),
        doc_url="https://open.feishu.cn/document/server-docs/mail-v1/public-mailbox/public_mailbox-member/batch_create.md",
    ),
    "delete_mail_v1_public_mailboxes_by_public_mailbox_id_members_batch_delete": ApiSpec(
        title='批量删除公共邮箱成员',
        method="DELETE",
        path="/open-apis/mail/v1/public_mailboxes/:public_mailbox_id/members/batch_delete",
        scopes=('mail:public_mailbox',),
        doc_url="https://open.feishu.cn/document/server-docs/mail-v1/public-mailbox/public_mailbox-member/batch_delete.md",
    ),
    "post_mail_v1_public_mailboxes_by_public_mailbox_id_members_clear": ApiSpec(
        title='删除公共邮箱所有成员',
        method="POST",
        path="/open-apis/mail/v1/public_mailboxes/:public_mailbox_id/members/clear",
        scopes=('mail:public_mailbox',),
        doc_url="https://open.feishu.cn/document/server-docs/mail-v1/public-mailbox/public_mailbox-member/clear.md",
    ),
    "delete_mail_v1_public_mailboxes_by_public_mailbox_id_remove_to_recycle_bin": ApiSpec(
        title='将公共邮箱移至回收站',
        method="DELETE",
        path="/open-apis/mail/v1/public_mailboxes/:public_mailbox_id/remove_to_recycle_bin",
        scopes=('mail:public_mailbox',),
        doc_url="https://open.feishu.cn/document/mail-v1/public-mailbox/public_mailbox/remove_to_recycle_bin.md",
    ),
    "delete_mail_v1_user_mailboxes_by_user_mailbox_id": ApiSpec(
        title='从回收站删除用户邮箱地址',
        method="DELETE",
        path="/open-apis/mail/v1/user_mailboxes/:user_mailbox_id",
        scopes=('mail:user_mailbox',),
        doc_url="https://open.feishu.cn/document/server-docs/mail-v1/user_mailbox-alias/delete.md",
    ),
    "get_mail_v1_user_mailboxes_by_user_mailbox_id_aliases": ApiSpec(
        title='获取用户邮箱所有别名',
        method="GET",
        path="/open-apis/mail/v1/user_mailboxes/:user_mailbox_id/aliases",
        scopes=('mail:user_mailbox', 'mail:user_mailbox:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/mail-v1/user_mailbox-alias/list.md",
    ),
    "post_mail_v1_user_mailboxes_by_user_mailbox_id_aliases": ApiSpec(
        title='创建用户邮箱别名',
        method="POST",
        path="/open-apis/mail/v1/user_mailboxes/:user_mailbox_id/aliases",
        scopes=('mail:user_mailbox',),
        doc_url="https://open.feishu.cn/document/server-docs/mail-v1/user_mailbox-alias/create.md",
    ),
    "delete_mail_v1_user_mailboxes_by_user_mailbox_id_aliases_by_alias_id": ApiSpec(
        title='删除用户邮箱别名',
        method="DELETE",
        path="/open-apis/mail/v1/user_mailboxes/:user_mailbox_id/aliases/:alias_id",
        scopes=('mail:user_mailbox',),
        doc_url="https://open.feishu.cn/document/server-docs/mail-v1/user_mailbox-alias/delete-2.md",
    ),
    "post_mail_v1_user_mailboxes_by_user_mailbox_id_event_subscribe": ApiSpec(
        title='订阅事件',
        method="POST",
        path="/open-apis/mail/v1/user_mailboxes/:user_mailbox_id/event/subscribe",
        scopes=('mail:event',),
        doc_url="https://open.feishu.cn/document/mail-v1/user_mailbox-event/subscribe.md",
    ),
    "get_mail_v1_user_mailboxes_by_user_mailbox_id_event_subscription": ApiSpec(
        title='获取订阅状态',
        method="GET",
        path="/open-apis/mail/v1/user_mailboxes/:user_mailbox_id/event/subscription",
        scopes=('mail:event',),
        doc_url="https://open.feishu.cn/document/mail-v1/user_mailbox-event/subscription.md",
    ),
    "post_mail_v1_user_mailboxes_by_user_mailbox_id_event_unsubscribe": ApiSpec(
        title='取消订阅',
        method="POST",
        path="/open-apis/mail/v1/user_mailboxes/:user_mailbox_id/event/unsubscribe",
        scopes=('mail:event',),
        doc_url="https://open.feishu.cn/document/mail-v1/user_mailbox-event/unsubscribe.md",
    ),
    "get_mail_v1_user_mailboxes_by_user_mailbox_id_folders": ApiSpec(
        title='列出邮箱文件夹',
        method="GET",
        path="/open-apis/mail/v1/user_mailboxes/:user_mailbox_id/folders",
        scopes=('mail:user_mailbox.folder:read', 'mail:user_mailbox.folder:write',),
        doc_url="https://open.feishu.cn/document/mail-v1/user_mailbox-folder/list.md",
    ),
    "post_mail_v1_user_mailboxes_by_user_mailbox_id_folders": ApiSpec(
        title='创建邮箱文件夹',
        method="POST",
        path="/open-apis/mail/v1/user_mailboxes/:user_mailbox_id/folders",
        scopes=('mail:user_mailbox.folder:write',),
        doc_url="https://open.feishu.cn/document/mail-v1/user_mailbox-folder/create.md",
    ),
    "delete_mail_v1_user_mailboxes_by_user_mailbox_id_folders_by_folder_id": ApiSpec(
        title='删除邮箱文件夹',
        method="DELETE",
        path="/open-apis/mail/v1/user_mailboxes/:user_mailbox_id/folders/:folder_id",
        scopes=('mail:user_mailbox.folder:write',),
        doc_url="https://open.feishu.cn/document/mail-v1/user_mailbox-folder/delete.md",
    ),
    "patch_mail_v1_user_mailboxes_by_user_mailbox_id_folders_by_folder_id": ApiSpec(
        title='修改邮箱文件夹',
        method="PATCH",
        path="/open-apis/mail/v1/user_mailboxes/:user_mailbox_id/folders/:folder_id",
        scopes=('mail:user_mailbox.folder:write',),
        doc_url="https://open.feishu.cn/document/mail-v1/user_mailbox-folder/patch.md",
    ),
    "get_mail_v1_user_mailboxes_by_user_mailbox_id_mail_contacts": ApiSpec(
        title='列出邮箱联系人',
        method="GET",
        path="/open-apis/mail/v1/user_mailboxes/:user_mailbox_id/mail_contacts",
        scopes=('mail:user_mailbox.mail_contact:read', 'mail:user_mailbox.mail_contact:write',),
        doc_url="https://open.feishu.cn/document/mail-v1/user_mailbox-mail_contact/list.md",
    ),
    "post_mail_v1_user_mailboxes_by_user_mailbox_id_mail_contacts": ApiSpec(
        title='创建邮箱联系人',
        method="POST",
        path="/open-apis/mail/v1/user_mailboxes/:user_mailbox_id/mail_contacts",
        scopes=('mail:user_mailbox.mail_contact:write',),
        doc_url="https://open.feishu.cn/document/mail-v1/user_mailbox-mail_contact/create.md",
    ),
    "delete_mail_v1_user_mailboxes_by_user_mailbox_id_mail_contacts_by_mail_contact_id": ApiSpec(
        title='删除邮箱联系人',
        method="DELETE",
        path="/open-apis/mail/v1/user_mailboxes/:user_mailbox_id/mail_contacts/:mail_contact_id",
        scopes=('mail:user_mailbox.mail_contact:write',),
        doc_url="https://open.feishu.cn/document/mail-v1/user_mailbox-mail_contact/delete.md",
    ),
    "patch_mail_v1_user_mailboxes_by_user_mailbox_id_mail_contacts_by_mail_contact_id": ApiSpec(
        title='修改邮箱联系人信息',
        method="PATCH",
        path="/open-apis/mail/v1/user_mailboxes/:user_mailbox_id/mail_contacts/:mail_contact_id",
        scopes=('mail:user_mailbox.mail_contact:write',),
        doc_url="https://open.feishu.cn/document/mail-v1/user_mailbox-mail_contact/patch.md",
    ),
    "get_mail_v1_user_mailboxes_by_user_mailbox_id_messages": ApiSpec(
        title='列出邮件',
        method="GET",
        path="/open-apis/mail/v1/user_mailboxes/:user_mailbox_id/messages",
        scopes=('mail:user_mailbox.message:readonly',),
        doc_url="https://open.feishu.cn/document/mail-v1/user_mailbox-message/list.md",
    ),
    "get_mail_v1_user_mailboxes_by_user_mailbox_id_messages_by_message_id": ApiSpec(
        title='获取邮件详情',
        method="GET",
        path="/open-apis/mail/v1/user_mailboxes/:user_mailbox_id/messages/:message_id",
        scopes=('mail:user_mailbox.message:readonly',),
        doc_url="https://open.feishu.cn/document/mail-v1/user_mailbox-message/get.md",
    ),
    "get_mail_v1_user_mailboxes_by_user_mailbox_id_messages_by_message_id_attachments_download_url": ApiSpec(
        title='获取附件下载链接',
        method="GET",
        path="/open-apis/mail/v1/user_mailboxes/:user_mailbox_id/messages/:message_id/attachments/download_url",
        scopes=('mail:user_mailbox.message.body:read',),
        doc_url="https://open.feishu.cn/document/mail-v1/user_mailbox-message/user_mailbox-message-attachment/download_url.md",
    ),
    "get_mail_v1_user_mailboxes_by_user_mailbox_id_messages_get_by_card": ApiSpec(
        title='获取邮件卡片的邮件列表',
        method="GET",
        path="/open-apis/mail/v1/user_mailboxes/:user_mailbox_id/messages/get_by_card",
        scopes=('mail:user_mailbox.message:readonly',),
        doc_url="https://open.feishu.cn/document/mail-v1/user_mailbox-message/get_by_card.md",
    ),
    "post_mail_v1_user_mailboxes_by_user_mailbox_id_messages_send": ApiSpec(
        title='发送邮件',
        method="POST",
        path="/open-apis/mail/v1/user_mailboxes/:user_mailbox_id/messages/send",
        scopes=('mail:user_mailbox.message:send',),
        doc_url="https://open.feishu.cn/document/server-docs/mail-v1/user_mailbox-message/send.md",
    ),
    "get_mail_v1_user_mailboxes_by_user_mailbox_id_rules": ApiSpec(
        title='列出收信规则',
        method="GET",
        path="/open-apis/mail/v1/user_mailboxes/:user_mailbox_id/rules",
        scopes=('mail:user_mailbox.rule:read', 'mail:user_mailbox.rule:write',),
        doc_url="https://open.feishu.cn/document/mail-v1/user_mailbox-rule/list.md",
    ),
    "post_mail_v1_user_mailboxes_by_user_mailbox_id_rules": ApiSpec(
        title='创建收信规则',
        method="POST",
        path="/open-apis/mail/v1/user_mailboxes/:user_mailbox_id/rules",
        scopes=('mail:user_mailbox.rule:write',),
        doc_url="https://open.feishu.cn/document/mail-v1/user_mailbox-rule/create.md",
    ),
    "delete_mail_v1_user_mailboxes_by_user_mailbox_id_rules_by_rule_id": ApiSpec(
        title='删除收信规则',
        method="DELETE",
        path="/open-apis/mail/v1/user_mailboxes/:user_mailbox_id/rules/:rule_id",
        scopes=('mail:user_mailbox.rule:write',),
        doc_url="https://open.feishu.cn/document/mail-v1/user_mailbox-rule/delete.md",
    ),
    "put_mail_v1_user_mailboxes_by_user_mailbox_id_rules_by_rule_id": ApiSpec(
        title='更新收信规则',
        method="PUT",
        path="/open-apis/mail/v1/user_mailboxes/:user_mailbox_id/rules/:rule_id",
        scopes=('mail:user_mailbox.rule:write',),
        doc_url="https://open.feishu.cn/document/mail-v1/user_mailbox-rule/update.md",
    ),
    "post_mail_v1_user_mailboxes_by_user_mailbox_id_rules_reorder": ApiSpec(
        title='对收信规则进行排序',
        method="POST",
        path="/open-apis/mail/v1/user_mailboxes/:user_mailbox_id/rules/reorder",
        scopes=('mail:user_mailbox.rule:write',),
        doc_url="https://open.feishu.cn/document/mail-v1/user_mailbox-rule/reorder.md",
    ),
    "post_mail_v1_users_query": ApiSpec(
        title='查询邮箱地址状态',
        method="POST",
        path="/open-apis/mail/v1/users/query",
        scopes=('mail:user_mailbox',),
        doc_url="https://open.feishu.cn/document/server-docs/mail-v1/user/query.md",
    ),
}


class MailEndpoints(EndpointGroup):
    module = "邮箱"
    api_index = API_INDEX

    def get_mail_v1_mailgroups(self, *, path_params=None, query=None, body=None):
        """批量获取邮件组 · GET /open-apis/mail/v1/mailgroups"""
        return self._call("get_mail_v1_mailgroups", path_params=path_params, query=query, body=body)

    def post_mail_v1_mailgroups(self, *, path_params=None, query=None, body=None):
        """创建邮件组 · POST /open-apis/mail/v1/mailgroups"""
        return self._call("post_mail_v1_mailgroups", path_params=path_params, query=query, body=body)

    def delete_mail_v1_mailgroups_by_mailgroup_id(self, *, path_params=None, query=None, body=None):
        """删除邮件组 · DELETE /open-apis/mail/v1/mailgroups/:mailgroup_id"""
        return self._call("delete_mail_v1_mailgroups_by_mailgroup_id", path_params=path_params, query=query, body=body)

    def get_mail_v1_mailgroups_by_mailgroup_id(self, *, path_params=None, query=None, body=None):
        """查询指定邮件组 · GET /open-apis/mail/v1/mailgroups/:mailgroup_id"""
        return self._call("get_mail_v1_mailgroups_by_mailgroup_id", path_params=path_params, query=query, body=body)

    def patch_mail_v1_mailgroups_by_mailgroup_id(self, *, path_params=None, query=None, body=None):
        """修改邮件组部分信息 · PATCH /open-apis/mail/v1/mailgroups/:mailgroup_id"""
        return self._call("patch_mail_v1_mailgroups_by_mailgroup_id", path_params=path_params, query=query, body=body)

    def put_mail_v1_mailgroups_by_mailgroup_id(self, *, path_params=None, query=None, body=None):
        """修改邮件组全部信息 · PUT /open-apis/mail/v1/mailgroups/:mailgroup_id"""
        return self._call("put_mail_v1_mailgroups_by_mailgroup_id", path_params=path_params, query=query, body=body)

    def get_mail_v1_mailgroups_by_mailgroup_id_aliases(self, *, path_params=None, query=None, body=None):
        """获取邮件组所有别名 · GET /open-apis/mail/v1/mailgroups/:mailgroup_id/aliases"""
        return self._call("get_mail_v1_mailgroups_by_mailgroup_id_aliases", path_params=path_params, query=query, body=body)

    def post_mail_v1_mailgroups_by_mailgroup_id_aliases(self, *, path_params=None, query=None, body=None):
        """创建邮件组别名 · POST /open-apis/mail/v1/mailgroups/:mailgroup_id/aliases"""
        return self._call("post_mail_v1_mailgroups_by_mailgroup_id_aliases", path_params=path_params, query=query, body=body)

    def delete_mail_v1_mailgroups_by_mailgroup_id_aliases_by_alias_id(self, *, path_params=None, query=None, body=None):
        """删除邮件组别名 · DELETE /open-apis/mail/v1/mailgroups/:mailgroup_id/aliases/:alias_id"""
        return self._call("delete_mail_v1_mailgroups_by_mailgroup_id_aliases_by_alias_id", path_params=path_params, query=query, body=body)

    def get_mail_v1_mailgroups_by_mailgroup_id_managers(self, *, path_params=None, query=None, body=None):
        """批量获取邮件组管理员 · GET /open-apis/mail/v1/mailgroups/:mailgroup_id/managers"""
        return self._call("get_mail_v1_mailgroups_by_mailgroup_id_managers", path_params=path_params, query=query, body=body)

    def post_mail_v1_mailgroups_by_mailgroup_id_managers_batch_create(self, *, path_params=None, query=None, body=None):
        """批量创建邮件组管理员 · POST /open-apis/mail/v1/mailgroups/:mailgroup_id/managers/batch_create"""
        return self._call("post_mail_v1_mailgroups_by_mailgroup_id_managers_batch_create", path_params=path_params, query=query, body=body)

    def post_mail_v1_mailgroups_by_mailgroup_id_managers_batch_delete(self, *, path_params=None, query=None, body=None):
        """批量删除邮件组管理员 · POST /open-apis/mail/v1/mailgroups/:mailgroup_id/managers/batch_delete"""
        return self._call("post_mail_v1_mailgroups_by_mailgroup_id_managers_batch_delete", path_params=path_params, query=query, body=body)

    def get_mail_v1_mailgroups_by_mailgroup_id_members(self, *, path_params=None, query=None, body=None):
        """获取所有邮件组成员 · GET /open-apis/mail/v1/mailgroups/:mailgroup_id/members"""
        return self._call("get_mail_v1_mailgroups_by_mailgroup_id_members", path_params=path_params, query=query, body=body)

    def post_mail_v1_mailgroups_by_mailgroup_id_members(self, *, path_params=None, query=None, body=None):
        """创建邮件组成员 · POST /open-apis/mail/v1/mailgroups/:mailgroup_id/members"""
        return self._call("post_mail_v1_mailgroups_by_mailgroup_id_members", path_params=path_params, query=query, body=body)

    def delete_mail_v1_mailgroups_by_mailgroup_id_members_by_member_id(self, *, path_params=None, query=None, body=None):
        """删除邮件组成员 · DELETE /open-apis/mail/v1/mailgroups/:mailgroup_id/members/:member_id"""
        return self._call("delete_mail_v1_mailgroups_by_mailgroup_id_members_by_member_id", path_params=path_params, query=query, body=body)

    def get_mail_v1_mailgroups_by_mailgroup_id_members_by_member_id(self, *, path_params=None, query=None, body=None):
        """查询指定邮件组成员 · GET /open-apis/mail/v1/mailgroups/:mailgroup_id/members/:member_id"""
        return self._call("get_mail_v1_mailgroups_by_mailgroup_id_members_by_member_id", path_params=path_params, query=query, body=body)

    def post_mail_v1_mailgroups_by_mailgroup_id_members_batch_create(self, *, path_params=None, query=None, body=None):
        """批量创建邮件组成员 · POST /open-apis/mail/v1/mailgroups/:mailgroup_id/members/batch_create"""
        return self._call("post_mail_v1_mailgroups_by_mailgroup_id_members_batch_create", path_params=path_params, query=query, body=body)

    def delete_mail_v1_mailgroups_by_mailgroup_id_members_batch_delete(self, *, path_params=None, query=None, body=None):
        """批量删除邮件组成员 · DELETE /open-apis/mail/v1/mailgroups/:mailgroup_id/members/batch_delete"""
        return self._call("delete_mail_v1_mailgroups_by_mailgroup_id_members_batch_delete", path_params=path_params, query=query, body=body)

    def get_mail_v1_mailgroups_by_mailgroup_id_permission_members(self, *, path_params=None, query=None, body=None):
        """批量获取邮件组权限成员 · GET /open-apis/mail/v1/mailgroups/:mailgroup_id/permission_members"""
        return self._call("get_mail_v1_mailgroups_by_mailgroup_id_permission_members", path_params=path_params, query=query, body=body)

    def post_mail_v1_mailgroups_by_mailgroup_id_permission_members(self, *, path_params=None, query=None, body=None):
        """创建邮件组权限成员 · POST /open-apis/mail/v1/mailgroups/:mailgroup_id/permission_members"""
        return self._call("post_mail_v1_mailgroups_by_mailgroup_id_permission_members", path_params=path_params, query=query, body=body)

    def delete_mail_v1_mailgroups_by_mailgroup_id_permission_members_by_permission_member_id(self, *, path_params=None, query=None, body=None):
        """删除邮件组权限成员 · DELETE /open-apis/mail/v1/mailgroups/:mailgroup_id/permission_members/:permission_member_id"""
        return self._call("delete_mail_v1_mailgroups_by_mailgroup_id_permission_members_by_permission_member_id", path_params=path_params, query=query, body=body)

    def get_mail_v1_mailgroups_by_mailgroup_id_permission_members_by_permission_member_id(self, *, path_params=None, query=None, body=None):
        """获取邮件组权限成员 · GET /open-apis/mail/v1/mailgroups/:mailgroup_id/permission_members/:permission_member_id"""
        return self._call("get_mail_v1_mailgroups_by_mailgroup_id_permission_members_by_permission_member_id", path_params=path_params, query=query, body=body)

    def post_mail_v1_mailgroups_by_mailgroup_id_permission_members_batch_create(self, *, path_params=None, query=None, body=None):
        """批量创建邮件组权限成员 · POST /open-apis/mail/v1/mailgroups/:mailgroup_id/permission_members/batch_create"""
        return self._call("post_mail_v1_mailgroups_by_mailgroup_id_permission_members_batch_create", path_params=path_params, query=query, body=body)

    def delete_mail_v1_mailgroups_by_mailgroup_id_permission_members_batch_delete(self, *, path_params=None, query=None, body=None):
        """批量删除邮件组权限成员 · DELETE /open-apis/mail/v1/mailgroups/:mailgroup_id/permission_members/batch_delete"""
        return self._call("delete_mail_v1_mailgroups_by_mailgroup_id_permission_members_batch_delete", path_params=path_params, query=query, body=body)

    def get_mail_v1_public_mailboxes(self, *, path_params=None, query=None, body=None):
        """查询所有公共邮箱 · GET /open-apis/mail/v1/public_mailboxes"""
        return self._call("get_mail_v1_public_mailboxes", path_params=path_params, query=query, body=body)

    def post_mail_v1_public_mailboxes(self, *, path_params=None, query=None, body=None):
        """创建公共邮箱 · POST /open-apis/mail/v1/public_mailboxes"""
        return self._call("post_mail_v1_public_mailboxes", path_params=path_params, query=query, body=body)

    def delete_mail_v1_public_mailboxes_by_public_mailbox_id(self, *, path_params=None, query=None, body=None):
        """永久删除公共邮箱 · DELETE /open-apis/mail/v1/public_mailboxes/:public_mailbox_id"""
        return self._call("delete_mail_v1_public_mailboxes_by_public_mailbox_id", path_params=path_params, query=query, body=body)

    def get_mail_v1_public_mailboxes_by_public_mailbox_id(self, *, path_params=None, query=None, body=None):
        """查询指定公共邮箱 · GET /open-apis/mail/v1/public_mailboxes/:public_mailbox_id"""
        return self._call("get_mail_v1_public_mailboxes_by_public_mailbox_id", path_params=path_params, query=query, body=body)

    def patch_mail_v1_public_mailboxes_by_public_mailbox_id(self, *, path_params=None, query=None, body=None):
        """修改公共邮箱部分信息 · PATCH /open-apis/mail/v1/public_mailboxes/:public_mailbox_id"""
        return self._call("patch_mail_v1_public_mailboxes_by_public_mailbox_id", path_params=path_params, query=query, body=body)

    def put_mail_v1_public_mailboxes_by_public_mailbox_id(self, *, path_params=None, query=None, body=None):
        """修改公共邮箱全部信息 · PUT /open-apis/mail/v1/public_mailboxes/:public_mailbox_id"""
        return self._call("put_mail_v1_public_mailboxes_by_public_mailbox_id", path_params=path_params, query=query, body=body)

    def get_mail_v1_public_mailboxes_by_public_mailbox_id_aliases(self, *, path_params=None, query=None, body=None):
        """查询公共邮箱的所有别名 · GET /open-apis/mail/v1/public_mailboxes/:public_mailbox_id/aliases"""
        return self._call("get_mail_v1_public_mailboxes_by_public_mailbox_id_aliases", path_params=path_params, query=query, body=body)

    def post_mail_v1_public_mailboxes_by_public_mailbox_id_aliases(self, *, path_params=None, query=None, body=None):
        """创建公共邮箱别名 · POST /open-apis/mail/v1/public_mailboxes/:public_mailbox_id/aliases"""
        return self._call("post_mail_v1_public_mailboxes_by_public_mailbox_id_aliases", path_params=path_params, query=query, body=body)

    def delete_mail_v1_public_mailboxes_by_public_mailbox_id_aliases_by_alias_id(self, *, path_params=None, query=None, body=None):
        """删除公共邮箱别名 · DELETE /open-apis/mail/v1/public_mailboxes/:public_mailbox_id/aliases/:alias_id"""
        return self._call("delete_mail_v1_public_mailboxes_by_public_mailbox_id_aliases_by_alias_id", path_params=path_params, query=query, body=body)

    def get_mail_v1_public_mailboxes_by_public_mailbox_id_members(self, *, path_params=None, query=None, body=None):
        """查询所有公共邮箱成员信息 · GET /open-apis/mail/v1/public_mailboxes/:public_mailbox_id/members"""
        return self._call("get_mail_v1_public_mailboxes_by_public_mailbox_id_members", path_params=path_params, query=query, body=body)

    def post_mail_v1_public_mailboxes_by_public_mailbox_id_members(self, *, path_params=None, query=None, body=None):
        """添加公共邮箱成员 · POST /open-apis/mail/v1/public_mailboxes/:public_mailbox_id/members"""
        return self._call("post_mail_v1_public_mailboxes_by_public_mailbox_id_members", path_params=path_params, query=query, body=body)

    def delete_mail_v1_public_mailboxes_by_public_mailbox_id_members_by_member_id(self, *, path_params=None, query=None, body=None):
        """删除公共邮箱单个成员 · DELETE /open-apis/mail/v1/public_mailboxes/:public_mailbox_id/members/:member_id"""
        return self._call("delete_mail_v1_public_mailboxes_by_public_mailbox_id_members_by_member_id", path_params=path_params, query=query, body=body)

    def get_mail_v1_public_mailboxes_by_public_mailbox_id_members_by_member_id(self, *, path_params=None, query=None, body=None):
        """查询指定公共邮箱成员信息 · GET /open-apis/mail/v1/public_mailboxes/:public_mailbox_id/members/:member_id"""
        return self._call("get_mail_v1_public_mailboxes_by_public_mailbox_id_members_by_member_id", path_params=path_params, query=query, body=body)

    def post_mail_v1_public_mailboxes_by_public_mailbox_id_members_batch_create(self, *, path_params=None, query=None, body=None):
        """批量添加公共邮箱成员 · POST /open-apis/mail/v1/public_mailboxes/:public_mailbox_id/members/batch_create"""
        return self._call("post_mail_v1_public_mailboxes_by_public_mailbox_id_members_batch_create", path_params=path_params, query=query, body=body)

    def delete_mail_v1_public_mailboxes_by_public_mailbox_id_members_batch_delete(self, *, path_params=None, query=None, body=None):
        """批量删除公共邮箱成员 · DELETE /open-apis/mail/v1/public_mailboxes/:public_mailbox_id/members/batch_delete"""
        return self._call("delete_mail_v1_public_mailboxes_by_public_mailbox_id_members_batch_delete", path_params=path_params, query=query, body=body)

    def post_mail_v1_public_mailboxes_by_public_mailbox_id_members_clear(self, *, path_params=None, query=None, body=None):
        """删除公共邮箱所有成员 · POST /open-apis/mail/v1/public_mailboxes/:public_mailbox_id/members/clear"""
        return self._call("post_mail_v1_public_mailboxes_by_public_mailbox_id_members_clear", path_params=path_params, query=query, body=body)

    def delete_mail_v1_public_mailboxes_by_public_mailbox_id_remove_to_recycle_bin(self, *, path_params=None, query=None, body=None):
        """将公共邮箱移至回收站 · DELETE /open-apis/mail/v1/public_mailboxes/:public_mailbox_id/remove_to_recycle_bin"""
        return self._call("delete_mail_v1_public_mailboxes_by_public_mailbox_id_remove_to_recycle_bin", path_params=path_params, query=query, body=body)

    def delete_mail_v1_user_mailboxes_by_user_mailbox_id(self, *, path_params=None, query=None, body=None):
        """从回收站删除用户邮箱地址 · DELETE /open-apis/mail/v1/user_mailboxes/:user_mailbox_id"""
        return self._call("delete_mail_v1_user_mailboxes_by_user_mailbox_id", path_params=path_params, query=query, body=body)

    def get_mail_v1_user_mailboxes_by_user_mailbox_id_aliases(self, *, path_params=None, query=None, body=None):
        """获取用户邮箱所有别名 · GET /open-apis/mail/v1/user_mailboxes/:user_mailbox_id/aliases"""
        return self._call("get_mail_v1_user_mailboxes_by_user_mailbox_id_aliases", path_params=path_params, query=query, body=body)

    def post_mail_v1_user_mailboxes_by_user_mailbox_id_aliases(self, *, path_params=None, query=None, body=None):
        """创建用户邮箱别名 · POST /open-apis/mail/v1/user_mailboxes/:user_mailbox_id/aliases"""
        return self._call("post_mail_v1_user_mailboxes_by_user_mailbox_id_aliases", path_params=path_params, query=query, body=body)

    def delete_mail_v1_user_mailboxes_by_user_mailbox_id_aliases_by_alias_id(self, *, path_params=None, query=None, body=None):
        """删除用户邮箱别名 · DELETE /open-apis/mail/v1/user_mailboxes/:user_mailbox_id/aliases/:alias_id"""
        return self._call("delete_mail_v1_user_mailboxes_by_user_mailbox_id_aliases_by_alias_id", path_params=path_params, query=query, body=body)

    def post_mail_v1_user_mailboxes_by_user_mailbox_id_event_subscribe(self, *, path_params=None, query=None, body=None):
        """订阅事件 · POST /open-apis/mail/v1/user_mailboxes/:user_mailbox_id/event/subscribe"""
        return self._call("post_mail_v1_user_mailboxes_by_user_mailbox_id_event_subscribe", path_params=path_params, query=query, body=body)

    def get_mail_v1_user_mailboxes_by_user_mailbox_id_event_subscription(self, *, path_params=None, query=None, body=None):
        """获取订阅状态 · GET /open-apis/mail/v1/user_mailboxes/:user_mailbox_id/event/subscription"""
        return self._call("get_mail_v1_user_mailboxes_by_user_mailbox_id_event_subscription", path_params=path_params, query=query, body=body)

    def post_mail_v1_user_mailboxes_by_user_mailbox_id_event_unsubscribe(self, *, path_params=None, query=None, body=None):
        """取消订阅 · POST /open-apis/mail/v1/user_mailboxes/:user_mailbox_id/event/unsubscribe"""
        return self._call("post_mail_v1_user_mailboxes_by_user_mailbox_id_event_unsubscribe", path_params=path_params, query=query, body=body)

    def get_mail_v1_user_mailboxes_by_user_mailbox_id_folders(self, *, path_params=None, query=None, body=None):
        """列出邮箱文件夹 · GET /open-apis/mail/v1/user_mailboxes/:user_mailbox_id/folders"""
        return self._call("get_mail_v1_user_mailboxes_by_user_mailbox_id_folders", path_params=path_params, query=query, body=body)

    def post_mail_v1_user_mailboxes_by_user_mailbox_id_folders(self, *, path_params=None, query=None, body=None):
        """创建邮箱文件夹 · POST /open-apis/mail/v1/user_mailboxes/:user_mailbox_id/folders"""
        return self._call("post_mail_v1_user_mailboxes_by_user_mailbox_id_folders", path_params=path_params, query=query, body=body)

    def delete_mail_v1_user_mailboxes_by_user_mailbox_id_folders_by_folder_id(self, *, path_params=None, query=None, body=None):
        """删除邮箱文件夹 · DELETE /open-apis/mail/v1/user_mailboxes/:user_mailbox_id/folders/:folder_id"""
        return self._call("delete_mail_v1_user_mailboxes_by_user_mailbox_id_folders_by_folder_id", path_params=path_params, query=query, body=body)

    def patch_mail_v1_user_mailboxes_by_user_mailbox_id_folders_by_folder_id(self, *, path_params=None, query=None, body=None):
        """修改邮箱文件夹 · PATCH /open-apis/mail/v1/user_mailboxes/:user_mailbox_id/folders/:folder_id"""
        return self._call("patch_mail_v1_user_mailboxes_by_user_mailbox_id_folders_by_folder_id", path_params=path_params, query=query, body=body)

    def get_mail_v1_user_mailboxes_by_user_mailbox_id_mail_contacts(self, *, path_params=None, query=None, body=None):
        """列出邮箱联系人 · GET /open-apis/mail/v1/user_mailboxes/:user_mailbox_id/mail_contacts"""
        return self._call("get_mail_v1_user_mailboxes_by_user_mailbox_id_mail_contacts", path_params=path_params, query=query, body=body)

    def post_mail_v1_user_mailboxes_by_user_mailbox_id_mail_contacts(self, *, path_params=None, query=None, body=None):
        """创建邮箱联系人 · POST /open-apis/mail/v1/user_mailboxes/:user_mailbox_id/mail_contacts"""
        return self._call("post_mail_v1_user_mailboxes_by_user_mailbox_id_mail_contacts", path_params=path_params, query=query, body=body)

    def delete_mail_v1_user_mailboxes_by_user_mailbox_id_mail_contacts_by_mail_contact_id(self, *, path_params=None, query=None, body=None):
        """删除邮箱联系人 · DELETE /open-apis/mail/v1/user_mailboxes/:user_mailbox_id/mail_contacts/:mail_contact_id"""
        return self._call("delete_mail_v1_user_mailboxes_by_user_mailbox_id_mail_contacts_by_mail_contact_id", path_params=path_params, query=query, body=body)

    def patch_mail_v1_user_mailboxes_by_user_mailbox_id_mail_contacts_by_mail_contact_id(self, *, path_params=None, query=None, body=None):
        """修改邮箱联系人信息 · PATCH /open-apis/mail/v1/user_mailboxes/:user_mailbox_id/mail_contacts/:mail_contact_id"""
        return self._call("patch_mail_v1_user_mailboxes_by_user_mailbox_id_mail_contacts_by_mail_contact_id", path_params=path_params, query=query, body=body)

    def get_mail_v1_user_mailboxes_by_user_mailbox_id_messages(self, *, path_params=None, query=None, body=None):
        """列出邮件 · GET /open-apis/mail/v1/user_mailboxes/:user_mailbox_id/messages"""
        return self._call("get_mail_v1_user_mailboxes_by_user_mailbox_id_messages", path_params=path_params, query=query, body=body)

    def get_mail_v1_user_mailboxes_by_user_mailbox_id_messages_by_message_id(self, *, path_params=None, query=None, body=None):
        """获取邮件详情 · GET /open-apis/mail/v1/user_mailboxes/:user_mailbox_id/messages/:message_id"""
        return self._call("get_mail_v1_user_mailboxes_by_user_mailbox_id_messages_by_message_id", path_params=path_params, query=query, body=body)

    def get_mail_v1_user_mailboxes_by_user_mailbox_id_messages_by_message_id_attachments_download_url(self, *, path_params=None, query=None, body=None):
        """获取附件下载链接 · GET /open-apis/mail/v1/user_mailboxes/:user_mailbox_id/messages/:message_id/attachments/download_url"""
        return self._call("get_mail_v1_user_mailboxes_by_user_mailbox_id_messages_by_message_id_attachments_download_url", path_params=path_params, query=query, body=body)

    def get_mail_v1_user_mailboxes_by_user_mailbox_id_messages_get_by_card(self, *, path_params=None, query=None, body=None):
        """获取邮件卡片的邮件列表 · GET /open-apis/mail/v1/user_mailboxes/:user_mailbox_id/messages/get_by_card"""
        return self._call("get_mail_v1_user_mailboxes_by_user_mailbox_id_messages_get_by_card", path_params=path_params, query=query, body=body)

    def post_mail_v1_user_mailboxes_by_user_mailbox_id_messages_send(self, *, path_params=None, query=None, body=None):
        """发送邮件 · POST /open-apis/mail/v1/user_mailboxes/:user_mailbox_id/messages/send"""
        return self._call("post_mail_v1_user_mailboxes_by_user_mailbox_id_messages_send", path_params=path_params, query=query, body=body)

    def get_mail_v1_user_mailboxes_by_user_mailbox_id_rules(self, *, path_params=None, query=None, body=None):
        """列出收信规则 · GET /open-apis/mail/v1/user_mailboxes/:user_mailbox_id/rules"""
        return self._call("get_mail_v1_user_mailboxes_by_user_mailbox_id_rules", path_params=path_params, query=query, body=body)

    def post_mail_v1_user_mailboxes_by_user_mailbox_id_rules(self, *, path_params=None, query=None, body=None):
        """创建收信规则 · POST /open-apis/mail/v1/user_mailboxes/:user_mailbox_id/rules"""
        return self._call("post_mail_v1_user_mailboxes_by_user_mailbox_id_rules", path_params=path_params, query=query, body=body)

    def delete_mail_v1_user_mailboxes_by_user_mailbox_id_rules_by_rule_id(self, *, path_params=None, query=None, body=None):
        """删除收信规则 · DELETE /open-apis/mail/v1/user_mailboxes/:user_mailbox_id/rules/:rule_id"""
        return self._call("delete_mail_v1_user_mailboxes_by_user_mailbox_id_rules_by_rule_id", path_params=path_params, query=query, body=body)

    def put_mail_v1_user_mailboxes_by_user_mailbox_id_rules_by_rule_id(self, *, path_params=None, query=None, body=None):
        """更新收信规则 · PUT /open-apis/mail/v1/user_mailboxes/:user_mailbox_id/rules/:rule_id"""
        return self._call("put_mail_v1_user_mailboxes_by_user_mailbox_id_rules_by_rule_id", path_params=path_params, query=query, body=body)

    def post_mail_v1_user_mailboxes_by_user_mailbox_id_rules_reorder(self, *, path_params=None, query=None, body=None):
        """对收信规则进行排序 · POST /open-apis/mail/v1/user_mailboxes/:user_mailbox_id/rules/reorder"""
        return self._call("post_mail_v1_user_mailboxes_by_user_mailbox_id_rules_reorder", path_params=path_params, query=query, body=body)

    def post_mail_v1_users_query(self, *, path_params=None, query=None, body=None):
        """查询邮箱地址状态 · POST /open-apis/mail/v1/users/query"""
        return self._call("post_mail_v1_users_query", path_params=path_params, query=query, body=body)
