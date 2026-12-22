"""飞书 · 飞书 Aily API 端点（自动生成，勿手工修改）。

来源：https://open.feishu.cn/document/server-docs/api-call-guide/server-api-list
"""

from __future__ import annotations

from ._base import ApiSpec, EndpointGroup


API_INDEX: dict[str, ApiSpec] = {
    "get_aily_v1_apps_by_app_id_data_asset_tags": ApiSpec(
        title='获取数据知识分类列表',
        method="GET",
        path="/open-apis/aily/v1/apps/:app_id/data_asset_tags",
        scopes=('aily:data_asset:read',),
        doc_url="https://open.feishu.cn/document/aily-v1/data-knowledge/data-knowledge-management/list-2.md",
    ),
    "get_aily_v1_apps_by_app_id_data_assets": ApiSpec(
        title='查询数据知识列表',
        method="GET",
        path="/open-apis/aily/v1/apps/:app_id/data_assets",
        scopes=('aily:data_asset:read',),
        doc_url="https://open.feishu.cn/document/aily-v1/data-knowledge/data-knowledge-management/list.md",
    ),
    "post_aily_v1_apps_by_app_id_data_assets": ApiSpec(
        title='创建数据知识',
        method="POST",
        path="/open-apis/aily/v1/apps/:app_id/data_assets",
        scopes=('aily:data_asset:write',),
        doc_url="https://open.feishu.cn/document/aily-v1/data-knowledge/data-knowledge-management/create.md",
    ),
    "delete_aily_v1_apps_by_app_id_data_assets_by_data_asset_id": ApiSpec(
        title='删除数据知识',
        method="DELETE",
        path="/open-apis/aily/v1/apps/:app_id/data_assets/:data_asset_id",
        scopes=('aily:data_asset:write',),
        doc_url="https://open.feishu.cn/document/aily-v1/data-knowledge/data-knowledge-management/delete.md",
    ),
    "get_aily_v1_apps_by_app_id_data_assets_by_data_asset_id": ApiSpec(
        title='获取数据知识',
        method="GET",
        path="/open-apis/aily/v1/apps/:app_id/data_assets/:data_asset_id",
        scopes=('aily:data_asset:read',),
        doc_url="https://open.feishu.cn/document/aily-v1/data-knowledge/data-knowledge-management/get.md",
    ),
    "post_aily_v1_apps_by_app_id_data_assets_upload_file": ApiSpec(
        title='上传文件用于数据知识管理',
        method="POST",
        path="/open-apis/aily/v1/apps/:app_id/data_assets/upload_file",
        scopes=('aily:data_asset:upload_file',),
        doc_url="https://open.feishu.cn/document/aily-v1/data-knowledge/data-knowledge-management/upload_file.md",
    ),
    "post_aily_v1_apps_by_app_id_knowledges_ask": ApiSpec(
        title='执行数据知识问答',
        method="POST",
        path="/open-apis/aily/v1/apps/:app_id/knowledges/ask",
        scopes=('aily:knowledge:ask',),
        doc_url="https://open.feishu.cn/document/aily-v1/data-knowledge/ask.md",
    ),
    "get_aily_v1_apps_by_app_id_skills": ApiSpec(
        title='查询技能列表',
        method="GET",
        path="/open-apis/aily/v1/apps/:app_id/skills",
        scopes=('aily:skill:read',),
        doc_url="https://open.feishu.cn/document/aily-v1/app-skill/list.md",
    ),
    "get_aily_v1_apps_by_app_id_skills_by_skill_id": ApiSpec(
        title='获取技能信息',
        method="GET",
        path="/open-apis/aily/v1/apps/:app_id/skills/:skill_id",
        scopes=('aily:skill:read',),
        doc_url="https://open.feishu.cn/document/aily-v1/app-skill/get.md",
    ),
    "post_aily_v1_apps_by_app_id_skills_by_skill_id_start": ApiSpec(
        title='调用技能',
        method="POST",
        path="/open-apis/aily/v1/apps/:app_id/skills/:skill_id/start",
        scopes=('aily:skill:write',),
        doc_url="https://open.feishu.cn/document/aily-v1/app-skill/start.md",
    ),
    "post_aily_v1_sessions": ApiSpec(
        title='创建会话',
        method="POST",
        path="/open-apis/aily/v1/sessions",
        scopes=('aily:session:write',),
        doc_url="https://open.feishu.cn/document/aily-v1/aily_session/create.md",
    ),
    "delete_aily_v1_sessions_by_aily_session_id": ApiSpec(
        title='删除会话',
        method="DELETE",
        path="/open-apis/aily/v1/sessions/:aily_session_id",
        scopes=('aily:session:write',),
        doc_url="https://open.feishu.cn/document/aily-v1/aily_session/delete.md",
    ),
    "get_aily_v1_sessions_by_aily_session_id": ApiSpec(
        title='获取会话',
        method="GET",
        path="/open-apis/aily/v1/sessions/:aily_session_id",
        scopes=('aily:session:read',),
        doc_url="https://open.feishu.cn/document/aily-v1/aily_session/get.md",
    ),
    "put_aily_v1_sessions_by_aily_session_id": ApiSpec(
        title='更新会话',
        method="PUT",
        path="/open-apis/aily/v1/sessions/:aily_session_id",
        scopes=('aily:session:write',),
        doc_url="https://open.feishu.cn/document/aily-v1/aily_session/update.md",
    ),
    "get_aily_v1_sessions_by_aily_session_id_messages": ApiSpec(
        title='列出 Aily 消息',
        method="GET",
        path="/open-apis/aily/v1/sessions/:aily_session_id/messages",
        scopes=('aily:message:read',),
        doc_url="https://open.feishu.cn/document/aily-v1/aily_session-aily_message/list.md",
    ),
    "post_aily_v1_sessions_by_aily_session_id_messages": ApiSpec(
        title='发送 Aily 消息',
        method="POST",
        path="/open-apis/aily/v1/sessions/:aily_session_id/messages",
        scopes=('aily:message:write',),
        doc_url="https://open.feishu.cn/document/aily-v1/aily_session-aily_message/create.md",
    ),
    "get_aily_v1_sessions_by_aily_session_id_messages_by_aily_message_id": ApiSpec(
        title='获取 Aily 消息',
        method="GET",
        path="/open-apis/aily/v1/sessions/:aily_session_id/messages/:aily_message_id",
        scopes=('aily:message:read',),
        doc_url="https://open.feishu.cn/document/aily-v1/aily_session-aily_message/get.md",
    ),
    "get_aily_v1_sessions_by_aily_session_id_runs": ApiSpec(
        title='列出运行',
        method="GET",
        path="/open-apis/aily/v1/sessions/:aily_session_id/runs",
        scopes=('aily:run:read',),
        doc_url="https://open.feishu.cn/document/aily-v1/aily_session-run/list.md",
    ),
    "post_aily_v1_sessions_by_aily_session_id_runs": ApiSpec(
        title='创建运行',
        method="POST",
        path="/open-apis/aily/v1/sessions/:aily_session_id/runs",
        scopes=('aily:run:write',),
        doc_url="https://open.feishu.cn/document/aily-v1/aily_session-run/create.md",
    ),
    "get_aily_v1_sessions_by_aily_session_id_runs_by_run_id": ApiSpec(
        title='获取运行',
        method="GET",
        path="/open-apis/aily/v1/sessions/:aily_session_id/runs/:run_id",
        scopes=('aily:run:read',),
        doc_url="https://open.feishu.cn/document/aily-v1/aily_session-run/get.md",
    ),
    "post_aily_v1_sessions_by_aily_session_id_runs_by_run_id_cancel": ApiSpec(
        title='取消运行',
        method="POST",
        path="/open-apis/aily/v1/sessions/:aily_session_id/runs/:run_id/cancel",
        scopes=('aily:run:write',),
        doc_url="https://open.feishu.cn/document/aily-v1/aily_session-run/cancel.md",
    ),
}


