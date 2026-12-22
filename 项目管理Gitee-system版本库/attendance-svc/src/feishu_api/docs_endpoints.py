"""飞书 · 云文档 API 端点（自动生成，勿手工修改）。

来源：https://open.feishu.cn/document/server-docs/api-call-guide/server-api-list
"""

from __future__ import annotations

from ._base import ApiSpec, EndpointGroup


API_INDEX: dict[str, ApiSpec] = {
    "get_base_v2_apps_by_app_token_roles": ApiSpec(
        title='列出自定义角色',
        method="GET",
        path="/open-apis/base/v2/apps/:app_token/roles",
        scopes=('base:role:read',),
        doc_url="https://open.feishu.cn/document/docs/bitable-v1/advanced-permission/app-role/list-2.md",
    ),
    "post_base_v2_apps_by_app_token_roles": ApiSpec(
        title='新增自定义角色',
        method="POST",
        path="/open-apis/base/v2/apps/:app_token/roles",
        scopes=('base:role:create',),
        doc_url="https://open.feishu.cn/document/docs/bitable-v1/advanced-permission/app-role/create-2.md",
    ),
    "put_base_v2_apps_by_app_token_roles_by_role_id": ApiSpec(
        title='更新自定义角色',
        method="PUT",
        path="/open-apis/base/v2/apps/:app_token/roles/:role_id",
        scopes=('base:role:update',),
        doc_url="https://open.feishu.cn/document/docs/bitable-v1/advanced-permission/app-role/update-2.md",
    ),
    "post_bitable_v1_apps": ApiSpec(
        title='创建多维表格',
        method="POST",
        path="/open-apis/bitable/v1/apps",
        scopes=('base:app:create', 'bitable:app',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/bitable-v1/app/create.md",
    ),
    "get_bitable_v1_apps_by_app_token": ApiSpec(
        title='获取多维表格元数据',
        method="GET",
        path="/open-apis/bitable/v1/apps/:app_token",
        scopes=('base:app:read', 'bitable:app', 'bitable:app:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/bitable-v1/app/get.md",
    ),
    "put_bitable_v1_apps_by_app_token": ApiSpec(
        title='更新多维表格元数据',
        method="PUT",
        path="/open-apis/bitable/v1/apps/:app_token",
        scopes=('base:app:update', 'bitable:app',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/bitable-v1/app/update.md",
    ),
    "post_bitable_v1_apps_by_app_token_copy": ApiSpec(
        title='复制多维表格',
        method="POST",
        path="/open-apis/bitable/v1/apps/:app_token/copy",
        scopes=('base:app:copy', 'bitable:app',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/bitable-v1/app/copy.md",
    ),
    "get_bitable_v1_apps_by_app_token_dashboards": ApiSpec(
        title='列出仪表盘',
        method="GET",
        path="/open-apis/bitable/v1/apps/:app_token/dashboards",
        scopes=('base:dashboard:read', 'bitable:app', 'bitable:app:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/bitable-v1/app-dashboard/list.md",
    ),
    "post_bitable_v1_apps_by_app_token_dashboards_by_block_id_copy": ApiSpec(
        title='复制仪表盘',
        method="POST",
        path="/open-apis/bitable/v1/apps/:app_token/dashboards/:block_id/copy",
        scopes=('base:dashboard:copy', 'bitable:app',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/bitable-v1/app-dashboard/copy.md",
    ),
    "delete_bitable_v1_apps_by_app_token_roles_by_role_id": ApiSpec(
        title='删除自定义角色',
        method="DELETE",
        path="/open-apis/bitable/v1/apps/:app_token/roles/:role_id",
        scopes=('base:role:delete', 'bitable:app',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/bitable-v1/advanced-permission/app-role/delete.md",
    ),
    "get_bitable_v1_apps_by_app_token_roles_by_role_id_members": ApiSpec(
        title='列出协作者',
        method="GET",
        path="/open-apis/bitable/v1/apps/:app_token/roles/:role_id/members",
        scopes=('base:collaborator:read', 'bitable:app', 'bitable:app:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/bitable-v1/advanced-permission/app-role-member/list.md",
    ),
    "post_bitable_v1_apps_by_app_token_roles_by_role_id_members": ApiSpec(
        title='新增协作者',
        method="POST",
        path="/open-apis/bitable/v1/apps/:app_token/roles/:role_id/members",
        scopes=('base:collaborator:create', 'bitable:app',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/bitable-v1/advanced-permission/app-role-member/create.md",
    ),
    "delete_bitable_v1_apps_by_app_token_roles_by_role_id_members_by_member_id": ApiSpec(
        title='删除协作者',
        method="DELETE",
        path="/open-apis/bitable/v1/apps/:app_token/roles/:role_id/members/:member_id",
        scopes=('base:collaborator:delete', 'bitable:app',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/bitable-v1/advanced-permission/app-role-member/delete.md",
    ),
    "post_bitable_v1_apps_by_app_token_roles_by_role_id_members_batch_create": ApiSpec(
        title='批量新增协作者',
        method="POST",
        path="/open-apis/bitable/v1/apps/:app_token/roles/:role_id/members/batch_create",
        scopes=('base:collaborator:create', 'bitable:app',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/bitable-v1/advanced-permission/app-role-member/batch_create.md",
    ),
    "post_bitable_v1_apps_by_app_token_roles_by_role_id_members_batch_delete": ApiSpec(
        title='批量删除协作者',
        method="POST",
        path="/open-apis/bitable/v1/apps/:app_token/roles/:role_id/members/batch_delete",
        scopes=('base:collaborator:delete', 'bitable:app',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/bitable-v1/advanced-permission/app-role-member/batch_delete.md",
    ),
    "get_bitable_v1_apps_by_app_token_tables": ApiSpec(
        title='列出数据表',
        method="GET",
        path="/open-apis/bitable/v1/apps/:app_token/tables",
        scopes=('base:table:read', 'bitable:app', 'bitable:app:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/bitable-v1/app-table/list.md",
    ),
    "post_bitable_v1_apps_by_app_token_tables": ApiSpec(
        title='新增一个数据表',
        method="POST",
        path="/open-apis/bitable/v1/apps/:app_token/tables",
        scopes=('base:table:create', 'bitable:app',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/bitable-v1/app-table/create.md",
    ),
    "delete_bitable_v1_apps_by_app_token_tables_by_table_id": ApiSpec(
        title='删除一个数据表',
        method="DELETE",
        path="/open-apis/bitable/v1/apps/:app_token/tables/:table_id",
        scopes=('base:table:delete', 'bitable:app',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/bitable-v1/app-table/delete.md",
    ),
    "patch_bitable_v1_apps_by_app_token_tables_by_table_id": ApiSpec(
        title='更新数据表',
        method="PATCH",
        path="/open-apis/bitable/v1/apps/:app_token/tables/:table_id",
        scopes=('base:table:update', 'bitable:app',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/bitable-v1/app-table/patch.md",
    ),
    "get_bitable_v1_apps_by_app_token_tables_by_table_id_fields": ApiSpec(
        title='列出字段',
        method="GET",
        path="/open-apis/bitable/v1/apps/:app_token/tables/:table_id/fields",
        scopes=('base:field:read', 'bitable:app', 'bitable:app:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/bitable-v1/app-table-field/list.md",
    ),
    "post_bitable_v1_apps_by_app_token_tables_by_table_id_fields": ApiSpec(
        title='新增字段',
        method="POST",
        path="/open-apis/bitable/v1/apps/:app_token/tables/:table_id/fields",
        scopes=('base:field:create', 'bitable:app',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/bitable-v1/app-table-field/create.md",
    ),
    "delete_bitable_v1_apps_by_app_token_tables_by_table_id_fields_by_field_id": ApiSpec(
        title='删除字段',
        method="DELETE",
        path="/open-apis/bitable/v1/apps/:app_token/tables/:table_id/fields/:field_id",
        scopes=('base:field:delete', 'bitable:app',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/bitable-v1/app-table-field/delete.md",
    ),
    "put_bitable_v1_apps_by_app_token_tables_by_table_id_fields_by_field_id": ApiSpec(
        title='更新字段',
        method="PUT",
        path="/open-apis/bitable/v1/apps/:app_token/tables/:table_id/fields/:field_id",
        scopes=('base:field:update', 'bitable:app',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/bitable-v1/app-table-field/update.md",
    ),
    "get_bitable_v1_apps_by_app_token_tables_by_table_id_forms_by_form_id": ApiSpec(
        title='获取表单元数据',
        method="GET",
        path="/open-apis/bitable/v1/apps/:app_token/tables/:table_id/forms/:form_id",
        scopes=('base:form:read', 'bitable:app', 'bitable:app:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/bitable-v1/form/get.md",
    ),
    "patch_bitable_v1_apps_by_app_token_tables_by_table_id_forms_by_form_id": ApiSpec(
        title='更新表单元数据',
        method="PATCH",
        path="/open-apis/bitable/v1/apps/:app_token/tables/:table_id/forms/:form_id",
        scopes=('base:form:update', 'bitable:app',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/bitable-v1/form/patch-2.md",
    ),
    "get_bitable_v1_apps_by_app_token_tables_by_table_id_forms_by_form_id_fields": ApiSpec(
        title='列出表单问题',
        method="GET",
        path="/open-apis/bitable/v1/apps/:app_token/tables/:table_id/forms/:form_id/fields",
        scopes=('base:form:read', 'bitable:app', 'bitable:app:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/bitable-v1/form/list.md",
    ),
    "patch_bitable_v1_apps_by_app_token_tables_by_table_id_forms_by_form_id_fields_by_field_id": ApiSpec(
        title='更新表单问题',
        method="PATCH",
        path="/open-apis/bitable/v1/apps/:app_token/tables/:table_id/forms/:form_id/fields/:field_id",
        scopes=('base:form:update', 'bitable:app',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/bitable-v1/form/patch.md",
    ),
    "post_bitable_v1_apps_by_app_token_tables_by_table_id_records": ApiSpec(
        title='新增记录',
        method="POST",
        path="/open-apis/bitable/v1/apps/:app_token/tables/:table_id/records",
        scopes=('base:record:create', 'bitable:app',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/bitable-v1/app-table-record/create.md",
    ),
    "delete_bitable_v1_apps_by_app_token_tables_by_table_id_records_by_record_id": ApiSpec(
        title='删除记录',
        method="DELETE",
        path="/open-apis/bitable/v1/apps/:app_token/tables/:table_id/records/:record_id",
        scopes=('base:record:delete', 'bitable:app',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/bitable-v1/app-table-record/delete.md",
    ),
    "put_bitable_v1_apps_by_app_token_tables_by_table_id_records_by_record_id": ApiSpec(
        title='更新记录',
        method="PUT",
        path="/open-apis/bitable/v1/apps/:app_token/tables/:table_id/records/:record_id",
        scopes=('base:record:update', 'bitable:app',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/bitable-v1/app-table-record/update.md",
    ),
    "post_bitable_v1_apps_by_app_token_tables_by_table_id_records_batch_create": ApiSpec(
        title='新增多条记录',
        method="POST",
        path="/open-apis/bitable/v1/apps/:app_token/tables/:table_id/records/batch_create",
        scopes=('base:record:create', 'bitable:app',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/bitable-v1/app-table-record/batch_create.md",
    ),
    "post_bitable_v1_apps_by_app_token_tables_by_table_id_records_batch_delete": ApiSpec(
        title='删除多条记录',
        method="POST",
        path="/open-apis/bitable/v1/apps/:app_token/tables/:table_id/records/batch_delete",
        scopes=('base:record:delete', 'bitable:app',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/bitable-v1/app-table-record/batch_delete.md",
    ),
    "post_bitable_v1_apps_by_app_token_tables_by_table_id_records_batch_get": ApiSpec(
        title='批量获取记录',
        method="POST",
        path="/open-apis/bitable/v1/apps/:app_token/tables/:table_id/records/batch_get",
        scopes=('base:record:read', 'bitable:app', 'bitable:app:readonly',),
        doc_url="https://open.feishu.cn/document/docs/bitable-v1/app-table-record/batch_get.md",
    ),
    "post_bitable_v1_apps_by_app_token_tables_by_table_id_records_batch_update": ApiSpec(
        title='更新多条记录',
        method="POST",
        path="/open-apis/bitable/v1/apps/:app_token/tables/:table_id/records/batch_update",
        scopes=('base:record:update', 'bitable:app',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/bitable-v1/app-table-record/batch_update.md",
    ),
    "post_bitable_v1_apps_by_app_token_tables_by_table_id_records_search": ApiSpec(
        title='查询记录',
        method="POST",
        path="/open-apis/bitable/v1/apps/:app_token/tables/:table_id/records/search",
        scopes=('base:record:retrieve', 'bitable:app', 'bitable:app:readonly',),
        doc_url="https://open.feishu.cn/document/docs/bitable-v1/app-table-record/search.md",
    ),
    "get_bitable_v1_apps_by_app_token_tables_by_table_id_views": ApiSpec(
        title='列出视图',
        method="GET",
        path="/open-apis/bitable/v1/apps/:app_token/tables/:table_id/views",
        scopes=('base:view:read', 'bitable:app', 'bitable:app:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/bitable-v1/app-table-view/list.md",
    ),
    "post_bitable_v1_apps_by_app_token_tables_by_table_id_views": ApiSpec(
        title='新增视图',
        method="POST",
        path="/open-apis/bitable/v1/apps/:app_token/tables/:table_id/views",
        scopes=('base:view:write_only', 'bitable:app',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/bitable-v1/app-table-view/create.md",
    ),
    "delete_bitable_v1_apps_by_app_token_tables_by_table_id_views_by_view_id": ApiSpec(
        title='删除视图',
        method="DELETE",
        path="/open-apis/bitable/v1/apps/:app_token/tables/:table_id/views/:view_id",
        scopes=('base:view:write_only', 'bitable:app',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/bitable-v1/app-table-view/delete.md",
    ),
    "get_bitable_v1_apps_by_app_token_tables_by_table_id_views_by_view_id": ApiSpec(
        title='获取视图',
        method="GET",
        path="/open-apis/bitable/v1/apps/:app_token/tables/:table_id/views/:view_id",
        scopes=('base:view:read', 'bitable:app', 'bitable:app:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/bitable-v1/app-table-view/get.md",
    ),
    "patch_bitable_v1_apps_by_app_token_tables_by_table_id_views_by_view_id": ApiSpec(
        title='更新视图',
        method="PATCH",
        path="/open-apis/bitable/v1/apps/:app_token/tables/:table_id/views/:view_id",
        scopes=('base:view:write_only', 'bitable:app',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/bitable-v1/app-table-view/patch.md",
    ),
    "post_bitable_v1_apps_by_app_token_tables_batch_create": ApiSpec(
        title='新增多个数据表',
        method="POST",
        path="/open-apis/bitable/v1/apps/:app_token/tables/batch_create",
        scopes=('base:table:create', 'bitable:app',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/bitable-v1/app-table/batch_create.md",
    ),
    "post_bitable_v1_apps_by_app_token_tables_batch_delete": ApiSpec(
        title='删除多个数据表',
        method="POST",
        path="/open-apis/bitable/v1/apps/:app_token/tables/batch_delete",
        scopes=('base:table:delete', 'bitable:app',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/bitable-v1/app-table/batch_delete.md",
    ),
    "get_bitable_v1_apps_by_app_token_workflows": ApiSpec(
        title='列出自动化流程',
        method="GET",
        path="/open-apis/bitable/v1/apps/:app_token/workflows",
        scopes=('base:workflow:read', 'bitable:app', 'bitable:app:readonly',),
        doc_url="https://open.feishu.cn/document/docs/bitable-v1/app-workflow/list.md",
    ),
    "put_bitable_v1_apps_by_app_token_workflows_by_workflow_id": ApiSpec(
        title='更新自动化流程状态',
        method="PUT",
        path="/open-apis/bitable/v1/apps/:app_token/workflows/:workflow_id",
        scopes=('base:workflow:write', 'bitable:app',),
        doc_url="https://open.feishu.cn/document/docs/bitable-v1/app-workflow/update.md",
    ),
    "get_board_v1_whiteboards_by_whiteboard_id_download_as_image": ApiSpec(
        title='获取画板缩略图片',
        method="GET",
        path="/open-apis/board/v1/whiteboards/:whiteboard_id/download_as_image",
        scopes=('board:whiteboard:node:read',),
        doc_url="https://open.feishu.cn/document/docs/board-v1/whiteboard/download_as_image.md",
    ),
    "get_board_v1_whiteboards_by_whiteboard_id_nodes": ApiSpec(
        title='获取所有节点',
        method="GET",
        path="/open-apis/board/v1/whiteboards/:whiteboard_id/nodes",
        scopes=('board:whiteboard:node:read',),
        doc_url="https://open.feishu.cn/document/docs/board-v1/whiteboard-node/list.md",
    ),
    "get_board_v1_whiteboards_by_whiteboard_id_theme": ApiSpec(
        title='获取画板主题',
        method="GET",
        path="/open-apis/board/v1/whiteboards/:whiteboard_id/theme",
        scopes=('board:whiteboard:node:read',),
        doc_url="https://open.feishu.cn/document/ukTMukTMukTM/uUDN04SN0QjL1QDN/board-v1/whiteboard/theme.md",
    ),
    "get_docs_v1_content": ApiSpec(
        title='获取云文档内容',
        method="GET",
        path="/open-apis/docs/v1/content",
        scopes=('docs:document.content:read',),
        doc_url="https://open.feishu.cn/document/docs/docs-v1/get.md",
    ),
    "post_docx_v1_documents": ApiSpec(
        title='创建文档',
        method="POST",
        path="/open-apis/docx/v1/documents",
        scopes=('docx:document', 'docx:document:create',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/docs/docx-v1/document/create.md",
    ),
    "get_docx_v1_documents_by_document_id": ApiSpec(
        title='获取文档基本信息',
        method="GET",
        path="/open-apis/docx/v1/documents/:document_id",
        scopes=('docx:document', 'docx:document:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/docs/docx-v1/document/get.md",
    ),
    "get_docx_v1_documents_by_document_id_blocks": ApiSpec(
        title='获取文档所有块',
        method="GET",
        path="/open-apis/docx/v1/documents/:document_id/blocks",
        scopes=('docx:document', 'docx:document:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/docs/docx-v1/document/list.md",
    ),
    "get_docx_v1_documents_by_document_id_blocks_by_block_id": ApiSpec(
        title='获取块的内容',
        method="GET",
        path="/open-apis/docx/v1/documents/:document_id/blocks/:block_id",
        scopes=('docx:document', 'docx:document:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/docs/docx-v1/document-block/get.md",
    ),
    "patch_docx_v1_documents_by_document_id_blocks_by_block_id": ApiSpec(
        title='更新块的内容',
        method="PATCH",
        path="/open-apis/docx/v1/documents/:document_id/blocks/:block_id",
        scopes=('docx:document', 'docx:document:write_only',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/docs/docx-v1/document-block/patch.md",
    ),
    "get_docx_v1_documents_by_document_id_blocks_by_block_id_children": ApiSpec(
        title='获取所有子块',
        method="GET",
        path="/open-apis/docx/v1/documents/:document_id/blocks/:block_id/children",
        scopes=('docx:document', 'docx:document:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/docs/docx-v1/document-block/get-2.md",
    ),
    "post_docx_v1_documents_by_document_id_blocks_by_block_id_children": ApiSpec(
        title='创建块',
        method="POST",
        path="/open-apis/docx/v1/documents/:document_id/blocks/:block_id/children",
        scopes=('docx:document', 'docx:document:write_only',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/docs/docx-v1/document-block/create.md",
    ),
    "delete_docx_v1_documents_by_document_id_blocks_by_block_id_children_batch_delete": ApiSpec(
        title='删除块',
        method="DELETE",
        path="/open-apis/docx/v1/documents/:document_id/blocks/:block_id/children/batch_delete",
        scopes=('docx:document',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/docs/docx-v1/document-block/batch_delete.md",
    ),
    "post_docx_v1_documents_by_document_id_blocks_by_block_id_descendant": ApiSpec(
        title='创建嵌套块',
        method="POST",
        path="/open-apis/docx/v1/documents/:document_id/blocks/:block_id/descendant",
        scopes=('docx:document', 'docx:document:write_only',),
        doc_url="https://open.feishu.cn/document/docs/docs/document-block/create-2.md",
    ),
    "patch_docx_v1_documents_by_document_id_blocks_batch_update": ApiSpec(
        title='批量更新块的内容',
        method="PATCH",
        path="/open-apis/docx/v1/documents/:document_id/blocks/batch_update",
        scopes=('docx:document', 'docx:document:write_only',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/docs/docx-v1/document-block/batch_update.md",
    ),
    "get_docx_v1_documents_by_document_id_raw_content": ApiSpec(
        title='获取文档纯文本内容',
        method="GET",
        path="/open-apis/docx/v1/documents/:document_id/raw_content",
        scopes=('docx:document', 'docx:document:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/docs/docx-v1/document/raw_content.md",
    ),
    "post_docx_v1_documents_blocks_convert": ApiSpec(
        title='Markdown/HTML 内容转换为文档块',
        method="POST",
        path="/open-apis/docx/v1/documents/blocks/convert",
        scopes=('docx:document.block:convert',),
        doc_url="https://open.feishu.cn/document/ukTMukTMukTM/uUDN04SN0QjL1QDN/document-docx/docx-v1/document/convert.md",
    ),
    "get_drive_explorer_v2_folder_by_folderToken_meta": ApiSpec(
        title='获取文件夹元数据',
        method="GET",
        path="/open-apis/drive/explorer/v2/folder/:folderToken/meta",
        scopes=('drive:drive', 'drive:drive.metadata:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/drive-v1/folder/get-folder-meta.md",
    ),
    "get_drive_explorer_v2_root_folder_meta": ApiSpec(
        title='获取我的空间（根文件夹）元数据',
        method="GET",
        path="/open-apis/drive/explorer/v2/root_folder/meta",
        scopes=('drive:drive', 'drive:drive.metadata:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/drive-v1/folder/get-root-folder-meta.md",
    ),
    "post_drive_v1_export_tasks": ApiSpec(
        title='创建导出任务',
        method="POST",
        path="/open-apis/drive/v1/export_tasks",
        scopes=('docs:document:export', 'drive:export:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/drive-v1/export_task/create.md",
    ),
    "get_drive_v1_export_tasks_by_ticket": ApiSpec(
        title='查询导出任务结果',
        method="GET",
        path="/open-apis/drive/v1/export_tasks/:ticket",
        scopes=('docs:document:export', 'drive:export:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/drive-v1/export_task/get.md",
    ),
    "get_drive_v1_export_tasks_file_by_file_token_download": ApiSpec(
        title='下载导出文件',
        method="GET",
        path="/open-apis/drive/v1/export_tasks/file/:file_token/download",
        scopes=('docs:document:export', 'drive:export:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/drive-v1/export_task/download.md",
    ),
    "get_drive_v1_files": ApiSpec(
        title='获取文件夹中的文件清单',
        method="GET",
        path="/open-apis/drive/v1/files",
        scopes=('drive:drive', 'drive:drive:readonly', 'space:document:retrieve',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/drive-v1/folder/list.md",
    ),
    "delete_drive_v1_files_by_file_token": ApiSpec(
        title='删除文件或文件夹',
        method="DELETE",
        path="/open-apis/drive/v1/files/:file_token",
        scopes=('drive:drive', 'space:document:delete',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/drive-v1/file/delete.md",
    ),
    "get_drive_v1_files_by_file_token_comments": ApiSpec(
        title='获取云文档所有评论',
        method="GET",
        path="/open-apis/drive/v1/files/:file_token/comments",
        scopes=('docs:doc', 'docs:doc:readonly', 'docs:document.comment:read', 'drive:drive', 'drive:drive:readonly', 'sheets:spreadsheet', 'sheets:spreadsheet:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/CommentAPI/list.md",
    ),
    "post_drive_v1_files_by_file_token_comments": ApiSpec(
        title='添加全文评论',
        method="POST",
        path="/open-apis/drive/v1/files/:file_token/comments",
        scopes=('docs:doc', 'docs:doc:readonly', 'docs:document.comment:create', 'docs:document.comment:write_only', 'drive:drive', 'drive:drive:readonly', 'sheets:spreadsheet', 'sheets:spreadsheet:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/CommentAPI/create.md",
    ),
    "get_drive_v1_files_by_file_token_comments_by_comment_id": ApiSpec(
        title='获取全文评论',
        method="GET",
        path="/open-apis/drive/v1/files/:file_token/comments/:comment_id",
        scopes=('docs:doc', 'docs:doc:readonly', 'docs:document.comment:read', 'drive:drive', 'drive:drive:readonly', 'sheets:spreadsheet', 'sheets:spreadsheet:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/CommentAPI/get.md",
    ),
    "patch_drive_v1_files_by_file_token_comments_by_comment_id": ApiSpec(
        title='解决/恢复评论',
        method="PATCH",
        path="/open-apis/drive/v1/files/:file_token/comments/:comment_id",
        scopes=('docs:doc', 'docs:doc:readonly', 'docs:document.comment:update', 'docs:document.comment:write_only', 'drive:drive', 'drive:drive:readonly', 'sheets:spreadsheet', 'sheets:spreadsheet:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/CommentAPI/patch.md",
    ),
    "get_drive_v1_files_by_file_token_comments_by_comment_id_replies": ApiSpec(
        title='获取回复信息',
        method="GET",
        path="/open-apis/drive/v1/files/:file_token/comments/:comment_id/replies",
        scopes=('docs:document.comment:read', 'drive:drive', 'drive:drive:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/CommentAPI/list-2.md",
    ),
    "delete_drive_v1_files_by_file_token_comments_by_comment_id_replies_by_reply_id": ApiSpec(
        title='删除回复',
        method="DELETE",
        path="/open-apis/drive/v1/files/:file_token/comments/:comment_id/replies/:reply_id",
        scopes=('docs:doc', 'docs:doc:readonly', 'docs:document.comment:delete', 'docs:document.comment:write_only', 'drive:drive', 'drive:drive:readonly', 'sheets:spreadsheet', 'sheets:spreadsheet:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/CommentAPI/delete.md",
    ),
    "put_drive_v1_files_by_file_token_comments_by_comment_id_replies_by_reply_id": ApiSpec(
        title='更新回复的内容',
        method="PUT",
        path="/open-apis/drive/v1/files/:file_token/comments/:comment_id/replies/:reply_id",
        scopes=('docs:doc', 'docs:doc:readonly', 'docs:document.comment:update', 'docs:document.comment:write_only', 'drive:drive', 'drive:drive:readonly', 'sheets:spreadsheet', 'sheets:spreadsheet:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/CommentAPI/update.md",
    ),
    "post_drive_v1_files_by_file_token_comments_batch_query": ApiSpec(
        title='批量获取评论',
        method="POST",
        path="/open-apis/drive/v1/files/:file_token/comments/batch_query",
        scopes=('docs:document.comment:read', 'drive:drive', 'drive:drive:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/CommentAPI/batch_query.md",
    ),
    "post_drive_v1_files_by_file_token_copy": ApiSpec(
        title='复制文件',
        method="POST",
        path="/open-apis/drive/v1/files/:file_token/copy",
        scopes=('docs:document:copy', 'drive:drive',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/drive-v1/file/copy.md",
    ),
    "delete_drive_v1_files_by_file_token_delete_subscribe": ApiSpec(
        title='取消云文档事件订阅',
        method="DELETE",
        path="/open-apis/drive/v1/files/:file_token/delete_subscribe",
        scopes=('docs:doc', 'docs:event:subscribe', 'drive:drive', 'sheets:spreadsheet',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/drive-v1/event/delete_subscribe.md",
    ),
    "get_drive_v1_files_by_file_token_download": ApiSpec(
        title='下载文件',
        method="GET",
        path="/open-apis/drive/v1/files/:file_token/download",
        scopes=('drive:drive', 'drive:drive:readonly', 'drive:file', 'drive:file:download', 'drive:file:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/drive-v1/download/download.md",
    ),
    "get_drive_v1_files_by_file_token_get_subscribe": ApiSpec(
        title='查询云文档事件订阅状态',
        method="GET",
        path="/open-apis/drive/v1/files/:file_token/get_subscribe",
        scopes=('docs:doc', 'docs:event:subscribe', 'drive:drive', 'sheets:spreadsheet',),
        doc_url="https://open.feishu.cn/document/docs/drive-v1/event/get_subscribe.md",
    ),
    "post_drive_v1_files_by_file_token_move": ApiSpec(
        title='移动文件或文件夹',
        method="POST",
        path="/open-apis/drive/v1/files/:file_token/move",
        scopes=('drive:drive', 'space:document:move',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/drive-v1/file/move.md",
    ),
    "get_drive_v1_files_by_file_token_statistics": ApiSpec(
        title='获取文件统计信息',
        method="GET",
        path="/open-apis/drive/v1/files/:file_token/statistics",
        scopes=('drive:drive', 'drive:drive.metadata:readonly', 'drive:drive:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/drive-v1/file/get.md",
    ),
    "post_drive_v1_files_by_file_token_subscribe": ApiSpec(
        title='订阅云文档事件',
        method="POST",
        path="/open-apis/drive/v1/files/:file_token/subscribe",
        scopes=('docs:doc', 'docs:event:subscribe', 'drive:drive', 'sheets:spreadsheet',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/drive-v1/event/subscribe.md",
    ),
    "post_drive_v1_files_by_file_token_subscriptions": ApiSpec(
        title='创建订阅',
        method="POST",
        path="/open-apis/drive/v1/files/:file_token/subscriptions",
        scopes=('docs:document.subscription', 'drive:drive', 'drive:drive:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/docs-assistant/file-subscription/create.md",
    ),
    "get_drive_v1_files_by_file_token_subscriptions_by_subscription_id": ApiSpec(
        title='获取订阅状态',
        method="GET",
        path="/open-apis/drive/v1/files/:file_token/subscriptions/:subscription_id",
        scopes=('docs:document.subscription:read', 'drive:drive', 'drive:drive:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/docs-assistant/file-subscription/get.md",
    ),
    "patch_drive_v1_files_by_file_token_subscriptions_by_subscription_id": ApiSpec(
        title='更新订阅状态',
        method="PATCH",
        path="/open-apis/drive/v1/files/:file_token/subscriptions/:subscription_id",
        scopes=('docs:document.subscription', 'drive:drive', 'drive:drive:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/docs-assistant/file-subscription/patch.md",
    ),
    "get_drive_v1_files_by_file_token_versions": ApiSpec(
        title='获取文档版本列表',
        method="GET",
        path="/open-apis/drive/v1/files/:file_token/versions",
        scopes=('drive:drive:version', 'drive:drive:version:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/drive-v1/file-version/list.md",
    ),
    "post_drive_v1_files_by_file_token_versions": ApiSpec(
        title='创建文档版本',
        method="POST",
        path="/open-apis/drive/v1/files/:file_token/versions",
        scopes=('drive:drive:version',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/drive-v1/file-version/create.md",
    ),
    "delete_drive_v1_files_by_file_token_versions_by_version_id": ApiSpec(
        title='删除文档版本',
        method="DELETE",
        path="/open-apis/drive/v1/files/:file_token/versions/:version_id",
        scopes=('drive:drive:version',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/drive-v1/file-version/delete.md",
    ),
    "get_drive_v1_files_by_file_token_versions_by_version_id": ApiSpec(
        title='获取文档版本信息',
        method="GET",
        path="/open-apis/drive/v1/files/:file_token/versions/:version_id",
        scopes=('drive:drive:version', 'drive:drive:version:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/drive-v1/file-version/get.md",
    ),
    "get_drive_v1_files_by_file_token_view_records": ApiSpec(
        title='获取文件访问记录',
        method="GET",
        path="/open-apis/drive/v1/files/:file_token/view_records",
        scopes=('contact:user.base:readonly', 'drive:file:view_record:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/drive-v1/file-view_record/list.md",
    ),
    "post_drive_v1_files_create_folder": ApiSpec(
        title='新建文件夹',
        method="POST",
        path="/open-apis/drive/v1/files/create_folder",
        scopes=('drive:drive', 'space:folder:create',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/drive-v1/folder/create_folder.md",
    ),
    "post_drive_v1_files_create_shortcut": ApiSpec(
        title='创建文件快捷方式',
        method="POST",
        path="/open-apis/drive/v1/files/create_shortcut",
        scopes=('drive:drive', 'space:document:shortcut',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/drive-v1/file/create_shortcut.md",
    ),
    "get_drive_v1_files_task_check": ApiSpec(
        title='查询异步任务状态',
        method="GET",
        path="/open-apis/drive/v1/files/task_check",
        scopes=('drive:drive', 'drive:drive.metadata:readonly', 'drive:drive:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/drive-v1/file/async-task/task_check.md",
    ),
    "post_drive_v1_files_upload_all": ApiSpec(
        title='上传文件',
        method="POST",
        path="/open-apis/drive/v1/files/upload_all",
        scopes=('drive:drive', 'drive:file', 'drive:file:upload',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/drive-v1/upload/upload_all.md",
    ),
    "post_drive_v1_files_upload_finish": ApiSpec(
        title='分片上传文件',
        method="POST",
        path="/open-apis/drive/v1/files/upload_finish",
        scopes=('drive:drive', 'drive:file', 'drive:file:upload',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/drive-v1/upload/multipart-upload-file-/upload_finish.md",
    ),
    "post_drive_v1_files_upload_part": ApiSpec(
        title='分片上传文件',
        method="POST",
        path="/open-apis/drive/v1/files/upload_part",
        scopes=('drive:drive', 'drive:file', 'drive:file:upload',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/drive-v1/upload/multipart-upload-file-/upload_part.md",
    ),
    "post_drive_v1_files_upload_prepare": ApiSpec(
        title='分片上传文件',
        method="POST",
        path="/open-apis/drive/v1/files/upload_prepare",
        scopes=('drive:drive', 'drive:file', 'drive:file:upload',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/drive-v1/upload/multipart-upload-file-/upload_prepare.md",
    ),
    "post_drive_v1_import_tasks": ApiSpec(
        title='创建导入任务',
        method="POST",
        path="/open-apis/drive/v1/import_tasks",
        scopes=('docs:document:import', 'drive:drive',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/drive-v1/import_task/create.md",
    ),
    "get_drive_v1_import_tasks_by_ticket": ApiSpec(
        title='查询导入任务结果',
        method="GET",
        path="/open-apis/drive/v1/import_tasks/:ticket",
        scopes=('docs:document:import', 'drive:drive', 'drive:drive:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/drive-v1/import_task/get.md",
    ),
    "get_drive_v1_medias_by_file_token_download": ApiSpec(
        title='下载素材',
        method="GET",
        path="/open-apis/drive/v1/medias/:file_token/download",
        scopes=('bitable:app', 'bitable:app:readonly', 'docs:doc', 'docs:doc:readonly', 'docs:document.media:download', 'drive:drive', 'drive:drive:readonly', 'sheets:spreadsheet', 'sheets:spreadsheet:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/drive-v1/media/download.md",
    ),
    "get_drive_v1_medias_batch_get_tmp_download_url": ApiSpec(
        title='获取素材临时下载链接',
        method="GET",
        path="/open-apis/drive/v1/medias/batch_get_tmp_download_url",
        scopes=('bitable:app', 'bitable:app:readonly', 'docs:doc', 'docs:doc:readonly', 'docs:document.media:download', 'drive:drive', 'drive:drive:readonly', 'sheets:spreadsheet', 'sheets:spreadsheet:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/drive-v1/media/batch_get_tmp_download_url.md",
    ),
    "post_drive_v1_medias_upload_all": ApiSpec(
        title='上传素材',
        method="POST",
        path="/open-apis/drive/v1/medias/upload_all",
        scopes=('bitable:app', 'docs:doc', 'docs:document.media:upload', 'drive:drive', 'sheets:spreadsheet',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/drive-v1/media/upload_all.md",
    ),
    "post_drive_v1_medias_upload_finish": ApiSpec(
        title='分片上传素材',
        method="POST",
        path="/open-apis/drive/v1/medias/upload_finish",
        scopes=('bitable:app', 'docs:doc', 'docs:document.media:upload', 'drive:drive', 'sheets:spreadsheet',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/drive-v1/media/multipart-upload-media/upload_finish.md",
    ),
    "post_drive_v1_medias_upload_part": ApiSpec(
        title='分片上传素材',
        method="POST",
        path="/open-apis/drive/v1/medias/upload_part",
        scopes=('bitable:app', 'docs:doc', 'docs:document.media:upload', 'drive:drive', 'sheets:spreadsheet',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/drive-v1/media/multipart-upload-media/upload_part.md",
    ),
    "post_drive_v1_medias_upload_prepare": ApiSpec(
        title='分片上传素材',
        method="POST",
        path="/open-apis/drive/v1/medias/upload_prepare",
        scopes=('bitable:app', 'docs:doc', 'docs:document.media:upload', 'drive:drive', 'sheets:spreadsheet',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/drive-v1/media/multipart-upload-media/upload_prepare.md",
    ),
    "post_drive_v1_metas_batch_query": ApiSpec(
        title='获取文件元数据',
        method="POST",
        path="/open-apis/drive/v1/metas/batch_query",
        scopes=('drive:drive', 'drive:drive.metadata:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/drive-v1/file/batch_query.md",
    ),
    "get_drive_v1_permissions_by_token_members": ApiSpec(
        title='获取云文档协作者',
        method="GET",
        path="/open-apis/drive/v1/permissions/:token/members",
        scopes=('bitable:app', 'bitable:bitable', 'docs:doc', 'docs:permission.member:retrieve', 'drive:drive', 'sheets:spreadsheet', 'wiki:wiki',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/permission/permission-member/list.md",
    ),
    "post_drive_v1_permissions_by_token_members": ApiSpec(
        title='增加协作者权限',
        method="POST",
        path="/open-apis/drive/v1/permissions/:token/members",
        scopes=('bitable:app', 'bitable:bitable', 'docs:doc', 'docs:permission.member:create', 'drive:drive', 'drive:file', 'sheets:spreadsheet', 'wiki:wiki',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/permission/permission-member/create.md",
    ),
    "delete_drive_v1_permissions_by_token_members_by_member_id": ApiSpec(
        title='移除云文档协作者权限',
        method="DELETE",
        path="/open-apis/drive/v1/permissions/:token/members/:member_id",
        scopes=('bitable:app', 'bitable:bitable', 'docs:doc', 'docs:permission.member:delete', 'drive:drive', 'drive:file', 'sheets:spreadsheet', 'wiki:wiki',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/permission/permission-member/delete.md",
    ),
    "put_drive_v1_permissions_by_token_members_by_member_id": ApiSpec(
        title='更新协作者权限',
        method="PUT",
        path="/open-apis/drive/v1/permissions/:token/members/:member_id",
        scopes=('bitable:app', 'bitable:bitable', 'docs:doc', 'docs:permission.member:update', 'drive:drive', 'drive:file', 'sheets:spreadsheet', 'wiki:wiki',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/permission/permission-member/update.md",
    ),
    "get_drive_v1_permissions_by_token_members_auth": ApiSpec(
        title='判断用户云文档权限',
        method="GET",
        path="/open-apis/drive/v1/permissions/:token/members/auth",
        scopes=('bitable:app', 'bitable:bitable', 'docs:doc', 'docs:permission.member:auth', 'drive:drive', 'sheets:spreadsheet', 'wiki:wiki',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/permission/permission-member/auth.md",
    ),
    "post_drive_v1_permissions_by_token_members_batch_create": ApiSpec(
        title='批量增加协作者权限',
        method="POST",
        path="/open-apis/drive/v1/permissions/:token/members/batch_create",
        scopes=('docs:permission.member', 'docs:permission.member:create',),
        doc_url="https://open.feishu.cn/document/docs/permission/permission-member/batch_create.md",
    ),
    "post_drive_v1_permissions_by_token_members_transfer_owner": ApiSpec(
        title='转移云文档所有者',
        method="POST",
        path="/open-apis/drive/v1/permissions/:token/members/transfer_owner",
        scopes=('bitable:app', 'bitable:bitable', 'docs:doc', 'docs:permission.member:transfer', 'drive:drive', 'sheets:spreadsheet', 'wiki:wiki',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/permission/permission-member/transfer_owner.md",
    ),
    "delete_drive_v1_permissions_by_token_public_password": ApiSpec(
        title='停用云文档密码',
        method="DELETE",
        path="/open-apis/drive/v1/permissions/:token/public/password",
        scopes=('bitable:bitable', 'docs:doc', 'docs:permission.setting:write_only', 'drive:drive', 'sheets:spreadsheet', 'wiki:wiki',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/permission/permission-public/permission-public-password/delete.md",
    ),
    "post_drive_v1_permissions_by_token_public_password": ApiSpec(
        title='启用云文档密码',
        method="POST",
        path="/open-apis/drive/v1/permissions/:token/public/password",
        scopes=('bitable:bitable', 'docs:doc', 'docs:permission.setting:write_only', 'drive:drive', 'sheets:spreadsheet', 'wiki:wiki',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/permission/permission-public/permission-public-password/create.md",
    ),
    "put_drive_v1_permissions_by_token_public_password": ApiSpec(
        title='刷新云文档密码',
        method="PUT",
        path="/open-apis/drive/v1/permissions/:token/public/password",
        scopes=('bitable:bitable', 'docs:doc', 'docs:permission.setting:write_only', 'drive:drive', 'sheets:spreadsheet', 'wiki:wiki',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/permission/permission-public/permission-public-password/update.md",
    ),
    "get_drive_v2_files_by_file_token_likes": ApiSpec(
        title='获取云文档的点赞者列表',
        method="GET",
        path="/open-apis/drive/v2/files/:file_token/likes",
        scopes=('drive:file.like:readonly',),
        doc_url="https://open.feishu.cn/document/docs/drive-v1/like/list.md",
    ),
    "get_drive_v2_permissions_by_token_public": ApiSpec(
        title='获取云文档权限设置',
        method="GET",
        path="/open-apis/drive/v2/permissions/:token/public",
        scopes=('bitable:bitable', 'docs:doc', 'docs:permission.setting:read', 'docx:document', 'drive:drive', 'drive:drive:readonly', 'drive:file', 'sheets:spreadsheet', 'wiki:wiki',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/permission/permission-public/get-2.md",
    ),
    "patch_drive_v2_permissions_by_token_public": ApiSpec(
        title='更新云文档权限设置',
        method="PATCH",
        path="/open-apis/drive/v2/permissions/:token/public",
        scopes=('bitable:bitable', 'docs:doc', 'docs:permission.setting:write_only', 'docx:document', 'drive:drive', 'drive:file', 'sheets:spreadsheet', 'wiki:wiki',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/permission/permission-public/patch-2.md",
    ),
    "delete_sheets_v2_spreadsheets_by_spreadsheetToken_dataValidation": ApiSpec(
        title='删除下拉列表设置',
        method="DELETE",
        path="/open-apis/sheets/v2/spreadsheets/:spreadsheetToken/dataValidation",
        scopes=('drive:drive', 'sheets:spreadsheet',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/sheets-v3/datavalidation/delete-datavalidation.md",
    ),
    "get_sheets_v2_spreadsheets_by_spreadsheetToken_dataValidation": ApiSpec(
        title='查询下拉列表设置',
        method="GET",
        path="/open-apis/sheets/v2/spreadsheets/:spreadsheetToken/dataValidation",
        scopes=('drive:drive', 'sheets:spreadsheet',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/sheets-v3/datavalidation/query-datavalidation.md",
    ),
    "post_sheets_v2_spreadsheets_by_spreadsheetToken_dataValidation": ApiSpec(
        title='设置下拉列表',
        method="POST",
        path="/open-apis/sheets/v2/spreadsheets/:spreadsheetToken/dataValidation",
        scopes=('drive:drive', 'sheets:spreadsheet',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/sheets-v3/datavalidation/set-dropdown.md",
    ),
    "put_sheets_v2_spreadsheets_by_spreadsheetToken_dataValidation_by_sheetId": ApiSpec(
        title='更新下拉列表设置',
        method="PUT",
        path="/open-apis/sheets/v2/spreadsheets/:spreadsheetToken/dataValidation/:sheetId",
        scopes=('drive:drive', 'sheets:spreadsheet',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/sheets-v3/datavalidation/update-datavalidation.md",
    ),
    "delete_sheets_v2_spreadsheets_by_spreadsheetToken_dimension_range": ApiSpec(
        title='删除行列',
        method="DELETE",
        path="/open-apis/sheets/v2/spreadsheets/:spreadsheetToken/dimension_range",
        scopes=('drive:drive', 'sheets:spreadsheet',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/sheets-v3/sheet-rowcol/-delete-rows-or-columns.md",
    ),
    "put_sheets_v2_spreadsheets_by_spreadsheetToken_dimension_range": ApiSpec(
        title='更新行列',
        method="PUT",
        path="/open-apis/sheets/v2/spreadsheets/:spreadsheetToken/dimension_range",
        scopes=('drive:drive', 'sheets:spreadsheet',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/sheets-v3/sheet-rowcol/update-rows-or-columns.md",
    ),
    "post_sheets_v2_spreadsheets_by_spreadsheetToken_insert_dimension_range": ApiSpec(
        title='插入行列',
        method="POST",
        path="/open-apis/sheets/v2/spreadsheets/:spreadsheetToken/insert_dimension_range",
        scopes=('drive:drive', 'sheets:spreadsheet',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/sheets-v3/sheet-rowcol/insert-rows-or-columns.md",
    ),
    "post_sheets_v2_spreadsheets_by_spreadsheetToken_merge_cells": ApiSpec(
        title='合并单元格',
        method="POST",
        path="/open-apis/sheets/v2/spreadsheets/:spreadsheetToken/merge_cells",
        scopes=('drive:drive', 'sheets:spreadsheet',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/sheets-v3/data-operation/merge-cells.md",
    ),
    "delete_sheets_v2_spreadsheets_by_spreadsheetToken_protected_range_batch_del": ApiSpec(
        title='删除保护范围',
        method="DELETE",
        path="/open-apis/sheets/v2/spreadsheets/:spreadsheetToken/protected_range_batch_del",
        scopes=('drive:drive', 'sheets:spreadsheet',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/sheets-v3/protect-range/delete-protection-scopes.md",
    ),
    "get_sheets_v2_spreadsheets_by_spreadsheetToken_protected_range_batch_get": ApiSpec(
        title='获取保护范围',
        method="GET",
        path="/open-apis/sheets/v2/spreadsheets/:spreadsheetToken/protected_range_batch_get",
        scopes=('drive:drive', 'sheets:spreadsheet',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/sheets-v3/protect-range/retrieve-protection-scopes.md",
    ),
    "post_sheets_v2_spreadsheets_by_spreadsheetToken_protected_range_batch_update": ApiSpec(
        title='修改保护范围',
        method="POST",
        path="/open-apis/sheets/v2/spreadsheets/:spreadsheetToken/protected_range_batch_update",
        scopes=('drive:drive', 'sheets:spreadsheet',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/sheets-v3/protect-range/modify-protection-scopes.md",
    ),
    "put_sheets_v2_spreadsheets_by_spreadsheetToken_style": ApiSpec(
        title='设置单元格样式',
        method="PUT",
        path="/open-apis/sheets/v2/spreadsheets/:spreadsheetToken/style",
        scopes=('drive:drive', 'sheets:spreadsheet',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/sheets-v3/data-operation/set-cell-style.md",
    ),
    "put_sheets_v2_spreadsheets_by_spreadsheetToken_styles_batch_update": ApiSpec(
        title='批量设置单元格样式',
        method="PUT",
        path="/open-apis/sheets/v2/spreadsheets/:spreadsheetToken/styles_batch_update",
        scopes=('drive:drive', 'sheets:spreadsheet',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/sheets-v3/data-operation/batch-set-cell-style.md",
    ),
    "post_sheets_v2_spreadsheets_by_spreadsheetToken_unmerge_cells": ApiSpec(
        title='拆分单元格',
        method="POST",
        path="/open-apis/sheets/v2/spreadsheets/:spreadsheetToken/unmerge_cells",
        scopes=('drive:drive', 'sheets:spreadsheet',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/sheets-v3/data-operation/split-cells.md",
    ),
    "put_sheets_v2_spreadsheets_by_spreadsheetToken_values": ApiSpec(
        title='向单个范围写入数据',
        method="PUT",
        path="/open-apis/sheets/v2/spreadsheets/:spreadsheetToken/values",
        scopes=('drive:drive', 'sheets:spreadsheet',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/sheets-v3/data-operation/write-data-to-a-single-range.md",
    ),
    "get_sheets_v2_spreadsheets_by_spreadsheetToken_values_by_range": ApiSpec(
        title='读取单个范围',
        method="GET",
        path="/open-apis/sheets/v2/spreadsheets/:spreadsheetToken/values/:range",
        scopes=('drive:drive', 'drive:drive:readonly', 'sheets:spreadsheet', 'sheets:spreadsheet:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/sheets-v3/data-operation/reading-a-single-range.md",
    ),
    "post_sheets_v2_spreadsheets_by_spreadsheetToken_values_append": ApiSpec(
        title='追加数据',
        method="POST",
        path="/open-apis/sheets/v2/spreadsheets/:spreadsheetToken/values_append",
        scopes=('drive:drive', 'sheets:spreadsheet',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/sheets-v3/data-operation/append-data.md",
    ),
    "get_sheets_v2_spreadsheets_by_spreadsheetToken_values_batch_get": ApiSpec(
        title='读取多个范围',
        method="GET",
        path="/open-apis/sheets/v2/spreadsheets/:spreadsheetToken/values_batch_get",
        scopes=('drive:drive', 'drive:drive:readonly', 'sheets:spreadsheet', 'sheets:spreadsheet:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/sheets-v3/data-operation/reading-multiple-ranges.md",
    ),
    "post_sheets_v2_spreadsheets_by_spreadsheetToken_values_batch_update": ApiSpec(
        title='向多个范围写入数据',
        method="POST",
        path="/open-apis/sheets/v2/spreadsheets/:spreadsheetToken/values_batch_update",
        scopes=('drive:drive', 'sheets:spreadsheet',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/sheets-v3/data-operation/write-data-to-multiple-ranges.md",
    ),
    "post_sheets_v2_spreadsheets_by_spreadsheetToken_values_image": ApiSpec(
        title='写入图片',
        method="POST",
        path="/open-apis/sheets/v2/spreadsheets/:spreadsheetToken/values_image",
        scopes=('drive:drive', 'sheets:spreadsheet',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/sheets-v3/data-operation/write-images.md",
    ),
    "post_sheets_v2_spreadsheets_by_spreadsheetToken_values_prepend": ApiSpec(
        title='插入数据',
        method="POST",
        path="/open-apis/sheets/v2/spreadsheets/:spreadsheetToken/values_prepend",
        scopes=('drive:drive', 'sheets:spreadsheet',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/sheets-v3/data-operation/prepend-data.md",
    ),
    "get_sheets_v2_spreadsheets_by_spreadsheet_token_condition_formats": ApiSpec(
        title='批量获取条件格式',
        method="GET",
        path="/open-apis/sheets/v2/spreadsheets/:spreadsheet_token/condition_formats",
        scopes=('drive:drive', 'drive:drive:readonly', 'sheets:spreadsheet', 'sheets:spreadsheet:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/sheets-v3/conditionformat/condition-format-get.md",
    ),
    "post_sheets_v2_spreadsheets_by_spreadsheet_token_condition_formats_batch_create": ApiSpec(
        title='批量创建条件格式',
        method="POST",
        path="/open-apis/sheets/v2/spreadsheets/:spreadsheet_token/condition_formats/batch_create",
        scopes=('drive:drive', 'sheets:spreadsheet',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/sheets-v3/conditionformat/condition-format-set.md",
    ),
    "delete_sheets_v2_spreadsheets_by_spreadsheet_token_condition_formats_batch_delete": ApiSpec(
        title='批量删除条件格式',
        method="DELETE",
        path="/open-apis/sheets/v2/spreadsheets/:spreadsheet_token/condition_formats/batch_delete",
        scopes=('drive:drive', 'sheets:spreadsheet',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/sheets-v3/conditionformat/condition-format-delete.md",
    ),
    "post_sheets_v2_spreadsheets_by_spreadsheet_token_condition_formats_batch_update": ApiSpec(
        title='批量更新条件格式',
        method="POST",
        path="/open-apis/sheets/v2/spreadsheets/:spreadsheet_token/condition_formats/batch_update",
        scopes=('drive:drive', 'sheets:spreadsheet',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/sheets-v3/conditionformat/condition-format-update.md",
    ),
    "post_sheets_v2_spreadsheets_by_spreadsheet_token_dimension_range": ApiSpec(
        title='增加行列',
        method="POST",
        path="/open-apis/sheets/v2/spreadsheets/:spreadsheet_token/dimension_range",
        scopes=('drive:drive', 'sheets:spreadsheet',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/sheets-v3/sheet-rowcol/add-rows-or-columns.md",
    ),
    "post_sheets_v2_spreadsheets_by_spreadsheet_token_protected_dimension": ApiSpec(
        title='增加保护范围',
        method="POST",
        path="/open-apis/sheets/v2/spreadsheets/:spreadsheet_token/protected_dimension",
        scopes=('drive:drive', 'sheets:spreadsheet',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/sheets-v3/protect-range/add-locked-cells.md",
    ),
    "post_sheets_v2_spreadsheets_by_spreadsheet_token_sheets_batch_update": ApiSpec(
        title='操作工作表',
        method="POST",
        path="/open-apis/sheets/v2/spreadsheets/:spreadsheet_token/sheets_batch_update",
        scopes=('drive:drive', 'sheets:spreadsheet',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/sheets-v3/spreadsheet-sheet/operate-sheets.md",
    ),
    "post_sheets_v2_spreadsheets_by_spreadsheet_token_sheets_batch_update_2": ApiSpec(
        title='更新工作表属性',
        method="POST",
        path="/open-apis/sheets/v2/spreadsheets/:spreadsheet_token/sheets_batch_update",
        scopes=('drive:drive', 'sheets:spreadsheet',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/sheets-v3/spreadsheet-sheet/update-sheet-properties.md",
    ),
    "post_sheets_v3_spreadsheets": ApiSpec(
        title='创建电子表格',
        method="POST",
        path="/open-apis/sheets/v3/spreadsheets",
        scopes=('drive:drive', 'sheets:spreadsheet', 'sheets:spreadsheet:create',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/sheets-v3/spreadsheet/create.md",
    ),
    "get_sheets_v3_spreadsheets_by_spreadsheet_token": ApiSpec(
        title='获取电子表格信息',
        method="GET",
        path="/open-apis/sheets/v3/spreadsheets/:spreadsheet_token",
        scopes=('drive:drive', 'drive:drive:readonly', 'sheets:spreadsheet', 'sheets:spreadsheet:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/sheets-v3/spreadsheet/get.md",
    ),
    "patch_sheets_v3_spreadsheets_by_spreadsheet_token": ApiSpec(
        title='修改电子表格属性',
        method="PATCH",
        path="/open-apis/sheets/v3/spreadsheets/:spreadsheet_token",
        scopes=('drive:drive', 'sheets:spreadsheet',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/sheets-v3/spreadsheet/patch.md",
    ),
    "get_sheets_v3_spreadsheets_by_spreadsheet_token_sheets_by_sheet_id": ApiSpec(
        title='查询工作表',
        method="GET",
        path="/open-apis/sheets/v3/spreadsheets/:spreadsheet_token/sheets/:sheet_id",
        scopes=('drive:drive', 'drive:drive:readonly', 'sheets:spreadsheet', 'sheets:spreadsheet:read', 'sheets:spreadsheet:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/sheets-v3/spreadsheet-sheet/get.md",
    ),
    "delete_sheets_v3_spreadsheets_by_spreadsheet_token_sheets_by_sheet_id_filter": ApiSpec(
        title='删除筛选',
        method="DELETE",
        path="/open-apis/sheets/v3/spreadsheets/:spreadsheet_token/sheets/:sheet_id/filter",
        scopes=('drive:drive', 'sheets:spreadsheet',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/sheets-v3/spreadsheet-sheet-filter/delete.md",
    ),
    "get_sheets_v3_spreadsheets_by_spreadsheet_token_sheets_by_sheet_id_filter": ApiSpec(
        title='获取筛选',
        method="GET",
        path="/open-apis/sheets/v3/spreadsheets/:spreadsheet_token/sheets/:sheet_id/filter",
        scopes=('drive:drive', 'drive:drive:readonly', 'sheets:spreadsheet', 'sheets:spreadsheet:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/sheets-v3/spreadsheet-sheet-filter/get.md",
    ),
    "post_sheets_v3_spreadsheets_by_spreadsheet_token_sheets_by_sheet_id_filter": ApiSpec(
        title='创建筛选',
        method="POST",
        path="/open-apis/sheets/v3/spreadsheets/:spreadsheet_token/sheets/:sheet_id/filter",
        scopes=('drive:drive', 'sheets:spreadsheet',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/sheets-v3/spreadsheet-sheet-filter/create.md",
    ),
    "put_sheets_v3_spreadsheets_by_spreadsheet_token_sheets_by_sheet_id_filter": ApiSpec(
        title='更新筛选',
        method="PUT",
        path="/open-apis/sheets/v3/spreadsheets/:spreadsheet_token/sheets/:sheet_id/filter",
        scopes=('drive:drive', 'sheets:spreadsheet',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/sheets-v3/spreadsheet-sheet-filter/update.md",
    ),
    "post_sheets_v3_spreadsheets_by_spreadsheet_token_sheets_by_sheet_id_filter_views": ApiSpec(
        title='创建筛选视图',
        method="POST",
        path="/open-apis/sheets/v3/spreadsheets/:spreadsheet_token/sheets/:sheet_id/filter_views",
        scopes=('drive:drive', 'sheets:spreadsheet',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/sheets-v3/spreadsheet-sheet-filter_view/create.md",
    ),
    "delete_sheets_v3_spreadsheets_by_spreadsheet_token_sheets_by_sheet_id_filter_views_by_filter_view_id": ApiSpec(
        title='删除筛选视图',
        method="DELETE",
        path="/open-apis/sheets/v3/spreadsheets/:spreadsheet_token/sheets/:sheet_id/filter_views/:filter_view_id",
        scopes=('drive:drive', 'sheets:spreadsheet',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/sheets-v3/spreadsheet-sheet-filter_view/delete.md",
    ),
    "get_sheets_v3_spreadsheets_by_spreadsheet_token_sheets_by_sheet_id_filter_views_by_filter_view_id": ApiSpec(
        title='获取筛选视图',
        method="GET",
        path="/open-apis/sheets/v3/spreadsheets/:spreadsheet_token/sheets/:sheet_id/filter_views/:filter_view_id",
        scopes=('drive:drive', 'drive:drive:readonly', 'sheets:spreadsheet', 'sheets:spreadsheet:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/sheets-v3/spreadsheet-sheet-filter_view/get.md",
    ),
    "patch_sheets_v3_spreadsheets_by_spreadsheet_token_sheets_by_sheet_id_filter_views_by_filter_view_id": ApiSpec(
        title='更新筛选视图',
        method="PATCH",
        path="/open-apis/sheets/v3/spreadsheets/:spreadsheet_token/sheets/:sheet_id/filter_views/:filter_view_id",
        scopes=('drive:drive', 'sheets:spreadsheet',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/sheets-v3/spreadsheet-sheet-filter_view/patch.md",
    ),
    "post_sheets_v3_spreadsheets_by_spreadsheet_token_sheets_by_sheet_id_filter_views_by_filter_view_id_conditions": ApiSpec(
        title='创建筛选条件',
        method="POST",
        path="/open-apis/sheets/v3/spreadsheets/:spreadsheet_token/sheets/:sheet_id/filter_views/:filter_view_id/conditions",
        scopes=('drive:drive', 'sheets:spreadsheet', 'sheets:spreadsheet:write_only',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/sheets-v3/spreadsheet-sheet-filter_view/spreadsheet-sheet-filter_view-condition/create.md",
    ),
    "delete_sheets_v3_spreadsheets_by_spreadsheet_token_sheets_by_sheet_id_filter_views_by_filter_view_id_conditions_by_condition_id": ApiSpec(
        title='删除筛选条件',
        method="DELETE",
        path="/open-apis/sheets/v3/spreadsheets/:spreadsheet_token/sheets/:sheet_id/filter_views/:filter_view_id/conditions/:condition_id",
        scopes=('drive:drive', 'sheets:spreadsheet', 'sheets:spreadsheet:write_only',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/sheets-v3/spreadsheet-sheet-filter_view/spreadsheet-sheet-filter_view-condition/delete.md",
    ),
    "get_sheets_v3_spreadsheets_by_spreadsheet_token_sheets_by_sheet_id_filter_views_by_filter_view_id_conditions_by_condition_id": ApiSpec(
        title='获取筛选条件',
        method="GET",
        path="/open-apis/sheets/v3/spreadsheets/:spreadsheet_token/sheets/:sheet_id/filter_views/:filter_view_id/conditions/:condition_id",
        scopes=('drive:drive', 'drive:drive:readonly', 'sheets:spreadsheet', 'sheets:spreadsheet:read', 'sheets:spreadsheet:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/sheets-v3/spreadsheet-sheet-filter_view/spreadsheet-sheet-filter_view-condition/get.md",
    ),
    "put_sheets_v3_spreadsheets_by_spreadsheet_token_sheets_by_sheet_id_filter_views_by_filter_view_id_conditions_by_condition_id": ApiSpec(
        title='更新筛选条件',
        method="PUT",
        path="/open-apis/sheets/v3/spreadsheets/:spreadsheet_token/sheets/:sheet_id/filter_views/:filter_view_id/conditions/:condition_id",
        scopes=('drive:drive', 'sheets:spreadsheet', 'sheets:spreadsheet:write_only',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/sheets-v3/spreadsheet-sheet-filter_view/spreadsheet-sheet-filter_view-condition/update.md",
    ),
    "get_sheets_v3_spreadsheets_by_spreadsheet_token_sheets_by_sheet_id_filter_views_by_filter_view_id_conditions_query": ApiSpec(
        title='查询筛选条件',
        method="GET",
        path="/open-apis/sheets/v3/spreadsheets/:spreadsheet_token/sheets/:sheet_id/filter_views/:filter_view_id/conditions/query",
        scopes=('drive:drive', 'drive:drive:readonly', 'sheets:spreadsheet', 'sheets:spreadsheet:read', 'sheets:spreadsheet:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/sheets-v3/spreadsheet-sheet-filter_view/spreadsheet-sheet-filter_view-condition/query.md",
    ),
    "get_sheets_v3_spreadsheets_by_spreadsheet_token_sheets_by_sheet_id_filter_views_query": ApiSpec(
        title='查询筛选视图',
        method="GET",
        path="/open-apis/sheets/v3/spreadsheets/:spreadsheet_token/sheets/:sheet_id/filter_views/query",
        scopes=('drive:drive', 'drive:drive:readonly', 'sheets:spreadsheet', 'sheets:spreadsheet:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/sheets-v3/spreadsheet-sheet-filter_view/query.md",
    ),
    "post_sheets_v3_spreadsheets_by_spreadsheet_token_sheets_by_sheet_id_find": ApiSpec(
        title='查找单元格',
        method="POST",
        path="/open-apis/sheets/v3/spreadsheets/:spreadsheet_token/sheets/:sheet_id/find",
        scopes=('drive:drive', 'drive:drive:readonly', 'sheets:spreadsheet', 'sheets:spreadsheet:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/sheets-v3/data-operation/find.md",
    ),
    "post_sheets_v3_spreadsheets_by_spreadsheet_token_sheets_by_sheet_id_float_images": ApiSpec(
        title='创建浮动图片',
        method="POST",
        path="/open-apis/sheets/v3/spreadsheets/:spreadsheet_token/sheets/:sheet_id/float_images",
        scopes=('drive:drive', 'sheets:spreadsheet', 'sheets:spreadsheet:write_only',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/sheets-v3/spreadsheet-sheet-float_image/create.md",
    ),
    "delete_sheets_v3_spreadsheets_by_spreadsheet_token_sheets_by_sheet_id_float_images_by_float_image_id": ApiSpec(
        title='删除浮动图片',
        method="DELETE",
        path="/open-apis/sheets/v3/spreadsheets/:spreadsheet_token/sheets/:sheet_id/float_images/:float_image_id",
        scopes=('drive:drive', 'sheets:spreadsheet', 'sheets:spreadsheet:write_only',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/sheets-v3/spreadsheet-sheet-float_image/delete.md",
    ),
    "get_sheets_v3_spreadsheets_by_spreadsheet_token_sheets_by_sheet_id_float_images_by_float_image_id": ApiSpec(
        title='获取浮动图片',
        method="GET",
        path="/open-apis/sheets/v3/spreadsheets/:spreadsheet_token/sheets/:sheet_id/float_images/:float_image_id",
        scopes=('drive:drive', 'drive:drive:readonly', 'sheets:spreadsheet', 'sheets:spreadsheet:read', 'sheets:spreadsheet:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/sheets-v3/spreadsheet-sheet-float_image/get.md",
    ),
    "patch_sheets_v3_spreadsheets_by_spreadsheet_token_sheets_by_sheet_id_float_images_by_float_image_id": ApiSpec(
        title='更新浮动图片',
        method="PATCH",
        path="/open-apis/sheets/v3/spreadsheets/:spreadsheet_token/sheets/:sheet_id/float_images/:float_image_id",
        scopes=('drive:drive', 'sheets:spreadsheet', 'sheets:spreadsheet:write_only',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/sheets-v3/spreadsheet-sheet-float_image/patch.md",
    ),
    "get_sheets_v3_spreadsheets_by_spreadsheet_token_sheets_by_sheet_id_float_images_query": ApiSpec(
        title='查询浮动图片',
        method="GET",
        path="/open-apis/sheets/v3/spreadsheets/:spreadsheet_token/sheets/:sheet_id/float_images/query",
        scopes=('drive:drive', 'drive:drive:readonly', 'sheets:spreadsheet', 'sheets:spreadsheet:read', 'sheets:spreadsheet:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/sheets-v3/spreadsheet-sheet-float_image/query.md",
    ),
    "post_sheets_v3_spreadsheets_by_spreadsheet_token_sheets_by_sheet_id_move_dimension": ApiSpec(
        title='移动行列',
        method="POST",
        path="/open-apis/sheets/v3/spreadsheets/:spreadsheet_token/sheets/:sheet_id/move_dimension",
        scopes=('drive:drive', 'sheets:spreadsheet',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/sheets-v3/sheet-rowcol/move_dimension.md",
    ),
    "post_sheets_v3_spreadsheets_by_spreadsheet_token_sheets_by_sheet_id_replace": ApiSpec(
        title='替换单元格',
        method="POST",
        path="/open-apis/sheets/v3/spreadsheets/:spreadsheet_token/sheets/:sheet_id/replace",
        scopes=('drive:drive', 'sheets:spreadsheet',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/sheets-v3/data-operation/replace.md",
    ),
    "get_sheets_v3_spreadsheets_by_spreadsheet_token_sheets_query": ApiSpec(
        title='获取工作表',
        method="GET",
        path="/open-apis/sheets/v3/spreadsheets/:spreadsheet_token/sheets/query",
        scopes=('drive:drive', 'drive:drive:readonly', 'sheets:spreadsheet', 'sheets:spreadsheet:read', 'sheets:spreadsheet:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/sheets-v3/spreadsheet-sheet/query.md",
    ),
    "post_suite_docs_api_search_object": ApiSpec(
        title='搜索云文档',
        method="POST",
        path="/open-apis/suite/docs-api/search/object",
        scopes=('drive:drive', 'drive:drive:readonly', 'search:docs:read',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/drive-v1/search/document-search.md",
    ),
    "post_wiki_v2_nodes_search": ApiSpec(
        title='搜索 Wiki',
        method="POST",
        path="/open-apis/wiki/v2/nodes/search",
        scopes=(),
        doc_url="https://open.feishu.cn/document/server-docs/docs/wiki-v2/search_wiki.md",
    ),
    "get_wiki_v2_spaces": ApiSpec(
        title='获取知识空间列表',
        method="GET",
        path="/open-apis/wiki/v2/spaces",
        scopes=('wiki:space:retrieve', 'wiki:wiki', 'wiki:wiki:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/wiki-v2/space/list.md",
    ),
    "post_wiki_v2_spaces": ApiSpec(
        title='创建知识空间',
        method="POST",
        path="/open-apis/wiki/v2/spaces",
        scopes=('wiki:space:write_only', 'wiki:wiki',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/wiki-v2/space/create.md",
    ),
    "get_wiki_v2_spaces_by_space_id": ApiSpec(
        title='获取知识空间信息',
        method="GET",
        path="/open-apis/wiki/v2/spaces/:space_id",
        scopes=('wiki:space:read', 'wiki:wiki', 'wiki:wiki:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/wiki-v2/space/get.md",
    ),
    "get_wiki_v2_spaces_by_space_id_members": ApiSpec(
        title='获取知识空间成员列表',
        method="GET",
        path="/open-apis/wiki/v2/spaces/:space_id/members",
        scopes=('wiki:member:retrieve', 'wiki:wiki', 'wiki:wiki:readonly',),
        doc_url="https://open.feishu.cn/document/docs/wiki-v2/space-member/list.md",
    ),
    "post_wiki_v2_spaces_by_space_id_members": ApiSpec(
        title='添加知识空间成员',
        method="POST",
        path="/open-apis/wiki/v2/spaces/:space_id/members",
        scopes=('wiki:member:create', 'wiki:wiki',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/wiki-v2/space-member/create.md",
    ),
    "delete_wiki_v2_spaces_by_space_id_members_by_member_id": ApiSpec(
        title='删除知识空间成员',
        method="DELETE",
        path="/open-apis/wiki/v2/spaces/:space_id/members/:member_id",
        scopes=('wiki:member:update', 'wiki:wiki',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/wiki-v2/space-member/delete.md",
    ),
    "get_wiki_v2_spaces_by_space_id_nodes": ApiSpec(
        title='获取知识空间子节点列表',
        method="GET",
        path="/open-apis/wiki/v2/spaces/:space_id/nodes",
        scopes=('wiki:node:retrieve', 'wiki:wiki', 'wiki:wiki:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/wiki-v2/space-node/list.md",
    ),
    "post_wiki_v2_spaces_by_space_id_nodes": ApiSpec(
        title='创建知识空间节点',
        method="POST",
        path="/open-apis/wiki/v2/spaces/:space_id/nodes",
        scopes=('wiki:node:create', 'wiki:wiki',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/wiki-v2/space-node/create.md",
    ),
    "post_wiki_v2_spaces_by_space_id_nodes_by_node_token_copy": ApiSpec(
        title='创建知识空间节点副本',
        method="POST",
        path="/open-apis/wiki/v2/spaces/:space_id/nodes/:node_token/copy",
        scopes=('wiki:node:copy', 'wiki:wiki',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/wiki-v2/space-node/copy.md",
    ),
    "post_wiki_v2_spaces_by_space_id_nodes_by_node_token_move": ApiSpec(
        title='移动知识空间节点',
        method="POST",
        path="/open-apis/wiki/v2/spaces/:space_id/nodes/:node_token/move",
        scopes=('wiki:node:move', 'wiki:wiki', 'wiki:wiki:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/wiki-v2/space-node/move.md",
    ),
    "post_wiki_v2_spaces_by_space_id_nodes_by_node_token_update_title": ApiSpec(
        title='更新知识空间节点标题',
        method="POST",
        path="/open-apis/wiki/v2/spaces/:space_id/nodes/:node_token/update_title",
        scopes=('wiki:node:update', 'wiki:wiki',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/wiki-v2/space-node/update_title.md",
    ),
    "post_wiki_v2_spaces_by_space_id_nodes_move_docs_to_wiki": ApiSpec(
        title='移动云空间文档至知识空间',
        method="POST",
        path="/open-apis/wiki/v2/spaces/:space_id/nodes/move_docs_to_wiki",
        scopes=('wiki:node:move', 'wiki:wiki',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/wiki-v2/task/move_docs_to_wiki.md",
    ),
    "put_wiki_v2_spaces_by_space_id_setting": ApiSpec(
        title='更新知识空间设置',
        method="PUT",
        path="/open-apis/wiki/v2/spaces/:space_id/setting",
        scopes=('wiki:setting:write_only', 'wiki:wiki',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/wiki-v2/space-setting/update.md",
    ),
    "get_wiki_v2_spaces_get_node": ApiSpec(
        title='获取知识空间节点信息',
        method="GET",
        path="/open-apis/wiki/v2/spaces/get_node",
        scopes=('wiki:node:read', 'wiki:wiki', 'wiki:wiki:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/wiki-v2/space-node/get_node.md",
    ),
    "get_wiki_v2_tasks_by_task_id": ApiSpec(
        title='获取任务结果',
        method="GET",
        path="/open-apis/wiki/v2/tasks/:task_id",
        scopes=('wiki:space:read', 'wiki:wiki', 'wiki:wiki:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/docs/wiki-v2/task/get.md",
    ),
}


class DocsEndpoints(EndpointGroup):
    module = "云文档"
    api_index = API_INDEX

    def get_base_v2_apps_by_app_token_roles(self, *, path_params=None, query=None, body=None):
        """列出自定义角色 · GET /open-apis/base/v2/apps/:app_token/roles"""
        return self._call("get_base_v2_apps_by_app_token_roles", path_params=path_params, query=query, body=body)

    def post_base_v2_apps_by_app_token_roles(self, *, path_params=None, query=None, body=None):
        """新增自定义角色 · POST /open-apis/base/v2/apps/:app_token/roles"""
        return self._call("post_base_v2_apps_by_app_token_roles", path_params=path_params, query=query, body=body)

    def put_base_v2_apps_by_app_token_roles_by_role_id(self, *, path_params=None, query=None, body=None):
        """更新自定义角色 · PUT /open-apis/base/v2/apps/:app_token/roles/:role_id"""
        return self._call("put_base_v2_apps_by_app_token_roles_by_role_id", path_params=path_params, query=query, body=body)

    def post_bitable_v1_apps(self, *, path_params=None, query=None, body=None):
        """创建多维表格 · POST /open-apis/bitable/v1/apps"""
        return self._call("post_bitable_v1_apps", path_params=path_params, query=query, body=body)

    def get_bitable_v1_apps_by_app_token(self, *, path_params=None, query=None, body=None):
        """获取多维表格元数据 · GET /open-apis/bitable/v1/apps/:app_token"""
        return self._call("get_bitable_v1_apps_by_app_token", path_params=path_params, query=query, body=body)

    def put_bitable_v1_apps_by_app_token(self, *, path_params=None, query=None, body=None):
        """更新多维表格元数据 · PUT /open-apis/bitable/v1/apps/:app_token"""
        return self._call("put_bitable_v1_apps_by_app_token", path_params=path_params, query=query, body=body)

    def post_bitable_v1_apps_by_app_token_copy(self, *, path_params=None, query=None, body=None):
        """复制多维表格 · POST /open-apis/bitable/v1/apps/:app_token/copy"""
        return self._call("post_bitable_v1_apps_by_app_token_copy", path_params=path_params, query=query, body=body)

    def get_bitable_v1_apps_by_app_token_dashboards(self, *, path_params=None, query=None, body=None):
        """列出仪表盘 · GET /open-apis/bitable/v1/apps/:app_token/dashboards"""
        return self._call("get_bitable_v1_apps_by_app_token_dashboards", path_params=path_params, query=query, body=body)

    def post_bitable_v1_apps_by_app_token_dashboards_by_block_id_copy(self, *, path_params=None, query=None, body=None):
        """复制仪表盘 · POST /open-apis/bitable/v1/apps/:app_token/dashboards/:block_id/copy"""
        return self._call("post_bitable_v1_apps_by_app_token_dashboards_by_block_id_copy", path_params=path_params, query=query, body=body)

    def delete_bitable_v1_apps_by_app_token_roles_by_role_id(self, *, path_params=None, query=None, body=None):
        """删除自定义角色 · DELETE /open-apis/bitable/v1/apps/:app_token/roles/:role_id"""
        return self._call("delete_bitable_v1_apps_by_app_token_roles_by_role_id", path_params=path_params, query=query, body=body)

    def get_bitable_v1_apps_by_app_token_roles_by_role_id_members(self, *, path_params=None, query=None, body=None):
        """列出协作者 · GET /open-apis/bitable/v1/apps/:app_token/roles/:role_id/members"""
        return self._call("get_bitable_v1_apps_by_app_token_roles_by_role_id_members", path_params=path_params, query=query, body=body)

    def post_bitable_v1_apps_by_app_token_roles_by_role_id_members(self, *, path_params=None, query=None, body=None):
        """新增协作者 · POST /open-apis/bitable/v1/apps/:app_token/roles/:role_id/members"""
        return self._call("post_bitable_v1_apps_by_app_token_roles_by_role_id_members", path_params=path_params, query=query, body=body)

    def delete_bitable_v1_apps_by_app_token_roles_by_role_id_members_by_member_id(self, *, path_params=None, query=None, body=None):
        """删除协作者 · DELETE /open-apis/bitable/v1/apps/:app_token/roles/:role_id/members/:member_id"""
        return self._call("delete_bitable_v1_apps_by_app_token_roles_by_role_id_members_by_member_id", path_params=path_params, query=query, body=body)

    def post_bitable_v1_apps_by_app_token_roles_by_role_id_members_batch_create(self, *, path_params=None, query=None, body=None):
        """批量新增协作者 · POST /open-apis/bitable/v1/apps/:app_token/roles/:role_id/members/batch_create"""
        return self._call("post_bitable_v1_apps_by_app_token_roles_by_role_id_members_batch_create", path_params=path_params, query=query, body=body)

    def post_bitable_v1_apps_by_app_token_roles_by_role_id_members_batch_delete(self, *, path_params=None, query=None, body=None):
        """批量删除协作者 · POST /open-apis/bitable/v1/apps/:app_token/roles/:role_id/members/batch_delete"""
        return self._call("post_bitable_v1_apps_by_app_token_roles_by_role_id_members_batch_delete", path_params=path_params, query=query, body=body)

    def get_bitable_v1_apps_by_app_token_tables(self, *, path_params=None, query=None, body=None):
        """列出数据表 · GET /open-apis/bitable/v1/apps/:app_token/tables"""
        return self._call("get_bitable_v1_apps_by_app_token_tables", path_params=path_params, query=query, body=body)

    def post_bitable_v1_apps_by_app_token_tables(self, *, path_params=None, query=None, body=None):
        """新增一个数据表 · POST /open-apis/bitable/v1/apps/:app_token/tables"""
        return self._call("post_bitable_v1_apps_by_app_token_tables", path_params=path_params, query=query, body=body)

    def delete_bitable_v1_apps_by_app_token_tables_by_table_id(self, *, path_params=None, query=None, body=None):
        """删除一个数据表 · DELETE /open-apis/bitable/v1/apps/:app_token/tables/:table_id"""
        return self._call("delete_bitable_v1_apps_by_app_token_tables_by_table_id", path_params=path_params, query=query, body=body)

    def patch_bitable_v1_apps_by_app_token_tables_by_table_id(self, *, path_params=None, query=None, body=None):
        """更新数据表 · PATCH /open-apis/bitable/v1/apps/:app_token/tables/:table_id"""
        return self._call("patch_bitable_v1_apps_by_app_token_tables_by_table_id", path_params=path_params, query=query, body=body)

    def get_bitable_v1_apps_by_app_token_tables_by_table_id_fields(self, *, path_params=None, query=None, body=None):
        """列出字段 · GET /open-apis/bitable/v1/apps/:app_token/tables/:table_id/fields"""
        return self._call("get_bitable_v1_apps_by_app_token_tables_by_table_id_fields", path_params=path_params, query=query, body=body)

    def post_bitable_v1_apps_by_app_token_tables_by_table_id_fields(self, *, path_params=None, query=None, body=None):
        """新增字段 · POST /open-apis/bitable/v1/apps/:app_token/tables/:table_id/fields"""
        return self._call("post_bitable_v1_apps_by_app_token_tables_by_table_id_fields", path_params=path_params, query=query, body=body)

    def delete_bitable_v1_apps_by_app_token_tables_by_table_id_fields_by_field_id(self, *, path_params=None, query=None, body=None):
        """删除字段 · DELETE /open-apis/bitable/v1/apps/:app_token/tables/:table_id/fields/:field_id"""
        return self._call("delete_bitable_v1_apps_by_app_token_tables_by_table_id_fields_by_field_id", path_params=path_params, query=query, body=body)

    def put_bitable_v1_apps_by_app_token_tables_by_table_id_fields_by_field_id(self, *, path_params=None, query=None, body=None):
        """更新字段 · PUT /open-apis/bitable/v1/apps/:app_token/tables/:table_id/fields/:field_id"""
        return self._call("put_bitable_v1_apps_by_app_token_tables_by_table_id_fields_by_field_id", path_params=path_params, query=query, body=body)

    def get_bitable_v1_apps_by_app_token_tables_by_table_id_forms_by_form_id(self, *, path_params=None, query=None, body=None):
        """获取表单元数据 · GET /open-apis/bitable/v1/apps/:app_token/tables/:table_id/forms/:form_id"""
        return self._call("get_bitable_v1_apps_by_app_token_tables_by_table_id_forms_by_form_id", path_params=path_params, query=query, body=body)

    def patch_bitable_v1_apps_by_app_token_tables_by_table_id_forms_by_form_id(self, *, path_params=None, query=None, body=None):
        """更新表单元数据 · PATCH /open-apis/bitable/v1/apps/:app_token/tables/:table_id/forms/:form_id"""
        return self._call("patch_bitable_v1_apps_by_app_token_tables_by_table_id_forms_by_form_id", path_params=path_params, query=query, body=body)

    def get_bitable_v1_apps_by_app_token_tables_by_table_id_forms_by_form_id_fields(self, *, path_params=None, query=None, body=None):
        """列出表单问题 · GET /open-apis/bitable/v1/apps/:app_token/tables/:table_id/forms/:form_id/fields"""
        return self._call("get_bitable_v1_apps_by_app_token_tables_by_table_id_forms_by_form_id_fields", path_params=path_params, query=query, body=body)

    def patch_bitable_v1_apps_by_app_token_tables_by_table_id_forms_by_form_id_fields_by_field_id(self, *, path_params=None, query=None, body=None):
        """更新表单问题 · PATCH /open-apis/bitable/v1/apps/:app_token/tables/:table_id/forms/:form_id/fields/:field_id"""
        return self._call("patch_bitable_v1_apps_by_app_token_tables_by_table_id_forms_by_form_id_fields_by_field_id", path_params=path_params, query=query, body=body)

    def post_bitable_v1_apps_by_app_token_tables_by_table_id_records(self, *, path_params=None, query=None, body=None):
        """新增记录 · POST /open-apis/bitable/v1/apps/:app_token/tables/:table_id/records"""
        return self._call("post_bitable_v1_apps_by_app_token_tables_by_table_id_records", path_params=path_params, query=query, body=body)

    def delete_bitable_v1_apps_by_app_token_tables_by_table_id_records_by_record_id(self, *, path_params=None, query=None, body=None):
        """删除记录 · DELETE /open-apis/bitable/v1/apps/:app_token/tables/:table_id/records/:record_id"""
        return self._call("delete_bitable_v1_apps_by_app_token_tables_by_table_id_records_by_record_id", path_params=path_params, query=query, body=body)

    def put_bitable_v1_apps_by_app_token_tables_by_table_id_records_by_record_id(self, *, path_params=None, query=None, body=None):
        """更新记录 · PUT /open-apis/bitable/v1/apps/:app_token/tables/:table_id/records/:record_id"""
        return self._call("put_bitable_v1_apps_by_app_token_tables_by_table_id_records_by_record_id", path_params=path_params, query=query, body=body)

    def post_bitable_v1_apps_by_app_token_tables_by_table_id_records_batch_create(self, *, path_params=None, query=None, body=None):
        """新增多条记录 · POST /open-apis/bitable/v1/apps/:app_token/tables/:table_id/records/batch_create"""
        return self._call("post_bitable_v1_apps_by_app_token_tables_by_table_id_records_batch_create", path_params=path_params, query=query, body=body)

    def post_bitable_v1_apps_by_app_token_tables_by_table_id_records_batch_delete(self, *, path_params=None, query=None, body=None):
        """删除多条记录 · POST /open-apis/bitable/v1/apps/:app_token/tables/:table_id/records/batch_delete"""
        return self._call("post_bitable_v1_apps_by_app_token_tables_by_table_id_records_batch_delete", path_params=path_params, query=query, body=body)

    def post_bitable_v1_apps_by_app_token_tables_by_table_id_records_batch_get(self, *, path_params=None, query=None, body=None):
        """批量获取记录 · POST /open-apis/bitable/v1/apps/:app_token/tables/:table_id/records/batch_get"""
        return self._call("post_bitable_v1_apps_by_app_token_tables_by_table_id_records_batch_get", path_params=path_params, query=query, body=body)

    def post_bitable_v1_apps_by_app_token_tables_by_table_id_records_batch_update(self, *, path_params=None, query=None, body=None):
        """更新多条记录 · POST /open-apis/bitable/v1/apps/:app_token/tables/:table_id/records/batch_update"""
        return self._call("post_bitable_v1_apps_by_app_token_tables_by_table_id_records_batch_update", path_params=path_params, query=query, body=body)

    def post_bitable_v1_apps_by_app_token_tables_by_table_id_records_search(self, *, path_params=None, query=None, body=None):
        """查询记录 · POST /open-apis/bitable/v1/apps/:app_token/tables/:table_id/records/search"""
        return self._call("post_bitable_v1_apps_by_app_token_tables_by_table_id_records_search", path_params=path_params, query=query, body=body)

    def get_bitable_v1_apps_by_app_token_tables_by_table_id_views(self, *, path_params=None, query=None, body=None):
        """列出视图 · GET /open-apis/bitable/v1/apps/:app_token/tables/:table_id/views"""
        return self._call("get_bitable_v1_apps_by_app_token_tables_by_table_id_views", path_params=path_params, query=query, body=body)

    def post_bitable_v1_apps_by_app_token_tables_by_table_id_views(self, *, path_params=None, query=None, body=None):
        """新增视图 · POST /open-apis/bitable/v1/apps/:app_token/tables/:table_id/views"""
        return self._call("post_bitable_v1_apps_by_app_token_tables_by_table_id_views", path_params=path_params, query=query, body=body)

    def delete_bitable_v1_apps_by_app_token_tables_by_table_id_views_by_view_id(self, *, path_params=None, query=None, body=None):
        """删除视图 · DELETE /open-apis/bitable/v1/apps/:app_token/tables/:table_id/views/:view_id"""
        return self._call("delete_bitable_v1_apps_by_app_token_tables_by_table_id_views_by_view_id", path_params=path_params, query=query, body=body)

    def get_bitable_v1_apps_by_app_token_tables_by_table_id_views_by_view_id(self, *, path_params=None, query=None, body=None):
        """获取视图 · GET /open-apis/bitable/v1/apps/:app_token/tables/:table_id/views/:view_id"""
        return self._call("get_bitable_v1_apps_by_app_token_tables_by_table_id_views_by_view_id", path_params=path_params, query=query, body=body)

    def patch_bitable_v1_apps_by_app_token_tables_by_table_id_views_by_view_id(self, *, path_params=None, query=None, body=None):
        """更新视图 · PATCH /open-apis/bitable/v1/apps/:app_token/tables/:table_id/views/:view_id"""
        return self._call("patch_bitable_v1_apps_by_app_token_tables_by_table_id_views_by_view_id", path_params=path_params, query=query, body=body)

    def post_bitable_v1_apps_by_app_token_tables_batch_create(self, *, path_params=None, query=None, body=None):
        """新增多个数据表 · POST /open-apis/bitable/v1/apps/:app_token/tables/batch_create"""
        return self._call("post_bitable_v1_apps_by_app_token_tables_batch_create", path_params=path_params, query=query, body=body)

    def post_bitable_v1_apps_by_app_token_tables_batch_delete(self, *, path_params=None, query=None, body=None):
        """删除多个数据表 · POST /open-apis/bitable/v1/apps/:app_token/tables/batch_delete"""
        return self._call("post_bitable_v1_apps_by_app_token_tables_batch_delete", path_params=path_params, query=query, body=body)

    def get_bitable_v1_apps_by_app_token_workflows(self, *, path_params=None, query=None, body=None):
        """列出自动化流程 · GET /open-apis/bitable/v1/apps/:app_token/workflows"""
        return self._call("get_bitable_v1_apps_by_app_token_workflows", path_params=path_params, query=query, body=body)

    def put_bitable_v1_apps_by_app_token_workflows_by_workflow_id(self, *, path_params=None, query=None, body=None):
        """更新自动化流程状态 · PUT /open-apis/bitable/v1/apps/:app_token/workflows/:workflow_id"""
        return self._call("put_bitable_v1_apps_by_app_token_workflows_by_workflow_id", path_params=path_params, query=query, body=body)

    def get_board_v1_whiteboards_by_whiteboard_id_download_as_image(self, *, path_params=None, query=None, body=None):
        """获取画板缩略图片 · GET /open-apis/board/v1/whiteboards/:whiteboard_id/download_as_image"""
        return self._call("get_board_v1_whiteboards_by_whiteboard_id_download_as_image", path_params=path_params, query=query, body=body)

    def get_board_v1_whiteboards_by_whiteboard_id_nodes(self, *, path_params=None, query=None, body=None):
        """获取所有节点 · GET /open-apis/board/v1/whiteboards/:whiteboard_id/nodes"""
        return self._call("get_board_v1_whiteboards_by_whiteboard_id_nodes", path_params=path_params, query=query, body=body)

    def get_board_v1_whiteboards_by_whiteboard_id_theme(self, *, path_params=None, query=None, body=None):
        """获取画板主题 · GET /open-apis/board/v1/whiteboards/:whiteboard_id/theme"""
        return self._call("get_board_v1_whiteboards_by_whiteboard_id_theme", path_params=path_params, query=query, body=body)

    def get_docs_v1_content(self, *, path_params=None, query=None, body=None):
        """获取云文档内容 · GET /open-apis/docs/v1/content"""
        return self._call("get_docs_v1_content", path_params=path_params, query=query, body=body)

    def post_docx_v1_documents(self, *, path_params=None, query=None, body=None):
        """创建文档 · POST /open-apis/docx/v1/documents"""
        return self._call("post_docx_v1_documents", path_params=path_params, query=query, body=body)

    def get_docx_v1_documents_by_document_id(self, *, path_params=None, query=None, body=None):
        """获取文档基本信息 · GET /open-apis/docx/v1/documents/:document_id"""
        return self._call("get_docx_v1_documents_by_document_id", path_params=path_params, query=query, body=body)

    def get_docx_v1_documents_by_document_id_blocks(self, *, path_params=None, query=None, body=None):
        """获取文档所有块 · GET /open-apis/docx/v1/documents/:document_id/blocks"""
        return self._call("get_docx_v1_documents_by_document_id_blocks", path_params=path_params, query=query, body=body)

    def get_docx_v1_documents_by_document_id_blocks_by_block_id(self, *, path_params=None, query=None, body=None):
        """获取块的内容 · GET /open-apis/docx/v1/documents/:document_id/blocks/:block_id"""
        return self._call("get_docx_v1_documents_by_document_id_blocks_by_block_id", path_params=path_params, query=query, body=body)

    def patch_docx_v1_documents_by_document_id_blocks_by_block_id(self, *, path_params=None, query=None, body=None):
        """更新块的内容 · PATCH /open-apis/docx/v1/documents/:document_id/blocks/:block_id"""
        return self._call("patch_docx_v1_documents_by_document_id_blocks_by_block_id", path_params=path_params, query=query, body=body)

    def get_docx_v1_documents_by_document_id_blocks_by_block_id_children(self, *, path_params=None, query=None, body=None):
        """获取所有子块 · GET /open-apis/docx/v1/documents/:document_id/blocks/:block_id/children"""
        return self._call("get_docx_v1_documents_by_document_id_blocks_by_block_id_children", path_params=path_params, query=query, body=body)

    def post_docx_v1_documents_by_document_id_blocks_by_block_id_children(self, *, path_params=None, query=None, body=None):
        """创建块 · POST /open-apis/docx/v1/documents/:document_id/blocks/:block_id/children"""
        return self._call("post_docx_v1_documents_by_document_id_blocks_by_block_id_children", path_params=path_params, query=query, body=body)

    def delete_docx_v1_documents_by_document_id_blocks_by_block_id_children_batch_delete(self, *, path_params=None, query=None, body=None):
        """删除块 · DELETE /open-apis/docx/v1/documents/:document_id/blocks/:block_id/children/batch_delete"""
        return self._call("delete_docx_v1_documents_by_document_id_blocks_by_block_id_children_batch_delete", path_params=path_params, query=query, body=body)

    def post_docx_v1_documents_by_document_id_blocks_by_block_id_descendant(self, *, path_params=None, query=None, body=None):
        """创建嵌套块 · POST /open-apis/docx/v1/documents/:document_id/blocks/:block_id/descendant"""
        return self._call("post_docx_v1_documents_by_document_id_blocks_by_block_id_descendant", path_params=path_params, query=query, body=body)

    def patch_docx_v1_documents_by_document_id_blocks_batch_update(self, *, path_params=None, query=None, body=None):
        """批量更新块的内容 · PATCH /open-apis/docx/v1/documents/:document_id/blocks/batch_update"""
        return self._call("patch_docx_v1_documents_by_document_id_blocks_batch_update", path_params=path_params, query=query, body=body)

    def get_docx_v1_documents_by_document_id_raw_content(self, *, path_params=None, query=None, body=None):
        """获取文档纯文本内容 · GET /open-apis/docx/v1/documents/:document_id/raw_content"""
        return self._call("get_docx_v1_documents_by_document_id_raw_content", path_params=path_params, query=query, body=body)

    def post_docx_v1_documents_blocks_convert(self, *, path_params=None, query=None, body=None):
        """Markdown/HTML 内容转换为文档块 · POST /open-apis/docx/v1/documents/blocks/convert"""
        return self._call("post_docx_v1_documents_blocks_convert", path_params=path_params, query=query, body=body)

    def get_drive_explorer_v2_folder_by_folderToken_meta(self, *, path_params=None, query=None, body=None):
        """获取文件夹元数据 · GET /open-apis/drive/explorer/v2/folder/:folderToken/meta"""
        return self._call("get_drive_explorer_v2_folder_by_folderToken_meta", path_params=path_params, query=query, body=body)

    def get_drive_explorer_v2_root_folder_meta(self, *, path_params=None, query=None, body=None):
        """获取我的空间（根文件夹）元数据 · GET /open-apis/drive/explorer/v2/root_folder/meta"""
        return self._call("get_drive_explorer_v2_root_folder_meta", path_params=path_params, query=query, body=body)

    def post_drive_v1_export_tasks(self, *, path_params=None, query=None, body=None):
        """创建导出任务 · POST /open-apis/drive/v1/export_tasks"""
        return self._call("post_drive_v1_export_tasks", path_params=path_params, query=query, body=body)

    def get_drive_v1_export_tasks_by_ticket(self, *, path_params=None, query=None, body=None):
        """查询导出任务结果 · GET /open-apis/drive/v1/export_tasks/:ticket"""
        return self._call("get_drive_v1_export_tasks_by_ticket", path_params=path_params, query=query, body=body)

    def get_drive_v1_export_tasks_file_by_file_token_download(self, *, path_params=None, query=None, body=None):
        """下载导出文件 · GET /open-apis/drive/v1/export_tasks/file/:file_token/download"""
        return self._call("get_drive_v1_export_tasks_file_by_file_token_download", path_params=path_params, query=query, body=body)

    def get_drive_v1_files(self, *, path_params=None, query=None, body=None):
        """获取文件夹中的文件清单 · GET /open-apis/drive/v1/files"""
        return self._call("get_drive_v1_files", path_params=path_params, query=query, body=body)

    def delete_drive_v1_files_by_file_token(self, *, path_params=None, query=None, body=None):
        """删除文件或文件夹 · DELETE /open-apis/drive/v1/files/:file_token"""
        return self._call("delete_drive_v1_files_by_file_token", path_params=path_params, query=query, body=body)

    def get_drive_v1_files_by_file_token_comments(self, *, path_params=None, query=None, body=None):
        """获取云文档所有评论 · GET /open-apis/drive/v1/files/:file_token/comments"""
        return self._call("get_drive_v1_files_by_file_token_comments", path_params=path_params, query=query, body=body)

    def post_drive_v1_files_by_file_token_comments(self, *, path_params=None, query=None, body=None):
        """添加全文评论 · POST /open-apis/drive/v1/files/:file_token/comments"""
        return self._call("post_drive_v1_files_by_file_token_comments", path_params=path_params, query=query, body=body)

    def get_drive_v1_files_by_file_token_comments_by_comment_id(self, *, path_params=None, query=None, body=None):
        """获取全文评论 · GET /open-apis/drive/v1/files/:file_token/comments/:comment_id"""
        return self._call("get_drive_v1_files_by_file_token_comments_by_comment_id", path_params=path_params, query=query, body=body)

    def patch_drive_v1_files_by_file_token_comments_by_comment_id(self, *, path_params=None, query=None, body=None):
        """解决/恢复评论 · PATCH /open-apis/drive/v1/files/:file_token/comments/:comment_id"""
        return self._call("patch_drive_v1_files_by_file_token_comments_by_comment_id", path_params=path_params, query=query, body=body)

    def get_drive_v1_files_by_file_token_comments_by_comment_id_replies(self, *, path_params=None, query=None, body=None):
        """获取回复信息 · GET /open-apis/drive/v1/files/:file_token/comments/:comment_id/replies"""
        return self._call("get_drive_v1_files_by_file_token_comments_by_comment_id_replies", path_params=path_params, query=query, body=body)

    def delete_drive_v1_files_by_file_token_comments_by_comment_id_replies_by_reply_id(self, *, path_params=None, query=None, body=None):
        """删除回复 · DELETE /open-apis/drive/v1/files/:file_token/comments/:comment_id/replies/:reply_id"""
        return self._call("delete_drive_v1_files_by_file_token_comments_by_comment_id_replies_by_reply_id", path_params=path_params, query=query, body=body)

    def put_drive_v1_files_by_file_token_comments_by_comment_id_replies_by_reply_id(self, *, path_params=None, query=None, body=None):
        """更新回复的内容 · PUT /open-apis/drive/v1/files/:file_token/comments/:comment_id/replies/:reply_id"""
        return self._call("put_drive_v1_files_by_file_token_comments_by_comment_id_replies_by_reply_id", path_params=path_params, query=query, body=body)

    def post_drive_v1_files_by_file_token_comments_batch_query(self, *, path_params=None, query=None, body=None):
        """批量获取评论 · POST /open-apis/drive/v1/files/:file_token/comments/batch_query"""
        return self._call("post_drive_v1_files_by_file_token_comments_batch_query", path_params=path_params, query=query, body=body)

    def post_drive_v1_files_by_file_token_copy(self, *, path_params=None, query=None, body=None):
        """复制文件 · POST /open-apis/drive/v1/files/:file_token/copy"""
        return self._call("post_drive_v1_files_by_file_token_copy", path_params=path_params, query=query, body=body)

    def delete_drive_v1_files_by_file_token_delete_subscribe(self, *, path_params=None, query=None, body=None):
        """取消云文档事件订阅 · DELETE /open-apis/drive/v1/files/:file_token/delete_subscribe"""
        return self._call("delete_drive_v1_files_by_file_token_delete_subscribe", path_params=path_params, query=query, body=body)

    def get_drive_v1_files_by_file_token_download(self, *, path_params=None, query=None, body=None):
        """下载文件 · GET /open-apis/drive/v1/files/:file_token/download"""
        return self._call("get_drive_v1_files_by_file_token_download", path_params=path_params, query=query, body=body)

    def get_drive_v1_files_by_file_token_get_subscribe(self, *, path_params=None, query=None, body=None):
        """查询云文档事件订阅状态 · GET /open-apis/drive/v1/files/:file_token/get_subscribe"""
        return self._call("get_drive_v1_files_by_file_token_get_subscribe", path_params=path_params, query=query, body=body)

    def post_drive_v1_files_by_file_token_move(self, *, path_params=None, query=None, body=None):
        """移动文件或文件夹 · POST /open-apis/drive/v1/files/:file_token/move"""
        return self._call("post_drive_v1_files_by_file_token_move", path_params=path_params, query=query, body=body)

    def get_drive_v1_files_by_file_token_statistics(self, *, path_params=None, query=None, body=None):
        """获取文件统计信息 · GET /open-apis/drive/v1/files/:file_token/statistics"""
        return self._call("get_drive_v1_files_by_file_token_statistics", path_params=path_params, query=query, body=body)

    def post_drive_v1_files_by_file_token_subscribe(self, *, path_params=None, query=None, body=None):
        """订阅云文档事件 · POST /open-apis/drive/v1/files/:file_token/subscribe"""
        return self._call("post_drive_v1_files_by_file_token_subscribe", path_params=path_params, query=query, body=body)

    def post_drive_v1_files_by_file_token_subscriptions(self, *, path_params=None, query=None, body=None):
        """创建订阅 · POST /open-apis/drive/v1/files/:file_token/subscriptions"""
        return self._call("post_drive_v1_files_by_file_token_subscriptions", path_params=path_params, query=query, body=body)

    def get_drive_v1_files_by_file_token_subscriptions_by_subscription_id(self, *, path_params=None, query=None, body=None):
        """获取订阅状态 · GET /open-apis/drive/v1/files/:file_token/subscriptions/:subscription_id"""
        return self._call("get_drive_v1_files_by_file_token_subscriptions_by_subscription_id", path_params=path_params, query=query, body=body)

    def patch_drive_v1_files_by_file_token_subscriptions_by_subscription_id(self, *, path_params=None, query=None, body=None):
        """更新订阅状态 · PATCH /open-apis/drive/v1/files/:file_token/subscriptions/:subscription_id"""
        return self._call("patch_drive_v1_files_by_file_token_subscriptions_by_subscription_id", path_params=path_params, query=query, body=body)

    def get_drive_v1_files_by_file_token_versions(self, *, path_params=None, query=None, body=None):
        """获取文档版本列表 · GET /open-apis/drive/v1/files/:file_token/versions"""
        return self._call("get_drive_v1_files_by_file_token_versions", path_params=path_params, query=query, body=body)

    def post_drive_v1_files_by_file_token_versions(self, *, path_params=None, query=None, body=None):
        """创建文档版本 · POST /open-apis/drive/v1/files/:file_token/versions"""
        return self._call("post_drive_v1_files_by_file_token_versions", path_params=path_params, query=query, body=body)

    def delete_drive_v1_files_by_file_token_versions_by_version_id(self, *, path_params=None, query=None, body=None):
        """删除文档版本 · DELETE /open-apis/drive/v1/files/:file_token/versions/:version_id"""
        return self._call("delete_drive_v1_files_by_file_token_versions_by_version_id", path_params=path_params, query=query, body=body)

    def get_drive_v1_files_by_file_token_versions_by_version_id(self, *, path_params=None, query=None, body=None):
        """获取文档版本信息 · GET /open-apis/drive/v1/files/:file_token/versions/:version_id"""
        return self._call("get_drive_v1_files_by_file_token_versions_by_version_id", path_params=path_params, query=query, body=body)

    def get_drive_v1_files_by_file_token_view_records(self, *, path_params=None, query=None, body=None):
        """获取文件访问记录 · GET /open-apis/drive/v1/files/:file_token/view_records"""
        return self._call("get_drive_v1_files_by_file_token_view_records", path_params=path_params, query=query, body=body)

    def post_drive_v1_files_create_folder(self, *, path_params=None, query=None, body=None):
        """新建文件夹 · POST /open-apis/drive/v1/files/create_folder"""
        return self._call("post_drive_v1_files_create_folder", path_params=path_params, query=query, body=body)

    def post_drive_v1_files_create_shortcut(self, *, path_params=None, query=None, body=None):
        """创建文件快捷方式 · POST /open-apis/drive/v1/files/create_shortcut"""
        return self._call("post_drive_v1_files_create_shortcut", path_params=path_params, query=query, body=body)

    def get_drive_v1_files_task_check(self, *, path_params=None, query=None, body=None):
        """查询异步任务状态 · GET /open-apis/drive/v1/files/task_check"""
        return self._call("get_drive_v1_files_task_check", path_params=path_params, query=query, body=body)

    def post_drive_v1_files_upload_all(self, *, path_params=None, query=None, body=None):
        """上传文件 · POST /open-apis/drive/v1/files/upload_all"""
        return self._call("post_drive_v1_files_upload_all", path_params=path_params, query=query, body=body)

    def post_drive_v1_files_upload_finish(self, *, path_params=None, query=None, body=None):
        """分片上传文件 · POST /open-apis/drive/v1/files/upload_finish"""
        return self._call("post_drive_v1_files_upload_finish", path_params=path_params, query=query, body=body)

    def post_drive_v1_files_upload_part(self, *, path_params=None, query=None, body=None):
        """分片上传文件 · POST /open-apis/drive/v1/files/upload_part"""
        return self._call("post_drive_v1_files_upload_part", path_params=path_params, query=query, body=body)

    def post_drive_v1_files_upload_prepare(self, *, path_params=None, query=None, body=None):
        """分片上传文件 · POST /open-apis/drive/v1/files/upload_prepare"""
        return self._call("post_drive_v1_files_upload_prepare", path_params=path_params, query=query, body=body)

    def post_drive_v1_import_tasks(self, *, path_params=None, query=None, body=None):
        """创建导入任务 · POST /open-apis/drive/v1/import_tasks"""
        return self._call("post_drive_v1_import_tasks", path_params=path_params, query=query, body=body)

    def get_drive_v1_import_tasks_by_ticket(self, *, path_params=None, query=None, body=None):
        """查询导入任务结果 · GET /open-apis/drive/v1/import_tasks/:ticket"""
        return self._call("get_drive_v1_import_tasks_by_ticket", path_params=path_params, query=query, body=body)

    def get_drive_v1_medias_by_file_token_download(self, *, path_params=None, query=None, body=None):
        """下载素材 · GET /open-apis/drive/v1/medias/:file_token/download"""
        return self._call("get_drive_v1_medias_by_file_token_download", path_params=path_params, query=query, body=body)

    def get_drive_v1_medias_batch_get_tmp_download_url(self, *, path_params=None, query=None, body=None):
        """获取素材临时下载链接 · GET /open-apis/drive/v1/medias/batch_get_tmp_download_url"""
        return self._call("get_drive_v1_medias_batch_get_tmp_download_url", path_params=path_params, query=query, body=body)

    def post_drive_v1_medias_upload_all(self, *, path_params=None, query=None, body=None):
        """上传素材 · POST /open-apis/drive/v1/medias/upload_all"""
        return self._call("post_drive_v1_medias_upload_all", path_params=path_params, query=query, body=body)

    def post_drive_v1_medias_upload_finish(self, *, path_params=None, query=None, body=None):
        """分片上传素材 · POST /open-apis/drive/v1/medias/upload_finish"""
        return self._call("post_drive_v1_medias_upload_finish", path_params=path_params, query=query, body=body)

    def post_drive_v1_medias_upload_part(self, *, path_params=None, query=None, body=None):
        """分片上传素材 · POST /open-apis/drive/v1/medias/upload_part"""
        return self._call("post_drive_v1_medias_upload_part", path_params=path_params, query=query, body=body)

    def post_drive_v1_medias_upload_prepare(self, *, path_params=None, query=None, body=None):
        """分片上传素材 · POST /open-apis/drive/v1/medias/upload_prepare"""
        return self._call("post_drive_v1_medias_upload_prepare", path_params=path_params, query=query, body=body)

    def post_drive_v1_metas_batch_query(self, *, path_params=None, query=None, body=None):
        """获取文件元数据 · POST /open-apis/drive/v1/metas/batch_query"""
        return self._call("post_drive_v1_metas_batch_query", path_params=path_params, query=query, body=body)

    def get_drive_v1_permissions_by_token_members(self, *, path_params=None, query=None, body=None):
        """获取云文档协作者 · GET /open-apis/drive/v1/permissions/:token/members"""
        return self._call("get_drive_v1_permissions_by_token_members", path_params=path_params, query=query, body=body)

    def post_drive_v1_permissions_by_token_members(self, *, path_params=None, query=None, body=None):
        """增加协作者权限 · POST /open-apis/drive/v1/permissions/:token/members"""
        return self._call("post_drive_v1_permissions_by_token_members", path_params=path_params, query=query, body=body)

    def delete_drive_v1_permissions_by_token_members_by_member_id(self, *, path_params=None, query=None, body=None):
        """移除云文档协作者权限 · DELETE /open-apis/drive/v1/permissions/:token/members/:member_id"""
        return self._call("delete_drive_v1_permissions_by_token_members_by_member_id", path_params=path_params, query=query, body=body)

    def put_drive_v1_permissions_by_token_members_by_member_id(self, *, path_params=None, query=None, body=None):
        """更新协作者权限 · PUT /open-apis/drive/v1/permissions/:token/members/:member_id"""
        return self._call("put_drive_v1_permissions_by_token_members_by_member_id", path_params=path_params, query=query, body=body)

    def get_drive_v1_permissions_by_token_members_auth(self, *, path_params=None, query=None, body=None):
        """判断用户云文档权限 · GET /open-apis/drive/v1/permissions/:token/members/auth"""
        return self._call("get_drive_v1_permissions_by_token_members_auth", path_params=path_params, query=query, body=body)

    def post_drive_v1_permissions_by_token_members_batch_create(self, *, path_params=None, query=None, body=None):
        """批量增加协作者权限 · POST /open-apis/drive/v1/permissions/:token/members/batch_create"""
        return self._call("post_drive_v1_permissions_by_token_members_batch_create", path_params=path_params, query=query, body=body)

    def post_drive_v1_permissions_by_token_members_transfer_owner(self, *, path_params=None, query=None, body=None):
        """转移云文档所有者 · POST /open-apis/drive/v1/permissions/:token/members/transfer_owner"""
        return self._call("post_drive_v1_permissions_by_token_members_transfer_owner", path_params=path_params, query=query, body=body)

    def delete_drive_v1_permissions_by_token_public_password(self, *, path_params=None, query=None, body=None):
        """停用云文档密码 · DELETE /open-apis/drive/v1/permissions/:token/public/password"""
        return self._call("delete_drive_v1_permissions_by_token_public_password", path_params=path_params, query=query, body=body)

    def post_drive_v1_permissions_by_token_public_password(self, *, path_params=None, query=None, body=None):
        """启用云文档密码 · POST /open-apis/drive/v1/permissions/:token/public/password"""
        return self._call("post_drive_v1_permissions_by_token_public_password", path_params=path_params, query=query, body=body)

    def put_drive_v1_permissions_by_token_public_password(self, *, path_params=None, query=None, body=None):
        """刷新云文档密码 · PUT /open-apis/drive/v1/permissions/:token/public/password"""
        return self._call("put_drive_v1_permissions_by_token_public_password", path_params=path_params, query=query, body=body)

    def get_drive_v2_files_by_file_token_likes(self, *, path_params=None, query=None, body=None):
        """获取云文档的点赞者列表 · GET /open-apis/drive/v2/files/:file_token/likes"""
        return self._call("get_drive_v2_files_by_file_token_likes", path_params=path_params, query=query, body=body)

    def get_drive_v2_permissions_by_token_public(self, *, path_params=None, query=None, body=None):
        """获取云文档权限设置 · GET /open-apis/drive/v2/permissions/:token/public"""
        return self._call("get_drive_v2_permissions_by_token_public", path_params=path_params, query=query, body=body)

    def patch_drive_v2_permissions_by_token_public(self, *, path_params=None, query=None, body=None):
        """更新云文档权限设置 · PATCH /open-apis/drive/v2/permissions/:token/public"""
        return self._call("patch_drive_v2_permissions_by_token_public", path_params=path_params, query=query, body=body)

    def delete_sheets_v2_spreadsheets_by_spreadsheetToken_dataValidation(self, *, path_params=None, query=None, body=None):
        """删除下拉列表设置 · DELETE /open-apis/sheets/v2/spreadsheets/:spreadsheetToken/dataValidation"""
        return self._call("delete_sheets_v2_spreadsheets_by_spreadsheetToken_dataValidation", path_params=path_params, query=query, body=body)

    def get_sheets_v2_spreadsheets_by_spreadsheetToken_dataValidation(self, *, path_params=None, query=None, body=None):
        """查询下拉列表设置 · GET /open-apis/sheets/v2/spreadsheets/:spreadsheetToken/dataValidation"""
        return self._call("get_sheets_v2_spreadsheets_by_spreadsheetToken_dataValidation", path_params=path_params, query=query, body=body)

    def post_sheets_v2_spreadsheets_by_spreadsheetToken_dataValidation(self, *, path_params=None, query=None, body=None):
        """设置下拉列表 · POST /open-apis/sheets/v2/spreadsheets/:spreadsheetToken/dataValidation"""
        return self._call("post_sheets_v2_spreadsheets_by_spreadsheetToken_dataValidation", path_params=path_params, query=query, body=body)

    def put_sheets_v2_spreadsheets_by_spreadsheetToken_dataValidation_by_sheetId(self, *, path_params=None, query=None, body=None):
        """更新下拉列表设置 · PUT /open-apis/sheets/v2/spreadsheets/:spreadsheetToken/dataValidation/:sheetId"""
        return self._call("put_sheets_v2_spreadsheets_by_spreadsheetToken_dataValidation_by_sheetId", path_params=path_params, query=query, body=body)

    def delete_sheets_v2_spreadsheets_by_spreadsheetToken_dimension_range(self, *, path_params=None, query=None, body=None):
        """删除行列 · DELETE /open-apis/sheets/v2/spreadsheets/:spreadsheetToken/dimension_range"""
        return self._call("delete_sheets_v2_spreadsheets_by_spreadsheetToken_dimension_range", path_params=path_params, query=query, body=body)

    def put_sheets_v2_spreadsheets_by_spreadsheetToken_dimension_range(self, *, path_params=None, query=None, body=None):
        """更新行列 · PUT /open-apis/sheets/v2/spreadsheets/:spreadsheetToken/dimension_range"""
        return self._call("put_sheets_v2_spreadsheets_by_spreadsheetToken_dimension_range", path_params=path_params, query=query, body=body)

    def post_sheets_v2_spreadsheets_by_spreadsheetToken_insert_dimension_range(self, *, path_params=None, query=None, body=None):
        """插入行列 · POST /open-apis/sheets/v2/spreadsheets/:spreadsheetToken/insert_dimension_range"""
        return self._call("post_sheets_v2_spreadsheets_by_spreadsheetToken_insert_dimension_range", path_params=path_params, query=query, body=body)

    def post_sheets_v2_spreadsheets_by_spreadsheetToken_merge_cells(self, *, path_params=None, query=None, body=None):
        """合并单元格 · POST /open-apis/sheets/v2/spreadsheets/:spreadsheetToken/merge_cells"""
        return self._call("post_sheets_v2_spreadsheets_by_spreadsheetToken_merge_cells", path_params=path_params, query=query, body=body)

    def delete_sheets_v2_spreadsheets_by_spreadsheetToken_protected_range_batch_del(self, *, path_params=None, query=None, body=None):
        """删除保护范围 · DELETE /open-apis/sheets/v2/spreadsheets/:spreadsheetToken/protected_range_batch_del"""
        return self._call("delete_sheets_v2_spreadsheets_by_spreadsheetToken_protected_range_batch_del", path_params=path_params, query=query, body=body)

    def get_sheets_v2_spreadsheets_by_spreadsheetToken_protected_range_batch_get(self, *, path_params=None, query=None, body=None):
        """获取保护范围 · GET /open-apis/sheets/v2/spreadsheets/:spreadsheetToken/protected_range_batch_get"""
        return self._call("get_sheets_v2_spreadsheets_by_spreadsheetToken_protected_range_batch_get", path_params=path_params, query=query, body=body)

    def post_sheets_v2_spreadsheets_by_spreadsheetToken_protected_range_batch_update(self, *, path_params=None, query=None, body=None):
        """修改保护范围 · POST /open-apis/sheets/v2/spreadsheets/:spreadsheetToken/protected_range_batch_update"""
        return self._call("post_sheets_v2_spreadsheets_by_spreadsheetToken_protected_range_batch_update", path_params=path_params, query=query, body=body)

    def put_sheets_v2_spreadsheets_by_spreadsheetToken_style(self, *, path_params=None, query=None, body=None):
        """设置单元格样式 · PUT /open-apis/sheets/v2/spreadsheets/:spreadsheetToken/style"""
        return self._call("put_sheets_v2_spreadsheets_by_spreadsheetToken_style", path_params=path_params, query=query, body=body)

    def put_sheets_v2_spreadsheets_by_spreadsheetToken_styles_batch_update(self, *, path_params=None, query=None, body=None):
        """批量设置单元格样式 · PUT /open-apis/sheets/v2/spreadsheets/:spreadsheetToken/styles_batch_update"""
        return self._call("put_sheets_v2_spreadsheets_by_spreadsheetToken_styles_batch_update", path_params=path_params, query=query, body=body)

    def post_sheets_v2_spreadsheets_by_spreadsheetToken_unmerge_cells(self, *, path_params=None, query=None, body=None):
        """拆分单元格 · POST /open-apis/sheets/v2/spreadsheets/:spreadsheetToken/unmerge_cells"""
        return self._call("post_sheets_v2_spreadsheets_by_spreadsheetToken_unmerge_cells", path_params=path_params, query=query, body=body)

    def put_sheets_v2_spreadsheets_by_spreadsheetToken_values(self, *, path_params=None, query=None, body=None):
        """向单个范围写入数据 · PUT /open-apis/sheets/v2/spreadsheets/:spreadsheetToken/values"""
        return self._call("put_sheets_v2_spreadsheets_by_spreadsheetToken_values", path_params=path_params, query=query, body=body)

    def get_sheets_v2_spreadsheets_by_spreadsheetToken_values_by_range(self, *, path_params=None, query=None, body=None):
        """读取单个范围 · GET /open-apis/sheets/v2/spreadsheets/:spreadsheetToken/values/:range"""
        return self._call("get_sheets_v2_spreadsheets_by_spreadsheetToken_values_by_range", path_params=path_params, query=query, body=body)

    def post_sheets_v2_spreadsheets_by_spreadsheetToken_values_append(self, *, path_params=None, query=None, body=None):
        """追加数据 · POST /open-apis/sheets/v2/spreadsheets/:spreadsheetToken/values_append"""
        return self._call("post_sheets_v2_spreadsheets_by_spreadsheetToken_values_append", path_params=path_params, query=query, body=body)

    def get_sheets_v2_spreadsheets_by_spreadsheetToken_values_batch_get(self, *, path_params=None, query=None, body=None):
        """读取多个范围 · GET /open-apis/sheets/v2/spreadsheets/:spreadsheetToken/values_batch_get"""
        return self._call("get_sheets_v2_spreadsheets_by_spreadsheetToken_values_batch_get", path_params=path_params, query=query, body=body)

    def post_sheets_v2_spreadsheets_by_spreadsheetToken_values_batch_update(self, *, path_params=None, query=None, body=None):
        """向多个范围写入数据 · POST /open-apis/sheets/v2/spreadsheets/:spreadsheetToken/values_batch_update"""
        return self._call("post_sheets_v2_spreadsheets_by_spreadsheetToken_values_batch_update", path_params=path_params, query=query, body=body)

    def post_sheets_v2_spreadsheets_by_spreadsheetToken_values_image(self, *, path_params=None, query=None, body=None):
        """写入图片 · POST /open-apis/sheets/v2/spreadsheets/:spreadsheetToken/values_image"""
        return self._call("post_sheets_v2_spreadsheets_by_spreadsheetToken_values_image", path_params=path_params, query=query, body=body)

    def post_sheets_v2_spreadsheets_by_spreadsheetToken_values_prepend(self, *, path_params=None, query=None, body=None):
        """插入数据 · POST /open-apis/sheets/v2/spreadsheets/:spreadsheetToken/values_prepend"""
        return self._call("post_sheets_v2_spreadsheets_by_spreadsheetToken_values_prepend", path_params=path_params, query=query, body=body)

    def get_sheets_v2_spreadsheets_by_spreadsheet_token_condition_formats(self, *, path_params=None, query=None, body=None):
        """批量获取条件格式 · GET /open-apis/sheets/v2/spreadsheets/:spreadsheet_token/condition_formats"""
        return self._call("get_sheets_v2_spreadsheets_by_spreadsheet_token_condition_formats", path_params=path_params, query=query, body=body)

    def post_sheets_v2_spreadsheets_by_spreadsheet_token_condition_formats_batch_create(self, *, path_params=None, query=None, body=None):
        """批量创建条件格式 · POST /open-apis/sheets/v2/spreadsheets/:spreadsheet_token/condition_formats/batch_create"""
        return self._call("post_sheets_v2_spreadsheets_by_spreadsheet_token_condition_formats_batch_create", path_params=path_params, query=query, body=body)

    def delete_sheets_v2_spreadsheets_by_spreadsheet_token_condition_formats_batch_delete(self, *, path_params=None, query=None, body=None):
        """批量删除条件格式 · DELETE /open-apis/sheets/v2/spreadsheets/:spreadsheet_token/condition_formats/batch_delete"""
        return self._call("delete_sheets_v2_spreadsheets_by_spreadsheet_token_condition_formats_batch_delete", path_params=path_params, query=query, body=body)

    def post_sheets_v2_spreadsheets_by_spreadsheet_token_condition_formats_batch_update(self, *, path_params=None, query=None, body=None):
        """批量更新条件格式 · POST /open-apis/sheets/v2/spreadsheets/:spreadsheet_token/condition_formats/batch_update"""
        return self._call("post_sheets_v2_spreadsheets_by_spreadsheet_token_condition_formats_batch_update", path_params=path_params, query=query, body=body)

    def post_sheets_v2_spreadsheets_by_spreadsheet_token_dimension_range(self, *, path_params=None, query=None, body=None):
        """增加行列 · POST /open-apis/sheets/v2/spreadsheets/:spreadsheet_token/dimension_range"""
        return self._call("post_sheets_v2_spreadsheets_by_spreadsheet_token_dimension_range", path_params=path_params, query=query, body=body)

    def post_sheets_v2_spreadsheets_by_spreadsheet_token_protected_dimension(self, *, path_params=None, query=None, body=None):
        """增加保护范围 · POST /open-apis/sheets/v2/spreadsheets/:spreadsheet_token/protected_dimension"""
        return self._call("post_sheets_v2_spreadsheets_by_spreadsheet_token_protected_dimension", path_params=path_params, query=query, body=body)

    def post_sheets_v2_spreadsheets_by_spreadsheet_token_sheets_batch_update(self, *, path_params=None, query=None, body=None):
        """操作工作表 · POST /open-apis/sheets/v2/spreadsheets/:spreadsheet_token/sheets_batch_update"""
        return self._call("post_sheets_v2_spreadsheets_by_spreadsheet_token_sheets_batch_update", path_params=path_params, query=query, body=body)

    def post_sheets_v2_spreadsheets_by_spreadsheet_token_sheets_batch_update_2(self, *, path_params=None, query=None, body=None):
        """更新工作表属性 · POST /open-apis/sheets/v2/spreadsheets/:spreadsheet_token/sheets_batch_update"""
        return self._call("post_sheets_v2_spreadsheets_by_spreadsheet_token_sheets_batch_update_2", path_params=path_params, query=query, body=body)

    def post_sheets_v3_spreadsheets(self, *, path_params=None, query=None, body=None):
        """创建电子表格 · POST /open-apis/sheets/v3/spreadsheets"""
        return self._call("post_sheets_v3_spreadsheets", path_params=path_params, query=query, body=body)

    def get_sheets_v3_spreadsheets_by_spreadsheet_token(self, *, path_params=None, query=None, body=None):
        """获取电子表格信息 · GET /open-apis/sheets/v3/spreadsheets/:spreadsheet_token"""
        return self._call("get_sheets_v3_spreadsheets_by_spreadsheet_token", path_params=path_params, query=query, body=body)

    def patch_sheets_v3_spreadsheets_by_spreadsheet_token(self, *, path_params=None, query=None, body=None):
        """修改电子表格属性 · PATCH /open-apis/sheets/v3/spreadsheets/:spreadsheet_token"""
        return self._call("patch_sheets_v3_spreadsheets_by_spreadsheet_token", path_params=path_params, query=query, body=body)

    def get_sheets_v3_spreadsheets_by_spreadsheet_token_sheets_by_sheet_id(self, *, path_params=None, query=None, body=None):
        """查询工作表 · GET /open-apis/sheets/v3/spreadsheets/:spreadsheet_token/sheets/:sheet_id"""
        return self._call("get_sheets_v3_spreadsheets_by_spreadsheet_token_sheets_by_sheet_id", path_params=path_params, query=query, body=body)

    def delete_sheets_v3_spreadsheets_by_spreadsheet_token_sheets_by_sheet_id_filter(self, *, path_params=None, query=None, body=None):
        """删除筛选 · DELETE /open-apis/sheets/v3/spreadsheets/:spreadsheet_token/sheets/:sheet_id/filter"""
        return self._call("delete_sheets_v3_spreadsheets_by_spreadsheet_token_sheets_by_sheet_id_filter", path_params=path_params, query=query, body=body)

    def get_sheets_v3_spreadsheets_by_spreadsheet_token_sheets_by_sheet_id_filter(self, *, path_params=None, query=None, body=None):
        """获取筛选 · GET /open-apis/sheets/v3/spreadsheets/:spreadsheet_token/sheets/:sheet_id/filter"""
        return self._call("get_sheets_v3_spreadsheets_by_spreadsheet_token_sheets_by_sheet_id_filter", path_params=path_params, query=query, body=body)

    def post_sheets_v3_spreadsheets_by_spreadsheet_token_sheets_by_sheet_id_filter(self, *, path_params=None, query=None, body=None):
        """创建筛选 · POST /open-apis/sheets/v3/spreadsheets/:spreadsheet_token/sheets/:sheet_id/filter"""
        return self._call("post_sheets_v3_spreadsheets_by_spreadsheet_token_sheets_by_sheet_id_filter", path_params=path_params, query=query, body=body)

    def put_sheets_v3_spreadsheets_by_spreadsheet_token_sheets_by_sheet_id_filter(self, *, path_params=None, query=None, body=None):
        """更新筛选 · PUT /open-apis/sheets/v3/spreadsheets/:spreadsheet_token/sheets/:sheet_id/filter"""
        return self._call("put_sheets_v3_spreadsheets_by_spreadsheet_token_sheets_by_sheet_id_filter", path_params=path_params, query=query, body=body)

    def post_sheets_v3_spreadsheets_by_spreadsheet_token_sheets_by_sheet_id_filter_views(self, *, path_params=None, query=None, body=None):
        """创建筛选视图 · POST /open-apis/sheets/v3/spreadsheets/:spreadsheet_token/sheets/:sheet_id/filter_views"""
        return self._call("post_sheets_v3_spreadsheets_by_spreadsheet_token_sheets_by_sheet_id_filter_views", path_params=path_params, query=query, body=body)

    def delete_sheets_v3_spreadsheets_by_spreadsheet_token_sheets_by_sheet_id_filter_views_by_filter_view_id(self, *, path_params=None, query=None, body=None):
        """删除筛选视图 · DELETE /open-apis/sheets/v3/spreadsheets/:spreadsheet_token/sheets/:sheet_id/filter_views/:filter_view_id"""
        return self._call("delete_sheets_v3_spreadsheets_by_spreadsheet_token_sheets_by_sheet_id_filter_views_by_filter_view_id", path_params=path_params, query=query, body=body)

    def get_sheets_v3_spreadsheets_by_spreadsheet_token_sheets_by_sheet_id_filter_views_by_filter_view_id(self, *, path_params=None, query=None, body=None):
        """获取筛选视图 · GET /open-apis/sheets/v3/spreadsheets/:spreadsheet_token/sheets/:sheet_id/filter_views/:filter_view_id"""
        return self._call("get_sheets_v3_spreadsheets_by_spreadsheet_token_sheets_by_sheet_id_filter_views_by_filter_view_id", path_params=path_params, query=query, body=body)

    def patch_sheets_v3_spreadsheets_by_spreadsheet_token_sheets_by_sheet_id_filter_views_by_filter_view_id(self, *, path_params=None, query=None, body=None):
        """更新筛选视图 · PATCH /open-apis/sheets/v3/spreadsheets/:spreadsheet_token/sheets/:sheet_id/filter_views/:filter_view_id"""
        return self._call("patch_sheets_v3_spreadsheets_by_spreadsheet_token_sheets_by_sheet_id_filter_views_by_filter_view_id", path_params=path_params, query=query, body=body)

    def post_sheets_v3_spreadsheets_by_spreadsheet_token_sheets_by_sheet_id_filter_views_by_filter_view_id_conditions(self, *, path_params=None, query=None, body=None):
        """创建筛选条件 · POST /open-apis/sheets/v3/spreadsheets/:spreadsheet_token/sheets/:sheet_id/filter_views/:filter_view_id/conditions"""
        return self._call("post_sheets_v3_spreadsheets_by_spreadsheet_token_sheets_by_sheet_id_filter_views_by_filter_view_id_conditions", path_params=path_params, query=query, body=body)

    def delete_sheets_v3_spreadsheets_by_spreadsheet_token_sheets_by_sheet_id_filter_views_by_filter_view_id_conditions_by_condition_id(self, *, path_params=None, query=None, body=None):
        """删除筛选条件 · DELETE /open-apis/sheets/v3/spreadsheets/:spreadsheet_token/sheets/:sheet_id/filter_views/:filter_view_id/conditions/:condition_id"""
        return self._call("delete_sheets_v3_spreadsheets_by_spreadsheet_token_sheets_by_sheet_id_filter_views_by_filter_view_id_conditions_by_condition_id", path_params=path_params, query=query, body=body)

    def get_sheets_v3_spreadsheets_by_spreadsheet_token_sheets_by_sheet_id_filter_views_by_filter_view_id_conditions_by_condition_id(self, *, path_params=None, query=None, body=None):
        """获取筛选条件 · GET /open-apis/sheets/v3/spreadsheets/:spreadsheet_token/sheets/:sheet_id/filter_views/:filter_view_id/conditions/:condition_id"""
        return self._call("get_sheets_v3_spreadsheets_by_spreadsheet_token_sheets_by_sheet_id_filter_views_by_filter_view_id_conditions_by_condition_id", path_params=path_params, query=query, body=body)

    def put_sheets_v3_spreadsheets_by_spreadsheet_token_sheets_by_sheet_id_filter_views_by_filter_view_id_conditions_by_condition_id(self, *, path_params=None, query=None, body=None):
        """更新筛选条件 · PUT /open-apis/sheets/v3/spreadsheets/:spreadsheet_token/sheets/:sheet_id/filter_views/:filter_view_id/conditions/:condition_id"""
        return self._call("put_sheets_v3_spreadsheets_by_spreadsheet_token_sheets_by_sheet_id_filter_views_by_filter_view_id_conditions_by_condition_id", path_params=path_params, query=query, body=body)

    def get_sheets_v3_spreadsheets_by_spreadsheet_token_sheets_by_sheet_id_filter_views_by_filter_view_id_conditions_query(self, *, path_params=None, query=None, body=None):
        """查询筛选条件 · GET /open-apis/sheets/v3/spreadsheets/:spreadsheet_token/sheets/:sheet_id/filter_views/:filter_view_id/conditions/query"""
        return self._call("get_sheets_v3_spreadsheets_by_spreadsheet_token_sheets_by_sheet_id_filter_views_by_filter_view_id_conditions_query", path_params=path_params, query=query, body=body)

    def get_sheets_v3_spreadsheets_by_spreadsheet_token_sheets_by_sheet_id_filter_views_query(self, *, path_params=None, query=None, body=None):
        """查询筛选视图 · GET /open-apis/sheets/v3/spreadsheets/:spreadsheet_token/sheets/:sheet_id/filter_views/query"""
        return self._call("get_sheets_v3_spreadsheets_by_spreadsheet_token_sheets_by_sheet_id_filter_views_query", path_params=path_params, query=query, body=body)

    def post_sheets_v3_spreadsheets_by_spreadsheet_token_sheets_by_sheet_id_find(self, *, path_params=None, query=None, body=None):
        """查找单元格 · POST /open-apis/sheets/v3/spreadsheets/:spreadsheet_token/sheets/:sheet_id/find"""
        return self._call("post_sheets_v3_spreadsheets_by_spreadsheet_token_sheets_by_sheet_id_find", path_params=path_params, query=query, body=body)

    def post_sheets_v3_spreadsheets_by_spreadsheet_token_sheets_by_sheet_id_float_images(self, *, path_params=None, query=None, body=None):
        """创建浮动图片 · POST /open-apis/sheets/v3/spreadsheets/:spreadsheet_token/sheets/:sheet_id/float_images"""
        return self._call("post_sheets_v3_spreadsheets_by_spreadsheet_token_sheets_by_sheet_id_float_images", path_params=path_params, query=query, body=body)

    def delete_sheets_v3_spreadsheets_by_spreadsheet_token_sheets_by_sheet_id_float_images_by_float_image_id(self, *, path_params=None, query=None, body=None):
        """删除浮动图片 · DELETE /open-apis/sheets/v3/spreadsheets/:spreadsheet_token/sheets/:sheet_id/float_images/:float_image_id"""
        return self._call("delete_sheets_v3_spreadsheets_by_spreadsheet_token_sheets_by_sheet_id_float_images_by_float_image_id", path_params=path_params, query=query, body=body)

    def get_sheets_v3_spreadsheets_by_spreadsheet_token_sheets_by_sheet_id_float_images_by_float_image_id(self, *, path_params=None, query=None, body=None):
        """获取浮动图片 · GET /open-apis/sheets/v3/spreadsheets/:spreadsheet_token/sheets/:sheet_id/float_images/:float_image_id"""
        return self._call("get_sheets_v3_spreadsheets_by_spreadsheet_token_sheets_by_sheet_id_float_images_by_float_image_id", path_params=path_params, query=query, body=body)

    def patch_sheets_v3_spreadsheets_by_spreadsheet_token_sheets_by_sheet_id_float_images_by_float_image_id(self, *, path_params=None, query=None, body=None):
        """更新浮动图片 · PATCH /open-apis/sheets/v3/spreadsheets/:spreadsheet_token/sheets/:sheet_id/float_images/:float_image_id"""
        return self._call("patch_sheets_v3_spreadsheets_by_spreadsheet_token_sheets_by_sheet_id_float_images_by_float_image_id", path_params=path_params, query=query, body=body)

    def get_sheets_v3_spreadsheets_by_spreadsheet_token_sheets_by_sheet_id_float_images_query(self, *, path_params=None, query=None, body=None):
        """查询浮动图片 · GET /open-apis/sheets/v3/spreadsheets/:spreadsheet_token/sheets/:sheet_id/float_images/query"""
        return self._call("get_sheets_v3_spreadsheets_by_spreadsheet_token_sheets_by_sheet_id_float_images_query", path_params=path_params, query=query, body=body)

    def post_sheets_v3_spreadsheets_by_spreadsheet_token_sheets_by_sheet_id_move_dimension(self, *, path_params=None, query=None, body=None):
        """移动行列 · POST /open-apis/sheets/v3/spreadsheets/:spreadsheet_token/sheets/:sheet_id/move_dimension"""
        return self._call("post_sheets_v3_spreadsheets_by_spreadsheet_token_sheets_by_sheet_id_move_dimension", path_params=path_params, query=query, body=body)

    def post_sheets_v3_spreadsheets_by_spreadsheet_token_sheets_by_sheet_id_replace(self, *, path_params=None, query=None, body=None):
        """替换单元格 · POST /open-apis/sheets/v3/spreadsheets/:spreadsheet_token/sheets/:sheet_id/replace"""
        return self._call("post_sheets_v3_spreadsheets_by_spreadsheet_token_sheets_by_sheet_id_replace", path_params=path_params, query=query, body=body)

    def get_sheets_v3_spreadsheets_by_spreadsheet_token_sheets_query(self, *, path_params=None, query=None, body=None):
        """获取工作表 · GET /open-apis/sheets/v3/spreadsheets/:spreadsheet_token/sheets/query"""
        return self._call("get_sheets_v3_spreadsheets_by_spreadsheet_token_sheets_query", path_params=path_params, query=query, body=body)

    def post_suite_docs_api_search_object(self, *, path_params=None, query=None, body=None):
        """搜索云文档 · POST /open-apis/suite/docs-api/search/object"""
        return self._call("post_suite_docs_api_search_object", path_params=path_params, query=query, body=body)

    def post_wiki_v2_nodes_search(self, *, path_params=None, query=None, body=None):
        """搜索 Wiki · POST /open-apis/wiki/v2/nodes/search"""
        return self._call("post_wiki_v2_nodes_search", path_params=path_params, query=query, body=body)

    def get_wiki_v2_spaces(self, *, path_params=None, query=None, body=None):
        """获取知识空间列表 · GET /open-apis/wiki/v2/spaces"""
        return self._call("get_wiki_v2_spaces", path_params=path_params, query=query, body=body)

    def post_wiki_v2_spaces(self, *, path_params=None, query=None, body=None):
        """创建知识空间 · POST /open-apis/wiki/v2/spaces"""
        return self._call("post_wiki_v2_spaces", path_params=path_params, query=query, body=body)

    def get_wiki_v2_spaces_by_space_id(self, *, path_params=None, query=None, body=None):
        """获取知识空间信息 · GET /open-apis/wiki/v2/spaces/:space_id"""
        return self._call("get_wiki_v2_spaces_by_space_id", path_params=path_params, query=query, body=body)

    def get_wiki_v2_spaces_by_space_id_members(self, *, path_params=None, query=None, body=None):
        """获取知识空间成员列表 · GET /open-apis/wiki/v2/spaces/:space_id/members"""
        return self._call("get_wiki_v2_spaces_by_space_id_members", path_params=path_params, query=query, body=body)

    def post_wiki_v2_spaces_by_space_id_members(self, *, path_params=None, query=None, body=None):
        """添加知识空间成员 · POST /open-apis/wiki/v2/spaces/:space_id/members"""
        return self._call("post_wiki_v2_spaces_by_space_id_members", path_params=path_params, query=query, body=body)

    def delete_wiki_v2_spaces_by_space_id_members_by_member_id(self, *, path_params=None, query=None, body=None):
        """删除知识空间成员 · DELETE /open-apis/wiki/v2/spaces/:space_id/members/:member_id"""
        return self._call("delete_wiki_v2_spaces_by_space_id_members_by_member_id", path_params=path_params, query=query, body=body)

    def get_wiki_v2_spaces_by_space_id_nodes(self, *, path_params=None, query=None, body=None):
        """获取知识空间子节点列表 · GET /open-apis/wiki/v2/spaces/:space_id/nodes"""
        return self._call("get_wiki_v2_spaces_by_space_id_nodes", path_params=path_params, query=query, body=body)

    def post_wiki_v2_spaces_by_space_id_nodes(self, *, path_params=None, query=None, body=None):
        """创建知识空间节点 · POST /open-apis/wiki/v2/spaces/:space_id/nodes"""
        return self._call("post_wiki_v2_spaces_by_space_id_nodes", path_params=path_params, query=query, body=body)

    def post_wiki_v2_spaces_by_space_id_nodes_by_node_token_copy(self, *, path_params=None, query=None, body=None):
        """创建知识空间节点副本 · POST /open-apis/wiki/v2/spaces/:space_id/nodes/:node_token/copy"""
        return self._call("post_wiki_v2_spaces_by_space_id_nodes_by_node_token_copy", path_params=path_params, query=query, body=body)

    def post_wiki_v2_spaces_by_space_id_nodes_by_node_token_move(self, *, path_params=None, query=None, body=None):
        """移动知识空间节点 · POST /open-apis/wiki/v2/spaces/:space_id/nodes/:node_token/move"""
        return self._call("post_wiki_v2_spaces_by_space_id_nodes_by_node_token_move", path_params=path_params, query=query, body=body)

    def post_wiki_v2_spaces_by_space_id_nodes_by_node_token_update_title(self, *, path_params=None, query=None, body=None):
        """更新知识空间节点标题 · POST /open-apis/wiki/v2/spaces/:space_id/nodes/:node_token/update_title"""
        return self._call("post_wiki_v2_spaces_by_space_id_nodes_by_node_token_update_title", path_params=path_params, query=query, body=body)

    def post_wiki_v2_spaces_by_space_id_nodes_move_docs_to_wiki(self, *, path_params=None, query=None, body=None):
        """移动云空间文档至知识空间 · POST /open-apis/wiki/v2/spaces/:space_id/nodes/move_docs_to_wiki"""
        return self._call("post_wiki_v2_spaces_by_space_id_nodes_move_docs_to_wiki", path_params=path_params, query=query, body=body)

    def put_wiki_v2_spaces_by_space_id_setting(self, *, path_params=None, query=None, body=None):
        """更新知识空间设置 · PUT /open-apis/wiki/v2/spaces/:space_id/setting"""
        return self._call("put_wiki_v2_spaces_by_space_id_setting", path_params=path_params, query=query, body=body)

    def get_wiki_v2_spaces_get_node(self, *, path_params=None, query=None, body=None):
        """获取知识空间节点信息 · GET /open-apis/wiki/v2/spaces/get_node"""
        return self._call("get_wiki_v2_spaces_get_node", path_params=path_params, query=query, body=body)

    def get_wiki_v2_tasks_by_task_id(self, *, path_params=None, query=None, body=None):
        """获取任务结果 · GET /open-apis/wiki/v2/tasks/:task_id"""
        return self._call("get_wiki_v2_tasks_by_task_id", path_params=path_params, query=query, body=body)
