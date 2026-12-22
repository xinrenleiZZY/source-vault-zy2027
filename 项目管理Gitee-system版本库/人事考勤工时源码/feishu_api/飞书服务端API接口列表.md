# 飞书服务端 API 接口列表

> 自动抓取自飞书开放平台官方文档：`llms.txt` 大分类索引 + 每个接口页正文的 `HTTP Method` / `HTTP URL` 字段。
> 共 **42** 个大分类、**1153** 个服务端 API（仅 `https://open.feishu.cn/open-apis/...`）。
> 判定口径：文档页中同时存在 `HTTP Method` 与 `HTTP URL` 才计入；概述、指南、事件订阅类页面不计入。
> 生成时间：2026-12-04。权限列取自各接口页「权限要求」段；少数认证类接口本身无需权限，标为 `-`。

## 分类统计

| 大分类 | 接口数 | 对应脚本 |
| --- | --- | --- |
| 云文档 | 192 | `feishu_api/docs_endpoints.py` |
| 招聘 | 178 | `feishu_api/hire_endpoints.py` |
| 通讯录 | 68 | `feishu_api/contact_endpoints.py` |
| 邮箱 | 67 | `feishu_api/mail_endpoints.py` |
| 视频会议 | 52 | `feishu_api/vc_endpoints.py` |
| 任务 | 52 | `feishu_api/task_endpoints.py` |
| 服务台 | 50 | `feishu_api/helpdesk_endpoints.py` |
| 日历 | 47 | `feishu_api/calendar_endpoints.py` |
| 考勤打卡 | 39 | `feishu_api/attendance_full_endpoints.py`（全量）+ `feishu_api/attendance_endpoints.py`（人工便捷层） |
| 群组 | 37 | `feishu_api/chat_endpoints.py` |
| 飞书 aPaaS | 37 | `feishu_api/apaas_endpoints.py` |
| 消息 | 34 | `feishu_api/im_endpoints.py` |
| 审批 | 31 | `feishu_api/approval_endpoints.py`（全量，含增删改）+ `feishu_api/approval_read_endpoints.py`（只读便捷层，11 个查询/读取接口） |
| 应用信息 | 29 | `feishu_api/app_info_endpoints.py` |
| AI 能力 | 23 | `feishu_api/ai_endpoints.py` |
| 飞书 Aily | 21 | `feishu_api/aily_endpoints.py` |
| 绩效 | 20 | `feishu_api/performance_endpoints.py` |
| 搜索 | 15 | `feishu_api/search_endpoints.py` |
| 组织架构 | 15 | `feishu_api/organization_endpoints.py` |
| 智能门禁 | 14 | `feishu_api/access_control_endpoints.py` |
| 飞书词典 | 14 | `feishu_api/lingo_endpoints.py` |
| 管理后台 | 13 | `feishu_api/admin_endpoints.py` |
| Payroll | 12 | `feishu_api/payroll_endpoints.py` |
| OKR | 12 | `feishu_api/okr_endpoints.py` |
| 认证及授权 | 11 | `feishu_api/auth_endpoints.py` |
| 关联组织 | 11 | `feishu_api/trust_party_endpoints.py` |
| 飞书卡片 | 9 | `feishu_api/cardkit_endpoints.py` |
| 消息流 | 6 | `feishu_api/feed_endpoints.py` |
| 企业自定义群标签 | 6 | `feishu_api/group_label_endpoints.py` |
| 个人设置 | 6 | `feishu_api/personal_settings_endpoints.py` |
| 工作台 | 6 | `feishu_api/workplace_endpoints.py` |
| 实名认证 | 4 | `feishu_api/identity_endpoints.py` |
| 妙记 | 4 | `feishu_api/minutes_endpoints.py` |
| 飞书主数据 | 4 | `feishu_api/mdm_endpoints.py` |
| 汇报 | 3 | `feishu_api/report_endpoints.py` |
| 工作台小组件 | 3 | `feishu_api/blocks_endpoints.py` |
| 企业信息 | 2 | `feishu_api/tenant_info_endpoints.py` |
| 安全合规 | 2 | `feishu_api/security_endpoints.py` |
| 事件与回调 | 1 | `feishu_api/event_endpoints.py` |
| 机器人 | 1 | `feishu_api/bot_endpoints.py` |
| 认证信息 | 1 | `feishu_api/verification_endpoints.py` |
| 公司圈 | 1 | `feishu_api/moments_endpoints.py` |
| **合计** | **1153** | |

## 云文档（192）

