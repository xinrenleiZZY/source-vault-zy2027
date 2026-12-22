"""飞书 · 绩效 API 端点（自动生成，勿手工修改）。

来源：https://open.feishu.cn/document/server-docs/api-call-guide/server-api-list
"""

from __future__ import annotations

from ._base import ApiSpec, EndpointGroup


API_INDEX: dict[str, ApiSpec] = {
    "post_performance_v1_review_datas_query": ApiSpec(
        title='获取绩效结果',
        method="POST",
        path="/open-apis/performance/v1/review_datas/query",
        scopes=('performance:performance', 'performance:performance:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/performance-v1/query.md",
    ),
    "get_performance_v1_semesters": ApiSpec(
        title='获取周期列表',
        method="GET",
        path="/open-apis/performance/v1/semesters",
        scopes=('performance:performance', 'performance:performance:readonly', 'performance:semester:read',),
        doc_url="https://open.feishu.cn/document/performance-v1/review_config/semester_activity/semester/list.md",
    ),
    "post_performance_v1_stage_tasks_find_by_page": ApiSpec(
        title='获取周期任务（全部用户）',
        method="POST",
        path="/open-apis/performance/v1/stage_tasks/find_by_page",
        scopes=('performance:performance', 'performance:performance:readonly',),
        doc_url="https://open.feishu.cn/document/performance-v1/stage_task/find_by_page.md",
    ),
    "post_performance_v1_stage_tasks_find_by_user_list": ApiSpec(
        title='获取周期任务（指定用户）',
        method="POST",
        path="/open-apis/performance/v1/stage_tasks/find_by_user_list",
        scopes=('performance:performance', 'performance:performance:readonly',),
        doc_url="https://open.feishu.cn/document/performance-v1/stage_task/find_by_user_list.md",
    ),
    "post_performance_v2_activity_query": ApiSpec(
        title='获取项目列表',
        method="POST",
        path="/open-apis/performance/v2/activity/query",
        scopes=('performance:performance', 'performance:performance:readonly', 'performance:semester_activity:read',),
        doc_url="https://open.feishu.cn/document/performance-v1/review_config/semester_activity/activity/query.md",
    ),
    "delete_performance_v2_additional_informations_batch": ApiSpec(
        title='批量删除补充信息',
        method="DELETE",
        path="/open-apis/performance/v2/additional_informations/batch",
        scopes=('performance:performance', 'performance:semester_activity:write',),
        doc_url="https://open.feishu.cn/document/performance-v1/review_config/semester_activity/additional_information/delete.md",
    ),
    "post_performance_v2_additional_informations_import": ApiSpec(
        title='批量导入补充信息',
        method="POST",
        path="/open-apis/performance/v2/additional_informations/import",
        scopes=('performance:performance', 'performance:semester_activity:write',),
        doc_url="https://open.feishu.cn/document/performance-v1/review_config/semester_activity/additional_information/import.md",
    ),
    "post_performance_v2_additional_informations_query": ApiSpec(
        title='批量查询补充信息',
        method="POST",
        path="/open-apis/performance/v2/additional_informations/query",
        scopes=('performance:performance', 'performance:performance:readonly', 'performance:semester_activity:read', 'performance:semester_activity:write',),
        doc_url="https://open.feishu.cn/document/performance-v1/review_config/semester_activity/additional_information/query.md",
    ),
    "post_performance_v2_indicators_query": ApiSpec(
        title='获取评估项列表',
        method="POST",
        path="/open-apis/performance/v2/indicators/query",
        scopes=('performance:performance', 'performance:performance:readonly', 'performance:review_template:read',),
        doc_url="https://open.feishu.cn/document/performance-v1/review_config/review_template/query-3.md",
    ),
    "post_performance_v2_metric_details_import": ApiSpec(
        title='录入被评估人关键指标数据',
        method="POST",
        path="/open-apis/performance/v2/metric_details/import",
        scopes=('performance:metric:write',),
        doc_url="https://open.feishu.cn/document/performance-v1/metric_detail/import.md",
    ),
    "post_performance_v2_metric_details_query": ApiSpec(
        title='获取被评估人关键指标结果',
        method="POST",
        path="/open-apis/performance/v2/metric_details/query",
        scopes=('performance:metric:read', 'performance:metric:write',),
        doc_url="https://open.feishu.cn/document/performance-v1/metric_detail/query.md",
    ),
    "post_performance_v2_metric_fields_query": ApiSpec(
        title='获取指标字段列表',
        method="POST",
        path="/open-apis/performance/v2/metric_fields/query",
        scopes=('performance:metric:read', 'performance:metric:write', 'performance:metric_lib:read',),
        doc_url="https://open.feishu.cn/document/performance-v1/review_config/metric_template/query-2.md",
    ),
    "post_performance_v2_metric_libs_query": ApiSpec(
        title='获取指标列表',
        method="POST",
        path="/open-apis/performance/v2/metric_libs/query",
        scopes=('performance:metric:read', 'performance:metric:write', 'performance:metric_lib:read',),
        doc_url="https://open.feishu.cn/document/performance-v1/review_config/metric_template/query-3.md",
    ),
    "get_performance_v2_metric_tags": ApiSpec(
        title='获取指标标签列表',
        method="GET",
        path="/open-apis/performance/v2/metric_tags",
        scopes=('performance:metric:read', 'performance:metric:write', 'performance:metric_lib:read',),
        doc_url="https://open.feishu.cn/document/performance-v1/review_config/metric_template/list.md",
    ),
    "post_performance_v2_metric_templates_query": ApiSpec(
        title='获取指标模板列表',
        method="POST",
        path="/open-apis/performance/v2/metric_templates/query",
        scopes=('performance:metric:read', 'performance:metric:write', 'performance:metric_lib:read',),
        doc_url="https://open.feishu.cn/document/performance-v1/review_config/metric_template/query.md",
    ),
    "post_performance_v2_questions_query": ApiSpec(
        title='获取标签填写题配置',
        method="POST",
        path="/open-apis/performance/v2/questions/query",
        scopes=('performance:performance', 'performance:performance:readonly', 'performance:review_template:read',),
        doc_url="https://open.feishu.cn/document/performance-v1/review_config/review_template/query-2.md",
    ),
    "post_performance_v2_review_datas_query": ApiSpec(
        title='获取绩效详情数据',
        method="POST",
        path="/open-apis/performance/v2/review_datas/query",
        scopes=('performance:performance', 'performance:performance:readonly',),
        doc_url="https://open.feishu.cn/document/performance-v1/review_data/query-2.md",
    ),
    "post_performance_v2_review_templates_query": ApiSpec(
        title='获取绩效模板配置',
        method="POST",
        path="/open-apis/performance/v2/review_templates/query",
        scopes=('performance:performance', 'performance:performance:readonly', 'performance:review_template:read',),
        doc_url="https://open.feishu.cn/document/performance-v1/review_config/review_template/query.md",
    ),
    "post_performance_v2_reviewees_query": ApiSpec(
        title='获取被评估人信息',
        method="POST",
        path="/open-apis/performance/v2/reviewees/query",
        scopes=('performance:performance', 'performance:performance:readonly', 'performance:semester_user:read',),
        doc_url="https://open.feishu.cn/document/performance-v1/review_config/semester_activity/reviewee/query.md",
    ),
    "post_performance_v2_user_group_user_rels_write": ApiSpec(
        title='更新人员组成员',
        method="POST",
        path="/open-apis/performance/v2/user_group_user_rels/write",
        scopes=('performance:semester_activity:write',),
        doc_url="https://open.feishu.cn/document/performance-v1/review_config/semester_activity/user_group_user_rel/write.md",
    ),
}


class PerformanceEndpoints(EndpointGroup):
    module = "绩效"
    api_index = API_INDEX

    def post_performance_v1_review_datas_query(self, *, path_params=None, query=None, body=None):
        """获取绩效结果 · POST /open-apis/performance/v1/review_datas/query"""
        return self._call("post_performance_v1_review_datas_query", path_params=path_params, query=query, body=body)

    def get_performance_v1_semesters(self, *, path_params=None, query=None, body=None):
        """获取周期列表 · GET /open-apis/performance/v1/semesters"""
        return self._call("get_performance_v1_semesters", path_params=path_params, query=query, body=body)

    def post_performance_v1_stage_tasks_find_by_page(self, *, path_params=None, query=None, body=None):
        """获取周期任务（全部用户） · POST /open-apis/performance/v1/stage_tasks/find_by_page"""
        return self._call("post_performance_v1_stage_tasks_find_by_page", path_params=path_params, query=query, body=body)

    def post_performance_v1_stage_tasks_find_by_user_list(self, *, path_params=None, query=None, body=None):
        """获取周期任务（指定用户） · POST /open-apis/performance/v1/stage_tasks/find_by_user_list"""
        return self._call("post_performance_v1_stage_tasks_find_by_user_list", path_params=path_params, query=query, body=body)

    def post_performance_v2_activity_query(self, *, path_params=None, query=None, body=None):
        """获取项目列表 · POST /open-apis/performance/v2/activity/query"""
        return self._call("post_performance_v2_activity_query", path_params=path_params, query=query, body=body)

    def delete_performance_v2_additional_informations_batch(self, *, path_params=None, query=None, body=None):
        """批量删除补充信息 · DELETE /open-apis/performance/v2/additional_informations/batch"""
        return self._call("delete_performance_v2_additional_informations_batch", path_params=path_params, query=query, body=body)

    def post_performance_v2_additional_informations_import(self, *, path_params=None, query=None, body=None):
        """批量导入补充信息 · POST /open-apis/performance/v2/additional_informations/import"""
        return self._call("post_performance_v2_additional_informations_import", path_params=path_params, query=query, body=body)

    def post_performance_v2_additional_informations_query(self, *, path_params=None, query=None, body=None):
        """批量查询补充信息 · POST /open-apis/performance/v2/additional_informations/query"""
        return self._call("post_performance_v2_additional_informations_query", path_params=path_params, query=query, body=body)

    def post_performance_v2_indicators_query(self, *, path_params=None, query=None, body=None):
        """获取评估项列表 · POST /open-apis/performance/v2/indicators/query"""
        return self._call("post_performance_v2_indicators_query", path_params=path_params, query=query, body=body)

    def post_performance_v2_metric_details_import(self, *, path_params=None, query=None, body=None):
        """录入被评估人关键指标数据 · POST /open-apis/performance/v2/metric_details/import"""
        return self._call("post_performance_v2_metric_details_import", path_params=path_params, query=query, body=body)

    def post_performance_v2_metric_details_query(self, *, path_params=None, query=None, body=None):
        """获取被评估人关键指标结果 · POST /open-apis/performance/v2/metric_details/query"""
        return self._call("post_performance_v2_metric_details_query", path_params=path_params, query=query, body=body)

    def post_performance_v2_metric_fields_query(self, *, path_params=None, query=None, body=None):
        """获取指标字段列表 · POST /open-apis/performance/v2/metric_fields/query"""
        return self._call("post_performance_v2_metric_fields_query", path_params=path_params, query=query, body=body)

    def post_performance_v2_metric_libs_query(self, *, path_params=None, query=None, body=None):
        """获取指标列表 · POST /open-apis/performance/v2/metric_libs/query"""
        return self._call("post_performance_v2_metric_libs_query", path_params=path_params, query=query, body=body)

    def get_performance_v2_metric_tags(self, *, path_params=None, query=None, body=None):
        """获取指标标签列表 · GET /open-apis/performance/v2/metric_tags"""
        return self._call("get_performance_v2_metric_tags", path_params=path_params, query=query, body=body)

    def post_performance_v2_metric_templates_query(self, *, path_params=None, query=None, body=None):
        """获取指标模板列表 · POST /open-apis/performance/v2/metric_templates/query"""
        return self._call("post_performance_v2_metric_templates_query", path_params=path_params, query=query, body=body)

    def post_performance_v2_questions_query(self, *, path_params=None, query=None, body=None):
        """获取标签填写题配置 · POST /open-apis/performance/v2/questions/query"""
        return self._call("post_performance_v2_questions_query", path_params=path_params, query=query, body=body)

    def post_performance_v2_review_datas_query(self, *, path_params=None, query=None, body=None):
        """获取绩效详情数据 · POST /open-apis/performance/v2/review_datas/query"""
        return self._call("post_performance_v2_review_datas_query", path_params=path_params, query=query, body=body)

    def post_performance_v2_review_templates_query(self, *, path_params=None, query=None, body=None):
        """获取绩效模板配置 · POST /open-apis/performance/v2/review_templates/query"""
        return self._call("post_performance_v2_review_templates_query", path_params=path_params, query=query, body=body)

    def post_performance_v2_reviewees_query(self, *, path_params=None, query=None, body=None):
        """获取被评估人信息 · POST /open-apis/performance/v2/reviewees/query"""
        return self._call("post_performance_v2_reviewees_query", path_params=path_params, query=query, body=body)

    def post_performance_v2_user_group_user_rels_write(self, *, path_params=None, query=None, body=None):
        """更新人员组成员 · POST /open-apis/performance/v2/user_group_user_rels/write"""
        return self._call("post_performance_v2_user_group_user_rels_write", path_params=path_params, query=query, body=body)
