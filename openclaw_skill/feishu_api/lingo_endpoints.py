"""飞书 · 飞书词典 API 端点（自动生成，勿手工修改）。

来源：https://open.feishu.cn/document/server-docs/api-call-guide/server-api-list
"""

from __future__ import annotations

from ._base import ApiSpec, EndpointGroup


API_INDEX: dict[str, ApiSpec] = {
    "get_lingo_v1_classifications": ApiSpec(
        title='获取词典分类',
        method="GET",
        path="/open-apis/lingo/v1/classifications",
        scopes=('baike:entity', 'baike:entity:exempt_review', 'baike:entity:readonly',),
        doc_url="https://open.feishu.cn/document/lingo-v1/classification/list.md",
    ),
    "post_lingo_v1_drafts": ApiSpec(
        title='创建草稿',
        method="POST",
        path="/open-apis/lingo/v1/drafts",
        scopes=('baike:entity', 'baike:entity:exempt_review',),
        doc_url="https://open.feishu.cn/document/lingo-v1/draft/create.md",
    ),
    "put_lingo_v1_drafts_by_draft_id": ApiSpec(
        title='更新草稿',
        method="PUT",
        path="/open-apis/lingo/v1/drafts/:draft_id",
        scopes=('baike:entity', 'baike:entity:exempt_review',),
        doc_url="https://open.feishu.cn/document/lingo-v1/draft/update.md",
    ),
    "get_lingo_v1_entities": ApiSpec(
        title='获取词条列表',
        method="GET",
        path="/open-apis/lingo/v1/entities",
        scopes=('baike:entity', 'baike:entity:exempt_review', 'baike:entity:readonly',),
        doc_url="https://open.feishu.cn/document/lingo-v1/entity/list.md",
    ),
    "post_lingo_v1_entities": ApiSpec(
        title='创建免审词条',
        method="POST",
        path="/open-apis/lingo/v1/entities",
        scopes=('baike:entity:exempt_review',),
        doc_url="https://open.feishu.cn/document/lingo-v1/entity/create.md",
    ),
    "delete_lingo_v1_entities_by_entity_id": ApiSpec(
        title='删除免审词条',
        method="DELETE",
        path="/open-apis/lingo/v1/entities/:entity_id",
        scopes=('baike:entity:exempt_delete',),
        doc_url="https://open.feishu.cn/document/lingo-v1/entity/delete.md",
    ),
    "get_lingo_v1_entities_by_entity_id": ApiSpec(
        title='获取词条详情',
        method="GET",
        path="/open-apis/lingo/v1/entities/:entity_id",
        scopes=('baike:entity', 'baike:entity:exempt_review', 'baike:entity:readonly',),
        doc_url="https://open.feishu.cn/document/lingo-v1/entity/get.md",
    ),
    "put_lingo_v1_entities_by_entity_id": ApiSpec(
        title='更新免审词条',
        method="PUT",
        path="/open-apis/lingo/v1/entities/:entity_id",
        scopes=('baike:entity:exempt_review',),
        doc_url="https://open.feishu.cn/document/lingo-v1/entity/update.md",
    ),
    "post_lingo_v1_entities_highlight": ApiSpec(
        title='词条高亮',
        method="POST",
        path="/open-apis/lingo/v1/entities/highlight",
        scopes=('baike:entity', 'baike:entity:exempt_review', 'baike:entity:readonly',),
        doc_url="https://open.feishu.cn/document/lingo-v1/entity/highlight.md",
    ),
    "post_lingo_v1_entities_match": ApiSpec(
        title='精准搜索词条',
        method="POST",
        path="/open-apis/lingo/v1/entities/match",
        scopes=('baike:entity', 'baike:entity:exempt_review', 'baike:entity:readonly',),
        doc_url="https://open.feishu.cn/document/lingo-v1/entity/match.md",
    ),
    "post_lingo_v1_entities_search": ApiSpec(
        title='模糊搜索词条',
        method="POST",
        path="/open-apis/lingo/v1/entities/search",
        scopes=('baike:entity', 'baike:entity:exempt_review', 'baike:entity:readonly',),
        doc_url="https://open.feishu.cn/document/lingo-v1/entity/search.md",
    ),
    "get_lingo_v1_files_by_file_token_download": ApiSpec(
        title='下载图片',
        method="GET",
        path="/open-apis/lingo/v1/files/:file_token/download",
        scopes=('baike:entity', 'baike:entity:exempt_review', 'baike:entity:readonly',),
        doc_url="https://open.feishu.cn/document/lingo-v1/file/download.md",
    ),
    "post_lingo_v1_files_upload": ApiSpec(
        title='上传图片',
        method="POST",
        path="/open-apis/lingo/v1/files/upload",
        scopes=('baike:entity', 'baike:entity:exempt_review',),
        doc_url="https://open.feishu.cn/document/lingo-v1/file/upload.md",
    ),
    "get_lingo_v1_repos": ApiSpec(
        title='获取词库列表',
        method="GET",
        path="/open-apis/lingo/v1/repos",
        scopes=('baike:entity', 'baike:entity:exempt_review', 'baike:entity:readonly',),
        doc_url="https://open.feishu.cn/document/lingo-v1/repo/list.md",
    ),
}


