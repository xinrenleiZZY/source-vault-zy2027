"""飞书 · 汇报 API 端点（自动生成，勿手工修改）。

来源：https://open.feishu.cn/document/server-docs/api-call-guide/server-api-list
"""

from __future__ import annotations

from ._base import ApiSpec, EndpointGroup


API_INDEX: dict[str, ApiSpec] = {
    "post_report_v1_rules_by_rule_id_views_remove": ApiSpec(
        title='移除规则看板',
        method="POST",
        path="/open-apis/report/v1/rules/:rule_id/views/remove",
        scopes=('report:report',),
        doc_url="https://open.feishu.cn/document/server-docs/report-v1/rule-view/remove.md",
    ),
    "get_report_v1_rules_query": ApiSpec(
        title='查询规则',
        method="GET",
        path="/open-apis/report/v1/rules/query",
        scopes=('report:rule:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/report-v1/rule/query.md",
    ),
    "post_report_v1_tasks_query": ApiSpec(
        title='查询任务',
        method="POST",
        path="/open-apis/report/v1/tasks/query",
        scopes=('report:task:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/report-v1/task/query.md",
    ),
}


class ReportEndpoints(EndpointGroup):
    module = "汇报"
    api_index = API_INDEX

    def post_report_v1_rules_by_rule_id_views_remove(self, *, path_params=None, query=None, body=None):
        """移除规则看板 · POST /open-apis/report/v1/rules/:rule_id/views/remove"""
        return self._call("post_report_v1_rules_by_rule_id_views_remove", path_params=path_params, query=query, body=body)

    def get_report_v1_rules_query(self, *, path_params=None, query=None, body=None):
        """查询规则 · GET /open-apis/report/v1/rules/query"""
        return self._call("get_report_v1_rules_query", path_params=path_params, query=query, body=body)

    def post_report_v1_tasks_query(self, *, path_params=None, query=None, body=None):
        """查询任务 · POST /open-apis/report/v1/tasks/query"""
        return self._call("post_report_v1_tasks_query", path_params=path_params, query=query, body=body)