class AilyEndpoints(EndpointGroup):
    module = "飞书 Aily"
    api_index = API_INDEX

    def get_aily_v1_apps_by_app_id_data_asset_tags(self, *, path_params=None, query=None, body=None):
        """获取数据知识分类列表 · GET /open-apis/aily/v1/apps/:app_id/data_asset_tags"""
        return self._call("get_aily_v1_apps_by_app_id_data_asset_tags", path_params=path_params, query=query, body=body)

    def get_aily_v1_apps_by_app_id_data_assets(self, *, path_params=None, query=None, body=None):
        """查询数据知识列表 · GET /open-apis/aily/v1/apps/:app_id/data_assets"""
        return self._call("get_aily_v1_apps_by_app_id_data_assets", path_params=path_params, query=query, body=body)

    def post_aily_v1_apps_by_app_id_data_assets(self, *, path_params=None, query=None, body=None):
        """创建数据知识 · POST /open-apis/aily/v1/apps/:app_id/data_assets"""
        return self._call("post_aily_v1_apps_by_app_id_data_assets", path_params=path_params, query=query, body=body)

    def delete_aily_v1_apps_by_app_id_data_assets_by_data_asset_id(self, *, path_params=None, query=None, body=None):
        """删除数据知识 · DELETE /open-apis/aily/v1/apps/:app_id/data_assets/:data_asset_id"""
        return self._call("delete_aily_v1_apps_by_app_id_data_assets_by_data_asset_id", path_params=path_params, query=query, body=body)

    def get_aily_v1_apps_by_app_id_data_assets_by_data_asset_id(self, *, path_params=None, query=None, body=None):
        """获取数据知识 · GET /open-apis/aily/v1/apps/:app_id/data_assets/:data_asset_id"""
        return self._call("get_aily_v1_apps_by_app_id_data_assets_by_data_asset_id", path_params=path_params, query=query, body=body)

    def post_aily_v1_apps_by_app_id_data_assets_upload_file(self, *, path_params=None, query=None, body=None):
        """上传文件用于数据知识管理 · POST /open-apis/aily/v1/apps/:app_id/data_assets/upload_file"""
        return self._call("post_aily_v1_apps_by_app_id_data_assets_upload_file", path_params=path_params, query=query, body=body)

    def post_aily_v1_apps_by_app_id_knowledges_ask(self, *, path_params=None, query=None, body=None):
        """执行数据知识问答 · POST /open-apis/aily/v1/apps/:app_id/knowledges/ask"""
        return self._call("post_aily_v1_apps_by_app_id_knowledges_ask", path_params=path_params, query=query, body=body)

    def get_aily_v1_apps_by_app_id_skills(self, *, path_params=None, query=None, body=None):
        """查询技能列表 · GET /open-apis/aily/v1/apps/:app_id/skills"""
        return self._call("get_aily_v1_apps_by_app_id_skills", path_params=path_params, query=query, body=body)

    def get_aily_v1_apps_by_app_id_skills_by_skill_id(self, *, path_params=None, query=None, body=None):
        """获取技能信息 · GET /open-apis/aily/v1/apps/:app_id/skills/:skill_id"""
        return self._call("get_aily_v1_apps_by_app_id_skills_by_skill_id", path_params=path_params, query=query, body=body)

    def post_aily_v1_apps_by_app_id_skills_by_skill_id_start(self, *, path_params=None, query=None, body=None):
        """调用技能 · POST /open-apis/aily/v1/apps/:app_id/skills/:skill_id/start"""
        return self._call("post_aily_v1_apps_by_app_id_skills_by_skill_id_start", path_params=path_params, query=query, body=body)

    def post_aily_v1_sessions(self, *, path_params=None, query=None, body=None):
        """创建会话 · POST /open-apis/aily/v1/sessions"""
        return self._call("post_aily_v1_sessions", path_params=path_params, query=query, body=body)

    def delete_aily_v1_sessions_by_aily_session_id(self, *, path_params=None, query=None, body=None):
        """删除会话 · DELETE /open-apis/aily/v1/sessions/:aily_session_id"""
        return self._call("delete_aily_v1_sessions_by_aily_session_id", path_params=path_params, query=query, body=body)

    def get_aily_v1_sessions_by_aily_session_id(self, *, path_params=None, query=None, body=None):
        """获取会话 · GET /open-apis/aily/v1/sessions/:aily_session_id"""
        return self._call("get_aily_v1_sessions_by_aily_session_id", path_params=path_params, query=query, body=body)

    def put_aily_v1_sessions_by_aily_session_id(self, *, path_params=None, query=None, body=None):
        """更新会话 · PUT /open-apis/aily/v1/sessions/:aily_session_id"""
        return self._call("put_aily_v1_sessions_by_aily_session_id", path_params=path_params, query=query, body=body)

    def get_aily_v1_sessions_by_aily_session_id_messages(self, *, path_params=None, query=None, body=None):
        """列出 Aily 消息 · GET /open-apis/aily/v1/sessions/:aily_session_id/messages"""
        return self._call("get_aily_v1_sessions_by_aily_session_id_messages", path_params=path_params, query=query, body=body)

    def post_aily_v1_sessions_by_aily_session_id_messages(self, *, path_params=None, query=None, body=None):
        """发送 Aily 消息 · POST /open-apis/aily/v1/sessions/:aily_session_id/messages"""
        return self._call("post_aily_v1_sessions_by_aily_session_id_messages", path_params=path_params, query=query, body=body)

    def get_aily_v1_sessions_by_aily_session_id_messages_by_aily_message_id(self, *, path_params=None, query=None, body=None):
        """获取 Aily 消息 · GET /open-apis/aily/v1/sessions/:aily_session_id/messages/:aily_message_id"""
        return self._call("get_aily_v1_sessions_by_aily_session_id_messages_by_aily_message_id", path_params=path_params, query=query, body=body)

    def get_aily_v1_sessions_by_aily_session_id_runs(self, *, path_params=None, query=None, body=None):
        """列出运行 · GET /open-apis/aily/v1/sessions/:aily_session_id/runs"""
        return self._call("get_aily_v1_sessions_by_aily_session_id_runs", path_params=path_params, query=query, body=body)

    def post_aily_v1_sessions_by_aily_session_id_runs(self, *, path_params=None, query=None, body=None):
        """创建运行 · POST /open-apis/aily/v1/sessions/:aily_session_id/runs"""
        return self._call("post_aily_v1_sessions_by_aily_session_id_runs", path_params=path_params, query=query, body=body)

    def get_aily_v1_sessions_by_aily_session_id_runs_by_run_id(self, *, path_params=None, query=None, body=None):
        """获取运行 · GET /open-apis/aily/v1/sessions/:aily_session_id/runs/:run_id"""
        return self._call("get_aily_v1_sessions_by_aily_session_id_runs_by_run_id", path_params=path_params, query=query, body=body)

    def post_aily_v1_sessions_by_aily_session_id_runs_by_run_id_cancel(self, *, path_params=None, query=None, body=None):
        """取消运行 · POST /open-apis/aily/v1/sessions/:aily_session_id/runs/:run_id/cancel"""
        return self._call("post_aily_v1_sessions_by_aily_session_id_runs_by_run_id_cancel", path_params=path_params, query=query, body=body)