class LingoEndpoints(EndpointGroup):
    module = "飞书词典"
    api_index = API_INDEX

    def get_lingo_v1_classifications(self, *, path_params=None, query=None, body=None):
        """获取词典分类 · GET /open-apis/lingo/v1/classifications"""
        return self._call("get_lingo_v1_classifications", path_params=path_params, query=query, body=body)

    def post_lingo_v1_drafts(self, *, path_params=None, query=None, body=None):
        """创建草稿 · POST /open-apis/lingo/v1/drafts"""
        return self._call("post_lingo_v1_drafts", path_params=path_params, query=query, body=body)

    def put_lingo_v1_drafts_by_draft_id(self, *, path_params=None, query=None, body=None):
        """更新草稿 · PUT /open-apis/lingo/v1/drafts/:draft_id"""
        return self._call("put_lingo_v1_drafts_by_draft_id", path_params=path_params, query=query, body=body)

    def get_lingo_v1_entities(self, *, path_params=None, query=None, body=None):
        """获取词条列表 · GET /open-apis/lingo/v1/entities"""
        return self._call("get_lingo_v1_entities", path_params=path_params, query=query, body=body)

    def post_lingo_v1_entities(self, *, path_params=None, query=None, body=None):
        """创建免审词条 · POST /open-apis/lingo/v1/entities"""
        return self._call("post_lingo_v1_entities", path_params=path_params, query=query, body=body)

    def delete_lingo_v1_entities_by_entity_id(self, *, path_params=None, query=None, body=None):
        """删除免审词条 · DELETE /open-apis/lingo/v1/entities/:entity_id"""
        return self._call("delete_lingo_v1_entities_by_entity_id", path_params=path_params, query=query, body=body)

    def get_lingo_v1_entities_by_entity_id(self, *, path_params=None, query=None, body=None):
        """获取词条详情 · GET /open-apis/lingo/v1/entities/:entity_id"""
        return self._call("get_lingo_v1_entities_by_entity_id", path_params=path_params, query=query, body=body)

    def put_lingo_v1_entities_by_entity_id(self, *, path_params=None, query=None, body=None):
        """更新免审词条 · PUT /open-apis/lingo/v1/entities/:entity_id"""
        return self._call("put_lingo_v1_entities_by_entity_id", path_params=path_params, query=query, body=body)

    def post_lingo_v1_entities_highlight(self, *, path_params=None, query=None, body=None):
        """词条高亮 · POST /open-apis/lingo/v1/entities/highlight"""
        return self._call("post_lingo_v1_entities_highlight", path_params=path_params, query=query, body=body)

    def post_lingo_v1_entities_match(self, *, path_params=None, query=None, body=None):
        """精准搜索词条 · POST /open-apis/lingo/v1/entities/match"""
        return self._call("post_lingo_v1_entities_match", path_params=path_params, query=query, body=body)

    def post_lingo_v1_entities_search(self, *, path_params=None, query=None, body=None):
        """模糊搜索词条 · POST /open-apis/lingo/v1/entities/search"""
        return self._call("post_lingo_v1_entities_search", path_params=path_params, query=query, body=body)

    def get_lingo_v1_files_by_file_token_download(self, *, path_params=None, query=None, body=None):
        """下载图片 · GET /open-apis/lingo/v1/files/:file_token/download"""
        return self._call("get_lingo_v1_files_by_file_token_download", path_params=path_params, query=query, body=body)

    def post_lingo_v1_files_upload(self, *, path_params=None, query=None, body=None):
        """上传图片 · POST /open-apis/lingo/v1/files/upload"""
        return self._call("post_lingo_v1_files_upload", path_params=path_params, query=query, body=body)

    def get_lingo_v1_repos(self, *, path_params=None, query=None, body=None):
        """获取词库列表 · GET /open-apis/lingo/v1/repos"""
        return self._call("get_lingo_v1_repos", path_params=path_params, query=query, body=body)