| 接口 | 方法 | 路径 | 权限 |
| --- | --- | --- | --- |
| [列出自定义角色](https://open.feishu.cn/document/docs/bitable-v1/advanced-permission/app-role/list-2.md) | GET | `/open-apis/base/v2/apps/:app_token/roles` | base:role:read |
| [新增自定义角色](https://open.feishu.cn/document/docs/bitable-v1/advanced-permission/app-role/create-2.md) | POST | `/open-apis/base/v2/apps/:app_token/roles` | base:role:create |
| [更新自定义角色](https://open.feishu.cn/document/docs/bitable-v1/advanced-permission/app-role/update-2.md) | PUT | `/open-apis/base/v2/apps/:app_token/roles/:role_id` | base:role:update |
| [创建多维表格](https://open.feishu.cn/document/server-docs/docs/bitable-v1/app/create.md) | POST | `/open-apis/bitable/v1/apps` | base:app:create<br>bitable:app |
| [获取多维表格元数据](https://open.feishu.cn/document/server-docs/docs/bitable-v1/app/get.md) | GET | `/open-apis/bitable/v1/apps/:app_token` | base:app:read<br>bitable:app<br>bitable:app:readonly |
| [更新多维表格元数据](https://open.feishu.cn/document/server-docs/docs/bitable-v1/app/update.md) | PUT | `/open-apis/bitable/v1/apps/:app_token` | base:app:update<br>bitable:app |
| [复制多维表格](https://open.feishu.cn/document/server-docs/docs/bitable-v1/app/copy.md) | POST | `/open-apis/bitable/v1/apps/:app_token/copy` | base:app:copy<br>bitable:app |
| [列出仪表盘](https://open.feishu.cn/document/server-docs/docs/bitable-v1/app-dashboard/list.md) | GET | `/open-apis/bitable/v1/apps/:app_token/dashboards` | base:dashboard:read<br>bitable:app<br>bitable:app:readonly |
| [复制仪表盘](https://open.feishu.cn/document/server-docs/docs/bitable-v1/app-dashboard/copy.md) | POST | `/open-apis/bitable/v1/apps/:app_token/dashboards/:block_id/copy` | base:dashboard:copy<br>bitable:app |
| [删除自定义角色](https://open.feishu.cn/document/server-docs/docs/bitable-v1/advanced-permission/app-role/delete.md) | DELETE | `/open-apis/bitable/v1/apps/:app_token/roles/:role_id` | base:role:delete<br>bitable:app |
| [列出协作者](https://open.feishu.cn/document/server-docs/docs/bitable-v1/advanced-permission/app-role-member/list.md) | GET | `/open-apis/bitable/v1/apps/:app_token/roles/:role_id/members` | base:collaborator:read<br>bitable:app<br>bitable:app:readonly |
| [新增协作者](https://open.feishu.cn/document/server-docs/docs/bitable-v1/advanced-permission/app-role-member/create.md) | POST | `/open-apis/bitable/v1/apps/:app_token/roles/:role_id/members` | base:collaborator:create<br>bitable:app |
| [删除协作者](https://open.feishu.cn/document/server-docs/docs/bitable-v1/advanced-permission/app-role-member/delete.md) | DELETE | `/open-apis/bitable/v1/apps/:app_token/roles/:role_id/members/:member_id` | base:collaborator:delete<br>bitable:app |
| [批量新增协作者](https://open.feishu.cn/document/server-docs/docs/bitable-v1/advanced-permission/app-role-member/batch_create.md) | POST | `/open-apis/bitable/v1/apps/:app_token/roles/:role_id/members/batch_create` | base:collaborator:create<br>bitable:app |
| [批量删除协作者](https://open.feishu.cn/document/server-docs/docs/bitable-v1/advanced-permission/app-role-member/batch_delete.md) | POST | `/open-apis/bitable/v1/apps/:app_token/roles/:role_id/members/batch_delete` | base:collaborator:delete<br>bitable:app |
| [列出数据表](https://open.feishu.cn/document/server-docs/docs/bitable-v1/app-table/list.md) | GET | `/open-apis/bitable/v1/apps/:app_token/tables` | base:table:read<br>bitable:app<br>bitable:app:readonly |
| [新增一个数据表](https://open.feishu.cn/document/server-docs/docs/bitable-v1/app-table/create.md) | POST | `/open-apis/bitable/v1/apps/:app_token/tables` | base:table:create<br>bitable:app |
| [删除一个数据表](https://open.feishu.cn/document/server-docs/docs/bitable-v1/app-table/delete.md) | DELETE | `/open-apis/bitable/v1/apps/:app_token/tables/:table_id` | base:table:delete<br>bitable:app |
| [更新数据表](https://open.feishu.cn/document/server-docs/docs/bitable-v1/app-table/patch.md) | PATCH | `/open-apis/bitable/v1/apps/:app_token/tables/:table_id` | base:table:update<br>bitable:app |
| [列出字段](https://open.feishu.cn/document/server-docs/docs/bitable-v1/app-table-field/list.md) | GET | `/open-apis/bitable/v1/apps/:app_token/tables/:table_id/fields` | base:field:read<br>bitable:app<br>bitable:app:readonly |
| [新增字段](https://open.feishu.cn/document/server-docs/docs/bitable-v1/app-table-field/create.md) | POST | `/open-apis/bitable/v1/apps/:app_token/tables/:table_id/fields` | base:field:create<br>bitable:app |
| [删除字段](https://open.feishu.cn/document/server-docs/docs/bitable-v1/app-table-field/delete.md) | DELETE | `/open-apis/bitable/v1/apps/:app_token/tables/:table_id/fields/:field_id` | base:field:delete<br>bitable:app |
| [更新字段](https://open.feishu.cn/document/server-docs/docs/bitable-v1/app-table-field/update.md) | PUT | `/open-apis/bitable/v1/apps/:app_token/tables/:table_id/fields/:field_id` | base:field:update<br>bitable:app |
| [获取表单元数据](https://open.feishu.cn/document/server-docs/docs/bitable-v1/form/get.md) | GET | `/open-apis/bitable/v1/apps/:app_token/tables/:table_id/forms/:form_id` | base:form:read<br>bitable:app<br>bitable:app:readonly |
| [更新表单元数据](https://open.feishu.cn/document/server-docs/docs/bitable-v1/form/patch-2.md) | PATCH | `/open-apis/bitable/v1/apps/:app_token/tables/:table_id/forms/:form_id` | base:form:update<br>bitable:app |
| [列出表单问题](https://open.feishu.cn/document/server-docs/docs/bitable-v1/form/list.md) | GET | `/open-apis/bitable/v1/apps/:app_token/tables/:table_id/forms/:form_id/fields` | base:form:read<br>bitable:app<br>bitable:app:readonly |
| [更新表单问题](https://open.feishu.cn/document/server-docs/docs/bitable-v1/form/patch.md) | PATCH | `/open-apis/bitable/v1/apps/:app_token/tables/:table_id/forms/:form_id/fields/:field_id` | base:form:update<br>bitable:app |
| [新增记录](https://open.feishu.cn/document/server-docs/docs/bitable-v1/app-table-record/create.md) | POST | `/open-apis/bitable/v1/apps/:app_token/tables/:table_id/records` | base:record:create<br>bitable:app |
| [删除记录](https://open.feishu.cn/document/server-docs/docs/bitable-v1/app-table-record/delete.md) | DELETE | `/open-apis/bitable/v1/apps/:app_token/tables/:table_id/records/:record_id` | base:record:delete<br>bitable:app |
| [更新记录](https://open.feishu.cn/document/server-docs/docs/bitable-v1/app-table-record/update.md) | PUT | `/open-apis/bitable/v1/apps/:app_token/tables/:table_id/records/:record_id` | base:record:update<br>bitable:app |
| [新增多条记录](https://open.feishu.cn/document/server-docs/docs/bitable-v1/app-table-record/batch_create.md) | POST | `/open-apis/bitable/v1/apps/:app_token/tables/:table_id/records/batch_create` | base:record:create<br>bitable:app |
| [删除多条记录](https://open.feishu.cn/document/server-docs/docs/bitable-v1/app-table-record/batch_delete.md) | POST | `/open-apis/bitable/v1/apps/:app_token/tables/:table_id/records/batch_delete` | base:record:delete<br>bitable:app |
| [批量获取记录](https://open.feishu.cn/document/docs/bitable-v1/app-table-record/batch_get.md) | POST | `/open-apis/bitable/v1/apps/:app_token/tables/:table_id/records/batch_get` | base:record:read<br>bitable:app<br>bitable:app:readonly |
| [更新多条记录](https://open.feishu.cn/document/server-docs/docs/bitable-v1/app-table-record/batch_update.md) | POST | `/open-apis/bitable/v1/apps/:app_token/tables/:table_id/records/batch_update` | base:record:update<br>bitable:app |
| [查询记录](https://open.feishu.cn/document/docs/bitable-v1/app-table-record/search.md) | POST | `/open-apis/bitable/v1/apps/:app_token/tables/:table_id/records/search` | base:record:retrieve<br>bitable:app<br>bitable:app:readonly |
| [列出视图](https://open.feishu.cn/document/server-docs/docs/bitable-v1/app-table-view/list.md) | GET | `/open-apis/bitable/v1/apps/:app_token/tables/:table_id/views` | base:view:read<br>bitable:app<br>bitable:app:readonly |
| [新增视图](https://open.feishu.cn/document/server-docs/docs/bitable-v1/app-table-view/create.md) | POST | `/open-apis/bitable/v1/apps/:app_token/tables/:table_id/views` | base:view:write_only<br>bitable:app |
| [删除视图](https://open.feishu.cn/document/server-docs/docs/bitable-v1/app-table-view/delete.md) | DELETE | `/open-apis/bitable/v1/apps/:app_token/tables/:table_id/views/:view_id` | base:view:write_only<br>bitable:app |
| [获取视图](https://open.feishu.cn/document/server-docs/docs/bitable-v1/app-table-view/get.md) | GET | `/open-apis/bitable/v1/apps/:app_token/tables/:table_id/views/:view_id` | base:view:read<br>bitable:app<br>bitable:app:readonly |
| [更新视图](https://open.feishu.cn/document/server-docs/docs/bitable-v1/app-table-view/patch.md) | PATCH | `/open-apis/bitable/v1/apps/:app_token/tables/:table_id/views/:view_id` | base:view:write_only<br>bitable:app |
| [新增多个数据表](https://open.feishu.cn/document/server-docs/docs/bitable-v1/app-table/batch_create.md) | POST | `/open-apis/bitable/v1/apps/:app_token/tables/batch_create` | base:table:create<br>bitable:app |
| [删除多个数据表](https://open.feishu.cn/document/server-docs/docs/bitable-v1/app-table/batch_delete.md) | POST | `/open-apis/bitable/v1/apps/:app_token/tables/batch_delete` | base:table:delete<br>bitable:app |
| [列出自动化流程](https://open.feishu.cn/document/docs/bitable-v1/app-workflow/list.md) | GET | `/open-apis/bitable/v1/apps/:app_token/workflows` | base:workflow:read<br>bitable:app<br>bitable:app:readonly |
| [更新自动化流程状态](https://open.feishu.cn/document/docs/bitable-v1/app-workflow/update.md) | PUT | `/open-apis/bitable/v1/apps/:app_token/workflows/:workflow_id` | base:workflow:write<br>bitable:app |
| [获取画板缩略图片](https://open.feishu.cn/document/docs/board-v1/whiteboard/download_as_image.md) | GET | `/open-apis/board/v1/whiteboards/:whiteboard_id/download_as_image` | board:whiteboard:node:read |
| [获取所有节点](https://open.feishu.cn/document/docs/board-v1/whiteboard-node/list.md) | GET | `/open-apis/board/v1/whiteboards/:whiteboard_id/nodes` | board:whiteboard:node:read |
| [获取画板主题](https://open.feishu.cn/document/ukTMukTMukTM/uUDN04SN0QjL1QDN/board-v1/whiteboard/theme.md) | GET | `/open-apis/board/v1/whiteboards/:whiteboard_id/theme` | board:whiteboard:node:read |
| [获取云文档内容](https://open.feishu.cn/document/docs/docs-v1/get.md) | GET | `/open-apis/docs/v1/content` | docs:document.content:read |
| [创建文档](https://open.feishu.cn/document/server-docs/docs/docs/docx-v1/document/create.md) | POST | `/open-apis/docx/v1/documents` | docx:document<br>docx:document:create |
| [获取文档基本信息](https://open.feishu.cn/document/server-docs/docs/docs/docx-v1/document/get.md) | GET | `/open-apis/docx/v1/documents/:document_id` | docx:document<br>docx:document:readonly |
| [获取文档所有块](https://open.feishu.cn/document/server-docs/docs/docs/docx-v1/document/list.md) | GET | `/open-apis/docx/v1/documents/:document_id/blocks` | docx:document<br>docx:document:readonly |
| [获取块的内容](https://open.feishu.cn/document/server-docs/docs/docs/docx-v1/document-block/get.md) | GET | `/open-apis/docx/v1/documents/:document_id/blocks/:block_id` | docx:document<br>docx:document:readonly |
| [更新块的内容](https://open.feishu.cn/document/server-docs/docs/docs/docx-v1/document-block/patch.md) | PATCH | `/open-apis/docx/v1/documents/:document_id/blocks/:block_id` | docx:document<br>docx:document:write_only |
| [获取所有子块](https://open.feishu.cn/document/server-docs/docs/docs/docx-v1/document-block/get-2.md) | GET | `/open-apis/docx/v1/documents/:document_id/blocks/:block_id/children` | docx:document<br>docx:document:readonly |
| [创建块](https://open.feishu.cn/document/server-docs/docs/docs/docx-v1/document-block/create.md) | POST | `/open-apis/docx/v1/documents/:document_id/blocks/:block_id/children` | docx:document<br>docx:document:write_only |
| [删除块](https://open.feishu.cn/document/server-docs/docs/docs/docx-v1/document-block/batch_delete.md) | DELETE | `/open-apis/docx/v1/documents/:document_id/blocks/:block_id/children/batch_delete` | docx:document |
| [创建嵌套块](https://open.feishu.cn/document/docs/docs/document-block/create-2.md) | POST | `/open-apis/docx/v1/documents/:document_id/blocks/:block_id/descendant` | docx:document<br>docx:document:write_only |
| [批量更新块的内容](https://open.feishu.cn/document/server-docs/docs/docs/docx-v1/document-block/batch_update.md) | PATCH | `/open-apis/docx/v1/documents/:document_id/blocks/batch_update` | docx:document<br>docx:document:write_only |
| [获取文档纯文本内容](https://open.feishu.cn/document/server-docs/docs/docs/docx-v1/document/raw_content.md) | GET | `/open-apis/docx/v1/documents/:document_id/raw_content` | docx:document<br>docx:document:readonly |
| [Markdown/HTML 内容转换为文档块](https://open.feishu.cn/document/ukTMukTMukTM/uUDN04SN0QjL1QDN/document-docx/docx-v1/document/convert.md) | POST | `/open-apis/docx/v1/documents/blocks/convert` | docx:document.block:convert |
| [获取文件夹元数据](https://open.feishu.cn/document/server-docs/docs/drive-v1/folder/get-folder-meta.md) | GET | `/open-apis/drive/explorer/v2/folder/:folderToken/meta` | drive:drive<br>drive:drive.metadata:readonly |
| [获取我的空间（根文件夹）元数据](https://open.feishu.cn/document/server-docs/docs/drive-v1/folder/get-root-folder-meta.md) | GET | `/open-apis/drive/explorer/v2/root_folder/meta` | drive:drive<br>drive:drive.metadata:readonly |
| [创建导出任务](https://open.feishu.cn/document/server-docs/docs/drive-v1/export_task/create.md) | POST | `/open-apis/drive/v1/export_tasks` | docs:document:export<br>drive:export:readonly |
| [查询导出任务结果](https://open.feishu.cn/document/server-docs/docs/drive-v1/export_task/get.md) | GET | `/open-apis/drive/v1/export_tasks/:ticket` | docs:document:export<br>drive:export:readonly |
| [下载导出文件](https://open.feishu.cn/document/server-docs/docs/drive-v1/export_task/download.md) | GET | `/open-apis/drive/v1/export_tasks/file/:file_token/download` | docs:document:export<br>drive:export:readonly |
| [获取文件夹中的文件清单](https://open.feishu.cn/document/server-docs/docs/drive-v1/folder/list.md) | GET | `/open-apis/drive/v1/files` | drive:drive<br>drive:drive:readonly<br>space:document:retrieve |
| [删除文件或文件夹](https://open.feishu.cn/document/server-docs/docs/drive-v1/file/delete.md) | DELETE | `/open-apis/drive/v1/files/:file_token` | drive:drive<br>space:document:delete |
| [获取云文档所有评论](https://open.feishu.cn/document/server-docs/docs/CommentAPI/list.md) | GET | `/open-apis/drive/v1/files/:file_token/comments` | docs:doc<br>docs:doc:readonly<br>docs:document.comment:read<br>drive:drive<br>drive:drive:readonly<br>sheets:spreadsheet<br>sheets:spreadsheet:readonly |
| [添加全文评论](https://open.feishu.cn/document/server-docs/docs/CommentAPI/create.md) | POST | `/open-apis/drive/v1/files/:file_token/comments` | docs:doc<br>docs:doc:readonly<br>docs:document.comment:create<br>docs:document.comment:write_only<br>drive:drive<br>drive:drive:readonly<br>sheets:spreadsheet<br>sheets:spreadsheet:readonly |
| [获取全文评论](https://open.feishu.cn/document/server-docs/docs/CommentAPI/get.md) | GET | `/open-apis/drive/v1/files/:file_token/comments/:comment_id` | docs:doc<br>docs:doc:readonly<br>docs:document.comment:read<br>drive:drive<br>drive:drive:readonly<br>sheets:spreadsheet<br>sheets:spreadsheet:readonly |
| [解决/恢复评论](https://open.feishu.cn/document/server-docs/docs/CommentAPI/patch.md) | PATCH | `/open-apis/drive/v1/files/:file_token/comments/:comment_id` | docs:doc<br>docs:doc:readonly<br>docs:document.comment:update<br>docs:document.comment:write_only<br>drive:drive<br>drive:drive:readonly<br>sheets:spreadsheet<br>sheets:spreadsheet:readonly |
| [获取回复信息](https://open.feishu.cn/document/server-docs/docs/CommentAPI/list-2.md) | GET | `/open-apis/drive/v1/files/:file_token/comments/:comment_id/replies` | docs:document.comment:read<br>drive:drive<br>drive:drive:readonly |
| [删除回复](https://open.feishu.cn/document/server-docs/docs/CommentAPI/delete.md) | DELETE | `/open-apis/drive/v1/files/:file_token/comments/:comment_id/replies/:reply_id` | docs:doc<br>docs:doc:readonly<br>docs:document.comment:delete<br>docs:document.comment:write_only<br>drive:drive<br>drive:drive:readonly<br>sheets:spreadsheet<br>sheets:spreadsheet:readonly |
| [更新回复的内容](https://open.feishu.cn/document/server-docs/docs/CommentAPI/update.md) | PUT | `/open-apis/drive/v1/files/:file_token/comments/:comment_id/replies/:reply_id` | docs:doc<br>docs:doc:readonly<br>docs:document.comment:update<br>docs:document.comment:write_only<br>drive:drive<br>drive:drive:readonly<br>sheets:spreadsheet<br>sheets:spreadsheet:readonly |
| [批量获取评论](https://open.feishu.cn/document/server-docs/docs/CommentAPI/batch_query.md) | POST | `/open-apis/drive/v1/files/:file_token/comments/batch_query` | docs:document.comment:read<br>drive:drive<br>drive:drive:readonly |
| [复制文件](https://open.feishu.cn/document/server-docs/docs/drive-v1/file/copy.md) | POST | `/open-apis/drive/v1/files/:file_token/copy` | docs:document:copy<br>drive:drive |
| [取消云文档事件订阅](https://open.feishu.cn/document/server-docs/docs/drive-v1/event/delete_subscribe.md) | DELETE | `/open-apis/drive/v1/files/:file_token/delete_subscribe` | docs:doc<br>docs:event:subscribe<br>drive:drive<br>sheets:spreadsheet |
| [下载文件](https://open.feishu.cn/document/server-docs/docs/drive-v1/download/download.md) | GET | `/open-apis/drive/v1/files/:file_token/download` | drive:drive<br>drive:drive:readonly<br>drive:file<br>drive:file:download<br>drive:file:readonly |
| [查询云文档事件订阅状态](https://open.feishu.cn/document/docs/drive-v1/event/get_subscribe.md) | GET | `/open-apis/drive/v1/files/:file_token/get_subscribe` | docs:doc<br>docs:event:subscribe<br>drive:drive<br>sheets:spreadsheet |
| [移动文件或文件夹](https://open.feishu.cn/document/server-docs/docs/drive-v1/file/move.md) | POST | `/open-apis/drive/v1/files/:file_token/move` | drive:drive<br>space:document:move |
| [获取文件统计信息](https://open.feishu.cn/document/server-docs/docs/drive-v1/file/get.md) | GET | `/open-apis/drive/v1/files/:file_token/statistics` | drive:drive<br>drive:drive.metadata:readonly<br>drive:drive:readonly |
| [订阅云文档事件](https://open.feishu.cn/document/server-docs/docs/drive-v1/event/subscribe.md) | POST | `/open-apis/drive/v1/files/:file_token/subscribe` | docs:doc<br>docs:event:subscribe<br>drive:drive<br>sheets:spreadsheet |
| [创建订阅](https://open.feishu.cn/document/server-docs/docs/docs-assistant/file-subscription/create.md) | POST | `/open-apis/drive/v1/files/:file_token/subscriptions` | docs:document.subscription<br>drive:drive<br>drive:drive:readonly |
| [获取订阅状态](https://open.feishu.cn/document/server-docs/docs/docs-assistant/file-subscription/get.md) | GET | `/open-apis/drive/v1/files/:file_token/subscriptions/:subscription_id` | docs:document.subscription:read<br>drive:drive<br>drive:drive:readonly |
| [更新订阅状态](https://open.feishu.cn/document/server-docs/docs/docs-assistant/file-subscription/patch.md) | PATCH | `/open-apis/drive/v1/files/:file_token/subscriptions/:subscription_id` | docs:document.subscription<br>drive:drive<br>drive:drive:readonly |
| [获取文档版本列表](https://open.feishu.cn/document/server-docs/docs/drive-v1/file-version/list.md) | GET | `/open-apis/drive/v1/files/:file_token/versions` | drive:drive:version<br>drive:drive:version:readonly |
| [创建文档版本](https://open.feishu.cn/document/server-docs/docs/drive-v1/file-version/create.md) | POST | `/open-apis/drive/v1/files/:file_token/versions` | drive:drive:version |
| [删除文档版本](https://open.feishu.cn/document/server-docs/docs/drive-v1/file-version/delete.md) | DELETE | `/open-apis/drive/v1/files/:file_token/versions/:version_id` | drive:drive:version |
| [获取文档版本信息](https://open.feishu.cn/document/server-docs/docs/drive-v1/file-version/get.md) | GET | `/open-apis/drive/v1/files/:file_token/versions/:version_id` | drive:drive:version<br>drive:drive:version:readonly |
| [获取文件访问记录](https://open.feishu.cn/document/server-docs/docs/drive-v1/file-view_record/list.md) | GET | `/open-apis/drive/v1/files/:file_token/view_records` | contact:user.base:readonly<br>drive:file:view_record:readonly |
| [新建文件夹](https://open.feishu.cn/document/server-docs/docs/drive-v1/folder/create_folder.md) | POST | `/open-apis/drive/v1/files/create_folder` | drive:drive<br>space:folder:create |
| [创建文件快捷方式](https://open.feishu.cn/document/server-docs/docs/drive-v1/file/create_shortcut.md) | POST | `/open-apis/drive/v1/files/create_shortcut` | drive:drive<br>space:document:shortcut |
| [查询异步任务状态](https://open.feishu.cn/document/server-docs/docs/drive-v1/file/async-task/task_check.md) | GET | `/open-apis/drive/v1/files/task_check` | drive:drive<br>drive:drive.metadata:readonly<br>drive:drive:readonly |
| [上传文件](https://open.feishu.cn/document/server-docs/docs/drive-v1/upload/upload_all.md) | POST | `/open-apis/drive/v1/files/upload_all` | drive:drive<br>drive:file<br>drive:file:upload |
| [分片上传文件](https://open.feishu.cn/document/server-docs/docs/drive-v1/upload/multipart-upload-file-/upload_finish.md) | POST | `/open-apis/drive/v1/files/upload_finish` | drive:drive<br>drive:file<br>drive:file:upload |
| [分片上传文件](https://open.feishu.cn/document/server-docs/docs/drive-v1/upload/multipart-upload-file-/upload_part.md) | POST | `/open-apis/drive/v1/files/upload_part` | drive:drive<br>drive:file<br>drive:file:upload |
| [分片上传文件](https://open.feishu.cn/document/server-docs/docs/drive-v1/upload/multipart-upload-file-/upload_prepare.md) | POST | `/open-apis/drive/v1/files/upload_prepare` | drive:drive<br>drive:file<br>drive:file:upload |
| [创建导入任务](https://open.feishu.cn/document/server-docs/docs/drive-v1/import_task/create.md) | POST | `/open-apis/drive/v1/import_tasks` | docs:document:import<br>drive:drive |
| [查询导入任务结果](https://open.feishu.cn/document/server-docs/docs/drive-v1/import_task/get.md) | GET | `/open-apis/drive/v1/import_tasks/:ticket` | docs:document:import<br>drive:drive<br>drive:drive:readonly |
| [下载素材](https://open.feishu.cn/document/server-docs/docs/drive-v1/media/download.md) | GET | `/open-apis/drive/v1/medias/:file_token/download` | bitable:app<br>bitable:app:readonly<br>docs:doc<br>docs:doc:readonly<br>docs:document.media:download<br>drive:drive<br>drive:drive:readonly<br>sheets:spreadsheet<br>sheets:spreadsheet:readonly |
| [获取素材临时下载链接](https://open.feishu.cn/document/server-docs/docs/drive-v1/media/batch_get_tmp_download_url.md) | GET | `/open-apis/drive/v1/medias/batch_get_tmp_download_url` | bitable:app<br>bitable:app:readonly<br>docs:doc<br>docs:doc:readonly<br>docs:document.media:download<br>drive:drive<br>drive:drive:readonly<br>sheets:spreadsheet<br>sheets:spreadsheet:readonly |
| [上传素材](https://open.feishu.cn/document/server-docs/docs/drive-v1/media/upload_all.md) | POST | `/open-apis/drive/v1/medias/upload_all` | bitable:app<br>docs:doc<br>docs:document.media:upload<br>drive:drive<br>sheets:spreadsheet |
| [分片上传素材](https://open.feishu.cn/document/server-docs/docs/drive-v1/media/multipart-upload-media/upload_finish.md) | POST | `/open-apis/drive/v1/medias/upload_finish` | bitable:app<br>docs:doc<br>docs:document.media:upload<br>drive:drive<br>sheets:spreadsheet |
| [分片上传素材](https://open.feishu.cn/document/server-docs/docs/drive-v1/media/multipart-upload-media/upload_part.md) | POST | `/open-apis/drive/v1/medias/upload_part` | bitable:app<br>docs:doc<br>docs:document.media:upload<br>drive:drive<br>sheets:spreadsheet |
| [分片上传素材](https://open.feishu.cn/document/server-docs/docs/drive-v1/media/multipart-upload-media/upload_prepare.md) | POST | `/open-apis/drive/v1/medias/upload_prepare` | bitable:app<br>docs:doc<br>docs:document.media:upload<br>drive:drive<br>sheets:spreadsheet |
| [获取文件元数据](https://open.feishu.cn/document/server-docs/docs/drive-v1/file/batch_query.md) | POST | `/open-apis/drive/v1/metas/batch_query` | drive:drive<br>drive:drive.metadata:readonly |
| [获取云文档协作者](https://open.feishu.cn/document/server-docs/docs/permission/permission-member/list.md) | GET | `/open-apis/drive/v1/permissions/:token/members` | bitable:app<br>bitable:bitable<br>docs:doc<br>docs:permission.member:retrieve<br>drive:drive<br>sheets:spreadsheet<br>wiki:wiki |
| [增加协作者权限](https://open.feishu.cn/document/server-docs/docs/permission/permission-member/create.md) | POST | `/open-apis/drive/v1/permissions/:token/members` | bitable:app<br>bitable:bitable<br>docs:doc<br>docs:permission.member:create<br>drive:drive<br>drive:file<br>sheets:spreadsheet<br>wiki:wiki |
| [移除云文档协作者权限](https://open.feishu.cn/document/server-docs/docs/permission/permission-member/delete.md) | DELETE | `/open-apis/drive/v1/permissions/:token/members/:member_id` | bitable:app<br>bitable:bitable<br>docs:doc<br>docs:permission.member:delete<br>drive:drive<br>drive:file<br>sheets:spreadsheet<br>wiki:wiki |
| [更新协作者权限](https://open.feishu.cn/document/server-docs/docs/permission/permission-member/update.md) | PUT | `/open-apis/drive/v1/permissions/:token/members/:member_id` | bitable:app<br>bitable:bitable<br>docs:doc<br>docs:permission.member:update<br>drive:drive<br>drive:file<br>sheets:spreadsheet<br>wiki:wiki |
| [判断用户云文档权限](https://open.feishu.cn/document/server-docs/docs/permission/permission-member/auth.md) | GET | `/open-apis/drive/v1/permissions/:token/members/auth` | bitable:app<br>bitable:bitable<br>docs:doc<br>docs:permission.member:auth<br>drive:drive<br>sheets:spreadsheet<br>wiki:wiki |
| [批量增加协作者权限](https://open.feishu.cn/document/docs/permission/permission-member/batch_create.md) | POST | `/open-apis/drive/v1/permissions/:token/members/batch_create` | docs:permission.member<br>docs:permission.member:create |
| [转移云文档所有者](https://open.feishu.cn/document/server-docs/docs/permission/permission-member/transfer_owner.md) | POST | `/open-apis/drive/v1/permissions/:token/members/transfer_owner` | bitable:app<br>bitable:bitable<br>docs:doc<br>docs:permission.member:transfer<br>drive:drive<br>sheets:spreadsheet<br>wiki:wiki |
| [停用云文档密码](https://open.feishu.cn/document/server-docs/docs/permission/permission-public/permission-public-password/delete.md) | DELETE | `/open-apis/drive/v1/permissions/:token/public/password` | bitable:bitable<br>docs:doc<br>docs:permission.setting:write_only<br>drive:drive<br>sheets:spreadsheet<br>wiki:wiki |
| [启用云文档密码](https://open.feishu.cn/document/server-docs/docs/permission/permission-public/permission-public-password/create.md) | POST | `/open-apis/drive/v1/permissions/:token/public/password` | bitable:bitable<br>docs:doc<br>docs:permission.setting:write_only<br>drive:drive<br>sheets:spreadsheet<br>wiki:wiki |
| [刷新云文档密码](https://open.feishu.cn/document/server-docs/docs/permission/permission-public/permission-public-password/update.md) | PUT | `/open-apis/drive/v1/permissions/:token/public/password` | bitable:bitable<br>docs:doc<br>docs:permission.setting:write_only<br>drive:drive<br>sheets:spreadsheet<br>wiki:wiki |
| [获取云文档的点赞者列表](https://open.feishu.cn/document/docs/drive-v1/like/list.md) | GET | `/open-apis/drive/v2/files/:file_token/likes` | drive:file.like:readonly |
| [获取云文档权限设置](https://open.feishu.cn/document/server-docs/docs/permission/permission-public/get-2.md) | GET | `/open-apis/drive/v2/permissions/:token/public` | bitable:bitable<br>docs:doc<br>docs:permission.setting:read<br>docx:document<br>drive:drive<br>drive:drive:readonly<br>drive:file<br>sheets:spreadsheet<br>wiki:wiki |
| [更新云文档权限设置](https://open.feishu.cn/document/server-docs/docs/permission/permission-public/patch-2.md) | PATCH | `/open-apis/drive/v2/permissions/:token/public` | bitable:bitable<br>docs:doc<br>docs:permission.setting:write_only<br>docx:document<br>drive:drive<br>drive:file<br>sheets:spreadsheet<br>wiki:wiki |
| [删除下拉列表设置](https://open.feishu.cn/document/server-docs/docs/sheets-v3/datavalidation/delete-datavalidation.md) | DELETE | `/open-apis/sheets/v2/spreadsheets/:spreadsheetToken/dataValidation` | drive:drive<br>sheets:spreadsheet |
| [查询下拉列表设置](https://open.feishu.cn/document/server-docs/docs/sheets-v3/datavalidation/query-datavalidation.md) | GET | `/open-apis/sheets/v2/spreadsheets/:spreadsheetToken/dataValidation` | drive:drive<br>sheets:spreadsheet |
| [设置下拉列表](https://open.feishu.cn/document/server-docs/docs/sheets-v3/datavalidation/set-dropdown.md) | POST | `/open-apis/sheets/v2/spreadsheets/:spreadsheetToken/dataValidation` | drive:drive<br>sheets:spreadsheet |
| [更新下拉列表设置](https://open.feishu.cn/document/server-docs/docs/sheets-v3/datavalidation/update-datavalidation.md) | PUT | `/open-apis/sheets/v2/spreadsheets/:spreadsheetToken/dataValidation/:sheetId` | drive:drive<br>sheets:spreadsheet |
| [删除行列](https://open.feishu.cn/document/server-docs/docs/sheets-v3/sheet-rowcol/-delete-rows-or-columns.md) | DELETE | `/open-apis/sheets/v2/spreadsheets/:spreadsheetToken/dimension_range` | drive:drive<br>sheets:spreadsheet |
| [更新行列](https://open.feishu.cn/document/server-docs/docs/sheets-v3/sheet-rowcol/update-rows-or-columns.md) | PUT | `/open-apis/sheets/v2/spreadsheets/:spreadsheetToken/dimension_range` | drive:drive<br>sheets:spreadsheet |
| [插入行列](https://open.feishu.cn/document/server-docs/docs/sheets-v3/sheet-rowcol/insert-rows-or-columns.md) | POST | `/open-apis/sheets/v2/spreadsheets/:spreadsheetToken/insert_dimension_range` | drive:drive<br>sheets:spreadsheet |
| [合并单元格](https://open.feishu.cn/document/server-docs/docs/sheets-v3/data-operation/merge-cells.md) | POST | `/open-apis/sheets/v2/spreadsheets/:spreadsheetToken/merge_cells` | drive:drive<br>sheets:spreadsheet |
| [删除保护范围](https://open.feishu.cn/document/server-docs/docs/sheets-v3/protect-range/delete-protection-scopes.md) | DELETE | `/open-apis/sheets/v2/spreadsheets/:spreadsheetToken/protected_range_batch_del` | drive:drive<br>sheets:spreadsheet |
| [获取保护范围](https://open.feishu.cn/document/server-docs/docs/sheets-v3/protect-range/retrieve-protection-scopes.md) | GET | `/open-apis/sheets/v2/spreadsheets/:spreadsheetToken/protected_range_batch_get` | drive:drive<br>sheets:spreadsheet |
| [修改保护范围](https://open.feishu.cn/document/server-docs/docs/sheets-v3/protect-range/modify-protection-scopes.md) | POST | `/open-apis/sheets/v2/spreadsheets/:spreadsheetToken/protected_range_batch_update` | drive:drive<br>sheets:spreadsheet |
| [设置单元格样式](https://open.feishu.cn/document/server-docs/docs/sheets-v3/data-operation/set-cell-style.md) | PUT | `/open-apis/sheets/v2/spreadsheets/:spreadsheetToken/style` | drive:drive<br>sheets:spreadsheet |
| [批量设置单元格样式](https://open.feishu.cn/document/server-docs/docs/sheets-v3/data-operation/batch-set-cell-style.md) | PUT | `/open-apis/sheets/v2/spreadsheets/:spreadsheetToken/styles_batch_update` | drive:drive<br>sheets:spreadsheet |
| [拆分单元格](https://open.feishu.cn/document/server-docs/docs/sheets-v3/data-operation/split-cells.md) | POST | `/open-apis/sheets/v2/spreadsheets/:spreadsheetToken/unmerge_cells` | drive:drive<br>sheets:spreadsheet |
| [向单个范围写入数据](https://open.feishu.cn/document/server-docs/docs/sheets-v3/data-operation/write-data-to-a-single-range.md) | PUT | `/open-apis/sheets/v2/spreadsheets/:spreadsheetToken/values` | drive:drive<br>sheets:spreadsheet |
| [读取单个范围](https://open.feishu.cn/document/server-docs/docs/sheets-v3/data-operation/reading-a-single-range.md) | GET | `/open-apis/sheets/v2/spreadsheets/:spreadsheetToken/values/:range` | drive:drive<br>drive:drive:readonly<br>sheets:spreadsheet<br>sheets:spreadsheet:readonly |
| [追加数据](https://open.feishu.cn/document/server-docs/docs/sheets-v3/data-operation/append-data.md) | POST | `/open-apis/sheets/v2/spreadsheets/:spreadsheetToken/values_append` | drive:drive<br>sheets:spreadsheet |
| [读取多个范围](https://open.feishu.cn/document/server-docs/docs/sheets-v3/data-operation/reading-multiple-ranges.md) | GET | `/open-apis/sheets/v2/spreadsheets/:spreadsheetToken/values_batch_get` | drive:drive<br>drive:drive:readonly<br>sheets:spreadsheet<br>sheets:spreadsheet:readonly |
| [向多个范围写入数据](https://open.feishu.cn/document/server-docs/docs/sheets-v3/data-operation/write-data-to-multiple-ranges.md) | POST | `/open-apis/sheets/v2/spreadsheets/:spreadsheetToken/values_batch_update` | drive:drive<br>sheets:spreadsheet |
| [写入图片](https://open.feishu.cn/document/server-docs/docs/sheets-v3/data-operation/write-images.md) | POST | `/open-apis/sheets/v2/spreadsheets/:spreadsheetToken/values_image` | drive:drive<br>sheets:spreadsheet |
| [插入数据](https://open.feishu.cn/document/server-docs/docs/sheets-v3/data-operation/prepend-data.md) | POST | `/open-apis/sheets/v2/spreadsheets/:spreadsheetToken/values_prepend` | drive:drive<br>sheets:spreadsheet |
| [批量获取条件格式](https://open.feishu.cn/document/server-docs/docs/sheets-v3/conditionformat/condition-format-get.md) | GET | `/open-apis/sheets/v2/spreadsheets/:spreadsheet_token/condition_formats` | drive:drive<br>drive:drive:readonly<br>sheets:spreadsheet<br>sheets:spreadsheet:readonly |
| [批量创建条件格式](https://open.feishu.cn/document/server-docs/docs/sheets-v3/conditionformat/condition-format-set.md) | POST | `/open-apis/sheets/v2/spreadsheets/:spreadsheet_token/condition_formats/batch_create` | drive:drive<br>sheets:spreadsheet |
| [批量删除条件格式](https://open.feishu.cn/document/server-docs/docs/sheets-v3/conditionformat/condition-format-delete.md) | DELETE | `/open-apis/sheets/v2/spreadsheets/:spreadsheet_token/condition_formats/batch_delete` | drive:drive<br>sheets:spreadsheet |
| [批量更新条件格式](https://open.feishu.cn/document/server-docs/docs/sheets-v3/conditionformat/condition-format-update.md) | POST | `/open-apis/sheets/v2/spreadsheets/:spreadsheet_token/condition_formats/batch_update` | drive:drive<br>sheets:spreadsheet |
| [增加行列](https://open.feishu.cn/document/server-docs/docs/sheets-v3/sheet-rowcol/add-rows-or-columns.md) | POST | `/open-apis/sheets/v2/spreadsheets/:spreadsheet_token/dimension_range` | drive:drive<br>sheets:spreadsheet |
| [增加保护范围](https://open.feishu.cn/document/server-docs/docs/sheets-v3/protect-range/add-locked-cells.md) | POST | `/open-apis/sheets/v2/spreadsheets/:spreadsheet_token/protected_dimension` | drive:drive<br>sheets:spreadsheet |
| [操作工作表](https://open.feishu.cn/document/server-docs/docs/sheets-v3/spreadsheet-sheet/operate-sheets.md) | POST | `/open-apis/sheets/v2/spreadsheets/:spreadsheet_token/sheets_batch_update` | drive:drive<br>sheets:spreadsheet |
| [更新工作表属性](https://open.feishu.cn/document/server-docs/docs/sheets-v3/spreadsheet-sheet/update-sheet-properties.md) | POST | `/open-apis/sheets/v2/spreadsheets/:spreadsheet_token/sheets_batch_update` | drive:drive<br>sheets:spreadsheet |
| [创建电子表格](https://open.feishu.cn/document/server-docs/docs/sheets-v3/spreadsheet/create.md) | POST | `/open-apis/sheets/v3/spreadsheets` | drive:drive<br>sheets:spreadsheet<br>sheets:spreadsheet:create |
| [获取电子表格信息](https://open.feishu.cn/document/server-docs/docs/sheets-v3/spreadsheet/get.md) | GET | `/open-apis/sheets/v3/spreadsheets/:spreadsheet_token` | drive:drive<br>drive:drive:readonly<br>sheets:spreadsheet<br>sheets:spreadsheet:readonly |
| [修改电子表格属性](https://open.feishu.cn/document/server-docs/docs/sheets-v3/spreadsheet/patch.md) | PATCH | `/open-apis/sheets/v3/spreadsheets/:spreadsheet_token` | drive:drive<br>sheets:spreadsheet |
| [查询工作表](https://open.feishu.cn/document/server-docs/docs/sheets-v3/spreadsheet-sheet/get.md) | GET | `/open-apis/sheets/v3/spreadsheets/:spreadsheet_token/sheets/:sheet_id` | drive:drive<br>drive:drive:readonly<br>sheets:spreadsheet<br>sheets:spreadsheet:read<br>sheets:spreadsheet:readonly |
| [删除筛选](https://open.feishu.cn/document/server-docs/docs/sheets-v3/spreadsheet-sheet-filter/delete.md) | DELETE | `/open-apis/sheets/v3/spreadsheets/:spreadsheet_token/sheets/:sheet_id/filter` | drive:drive<br>sheets:spreadsheet |
| [获取筛选](https://open.feishu.cn/document/server-docs/docs/sheets-v3/spreadsheet-sheet-filter/get.md) | GET | `/open-apis/sheets/v3/spreadsheets/:spreadsheet_token/sheets/:sheet_id/filter` | drive:drive<br>drive:drive:readonly<br>sheets:spreadsheet<br>sheets:spreadsheet:readonly |
| [创建筛选](https://open.feishu.cn/document/server-docs/docs/sheets-v3/spreadsheet-sheet-filter/create.md) | POST | `/open-apis/sheets/v3/spreadsheets/:spreadsheet_token/sheets/:sheet_id/filter` | drive:drive<br>sheets:spreadsheet |
| [更新筛选](https://open.feishu.cn/document/server-docs/docs/sheets-v3/spreadsheet-sheet-filter/update.md) | PUT | `/open-apis/sheets/v3/spreadsheets/:spreadsheet_token/sheets/:sheet_id/filter` | drive:drive<br>sheets:spreadsheet |
| [创建筛选视图](https://open.feishu.cn/document/server-docs/docs/sheets-v3/spreadsheet-sheet-filter_view/create.md) | POST | `/open-apis/sheets/v3/spreadsheets/:spreadsheet_token/sheets/:sheet_id/filter_views` | drive:drive<br>sheets:spreadsheet |
| [删除筛选视图](https://open.feishu.cn/document/server-docs/docs/sheets-v3/spreadsheet-sheet-filter_view/delete.md) | DELETE | `/open-apis/sheets/v3/spreadsheets/:spreadsheet_token/sheets/:sheet_id/filter_views/:filter_view_id` | drive:drive<br>sheets:spreadsheet |
| [获取筛选视图](https://open.feishu.cn/document/server-docs/docs/sheets-v3/spreadsheet-sheet-filter_view/get.md) | GET | `/open-apis/sheets/v3/spreadsheets/:spreadsheet_token/sheets/:sheet_id/filter_views/:filter_view_id` | drive:drive<br>drive:drive:readonly<br>sheets:spreadsheet<br>sheets:spreadsheet:readonly |
| [更新筛选视图](https://open.feishu.cn/document/server-docs/docs/sheets-v3/spreadsheet-sheet-filter_view/patch.md) | PATCH | `/open-apis/sheets/v3/spreadsheets/:spreadsheet_token/sheets/:sheet_id/filter_views/:filter_view_id` | drive:drive<br>sheets:spreadsheet |
| [创建筛选条件](https://open.feishu.cn/document/server-docs/docs/sheets-v3/spreadsheet-sheet-filter_view/spreadsheet-sheet-filter_view-condition/create.md) | POST | `/open-apis/sheets/v3/spreadsheets/:spreadsheet_token/sheets/:sheet_id/filter_views/:filter_view_id/conditions` | drive:drive<br>sheets:spreadsheet<br>sheets:spreadsheet:write_only |
| [删除筛选条件](https://open.feishu.cn/document/server-docs/docs/sheets-v3/spreadsheet-sheet-filter_view/spreadsheet-sheet-filter_view-condition/delete.md) | DELETE | `/open-apis/sheets/v3/spreadsheets/:spreadsheet_token/sheets/:sheet_id/filter_views/:filter_view_id/conditions/:condition_id` | drive:drive<br>sheets:spreadsheet<br>sheets:spreadsheet:write_only |
| [获取筛选条件](https://open.feishu.cn/document/server-docs/docs/sheets-v3/spreadsheet-sheet-filter_view/spreadsheet-sheet-filter_view-condition/get.md) | GET | `/open-apis/sheets/v3/spreadsheets/:spreadsheet_token/sheets/:sheet_id/filter_views/:filter_view_id/conditions/:condition_id` | drive:drive<br>drive:drive:readonly<br>sheets:spreadsheet<br>sheets:spreadsheet:read<br>sheets:spreadsheet:readonly |
| [更新筛选条件](https://open.feishu.cn/document/server-docs/docs/sheets-v3/spreadsheet-sheet-filter_view/spreadsheet-sheet-filter_view-condition/update.md) | PUT | `/open-apis/sheets/v3/spreadsheets/:spreadsheet_token/sheets/:sheet_id/filter_views/:filter_view_id/conditions/:condition_id` | drive:drive<br>sheets:spreadsheet<br>sheets:spreadsheet:write_only |
| [查询筛选条件](https://open.feishu.cn/document/server-docs/docs/sheets-v3/spreadsheet-sheet-filter_view/spreadsheet-sheet-filter_view-condition/query.md) | GET | `/open-apis/sheets/v3/spreadsheets/:spreadsheet_token/sheets/:sheet_id/filter_views/:filter_view_id/conditions/query` | drive:drive<br>drive:drive:readonly<br>sheets:spreadsheet<br>sheets:spreadsheet:read<br>sheets:spreadsheet:readonly |
| [查询筛选视图](https://open.feishu.cn/document/server-docs/docs/sheets-v3/spreadsheet-sheet-filter_view/query.md) | GET | `/open-apis/sheets/v3/spreadsheets/:spreadsheet_token/sheets/:sheet_id/filter_views/query` | drive:drive<br>drive:drive:readonly<br>sheets:spreadsheet<br>sheets:spreadsheet:readonly |
| [查找单元格](https://open.feishu.cn/document/server-docs/docs/sheets-v3/data-operation/find.md) | POST | `/open-apis/sheets/v3/spreadsheets/:spreadsheet_token/sheets/:sheet_id/find` | drive:drive<br>drive:drive:readonly<br>sheets:spreadsheet<br>sheets:spreadsheet:readonly |
| [创建浮动图片](https://open.feishu.cn/document/server-docs/docs/sheets-v3/spreadsheet-sheet-float_image/create.md) | POST | `/open-apis/sheets/v3/spreadsheets/:spreadsheet_token/sheets/:sheet_id/float_images` | drive:drive<br>sheets:spreadsheet<br>sheets:spreadsheet:write_only |
| [删除浮动图片](https://open.feishu.cn/document/server-docs/docs/sheets-v3/spreadsheet-sheet-float_image/delete.md) | DELETE | `/open-apis/sheets/v3/spreadsheets/:spreadsheet_token/sheets/:sheet_id/float_images/:float_image_id` | drive:drive<br>sheets:spreadsheet<br>sheets:spreadsheet:write_only |
| [获取浮动图片](https://open.feishu.cn/document/server-docs/docs/sheets-v3/spreadsheet-sheet-float_image/get.md) | GET | `/open-apis/sheets/v3/spreadsheets/:spreadsheet_token/sheets/:sheet_id/float_images/:float_image_id` | drive:drive<br>drive:drive:readonly<br>sheets:spreadsheet<br>sheets:spreadsheet:read<br>sheets:spreadsheet:readonly |
| [更新浮动图片](https://open.feishu.cn/document/server-docs/docs/sheets-v3/spreadsheet-sheet-float_image/patch.md) | PATCH | `/open-apis/sheets/v3/spreadsheets/:spreadsheet_token/sheets/:sheet_id/float_images/:float_image_id` | drive:drive<br>sheets:spreadsheet<br>sheets:spreadsheet:write_only |
| [查询浮动图片](https://open.feishu.cn/document/server-docs/docs/sheets-v3/spreadsheet-sheet-float_image/query.md) | GET | `/open-apis/sheets/v3/spreadsheets/:spreadsheet_token/sheets/:sheet_id/float_images/query` | drive:drive<br>drive:drive:readonly<br>sheets:spreadsheet<br>sheets:spreadsheet:read<br>sheets:spreadsheet:readonly |
| [移动行列](https://open.feishu.cn/document/server-docs/docs/sheets-v3/sheet-rowcol/move_dimension.md) | POST | `/open-apis/sheets/v3/spreadsheets/:spreadsheet_token/sheets/:sheet_id/move_dimension` | drive:drive<br>sheets:spreadsheet |
| [替换单元格](https://open.feishu.cn/document/server-docs/docs/sheets-v3/data-operation/replace.md) | POST | `/open-apis/sheets/v3/spreadsheets/:spreadsheet_token/sheets/:sheet_id/replace` | drive:drive<br>sheets:spreadsheet |
| [获取工作表](https://open.feishu.cn/document/server-docs/docs/sheets-v3/spreadsheet-sheet/query.md) | GET | `/open-apis/sheets/v3/spreadsheets/:spreadsheet_token/sheets/query` | drive:drive<br>drive:drive:readonly<br>sheets:spreadsheet<br>sheets:spreadsheet:read<br>sheets:spreadsheet:readonly |
| [搜索云文档](https://open.feishu.cn/document/server-docs/docs/drive-v1/search/document-search.md) | POST | `/open-apis/suite/docs-api/search/object` | drive:drive<br>drive:drive:readonly<br>search:docs:read |
| [搜索 Wiki](https://open.feishu.cn/document/server-docs/docs/wiki-v2/search_wiki.md) | POST | `/open-apis/wiki/v2/nodes/search` | - |
| [获取知识空间列表](https://open.feishu.cn/document/server-docs/docs/wiki-v2/space/list.md) | GET | `/open-apis/wiki/v2/spaces` | wiki:space:retrieve<br>wiki:wiki<br>wiki:wiki:readonly |
| [创建知识空间](https://open.feishu.cn/document/server-docs/docs/wiki-v2/space/create.md) | POST | `/open-apis/wiki/v2/spaces` | wiki:space:write_only<br>wiki:wiki |
| [获取知识空间信息](https://open.feishu.cn/document/server-docs/docs/wiki-v2/space/get.md) | GET | `/open-apis/wiki/v2/spaces/:space_id` | wiki:space:read<br>wiki:wiki<br>wiki:wiki:readonly |
| [获取知识空间成员列表](https://open.feishu.cn/document/docs/wiki-v2/space-member/list.md) | GET | `/open-apis/wiki/v2/spaces/:space_id/members` | wiki:member:retrieve<br>wiki:wiki<br>wiki:wiki:readonly |
| [添加知识空间成员](https://open.feishu.cn/document/server-docs/docs/wiki-v2/space-member/create.md) | POST | `/open-apis/wiki/v2/spaces/:space_id/members` | wiki:member:create<br>wiki:wiki |
| [删除知识空间成员](https://open.feishu.cn/document/server-docs/docs/wiki-v2/space-member/delete.md) | DELETE | `/open-apis/wiki/v2/spaces/:space_id/members/:member_id` | wiki:member:update<br>wiki:wiki |
| [获取知识空间子节点列表](https://open.feishu.cn/document/server-docs/docs/wiki-v2/space-node/list.md) | GET | `/open-apis/wiki/v2/spaces/:space_id/nodes` | wiki:node:retrieve<br>wiki:wiki<br>wiki:wiki:readonly |
| [创建知识空间节点](https://open.feishu.cn/document/server-docs/docs/wiki-v2/space-node/create.md) | POST | `/open-apis/wiki/v2/spaces/:space_id/nodes` | wiki:node:create<br>wiki:wiki |
| [创建知识空间节点副本](https://open.feishu.cn/document/server-docs/docs/wiki-v2/space-node/copy.md) | POST | `/open-apis/wiki/v2/spaces/:space_id/nodes/:node_token/copy` | wiki:node:copy<br>wiki:wiki |
| [移动知识空间节点](https://open.feishu.cn/document/server-docs/docs/wiki-v2/space-node/move.md) | POST | `/open-apis/wiki/v2/spaces/:space_id/nodes/:node_token/move` | wiki:node:move<br>wiki:wiki<br>wiki:wiki:readonly |
| [更新知识空间节点标题](https://open.feishu.cn/document/server-docs/docs/wiki-v2/space-node/update_title.md) | POST | `/open-apis/wiki/v2/spaces/:space_id/nodes/:node_token/update_title` | wiki:node:update<br>wiki:wiki |
| [移动云空间文档至知识空间](https://open.feishu.cn/document/server-docs/docs/wiki-v2/task/move_docs_to_wiki.md) | POST | `/open-apis/wiki/v2/spaces/:space_id/nodes/move_docs_to_wiki` | wiki:node:move<br>wiki:wiki |
| [更新知识空间设置](https://open.feishu.cn/document/server-docs/docs/wiki-v2/space-setting/update.md) | PUT | `/open-apis/wiki/v2/spaces/:space_id/setting` | wiki:setting:write_only<br>wiki:wiki |
| [获取知识空间节点信息](https://open.feishu.cn/document/server-docs/docs/wiki-v2/space-node/get_node.md) | GET | `/open-apis/wiki/v2/spaces/get_node` | wiki:node:read<br>wiki:wiki<br>wiki:wiki:readonly |
| [获取任务结果](https://open.feishu.cn/document/server-docs/docs/wiki-v2/task/get.md) | GET | `/open-apis/wiki/v2/tasks/:task_id` | wiki:space:read<br>wiki:wiki<br>wiki:wiki:readonly |

## 招聘（178）

| 接口 | 方法 | 路径 | 权限 |
| --- | --- | --- | --- |
| [发布职位广告](https://open.feishu.cn/document/server-docs/hire-v1/recruitment-related-configuration/job/publish.md) | POST | `/open-apis/hire/v1/advertisements/:advertisement_id/publish` | hire:advertisement |
| [获取猎头供应商信息](https://open.feishu.cn/document/server-docs/hire-v1/get-candidates/agency/get.md) | GET | `/open-apis/hire/v1/agencies/:agency_id` | hire:agency<br>hire:agency:readonly |
| [搜索猎头供应商列表](https://open.feishu.cn/document/hire-v1/get-candidates/agency/batch_query.md) | POST | `/open-apis/hire/v1/agencies/batch_query` | hire:agency<br>hire:agency:readonly |
| [查询猎头供应商下猎头列表](https://open.feishu.cn/document/hire-v1/get-candidates/agency/get_agency_account.md) | POST | `/open-apis/hire/v1/agencies/get_agency_account` | hire:agency_account<br>hire:agency_account:readonly |
| [禁用/取消禁用猎头](https://open.feishu.cn/document/hire-v1/get-candidates/agency/operate_agency_account.md) | POST | `/open-apis/hire/v1/agencies/operate_agency_account` | hire:agency_account |
| [设置猎头保护期](https://open.feishu.cn/document/server-docs/hire-v1/get-candidates/agency/protect.md) | POST | `/open-apis/hire/v1/agencies/protect` | hire:agency |
| [查询猎头保护期信息](https://open.feishu.cn/document/hire-v1/get-candidates/agency/protect_search.md) | POST | `/open-apis/hire/v1/agencies/protection_period/search` | hire:agency<br>hire:agency:readonly |
| [查询猎头供应商信息](https://open.feishu.cn/document/server-docs/hire-v1/get-candidates/agency/query.md) | GET | `/open-apis/hire/v1/agencies/query` | hire:agency<br>hire:agency:readonly |
| [获取投递列表](https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/delivery-process-management/application/list.md) | GET | `/open-apis/hire/v1/applications` | hire:application<br>hire:application:readonly |
| [创建投递](https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/delivery-process-management/application/create.md) | POST | `/open-apis/hire/v1/applications` | hire:application |
| [获取投递信息](https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/delivery-process-management/application/get.md) | GET | `/open-apis/hire/v1/applications/:application_id` | hire:application<br>hire:application:readonly |
| [取消候选人入职](https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/delivery-process-management/onboard/cancel_onboard.md) | POST | `/open-apis/hire/v1/applications/:application_id/cancel_onboard` | hire:application |
| [获取投递详情](https://open.feishu.cn/document/hire-v1/candidate-management/delivery-process-management/application/get_detail.md) | GET | `/open-apis/hire/v1/applications/:application_id/get_detail` | hire:application<br>hire:application:readonly<br>hire:people_cli |
| [获取 Offer 信息](https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/delivery-process-management/offer/offer.md) | GET | `/open-apis/hire/v1/applications/:application_id/offer` | hire:application<br>hire:application:readonly |
| [恢复投递](https://open.feishu.cn/document/hire-v1/candidate-management/delivery-process-management/application/recover.md) | POST | `/open-apis/hire/v1/applications/:application_id/recover` | hire:application |
| [终止投递](https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/delivery-process-management/application/terminate.md) | POST | `/open-apis/hire/v1/applications/:application_id/terminate` | hire:application |
| [操作候选人入职](https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/delivery-process-management/onboard/transfer_onboard.md) | POST | `/open-apis/hire/v1/applications/:application_id/transfer_onboard` | hire:application |
| [转移投递阶段](https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/delivery-process-management/application/transfer_stage.md) | POST | `/open-apis/hire/v1/applications/:application_id/transfer_stage` | hire:application |
| [获取申请表附加信息](https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/delivery-process-management/application/search.md) | POST | `/open-apis/hire/v1/applications/diversity_inclusions/search` | hire:talent<br>hire:talent:readonly |
| [创建附件](https://open.feishu.cn/document/server-docs/hire-v1/attachment/create_attachment.md) | POST | `/open-apis/hire/v1/attachments` | hire:attachment |
| [获取附件信息](https://open.feishu.cn/document/server-docs/hire-v1/attachment/get.md) | GET | `/open-apis/hire/v1/attachments/:attachment_id` | hire:attachment<br>hire:attachment:readonly |
| [获取附件 PDF 格式下载链接](https://open.feishu.cn/document/server-docs/hire-v1/attachment/preview.md) | GET | `/open-apis/hire/v1/attachments/:attachment_id/preview` | hire:attachment |
| [获取背调信息列表](https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/delivery-process-management/background_check_order/list.md) | GET | `/open-apis/hire/v1/background_check_orders` | hire:background_check_order<br>hire:background_check_order:readonly |
| [查询背调信息列表](https://open.feishu.cn/document/hire-v1/candidate-management/delivery-process-management/background_check_order/batch_query.md) | POST | `/open-apis/hire/v1/background_check_orders/batch_query` | hire:background_check_order<br>hire:background_check_order:readonly |
| [创建账号自定义字段](https://open.feishu.cn/document/server-docs/hire-v1/ecological-docking/eco_account_custom_field/create.md) | POST | `/open-apis/hire/v1/eco_account_custom_fields` | hire:background_check_order<br>hire:exam |
| [删除账号自定义字段](https://open.feishu.cn/document/server-docs/hire-v1/ecological-docking/eco_account_custom_field/batch_delete.md) | POST | `/open-apis/hire/v1/eco_account_custom_fields/batch_delete` | hire:background_check_order<br>hire:exam |
| [更新账号自定义字段](https://open.feishu.cn/document/server-docs/hire-v1/ecological-docking/eco_account_custom_field/batch_update.md) | PATCH | `/open-apis/hire/v1/eco_account_custom_fields/batch_update` | hire:background_check_order<br>hire:exam |
| [创建背调自定义字段](https://open.feishu.cn/document/server-docs/hire-v1/ecological-docking/eco_background_check_custom_field/create.md) | POST | `/open-apis/hire/v1/eco_background_check_custom_fields` | hire:background_check_order |
| [删除背调自定义字段](https://open.feishu.cn/document/server-docs/hire-v1/ecological-docking/eco_background_check_custom_field/batch_delete.md) | POST | `/open-apis/hire/v1/eco_background_check_custom_fields/batch_delete` | hire:background_check_order |
| [更新背调自定义字段](https://open.feishu.cn/document/server-docs/hire-v1/ecological-docking/eco_background_check_custom_field/batch_update.md) | PATCH | `/open-apis/hire/v1/eco_background_check_custom_fields/batch_update` | hire:background_check_order |
| [创建背调套餐和附加调查项](https://open.feishu.cn/document/server-docs/hire-v1/ecological-docking/eco_background_check_package/create.md) | POST | `/open-apis/hire/v1/eco_background_check_packages` | hire:background_check_order |
| [删除背调套餐和附加调查项](https://open.feishu.cn/document/server-docs/hire-v1/ecological-docking/eco_background_check_package/batch_delete.md) | POST | `/open-apis/hire/v1/eco_background_check_packages/batch_delete` | hire:background_check_order |
| [更新背调套餐和附加调查项](https://open.feishu.cn/document/server-docs/hire-v1/ecological-docking/eco_background_check_package/batch_update.md) | PATCH | `/open-apis/hire/v1/eco_background_check_packages/batch_update` | hire:background_check_order |
| [终止背调订单](https://open.feishu.cn/document/server-docs/hire-v1/ecological-docking/eco_background_check/cancel.md) | POST | `/open-apis/hire/v1/eco_background_checks/cancel` | hire:background_check_order |
| [更新背调订单进度](https://open.feishu.cn/document/server-docs/hire-v1/ecological-docking/eco_background_check/update_progress.md) | POST | `/open-apis/hire/v1/eco_background_checks/update_progress` | hire:background_check_order |
| [回传背调订单的最终结果](https://open.feishu.cn/document/server-docs/hire-v1/ecological-docking/eco_background_check/update_result.md) | POST | `/open-apis/hire/v1/eco_background_checks/update_result` | hire:background_check_order |
| [创建试卷列表](https://open.feishu.cn/document/server-docs/hire-v1/ecological-docking/eco_exam_paper/create.md) | POST | `/open-apis/hire/v1/eco_exam_papers` | hire:exam |
| [删除试卷列表](https://open.feishu.cn/document/server-docs/hire-v1/ecological-docking/eco_exam_paper/batch_delete.md) | POST | `/open-apis/hire/v1/eco_exam_papers/batch_delete` | hire:exam |
| [更新试卷列表](https://open.feishu.cn/document/server-docs/hire-v1/ecological-docking/eco_exam_paper/batch_update.md) | PATCH | `/open-apis/hire/v1/eco_exam_papers/batch_update` | hire:exam |
| [回传笔试安排结果](https://open.feishu.cn/document/server-docs/hire-v1/ecological-docking/eco_exam/login_info.md) | POST | `/open-apis/hire/v1/eco_exams/:exam_id/login_info` | hire:exam<br>hire:exam:readonly |
| [回传笔试结果](https://open.feishu.cn/document/server-docs/hire-v1/ecological-docking/eco_exam/update_result.md) | POST | `/open-apis/hire/v1/eco_exams/:exam_id/update_result` | hire:exam<br>hire:exam:readonly |
| [更新 e](https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/delivery-process-management/onboard/patch-2.md) | PATCH | `/open-apis/hire/v1/ehr_import_tasks/:ehr_import_task_id` | hire:ehr_import |
| [通过员工 ID 获取入职信息](https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/delivery-process-management/onboard/get.md) | GET | `/open-apis/hire/v1/employees/:employee_id` | hire:employee<br>hire:employee:readonly |
| [更新员工状态](https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/delivery-process-management/onboard/patch.md) | PATCH | `/open-apis/hire/v1/employees/:employee_id` | hire:employee |
| [通过投递 ID 获取入职信息](https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/delivery-process-management/onboard/get_by_application.md) | GET | `/open-apis/hire/v1/employees/get_by_application` | hire:employee<br>hire:employee:readonly |
| [获取简历评估任务列表](https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/recruitment-process-follow-up/list-3.md) | GET | `/open-apis/hire/v1/evaluation_tasks` | hire:evaluation:readonly |
| [获取简历评估信息列表](https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/delivery-process-management/evaluation/list.md) | GET | `/open-apis/hire/v1/evaluations` | hire:evaluation:readonly |
| [获取笔试阅卷任务列表](https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/recruitment-process-follow-up/list-2.md) | GET | `/open-apis/hire/v1/exam_marking_tasks` | hire:exam:readonly |
| [添加笔试结果](https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/delivery-process-management/exam/create.md) | POST | `/open-apis/hire/v1/exams` | hire:exam |
| [查询外部投递列表](https://open.feishu.cn/document/server-docs/hire-v1/get-candidates/import-external-system-information/list.md) | GET | `/open-apis/hire/v1/external_applications` | hire:external_application |
| [创建外部投递](https://open.feishu.cn/document/server-docs/hire-v1/get-candidates/import-external-system-information/create.md) | POST | `/open-apis/hire/v1/external_applications` | hire:external_application |
| [删除外部投递](https://open.feishu.cn/document/server-docs/hire-v1/get-candidates/import-external-system-information/delete.md) | DELETE | `/open-apis/hire/v1/external_applications/:external_application_id` | hire:external_application |
| [更新外部投递](https://open.feishu.cn/document/server-docs/hire-v1/get-candidates/import-external-system-information/update-2.md) | PUT | `/open-apis/hire/v1/external_applications/:external_application_id` | hire:external_application |
| [创建外部背调](https://open.feishu.cn/document/server-docs/hire-v1/get-candidates/import-external-system-information/create-2.md) | POST | `/open-apis/hire/v1/external_background_checks` | hire:external_application |
| [删除外部背调](https://open.feishu.cn/document/hire-v1/get-candidates/import-external-system-information/import-external-background-info/delete.md) | DELETE | `/open-apis/hire/v1/external_background_checks/:external_background_check_id` | hire:external_application |
| [更新外部背调](https://open.feishu.cn/document/hire-v1/get-candidates/import-external-system-information/import-external-background-info/update.md) | PUT | `/open-apis/hire/v1/external_background_checks/:external_background_check_id` | hire:external_application |
| [查询外部背调列表](https://open.feishu.cn/document/hire-v1/get-candidates/import-external-system-information/import-external-background-info/batch_query.md) | POST | `/open-apis/hire/v1/external_background_checks/batch_query` | hire:external_application<br>hire:external_application:readonly |
| [创建外部面评](https://open.feishu.cn/document/server-docs/hire-v1/get-candidates/import-external-system-information/create-4.md) | POST | `/open-apis/hire/v1/external_interview_assessments` | hire:external_application |
| [更新外部面评](https://open.feishu.cn/document/hire-v1/get-candidates/import-external-system-information/import-external-interview-info/patch.md) | PATCH | `/open-apis/hire/v1/external_interview_assessments/:external_interview_assessment_id` | hire:external_application |
| [创建外部面试](https://open.feishu.cn/document/server-docs/hire-v1/get-candidates/import-external-system-information/create-3.md) | POST | `/open-apis/hire/v1/external_interviews` | hire:external_application |
| [删除外部面试](https://open.feishu.cn/document/hire-v1/get-candidates/import-external-system-information/import-external-interview-info/delete.md) | DELETE | `/open-apis/hire/v1/external_interviews/:external_interview_id` | hire:external_application |
| [更新外部面试](https://open.feishu.cn/document/hire-v1/get-candidates/import-external-system-information/import-external-interview-info/update.md) | PUT | `/open-apis/hire/v1/external_interviews/:external_interview_id` | hire:external_application |
| [查询外部面试列表](https://open.feishu.cn/document/hire-v1/get-candidates/import-external-system-information/import-external-interview-info/batch_query.md) | POST | `/open-apis/hire/v1/external_interviews/batch_query` | hire:external_application<br>hire:external_application:readonly |
| [创建外部 Offer](https://open.feishu.cn/document/hire-v1/get-candidates/import-external-system-information/import-external-offer-info/create.md) | POST | `/open-apis/hire/v1/external_offers` | hire:external_offer |
| [删除外部 Offer](https://open.feishu.cn/document/hire-v1/get-candidates/import-external-system-information/import-external-offer-info/delete.md) | DELETE | `/open-apis/hire/v1/external_offers/:external_offer_id` | hire:external_offer |
| [更新外部 Offer](https://open.feishu.cn/document/hire-v1/get-candidates/import-external-system-information/import-external-offer-info/update.md) | PUT | `/open-apis/hire/v1/external_offers/:external_offer_id` | hire:external_offer |
| [查询外部 Offer 列表](https://open.feishu.cn/document/hire-v1/get-candidates/import-external-system-information/import-external-offer-info/batch_query.md) | POST | `/open-apis/hire/v1/external_offers/batch_query` | hire:external_offer<br>hire:external_offer:readonly |
| [导入外部内推奖励](https://open.feishu.cn/document/hire-v1/get-candidates/import-external-system-information/import-external-referral-reward-info/create.md) | POST | `/open-apis/hire/v1/external_referral_rewards` | hire:external_referral_reward |
| [删除外部内推奖励](https://open.feishu.cn/document/hire-v1/get-candidates/import-external-system-information/import-external-referral-reward-info/delete.md) | DELETE | `/open-apis/hire/v1/external_referral_rewards/:external_referral_reward_id` | hire:external_referral_reward |
| [获取面试评价表列表](https://open.feishu.cn/document/hire-v1/recruitment-related-configuration/interview-settings/list-3.md) | GET | `/open-apis/hire/v1/interview_feedback_forms` | hire:interview<br>hire:interview:readonly |
| [批量获取面试评价详细信息](https://open.feishu.cn/document/hire-v1/candidate-management/delivery-process-management/interview/list-3.md) | GET | `/open-apis/hire/v1/interview_records` | hire:interview<br>hire:interview:readonly |
| [获取面试评价详细信息](https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/delivery-process-management/interview/get.md) | GET | `/open-apis/hire/v1/interview_records/:interview_record_id` | hire:interview<br>hire:interview:readonly |
| [获取面试记录附件](https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/delivery-process-management/interview/get-2.md) | GET | `/open-apis/hire/v1/interview_records/attachments` | hire:interview<br>hire:interview:readonly |
| [获取面试登记表列表](https://open.feishu.cn/document/server-docs/hire-v1/recruitment-related-configuration/interview-settings/list-3.md) | GET | `/open-apis/hire/v1/interview_registration_schemas` | hire:interview<br>hire:interview:readonly |
| [获取面试轮次类型列表](https://open.feishu.cn/document/server-docs/hire-v1/recruitment-related-configuration/interview-settings/list-2.md) | GET | `/open-apis/hire/v1/interview_round_types` | hire:interview<br>hire:interview:readonly |
| [获取面试任务列表](https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/recruitment-process-follow-up/list-4.md) | GET | `/open-apis/hire/v1/interview_tasks` | hire:interview:readonly |
| [查询面试官信息列表](https://open.feishu.cn/document/hire-v1/recruitment-related-configuration/interview-settings/interviewer/list.md) | GET | `/open-apis/hire/v1/interviewers` | hire:interviewer<br>hire:interviewer:readonly |
| [更新面试官信息](https://open.feishu.cn/document/hire-v1/recruitment-related-configuration/interview-settings/interviewer/patch.md) | PATCH | `/open-apis/hire/v1/interviewers/:interviewer_id` | hire:interviewer |
| [获取面试信息](https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/delivery-process-management/interview/list.md) | GET | `/open-apis/hire/v1/interviews` | hire:interview<br>hire:interview:readonly |
| [获取人才面试信息](https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/delivery-process-management/interview/get_by_talent.md) | GET | `/open-apis/hire/v1/interviews/get_by_talent` | hire:interview<br>hire:interview:readonly |
| [获取职能分类列表](https://open.feishu.cn/document/server-docs/hire-v1/recruitment-related-configuration/job/list-3.md) | GET | `/open-apis/hire/v1/job_functions` | hire:job:readonly |
| [获取招聘流程信息](https://open.feishu.cn/document/server-docs/hire-v1/recruitment-related-configuration/job_process/list.md) | GET | `/open-apis/hire/v1/job_processes` | hire:job_process:readonly |
| [获取职位广告发布记录](https://open.feishu.cn/document/server-docs/hire-v1/recruitment-related-configuration/job/search.md) | POST | `/open-apis/hire/v1/job_publish_records/search` | hire:job<br>hire:job:readonly |
| [获取招聘需求模板列表](https://open.feishu.cn/document/server-docs/hire-v1/recruitment-related-configuration/job_requirement/list.md) | GET | `/open-apis/hire/v1/job_requirement_schemas` | hire:job_requirement<br>hire:job_requirement:readonly |
| [获取招聘需求列表](https://open.feishu.cn/document/server-docs/hire-v1/recruitment-related-configuration/job_requirement/list-2.md) | GET | `/open-apis/hire/v1/job_requirements` | hire:job_requirement<br>hire:job_requirement:readonly |
| [创建招聘需求](https://open.feishu.cn/document/server-docs/hire-v1/recruitment-related-configuration/job_requirement/create.md) | POST | `/open-apis/hire/v1/job_requirements` | hire:job_requirement |
| [删除招聘需求](https://open.feishu.cn/document/server-docs/hire-v1/recruitment-related-configuration/job_requirement/delete.md) | DELETE | `/open-apis/hire/v1/job_requirements/:job_requirement_id` | hire:job_requirement |
| [更新招聘需求](https://open.feishu.cn/document/server-docs/hire-v1/recruitment-related-configuration/job_requirement/update.md) | PUT | `/open-apis/hire/v1/job_requirements/:job_requirement_id` | hire:job_requirement |
| [获取招聘需求信息](https://open.feishu.cn/document/server-docs/hire-v1/recruitment-related-configuration/job_requirement/list_by_id.md) | POST | `/open-apis/hire/v1/job_requirements/search` | hire:job_requirement<br>hire:job_requirement:readonly |
| [获取职位模板](https://open.feishu.cn/document/server-docs/hire-v1/recruitment-related-configuration/job/list.md) | GET | `/open-apis/hire/v1/job_schemas` | hire:job:readonly |
| [获取职位类别列表](https://open.feishu.cn/document/hire-v1/recruitment-related-configuration/job/list-4.md) | GET | `/open-apis/hire/v1/job_types` | hire:job:readonly |
| [获取职位列表](https://open.feishu.cn/document/server-docs/hire-v1/recruitment-related-configuration/job/list-2.md) | GET | `/open-apis/hire/v1/jobs` | hire:job:readonly<br>hire:people_cli |
| [获取职位信息](https://open.feishu.cn/document/server-docs/hire-v1/recruitment-related-configuration/job/get.md) | GET | `/open-apis/hire/v1/jobs/:job_id` | hire:job:readonly |
| [关闭职位](https://open.feishu.cn/document/server-docs/hire-v1/recruitment-related-configuration/job/close.md) | POST | `/open-apis/hire/v1/jobs/:job_id/close` | hire:job |
| [更新职位](https://open.feishu.cn/document/server-docs/hire-v1/recruitment-related-configuration/job/combined_update.md) | POST | `/open-apis/hire/v1/jobs/:job_id/combined_update` | hire:job |
| [获取职位设置](https://open.feishu.cn/document/server-docs/hire-v1/recruitment-related-configuration/job/config.md) | GET | `/open-apis/hire/v1/jobs/:job_id/config` | hire:job:readonly |
| [获取职位详情](https://open.feishu.cn/document/hire-v1/recruitment-related-configuration/job/get_detail.md) | GET | `/open-apis/hire/v1/jobs/:job_id/get_detail` | hire:job.composite_info:readonly<br>hire:people_cli |
| [更新职位相关人员](https://open.feishu.cn/document/server-docs/hire-v1/recruitment-related-configuration/job/batch_update.md) | POST | `/open-apis/hire/v1/jobs/:job_id/managers/batch_update` | hire:job |
| [重启职位](https://open.feishu.cn/document/server-docs/hire-v1/recruitment-related-configuration/job/open.md) | POST | `/open-apis/hire/v1/jobs/:job_id/open` | hire:job |
| [获取职位上的招聘人员信息](https://open.feishu.cn/document/hire-v1/recruitment-related-configuration/job/recruiter.md) | GET | `/open-apis/hire/v1/jobs/:job_id/recruiter` | hire:job:readonly |
| [更新职位设置](https://open.feishu.cn/document/server-docs/hire-v1/recruitment-related-configuration/job/update_config.md) | POST | `/open-apis/hire/v1/jobs/:job_id/update_config` | hire:job |
| [新建职位](https://open.feishu.cn/document/server-docs/hire-v1/recruitment-related-configuration/job/combined_create.md) | POST | `/open-apis/hire/v1/jobs/combined_create` | hire:job |
| [获取地址列表](https://open.feishu.cn/document/server-docs/hire-v1/recruitment-related-configuration/location/list.md) | GET | `/open-apis/hire/v1/locations` | hire:location:readonly |
| [查询地点列表](https://open.feishu.cn/document/hire-v1/recruitment-related-configuration/location/query.md) | POST | `/open-apis/hire/v1/locations/query` | hire:location:readonly |
| [获取面试速记明细](https://open.feishu.cn/document/hire-v1/candidate-management/delivery-process-management/interview/get-4.md) | GET | `/open-apis/hire/v1/minutes` | hire:interview<br>hire:interview:readonly |
| [获取备注列表](https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/note/list.md) | GET | `/open-apis/hire/v1/notes` | hire:note<br>hire:note:readonly |
| [创建备注](https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/note/create.md) | POST | `/open-apis/hire/v1/notes` | hire:note |
| [删除备注](https://open.feishu.cn/document/hire-v1/candidate-management/note/delete.md) | DELETE | `/open-apis/hire/v1/notes/:note_id` | hire:note |
| [获取备注](https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/note/get.md) | GET | `/open-apis/hire/v1/notes/:note_id` | hire:note<br>hire:note:readonly |
| [更新备注](https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/note/patch.md) | PATCH | `/open-apis/hire/v1/notes/:note_id` | hire:note |
| [获取 Offer 申请表列表](https://open.feishu.cn/document/server-docs/hire-v1/recruitment-related-configuration/offer-settings/offer_application_form/list.md) | GET | `/open-apis/hire/v1/offer_application_forms` | hire:offer_schema:readonly |
| [获取 Offer 申请表信息](https://open.feishu.cn/document/server-docs/hire-v1/recruitment-related-configuration/offer-settings/offer_application_form/get.md) | GET | `/open-apis/hire/v1/offer_application_forms/:offer_application_form_id` | hire:offer_schema:readonly |
| [获取 Offer 审批流列表](https://open.feishu.cn/document/server-docs/hire-v1/recruitment-related-configuration/offer-settings/offer_approval_template/list.md) | GET | `/open-apis/hire/v1/offer_approval_templates` | hire:offer_approval_template:readonly |
| [更新 Offer 申请表自定义字段](https://open.feishu.cn/document/server-docs/hire-v1/recruitment-related-configuration/offer-settings/offer_application_form/update.md) | PUT | `/open-apis/hire/v1/offer_custom_fields/:offer_custom_field_id` | hire:offer_selection_object |
| [获取 Offer 列表](https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/delivery-process-management/offer/list.md) | GET | `/open-apis/hire/v1/offers` | hire:offer<br>hire:offer:readonly |
| [创建 Offer](https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/delivery-process-management/offer/create.md) | POST | `/open-apis/hire/v1/offers` | hire:offer |
| [获取 Offer 详情](https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/delivery-process-management/offer/get.md) | GET | `/open-apis/hire/v1/offers/:offer_id` | hire:offer<br>hire:offer:low_sensitive_info:readonly<br>hire:offer:readonly |
| [更新 Offer 信息](https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/delivery-process-management/offer/update.md) | PUT | `/open-apis/hire/v1/offers/:offer_id` | hire:offer |
| [更新实习 Offer 入/离职状态](https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/delivery-process-management/offer/intern_offer_status.md) | POST | `/open-apis/hire/v1/offers/:offer_id/intern_offer_status` | hire:offer |
| [更新 Offer 状态](https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/delivery-process-management/offer/offer_status.md) | PATCH | `/open-apis/hire/v1/offers/:offer_id/offer_status` | hire:offer |
| [获取申请表模板列表](https://open.feishu.cn/document/hire-v1/portal_apply_schema/list.md) | GET | `/open-apis/hire/v1/portal_apply_schemas` | hire:site<br>hire:site:readonly |
| [获取面试满意度问卷列表](https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/delivery-process-management/interview/list-2.md) | GET | `/open-apis/hire/v1/questionnaires` | hire:questionnaire<br>hire:questionnaire:readonly |
| [注册内推账户](https://open.feishu.cn/document/hire-v1/referral_account/create.md) | POST | `/open-apis/hire/v1/referral_account` | hire:referral_account |
| [停用内推账户](https://open.feishu.cn/document/hire-v1/referral_account/deactivate.md) | POST | `/open-apis/hire/v1/referral_account/:referral_account_id/deactivate` | hire:referral_account |
| [全额提取内推账户余额](https://open.feishu.cn/document/hire-v1/referral_account/withdraw.md) | POST | `/open-apis/hire/v1/referral_account/:referral_account_id/withdraw` | hire:referral_account |
| [启用内推账户](https://open.feishu.cn/document/hire-v1/referral_account/enable.md) | POST | `/open-apis/hire/v1/referral_account/enable` | hire:referral_account |
| [查询内推账户](https://open.feishu.cn/document/hire-v1/referral_account/get_account_assets.md) | GET | `/open-apis/hire/v1/referral_account/get_account_assets` | hire:referral_account<br>hire:referral_account:readonly |
| [内推账户提现数据对账](https://open.feishu.cn/document/hire-v1/referral_account/reconciliation.md) | POST | `/open-apis/hire/v1/referral_account/reconciliation` | hire:referral_account |
| [获取内推官网下职位广告列表](https://open.feishu.cn/document/server-docs/hire-v1/get-candidates/referral/list.md) | GET | `/open-apis/hire/v1/referral_websites/job_posts` | hire:referral_website:readonly |
| [获取内推官网下职位广告详情](https://open.feishu.cn/document/server-docs/hire-v1/get-candidates/referral/get.md) | GET | `/open-apis/hire/v1/referral_websites/job_posts/:job_post_id` | hire:referral_website:readonly |
| [获取内推信息](https://open.feishu.cn/document/server-docs/hire-v1/get-candidates/referral/get_by_application.md) | GET | `/open-apis/hire/v1/referrals/get_by_application` | hire:referral<br>hire:referral:readonly |
| [查询人才内推信息](https://open.feishu.cn/document/hire-v1/get-candidates/referral/search.md) | POST | `/open-apis/hire/v1/referrals/search` | hire:referral<br>hire:referral:readonly |
| [获取信息登记表列表](https://open.feishu.cn/document/hire-v1/recruitment-related-configuration/application/list.md) | GET | `/open-apis/hire/v1/registration_schemas` | hire:talent<br>hire:talent:readonly |
| [获取简历来源列表](https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/resume_source/list.md) | GET | `/open-apis/hire/v1/resume_sources` | hire:talent<br>hire:talent:readonly |
| [获取角色列表](https://open.feishu.cn/document/server-docs/hire-v1/recruitment-related-configuration/auth/list.md) | GET | `/open-apis/hire/v1/roles` | hire:auth<br>hire:auth:readonly |
| [获取角色详情](https://open.feishu.cn/document/hire-v1/recruitment-related-configuration/auth/get.md) | GET | `/open-apis/hire/v1/roles/:role_id` | hire:auth<br>hire:auth:readonly |
| [获取项目列表](https://open.feishu.cn/document/server-docs/hire-v1/recruitment-related-configuration/subject/list.md) | GET | `/open-apis/hire/v1/subjects` | hire:subject:readonly |
| [加入/移除屏蔽名单](https://open.feishu.cn/document/hire-v1/candidate-management/talent/change_talent_block.md) | POST | `/open-apis/hire/v1/talent_blocklist/change_talent_block` | hire:talent_blocklist |
| [获取人才文件夹列表](https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/talent/list-2.md) | GET | `/open-apis/hire/v1/talent_folders` | hire:talent_folder<br>hire:talent_folder:readonly |
| [获取人才字段](https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/talent/query.md) | GET | `/open-apis/hire/v1/talent_objects/query` | hire:talent<br>hire:talent:readonly |
| [获取人才库列表](https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/talent_pool/search.md) | GET | `/open-apis/hire/v1/talent_pools/` | hire:talent_folder<br>hire:talent_folder:readonly |
| [批量加入/移除人才库中人才](https://open.feishu.cn/document/hire-v1/candidate-management/talent_pool/batch_change_talent_pool.md) | POST | `/open-apis/hire/v1/talent_pools/:talent_pool_id/batch_change_talent_pool` | hire:talent_folder |
| [将人才加入人才库](https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/talent_pool/move_talent.md) | POST | `/open-apis/hire/v1/talent_pools/:talent_pool_id/talent_relationship` | hire:talent_folder |
| [获取人才标签信息列表](https://open.feishu.cn/document/hire-v1/recruitment-related-configuration/application/list-2.md) | GET | `/open-apis/hire/v1/talent_tags` | hire:talent_tag<br>hire:talent_tag:readonly |
| [获取人才列表](https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/talent/list.md) | GET | `/open-apis/hire/v1/talents` | hire:talent<br>hire:talent:readonly |
| [获取人才信息](https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/talent/get.md) | GET | `/open-apis/hire/v1/talents/:talent_id` | hire:talent<br>hire:talent:readonly |
| [创建人才外部信息](https://open.feishu.cn/document/server-docs/hire-v1/get-candidates/import-external-system-information/create-5.md) | POST | `/open-apis/hire/v1/talents/:talent_id/external_info` | hire:talent |
| [更新人才外部信息](https://open.feishu.cn/document/server-docs/hire-v1/get-candidates/import-external-system-information/update.md) | PUT | `/open-apis/hire/v1/talents/:talent_id/external_info` | hire:talent |
| [更新人才在职状态](https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/talent/onboard_status.md) | POST | `/open-apis/hire/v1/talents/:talent_id/onboard_status` | hire:talent |
| [操作人才标签](https://open.feishu.cn/document/hire-v1/candidate-management/talent/tag.md) | POST | `/open-apis/hire/v1/talents/:talent_id/tag` | hire:talent |
| [将人才加入指定文件夹](https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/talent/add_to_folder.md) | POST | `/open-apis/hire/v1/talents/add_to_folder` | hire:talent<br>hire:talent_folder_association |
| [批量获取人才ID](https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/talent/batch_get_id.md) | POST | `/open-apis/hire/v1/talents/batch_get_id` | hire:talent<br>hire:talent:readonly |
| [创建人才](https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/talent/combined_create.md) | POST | `/open-apis/hire/v1/talents/combined_create` | hire:talent |
| [更新人才](https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/talent/combined_update.md) | POST | `/open-apis/hire/v1/talents/combined_update` | hire:talent |
| [将人才从指定文件夹移除](https://open.feishu.cn/document/hire-v1/candidate-management/talent/remove_to_folder.md) | POST | `/open-apis/hire/v1/talents/remove_to_folder` | hire:talent_folder_association |
| [获取终止投递原因](https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/delivery-process-management/application/list-2.md) | GET | `/open-apis/hire/v1/termination_reasons` | hire:application<br>hire:application:readonly |
| [获取笔试列表](https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/delivery-process-management/exam/search.md) | POST | `/open-apis/hire/v1/tests/search` | hire:exam<br>hire:exam:readonly |
| [批量获取待办事项](https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/recruitment-process-follow-up/list.md) | GET | `/open-apis/hire/v1/todos` | hire:todo:readonly |
| [获取三方协议](https://open.feishu.cn/document/hire-v1/candidate-management/delivery-process-management/tripartite_agreement/list.md) | GET | `/open-apis/hire/v1/tripartite_agreements` | hire:tripartite_agreement<br>hire:tripartite_agreement:readonly |
| [创建三方协议](https://open.feishu.cn/document/hire-v1/candidate-management/delivery-process-management/tripartite_agreement/create.md) | POST | `/open-apis/hire/v1/tripartite_agreements` | hire:tripartite_agreement |
| [删除三方协议](https://open.feishu.cn/document/hire-v1/candidate-management/delivery-process-management/tripartite_agreement/delete.md) | DELETE | `/open-apis/hire/v1/tripartite_agreements/:tripartite_agreement_id` | hire:tripartite_agreement |
| [更新三方协议](https://open.feishu.cn/document/hire-v1/candidate-management/delivery-process-management/tripartite_agreement/update.md) | PUT | `/open-apis/hire/v1/tripartite_agreements/:tripartite_agreement_id` | hire:tripartite_agreement |
| [获取用户角色列表](https://open.feishu.cn/document/server-docs/hire-v1/recruitment-related-configuration/auth/list-2.md) | GET | `/open-apis/hire/v1/user_roles` | hire:auth<br>hire:auth:readonly |
| [获取招聘官网列表](https://open.feishu.cn/document/server-docs/hire-v1/get-candidates/website/list.md) | GET | `/open-apis/hire/v1/websites` | hire:site<br>hire:site:readonly |
| [获取招聘官网推广渠道列表](https://open.feishu.cn/document/server-docs/hire-v1/get-candidates/website/list-3.md) | GET | `/open-apis/hire/v1/websites/:website_id/channels` | hire:site<br>hire:site:readonly |
| [新建招聘官网推广渠道](https://open.feishu.cn/document/server-docs/hire-v1/get-candidates/website/create-2.md) | POST | `/open-apis/hire/v1/websites/:website_id/channels` | hire:site |
| [删除招聘官网推广渠道](https://open.feishu.cn/document/server-docs/hire-v1/get-candidates/website/delete.md) | DELETE | `/open-apis/hire/v1/websites/:website_id/channels/:channel_id` | hire:site |
| [更新招聘官网推广渠道](https://open.feishu.cn/document/server-docs/hire-v1/get-candidates/website/update.md) | PUT | `/open-apis/hire/v1/websites/:website_id/channels/:channel_id` | hire:site |
| [根据简历附件创建招聘官网投递任务](https://open.feishu.cn/document/server-docs/hire-v1/get-candidates/website/create_by_attachment.md) | POST | `/open-apis/hire/v1/websites/:website_id/deliveries/create_by_attachment` | hire:site_application |
| [新建招聘官网投递](https://open.feishu.cn/document/server-docs/hire-v1/get-candidates/website/create_by_resume.md) | POST | `/open-apis/hire/v1/websites/:website_id/deliveries/create_by_resume` | hire:site_application |
| [获取招聘官网投递任务结果](https://open.feishu.cn/document/server-docs/hire-v1/get-candidates/website/get-2.md) | GET | `/open-apis/hire/v1/websites/:website_id/delivery_tasks/:delivery_task_id` | hire:site_application<br>hire:site_application:readonly |
| [获取招聘官网下的职位广告列表](https://open.feishu.cn/document/server-docs/hire-v1/get-candidates/website/list-2.md) | GET | `/open-apis/hire/v1/websites/:website_id/job_posts` | hire:site_job_post:readonly |
| [获取招聘官网下职位广告详情](https://open.feishu.cn/document/server-docs/hire-v1/get-candidates/website/get.md) | GET | `/open-apis/hire/v1/websites/:website_id/job_posts/:job_post_id` | hire:site_job_post:readonly |
| [搜索招聘官网下的职位广告列表](https://open.feishu.cn/document/server-docs/hire-v1/get-candidates/website/search.md) | POST | `/open-apis/hire/v1/websites/:website_id/job_posts/search` | hire:site_job_post:readonly |
| [新建招聘官网用户](https://open.feishu.cn/document/server-docs/hire-v1/get-candidates/website/create.md) | POST | `/open-apis/hire/v1/websites/:website_id/site_users` | hire:site |
| [批量获取面试评价详细信息（新版）](https://open.feishu.cn/document/hire-v1/candidate-management/delivery-process-management/interview/list-4.md) | GET | `/open-apis/hire/v2/interview_records` | hire:interview<br>hire:interview:readonly |
| [获取面试评价详细信息（新版）](https://open.feishu.cn/document/hire-v1/candidate-management/delivery-process-management/interview/get-3.md) | GET | `/open-apis/hire/v2/interview_records/:interview_record_id` | hire:interview<br>hire:interview:readonly |
| [获取人才详情](https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/talent/get-2.md) | GET | `/open-apis/hire/v2/talents/:talent_id` | hire:talent<br>hire:talent:readonly |

## 通讯录（68）

| 接口 | 方法 | 路径 | 权限 |
| --- | --- | --- | --- |
| [获取企业自定义用户字段](https://open.feishu.cn/document/server-docs/contact-v3/custom_attr/list.md) | GET | `/open-apis/contact/v3/custom_attrs` | contact:contact.base:readonly |
| [创建部门](https://open.feishu.cn/document/server-docs/contact-v3/department/create.md) | POST | `/open-apis/contact/v3/departments` | contact:contact |
| [删除部门](https://open.feishu.cn/document/server-docs/contact-v3/department/delete.md) | DELETE | `/open-apis/contact/v3/departments/:department_id` | contact:contact |
| [获取单个部门信息](https://open.feishu.cn/document/server-docs/contact-v3/department/get.md) | GET | `/open-apis/contact/v3/departments/:department_id` | contact:contact.base:readonly<br>contact:contact:access_as_app<br>contact:contact:readonly<br>contact:contact:readonly_as_app |
| [修改部门部分信息](https://open.feishu.cn/document/server-docs/contact-v3/department/patch.md) | PATCH | `/open-apis/contact/v3/departments/:department_id` | contact:contact |
| [更新部门所有信息](https://open.feishu.cn/document/server-docs/contact-v3/department/update.md) | PUT | `/open-apis/contact/v3/departments/:department_id` | contact:contact |
| [获取子部门列表](https://open.feishu.cn/document/server-docs/contact-v3/department/children.md) | GET | `/open-apis/contact/v3/departments/:department_id/children` | contact:contact.base:readonly<br>contact:contact:access_as_app<br>contact:contact:readonly<br>contact:contact:readonly_as_app<br>contact:department.organize:readonly |
| [更新部门 ID](https://open.feishu.cn/document/contact-v3/department/update_department_id.md) | PATCH | `/open-apis/contact/v3/departments/:department_id/update_department_id` | contact:contact:update_department_id |
| [批量获取部门信息](https://open.feishu.cn/document/contact-v3/department/batch.md) | GET | `/open-apis/contact/v3/departments/batch` | contact:contact.base:readonly |
| [获取父部门信息](https://open.feishu.cn/document/server-docs/contact-v3/department/parent.md) | GET | `/open-apis/contact/v3/departments/parent` | contact:contact.base:readonly<br>contact:contact:access_as_app<br>contact:contact:readonly<br>contact:contact:readonly_as_app<br>contact:department.organize:readonly |
| [搜索部门](https://open.feishu.cn/document/server-docs/contact-v3/department/search.md) | POST | `/open-apis/contact/v3/departments/search` | contact:contact.base:readonly<br>contact:contact:access_as_app<br>contact:contact:readonly_as_app<br>search:department:read |
| [部门群转为普通群](https://open.feishu.cn/document/server-docs/contact-v3/department/unbind_department_chat.md) | POST | `/open-apis/contact/v3/departments/unbind_department_chat` | contact:contact |
| [查询人员类型](https://open.feishu.cn/document/server-docs/contact-v3/employee_type_enum/list.md) | GET | `/open-apis/contact/v3/employee_type_enums` | contact:contact.base:readonly<br>contact:contact:access_as_app<br>contact:contact:readonly_as_app |
| [新增人员类型](https://open.feishu.cn/document/server-docs/contact-v3/employee_type_enum/create.md) | POST | `/open-apis/contact/v3/employee_type_enums` | contact:contact |
| [删除人员类型](https://open.feishu.cn/document/server-docs/contact-v3/employee_type_enum/delete.md) | DELETE | `/open-apis/contact/v3/employee_type_enums/:enum_id` | contact:contact |
| [更新人员类型](https://open.feishu.cn/document/server-docs/contact-v3/employee_type_enum/update.md) | PUT | `/open-apis/contact/v3/employee_type_enums/:enum_id` | contact:contact |
| [创建角色](https://open.feishu.cn/document/server-docs/contact-v3/functional_role/create.md) | POST | `/open-apis/contact/v3/functional_roles` | contact:functional_role |
| [删除角色](https://open.feishu.cn/document/server-docs/contact-v3/functional_role/delete.md) | DELETE | `/open-apis/contact/v3/functional_roles/:role_id` | contact:functional_role |
| [修改角色名称](https://open.feishu.cn/document/server-docs/contact-v3/functional_role/update.md) | PUT | `/open-apis/contact/v3/functional_roles/:role_id` | contact:functional_role |
| [查询角色下的所有成员信息](https://open.feishu.cn/document/server-docs/contact-v3/functional_role-member/list.md) | GET | `/open-apis/contact/v3/functional_roles/:role_id/members` | contact:functional_role<br>contact:functional_role:readonly |
| [查询角色下某个成员的管理范围](https://open.feishu.cn/document/server-docs/contact-v3/functional_role-member/get.md) | GET | `/open-apis/contact/v3/functional_roles/:role_id/members/:member_id` | contact:functional_role<br>contact:functional_role:readonly |
| [批量添加角色成员](https://open.feishu.cn/document/server-docs/contact-v3/functional_role-member/batch_create.md) | POST | `/open-apis/contact/v3/functional_roles/:role_id/members/batch_create` | contact:functional_role |
| [删除角色下的成员](https://open.feishu.cn/document/server-docs/contact-v3/functional_role-member/batch_delete.md) | PATCH | `/open-apis/contact/v3/functional_roles/:role_id/members/batch_delete` | contact:functional_role |
| [批量设置角色成员管理范围](https://open.feishu.cn/document/server-docs/contact-v3/functional_role-member/scopes.md) | PATCH | `/open-apis/contact/v3/functional_roles/:role_id/members/scopes` | contact:functional_role |
| [创建用户组](https://open.feishu.cn/document/server-docs/contact-v3/group/create.md) | POST | `/open-apis/contact/v3/group` | contact:group |
| [删除用户组](https://open.feishu.cn/document/server-docs/contact-v3/group/delete.md) | DELETE | `/open-apis/contact/v3/group/:group_id` | contact:group |
| [查询指定用户组](https://open.feishu.cn/document/server-docs/contact-v3/group/get.md) | GET | `/open-apis/contact/v3/group/:group_id` | contact:group:readonly |
| [更新用户组](https://open.feishu.cn/document/server-docs/contact-v3/group/patch.md) | PATCH | `/open-apis/contact/v3/group/:group_id` | contact:group |
| [添加用户组成员](https://open.feishu.cn/document/server-docs/contact-v3/group-member/add.md) | POST | `/open-apis/contact/v3/group/:group_id/member/add` | contact:group |
| [批量添加用户组成员](https://open.feishu.cn/document/server-docs/contact-v3/group-member/batch_add.md) | POST | `/open-apis/contact/v3/group/:group_id/member/batch_add` | contact:group |
| [批量移除用户组成员](https://open.feishu.cn/document/server-docs/contact-v3/group-member/batch_remove.md) | POST | `/open-apis/contact/v3/group/:group_id/member/batch_remove` | contact:group |
| [移除用户组成员](https://open.feishu.cn/document/server-docs/contact-v3/group-member/remove.md) | POST | `/open-apis/contact/v3/group/:group_id/member/remove` | contact:group |
| [查询用户组成员列表](https://open.feishu.cn/document/server-docs/contact-v3/group-member/simplelist.md) | GET | `/open-apis/contact/v3/group/:group_id/member/simplelist` | contact:group:readonly |
| [查询用户所属用户组](https://open.feishu.cn/document/server-docs/contact-v3/group/member_belong.md) | GET | `/open-apis/contact/v3/group/member_belong` | contact:group:readonly |
| [查询用户组列表](https://open.feishu.cn/document/server-docs/contact-v3/group/simplelist.md) | GET | `/open-apis/contact/v3/group/simplelist` | contact:group:readonly |
| [获取租户序列列表](https://open.feishu.cn/document/server-docs/contact-v3/job_family/list.md) | GET | `/open-apis/contact/v3/job_families` | contact:contact:readonly_as_app<br>contact:job_family<br>contact:job_family:readonly |
| [创建序列](https://open.feishu.cn/document/server-docs/contact-v3/job_family/create.md) | POST | `/open-apis/contact/v3/job_families` | contact:contact<br>contact:job_family |
| [删除序列](https://open.feishu.cn/document/server-docs/contact-v3/job_family/delete.md) | DELETE | `/open-apis/contact/v3/job_families/:job_family_id` | contact:contact<br>contact:job_family |
| [获取单个序列信息](https://open.feishu.cn/document/server-docs/contact-v3/job_family/get.md) | GET | `/open-apis/contact/v3/job_families/:job_family_id` | contact:contact:readonly_as_app<br>contact:job_family<br>contact:job_family:readonly |
| [更新序列](https://open.feishu.cn/document/server-docs/contact-v3/job_family/update.md) | PUT | `/open-apis/contact/v3/job_families/:job_family_id` | contact:contact<br>contact:job_family |
| [获取租户职级列表](https://open.feishu.cn/document/server-docs/contact-v3/job_level/list.md) | GET | `/open-apis/contact/v3/job_levels` | contact:contact:readonly_as_app<br>contact:job_level<br>contact:job_level:readonly |
| [创建职级](https://open.feishu.cn/document/server-docs/contact-v3/job_level/create.md) | POST | `/open-apis/contact/v3/job_levels` | contact:contact<br>contact:job_level |
| [删除职级](https://open.feishu.cn/document/server-docs/contact-v3/job_level/delete.md) | DELETE | `/open-apis/contact/v3/job_levels/:job_level_id` | contact:contact<br>contact:job_level |
| [获取单个职级信息](https://open.feishu.cn/document/server-docs/contact-v3/job_level/get.md) | GET | `/open-apis/contact/v3/job_levels/:job_level_id` | contact:contact:readonly_as_app<br>contact:job_level<br>contact:job_level:readonly |
| [更新职级](https://open.feishu.cn/document/server-docs/contact-v3/job_level/update.md) | PUT | `/open-apis/contact/v3/job_levels/:job_level_id` | contact:contact<br>contact:job_level |
| [获取租户职务列表](https://open.feishu.cn/document/contact-v3/job_title/list.md) | GET | `/open-apis/contact/v3/job_titles` | contact:contact:access_as_user<br>contact:contact:readonly_as_app<br>contact:job_title:readonly |
| [获取单个职务信息](https://open.feishu.cn/document/contact-v3/job_title/get.md) | GET | `/open-apis/contact/v3/job_titles/:job_title_id` | contact:contact:access_as_user<br>contact:contact:readonly_as_app<br>contact:job_title:readonly |
| [获取通讯录授权范围](https://open.feishu.cn/document/server-docs/contact-v3/scope/list.md) | GET | `/open-apis/contact/v3/scopes` | contact:contact.base:readonly<br>contact:contact:access_as_app<br>contact:contact:readonly_as_app |
| [获取单位列表](https://open.feishu.cn/document/server-docs/contact-v3/unit/list.md) | GET | `/open-apis/contact/v3/unit` | contact:unit:readonly |
| [创建单位](https://open.feishu.cn/document/server-docs/contact-v3/unit/create.md) | POST | `/open-apis/contact/v3/unit` | contact:unit |
| [删除单位](https://open.feishu.cn/document/server-docs/contact-v3/unit/delete.md) | DELETE | `/open-apis/contact/v3/unit/:unit_id` | contact:unit |
| [获取单位信息](https://open.feishu.cn/document/server-docs/contact-v3/unit/get.md) | GET | `/open-apis/contact/v3/unit/:unit_id` | contact:unit:readonly |
| [修改单位信息](https://open.feishu.cn/document/server-docs/contact-v3/unit/patch.md) | PATCH | `/open-apis/contact/v3/unit/:unit_id` | contact:unit |
| [建立部门与单位的绑定关系](https://open.feishu.cn/document/server-docs/contact-v3/unit/bind_department.md) | POST | `/open-apis/contact/v3/unit/bind_department` | contact:unit |
| [获取单位绑定的部门列表](https://open.feishu.cn/document/server-docs/contact-v3/unit/list_department.md) | GET | `/open-apis/contact/v3/unit/list_department` | contact:unit:readonly |
| [解除部门与单位的绑定关系](https://open.feishu.cn/document/server-docs/contact-v3/unit/unbind_department.md) | POST | `/open-apis/contact/v3/unit/unbind_department` | contact:unit |
| [创建用户](https://open.feishu.cn/document/server-docs/contact-v3/user/create.md) | POST | `/open-apis/contact/v3/users` | contact:contact |
| [删除用户](https://open.feishu.cn/document/server-docs/contact-v3/user/delete.md) | DELETE | `/open-apis/contact/v3/users/:user_id` | contact:contact |
| [获取单个用户信息](https://open.feishu.cn/document/server-docs/contact-v3/user/get.md) | GET | `/open-apis/contact/v3/users/:user_id` | contact:contact.base:readonly<br>contact:contact:access_as_app<br>contact:contact:readonly<br>contact:contact:readonly_as_app |
| [修改用户部分信息](https://open.feishu.cn/document/server-docs/contact-v3/user/patch.md) | PATCH | `/open-apis/contact/v3/users/:user_id` | contact:contact<br>contact:user.base |
| [恢复已删除用户](https://open.feishu.cn/document/server-docs/contact-v3/user/resurrect.md) | POST | `/open-apis/contact/v3/users/:user_id/resurrect` | contact:contact |
| [更新用户 ID](https://open.feishu.cn/document/contact-v3/user/update_user_id.md) | PATCH | `/open-apis/contact/v3/users/:user_id/update_user_id` | contact:contact:update_user_id |
| [批量获取用户信息](https://open.feishu.cn/document/contact-v3/user/batch.md) | GET | `/open-apis/contact/v3/users/batch` | contact:contact.base:readonly |
| [通过手机号或邮箱获取用户 ID](https://open.feishu.cn/document/server-docs/contact-v3/user/batch_get_id.md) | POST | `/open-apis/contact/v3/users/batch_get_id` | contact:user.id:readonly |
| [获取部门直属用户列表](https://open.feishu.cn/document/server-docs/contact-v3/user/find_by_department.md) | GET | `/open-apis/contact/v3/users/find_by_department` | contact:contact.base:readonly<br>contact:contact:access_as_app<br>contact:contact:readonly<br>contact:contact:readonly_as_app<br>contact:department.organize:readonly |
| [获取租户工作城市列表](https://open.feishu.cn/document/contact-v3/work_city/list.md) | GET | `/open-apis/contact/v3/work_cities` | contact:contact:access_as_user<br>contact:contact:readonly_as_app<br>contact:work_city:readonly |
| [获取单个工作城市信息](https://open.feishu.cn/document/contact-v3/work_city/get.md) | GET | `/open-apis/contact/v3/work_cities/:work_city_id` | contact:contact:access_as_user<br>contact:contact:readonly_as_app<br>contact:work_city:readonly |
| [搜索用户](https://open.feishu.cn/document/server-docs/contact-v3/user/search-users.md) | GET | `/open-apis/search/v1/user` | contact:user:search |

## 邮箱（67）

| 接口 | 方法 | 路径 | 权限 |
| --- | --- | --- | --- |
| [批量获取邮件组](https://open.feishu.cn/document/server-docs/mail-v1/mail-group/mailgroup/list.md) | GET | `/open-apis/mail/v1/mailgroups` | mail:mailgroup<br>mail:mailgroup:readonly |
| [创建邮件组](https://open.feishu.cn/document/server-docs/mail-v1/mail-group/mailgroup/create.md) | POST | `/open-apis/mail/v1/mailgroups` | mail:mailgroup |
| [删除邮件组](https://open.feishu.cn/document/server-docs/mail-v1/mail-group/mailgroup/delete.md) | DELETE | `/open-apis/mail/v1/mailgroups/:mailgroup_id` | mail:mailgroup |
| [查询指定邮件组](https://open.feishu.cn/document/server-docs/mail-v1/mail-group/mailgroup/get.md) | GET | `/open-apis/mail/v1/mailgroups/:mailgroup_id` | mail:mailgroup<br>mail:mailgroup:readonly |
| [修改邮件组部分信息](https://open.feishu.cn/document/server-docs/mail-v1/mail-group/mailgroup/patch.md) | PATCH | `/open-apis/mail/v1/mailgroups/:mailgroup_id` | mail:mailgroup |
| [修改邮件组全部信息](https://open.feishu.cn/document/server-docs/mail-v1/mail-group/mailgroup/update.md) | PUT | `/open-apis/mail/v1/mailgroups/:mailgroup_id` | mail:mailgroup |
| [获取邮件组所有别名](https://open.feishu.cn/document/server-docs/mail-v1/mail-group/mailgroup-alias/list.md) | GET | `/open-apis/mail/v1/mailgroups/:mailgroup_id/aliases` | mail:mailgroup<br>mail:mailgroup:readonly |
| [创建邮件组别名](https://open.feishu.cn/document/server-docs/mail-v1/mail-group/mailgroup-alias/create.md) | POST | `/open-apis/mail/v1/mailgroups/:mailgroup_id/aliases` | mail:mailgroup |
| [删除邮件组别名](https://open.feishu.cn/document/server-docs/mail-v1/mail-group/mailgroup-alias/delete.md) | DELETE | `/open-apis/mail/v1/mailgroups/:mailgroup_id/aliases/:alias_id` | mail:mailgroup |
| [批量获取邮件组管理员](https://open.feishu.cn/document/server-docs/mail-v1/mail-group/mailgroup-manager/list.md) | GET | `/open-apis/mail/v1/mailgroups/:mailgroup_id/managers` | mail:mailgroup<br>mail:mailgroup:readonly |
| [批量创建邮件组管理员](https://open.feishu.cn/document/server-docs/mail-v1/mail-group/mailgroup-manager/batch_create.md) | POST | `/open-apis/mail/v1/mailgroups/:mailgroup_id/managers/batch_create` | mail:mailgroup |
| [批量删除邮件组管理员](https://open.feishu.cn/document/server-docs/mail-v1/mail-group/mailgroup-manager/batch_delete.md) | POST | `/open-apis/mail/v1/mailgroups/:mailgroup_id/managers/batch_delete` | mail:mailgroup |
| [获取所有邮件组成员](https://open.feishu.cn/document/server-docs/mail-v1/mail-group/mailgroup-member/list.md) | GET | `/open-apis/mail/v1/mailgroups/:mailgroup_id/members` | mail:mailgroup<br>mail:mailgroup:readonly |
| [创建邮件组成员](https://open.feishu.cn/document/server-docs/mail-v1/mail-group/mailgroup-member/create.md) | POST | `/open-apis/mail/v1/mailgroups/:mailgroup_id/members` | mail:mailgroup |
| [删除邮件组成员](https://open.feishu.cn/document/server-docs/mail-v1/mail-group/mailgroup-member/delete.md) | DELETE | `/open-apis/mail/v1/mailgroups/:mailgroup_id/members/:member_id` | mail:mailgroup |
| [查询指定邮件组成员](https://open.feishu.cn/document/server-docs/mail-v1/mail-group/mailgroup-member/get.md) | GET | `/open-apis/mail/v1/mailgroups/:mailgroup_id/members/:member_id` | mail:mailgroup<br>mail:mailgroup:readonly |
| [批量创建邮件组成员](https://open.feishu.cn/document/server-docs/mail-v1/mail-group/mailgroup-member/batch_create.md) | POST | `/open-apis/mail/v1/mailgroups/:mailgroup_id/members/batch_create` | mail:mailgroup |
| [批量删除邮件组成员](https://open.feishu.cn/document/server-docs/mail-v1/mail-group/mailgroup-member/batch_delete.md) | DELETE | `/open-apis/mail/v1/mailgroups/:mailgroup_id/members/batch_delete` | mail:mailgroup |
| [批量获取邮件组权限成员](https://open.feishu.cn/document/server-docs/mail-v1/mail-group/mailgroup-permission_member/list.md) | GET | `/open-apis/mail/v1/mailgroups/:mailgroup_id/permission_members` | mail:mailgroup<br>mail:mailgroup:readonly |
| [创建邮件组权限成员](https://open.feishu.cn/document/server-docs/mail-v1/mail-group/mailgroup-permission_member/create.md) | POST | `/open-apis/mail/v1/mailgroups/:mailgroup_id/permission_members` | mail:mailgroup |
| [删除邮件组权限成员](https://open.feishu.cn/document/server-docs/mail-v1/mail-group/mailgroup-permission_member/delete.md) | DELETE | `/open-apis/mail/v1/mailgroups/:mailgroup_id/permission_members/:permission_member_id` | mail:mailgroup |
| [获取邮件组权限成员](https://open.feishu.cn/document/server-docs/mail-v1/mail-group/mailgroup-permission_member/get.md) | GET | `/open-apis/mail/v1/mailgroups/:mailgroup_id/permission_members/:permission_member_id` | mail:mailgroup<br>mail:mailgroup:readonly |
| [批量创建邮件组权限成员](https://open.feishu.cn/document/server-docs/mail-v1/mail-group/mailgroup-permission_member/batch_create.md) | POST | `/open-apis/mail/v1/mailgroups/:mailgroup_id/permission_members/batch_create` | mail:mailgroup |
| [批量删除邮件组权限成员](https://open.feishu.cn/document/server-docs/mail-v1/mail-group/mailgroup-permission_member/batch_delete.md) | DELETE | `/open-apis/mail/v1/mailgroups/:mailgroup_id/permission_members/batch_delete` | mail:mailgroup |
| [查询所有公共邮箱](https://open.feishu.cn/document/server-docs/mail-v1/public-mailbox/public_mailbox/list.md) | GET | `/open-apis/mail/v1/public_mailboxes` | mail:public_mailbox<br>mail:public_mailbox:readonly |
| [创建公共邮箱](https://open.feishu.cn/document/server-docs/mail-v1/public-mailbox/public_mailbox/create.md) | POST | `/open-apis/mail/v1/public_mailboxes` | mail:public_mailbox |
| [永久删除公共邮箱](https://open.feishu.cn/document/server-docs/mail-v1/public-mailbox/public_mailbox/delete.md) | DELETE | `/open-apis/mail/v1/public_mailboxes/:public_mailbox_id` | mail:public_mailbox |
| [查询指定公共邮箱](https://open.feishu.cn/document/server-docs/mail-v1/public-mailbox/public_mailbox/get.md) | GET | `/open-apis/mail/v1/public_mailboxes/:public_mailbox_id` | mail:public_mailbox<br>mail:public_mailbox:readonly |
| [修改公共邮箱部分信息](https://open.feishu.cn/document/server-docs/mail-v1/public-mailbox/public_mailbox/patch.md) | PATCH | `/open-apis/mail/v1/public_mailboxes/:public_mailbox_id` | mail:public_mailbox |
| [修改公共邮箱全部信息](https://open.feishu.cn/document/server-docs/mail-v1/public-mailbox/public_mailbox/update.md) | PUT | `/open-apis/mail/v1/public_mailboxes/:public_mailbox_id` | mail:public_mailbox |
| [查询公共邮箱的所有别名](https://open.feishu.cn/document/server-docs/mail-v1/public-mailbox/public_mailbox-alias/list.md) | GET | `/open-apis/mail/v1/public_mailboxes/:public_mailbox_id/aliases` | mail:public_mailbox<br>mail:public_mailbox:readonly |
| [创建公共邮箱别名](https://open.feishu.cn/document/server-docs/mail-v1/public-mailbox/public_mailbox-alias/create.md) | POST | `/open-apis/mail/v1/public_mailboxes/:public_mailbox_id/aliases` | mail:public_mailbox |
| [删除公共邮箱别名](https://open.feishu.cn/document/server-docs/mail-v1/public-mailbox/public_mailbox-alias/delete.md) | DELETE | `/open-apis/mail/v1/public_mailboxes/:public_mailbox_id/aliases/:alias_id` | mail:public_mailbox |
| [查询所有公共邮箱成员信息](https://open.feishu.cn/document/server-docs/mail-v1/public-mailbox/public_mailbox-member/list.md) | GET | `/open-apis/mail/v1/public_mailboxes/:public_mailbox_id/members` | mail:public_mailbox<br>mail:public_mailbox:readonly |
| [添加公共邮箱成员](https://open.feishu.cn/document/server-docs/mail-v1/public-mailbox/public_mailbox-member/create.md) | POST | `/open-apis/mail/v1/public_mailboxes/:public_mailbox_id/members` | mail:public_mailbox |
| [删除公共邮箱单个成员](https://open.feishu.cn/document/server-docs/mail-v1/public-mailbox/public_mailbox-member/delete.md) | DELETE | `/open-apis/mail/v1/public_mailboxes/:public_mailbox_id/members/:member_id` | mail:public_mailbox |
| [查询指定公共邮箱成员信息](https://open.feishu.cn/document/server-docs/mail-v1/public-mailbox/public_mailbox-member/get.md) | GET | `/open-apis/mail/v1/public_mailboxes/:public_mailbox_id/members/:member_id` | mail:public_mailbox<br>mail:public_mailbox:readonly |
| [批量添加公共邮箱成员](https://open.feishu.cn/document/server-docs/mail-v1/public-mailbox/public_mailbox-member/batch_create.md) | POST | `/open-apis/mail/v1/public_mailboxes/:public_mailbox_id/members/batch_create` | mail:public_mailbox |
| [批量删除公共邮箱成员](https://open.feishu.cn/document/server-docs/mail-v1/public-mailbox/public_mailbox-member/batch_delete.md) | DELETE | `/open-apis/mail/v1/public_mailboxes/:public_mailbox_id/members/batch_delete` | mail:public_mailbox |
| [删除公共邮箱所有成员](https://open.feishu.cn/document/server-docs/mail-v1/public-mailbox/public_mailbox-member/clear.md) | POST | `/open-apis/mail/v1/public_mailboxes/:public_mailbox_id/members/clear` | mail:public_mailbox |
| [将公共邮箱移至回收站](https://open.feishu.cn/document/mail-v1/public-mailbox/public_mailbox/remove_to_recycle_bin.md) | DELETE | `/open-apis/mail/v1/public_mailboxes/:public_mailbox_id/remove_to_recycle_bin` | mail:public_mailbox |
| [从回收站删除用户邮箱地址](https://open.feishu.cn/document/server-docs/mail-v1/user_mailbox-alias/delete.md) | DELETE | `/open-apis/mail/v1/user_mailboxes/:user_mailbox_id` | mail:user_mailbox |
| [获取用户邮箱所有别名](https://open.feishu.cn/document/server-docs/mail-v1/user_mailbox-alias/list.md) | GET | `/open-apis/mail/v1/user_mailboxes/:user_mailbox_id/aliases` | mail:user_mailbox<br>mail:user_mailbox:readonly |
| [创建用户邮箱别名](https://open.feishu.cn/document/server-docs/mail-v1/user_mailbox-alias/create.md) | POST | `/open-apis/mail/v1/user_mailboxes/:user_mailbox_id/aliases` | mail:user_mailbox |
| [删除用户邮箱别名](https://open.feishu.cn/document/server-docs/mail-v1/user_mailbox-alias/delete-2.md) | DELETE | `/open-apis/mail/v1/user_mailboxes/:user_mailbox_id/aliases/:alias_id` | mail:user_mailbox |
| [订阅事件](https://open.feishu.cn/document/mail-v1/user_mailbox-event/subscribe.md) | POST | `/open-apis/mail/v1/user_mailboxes/:user_mailbox_id/event/subscribe` | mail:event |
| [获取订阅状态](https://open.feishu.cn/document/mail-v1/user_mailbox-event/subscription.md) | GET | `/open-apis/mail/v1/user_mailboxes/:user_mailbox_id/event/subscription` | mail:event |
| [取消订阅](https://open.feishu.cn/document/mail-v1/user_mailbox-event/unsubscribe.md) | POST | `/open-apis/mail/v1/user_mailboxes/:user_mailbox_id/event/unsubscribe` | mail:event |
| [列出邮箱文件夹](https://open.feishu.cn/document/mail-v1/user_mailbox-folder/list.md) | GET | `/open-apis/mail/v1/user_mailboxes/:user_mailbox_id/folders` | mail:user_mailbox.folder:read<br>mail:user_mailbox.folder:write |
| [创建邮箱文件夹](https://open.feishu.cn/document/mail-v1/user_mailbox-folder/create.md) | POST | `/open-apis/mail/v1/user_mailboxes/:user_mailbox_id/folders` | mail:user_mailbox.folder:write |
| [删除邮箱文件夹](https://open.feishu.cn/document/mail-v1/user_mailbox-folder/delete.md) | DELETE | `/open-apis/mail/v1/user_mailboxes/:user_mailbox_id/folders/:folder_id` | mail:user_mailbox.folder:write |
| [修改邮箱文件夹](https://open.feishu.cn/document/mail-v1/user_mailbox-folder/patch.md) | PATCH | `/open-apis/mail/v1/user_mailboxes/:user_mailbox_id/folders/:folder_id` | mail:user_mailbox.folder:write |
| [列出邮箱联系人](https://open.feishu.cn/document/mail-v1/user_mailbox-mail_contact/list.md) | GET | `/open-apis/mail/v1/user_mailboxes/:user_mailbox_id/mail_contacts` | mail:user_mailbox.mail_contact:read<br>mail:user_mailbox.mail_contact:write |
| [创建邮箱联系人](https://open.feishu.cn/document/mail-v1/user_mailbox-mail_contact/create.md) | POST | `/open-apis/mail/v1/user_mailboxes/:user_mailbox_id/mail_contacts` | mail:user_mailbox.mail_contact:write |
| [删除邮箱联系人](https://open.feishu.cn/document/mail-v1/user_mailbox-mail_contact/delete.md) | DELETE | `/open-apis/mail/v1/user_mailboxes/:user_mailbox_id/mail_contacts/:mail_contact_id` | mail:user_mailbox.mail_contact:write |
| [修改邮箱联系人信息](https://open.feishu.cn/document/mail-v1/user_mailbox-mail_contact/patch.md) | PATCH | `/open-apis/mail/v1/user_mailboxes/:user_mailbox_id/mail_contacts/:mail_contact_id` | mail:user_mailbox.mail_contact:write |
| [列出邮件](https://open.feishu.cn/document/mail-v1/user_mailbox-message/list.md) | GET | `/open-apis/mail/v1/user_mailboxes/:user_mailbox_id/messages` | mail:user_mailbox.message:readonly |
| [获取邮件详情](https://open.feishu.cn/document/mail-v1/user_mailbox-message/get.md) | GET | `/open-apis/mail/v1/user_mailboxes/:user_mailbox_id/messages/:message_id` | mail:user_mailbox.message:readonly |
| [获取附件下载链接](https://open.feishu.cn/document/mail-v1/user_mailbox-message/user_mailbox-message-attachment/download_url.md) | GET | `/open-apis/mail/v1/user_mailboxes/:user_mailbox_id/messages/:message_id/attachments/download_url` | mail:user_mailbox.message.body:read |
| [获取邮件卡片的邮件列表](https://open.feishu.cn/document/mail-v1/user_mailbox-message/get_by_card.md) | GET | `/open-apis/mail/v1/user_mailboxes/:user_mailbox_id/messages/get_by_card` | mail:user_mailbox.message:readonly |
| [发送邮件](https://open.feishu.cn/document/server-docs/mail-v1/user_mailbox-message/send.md) | POST | `/open-apis/mail/v1/user_mailboxes/:user_mailbox_id/messages/send` | mail:user_mailbox.message:send |
| [列出收信规则](https://open.feishu.cn/document/mail-v1/user_mailbox-rule/list.md) | GET | `/open-apis/mail/v1/user_mailboxes/:user_mailbox_id/rules` | mail:user_mailbox.rule:read<br>mail:user_mailbox.rule:write |
| [创建收信规则](https://open.feishu.cn/document/mail-v1/user_mailbox-rule/create.md) | POST | `/open-apis/mail/v1/user_mailboxes/:user_mailbox_id/rules` | mail:user_mailbox.rule:write |
| [删除收信规则](https://open.feishu.cn/document/mail-v1/user_mailbox-rule/delete.md) | DELETE | `/open-apis/mail/v1/user_mailboxes/:user_mailbox_id/rules/:rule_id` | mail:user_mailbox.rule:write |
| [更新收信规则](https://open.feishu.cn/document/mail-v1/user_mailbox-rule/update.md) | PUT | `/open-apis/mail/v1/user_mailboxes/:user_mailbox_id/rules/:rule_id` | mail:user_mailbox.rule:write |
| [对收信规则进行排序](https://open.feishu.cn/document/mail-v1/user_mailbox-rule/reorder.md) | POST | `/open-apis/mail/v1/user_mailboxes/:user_mailbox_id/rules/reorder` | mail:user_mailbox.rule:write |
| [查询邮箱地址状态](https://open.feishu.cn/document/server-docs/mail-v1/user/query.md) | POST | `/open-apis/mail/v1/users/query` | mail:user_mailbox |

## 视频会议（52）

| 接口 | 方法 | 路径 | 权限 |
| --- | --- | --- | --- |
| [获取告警记录](https://open.feishu.cn/document/server-docs/vc-v1/alert/list.md) | GET | `/open-apis/vc/v1/alerts` | vc:alert:readonly |
| [查询导出任务结果](https://open.feishu.cn/document/server-docs/vc-v1/export/get.md) | GET | `/open-apis/vc/v1/exports/:task_id` | vc:export |
| [下载导出文件](https://open.feishu.cn/document/server-docs/vc-v1/export/download.md) | GET | `/open-apis/vc/v1/exports/download` | vc:export |
| [导出会议明细](https://open.feishu.cn/document/server-docs/vc-v1/export/meeting_list.md) | POST | `/open-apis/vc/v1/exports/meeting_list` | vc:export |
| [导出参会人明细](https://open.feishu.cn/document/server-docs/vc-v1/export/participant_list.md) | POST | `/open-apis/vc/v1/exports/participant_list` | vc:export |
| [导出参会人会议质量数据](https://open.feishu.cn/document/server-docs/vc-v1/export/participant_quality_list.md) | POST | `/open-apis/vc/v1/exports/participant_quality_list` | vc:export |
| [导出会议室预定数据](https://open.feishu.cn/document/server-docs/vc-v1/export/resource_reservation_list.md) | POST | `/open-apis/vc/v1/exports/resource_reservation_list` | vc:export |
| [查询会议明细](https://open.feishu.cn/document/server-docs/vc-v1/meeting-room-data/get.md) | GET | `/open-apis/vc/v1/meeting_list` | vc:room:readonly<br>vc:rooms.room.detailinfo:read |
| [获取会议详情](https://open.feishu.cn/document/server-docs/vc-v1/meeting/get.md) | GET | `/open-apis/vc/v1/meetings/:meeting_id` | vc:meeting.meetingevent:read<br>vc:meeting:readonly |
| [结束会议](https://open.feishu.cn/document/server-docs/vc-v1/meeting/end.md) | PATCH | `/open-apis/vc/v1/meetings/:meeting_id/end` | vc:meeting |
| [邀请参会人](https://open.feishu.cn/document/server-docs/vc-v1/meeting/invite.md) | PATCH | `/open-apis/vc/v1/meetings/:meeting_id/invite` | vc:meeting |
| [移除参会人](https://open.feishu.cn/document/server-docs/vc-v1/meeting/kickout.md) | POST | `/open-apis/vc/v1/meetings/:meeting_id/kickout` | vc:meeting |
| [获取录制文件](https://open.feishu.cn/document/server-docs/vc-v1/meeting-recording/get.md) | GET | `/open-apis/vc/v1/meetings/:meeting_id/recording` | vc:record:readonly |
| [授权录制文件](https://open.feishu.cn/document/server-docs/vc-v1/meeting-recording/set_permission.md) | PATCH | `/open-apis/vc/v1/meetings/:meeting_id/recording/set_permission` | vc:record |
| [开始录制](https://open.feishu.cn/document/server-docs/vc-v1/meeting-recording/start.md) | PATCH | `/open-apis/vc/v1/meetings/:meeting_id/recording/start` | vc:record |
| [停止录制](https://open.feishu.cn/document/server-docs/vc-v1/meeting-recording/stop.md) | PATCH | `/open-apis/vc/v1/meetings/:meeting_id/recording/stop` | vc:record |
| [设置主持人](https://open.feishu.cn/document/server-docs/vc-v1/meeting/set_host.md) | PATCH | `/open-apis/vc/v1/meetings/:meeting_id/set_host` | vc:meeting |
| [获取与会议号关联的会议列表](https://open.feishu.cn/document/server-docs/vc-v1/meeting/list_by_no.md) | GET | `/open-apis/vc/v1/meetings/list_by_no` | vc:meeting.meetingid:read<br>vc:meeting:readonly |
| [查询参会人明细](https://open.feishu.cn/document/server-docs/vc-v1/meeting-room-data/get-2.md) | GET | `/open-apis/vc/v1/participant_list` | vc:room:readonly<br>vc:rooms.room.detailinfo:read |
| [查询参会人会议质量数据](https://open.feishu.cn/document/server-docs/vc-v1/meeting-room-data/get-3.md) | GET | `/open-apis/vc/v1/participant_quality_list` | vc:room:readonly |
| [获取会议报告](https://open.feishu.cn/document/server-docs/vc-v1/report/get_daily.md) | GET | `/open-apis/vc/v1/reports/get_daily` | vc:report:readonly |
| [获取 Top 用户列表](https://open.feishu.cn/document/server-docs/vc-v1/report/get_top_user.md) | GET | `/open-apis/vc/v1/reports/get_top_user` | vc:report:readonly |
| [更新会议室预定限制](https://open.feishu.cn/document/server-docs/vc-v1/scope_config/patch.md) | PATCH | `/open-apis/vc/v1/reserve_configs/:reserve_config_id` | vc:room |
| [查询会议室预定管理员](https://open.feishu.cn/document/server-docs/vc-v1/scope_config/get-3.md) | GET | `/open-apis/vc/v1/reserve_configs/:reserve_config_id/admin` | vc:room<br>vc:room:readonly |
| [更新会议室预定管理员](https://open.feishu.cn/document/server-docs/vc-v1/scope_config/patch-3.md) | PATCH | `/open-apis/vc/v1/reserve_configs/:reserve_config_id/admin` | vc:room |
| [查询禁用状态变更通知](https://open.feishu.cn/document/server-docs/vc-v1/scope_config/get-4.md) | GET | `/open-apis/vc/v1/reserve_configs/:reserve_config_id/disable_inform` | vc:room<br>vc:room:readonly |
| [更新禁用状态变更通知](https://open.feishu.cn/document/server-docs/vc-v1/scope_config/patch-4.md) | PATCH | `/open-apis/vc/v1/reserve_configs/:reserve_config_id/disable_inform` | vc:room |
| [查询会议室预定表单](https://open.feishu.cn/document/server-docs/vc-v1/scope_config/get-2.md) | GET | `/open-apis/vc/v1/reserve_configs/:reserve_config_id/form` | vc:room<br>vc:room:readonly |
| [更新会议室预定表单](https://open.feishu.cn/document/server-docs/vc-v1/scope_config/patch-2.md) | PATCH | `/open-apis/vc/v1/reserve_configs/:reserve_config_id/form` | vc:room |
| [查询会议室预定限制](https://open.feishu.cn/document/server-docs/vc-v1/scope_config/reserve_scope.md) | GET | `/open-apis/vc/v1/reserve_configs/reserve_scope` | vc:room<br>vc:room:readonly |
| [删除预约](https://open.feishu.cn/document/server-docs/vc-v1/reserve/delete.md) | DELETE | `/open-apis/vc/v1/reserves/:reserve_id` | vc:reserve |
| [获取预约](https://open.feishu.cn/document/server-docs/vc-v1/reserve/get.md) | GET | `/open-apis/vc/v1/reserves/:reserve_id` | vc:reserve:readonly |
| [更新预约](https://open.feishu.cn/document/server-docs/vc-v1/reserve/update.md) | PUT | `/open-apis/vc/v1/reserves/:reserve_id` | vc:reserve |
| [获取活跃会议](https://open.feishu.cn/document/server-docs/vc-v1/reserve/get_active_meeting.md) | GET | `/open-apis/vc/v1/reserves/:reserve_id/get_active_meeting` | vc:reserve:readonly |
| [预约会议](https://open.feishu.cn/document/server-docs/vc-v1/reserve/apply.md) | POST | `/open-apis/vc/v1/reserves/apply` | vc:reserve |
| [查询会议室预定数据](https://open.feishu.cn/document/server-docs/vc-v1/meeting-room-data/get-4.md) | GET | `/open-apis/vc/v1/resource_reservation_list` | vc:room:readonly |
| [查询会议室层级列表](https://open.feishu.cn/document/server-docs/vc-v1/room_level/list.md) | GET | `/open-apis/vc/v1/room_levels` | vc:room<br>vc:room:readonly |
| [创建会议室层级](https://open.feishu.cn/document/server-docs/vc-v1/room_level/create.md) | POST | `/open-apis/vc/v1/room_levels` | vc:room |
| [查询会议室层级详情](https://open.feishu.cn/document/server-docs/vc-v1/room_level/get.md) | GET | `/open-apis/vc/v1/room_levels/:room_level_id` | vc:room<br>vc:room:readonly |
| [更新会议室层级](https://open.feishu.cn/document/server-docs/vc-v1/room_level/patch.md) | PATCH | `/open-apis/vc/v1/room_levels/:room_level_id` | vc:room |
| [删除会议室层级](https://open.feishu.cn/document/server-docs/vc-v1/room_level/del.md) | POST | `/open-apis/vc/v1/room_levels/del` | vc:room |
| [批量查询会议室层级详情](https://open.feishu.cn/document/server-docs/vc-v1/room_level/mget.md) | POST | `/open-apis/vc/v1/room_levels/mget` | vc:room<br>vc:room:readonly |
| [搜索会议室层级](https://open.feishu.cn/document/server-docs/vc-v1/room_level/search.md) | GET | `/open-apis/vc/v1/room_levels/search` | vc:room<br>vc:room:readonly |
| [查询会议室列表](https://open.feishu.cn/document/server-docs/vc-v1/room/list.md) | GET | `/open-apis/vc/v1/rooms` | vc:room<br>vc:room:readonly |
| [创建会议室](https://open.feishu.cn/document/server-docs/vc-v1/room/create.md) | POST | `/open-apis/vc/v1/rooms` | vc:room |
| [删除会议室](https://open.feishu.cn/document/server-docs/vc-v1/room/delete.md) | DELETE | `/open-apis/vc/v1/rooms/:room_id` | vc:room |
| [查询会议室详情](https://open.feishu.cn/document/server-docs/vc-v1/room/get.md) | GET | `/open-apis/vc/v1/rooms/:room_id` | vc:room<br>vc:room:readonly |
| [更新会议室](https://open.feishu.cn/document/server-docs/vc-v1/room/patch.md) | PATCH | `/open-apis/vc/v1/rooms/:room_id` | vc:room |
| [批量查询会议室详情](https://open.feishu.cn/document/server-docs/vc-v1/room/mget.md) | POST | `/open-apis/vc/v1/rooms/mget` | vc:room<br>vc:room:readonly |
| [搜索会议室](https://open.feishu.cn/document/server-docs/vc-v1/room/search.md) | POST | `/open-apis/vc/v1/rooms/search` | vc:room<br>vc:room:readonly |
| [查询会议室配置](https://open.feishu.cn/document/server-docs/vc-v1/scope_config/get.md) | GET | `/open-apis/vc/v1/scope_config` | vc:room<br>vc:room:readonly |
| [设置会议室配置](https://open.feishu.cn/document/server-docs/vc-v1/scope_config/create.md) | POST | `/open-apis/vc/v1/scope_config` | vc:room |

## 任务（52）

| 接口 | 方法 | 路径 | 权限 |
| --- | --- | --- | --- |
| [列取附件](https://open.feishu.cn/document/task-v2/attachment/list.md) | GET | `/open-apis/task/v2/attachments` | task:attachment:read<br>task:attachment:write |
| [删除附件](https://open.feishu.cn/document/task-v2/attachment/delete.md) | DELETE | `/open-apis/task/v2/attachments/:attachment_guid` | task:attachment:delete<br>task:attachment:write |
| [获取附件](https://open.feishu.cn/document/task-v2/attachment/get.md) | GET | `/open-apis/task/v2/attachments/:attachment_guid` | task:attachment:read<br>task:attachment:write |
| [上传附件](https://open.feishu.cn/document/task-v2/attachment/upload.md) | POST | `/open-apis/task/v2/attachments/upload` | task:attachment:write |
| [获取评论列表](https://open.feishu.cn/document/task-v2/comment/list.md) | GET | `/open-apis/task/v2/comments` | task:comment:read<br>task:comment:write |
| [创建评论](https://open.feishu.cn/document/task-v2/comment/create.md) | POST | `/open-apis/task/v2/comments` | task:comment:write<br>task:comment:writeonly |
| [删除评论](https://open.feishu.cn/document/task-v2/comment/delete.md) | DELETE | `/open-apis/task/v2/comments/:comment_id` | task:comment:delete<br>task:comment:write |
| [获取评论详情](https://open.feishu.cn/document/task-v2/comment/get.md) | GET | `/open-apis/task/v2/comments/:comment_id` | task:comment:read<br>task:comment:write |
| [更新评论](https://open.feishu.cn/document/task-v2/comment/patch.md) | PATCH | `/open-apis/task/v2/comments/:comment_id` | task:comment:write<br>task:comment:writeonly |
| [列取自定义字段](https://open.feishu.cn/document/task-v2/custom_field/list.md) | GET | `/open-apis/task/v2/custom_fields` | task:custom_field:read<br>task:custom_field:write |
| [创建自定义字段](https://open.feishu.cn/document/task-v2/custom_field/create.md) | POST | `/open-apis/task/v2/custom_fields` | task:custom_field:write<br>task:custom_field:writeonly |
| [获取自定义字段](https://open.feishu.cn/document/task-v2/custom_field/get.md) | GET | `/open-apis/task/v2/custom_fields/:custom_field_guid` | task:custom_field:read<br>task:custom_field:write |
| [更新自定义字段](https://open.feishu.cn/document/task-v2/custom_field/patch.md) | PATCH | `/open-apis/task/v2/custom_fields/:custom_field_guid` | task:custom_field:write<br>task:custom_field:writeonly |
| [将自定义字段加入资源](https://open.feishu.cn/document/task-v2/custom_field/add.md) | POST | `/open-apis/task/v2/custom_fields/:custom_field_guid/add` | task:custom_field:write<br>task:custom_field:writeonly |
| [创建自定义任务选项](https://open.feishu.cn/document/task-v2/custom_field-option/create.md) | POST | `/open-apis/task/v2/custom_fields/:custom_field_guid/options` | task:custom_field:writeonly<br>task:tasklist:read<br>task:tasklist:write |
| [更新自定义字段选项](https://open.feishu.cn/document/task-v2/custom_field-option/patch.md) | PATCH | `/open-apis/task/v2/custom_fields/:custom_field_guid/options/:option_guid` | task:custom_field:writeonly<br>task:tasklist:write |
| [将自定义字段移出资源](https://open.feishu.cn/document/task-v2/custom_field/remove.md) | POST | `/open-apis/task/v2/custom_fields/:custom_field_guid/remove` | task:custom_field:write<br>task:custom_field:writeonly |
| [获取自定义分组列表](https://open.feishu.cn/document/task-v2/section/list.md) | GET | `/open-apis/task/v2/sections` | task:section:read<br>task:section:write |
| [创建自定义分组](https://open.feishu.cn/document/task-v2/section/create.md) | POST | `/open-apis/task/v2/sections` | task:section:write<br>task:section:writeonly |
| [删除自定义分组](https://open.feishu.cn/document/task-v2/section/delete.md) | DELETE | `/open-apis/task/v2/sections/:section_guid` | task:section:delete<br>task:section:write |
| [获取自定义分组详情](https://open.feishu.cn/document/task-v2/section/get.md) | GET | `/open-apis/task/v2/sections/:section_guid` | task:section:read<br>task:section:write |
| [更新自定义分组](https://open.feishu.cn/document/task-v2/section/patch.md) | PATCH | `/open-apis/task/v2/sections/:section_guid` | task:section:write<br>task:section:writeonly |
| [获取自定义分组任务列表](https://open.feishu.cn/document/task-v2/section/tasks.md) | GET | `/open-apis/task/v2/sections/:section_guid/tasks` | task:section:read<br>task:section:write |
| [获取清单列表](https://open.feishu.cn/document/task-v2/tasklist/list.md) | GET | `/open-apis/task/v2/tasklists` | task:tasklist:read<br>task:tasklist:write |
| [创建清单](https://open.feishu.cn/document/task-v2/tasklist/create.md) | POST | `/open-apis/task/v2/tasklists` | task:tasklist:write<br>task:tasklist:writeonly |
| [删除清单](https://open.feishu.cn/document/task-v2/tasklist/delete.md) | DELETE | `/open-apis/task/v2/tasklists/:tasklist_guid` | task:tasklist:delete<br>task:tasklist:write |
| [获取清单详情](https://open.feishu.cn/document/task-v2/tasklist/get.md) | GET | `/open-apis/task/v2/tasklists/:tasklist_guid` | task:tasklist:read<br>task:tasklist:write |
| [更新清单](https://open.feishu.cn/document/task-v2/tasklist/patch.md) | PATCH | `/open-apis/task/v2/tasklists/:tasklist_guid` | task:tasklist:write<br>task:tasklist:writeonly |
| [列取动态订阅](https://open.feishu.cn/document/task-v2/tasklist-activity_subscription/list.md) | GET | `/open-apis/task/v2/tasklists/:tasklist_guid/activity_subscriptions` | task:tasklist:read<br>task:tasklist:write |
| [创建动态订阅](https://open.feishu.cn/document/task-v2/tasklist-activity_subscription/create.md) | POST | `/open-apis/task/v2/tasklists/:tasklist_guid/activity_subscriptions` | task:tasklist:write<br>task:tasklist:writeonly |
| [删除动态订阅](https://open.feishu.cn/document/task-v2/tasklist-activity_subscription/delete.md) | DELETE | `/open-apis/task/v2/tasklists/:tasklist_guid/activity_subscriptions/:activity_subscription_guid` | task:tasklist:delete<br>task:tasklist:write |
| [获取动态订阅](https://open.feishu.cn/document/task-v2/tasklist-activity_subscription/get.md) | GET | `/open-apis/task/v2/tasklists/:tasklist_guid/activity_subscriptions/:activity_subscription_guid` | task:tasklist:read<br>task:tasklist:write |
| [更新动态订阅](https://open.feishu.cn/document/task-v2/tasklist-activity_subscription/patch.md) | PATCH | `/open-apis/task/v2/tasklists/:tasklist_guid/activity_subscriptions/:activity_subscription_guid` | task:tasklist:write<br>task:tasklist:writeonly |
| [添加清单成员](https://open.feishu.cn/document/task-v2/tasklist/add_members.md) | POST | `/open-apis/task/v2/tasklists/:tasklist_guid/add_members` | task:tasklist:write<br>task:tasklist:writeonly |
| [移除清单成员](https://open.feishu.cn/document/task-v2/tasklist/remove_members.md) | POST | `/open-apis/task/v2/tasklists/:tasklist_guid/remove_members` | task:tasklist:write<br>task:tasklist:writeonly |
| [获取清单任务列表](https://open.feishu.cn/document/task-v2/tasklist/tasks.md) | GET | `/open-apis/task/v2/tasklists/:tasklist_guid/tasks` | task:tasklist:read<br>task:tasklist:write |
| [列取任务列表](https://open.feishu.cn/document/task-v2/task/list.md) | GET | `/open-apis/task/v2/tasks` | task:task:read<br>task:task:write |
| [创建任务](https://open.feishu.cn/document/task-v2/task/create.md) | POST | `/open-apis/task/v2/tasks` | task:task:write<br>task:task:writeonly |
| [删除任务](https://open.feishu.cn/document/task-v2/task/delete.md) | DELETE | `/open-apis/task/v2/tasks/:task_guid` | task:task:delete<br>task:task:write |
| [获取任务详情](https://open.feishu.cn/document/task-v2/task/get.md) | GET | `/open-apis/task/v2/tasks/:task_guid` | task:task:read<br>task:task:write |
| [更新任务](https://open.feishu.cn/document/task-v2/task/patch.md) | PATCH | `/open-apis/task/v2/tasks/:task_guid` | task:task:write<br>task:task:writeonly |
| [添加依赖](https://open.feishu.cn/document/task-v2/task/add_dependencies.md) | POST | `/open-apis/task/v2/tasks/:task_guid/add_dependencies` | task:task:write<br>task:task:writeonly |
| [添加任务成员](https://open.feishu.cn/document/task-v2/task/add_members.md) | POST | `/open-apis/task/v2/tasks/:task_guid/add_members` | task:personnel:writeonly<br>task:task:write |
| [添加任务提醒](https://open.feishu.cn/document/task-v2/task/add_reminders.md) | POST | `/open-apis/task/v2/tasks/:task_guid/add_reminders` | task:task:write<br>task:task:writeonly |
| [任务加入清单](https://open.feishu.cn/document/task-v2/task/add_tasklist.md) | POST | `/open-apis/task/v2/tasks/:task_guid/add_tasklist` | task:task:write |
| [移除依赖](https://open.feishu.cn/document/task-v2/task/remove_dependencies.md) | POST | `/open-apis/task/v2/tasks/:task_guid/remove_dependencies` | task:task:write |
| [移除任务成员](https://open.feishu.cn/document/task-v2/task/remove_members.md) | POST | `/open-apis/task/v2/tasks/:task_guid/remove_members` | task:personnel:writeonly<br>task:task:write |
| [移除任务提醒](https://open.feishu.cn/document/task-v2/task/remove_reminders.md) | POST | `/open-apis/task/v2/tasks/:task_guid/remove_reminders` | task:task:write<br>task:task:writeonly |
| [任务移出清单](https://open.feishu.cn/document/task-v2/task/remove_tasklist.md) | POST | `/open-apis/task/v2/tasks/:task_guid/remove_tasklist` | task:task:write<br>task:task:writeonly |
| [获取任务的子任务列表](https://open.feishu.cn/document/task-v2/task-subtask/list.md) | GET | `/open-apis/task/v2/tasks/:task_guid/subtasks` | task:task:read<br>task:task:write |
| [创建子任务](https://open.feishu.cn/document/task-v2/task-subtask/create.md) | POST | `/open-apis/task/v2/tasks/:task_guid/subtasks` | task:task:write<br>task:task:writeonly |
| [列取任务所在清单](https://open.feishu.cn/document/task-v2/task/tasklists.md) | GET | `/open-apis/task/v2/tasks/:task_guid/tasklists` | task:task:read<br>task:task:write |

## 服务台（50）

| 接口 | 方法 | 路径 | 权限 |
| --- | --- | --- | --- |
| [获取客服邮箱](https://open.feishu.cn/document/server-docs/helpdesk-v1/agent-function/agent/agent_email.md) | GET | `/open-apis/helpdesk/v1/agent_emails` | helpdesk:all:readonly |
| [查询全部客服工作日程](https://open.feishu.cn/document/server-docs/helpdesk-v1/agent-function/agent-schedules/list.md) | GET | `/open-apis/helpdesk/v1/agent_schedules` | helpdesk:all:readonly |
| [创建客服工作日程](https://open.feishu.cn/document/server-docs/helpdesk-v1/agent-function/agent-schedules/create.md) | POST | `/open-apis/helpdesk/v1/agent_schedules` | helpdesk:all |
| [获取客服技能列表](https://open.feishu.cn/document/server-docs/helpdesk-v1/agent-function/agent_skill_rule/list.md) | GET | `/open-apis/helpdesk/v1/agent_skill_rules` | helpdesk:all:readonly |
| [查询全部客服技能](https://open.feishu.cn/document/server-docs/helpdesk-v1/agent-function/agent_skill/list.md) | GET | `/open-apis/helpdesk/v1/agent_skills` | helpdesk:all:readonly |
| [创建客服技能](https://open.feishu.cn/document/server-docs/helpdesk-v1/agent-function/agent_skill/create.md) | POST | `/open-apis/helpdesk/v1/agent_skills` | helpdesk:all |
| [删除客服技能](https://open.feishu.cn/document/server-docs/helpdesk-v1/agent-function/agent_skill/delete.md) | DELETE | `/open-apis/helpdesk/v1/agent_skills/:agent_skill_id` | helpdesk:all |
| [查询指定客服技能](https://open.feishu.cn/document/server-docs/helpdesk-v1/agent-function/agent_skill/get.md) | GET | `/open-apis/helpdesk/v1/agent_skills/:agent_skill_id` | helpdesk:all:readonly |
| [更新客服技能](https://open.feishu.cn/document/server-docs/helpdesk-v1/agent-function/agent_skill/patch.md) | PATCH | `/open-apis/helpdesk/v1/agent_skills/:agent_skill_id` | helpdesk:all |
| [更新客服信息](https://open.feishu.cn/document/server-docs/helpdesk-v1/agent-function/agent/patch.md) | PATCH | `/open-apis/helpdesk/v1/agents/:agent_id` | helpdesk:all |
| [删除客服工作日程](https://open.feishu.cn/document/server-docs/helpdesk-v1/agent-function/agent-schedules/delete.md) | DELETE | `/open-apis/helpdesk/v1/agents/:agent_id/schedules` | helpdesk:all |
| [查询指定客服工作日程](https://open.feishu.cn/document/server-docs/helpdesk-v1/agent-function/agent-schedules/get.md) | GET | `/open-apis/helpdesk/v1/agents/:agent_id/schedules` | helpdesk:all:readonly |
| [更新客服工作日程](https://open.feishu.cn/document/server-docs/helpdesk-v1/agent-function/agent-schedules/patch.md) | PATCH | `/open-apis/helpdesk/v1/agents/:agent_id/schedules` | helpdesk:all |
| [获取全部知识库分类](https://open.feishu.cn/document/server-docs/helpdesk-v1/faq-management/category/list-categories.md) | GET | `/open-apis/helpdesk/v1/categories` | - |
| [创建知识库分类](https://open.feishu.cn/document/server-docs/helpdesk-v1/faq-management/category/create.md) | POST | `/open-apis/helpdesk/v1/categories` | helpdesk:all |
| [删除知识库分类详情](https://open.feishu.cn/document/server-docs/helpdesk-v1/faq-management/category/delete.md) | DELETE | `/open-apis/helpdesk/v1/categories/:id` | helpdesk:all |
| [获取知识库分类](https://open.feishu.cn/document/server-docs/helpdesk-v1/faq-management/category/get.md) | GET | `/open-apis/helpdesk/v1/categories/:id` | helpdesk:all:readonly |
| [更新知识库分类详情](https://open.feishu.cn/document/server-docs/helpdesk-v1/faq-management/category/patch.md) | PATCH | `/open-apis/helpdesk/v1/categories/:id` | helpdesk:all |
| [获取服务台自定义字段](https://open.feishu.cn/document/server-docs/helpdesk-v1/ticket-management/ticket/customized_fields.md) | GET | `/open-apis/helpdesk/v1/customized_fields` | helpdesk:all:readonly |
| [订阅服务台事件](https://open.feishu.cn/document/server-docs/helpdesk-v1/event/subscribe.md) | POST | `/open-apis/helpdesk/v1/events/subscribe` | helpdesk:all:readonly |
| [取消订阅服务台事件](https://open.feishu.cn/document/server-docs/helpdesk-v1/event/unsubscribe.md) | POST | `/open-apis/helpdesk/v1/events/unsubscribe` | helpdesk:all:readonly |
| [获取全部知识库详情](https://open.feishu.cn/document/server-docs/helpdesk-v1/faq-management/faq/list.md) | GET | `/open-apis/helpdesk/v1/faqs` | helpdesk:all:readonly |
| [创建知识库](https://open.feishu.cn/document/server-docs/helpdesk-v1/faq-management/faq/create.md) | POST | `/open-apis/helpdesk/v1/faqs` | helpdesk:all |
| [删除知识库](https://open.feishu.cn/document/server-docs/helpdesk-v1/faq-management/faq/delete.md) | DELETE | `/open-apis/helpdesk/v1/faqs/:id` | helpdesk:all |
| [获取指定知识库详情](https://open.feishu.cn/document/server-docs/helpdesk-v1/faq-management/faq/get.md) | GET | `/open-apis/helpdesk/v1/faqs/:id` | helpdesk:all:readonly |
| [修改知识库](https://open.feishu.cn/document/server-docs/helpdesk-v1/faq-management/faq/patch.md) | PATCH | `/open-apis/helpdesk/v1/faqs/:id` | helpdesk:all |
| [获取知识库图像](https://open.feishu.cn/document/server-docs/helpdesk-v1/faq-management/faq/faq_image.md) | GET | `/open-apis/helpdesk/v1/faqs/:id/image/:image_key` | helpdesk:all:readonly |
| [搜索知识库](https://open.feishu.cn/document/server-docs/helpdesk-v1/faq-management/faq/search.md) | GET | `/open-apis/helpdesk/v1/faqs/search` | helpdesk:all:readonly |
| [服务台机器人向工单绑定的群内发送消息](https://open.feishu.cn/document/server-docs/helpdesk-v1/ticket-management/ticket-message/create-2.md) | POST | `/open-apis/helpdesk/v1/message` | helpdesk:all |
| [创建推送](https://open.feishu.cn/document/server-docs/helpdesk-v1/notification/create.md) | POST | `/open-apis/helpdesk/v1/notifications` | helpdesk:all |
| [查询推送](https://open.feishu.cn/document/server-docs/helpdesk-v1/notification/get.md) | GET | `/open-apis/helpdesk/v1/notifications/:notification_id` | helpdesk:all:readonly |
| [更新推送](https://open.feishu.cn/document/server-docs/helpdesk-v1/notification/patch.md) | PATCH | `/open-apis/helpdesk/v1/notifications/:notification_id` | helpdesk:all |
| [取消审核](https://open.feishu.cn/document/server-docs/helpdesk-v1/notification/cancel_approve.md) | POST | `/open-apis/helpdesk/v1/notifications/:notification_id/cancel_approve` | helpdesk:all |
| [取消推送](https://open.feishu.cn/document/server-docs/helpdesk-v1/notification/cancel_send.md) | POST | `/open-apis/helpdesk/v1/notifications/:notification_id/cancel_send` | helpdesk:all |
| [执行推送](https://open.feishu.cn/document/server-docs/helpdesk-v1/notification/execute_send.md) | POST | `/open-apis/helpdesk/v1/notifications/:notification_id/execute_send` | helpdesk:all |
| [预览推送](https://open.feishu.cn/document/server-docs/helpdesk-v1/notification/preview.md) | POST | `/open-apis/helpdesk/v1/notifications/:notification_id/preview` | helpdesk:all:readonly |
| [提交审核](https://open.feishu.cn/document/server-docs/helpdesk-v1/notification/submit_approve.md) | POST | `/open-apis/helpdesk/v1/notifications/:notification_id/submit_approve` | helpdesk:all |
| [创建服务台对话](https://open.feishu.cn/document/server-docs/helpdesk-v1/ticket-management/ticket/start_service.md) | POST | `/open-apis/helpdesk/v1/start_service` | helpdesk:helpdesk:access |
| [获取全部工单自定义字段](https://open.feishu.cn/document/server-docs/helpdesk-v1/ticket-management/ticket_customized_field/list-ticket-customized-fields.md) | GET | `/open-apis/helpdesk/v1/ticket_customized_fields` | helpdesk:all:readonly |
| [创建工单自定义字段](https://open.feishu.cn/document/server-docs/helpdesk-v1/ticket-management/ticket_customized_field/create-ticket-customized-field.md) | POST | `/open-apis/helpdesk/v1/ticket_customized_fields` | helpdesk:all |
| [删除工单自定义字段](https://open.feishu.cn/document/server-docs/helpdesk-v1/ticket-management/ticket_customized_field/delete.md) | DELETE | `/open-apis/helpdesk/v1/ticket_customized_fields/:ticket_customized_field_id` | helpdesk:all |
| [获取指定工单自定义字段](https://open.feishu.cn/document/server-docs/helpdesk-v1/ticket-management/ticket_customized_field/get-ticket-customized-field.md) | GET | `/open-apis/helpdesk/v1/ticket_customized_fields/:ticket_customized_field_id` | helpdesk:all:readonly |
| [更新工单自定义字段](https://open.feishu.cn/document/server-docs/helpdesk-v1/ticket-management/ticket_customized_field/update-ticket-customized-field.md) | PATCH | `/open-apis/helpdesk/v1/ticket_customized_fields/:ticket_customized_field_id` | helpdesk:all |
| [获取工单内图像](https://open.feishu.cn/document/server-docs/helpdesk-v1/ticket-management/ticket/ticket_image.md) | GET | `/open-apis/helpdesk/v1/ticket_images` | helpdesk:all:readonly |
| [查询全部工单详情](https://open.feishu.cn/document/server-docs/helpdesk-v1/ticket-management/ticket/list.md) | GET | `/open-apis/helpdesk/v1/tickets` | helpdesk:all:readonly |
| [查询指定工单详情](https://open.feishu.cn/document/server-docs/helpdesk-v1/ticket-management/ticket/get.md) | GET | `/open-apis/helpdesk/v1/tickets/:ticket_id` | helpdesk:all:readonly |
| [更新工单详情](https://open.feishu.cn/document/server-docs/helpdesk-v1/ticket-management/ticket/update.md) | PUT | `/open-apis/helpdesk/v1/tickets/:ticket_id` | helpdesk:all |
| [回复用户在工单里的提问](https://open.feishu.cn/document/server-docs/helpdesk-v1/ticket-management/ticket/answer_user_query.md) | POST | `/open-apis/helpdesk/v1/tickets/:ticket_id/answer_user_query` | helpdesk:all |
| [获取工单消息详情](https://open.feishu.cn/document/server-docs/helpdesk-v1/ticket-management/ticket-message/list.md) | GET | `/open-apis/helpdesk/v1/tickets/:ticket_id/messages` | helpdesk:all:readonly |
| [发送工单消息](https://open.feishu.cn/document/server-docs/helpdesk-v1/ticket-management/ticket-message/create.md) | POST | `/open-apis/helpdesk/v1/tickets/:ticket_id/messages` | helpdesk:all |

## 日历（47）

| 接口 | 方法 | 路径 | 权限 |
| --- | --- | --- | --- |
| [查询日历列表](https://open.feishu.cn/document/server-docs/calendar-v4/calendar/list-2.md) | GET | `/open-apis/calendar/v4/calendars` | calendar:calendar<br>calendar:calendar:read<br>calendar:calendar:readonly |
| [创建共享日历](https://open.feishu.cn/document/server-docs/calendar-v4/calendar/create.md) | POST | `/open-apis/calendar/v4/calendars` | calendar:calendar<br>calendar:calendar:create |
| [删除共享日历](https://open.feishu.cn/document/server-docs/calendar-v4/calendar/delete.md) | DELETE | `/open-apis/calendar/v4/calendars/:calendar_id` | calendar:calendar<br>calendar:calendar:delete |
| [查询日历信息](https://open.feishu.cn/document/server-docs/calendar-v4/calendar/get.md) | GET | `/open-apis/calendar/v4/calendars/:calendar_id` | calendar:calendar<br>calendar:calendar:read<br>calendar:calendar:readonly |
| [更新日历信息](https://open.feishu.cn/document/server-docs/calendar-v4/calendar/patch.md) | PATCH | `/open-apis/calendar/v4/calendars/:calendar_id` | calendar:calendar<br>calendar:calendar:update |
| [获取访问控制列表](https://open.feishu.cn/document/server-docs/calendar-v4/calendar-acl/list.md) | GET | `/open-apis/calendar/v4/calendars/:calendar_id/acls` | calendar:calendar<br>calendar:calendar.acl:read<br>calendar:calendar:readonly |
| [创建访问控制](https://open.feishu.cn/document/server-docs/calendar-v4/calendar-acl/create.md) | POST | `/open-apis/calendar/v4/calendars/:calendar_id/acls` | calendar:calendar<br>calendar:calendar.acl:create |
| [删除访问控制](https://open.feishu.cn/document/server-docs/calendar-v4/calendar-acl/delete.md) | DELETE | `/open-apis/calendar/v4/calendars/:calendar_id/acls/:acl_id` | calendar:calendar<br>calendar:calendar.acl:delete |
| [订阅日历访问控制变更事件](https://open.feishu.cn/document/server-docs/calendar-v4/calendar-acl/subscription.md) | POST | `/open-apis/calendar/v4/calendars/:calendar_id/acls/subscription` | calendar:calendar<br>calendar:calendar.acl:read<br>calendar:calendar:readonly |
| [取消订阅日历访问控制变更事件](https://open.feishu.cn/document/server-docs/calendar-v4/calendar-acl/unsubscription.md) | POST | `/open-apis/calendar/v4/calendars/:calendar_id/acls/unsubscription` | calendar:calendar<br>calendar:calendar.acl:read<br>calendar:calendar:readonly |
| [获取日程列表](https://open.feishu.cn/document/server-docs/calendar-v4/calendar-event/list.md) | GET | `/open-apis/calendar/v4/calendars/:calendar_id/events` | calendar:calendar<br>calendar:calendar.event:read<br>calendar:calendar:readonly |
| [创建日程](https://open.feishu.cn/document/server-docs/calendar-v4/calendar-event/create.md) | POST | `/open-apis/calendar/v4/calendars/:calendar_id/events` | calendar:calendar<br>calendar:calendar.event:create |
| [删除日程](https://open.feishu.cn/document/server-docs/calendar-v4/calendar-event/delete.md) | DELETE | `/open-apis/calendar/v4/calendars/:calendar_id/events/:event_id` | calendar:calendar<br>calendar:calendar.event:delete |
| [获取日程](https://open.feishu.cn/document/server-docs/calendar-v4/calendar-event/get.md) | GET | `/open-apis/calendar/v4/calendars/:calendar_id/events/:event_id` | calendar:calendar<br>calendar:calendar.event:read<br>calendar:calendar:readonly |
| [更新日程](https://open.feishu.cn/document/server-docs/calendar-v4/calendar-event/patch.md) | PATCH | `/open-apis/calendar/v4/calendars/:calendar_id/events/:event_id` | calendar:calendar<br>calendar:calendar.event:update |
| [获取日程参与人列表](https://open.feishu.cn/document/server-docs/calendar-v4/calendar-event-attendee/list-2.md) | GET | `/open-apis/calendar/v4/calendars/:calendar_id/events/:event_id/attendees` | calendar:calendar<br>calendar:calendar.event:read<br>calendar:calendar:readonly |
| [添加日程参与人](https://open.feishu.cn/document/server-docs/calendar-v4/calendar-event-attendee/create.md) | POST | `/open-apis/calendar/v4/calendars/:calendar_id/events/:event_id/attendees` | calendar:calendar<br>calendar:calendar.event:update |
| [获取日程参与群成员列表](https://open.feishu.cn/document/server-docs/calendar-v4/calendar-event-attendee/list.md) | GET | `/open-apis/calendar/v4/calendars/:calendar_id/events/:event_id/attendees/:attendee_id/chat_members` | calendar:calendar<br>calendar:calendar.event:read<br>calendar:calendar:readonly |
| [删除日程参与人](https://open.feishu.cn/document/server-docs/calendar-v4/calendar-event-attendee/batch_delete.md) | POST | `/open-apis/calendar/v4/calendars/:calendar_id/events/:event_id/attendees/batch_delete` | calendar:calendar<br>calendar:calendar.event:update |
| [获取重复日程实例](https://open.feishu.cn/document/calendar-v4/calendar-event/instances.md) | GET | `/open-apis/calendar/v4/calendars/:calendar_id/events/:event_id/instances` | calendar:calendar<br>calendar:calendar.event:read<br>calendar:calendar:readonly |
| [解绑会议群](https://open.feishu.cn/document/calendar-v4/calendar-event-meeting_chat/delete.md) | DELETE | `/open-apis/calendar/v4/calendars/:calendar_id/events/:event_id/meeting_chat` | calendar:calendar<br>calendar:calendar.event:update |
| [创建会议群](https://open.feishu.cn/document/calendar-v4/calendar-event-meeting_chat/create.md) | POST | `/open-apis/calendar/v4/calendars/:calendar_id/events/:event_id/meeting_chat` | calendar:calendar<br>calendar:calendar.event:update |
| [创建会议纪要](https://open.feishu.cn/document/calendar-v4/calendar-event-meeting_minute/create.md) | POST | `/open-apis/calendar/v4/calendars/:calendar_id/events/:event_id/meeting_minute` | calendar:calendar<br>calendar:calendar.event:update |
| [回复日程](https://open.feishu.cn/document/calendar-v4/calendar-event/reply.md) | POST | `/open-apis/calendar/v4/calendars/:calendar_id/events/:event_id/reply` | calendar:calendar<br>calendar:calendar.event:reply<br>calendar:calendar.event:writeonly |
| [查询日程视图](https://open.feishu.cn/document/calendar-v4/calendar-event/instance_view.md) | GET | `/open-apis/calendar/v4/calendars/:calendar_id/events/instance_view` | calendar:calendar<br>calendar:calendar.event:read<br>calendar:calendar:readonly |
| [搜索日程](https://open.feishu.cn/document/server-docs/calendar-v4/calendar-event/search.md) | POST | `/open-apis/calendar/v4/calendars/:calendar_id/events/search` | calendar:calendar<br>calendar:calendar.event:read<br>calendar:calendar:readonly |
| [订阅日程变更事件](https://open.feishu.cn/document/server-docs/calendar-v4/calendar-event/subscription.md) | POST | `/open-apis/calendar/v4/calendars/:calendar_id/events/subscription` | calendar:calendar<br>calendar:calendar.event:read<br>calendar:calendar:readonly |
| [取消订阅日程变更事件](https://open.feishu.cn/document/server-docs/calendar-v4/calendar-event/unsubscription.md) | POST | `/open-apis/calendar/v4/calendars/:calendar_id/events/unsubscription` | calendar:calendar<br>calendar:calendar.event:read<br>calendar:calendar:readonly |
| [订阅日历](https://open.feishu.cn/document/server-docs/calendar-v4/calendar/subscribe.md) | POST | `/open-apis/calendar/v4/calendars/:calendar_id/subscribe` | calendar:calendar<br>calendar:calendar:subscribe |
| [取消订阅日历](https://open.feishu.cn/document/server-docs/calendar-v4/calendar/unsubscribe.md) | POST | `/open-apis/calendar/v4/calendars/:calendar_id/unsubscribe` | calendar:calendar<br>calendar:calendar:subscribe |
| [批量查询日历信息](https://open.feishu.cn/document/calendar-v4/calendar/mget-3.md) | POST | `/open-apis/calendar/v4/calendars/mget` | calendar:calendar:read<br>calendar:calendar:readonly |
| [查询主日历信息](https://open.feishu.cn/document/server-docs/calendar-v4/calendar/primary.md) | POST | `/open-apis/calendar/v4/calendars/primary` | calendar:calendar:read<br>calendar:calendar:readonly |
| [批量获取主日历信息](https://open.feishu.cn/document/calendar-v4/calendar/primarys.md) | POST | `/open-apis/calendar/v4/calendars/primarys` | calendar:calendar:read<br>calendar:calendar:readonly |
| [搜索日历](https://open.feishu.cn/document/server-docs/calendar-v4/calendar/search.md) | POST | `/open-apis/calendar/v4/calendars/search` | calendar:calendar<br>calendar:calendar:read<br>calendar:calendar:readonly |
| [订阅日历变更事件](https://open.feishu.cn/document/server-docs/calendar-v4/calendar/subscription.md) | POST | `/open-apis/calendar/v4/calendars/subscription` | calendar:calendar<br>calendar:calendar:read<br>calendar:calendar:readonly |
| [取消订阅日历变更事件](https://open.feishu.cn/document/server-docs/calendar-v4/calendar/unsubscription.md) | POST | `/open-apis/calendar/v4/calendars/unsubscription` | calendar:calendar<br>calendar:calendar:read<br>calendar:calendar:readonly |
| [将 Exchange 账户绑定到飞书账户](https://open.feishu.cn/document/server-docs/calendar-v4/exchange_binding/create.md) | POST | `/open-apis/calendar/v4/exchange_bindings` | calendar:calendar<br>calendar:calendar:readonly<br>calendar:exchange.bindings:create |
| [解除 Exchange 账户绑定](https://open.feishu.cn/document/server-docs/calendar-v4/exchange_binding/delete.md) | DELETE | `/open-apis/calendar/v4/exchange_bindings/:exchange_binding_id` | calendar:calendar<br>calendar:exchange.bindings:delete |
| [查询 Exchange 账户的绑定状态](https://open.feishu.cn/document/server-docs/calendar-v4/exchange_binding/get.md) | GET | `/open-apis/calendar/v4/exchange_bindings/:exchange_binding_id` | calendar:calendar:readonly<br>calendar:exchange.bindings:read |
| [批量查询主日历日程忙闲信息](https://open.feishu.cn/document/calendar-v4/calendar/batch.md) | POST | `/open-apis/calendar/v4/freebusy/batch` | calendar:calendar<br>calendar:calendar.free_busy:read<br>calendar:calendar:readonly |
| [查询主日历日程忙闲信息](https://open.feishu.cn/document/server-docs/calendar-v4/calendar/list.md) | POST | `/open-apis/calendar/v4/freebusy/list` | calendar:calendar<br>calendar:calendar.free_busy:read<br>calendar:calendar:readonly |
| [生成 CalDAV 配置](https://open.feishu.cn/document/server-docs/calendar-v4/setting/generate_caldav_conf.md) | POST | `/open-apis/calendar/v4/settings/generate_caldav_conf` | calendar:calendar<br>calendar:settings.caldav:create |
| [创建请假日程](https://open.feishu.cn/document/server-docs/calendar-v4/timeoff_event/create.md) | POST | `/open-apis/calendar/v4/timeoff_events` | calendar:time_off:create<br>calendar:timeoff |
| [删除请假日程](https://open.feishu.cn/document/server-docs/calendar-v4/timeoff_event/delete.md) | DELETE | `/open-apis/calendar/v4/timeoff_events/:timeoff_event_id` | calendar:time_off:delete<br>calendar:timeoff |
| [查询会议室忙闲](https://open.feishu.cn/document/server-docs/calendar-v4/meeting-room-event/query-room-availability.md) | GET | `/open-apis/meeting_room/freebusy/batch_get` | calendar:room:readonly |
| [回复会议室日程实例](https://open.feishu.cn/document/server-docs/calendar-v4/meeting-room-event/reply-meeting-room-event-instance.md) | POST | `/open-apis/meeting_room/instance/reply` | calendar:room:readonly |
| [查询会议室日程主题和会议详情](https://open.feishu.cn/document/server-docs/calendar-v4/meeting-room-event/.md) | POST | `/open-apis/meeting_room/summary/batch_get` | calendar:room |

## 考勤打卡（39）

| 接口 | 方法 | 路径 | 权限 |
| --- | --- | --- | --- |
| [通知审批状态更新](https://open.feishu.cn/document/server-docs/attendance-v1/user_approval/process.md) | POST | `/open-apis/attendance/v1/approval_infos/process` | attendance:task |
| [查询所有归档规则](https://open.feishu.cn/document/attendance-v1/archive_rule/list.md) | GET | `/open-apis/attendance/v1/archive_rule` | attendance:task:readonly |
| [删除归档报表行数据](https://open.feishu.cn/document/attendance-v1/archive_rule/del_report.md) | POST | `/open-apis/attendance/v1/archive_rule/del_report` | attendance:task |
| [写入归档报表结果](https://open.feishu.cn/document/attendance-v1/archive_rule/upload_report.md) | POST | `/open-apis/attendance/v1/archive_rule/upload_report` | attendance:task |
| [查询归档报表表头](https://open.feishu.cn/document/attendance-v1/archive_rule/user_stats_fields_query.md) | POST | `/open-apis/attendance/v1/archive_rule/user_stats_fields_query` | attendance:task |
| [下载用户人脸识别照片](https://open.feishu.cn/document/server-docs/attendance-v1/user_setting/download.md) | GET | `/open-apis/attendance/v1/files/:file_id/download` | attendance:rule:readonly |
| [上传用户人脸识别照片](https://open.feishu.cn/document/server-docs/attendance-v1/user_setting/upload.md) | POST | `/open-apis/attendance/v1/files/upload` | attendance:rule |
| [查询所有考勤组](https://open.feishu.cn/document/server-docs/attendance-v1/group/list.md) | GET | `/open-apis/attendance/v1/groups` | attendance:rule<br>attendance:rule:readonly |
| [创建或修改考勤组](https://open.feishu.cn/document/server-docs/attendance-v1/group/create.md) | POST | `/open-apis/attendance/v1/groups` | attendance:rule |
| [删除考勤组](https://open.feishu.cn/document/server-docs/attendance-v1/group/delete.md) | DELETE | `/open-apis/attendance/v1/groups/:group_id` | attendance:rule |
| [按 ID 查询考勤组](https://open.feishu.cn/document/server-docs/attendance-v1/group/get.md) | GET | `/open-apis/attendance/v1/groups/:group_id` | attendance:rule<br>attendance:rule:readonly |
| [查询考勤组下所有成员](https://open.feishu.cn/document/attendance-v1/group/list_user.md) | GET | `/open-apis/attendance/v1/groups/:group_id/list_user` | attendance:rule<br>attendance:rule:readonly |
| [按名称查询考勤组](https://open.feishu.cn/document/server-docs/attendance-v1/group/search.md) | POST | `/open-apis/attendance/v1/groups/search` | attendance:rule<br>attendance:rule:readonly |
| [修改发放记录](https://open.feishu.cn/document/server-docs/attendance-v1/leave_accrual_record/patch.md) | PATCH | `/open-apis/attendance/v1/leave_accrual_record/:leave_id` | attendance:rule |
| [通过过期时间获取发放记录](https://open.feishu.cn/document/server-docs/attendance-v1/leave_employ_expire_record/get.md) | GET | `/open-apis/attendance/v1/leave_employ_expire_records/:leave_id` | attendance:rule |
| [查询所有班次](https://open.feishu.cn/document/server-docs/attendance-v1/shift/list.md) | GET | `/open-apis/attendance/v1/shifts` | attendance:rule<br>attendance:rule:readonly |
| [创建班次](https://open.feishu.cn/document/server-docs/attendance-v1/shift/create.md) | POST | `/open-apis/attendance/v1/shifts` | attendance:rule |
| [删除班次](https://open.feishu.cn/document/server-docs/attendance-v1/shift/delete.md) | DELETE | `/open-apis/attendance/v1/shifts/:shift_id` | attendance:rule |
| [按 ID 查询班次](https://open.feishu.cn/document/server-docs/attendance-v1/shift/get.md) | GET | `/open-apis/attendance/v1/shifts/:shift_id` | attendance:rule<br>attendance:rule:readonly |
| [按名称查询班次](https://open.feishu.cn/document/server-docs/attendance-v1/shift/query.md) | POST | `/open-apis/attendance/v1/shifts/query` | attendance:task:readonly |
| [写入审批结果](https://open.feishu.cn/document/server-docs/attendance-v1/user_approval/create.md) | POST | `/open-apis/attendance/v1/user_approvals` | attendance:task |
| [获取审批数据](https://open.feishu.cn/document/server-docs/attendance-v1/user_approval/query.md) | POST | `/open-apis/attendance/v1/user_approvals/query` | attendance:task:readonly |
| [创建或修改排班表](https://open.feishu.cn/document/server-docs/attendance-v1/user_daily_shift/batch_create.md) | POST | `/open-apis/attendance/v1/user_daily_shifts/batch_create` | attendance:rule |
| [创建或修改临时排班](https://open.feishu.cn/document/attendance-v1/user_daily_shift/batch_create_temp.md) | POST | `/open-apis/attendance/v1/user_daily_shifts/batch_create_temp` | attendance:rule |
| [查询排班表](https://open.feishu.cn/document/server-docs/attendance-v1/user_daily_shift/query.md) | POST | `/open-apis/attendance/v1/user_daily_shifts/query` | attendance:task:readonly |
| [查询打卡流水](https://open.feishu.cn/document/server-docs/attendance-v1/user_task/get.md) | GET | `/open-apis/attendance/v1/user_flows/:user_flow_id` | attendance:task<br>attendance:task:readonly |
| [导入打卡流水](https://open.feishu.cn/document/server-docs/attendance-v1/user_task/batch_create.md) | POST | `/open-apis/attendance/v1/user_flows/batch_create` | attendance:task |
| [删除打卡流水](https://open.feishu.cn/document/attendance-v1/user_task/batch_del.md) | POST | `/open-apis/attendance/v1/user_flows/batch_del` | attendance:task |
| [批量查询打卡流水](https://open.feishu.cn/document/server-docs/attendance-v1/user_task/query-2.md) | POST | `/open-apis/attendance/v1/user_flows/query` | attendance:task:readonly |
| [修改用户人脸识别信息](https://open.feishu.cn/document/server-docs/attendance-v1/user_setting/modify.md) | POST | `/open-apis/attendance/v1/user_settings/modify` | attendance:rule |
| [批量查询用户人脸识别信息](https://open.feishu.cn/document/server-docs/attendance-v1/user_setting/query.md) | GET | `/open-apis/attendance/v1/user_settings/query` | attendance:rule:readonly |
| [查询统计数据](https://open.feishu.cn/document/server-docs/attendance-v1/user_stats_data/query-3.md) | POST | `/open-apis/attendance/v1/user_stats_datas/query` | attendance:task<br>attendance:task:readonly |
| [查询统计表头](https://open.feishu.cn/document/server-docs/attendance-v1/user_stats_data/query-2.md) | POST | `/open-apis/attendance/v1/user_stats_fields/query` | attendance:task<br>attendance:task:readonly |
| [更新统计设置](https://open.feishu.cn/document/server-docs/attendance-v1/user_stats_data/update.md) | PUT | `/open-apis/attendance/v1/user_stats_views/:user_stats_view_id` | attendance:task |
| [查询统计设置](https://open.feishu.cn/document/server-docs/attendance-v1/user_stats_data/query.md) | POST | `/open-apis/attendance/v1/user_stats_views/query` | attendance:task<br>attendance:task:readonly |
| [通知补卡审批发起](https://open.feishu.cn/document/server-docs/attendance-v1/user_task_remedy/create.md) | POST | `/open-apis/attendance/v1/user_task_remedys` | attendance:task |
| [获取补卡记录](https://open.feishu.cn/document/server-docs/attendance-v1/user_task_remedy/query.md) | POST | `/open-apis/attendance/v1/user_task_remedys/query` | attendance:task:readonly |
| [获取可补卡时间](https://open.feishu.cn/document/server-docs/attendance-v1/user_task_remedy/query_user_allowed_remedys.md) | POST | `/open-apis/attendance/v1/user_task_remedys/query_user_allowed_remedys` | attendance:task:readonly |
| [查询打卡结果](https://open.feishu.cn/document/server-docs/attendance-v1/user_task/query.md) | POST | `/open-apis/attendance/v1/user_tasks/query` | attendance:task:readonly |

## 群组（37）

| 接口 | 方法 | 路径 | 权限 |
| --- | --- | --- | --- |
| [获取群公告基本信息](https://open.feishu.cn/document/group/upgraded-group-announcement/chat-announcement/get.md) | GET | `/open-apis/docx/v1/chats/:chat_id/announcement` | im:chat.announcement:read |
| [获取群公告所有块](https://open.feishu.cn/document/group/upgraded-group-announcement/chat-announcement/list.md) | GET | `/open-apis/docx/v1/chats/:chat_id/announcement/blocks` | im:chat.announcement:read |
| [获取群公告块的内容](https://open.feishu.cn/document/group/upgraded-group-announcement/chat-announcement-block/get.md) | GET | `/open-apis/docx/v1/chats/:chat_id/announcement/blocks/:block_id` | im:chat.announcement:read |
| [获取所有子块](https://open.feishu.cn/document/group/upgraded-group-announcement/chat-announcement-block/get-2.md) | GET | `/open-apis/docx/v1/chats/:chat_id/announcement/blocks/:block_id/children` | im:chat.announcement:read |
| [在群公告中创建块](https://open.feishu.cn/document/group/upgraded-group-announcement/chat-announcement-block/create.md) | POST | `/open-apis/docx/v1/chats/:chat_id/announcement/blocks/:block_id/children` | im:chat.announcement:write_only |
| [删除群公告中的块](https://open.feishu.cn/document/group/upgraded-group-announcement/chat-announcement-block/batch_delete.md) | DELETE | `/open-apis/docx/v1/chats/:chat_id/announcement/blocks/:block_id/children/batch_delete` | im:chat.announcement:write_only |
| [批量更新群公告块的内容](https://open.feishu.cn/document/group/upgraded-group-announcement/chat-announcement-block/batch_update.md) | PATCH | `/open-apis/docx/v1/chats/:chat_id/announcement/blocks/batch_update` | im:chat.announcement:write_only |
| [获取用户或机器人所在的群列表](https://open.feishu.cn/document/server-docs/group/chat/list.md) | GET | `/open-apis/im/v1/chats` | im:chat<br>im:chat.group_info:readonly<br>im:chat:read<br>im:chat:readonly |
| [创建群](https://open.feishu.cn/document/server-docs/group/chat/create.md) | POST | `/open-apis/im/v1/chats` | im:chat<br>im:chat:create |
| [解散群](https://open.feishu.cn/document/server-docs/group/chat/delete.md) | DELETE | `/open-apis/im/v1/chats/:chat_id` | im:chat<br>im:chat:delete |
| [获取群信息](https://open.feishu.cn/document/server-docs/group/chat/get-2.md) | GET | `/open-apis/im/v1/chats/:chat_id` | im:chat<br>im:chat:read<br>im:chat:readonly |
| [更新群信息](https://open.feishu.cn/document/server-docs/group/chat/update-2.md) | PUT | `/open-apis/im/v1/chats/:chat_id` | im:chat<br>im:chat:update |
| [获取群公告信息](https://open.feishu.cn/document/server-docs/group/chat-announcement/get.md) | GET | `/open-apis/im/v1/chats/:chat_id/announcement` | im:chat<br>im:chat.announcement:read<br>im:chat:readonly |
| [更新群公告信息](https://open.feishu.cn/document/server-docs/group/chat-announcement/patch.md) | PATCH | `/open-apis/im/v1/chats/:chat_id/announcement` | im:chat<br>im:chat.announcement:write_only |
| [添加会话标签页](https://open.feishu.cn/document/server-docs/group/chat-tab/create.md) | POST | `/open-apis/im/v1/chats/:chat_id/chat_tabs` | im:chat<br>im:chat.tabs:write_only |
| [删除会话标签页](https://open.feishu.cn/document/server-docs/group/chat-tab/delete_tabs.md) | DELETE | `/open-apis/im/v1/chats/:chat_id/chat_tabs/delete_tabs` | im:chat<br>im:chat.tabs:write_only |
| [拉取会话标签页](https://open.feishu.cn/document/server-docs/group/chat-tab/list_tabs.md) | GET | `/open-apis/im/v1/chats/:chat_id/chat_tabs/list_tabs` | im:chat<br>im:chat.tabs:read<br>im:chat:readonly |
| [会话标签页排序](https://open.feishu.cn/document/server-docs/group/chat-tab/sort_tabs.md) | POST | `/open-apis/im/v1/chats/:chat_id/chat_tabs/sort_tabs` | im:chat<br>im:chat.tabs:write_only |
| [更新会话标签页](https://open.feishu.cn/document/server-docs/group/chat-tab/update_tabs.md) | POST | `/open-apis/im/v1/chats/:chat_id/chat_tabs/update_tabs` | im:chat<br>im:chat.tabs:write_only |
| [获取群分享链接](https://open.feishu.cn/document/server-docs/group/chat/link.md) | POST | `/open-apis/im/v1/chats/:chat_id/link` | im:chat<br>im:chat:read<br>im:chat:readonly |
| [指定群管理员](https://open.feishu.cn/document/server-docs/group/chat-member/add_managers.md) | POST | `/open-apis/im/v1/chats/:chat_id/managers/add_managers` | im:chat<br>im:chat.managers:write_only |
| [删除群管理员](https://open.feishu.cn/document/server-docs/group/chat-member/delete_managers.md) | POST | `/open-apis/im/v1/chats/:chat_id/managers/delete_managers` | im:chat<br>im:chat.managers:write_only |
| [将用户或机器人移出群聊](https://open.feishu.cn/document/server-docs/group/chat-member/delete.md) | DELETE | `/open-apis/im/v1/chats/:chat_id/members` | im:chat<br>im:chat.members:write_only |
| [获取群成员列表](https://open.feishu.cn/document/server-docs/group/chat-member/get.md) | GET | `/open-apis/im/v1/chats/:chat_id/members` | im:chat<br>im:chat.group_info:readonly<br>im:chat.members:read<br>im:chat:readonly |
| [将用户或机器人拉入群聊](https://open.feishu.cn/document/server-docs/group/chat-member/create.md) | POST | `/open-apis/im/v1/chats/:chat_id/members` | im:chat<br>im:chat.members:write_only |
| [判断用户或机器人是否在群里](https://open.feishu.cn/document/server-docs/group/chat-member/is_in_chat.md) | GET | `/open-apis/im/v1/chats/:chat_id/members/is_in_chat` | im:chat<br>im:chat.group_info:readonly<br>im:chat.members:read<br>im:chat:readonly |
| [用户或机器人主动加入群聊](https://open.feishu.cn/document/server-docs/group/chat-member/me_join.md) | PATCH | `/open-apis/im/v1/chats/:chat_id/members/me_join` | im:chat<br>im:chat.members:write_only |
| [修改群菜单元信息](https://open.feishu.cn/document/server-docs/group/chat-menu_tree/patch.md) | PATCH | `/open-apis/im/v1/chats/:chat_id/menu_items/:menu_item_id` | im:chat<br>im:chat.menu_tree:write_only |
| [删除群菜单](https://open.feishu.cn/document/server-docs/group/chat-menu_tree/delete.md) | DELETE | `/open-apis/im/v1/chats/:chat_id/menu_tree` | im:chat<br>im:chat.menu_tree:write_only |
| [获取群菜单](https://open.feishu.cn/document/server-docs/group/chat-menu_tree/get.md) | GET | `/open-apis/im/v1/chats/:chat_id/menu_tree` | im:chat<br>im:chat.menu_tree:read<br>im:chat:readonly |
| [添加群菜单](https://open.feishu.cn/document/server-docs/group/chat-menu_tree/create.md) | POST | `/open-apis/im/v1/chats/:chat_id/menu_tree` | im:chat<br>im:chat.menu_tree:write_only |
| [排序群菜单](https://open.feishu.cn/document/server-docs/group/chat-menu_tree/sort.md) | POST | `/open-apis/im/v1/chats/:chat_id/menu_tree/sort` | im:chat<br>im:chat.menu_tree:write_only |
| [获取群成员发言权限](https://open.feishu.cn/document/server-docs/group/chat/get.md) | GET | `/open-apis/im/v1/chats/:chat_id/moderation` | im:chat<br>im:chat.moderation:read<br>im:chat:readonly |
| [更新群发言权限](https://open.feishu.cn/document/server-docs/group/chat/update.md) | PUT | `/open-apis/im/v1/chats/:chat_id/moderation` | im:chat<br>im:chat:moderation:write_only |
| [撤销群置顶](https://open.feishu.cn/document/server-docs/group/chat/delete_top_notice.md) | POST | `/open-apis/im/v1/chats/:chat_id/top_notice/delete_top_notice` | im:chat<br>im:chat.top_notice:write_only |
| [更新群置顶](https://open.feishu.cn/document/server-docs/group/chat/put_top_notice.md) | POST | `/open-apis/im/v1/chats/:chat_id/top_notice/put_top_notice` | im:chat<br>im:chat.top_notice:write_only |
| [搜索对用户或机器人可见的群列表](https://open.feishu.cn/document/server-docs/group/chat/search.md) | GET | `/open-apis/im/v1/chats/search` | im:chat<br>im:chat.group_info:readonly<br>im:chat:read<br>im:chat:readonly |

## 飞书 aPaaS（37）

| 接口 | 方法 | 路径 | 权限 |
| --- | --- | --- | --- |
| [查询审计日志详情](https://open.feishu.cn/document/apaas-v1/application-audit_log/get.md) | GET | `/open-apis/apaas/v1/applications/:namespace/audit_log` | app_engine:security.audit_log:read |
| [查询审计日志列表](https://open.feishu.cn/document/apaas-v1/application-audit_log/audit_log_list.md) | GET | `/open-apis/apaas/v1/applications/:namespace/audit_log/audit_log_list` | app_engine:security.audit_log:read |
| [查询数据变更日志详情](https://open.feishu.cn/document/apaas-v1/application-audit_log/data_change_log_detail.md) | GET | `/open-apis/apaas/v1/applications/:namespace/audit_log/data_change_log_detail` | app_engine:security.audit_log:read |
| [查询数据变更日志列表](https://open.feishu.cn/document/apaas-v1/application-audit_log/data_change_logs_list.md) | GET | `/open-apis/apaas/v1/applications/:namespace/audit_log/data_change_logs_list` | app_engine:security.audit_log:read |
| [查询环境变量详情](https://open.feishu.cn/document/apaas-v1/application-environment_variable/get.md) | GET | `/open-apis/apaas/v1/applications/:namespace/environment_variables/:environment_variable_api_name` | app_engine:application.environment_variable:read |
| [查询环境变量列表](https://open.feishu.cn/document/apaas-v1/application-environment_variable/query.md) | POST | `/open-apis/apaas/v1/applications/:namespace/environment_variables/query` | app_engine:application.environment_variable:read |
| [发起流程](https://open.feishu.cn/document/apaas-v1/flow/application-flow/execute.md) | POST | `/open-apis/apaas/v1/applications/:namespace/flows/:flow_id/execute` | app_engine:flow:write |
| [执行函数](https://open.feishu.cn/document/apaas-v1/application-function/invoke.md) | POST | `/open-apis/apaas/v1/applications/:namespace/functions/:function_api_name/invoke` | app_engine:application.function:write |
| [新建记录](https://open.feishu.cn/document/apaas-v1/application-object-record/create.md) | POST | `/open-apis/apaas/v1/applications/:namespace/objects/:object_api_name/records` | app_engine:object.record:write |
| [删除记录](https://open.feishu.cn/document/apaas-v1/application-object-record/delete.md) | DELETE | `/open-apis/apaas/v1/applications/:namespace/objects/:object_api_name/records/:id` | app_engine:object.record:write |
| [编辑记录](https://open.feishu.cn/document/apaas-v1/application-object-record/patch.md) | PATCH | `/open-apis/apaas/v1/applications/:namespace/objects/:object_api_name/records/:id` | app_engine:object.record:write |
| [获取记录详情](https://open.feishu.cn/document/apaas-v1/application-object-record/query.md) | POST | `/open-apis/apaas/v1/applications/:namespace/objects/:object_api_name/records/:id/query` | app_engine:object.record:read |
| [批量新建记录](https://open.feishu.cn/document/apaas-v1/application-object-record/batch_create.md) | POST | `/open-apis/apaas/v1/applications/:namespace/objects/:object_api_name/records/batch_create` | app_engine:object.record:write |
| [批量删除记录](https://open.feishu.cn/document/apaas-v1/application-object-record/batch_delete.md) | DELETE | `/open-apis/apaas/v1/applications/:namespace/objects/:object_api_name/records/batch_delete` | app_engine:object.record:write |
| [查询记录列表](https://open.feishu.cn/document/apaas-v1/application-object-record/batch_query.md) | POST | `/open-apis/apaas/v1/applications/:namespace/objects/:object_api_name/records/batch_query` | app_engine:object.record:read |
| [批量编辑记录](https://open.feishu.cn/document/apaas-v1/application-object-record/batch_update.md) | PATCH | `/open-apis/apaas/v1/applications/:namespace/objects/:object_api_name/records/batch_update` | app_engine:object.record:write |
| [执行 OQL](https://open.feishu.cn/document/apaas-v1/application-object-record/oql_query.md) | POST | `/open-apis/apaas/v1/applications/:namespace/objects/oql_query` | app_engine:object.record:read<br>app_engine:object.record:write |
| [搜索记录](https://open.feishu.cn/document/apaas-v1/application-object-record/search.md) | POST | `/open-apis/apaas/v1/applications/:namespace/objects/search` | app_engine:object.record:read |
| [批量创建记录权限用户授权](https://open.feishu.cn/document/apaas-v1/permission/application-record_permission-member/batch_create_authorization.md) | POST | `/open-apis/apaas/v1/applications/:namespace/record_permissions/:record_permission_api_name/member/batch_create_authorization` | app_engine:record_permission.member:write |
| [批量删除记录权限用户授权](https://open.feishu.cn/document/apaas-v1/permission/application-record_permission-member/batch_remove_authorization.md) | POST | `/open-apis/apaas/v1/applications/:namespace/record_permissions/:record_permission_api_name/member/batch_remove_authorization` | app_engine:record_permission.member:write |
| [查询角色成员信息](https://open.feishu.cn/document/apaas-v1/permission/application-role-member/get.md) | GET | `/open-apis/apaas/v1/applications/:namespace/roles/:role_api_name/member` | app_engine:role:read |
| [批量创建角色成员授权](https://open.feishu.cn/document/apaas-v1/permission/application-role-member/batch_create_authorization.md) | POST | `/open-apis/apaas/v1/applications/:namespace/roles/:role_api_name/member/batch_create_authorization` | app_engine:role.member:write |
| [批量删除角色成员授权](https://open.feishu.cn/document/apaas-v1/permission/application-role-member/batch_remove_authorization.md) | POST | `/open-apis/apaas/v1/applications/:namespace/roles/:role_api_name/member/batch_remove_authorization` | app_engine:role.member:write |
| [撤销人工任务](https://open.feishu.cn/document/apaas-v1/flow/user-task/cancel.md) | POST | `/open-apis/apaas/v1/approval_instances/:approval_instance_id/cancel` | - |
| [人工任务加签](https://open.feishu.cn/document/apaas-v1/flow/user-task/add_assignee.md) | POST | `/open-apis/apaas/v1/approval_tasks/:approval_task_id/add_assignee` | - |
| [同意人工任务](https://open.feishu.cn/document/apaas-v1/flow/user-task/agree.md) | POST | `/open-apis/apaas/v1/approval_tasks/:approval_task_id/agree` | - |
| [拒绝人工任务](https://open.feishu.cn/document/apaas-v1/flow/user-task/reject.md) | POST | `/open-apis/apaas/v1/approval_tasks/:approval_task_id/reject` | - |
| [转交人工任务](https://open.feishu.cn/document/apaas-v1/flow/user-task/transfer.md) | POST | `/open-apis/apaas/v1/approval_tasks/:approval_task_id/transfer` | - |
| [查看应用基本信息](https://open.feishu.cn/document/apaas-v1/app/list.md) | GET | `/open-apis/apaas/v1/apps` | app_engine:apps:read |
| [查询席位活跃详情](https://open.feishu.cn/document/apaas-v1/seat_activity/list.md) | GET | `/open-apis/apaas/v1/seat_activities` | app_engine:seat_activities:read |
| [查询席位分配详情](https://open.feishu.cn/document/apaas-v1/seat_assignment/list.md) | GET | `/open-apis/apaas/v1/seat_assignments` | app_engine:seat_assignments:read |
| [查询人工任务](https://open.feishu.cn/document/apaas-v1/flow/user-task/query.md) | POST | `/open-apis/apaas/v1/user_task/query` | - |
| [抄送人工任务](https://open.feishu.cn/document/apaas-v1/flow/user-task/cc.md) | POST | `/open-apis/apaas/v1/user_tasks/:task_id/cc` | - |
| [基于人工任务发起群聊](https://open.feishu.cn/document/apaas-v1/flow/user-task/chat_group.md) | POST | `/open-apis/apaas/v1/user_tasks/:task_id/chat_group` | - |
| [催办人工任务](https://open.feishu.cn/document/apaas-v1/flow/user-task/expediting.md) | POST | `/open-apis/apaas/v1/user_tasks/:task_id/expediting` | - |
| [退回人工任务](https://open.feishu.cn/document/apaas-v1/flow/user-task/rollback.md) | POST | `/open-apis/apaas/v1/user_tasks/:task_id/rollback` | - |
| [查询人工任务可退回的位置](https://open.feishu.cn/document/apaas-v1/flow/user-task/rollback_points.md) | POST | `/open-apis/apaas/v1/user_tasks/:task_id/rollback_points` | - |

## 消息（34）

| 接口 | 方法 | 路径 | 权限 |
| --- | --- | --- | --- |
| [删除仅特定人可见的消息卡片](https://open.feishu.cn/document/server-docs/im-v1/message-card/delete-message-cards-that-are-only-visible-to-certain-people.md) | POST | `/open-apis/ephemeral/v1/delete` | im:message<br>im:message:send_as_bot<br>im:message:update |
| [发送仅特定人可见的消息卡片](https://open.feishu.cn/document/server-docs/im-v1/message-card/send-message-cards-that-are-only-visible-to-certain-people.md) | POST | `/open-apis/ephemeral/v1/send` | im:message<br>im:message:send_as_bot<br>im:message:update |
| [批量撤回消息](https://open.feishu.cn/document/server-docs/im-v1/batch_message/delete.md) | DELETE | `/open-apis/im/v1/batch_messages/:batch_message_id` | im:message:send_multi_depts<br>im:message:send_multi_users |
| [查询批量消息整体进度](https://open.feishu.cn/document/server-docs/im-v1/batch_message/get_progress.md) | GET | `/open-apis/im/v1/batch_messages/:batch_message_id/get_progress` | im:message:send_multi_depts<br>im:message:send_multi_users |
| [查询批量消息推送和阅读人数](https://open.feishu.cn/document/server-docs/im-v1/batch_message/read_user.md) | GET | `/open-apis/im/v1/batch_messages/:batch_message_id/read_user` | im:message:send_multi_depts<br>im:message:send_multi_users |
| [上传文件](https://open.feishu.cn/document/server-docs/im-v1/file/create.md) | POST | `/open-apis/im/v1/files` | im:resource<br>im:resource:upload |
| [下载文件](https://open.feishu.cn/document/server-docs/im-v1/file/get.md) | GET | `/open-apis/im/v1/files/:file_key` | - |
| [上传图片](https://open.feishu.cn/document/server-docs/im-v1/image/create.md) | POST | `/open-apis/im/v1/images` | im:resource<br>im:resource:upload |
| [下载图片](https://open.feishu.cn/document/server-docs/im-v1/image/get.md) | GET | `/open-apis/im/v1/images/:image_key` | - |
| [获取会话历史消息](https://open.feishu.cn/document/server-docs/im-v1/message/list.md) | GET | `/open-apis/im/v1/messages` | im:message<br>im:message.history:readonly<br>im:message:readonly |
| [发送消息](https://open.feishu.cn/document/server-docs/im-v1/message/create.md) | POST | `/open-apis/im/v1/messages` | im:message<br>im:message:send<br>im:message:send_as_bot |
| [撤回消息](https://open.feishu.cn/document/server-docs/im-v1/message/delete.md) | DELETE | `/open-apis/im/v1/messages/:message_id` | im:message<br>im:message:recall<br>im:message:send_as_bot |
| [获取指定消息的内容](https://open.feishu.cn/document/server-docs/im-v1/message/get.md) | GET | `/open-apis/im/v1/messages/:message_id` | im:message<br>im:message:readonly |
| [更新已发送的消息卡片](https://open.feishu.cn/document/server-docs/im-v1/message-card/patch.md) | PATCH | `/open-apis/im/v1/messages/:message_id` | im:message<br>im:message:send_as_bot<br>im:message:update |
| [编辑消息](https://open.feishu.cn/document/server-docs/im-v1/message/update.md) | PUT | `/open-apis/im/v1/messages/:message_id` | im:message<br>im:message:send_as_bot<br>im:message:update |
| [转发消息](https://open.feishu.cn/document/server-docs/im-v1/message/forward.md) | POST | `/open-apis/im/v1/messages/:message_id/forward` | im:message<br>im:message:send_as_bot |
| [添加跟随气泡](https://open.feishu.cn/document/im-v1/message/push_follow_up.md) | POST | `/open-apis/im/v1/messages/:message_id/push_follow_up` | im:message<br>im:message:send_as_bot |
| [获取消息表情回复](https://open.feishu.cn/document/server-docs/im-v1/message-reaction/list.md) | GET | `/open-apis/im/v1/messages/:message_id/reactions` | im:message.reactions:read<br>im:message:readonly |
| [添加消息表情回复](https://open.feishu.cn/document/server-docs/im-v1/message-reaction/create.md) | POST | `/open-apis/im/v1/messages/:message_id/reactions` | im:message<br>im:message.reactions:write_only |
| [删除消息表情回复](https://open.feishu.cn/document/server-docs/im-v1/message-reaction/delete.md) | DELETE | `/open-apis/im/v1/messages/:message_id/reactions/:reaction_id` | im:message<br>im:message.reactions:write_only |
| [查询消息已读信息](https://open.feishu.cn/document/server-docs/im-v1/message/read_users.md) | GET | `/open-apis/im/v1/messages/:message_id/read_users` | im:message<br>im:message:basic<br>im:message:readonly |
| [回复消息](https://open.feishu.cn/document/server-docs/im-v1/message/reply.md) | POST | `/open-apis/im/v1/messages/:message_id/reply` | im:message<br>im:message:send<br>im:message:send_as_bot |
| [获取消息中的资源文件](https://open.feishu.cn/document/server-docs/im-v1/message/get-2.md) | GET | `/open-apis/im/v1/messages/:message_id/resources/:file_key` | im:message<br>im:message.history:readonly<br>im:message:readonly |
| [发送应用内加急](https://open.feishu.cn/document/server-docs/im-v1/buzz-messages/urgent_app.md) | PATCH | `/open-apis/im/v1/messages/:message_id/urgent_app` | im:message.urgent<br>im:message.urgent:app_send |
| [发送电话加急](https://open.feishu.cn/document/server-docs/im-v1/buzz-messages/urgent_phone.md) | PATCH | `/open-apis/im/v1/messages/:message_id/urgent_phone` | im:message.urgent:phone<br>im:message.urgent:phone_send |
| [发送短信加急](https://open.feishu.cn/document/server-docs/im-v1/buzz-messages/urgent_sms.md) | PATCH | `/open-apis/im/v1/messages/:message_id/urgent_sms` | im:message.urgent:sms<br>im:message.urgent:sms_send |
| [合并转发消息](https://open.feishu.cn/document/server-docs/im-v1/message/merge_forward.md) | POST | `/open-apis/im/v1/messages/merge_forward` | im:message<br>im:message:send_as_bot |
| [获取群内 Pin 消息](https://open.feishu.cn/document/server-docs/im-v1/pin/list.md) | GET | `/open-apis/im/v1/pins` | im:message<br>im:message.pins:read<br>im:message:readonly |
| [Pin 消息](https://open.feishu.cn/document/server-docs/im-v1/pin/create.md) | POST | `/open-apis/im/v1/pins` | im:message<br>im:message.pins:write_only<br>im:message:send_as_bot |
| [移除 Pin 消息](https://open.feishu.cn/document/server-docs/im-v1/pin/delete.md) | DELETE | `/open-apis/im/v1/pins/:message_id` | im:message<br>im:message.pins:write_only<br>im:message:send_as_bot |
| [转发话题](https://open.feishu.cn/document/im-v1/message/forward-2.md) | POST | `/open-apis/im/v1/threads/:thread_id/forward` | im:message<br>im:message:send_as_bot |
| [更新 URL 预览](https://open.feishu.cn/document/im-v1/url_preview/batch_update.md) | POST | `/open-apis/im/v2/url_previews/batch_update` | im:url_preview.update |
| [延时更新消息卡片](https://open.feishu.cn/document/server-docs/im-v1/message-card/delay-update-message-card.md) | POST | `/open-apis/interactive/v1/card/update` | im:message<br>im:message:send_as_bot<br>im:message:update |
| [批量发送消息](https://open.feishu.cn/document/server-docs/im-v1/batch_message/send-messages-in-batches.md) | POST | `/open-apis/message/v4/batch_send/` | im:message<br>im:message:send_as_bot<br>im:message:send_multi_depts<br>im:message:send_multi_users |

## 审批（31）

| 接口 | 方法 | 路径 | 权限 |
| --- | --- | --- | --- |
| [发送审批 Bot 消息](https://open.feishu.cn/document/server-docs/approval-v4/message/send-bot-messages.md) | POST | `/open-apis/approval/v1/message/send` | approval:approval:readonly |
| [更新审批 Bot 消息](https://open.feishu.cn/document/server-docs/approval-v4/message/update-bot-messages.md) | POST | `/open-apis/approval/v1/message/update` | approval:approval:readonly |
| [创建审批定义](https://open.feishu.cn/document/server-docs/approval-v4/approval/create.md) | POST | `/open-apis/approval/v4/approvals` | approval:approval<br>approval:definition |
| [查看指定审批定义](https://open.feishu.cn/document/server-docs/approval-v4/approval/get.md) | GET | `/open-apis/approval/v4/approvals/:approval_code` | approval:approval<br>approval:approval:readonly<br>approval:definition |
| [订阅审批事件](https://open.feishu.cn/document/server-docs/approval-v4/event/event-interface/subscribe.md) | POST | `/open-apis/approval/v4/approvals/:approval_code/subscribe` | approval:approval<br>approval:definition |
| [取消订阅审批事件](https://open.feishu.cn/document/server-docs/approval-v4/event/event-interface/unsubscribe.md) | POST | `/open-apis/approval/v4/approvals/:approval_code/unsubscribe` | approval:approval<br>approval:definition |
| [创建三方审批定义](https://open.feishu.cn/document/server-docs/approval-v4/external_approval/create.md) | POST | `/open-apis/approval/v4/external_approvals` | approval:approval<br>approval:external_approval |
| [查看指定三方审批定义](https://open.feishu.cn/document/approval-v4/external_approval/get.md) | GET | `/open-apis/approval/v4/external_approvals/:approval_code` | approval:approval<br>approval:external_approval |
| [同步三方审批实例](https://open.feishu.cn/document/server-docs/approval-v4/external_instance/create.md) | POST | `/open-apis/approval/v4/external_instances` | approval:approval<br>approval:external_instance |
| [校验三方审批实例](https://open.feishu.cn/document/server-docs/approval-v4/external_instance/check.md) | POST | `/open-apis/approval/v4/external_instances/check` | approval:approval<br>approval:approval:readonly<br>approval:external_instance |
| [获取三方审批任务状态](https://open.feishu.cn/document/server-docs/approval-v4/external_task/list.md) | GET | `/open-apis/approval/v4/external_tasks` | approval:approval<br>approval:approval:readonly<br>approval:external_task |
| [批量获取审批实例 ID](https://open.feishu.cn/document/server-docs/approval-v4/instance/list.md) | GET | `/open-apis/approval/v4/instances` | approval:approval<br>approval:approval:readonly<br>approval:instance |
| [创建审批实例](https://open.feishu.cn/document/server-docs/approval-v4/instance/create.md) | POST | `/open-apis/approval/v4/instances` | approval:approval<br>approval:instance |
| [获取单个审批实例详情](https://open.feishu.cn/document/server-docs/approval-v4/instance/get.md) | GET | `/open-apis/approval/v4/instances/:instance_id` | approval:approval<br>approval:approval:readonly<br>approval:instance |
| [获取评论](https://open.feishu.cn/document/server-docs/approval-v4/instance-comment/list.md) | GET | `/open-apis/approval/v4/instances/:instance_id/comments` | approval:approval<br>approval:approval:readonly<br>approval:instance.comment |
| [创建评论](https://open.feishu.cn/document/server-docs/approval-v4/instance-comment/create.md) | POST | `/open-apis/approval/v4/instances/:instance_id/comments` | approval:approval<br>approval:instance.comment |
| [删除评论](https://open.feishu.cn/document/server-docs/approval-v4/instance-comment/delete.md) | DELETE | `/open-apis/approval/v4/instances/:instance_id/comments/:comment_id` | approval:approval<br>approval:instance.comment |
| [清空评论](https://open.feishu.cn/document/server-docs/approval-v4/instance-comment/remove.md) | POST | `/open-apis/approval/v4/instances/:instance_id/comments/remove` | approval:approval<br>approval:instance.comment |
| [审批任务加签](https://open.feishu.cn/document/server-docs/approval-v4/task/approval-task-addsign.md) | POST | `/open-apis/approval/v4/instances/add_sign` | approval:approval:readonly |
| [撤回审批实例](https://open.feishu.cn/document/server-docs/approval-v4/instance/cancel.md) | POST | `/open-apis/approval/v4/instances/cancel` | approval:approval<br>approval:approval:readonly<br>approval:instance |
| [抄送审批实例](https://open.feishu.cn/document/server-docs/approval-v4/instance/cc.md) | POST | `/open-apis/approval/v4/instances/cc` | approval:approval<br>approval:approval:readonly<br>approval:instance |
| [预览审批流程](https://open.feishu.cn/document/server-docs/approval-v4/instance/approval-preview.md) | POST | `/open-apis/approval/v4/instances/preview` | approval:approval:readonly |
| [查询实例列表](https://open.feishu.cn/document/server-docs/approval-v4/approval-search/query-2.md) | POST | `/open-apis/approval/v4/instances/query` | approval:approval.list:readonly |
| [查询抄送列表](https://open.feishu.cn/document/server-docs/approval-v4/approval-search/search_cc.md) | POST | `/open-apis/approval/v4/instances/search_cc` | approval:approval.list:readonly |
| [退回审批任务](https://open.feishu.cn/document/server-docs/approval-v4/task/specified_rollback.md) | POST | `/open-apis/approval/v4/instances/specified_rollback` | approval:approval<br>approval:approval:readonly<br>approval:task |
| [同意审批任务](https://open.feishu.cn/document/server-docs/approval-v4/task/approve.md) | POST | `/open-apis/approval/v4/tasks/approve` | approval:approval<br>approval:approval:readonly<br>approval:task |
| [查询用户的任务列表](https://open.feishu.cn/document/server-docs/approval-v4/approval-search/query.md) | GET | `/open-apis/approval/v4/tasks/query` | approval:approval:readonly |
| [拒绝审批任务](https://open.feishu.cn/document/server-docs/approval-v4/task/reject.md) | POST | `/open-apis/approval/v4/tasks/reject` | approval:approval<br>approval:approval:readonly<br>approval:task |
| [重新提交审批任务](https://open.feishu.cn/document/server-docs/approval-v4/task/resubmit.md) | POST | `/open-apis/approval/v4/tasks/resubmit` | approval:approval<br>approval:approval:readonly<br>approval:task |
| [查询任务列表](https://open.feishu.cn/document/server-docs/approval-v4/approval-search/search.md) | POST | `/open-apis/approval/v4/tasks/search` | approval:approval.list:readonly<br>approval:approval:readonly |
| [转交审批任务](https://open.feishu.cn/document/server-docs/approval-v4/task/transfer.md) | POST | `/open-apis/approval/v4/tasks/transfer` | approval:approval<br>approval:approval:readonly<br>approval:task |

### 只读便捷层（不碰增删改）

在全量端点之上提供人工便捷层 `feishu_api/approval_read_endpoints.py`，**仅封装查询 / 读取接口**：默认 `client=None` 时 dry-run 返回 `ApprovalRequest`（不联网），传入 `FeishuClient` 时真实调用并返回响应体的 `data`。**不含**创建 / 更新 / 删除 / 撤回 / 同意 / 拒绝 / 转交 / 加签 / 退回 / 抄送 / 订阅等写操作（写操作请使用全量层 `approval_endpoints.py`）。

注册入口：`from feishu_api.endpoints import get_group; ep = get_group("approval_read")`。

| 便捷层方法 | 接口 | 方法 | 路径 | 权限（满足任一） |
| --- | --- | --- | --- | --- |
| `get_approval` | 查看指定审批定义 | GET | `/open-apis/approval/v4/approvals/:approval_code` | approval:approval / approval:approval:readonly / approval:definition |
| `list_instance_codes` | 批量获取审批实例 ID | GET | `/open-apis/approval/v4/instances` | approval:approval / approval:approval:readonly / approval:instance |
| `get_instance` | 获取单个审批实例详情 | GET | `/open-apis/approval/v4/instances/:instance_id` | approval:approval / approval:approval:readonly / approval:instance |
| `list_comments` | 获取评论 | GET | `/open-apis/approval/v4/instances/:instance_id/comments` | approval:approval / approval:approval:readonly / approval:instance.comment |
| `query_instances` | 查询实例列表 | POST | `/open-apis/approval/v4/instances/query` | approval:approval.list:readonly |
| `search_cc` | 查询抄送列表 | POST | `/open-apis/approval/v4/instances/search_cc` | approval:approval.list:readonly |
| `preview_instance` | 预览审批流程 | POST | `/open-apis/approval/v4/instances/preview` | approval:approval:readonly |
| `query_user_tasks` | 查询用户的任务列表 | GET | `/open-apis/approval/v4/tasks/query` | approval:approval:readonly |
| `search_tasks` | 查询任务列表 | POST | `/open-apis/approval/v4/tasks/search` | approval:approval.list:readonly / approval:approval:readonly |
| `get_external_approval` | 查看指定三方审批定义 | GET | `/open-apis/approval/v4/external_approvals/:approval_code` | approval:approval / approval:external_approval |
| `list_external_tasks` | 获取三方审批任务状态 | GET | `/open-apis/approval/v4/external_tasks` | approval:approval / approval:approval:readonly / approval:external_task |

> 说明：`instances/query`、`tasks/search`、`instances/search_cc`、`instances/preview` 虽为 POST，但语义仅为查询或预览，不产生数据变更，故纳入只读层。

## 应用信息（29）

| 接口 | 方法 | 路径 | 权限 |
| --- | --- | --- | --- |
| [获取用户可用的应用](https://open.feishu.cn/document/server-docs/application-v6/admin/obtain-the-apps-available-to-a-user.md) | GET | `/open-apis/application/v1/user/visible_apps` | - |
| [获取应用在企业内的可用范围](https://open.feishu.cn/document/server-docs/application-v6/admin/obtain-the-app-availability-in-an-organization.md) | GET | `/open-apis/application/v2/app/visibility` | admin:app.info:readonly |
| [校验应用管理员](https://open.feishu.cn/document/server-docs/application-v6/admin/verify-app-admin.md) | GET | `/open-apis/application/v3/is_user_admin` | admin:app.admin:check<br>admin:app.admin:readonly |
| [更新应用红点](https://open.feishu.cn/document/server-docs/application-v6/app_badge/set.md) | POST | `/open-apis/application/v6/app_badge/set` | contact:user.employee_id:readonly |
| [获取企业安装的应用](https://open.feishu.cn/document/application-v6/admin/list.md) | GET | `/open-apis/application/v6/applications` | admin:app.info:readonly |
| [获取应用信息](https://open.feishu.cn/document/server-docs/application-v6/application/get.md) | GET | `/open-apis/application/v6/applications/:app_id` | admin:app.info:readonly<br>application:application:self_manage |
| [更新应用分组信息](https://open.feishu.cn/document/server-docs/application-v6/application/patch.md) | PATCH | `/open-apis/application/v6/applications/:app_id` | admin:app.category:update<br>application:application |
| [获取多部门应用使用概览](https://open.feishu.cn/document/server-docs/application-v6/app-usage/department_overview.md) | POST | `/open-apis/application/v6/applications/:app_id/app_usage/department_overview` | application:application.app_usage_stats.overview:readonly |
| [获取消息推送概览](https://open.feishu.cn/document/server-docs/application-v6/app-usage/message_push_overview.md) | POST | `/open-apis/application/v6/applications/:app_id/app_usage/message_push_overview` | application:application.app_message_stats.overview:readonly |
| [获取应用使用概览](https://open.feishu.cn/document/server-docs/application-v6/app-usage/overview.md) | POST | `/open-apis/application/v6/applications/:app_id/app_usage/overview` | application:application.app_usage_stats.overview:readonly |
| [获取应用版本列表](https://open.feishu.cn/document/server-docs/application-v6/application/list.md) | GET | `/open-apis/application/v6/applications/:app_id/app_versions` | application:application.app_version:readonly<br>application:application:self_manage |
| [获取应用版本信息](https://open.feishu.cn/document/server-docs/application-v6/application/get-2.md) | GET | `/open-apis/application/v6/applications/:app_id/app_versions/:version_id` | application:application.app_version:readonly<br>application:application:self_manage |
| [更新应用审核状态](https://open.feishu.cn/document/server-docs/application-v6/application/patch-2.md) | PATCH | `/open-apis/application/v6/applications/:app_id/app_versions/:version_id` | application:application.app_version |
| [获取应用版本中开发者申请的通讯录权限范围](https://open.feishu.cn/document/server-docs/application-v6/application/contacts_range_suggest.md) | GET | `/open-apis/application/v6/applications/:app_id/app_versions/:version_id/contacts_range_suggest` | application:application.app_version:readonly<br>application:application:self_manage |
| [获取应用协作者列表](https://open.feishu.cn/document/application-v6/application/get-3.md) | GET | `/open-apis/application/v6/applications/:app_id/collaborators` | admin:app.info:readonly<br>application:application:self_manage |
| [更新应用协作者](https://open.feishu.cn/document/application-v6/application/update.md) | PUT | `/open-apis/application/v6/applications/:app_id/collaborators` | application:application.collaborators:write |
| [更新应用通讯录权限范围配置](https://open.feishu.cn/document/application-v6/admin/patch-4.md) | PATCH | `/open-apis/application/v6/applications/:app_id/contacts_range` | application:application.contacts_range:write |
| [获取应用通讯录权限范围配置](https://open.feishu.cn/document/server-docs/application-v6/admin/contacts_range_configuration.md) | GET | `/open-apis/application/v6/applications/:app_id/contacts_range_configuration` | admin:app.info:readonly |
| [获取应用反馈列表](https://open.feishu.cn/document/server-docs/application-v6/application-feedback/list.md) | GET | `/open-apis/application/v6/applications/:app_id/feedbacks` | application:application.feedback.feedback_info |
| [更新应用反馈](https://open.feishu.cn/document/server-docs/application-v6/application-feedback/patch.md) | PATCH | `/open-apis/application/v6/applications/:app_id/feedbacks/:feedback_id` | application:application.feedback.feedback_info |
| [启停用应用](https://open.feishu.cn/document/application-v6/admin/update.md) | PUT | `/open-apis/application/v6/applications/:app_id/management` | admin:app.enable:write |
| [转移应用所有者](https://open.feishu.cn/document/application-v6/application/update-2.md) | PUT | `/open-apis/application/v6/applications/:app_id/owner` | application:application.collaborators:write |
| [更新应用可用范围](https://open.feishu.cn/document/application-v6/admin/patch-5.md) | PATCH | `/open-apis/application/v6/applications/:app_id/visibility` | admin:app.visibility |
| [查询用户或部门是否在应用的可用或禁用名单](https://open.feishu.cn/document/server-docs/application-v6/admin/check_white_black_list.md) | POST | `/open-apis/application/v6/applications/:app_id/visibility/check_white_black_list` | admin:app.info:readonly<br>application:application:self_manage |
| [查看待审核的应用列表](https://open.feishu.cn/document/server-docs/application-v6/application/underauditlist.md) | GET | `/open-apis/application/v6/applications/underauditlist` | admin:app.info:readonly |
| [查询租户授权状态](https://open.feishu.cn/document/application-v6/scope/list.md) | GET | `/open-apis/application/v6/scopes` | - |
| [向管理员申请授权](https://open.feishu.cn/document/application-v6/scope/apply.md) | POST | `/open-apis/application/v6/scopes/apply` | - |
| [查询订单详情](https://open.feishu.cn/document/server-docs/application-v6/appstore-paid-info/query-order-information.md) | GET | `/open-apis/pay/v1/order/get` | - |
| [查询应用管理员列表](https://open.feishu.cn/document/server-docs/application-v6/admin/query-app-administrator-list.md) | GET | `/open-apis/user/v4/app_admin_user/list` | admin:app.admin:readonly<br>admin:app.admin_id:readonly |

## AI 能力（23）

| 接口 | 方法 | 路径 | 权限 |
| --- | --- | --- | --- |
| [识别文件中的银行卡](https://open.feishu.cn/document/ai/document_ai-v1/bank_card/recognize.md) | POST | `/open-apis/document_ai/v1/bank_card/recognize` | document_ai:bank_card:recognize |
| [识别文件中的名片](https://open.feishu.cn/document/server-docs/ai/document_ai-v1/business_card/recognize.md) | POST | `/open-apis/document_ai/v1/business_card/recognize` | document_ai:business_card:recognize |
| [识别文件中的营业执照](https://open.feishu.cn/document/ai/document_ai-v1/business_license/recognize.md) | POST | `/open-apis/document_ai/v1/business_license/recognize` | document_ai:business_license:recognize |
| [识别文件中的中国护照](https://open.feishu.cn/document/ai/document_ai-v1/chinese_passport/recognize.md) | POST | `/open-apis/document_ai/v1/chinese_passport/recognize` | document_ai:chinese_passport:recognize |
| [提取文件中的合同字段](https://open.feishu.cn/document/server-docs/ai/document_ai-v1/contract/field_extraction.md) | POST | `/open-apis/document_ai/v1/contract/field_extraction` | document_ai:contract:field_extract |
| [识别文件中的驾驶证](https://open.feishu.cn/document/ai/document_ai-v1/driving_license/recognize.md) | POST | `/open-apis/document_ai/v1/driving_license/recognize` | document_ai:driving_license:recognize |
| [识别文件中的食品经营许可证](https://open.feishu.cn/document/ai/document_ai-v1/food_manage_license/recognize.md) | POST | `/open-apis/document_ai/v1/food_manage_license/recognize` | document_ai:food_manage_license:recognize |
| [识别文件中的食品生产许可证](https://open.feishu.cn/document/ai/document_ai-v1/food_produce_license/recognize.md) | POST | `/open-apis/document_ai/v1/food_produce_license/recognize` | document_ai:food_produce_license:recoginze |
| [识别文件中的健康证](https://open.feishu.cn/document/ai/document_ai-v1/health_certificate/recognize.md) | POST | `/open-apis/document_ai/v1/health_certificate/recognize` | document_ai:health_certificate:recognize |
| [识别文件中的港澳居民来往内地通行证](https://open.feishu.cn/document/ai/document_ai-v1/hkm_mainland_travel_permit/recognize.md) | POST | `/open-apis/document_ai/v1/hkm_mainland_travel_permit/recognize` | document_ai:hkm_mainland_travel_permit:recognize |
| [识别文件中的身份证](https://open.feishu.cn/document/ai/document_ai-v1/id_card/recognize.md) | POST | `/open-apis/document_ai/v1/id_card/recognize` | document_ai:id_card:recognize |
| [识别文件中的简历信息](https://open.feishu.cn/document/ai/document_ai-v1/resume/parse.md) | POST | `/open-apis/document_ai/v1/resume/parse` | document_ai:resume:recognize |
| [识别文件中的出租车发票](https://open.feishu.cn/document/ai/document_ai-v1/taxi_invoice/recognize.md) | POST | `/open-apis/document_ai/v1/taxi_invoice/recognize` | document_ai:taxi_invoice:recognize |
| [识别文件中的火车票](https://open.feishu.cn/document/ai/document_ai-v1/train_invoice/recognize.md) | POST | `/open-apis/document_ai/v1/train_invoice/recognize` | document_ai:train_invoice:recognize |
| [识别文件中的台湾居民来往大陆通行证](https://open.feishu.cn/document/ai/document_ai-v1/tw_mainland_travel_permit/recognize.md) | POST | `/open-apis/document_ai/v1/tw_mainland_travel_permit/recognize` | document_ai:tw_mainland_travel_permit:recognize |
| [识别文件中的增值税发票](https://open.feishu.cn/document/ai/document_ai-v1/vat_invoice/recognize.md) | POST | `/open-apis/document_ai/v1/vat_invoice/recognize` | document_ai:vat_invoice:recognize |
| [识别文件中的机动车发票](https://open.feishu.cn/document/ai/document_ai-v1/vehicle_invoice/recognize.md) | POST | `/open-apis/document_ai/v1/vehicle_invoice/recognize` | document_ai:vehicle_invoice:recognize |
| [识别文件中的行驶证](https://open.feishu.cn/document/ai/document_ai-v1/vehicle_license/recognize.md) | POST | `/open-apis/document_ai/v1/vehicle_license/recognize` | document_ai:vehicle_license:recognize |
| [识别图片中的文字](https://open.feishu.cn/document/server-docs/ai/optical_char_recognition-v1/basic_recognize.md) | POST | `/open-apis/optical_char_recognition/v1/image/basic_recognize` | optical_char_recognition:image |
| [识别语音文件](https://open.feishu.cn/document/server-docs/ai/speech_to_text-v1/file_recognize.md) | POST | `/open-apis/speech_to_text/v1/speech/file_recognize` | speech_to_text:speech |
| [识别流式语音](https://open.feishu.cn/document/server-docs/ai/speech_to_text-v1/stream_recognize.md) | POST | `/open-apis/speech_to_text/v1/speech/stream_recognize` | speech_to_text:speech |
| [识别文本语种](https://open.feishu.cn/document/server-docs/ai/translation-v1/detect.md) | POST | `/open-apis/translation/v1/text/detect` | translation:text |
| [翻译文本](https://open.feishu.cn/document/server-docs/ai/translation-v1/translate.md) | POST | `/open-apis/translation/v1/text/translate` | translation:text |

## 飞书 Aily（21）

| 接口 | 方法 | 路径 | 权限 |
| --- | --- | --- | --- |
| [获取数据知识分类列表](https://open.feishu.cn/document/aily-v1/data-knowledge/data-knowledge-management/list-2.md) | GET | `/open-apis/aily/v1/apps/:app_id/data_asset_tags` | aily:data_asset:read |
| [查询数据知识列表](https://open.feishu.cn/document/aily-v1/data-knowledge/data-knowledge-management/list.md) | GET | `/open-apis/aily/v1/apps/:app_id/data_assets` | aily:data_asset:read |
| [创建数据知识](https://open.feishu.cn/document/aily-v1/data-knowledge/data-knowledge-management/create.md) | POST | `/open-apis/aily/v1/apps/:app_id/data_assets` | aily:data_asset:write |
| [删除数据知识](https://open.feishu.cn/document/aily-v1/data-knowledge/data-knowledge-management/delete.md) | DELETE | `/open-apis/aily/v1/apps/:app_id/data_assets/:data_asset_id` | aily:data_asset:write |
| [获取数据知识](https://open.feishu.cn/document/aily-v1/data-knowledge/data-knowledge-management/get.md) | GET | `/open-apis/aily/v1/apps/:app_id/data_assets/:data_asset_id` | aily:data_asset:read |
| [上传文件用于数据知识管理](https://open.feishu.cn/document/aily-v1/data-knowledge/data-knowledge-management/upload_file.md) | POST | `/open-apis/aily/v1/apps/:app_id/data_assets/upload_file` | aily:data_asset:upload_file |
| [执行数据知识问答](https://open.feishu.cn/document/aily-v1/data-knowledge/ask.md) | POST | `/open-apis/aily/v1/apps/:app_id/knowledges/ask` | aily:knowledge:ask |
| [查询技能列表](https://open.feishu.cn/document/aily-v1/app-skill/list.md) | GET | `/open-apis/aily/v1/apps/:app_id/skills` | aily:skill:read |
| [获取技能信息](https://open.feishu.cn/document/aily-v1/app-skill/get.md) | GET | `/open-apis/aily/v1/apps/:app_id/skills/:skill_id` | aily:skill:read |
| [调用技能](https://open.feishu.cn/document/aily-v1/app-skill/start.md) | POST | `/open-apis/aily/v1/apps/:app_id/skills/:skill_id/start` | aily:skill:write |
| [创建会话](https://open.feishu.cn/document/aily-v1/aily_session/create.md) | POST | `/open-apis/aily/v1/sessions` | aily:session:write |
| [删除会话](https://open.feishu.cn/document/aily-v1/aily_session/delete.md) | DELETE | `/open-apis/aily/v1/sessions/:aily_session_id` | aily:session:write |
| [获取会话](https://open.feishu.cn/document/aily-v1/aily_session/get.md) | GET | `/open-apis/aily/v1/sessions/:aily_session_id` | aily:session:read |
| [更新会话](https://open.feishu.cn/document/aily-v1/aily_session/update.md) | PUT | `/open-apis/aily/v1/sessions/:aily_session_id` | aily:session:write |
| [列出 Aily 消息](https://open.feishu.cn/document/aily-v1/aily_session-aily_message/list.md) | GET | `/open-apis/aily/v1/sessions/:aily_session_id/messages` | aily:message:read |
| [发送 Aily 消息](https://open.feishu.cn/document/aily-v1/aily_session-aily_message/create.md) | POST | `/open-apis/aily/v1/sessions/:aily_session_id/messages` | aily:message:write |
| [获取 Aily 消息](https://open.feishu.cn/document/aily-v1/aily_session-aily_message/get.md) | GET | `/open-apis/aily/v1/sessions/:aily_session_id/messages/:aily_message_id` | aily:message:read |
| [列出运行](https://open.feishu.cn/document/aily-v1/aily_session-run/list.md) | GET | `/open-apis/aily/v1/sessions/:aily_session_id/runs` | aily:run:read |
| [创建运行](https://open.feishu.cn/document/aily-v1/aily_session-run/create.md) | POST | `/open-apis/aily/v1/sessions/:aily_session_id/runs` | aily:run:write |
| [获取运行](https://open.feishu.cn/document/aily-v1/aily_session-run/get.md) | GET | `/open-apis/aily/v1/sessions/:aily_session_id/runs/:run_id` | aily:run:read |
| [取消运行](https://open.feishu.cn/document/aily-v1/aily_session-run/cancel.md) | POST | `/open-apis/aily/v1/sessions/:aily_session_id/runs/:run_id/cancel` | aily:run:write |

## 绩效（20）

| 接口 | 方法 | 路径 | 权限 |
| --- | --- | --- | --- |
| [获取绩效结果](https://open.feishu.cn/document/server-docs/performance-v1/query.md) | POST | `/open-apis/performance/v1/review_datas/query` | performance:performance<br>performance:performance:readonly |
| [获取周期列表](https://open.feishu.cn/document/performance-v1/review_config/semester_activity/semester/list.md) | GET | `/open-apis/performance/v1/semesters` | performance:performance<br>performance:performance:readonly<br>performance:semester:read |
| [获取周期任务（全部用户）](https://open.feishu.cn/document/performance-v1/stage_task/find_by_page.md) | POST | `/open-apis/performance/v1/stage_tasks/find_by_page` | performance:performance<br>performance:performance:readonly |
| [获取周期任务（指定用户）](https://open.feishu.cn/document/performance-v1/stage_task/find_by_user_list.md) | POST | `/open-apis/performance/v1/stage_tasks/find_by_user_list` | performance:performance<br>performance:performance:readonly |
| [获取项目列表](https://open.feishu.cn/document/performance-v1/review_config/semester_activity/activity/query.md) | POST | `/open-apis/performance/v2/activity/query` | performance:performance<br>performance:performance:readonly<br>performance:semester_activity:read |
| [批量删除补充信息](https://open.feishu.cn/document/performance-v1/review_config/semester_activity/additional_information/delete.md) | DELETE | `/open-apis/performance/v2/additional_informations/batch` | performance:performance<br>performance:semester_activity:write |
| [批量导入补充信息](https://open.feishu.cn/document/performance-v1/review_config/semester_activity/additional_information/import.md) | POST | `/open-apis/performance/v2/additional_informations/import` | performance:performance<br>performance:semester_activity:write |
| [批量查询补充信息](https://open.feishu.cn/document/performance-v1/review_config/semester_activity/additional_information/query.md) | POST | `/open-apis/performance/v2/additional_informations/query` | performance:performance<br>performance:performance:readonly<br>performance:semester_activity:read<br>performance:semester_activity:write |
| [获取评估项列表](https://open.feishu.cn/document/performance-v1/review_config/review_template/query-3.md) | POST | `/open-apis/performance/v2/indicators/query` | performance:performance<br>performance:performance:readonly<br>performance:review_template:read |
| [录入被评估人关键指标数据](https://open.feishu.cn/document/performance-v1/metric_detail/import.md) | POST | `/open-apis/performance/v2/metric_details/import` | performance:metric:write |
| [获取被评估人关键指标结果](https://open.feishu.cn/document/performance-v1/metric_detail/query.md) | POST | `/open-apis/performance/v2/metric_details/query` | performance:metric:read<br>performance:metric:write |
| [获取指标字段列表](https://open.feishu.cn/document/performance-v1/review_config/metric_template/query-2.md) | POST | `/open-apis/performance/v2/metric_fields/query` | performance:metric:read<br>performance:metric:write<br>performance:metric_lib:read |
| [获取指标列表](https://open.feishu.cn/document/performance-v1/review_config/metric_template/query-3.md) | POST | `/open-apis/performance/v2/metric_libs/query` | performance:metric:read<br>performance:metric:write<br>performance:metric_lib:read |
| [获取指标标签列表](https://open.feishu.cn/document/performance-v1/review_config/metric_template/list.md) | GET | `/open-apis/performance/v2/metric_tags` | performance:metric:read<br>performance:metric:write<br>performance:metric_lib:read |
| [获取指标模板列表](https://open.feishu.cn/document/performance-v1/review_config/metric_template/query.md) | POST | `/open-apis/performance/v2/metric_templates/query` | performance:metric:read<br>performance:metric:write<br>performance:metric_lib:read |
| [获取标签填写题配置](https://open.feishu.cn/document/performance-v1/review_config/review_template/query-2.md) | POST | `/open-apis/performance/v2/questions/query` | performance:performance<br>performance:performance:readonly<br>performance:review_template:read |
| [获取绩效详情数据](https://open.feishu.cn/document/performance-v1/review_data/query-2.md) | POST | `/open-apis/performance/v2/review_datas/query` | performance:performance<br>performance:performance:readonly |
| [获取绩效模板配置](https://open.feishu.cn/document/performance-v1/review_config/review_template/query.md) | POST | `/open-apis/performance/v2/review_templates/query` | performance:performance<br>performance:performance:readonly<br>performance:review_template:read |
| [获取被评估人信息](https://open.feishu.cn/document/performance-v1/review_config/semester_activity/reviewee/query.md) | POST | `/open-apis/performance/v2/reviewees/query` | performance:performance<br>performance:performance:readonly<br>performance:semester_user:read |
| [更新人员组成员](https://open.feishu.cn/document/performance-v1/review_config/semester_activity/user_group_user_rel/write.md) | POST | `/open-apis/performance/v2/user_group_user_rels/write` | performance:semester_activity:write |

## 搜索（15）

| 接口 | 方法 | 路径 | 权限 |
| --- | --- | --- | --- |
| [搜索应用](https://open.feishu.cn/document/server-docs/search-v2/suite-search/create-2.md) | POST | `/open-apis/search/v2/app` | search:app |
| [批量获取数据源](https://open.feishu.cn/document/server-docs/search-v2/open-search/data_source/list.md) | GET | `/open-apis/search/v2/data_sources` | search:data_source<br>search:data_source:readonly |
| [创建数据源](https://open.feishu.cn/document/server-docs/search-v2/open-search/data_source/create.md) | POST | `/open-apis/search/v2/data_sources` | search:data_source |
| [删除数据源](https://open.feishu.cn/document/server-docs/search-v2/open-search/data_source/delete.md) | DELETE | `/open-apis/search/v2/data_sources/:data_source_id` | search:data_source |
| [获取数据源](https://open.feishu.cn/document/server-docs/search-v2/open-search/data_source/get.md) | GET | `/open-apis/search/v2/data_sources/:data_source_id` | search:data_source<br>search:data_source:readonly |
| [修改数据源](https://open.feishu.cn/document/server-docs/search-v2/open-search/data_source/patch.md) | PATCH | `/open-apis/search/v2/data_sources/:data_source_id` | search:data_source |
| [为指定数据项创建索引](https://open.feishu.cn/document/server-docs/search-v2/open-search/data_source-item/create.md) | POST | `/open-apis/search/v2/data_sources/:data_source_id/items` | search:data_source |
| [删除数据项](https://open.feishu.cn/document/server-docs/search-v2/open-search/data_source-item/delete.md) | DELETE | `/open-apis/search/v2/data_sources/:data_source_id/items/:item_id` | search:data_source |
| [查询指定数据项](https://open.feishu.cn/document/server-docs/search-v2/open-search/data_source-item/get.md) | GET | `/open-apis/search/v2/data_sources/:data_source_id/items/:item_id` | search:data_item:readonly<br>search:data_source<br>search:data_source:readonly |
| [批量为数据项创建索引](https://open.feishu.cn/document/server-docs/search-v2/open-search/data_source-item/batch_create.md) | POST | `/open-apis/search/v2/data_sources/:data_source_id/items/batch_create` | search:data_source |
| [搜索消息](https://open.feishu.cn/document/server-docs/search-v2/suite-search/create.md) | POST | `/open-apis/search/v2/message` | search:message |
| [创建数据范式](https://open.feishu.cn/document/server-docs/search-v2/open-search/schema/create.md) | POST | `/open-apis/search/v2/schemas` | search:data_source<br>search:data_source:readonly |
| [删除数据范式](https://open.feishu.cn/document/server-docs/search-v2/open-search/schema/delete.md) | DELETE | `/open-apis/search/v2/schemas/:schema_id` | search:data_source<br>search:data_source:readonly |
| [获取数据范式](https://open.feishu.cn/document/server-docs/search-v2/open-search/schema/get.md) | GET | `/open-apis/search/v2/schemas/:schema_id` | search:data_source<br>search:data_source:readonly |
| [修改数据范式](https://open.feishu.cn/document/server-docs/search-v2/open-search/schema/patch.md) | PATCH | `/open-apis/search/v2/schemas/:schema_id` | search:data_source<br>search:data_source:readonly |

## 组织架构（15）

| 接口 | 方法 | 路径 | 权限 |
| --- | --- | --- | --- |
| [创建部门](https://open.feishu.cn/document/directory-v1/department/create.md) | POST | `/open-apis/directory/v1/departments` | directory:department.create:write<br>directory:department:write |
| [删除部门](https://open.feishu.cn/document/directory-v1/department/delete.md) | DELETE | `/open-apis/directory/v1/departments/:department_id` | directory:department.delete:write<br>directory:department:write |
| [更新部门](https://open.feishu.cn/document/directory-v1/department/patch.md) | PATCH | `/open-apis/directory/v1/departments/:department_id` | directory:department.update:write<br>directory:department:write |
| [获取部门列表](https://open.feishu.cn/document/directory-v1/department/filter.md) | POST | `/open-apis/directory/v1/departments/filter` | directory:department:list |
| [批量获取部门信息](https://open.feishu.cn/document/directory-v1/department/mget.md) | POST | `/open-apis/directory/v1/departments/mget` | directory:department:read |
| [搜索部门](https://open.feishu.cn/document/directory-v1/department/search.md) | POST | `/open-apis/directory/v1/departments/search` | directory:department:search |
| [创建员工](https://open.feishu.cn/document/directory-v1/employee/create.md) | POST | `/open-apis/directory/v1/employees` | directory:employee.create:write<br>directory:employee:write |
| [离职员工](https://open.feishu.cn/document/directory-v1/employee/delete.md) | DELETE | `/open-apis/directory/v1/employees/:employee_id` | directory:employee.resign:write<br>directory:employee:write |
| [更新员工信息](https://open.feishu.cn/document/directory-v1/employee/patch.md) | PATCH | `/open-apis/directory/v1/employees/:employee_id` | directory:employee.update:write<br>directory:employee:write |
| [更新待离职成员为在职](https://open.feishu.cn/document/directory-v1/employee/regular.md) | PATCH | `/open-apis/directory/v1/employees/:employee_id/regular` | directory:employee.to_be_resigned:write |
| [恢复离职员工](https://open.feishu.cn/document/directory-v1/employee/resurrect.md) | POST | `/open-apis/directory/v1/employees/:employee_id/resurrect` | directory:employee.resurrect:write<br>directory:employee:write |
| [更新在职员工为待离职](https://open.feishu.cn/document/directory-v1/employee/to_be_resigned.md) | PATCH | `/open-apis/directory/v1/employees/:employee_id/to_be_resigned` | directory:employee.to_be_resigned:write |
| [批量获取员工列表](https://open.feishu.cn/document/directory-v1/employee/filter.md) | POST | `/open-apis/directory/v1/employees/filter` | directory:employee:list |
| [批量获取员工信息](https://open.feishu.cn/document/directory-v1/employee/mget.md) | POST | `/open-apis/directory/v1/employees/mget` | directory:employee:read |
| [搜索员工信息](https://open.feishu.cn/document/directory-v1/employee/search.md) | POST | `/open-apis/directory/v1/employees/search` | directory:employee:search |

## 智能门禁（14）

| 接口 | 方法 | 路径 | 权限 |
| --- | --- | --- | --- |
| [获取门禁记录列表](https://open.feishu.cn/document/server-docs/acs-v1/access_record/list.md) | GET | `/open-apis/acs/v1/access_records` | acs:access_record:readonly |
| [下载开门时的人脸识别图片](https://open.feishu.cn/document/server-docs/acs-v1/access_record/get.md) | GET | `/open-apis/acs/v1/access_records/:access_record_id/access_photo` | acs:users |
| [获取门禁设备列表](https://open.feishu.cn/document/server-docs/acs-v1/device/list.md) | GET | `/open-apis/acs/v1/devices` | acs:devices:readonly |
| [删除权限组](https://open.feishu.cn/document/acs-v1/rule_external/delete.md) | DELETE | `/open-apis/acs/v1/rule_external` | acs:device:write<br>acs:users |
| [获取权限组信息](https://open.feishu.cn/document/acs-v1/rule_external/get.md) | GET | `/open-apis/acs/v1/rule_external` | acs:devices:readonly<br>acs:users |
| [创建或更新权限组](https://open.feishu.cn/document/acs-v1/rule_external/create.md) | POST | `/open-apis/acs/v1/rule_external` | acs:device:write<br>acs:users |
| [设备绑定权限组](https://open.feishu.cn/document/acs-v1/rule_external/device_bind.md) | POST | `/open-apis/acs/v1/rule_external/device_bind` | acs:device:write<br>acs:users |
| [获取用户列表](https://open.feishu.cn/document/server-docs/acs-v1/user/list.md) | GET | `/open-apis/acs/v1/users` | acs:users |
| [获取单个用户信息](https://open.feishu.cn/document/server-docs/acs-v1/user/get.md) | GET | `/open-apis/acs/v1/users/:user_id` | acs:users |
| [修改用户部分信息](https://open.feishu.cn/document/server-docs/acs-v1/user/patch.md) | PATCH | `/open-apis/acs/v1/users/:user_id` | acs:users |
| [下载人脸图片](https://open.feishu.cn/document/server-docs/acs-v1/user/get-2.md) | GET | `/open-apis/acs/v1/users/:user_id/face` | acs:users |
| [上传人脸图片](https://open.feishu.cn/document/server-docs/acs-v1/user/update.md) | PUT | `/open-apis/acs/v1/users/:user_id/face` | acs:users |
| [添加访客](https://open.feishu.cn/document/acs-v1/visitor/create.md) | POST | `/open-apis/acs/v1/visitors` | acs:users |
| [删除访客](https://open.feishu.cn/document/acs-v1/visitor/delete.md) | DELETE | `/open-apis/acs/v1/visitors/:visitor_id` | acs:users |

## 飞书词典（14）

| 接口 | 方法 | 路径 | 权限 |
| --- | --- | --- | --- |
| [获取词典分类](https://open.feishu.cn/document/lingo-v1/classification/list.md) | GET | `/open-apis/lingo/v1/classifications` | baike:entity<br>baike:entity:exempt_review<br>baike:entity:readonly |
| [创建草稿](https://open.feishu.cn/document/lingo-v1/draft/create.md) | POST | `/open-apis/lingo/v1/drafts` | baike:entity<br>baike:entity:exempt_review |
| [更新草稿](https://open.feishu.cn/document/lingo-v1/draft/update.md) | PUT | `/open-apis/lingo/v1/drafts/:draft_id` | baike:entity<br>baike:entity:exempt_review |
| [获取词条列表](https://open.feishu.cn/document/lingo-v1/entity/list.md) | GET | `/open-apis/lingo/v1/entities` | baike:entity<br>baike:entity:exempt_review<br>baike:entity:readonly |
| [创建免审词条](https://open.feishu.cn/document/lingo-v1/entity/create.md) | POST | `/open-apis/lingo/v1/entities` | baike:entity:exempt_review |
| [删除免审词条](https://open.feishu.cn/document/lingo-v1/entity/delete.md) | DELETE | `/open-apis/lingo/v1/entities/:entity_id` | baike:entity:exempt_delete |
| [获取词条详情](https://open.feishu.cn/document/lingo-v1/entity/get.md) | GET | `/open-apis/lingo/v1/entities/:entity_id` | baike:entity<br>baike:entity:exempt_review<br>baike:entity:readonly |
| [更新免审词条](https://open.feishu.cn/document/lingo-v1/entity/update.md) | PUT | `/open-apis/lingo/v1/entities/:entity_id` | baike:entity:exempt_review |
| [词条高亮](https://open.feishu.cn/document/lingo-v1/entity/highlight.md) | POST | `/open-apis/lingo/v1/entities/highlight` | baike:entity<br>baike:entity:exempt_review<br>baike:entity:readonly |
| [精准搜索词条](https://open.feishu.cn/document/lingo-v1/entity/match.md) | POST | `/open-apis/lingo/v1/entities/match` | baike:entity<br>baike:entity:exempt_review<br>baike:entity:readonly |
| [模糊搜索词条](https://open.feishu.cn/document/lingo-v1/entity/search.md) | POST | `/open-apis/lingo/v1/entities/search` | baike:entity<br>baike:entity:exempt_review<br>baike:entity:readonly |
| [下载图片](https://open.feishu.cn/document/lingo-v1/file/download.md) | GET | `/open-apis/lingo/v1/files/:file_token/download` | baike:entity<br>baike:entity:exempt_review<br>baike:entity:readonly |
| [上传图片](https://open.feishu.cn/document/lingo-v1/file/upload.md) | POST | `/open-apis/lingo/v1/files/upload` | baike:entity<br>baike:entity:exempt_review |
| [获取词库列表](https://open.feishu.cn/document/lingo-v1/repo/list.md) | GET | `/open-apis/lingo/v1/repos` | baike:entity<br>baike:entity:exempt_review<br>baike:entity:readonly |

## 管理后台（13）

| 接口 | 方法 | 路径 | 权限 |
| --- | --- | --- | --- |
| [获取部门维度的用户活跃和功能使用数据](https://open.feishu.cn/document/server-docs/admin-v1/data-report-management/list.md) | GET | `/open-apis/admin/v1/admin_dept_stats` | admin:admin_dept_stat:readonly |
| [获取用户维度的用户活跃和功能使用数据](https://open.feishu.cn/document/server-docs/admin-v1/data-report-management/list-2.md) | GET | `/open-apis/admin/v1/admin_user_stats` | admin:admin_user_stat:readonly |
| [上传勋章图片](https://open.feishu.cn/document/server-docs/admin-v1/badge/badge/create.md) | POST | `/open-apis/admin/v1/badge_images` | admin:badge |
| [获取勋章列表](https://open.feishu.cn/document/server-docs/admin-v1/badge/badge/list.md) | GET | `/open-apis/admin/v1/badges` | admin:badge |
| [创建勋章](https://open.feishu.cn/document/server-docs/admin-v1/badge/badge/create-2.md) | POST | `/open-apis/admin/v1/badges` | admin:badge |
| [获取勋章详情](https://open.feishu.cn/document/server-docs/admin-v1/badge/badge/get.md) | GET | `/open-apis/admin/v1/badges/:badge_id` | admin:badge |
| [修改勋章信息](https://open.feishu.cn/document/server-docs/admin-v1/badge/badge/update.md) | PUT | `/open-apis/admin/v1/badges/:badge_id` | admin:badge |
| [获取授予名单列表](https://open.feishu.cn/document/server-docs/admin-v1/badge/badge-grant/list.md) | GET | `/open-apis/admin/v1/badges/:badge_id/grants` | admin:badge.grant |
| [创建授予名单](https://open.feishu.cn/document/server-docs/admin-v1/badge/badge-grant/create.md) | POST | `/open-apis/admin/v1/badges/:badge_id/grants` | admin:badge.grant |
| [删除授予名单](https://open.feishu.cn/document/server-docs/admin-v1/badge/badge-grant/delete.md) | DELETE | `/open-apis/admin/v1/badges/:badge_id/grants/:grant_id` | admin:badge.grant |
| [获取授予名单详情](https://open.feishu.cn/document/server-docs/admin-v1/badge/badge-grant/get.md) | GET | `/open-apis/admin/v1/badges/:badge_id/grants/:grant_id` | admin:badge.grant |
| [修改授予名单](https://open.feishu.cn/document/server-docs/admin-v1/badge/badge-grant/update.md) | PUT | `/open-apis/admin/v1/badges/:badge_id/grants/:grant_id` | admin:badge.grant |
| [重置用户的企业邮箱密码](https://open.feishu.cn/document/server-docs/admin-v1/password/reset.md) | POST | `/open-apis/admin/v1/password/reset` | admin:ent_email_password |

## Payroll（12）

| 接口 | 方法 | 路径 | 权限 |
| --- | --- | --- | --- |
| [批量查询算薪项](https://open.feishu.cn/document/payroll-v1/acct_item/list.md) | GET | `/open-apis/payroll/v1/acct_items` | payroll:payroll_calculation_item:read |
| [查询成本分摊报表明细](https://open.feishu.cn/document/payroll-v1/cost_allocation_detail/list.md) | GET | `/open-apis/payroll/v1/cost_allocation_details` | payroll:cost_allocation_details:read |
| [批量查询成本分摊方案](https://open.feishu.cn/document/payroll-v1/cost_allocation_plan/list.md) | GET | `/open-apis/payroll/v1/cost_allocation_plans` | payroll:cost_allocation_plan:read |
| [查询成本分摊报表汇总数据](https://open.feishu.cn/document/payroll-v1/cost_allocation_report/list.md) | GET | `/open-apis/payroll/v1/cost_allocation_reports` | payroll:cost_allocation_report:read |
| [批量查询外部算薪数据记录](https://open.feishu.cn/document/payroll-v1/datasource_record/query.md) | POST | `/open-apis/payroll/v1/datasource_records/query` | payroll:external_datasource_record:read |
| [创建 / 更新外部算薪数据](https://open.feishu.cn/document/payroll-v1/datasource_record/save.md) | POST | `/open-apis/payroll/v1/datasource_records/save` | payroll:external_datasource_record:write |
| [获取外部数据源配置信息](https://open.feishu.cn/document/payroll-v1/datasource/list.md) | GET | `/open-apis/payroll/v1/datasources` | payroll:external_datasource_configuration:read |
| [获取薪资组基本信息](https://open.feishu.cn/document/payroll-v1/paygroup/list.md) | GET | `/open-apis/payroll/v1/paygroups` | payroll:pay_groups:read |
| [查询发薪活动明细列表](https://open.feishu.cn/document/payroll-v1/payment_detail/list.md) | GET | `/open-apis/payroll/v1/payment_activity_details` | payroll:payment_activity_details:read |
| [查询发薪活动列表](https://open.feishu.cn/document/payroll-v1/payment_activity/list.md) | GET | `/open-apis/payroll/v1/payment_activitys` | payroll:payment_activity:read |
| [封存发薪活动](https://open.feishu.cn/document/payroll-v1/payment_activity/archive.md) | POST | `/open-apis/payroll/v1/payment_activitys/archive` | payroll:payment_activity:archive |
| [批量查询发薪明细](https://open.feishu.cn/document/payroll-v1/payment_detail/query.md) | POST | `/open-apis/payroll/v1/payment_detail/query` | payroll:payment_details:read |

## OKR（12）

| 接口 | 方法 | 路径 | 权限 |
| --- | --- | --- | --- |
| [上传进展记录图片](https://open.feishu.cn/document/server-docs/okr-v1/progress_record/upload.md) | POST | `/open-apis/okr/v1/images/upload` | okr:okr<br>okr:okr.progress.file:upload |
| [批量获取 OKR](https://open.feishu.cn/document/server-docs/okr-v1/okr/batch_get.md) | GET | `/open-apis/okr/v1/okrs/batch_get` | okr:okr<br>okr:okr:readonly |
| [获取 OKR 周期规则](https://open.feishu.cn/document/server-docs/okr-v1/period_rule/list.md) | GET | `/open-apis/okr/v1/period_rules` | okr:okr<br>okr:okr:readonly |
| [获取 OKR 周期列表](https://open.feishu.cn/document/server-docs/okr-v1/period/list.md) | GET | `/open-apis/okr/v1/periods` | okr:okr<br>okr:okr:readonly |
| [创建 OKR 周期](https://open.feishu.cn/document/server-docs/okr-v1/period/create.md) | POST | `/open-apis/okr/v1/periods` | okr:okr |
| [修改 OKR 周期状态](https://open.feishu.cn/document/server-docs/okr-v1/period/patch.md) | PATCH | `/open-apis/okr/v1/periods/:period_id` | okr:okr |
| [创建 OKR 进展记录](https://open.feishu.cn/document/server-docs/okr-v1/progress_record/create.md) | POST | `/open-apis/okr/v1/progress_records` | okr:okr<br>okr:okr.progress:writeonly |
| [删除 OKR 进展记录](https://open.feishu.cn/document/server-docs/okr-v1/progress_record/delete.md) | DELETE | `/open-apis/okr/v1/progress_records/:progress_id` | okr:okr<br>okr:okr.progress:delete |
| [获取 OKR 进展记录](https://open.feishu.cn/document/server-docs/okr-v1/progress_record/get.md) | GET | `/open-apis/okr/v1/progress_records/:progress_id` | okr:okr<br>okr:okr.progress:readonly<br>okr:okr:readonly |
| [更新 OKR 进展记录](https://open.feishu.cn/document/server-docs/okr-v1/progress_record/update.md) | PUT | `/open-apis/okr/v1/progress_records/:progress_id` | okr:okr<br>okr:okr.progress:writeonly |
| [查询复盘信息](https://open.feishu.cn/document/server-docs/okr-v1/review/query.md) | GET | `/open-apis/okr/v1/reviews/query` | okr:okr<br>okr:okr:readonly |
| [获取用户的 OKR 列表](https://open.feishu.cn/document/server-docs/okr-v1/okr/list.md) | GET | `/open-apis/okr/v1/users/:user_id/okrs` | okr:okr<br>okr:okr:readonly |

## 认证及授权（11）

| 接口 | 方法 | 路径 | 权限 |
| --- | --- | --- | --- |
| [商店应用获取 app_access_token](https://open.feishu.cn/document/server-docs/authentication-management/access-token/app_access_token.md) | POST | `/open-apis/auth/v3/app_access_token` | - |
| [自建应用获取 app_access_token](https://open.feishu.cn/document/server-docs/authentication-management/access-token/app_access_token_internal.md) | POST | `/open-apis/auth/v3/app_access_token/internal` | - |
| [重新获取 app_ticket](https://open.feishu.cn/document/server-docs/authentication-management/access-token/app_ticket_resend.md) | POST | `/open-apis/auth/v3/app_ticket/resend` | - |
| [商店应用获取 tenant_access_token](https://open.feishu.cn/document/server-docs/authentication-management/access-token/tenant_access_token.md) | POST | `/open-apis/auth/v3/tenant_access_token` | - |
| [自建应用获取 tenant_access_token](https://open.feishu.cn/document/server-docs/authentication-management/access-token/tenant_access_token_internal.md) | POST | `/open-apis/auth/v3/tenant_access_token/internal` | - |
| [获取用户信息](https://open.feishu.cn/document/server-docs/authentication-management/login-state-management/get.md) | GET | `/open-apis/authen/v1/user_info` | contact:contact:access_as_app<br>contact:contact:readonly<br>contact:contact:readonly_as_app<br>contact:user.email:readonly<br>contact:user.employee:readonly<br>contact:user.employee_id:readonly<br>contact:user.phone:readonly |
| [获取 user_access_token](https://open.feishu.cn/document/authentication-management/access-token/get-user-access-token.md) | POST | `/open-apis/authen/v2/oauth/token` | - |
| [刷新 user_access_token](https://open.feishu.cn/document/authentication-management/access-token/refresh-user-access-token.md) | POST | `/open-apis/authen/v2/oauth/token` | - |
| [获取 JSAPI 临时授权凭证](https://open.feishu.cn/document/authentication-management/access-token/authorization.md) | POST | `/open-apis/jssdk/ticket/get` | - |
| [退出登录](https://open.feishu.cn/document/authentication-management/login-state-management/logout.md) | POST | `/open-apis/passport/v1/sessions/logout` | passport:session:logout |
| [批量获取脱敏的用户登录信息](https://open.feishu.cn/document/server-docs/authentication-management/login-state-management/query.md) | POST | `/open-apis/passport/v1/sessions/query` | passport:session_mask:readonly |

## 关联组织（11）

| 接口 | 方法 | 路径 | 权限 |
| --- | --- | --- | --- |
| [查询可搜可见规则](https://open.feishu.cn/document/trust_party-v1/searchable-and-visible-rules/list.md) | GET | `/open-apis/directory/v1/collaboration_rules` | trust_party:collaboration_rule:read |
| [新增可搜可见规则](https://open.feishu.cn/document/trust_party-v1/searchable-and-visible-rules/create.md) | POST | `/open-apis/directory/v1/collaboration_rules` | trust_party:collaboration_rule:write |
| [删除可搜可见规则](https://open.feishu.cn/document/trust_party-v1/searchable-and-visible-rules/delete.md) | DELETE | `/open-apis/directory/v1/collaboration_rules/:collaboration_rule_id` | trust_party:collaboration_rule:write |
| [更新可搜可见规则](https://open.feishu.cn/document/trust_party-v1/searchable-and-visible-rules/update.md) | PUT | `/open-apis/directory/v1/collaboration_rules/:collaboration_rule_id` | trust_party:collaboration_rule:write |
| [管理员获取所有关联组织列表](https://open.feishu.cn/document/trust_party-v1/-collaboraiton-organization/list-2.md) | GET | `/open-apis/directory/v1/collaboration_tenants` | trust_party:collaboration_rule:read |
| [获取关联组织双方共享成员范围](https://open.feishu.cn/document/trust_party-v1/-collaboraiton-organization/list-3.md) | GET | `/open-apis/directory/v1/share_entities` | trust_party:collaboration_rule:read |
| [获取可见关联组织的列表](https://open.feishu.cn/document/trust_party-v1/-collaboraiton-organization/list.md) | GET | `/open-apis/trust_party/v1/collaboration_tenants` | trust_party:collaboration.tenant:readonly |
| [获取关联组织详情](https://open.feishu.cn/document/trust_party-v1/-collaboraiton-organization/get.md) | GET | `/open-apis/trust_party/v1/collaboration_tenants/:target_tenant_key` | trust_party:collaboration.tenant:readonly |
| [获取关联组织部门详情](https://open.feishu.cn/document/trust_party-v1/-collaboraiton-organization/get-2.md) | GET | `/open-apis/trust_party/v1/collaboration_tenants/:target_tenant_key/collaboration_departments/:target_department_id` | trust_party:collaboration.tenant:readonly |
| [获取关联组织成员详情](https://open.feishu.cn/document/trust_party-v1/-collaboraiton-organization/get-3.md) | GET | `/open-apis/trust_party/v1/collaboration_tenants/:target_tenant_key/collaboration_users/:target_user_id` | trust_party:collaboration.tenant:readonly |
| [获取关联组织的部门和成员信息](https://open.feishu.cn/document/trust_party-v1/-collaboraiton-organization/visible_organization.md) | GET | `/open-apis/trust_party/v1/collaboration_tenants/:target_tenant_key/visible_organization` | trust_party:collaboration.tenant:readonly |

## 飞书卡片（9）

| 接口 | 方法 | 路径 | 权限 |
| --- | --- | --- | --- |
| [创建卡片实体](https://open.feishu.cn/document/cardkit-v1/card/create.md) | POST | `/open-apis/cardkit/v1/cards` | cardkit:card:write |
| [全量更新卡片实体](https://open.feishu.cn/document/cardkit-v1/card/update.md) | PUT | `/open-apis/cardkit/v1/cards/:card_id` | cardkit:card:write |
| [局部更新卡片实体](https://open.feishu.cn/document/cardkit-v1/card/batch_update.md) | POST | `/open-apis/cardkit/v1/cards/:card_id/batch_update` | cardkit:card:write |
| [新增组件](https://open.feishu.cn/document/cardkit-v1/card-element/create.md) | POST | `/open-apis/cardkit/v1/cards/:card_id/elements` | cardkit:card:write |
| [删除组件](https://open.feishu.cn/document/cardkit-v1/card-element/delete.md) | DELETE | `/open-apis/cardkit/v1/cards/:card_id/elements/:element_id` | cardkit:card:write |
| [更新组件属性](https://open.feishu.cn/document/cardkit-v1/card-element/patch.md) | PATCH | `/open-apis/cardkit/v1/cards/:card_id/elements/:element_id` | cardkit:card:write |
| [更新组件](https://open.feishu.cn/document/cardkit-v1/card-element/update.md) | PUT | `/open-apis/cardkit/v1/cards/:card_id/elements/:element_id` | cardkit:card:write |
| [流式更新文本](https://open.feishu.cn/document/cardkit-v1/card-element/content.md) | PUT | `/open-apis/cardkit/v1/cards/:card_id/elements/:element_id/content` | cardkit:card:write |
| [更新卡片实体配置](https://open.feishu.cn/document/cardkit-v1/card/settings.md) | PATCH | `/open-apis/cardkit/v1/cards/:card_id/settings` | cardkit:card:write |

## 消息流（6）

| 接口 | 方法 | 路径 | 权限 |
| --- | --- | --- | --- |
| [创建应用消息流卡片](https://open.feishu.cn/document/im-v2/app_feed_card/create.md) | POST | `/open-apis/im/v2/app_feed_card` | im:app_feed_card:write |
| [删除应用消息流卡片](https://open.feishu.cn/document/im-v2/app_feed_card/delete.md) | DELETE | `/open-apis/im/v2/app_feed_card/batch` | im:app_feed_card:write |
| [更新应用消息流卡片](https://open.feishu.cn/document/im-v2/app_feed_card/update.md) | PUT | `/open-apis/im/v2/app_feed_card/batch` | im:app_feed_card:write |
| [更新消息流卡片按钮](https://open.feishu.cn/document/im-v2/groups-bots/update.md) | PUT | `/open-apis/im/v2/chat_button` | im:app_feed_card:write |
| [即时提醒](https://open.feishu.cn/document/im-v2/groups-bots/patch.md) | PATCH | `/open-apis/im/v2/feed_cards/:feed_card_id` | im:datasync.feed_card.time_sensitive:write |
| [机器人单聊即时提醒](https://open.feishu.cn/document/im-v2/groups-bots/bot_time_sentive.md) | PATCH | `/open-apis/im/v2/feed_cards/bot_time_sentive` | im:datasync.feed_card.time_sensitive:write |

## 企业自定义群标签（6）

| 接口 | 方法 | 路径 | 权限 |
| --- | --- | --- | --- |
| [查询实体与标签的绑定关系](https://open.feishu.cn/document/tenant-tag/get.md) | GET | `/open-apis/im/v2/biz_entity_tag_relation` | im:biz_entity_tag_relation:read<br>im:tag:read |
| [绑定标签到群](https://open.feishu.cn/document/tenant-tag/create-2.md) | POST | `/open-apis/im/v2/biz_entity_tag_relation` | im:biz_entity_tag_relation:write |
| [解绑标签与群](https://open.feishu.cn/document/tenant-tag/update.md) | PUT | `/open-apis/im/v2/biz_entity_tag_relation` | im:biz_entity_tag_relation:write |
| [查询标签](https://open.feishu.cn/document/tenant-tag/list.md) | GET | `/open-apis/im/v2/tags` | im:tag:read |
| [创建标签](https://open.feishu.cn/document/tenant-tag/create.md) | POST | `/open-apis/im/v2/tags` | im:tag:write |
| [修改标签](https://open.feishu.cn/document/tenant-tag/patch.md) | PATCH | `/open-apis/im/v2/tags/:tag_id` | im:tag:write |

## 个人设置（6）

| 接口 | 方法 | 路径 | 权限 |
| --- | --- | --- | --- |
| [获取系统状态](https://open.feishu.cn/document/server-docs/personal_settings-v1/system_status/list.md) | GET | `/open-apis/personal_settings/v1/system_statuses` | personal_settings:status:system_status_update |
| [创建系统状态](https://open.feishu.cn/document/server-docs/personal_settings-v1/system_status/create.md) | POST | `/open-apis/personal_settings/v1/system_statuses` | personal_settings:status:system_status_update |
| [删除系统状态](https://open.feishu.cn/document/server-docs/personal_settings-v1/system_status/delete.md) | DELETE | `/open-apis/personal_settings/v1/system_statuses/:system_status_id` | personal_settings:status:system_status_update |
| [修改系统状态](https://open.feishu.cn/document/server-docs/personal_settings-v1/system_status/patch.md) | PATCH | `/open-apis/personal_settings/v1/system_statuses/:system_status_id` | personal_settings:status:system_status_update |
| [批量关闭系统状态](https://open.feishu.cn/document/server-docs/personal_settings-v1/system_status/batch_close.md) | POST | `/open-apis/personal_settings/v1/system_statuses/:system_status_id/batch_close` | personal_settings:status:system_status_operate |
| [批量开启系统状态](https://open.feishu.cn/document/server-docs/personal_settings-v1/system_status/batch_open.md) | POST | `/open-apis/personal_settings/v1/system_statuses/:system_status_id/batch_open` | personal_settings:status:system_status_operate |

## 工作台（6）

| 接口 | 方法 | 路径 | 权限 |
| --- | --- | --- | --- |
| [获取用户自定义常用的应用](https://open.feishu.cn/document/server-docs/workplace-v1/app_recommend_rule/favourite.md) | GET | `/open-apis/application/v5/applications/favourite` | admin:app.info:readonly |
| [获取管理员推荐的应用](https://open.feishu.cn/document/server-docs/workplace-v1/app_recommend_rule/recommend.md) | GET | `/open-apis/application/v5/applications/recommend` | admin:app.info:readonly |
| [获取当前设置的推荐规则列表](https://open.feishu.cn/document/server-docs/workplace-v1/app_recommend_rule/list.md) | GET | `/open-apis/application/v6/app_recommend_rules` | application:app_recommend_rule:readonly |
| [获取定制工作台访问数据](https://open.feishu.cn/document/workplace-v1/workplace_access_data/search-3.md) | POST | `/open-apis/workplace/v1/custom_workplace_access_data/search` | workplace:workplace_using_data:read |
| [获取工作台访问数据](https://open.feishu.cn/document/workplace-v1/workplace_access_data/search.md) | POST | `/open-apis/workplace/v1/workplace_access_data/search` | workplace:workplace_using_data:read |
| [获取定制工作台小组件访问数据](https://open.feishu.cn/document/workplace-v1/workplace_access_data/search-2.md) | POST | `/open-apis/workplace/v1/workplace_block_access_data/search` | workplace:workplace_using_data:read |

## 实名认证（4）

| 接口 | 方法 | 路径 | 权限 |
| --- | --- | --- | --- |
| [裁剪人脸图片](https://open.feishu.cn/document/server-docs/human_authentication-v1/facial-image-cropping.md) | POST | `/open-apis/face_verify/v1/crop_face_image` | - |
| [查询人脸认证结果](https://open.feishu.cn/document/server-docs/human_authentication-v1/query-recognition-result.md) | GET | `/open-apis/face_verify/v1/query_auth_result` | - |
| [上传人脸基准图片](https://open.feishu.cn/document/server-docs/human_authentication-v1/upload-facial-reference-image.md) | POST | `/open-apis/face_verify/v1/upload_face_image` | - |
| [录入身份信息](https://open.feishu.cn/document/server-docs/human_authentication-v1/create.md) | POST | `/open-apis/human_authentication/v1/identities` | human_authentication:identity |

## 妙记（4）

| 接口 | 方法 | 路径 | 权限 |
| --- | --- | --- | --- |
| [获取妙记信息](https://open.feishu.cn/document/server-docs/minutes-v1/minute/get.md) | GET | `/open-apis/minutes/v1/minutes/:minute_token` | minutes:minutes<br>minutes:minutes.basic:read<br>minutes:minutes:readonly |
| [下载妙记音视频文件](https://open.feishu.cn/document/minutes-v1/minute-media/get.md) | GET | `/open-apis/minutes/v1/minutes/:minute_token/media` | minutes:minute:download<br>minutes:minutes.media:export |
| [获取妙记统计数据](https://open.feishu.cn/document/server-docs/minutes-v1/minute-statistics/get.md) | GET | `/open-apis/minutes/v1/minutes/:minute_token/statistics` | minutes:minutes<br>minutes:minutes.statistics:read<br>minutes:minutes:readonly |
| [导出妙记文字记录](https://open.feishu.cn/document/minutes-v1/minute-transcript/get.md) | GET | `/open-apis/minutes/v1/minutes/:minute_token/transcript` | minutes:minute:download<br>minutes:minutes.transcript:export |

## 飞书主数据（4）

| 接口 | 方法 | 路径 | 权限 |
| --- | --- | --- | --- |
| [用户数据维度绑定](https://open.feishu.cn/document/server-docs/mdm-v1/user_auth_data_relation/bind.md) | POST | `/open-apis/mdm/v1/user_auth_data_relations/bind` | mdm:user_auth |
| [用户数据维度解绑](https://open.feishu.cn/document/server-docs/mdm-v1/user_auth_data_relation/unbind.md) | POST | `/open-apis/mdm/v1/user_auth_data_relations/unbind` | mdm:user_auth |
| [根据主数据编码批量查询国家/地区](https://open.feishu.cn/document/mdm-v1/mdm-v3/country_region/get.md) | GET | `/open-apis/mdm/v3/batch_country_region` | mdm:country_region:read |
| [分页批量查询国家/地区](https://open.feishu.cn/document/mdm-v1/mdm-v3/country_region/list.md) | GET | `/open-apis/mdm/v3/country_regions` | mdm:country_region:read |

## 汇报（3）

| 接口 | 方法 | 路径 | 权限 |
| --- | --- | --- | --- |
| [移除规则看板](https://open.feishu.cn/document/server-docs/report-v1/rule-view/remove.md) | POST | `/open-apis/report/v1/rules/:rule_id/views/remove` | report:report |
| [查询规则](https://open.feishu.cn/document/server-docs/report-v1/rule/query.md) | GET | `/open-apis/report/v1/rules/query` | report:rule:readonly |
| [查询任务](https://open.feishu.cn/document/server-docs/report-v1/task/query.md) | POST | `/open-apis/report/v1/tasks/query` | report:task:readonly |

## 工作台小组件（3）

| 接口 | 方法 | 路径 | 权限 |
| --- | --- | --- | --- |
| [创建 BlockEntity](https://open.feishu.cn/document/client-docs/block/api/block-v2/create.md) | POST | `/open-apis/block/v2/entities` | block:entity |
| [更新 BlockEntity](https://open.feishu.cn/document/client-docs/block/api/block-v2/update.md) | PUT | `/open-apis/block/v2/entities/:block_id` | block:entity |
| [Block消息推送](https://open.feishu.cn/document/client-docs/block/api/block-v2/create-2.md) | POST | `/open-apis/block/v2/message` | block:message |

## 企业信息（2）

| 接口 | 方法 | 路径 | 权限 |
| --- | --- | --- | --- |
| [获取企业席位信息接口](https://open.feishu.cn/document/server-docs/tenant-v2/tenant-product_assign_info/query.md) | GET | `/open-apis/tenant/v2/tenant/assign_info_list/query` | tenant:tenant.product_assign_info:read |
| [获取企业信息](https://open.feishu.cn/document/server-docs/tenant-v2/query.md) | GET | `/open-apis/tenant/v2/tenant/query` | tenant:tenant:readonly |

## 安全合规（2）

| 接口 | 方法 | 路径 | 权限 |
| --- | --- | --- | --- |
| [获取行为审计日志数据](https://open.feishu.cn/document/server-docs/security_and_compliance-v1/audit_log/audit_data_get.md) | GET | `/open-apis/admin/v1/audit_infos` | admin:audit_info:readonly |
| [获取OpenAPI审计日志数据](https://open.feishu.cn/document/security_and_compliance-v1/openapi_log/list_data.md) | POST | `/open-apis/security_and_compliance/v1/openapi_logs/list_data` | security_and_compliance:audit_log.openapi_log:readonly |

## 事件与回调（1）

| 接口 | 方法 | 路径 | 权限 |
| --- | --- | --- | --- |
| [获取事件出口 IP](https://open.feishu.cn/document/server-docs/event-subscription-guide/list.md) | GET | `/open-apis/event/v1/outbound_ip` | event:ip_list |

## 机器人（1）

| 接口 | 方法 | 路径 | 权限 |
| --- | --- | --- | --- |
| [获取机器人信息](https://open.feishu.cn/document/client-docs/bot-v3/obtain-bot-info.md) | GET | `/open-apis/bot/v3/info` | - |

## 认证信息（1）

| 接口 | 方法 | 路径 | 权限 |
| --- | --- | --- | --- |
| [获取认证信息](https://open.feishu.cn/document/server-docs/verification-v1/get.md) | GET | `/open-apis/verification/v1/verification` | verification:verification_information:readonly |

## 公司圈（1）

| 接口 | 方法 | 路径 | 权限 |
| --- | --- | --- | --- |
| [查询帖子信息](https://open.feishu.cn/document/moments-v1/post/get.md) | GET | `/open-apis/moments/v1/posts/:post_id` | moments:moments:access_all<br>moments:moments:readonly |
