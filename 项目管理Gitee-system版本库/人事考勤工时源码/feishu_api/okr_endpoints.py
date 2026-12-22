"""飞书 · OKR API 端点（自动生成，勿手工修改）。

来源：https://open.feishu.cn/document/server-docs/api-call-guide/server-api-list
"""

from __future__ import annotations

from ._base import ApiSpec, EndpointGroup


API_INDEX: dict[str, ApiSpec] = {
    "post_okr_v1_images_upload": ApiSpec(
        title='上传进展记录图片',
        method="POST",
        path="/open-apis/okr/v1/images/upload",
        scopes=('okr:okr', 'okr:okr.progress.file:upload',),
        doc_url="https://open.feishu.cn/document/server-docs/okr-v1/progress_record/upload.md",
    ),
    "get_okr_v1_okrs_batch_get": ApiSpec(
        title='批量获取 OKR',
        method="GET",
        path="/open-apis/okr/v1/okrs/batch_get",
        scopes=('okr:okr', 'okr:okr:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/okr-v1/okr/batch_get.md",
    ),
    "get_okr_v1_period_rules": ApiSpec(
        title='获取 OKR 周期规则',
        method="GET",
        path="/open-apis/okr/v1/period_rules",
        scopes=('okr:okr', 'okr:okr:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/okr-v1/period_rule/list.md",
    ),
    "get_okr_v1_periods": ApiSpec(
        title='获取 OKR 周期列表',
        method="GET",
        path="/open-apis/okr/v1/periods",
        scopes=('okr:okr', 'okr:okr:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/okr-v1/period/list.md",
    ),
    "post_okr_v1_periods": ApiSpec(
        title='创建 OKR 周期',
        method="POST",
        path="/open-apis/okr/v1/periods",
        scopes=('okr:okr',),
        doc_url="https://open.feishu.cn/document/server-docs/okr-v1/period/create.md",
    ),
    "patch_okr_v1_periods_by_period_id": ApiSpec(
        title='修改 OKR 周期状态',
        method="PATCH",
        path="/open-apis/okr/v1/periods/:period_id",
        scopes=('okr:okr',),
        doc_url="https://open.feishu.cn/document/server-docs/okr-v1/period/patch.md",
    ),
    "post_okr_v1_progress_records": ApiSpec(
        title='创建 OKR 进展记录',
        method="POST",
        path="/open-apis/okr/v1/progress_records",
        scopes=('okr:okr', 'okr:okr.progress:writeonly',),
        doc_url="https://open.feishu.cn/document/server-docs/okr-v1/progress_record/create.md",
    ),
    "delete_okr_v1_progress_records_by_progress_id": ApiSpec(
        title='删除 OKR 进展记录',
        method="DELETE",
        path="/open-apis/okr/v1/progress_records/:progress_id",
        scopes=('okr:okr', 'okr:okr.progress:delete',),
        doc_url="https://open.feishu.cn/document/server-docs/okr-v1/progress_record/delete.md",
    ),
    "get_okr_v1_progress_records_by_progress_id": ApiSpec(
        title='获取 OKR 进展记录',
        method="GET",
        path="/open-apis/okr/v1/progress_records/:progress_id",
        scopes=('okr:okr', 'okr:okr.progress:readonly', 'okr:okr:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/okr-v1/progress_record/get.md",
    ),
    "put_okr_v1_progress_records_by_progress_id": ApiSpec(
        title='更新 OKR 进展记录',
        method="PUT",
        path="/open-apis/okr/v1/progress_records/:progress_id",
        scopes=('okr:okr', 'okr:okr.progress:writeonly',),
        doc_url="https://open.feishu.cn/document/server-docs/okr-v1/progress_record/update.md",
    ),
    "get_okr_v1_reviews_query": ApiSpec(
        title='查询复盘信息',
        method="GET",
        path="/open-apis/okr/v1/reviews/query",
        scopes=('okr:okr', 'okr:okr:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/okr-v1/review/query.md",
    ),
    "get_okr_v1_users_by_user_id_okrs": ApiSpec(
        title='获取用户的 OKR 列表',
        method="GET",
        path="/open-apis/okr/v1/users/:user_id/okrs",
        scopes=('okr:okr', 'okr:okr:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/okr-v1/okr/list.md",
    ),
}


class OkrEndpoints(EndpointGroup):
    module = "OKR"
    api_index = API_INDEX

    def post_okr_v1_images_upload(self, *, path_params=None, query=None, body=None):
        """上传进展记录图片 · POST /open-apis/okr/v1/images/upload"""
        return self._call("post_okr_v1_images_upload", path_params=path_params, query=query, body=body)

    def get_okr_v1_okrs_batch_get(self, *, path_params=None, query=None, body=None):
        """批量获取 OKR · GET /open-apis/okr/v1/okrs/batch_get"""
        return self._call("get_okr_v1_okrs_batch_get", path_params=path_params, query=query, body=body)

    def get_okr_v1_period_rules(self, *, path_params=None, query=None, body=None):
        """获取 OKR 周期规则 · GET /open-apis/okr/v1/period_rules"""
        return self._call("get_okr_v1_period_rules", path_params=path_params, query=query, body=body)

    def get_okr_v1_periods(self, *, path_params=None, query=None, body=None):
        """获取 OKR 周期列表 · GET /open-apis/okr/v1/periods"""
        return self._call("get_okr_v1_periods", path_params=path_params, query=query, body=body)

    def post_okr_v1_periods(self, *, path_params=None, query=None, body=None):
        """创建 OKR 周期 · POST /open-apis/okr/v1/periods"""
        return self._call("post_okr_v1_periods", path_params=path_params, query=query, body=body)

    def patch_okr_v1_periods_by_period_id(self, *, path_params=None, query=None, body=None):
        """修改 OKR 周期状态 · PATCH /open-apis/okr/v1/periods/:period_id"""
        return self._call("patch_okr_v1_periods_by_period_id", path_params=path_params, query=query, body=body)

    def post_okr_v1_progress_records(self, *, path_params=None, query=None, body=None):
        """创建 OKR 进展记录 · POST /open-apis/okr/v1/progress_records"""
        return self._call("post_okr_v1_progress_records", path_params=path_params, query=query, body=body)

    def delete_okr_v1_progress_records_by_progress_id(self, *, path_params=None, query=None, body=None):
        """删除 OKR 进展记录 · DELETE /open-apis/okr/v1/progress_records/:progress_id"""
        return self._call("delete_okr_v1_progress_records_by_progress_id", path_params=path_params, query=query, body=body)

    def get_okr_v1_progress_records_by_progress_id(self, *, path_params=None, query=None, body=None):
        """获取 OKR 进展记录 · GET /open-apis/okr/v1/progress_records/:progress_id"""
        return self._call("get_okr_v1_progress_records_by_progress_id", path_params=path_params, query=query, body=body)

    def put_okr_v1_progress_records_by_progress_id(self, *, path_params=None, query=None, body=None):
        """更新 OKR 进展记录 · PUT /open-apis/okr/v1/progress_records/:progress_id"""
        return self._call("put_okr_v1_progress_records_by_progress_id", path_params=path_params, query=query, body=body)

    def get_okr_v1_reviews_query(self, *, path_params=None, query=None, body=None):
        """查询复盘信息 · GET /open-apis/okr/v1/reviews/query"""
        return self._call("get_okr_v1_reviews_query", path_params=path_params, query=query, body=body)

    def get_okr_v1_users_by_user_id_okrs(self, *, path_params=None, query=None, body=None):
        """获取用户的 OKR 列表 · GET /open-apis/okr/v1/users/:user_id/okrs"""
        return self._call("get_okr_v1_users_by_user_id_okrs", path_params=path_params, query=query, body=body)
