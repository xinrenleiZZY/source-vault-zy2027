"""飞书 · 搜索 API 端点（自动生成，勿手工修改）。

来源：https://open.feishu.cn/document/server-docs/api-call-guide/server-api-list
"""

from __future__ import annotations

from ._base import ApiSpec, EndpointGroup


API_INDEX: dict[str, ApiSpec] = {
    "post_search_v2_app": ApiSpec(
        title='搜索应用',
        method="POST",
        path="/open-apis/search/v2/app",
        scopes=('search:app',),
        doc_url="https://open.feishu.cn/document/server-docs/search-v2/suite-search/create-2.md",
    ),
    "get_search_v2_data_sources": ApiSpec(
        title='批量获取数据源',
        method="GET",
        path="/open-apis/search/v2/data_sources",
        scopes=('search:data_source', 'search:data_source:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/search-v2/open-search/data_source/list.md",
    ),
    "post_search_v2_data_sources": ApiSpec(
        title='创建数据源',
        method="POST",
        path="/open-apis/search/v2/data_sources",
        scopes=('search:data_source',),
        doc_url="https://open.feishu.cn/document/server-docs/search-v2/open-search/data_source/create.md",
    ),
    "delete_search_v2_data_sources_by_data_source_id": ApiSpec(
        title='删除数据源',
        method="DELETE",
        path="/open-apis/search/v2/data_sources/:data_source_id",
        scopes=('search:data_source',),
        doc_url="https://open.feishu.cn/document/server-docs/search-v2/open-search/data_source/delete.md",
    ),
    "get_search_v2_data_sources_by_data_source_id": ApiSpec(
        title='获取数据源',
        method="GET",
        path="/open-apis/search/v2/data_sources/:data_source_id",
        scopes=('search:data_source', 'search:data_source:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/search-v2/open-search/data_source/get.md",
    ),
    "patch_search_v2_data_sources_by_data_source_id": ApiSpec(
        title='修改数据源',
        method="PATCH",
        path="/open-apis/search/v2/data_sources/:data_source_id",
        scopes=('search:data_source',),
        doc_url="https://open.feishu.cn/document/server-docs/search-v2/open-search/data_source/patch.md",
    ),
    "post_search_v2_data_sources_by_data_source_id_items": ApiSpec(
        title='为指定数据项创建索引',
        method="POST",
        path="/open-apis/search/v2/data_sources/:data_source_id/items",
        scopes=('search:data_source',),
        doc_url="https://open.feishu.cn/document/server-docs/search-v2/open-search/data_source-item/create.md",
    ),
    "delete_search_v2_data_sources_by_data_source_id_items_by_item_id": ApiSpec(
        title='删除数据项',
        method="DELETE",
        path="/open-apis/search/v2/data_sources/:data_source_id/items/:item_id",
        scopes=('search:data_source',),
        doc_url="https://open.feishu.cn/document/server-docs/search-v2/open-search/data_source-item/delete.md",
    ),
    "get_search_v2_data_sources_by_data_source_id_items_by_item_id": ApiSpec(
        title='查询指定数据项',
        method="GET",
        path="/open-apis/search/v2/data_sources/:data_source_id/items/:item_id",
        scopes=('search:data_item:readonly', 'search:data_source', 'search:data_source:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/search-v2/open-search/data_source-item/get.md",
    ),
    "post_search_v2_data_sources_by_data_source_id_items_batch_create": ApiSpec(
        title='批量为数据项创建索引',
        method="POST",
        path="/open-apis/search/v2/data_sources/:data_source_id/items/batch_create",
        scopes=('search:data_source',),
        doc_url="https://open.feishu.cn/document/server-docs/search-v2/open-search/data_source-item/batch_create.md",
    ),
    "post_search_v2_message": ApiSpec(
        title='搜索消息',
        method="POST",
        path="/open-apis/search/v2/message",
        scopes=('search:message',),
        doc_url="https://open.feishu.cn/document/server-docs/search-v2/suite-search/create.md",
    ),
    "post_search_v2_schemas": ApiSpec(
        title='创建数据范式',
        method="POST",
        path="/open-apis/search/v2/schemas",
        scopes=('search:data_source', 'search:data_source:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/search-v2/open-search/schema/create.md",
    ),
    "delete_search_v2_schemas_by_schema_id": ApiSpec(
        title='删除数据范式',
        method="DELETE",
        path="/open-apis/search/v2/schemas/:schema_id",
        scopes=('search:data_source', 'search:data_source:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/search-v2/open-search/schema/delete.md",
    ),
    "get_search_v2_schemas_by_schema_id": ApiSpec(
        title='获取数据范式',
        method="GET",
        path="/open-apis/search/v2/schemas/:schema_id",
        scopes=('search:data_source', 'search:data_source:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/search-v2/open-search/schema/get.md",
    ),
    "patch_search_v2_schemas_by_schema_id": ApiSpec(
        title='修改数据范式',
        method="PATCH",
        path="/open-apis/search/v2/schemas/:schema_id",
        scopes=('search:data_source', 'search:data_source:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/search-v2/open-search/schema/patch.md",
    ),
}


class SearchEndpoints(EndpointGroup):
    module = "搜索"
    api_index = API_INDEX

    def post_search_v2_app(self, *, path_params=None, query=None, body=None):
        """搜索应用 · POST /open-apis/search/v2/app"""
        return self._call("post_search_v2_app", path_params=path_params, query=query, body=body)

    def get_search_v2_data_sources(self, *, path_params=None, query=None, body=None):
        """批量获取数据源 · GET /open-apis/search/v2/data_sources"""
        return self._call("get_search_v2_data_sources", path_params=path_params, query=query, body=body)

    def post_search_v2_data_sources(self, *, path_params=None, query=None, body=None):
        """创建数据源 · POST /open-apis/search/v2/data_sources"""
        return self._call("post_search_v2_data_sources", path_params=path_params, query=query, body=body)

    def delete_search_v2_data_sources_by_data_source_id(self, *, path_params=None, query=None, body=None):
        """删除数据源 · DELETE /open-apis/search/v2/data_sources/:data_source_id"""
        return self._call("delete_search_v2_data_sources_by_data_source_id", path_params=path_params, query=query, body=body)

    def get_search_v2_data_sources_by_data_source_id(self, *, path_params=None, query=None, body=None):
        """获取数据源 · GET /open-apis/search/v2/data_sources/:data_source_id"""
        return self._call("get_search_v2_data_sources_by_data_source_id", path_params=path_params, query=query, body=body)

    def patch_search_v2_data_sources_by_data_source_id(self, *, path_params=None, query=None, body=None):
        """修改数据源 · PATCH /open-apis/search/v2/data_sources/:data_source_id"""
        return self._call("patch_search_v2_data_sources_by_data_source_id", path_params=path_params, query=query, body=body)

    def post_search_v2_data_sources_by_data_source_id_items(self, *, path_params=None, query=None, body=None):
        """为指定数据项创建索引 · POST /open-apis/search/v2/data_sources/:data_source_id/items"""
        return self._call("post_search_v2_data_sources_by_data_source_id_items", path_params=path_params, query=query, body=body)

    def delete_search_v2_data_sources_by_data_source_id_items_by_item_id(self, *, path_params=None, query=None, body=None):
        """删除数据项 · DELETE /open-apis/search/v2/data_sources/:data_source_id/items/:item_id"""
        return self._call("delete_search_v2_data_sources_by_data_source_id_items_by_item_id", path_params=path_params, query=query, body=body)

    def get_search_v2_data_sources_by_data_source_id_items_by_item_id(self, *, path_params=None, query=None, body=None):
        """查询指定数据项 · GET /open-apis/search/v2/data_sources/:data_source_id/items/:item_id"""
        return self._call("get_search_v2_data_sources_by_data_source_id_items_by_item_id", path_params=path_params, query=query, body=body)

    def post_search_v2_data_sources_by_data_source_id_items_batch_create(self, *, path_params=None, query=None, body=None):
        """批量为数据项创建索引 · POST /open-apis/search/v2/data_sources/:data_source_id/items/batch_create"""
        return self._call("post_search_v2_data_sources_by_data_source_id_items_batch_create", path_params=path_params, query=query, body=body)

    def post_search_v2_message(self, *, path_params=None, query=None, body=None):
        """搜索消息 · POST /open-apis/search/v2/message"""
        return self._call("post_search_v2_message", path_params=path_params, query=query, body=body)

    def post_search_v2_schemas(self, *, path_params=None, query=None, body=None):
        """创建数据范式 · POST /open-apis/search/v2/schemas"""
        return self._call("post_search_v2_schemas", path_params=path_params, query=query, body=body)

    def delete_search_v2_schemas_by_schema_id(self, *, path_params=None, query=None, body=None):
        """删除数据范式 · DELETE /open-apis/search/v2/schemas/:schema_id"""
        return self._call("delete_search_v2_schemas_by_schema_id", path_params=path_params, query=query, body=body)

    def get_search_v2_schemas_by_schema_id(self, *, path_params=None, query=None, body=None):
        """获取数据范式 · GET /open-apis/search/v2/schemas/:schema_id"""
        return self._call("get_search_v2_schemas_by_schema_id", path_params=path_params, query=query, body=body)

    def patch_search_v2_schemas_by_schema_id(self, *, path_params=None, query=None, body=None):
        """修改数据范式 · PATCH /open-apis/search/v2/schemas/:schema_id"""
        return self._call("patch_search_v2_schemas_by_schema_id", path_params=path_params, query=query, body=body)
