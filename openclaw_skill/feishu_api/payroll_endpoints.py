"""飞书 · Payroll API 端点（自动生成，勿手工修改）。

来源：https://open.feishu.cn/document/server-docs/api-call-guide/server-api-list
"""

from __future__ import annotations

from ._base import ApiSpec, EndpointGroup


API_INDEX: dict[str, ApiSpec] = {
    "get_payroll_v1_acct_items": ApiSpec(
        title='批量查询算薪项',
        method="GET",
        path="/open-apis/payroll/v1/acct_items",
        scopes=('payroll:payroll_calculation_item:read',),
        doc_url="https://open.feishu.cn/document/payroll-v1/acct_item/list.md",
    ),
    "get_payroll_v1_cost_allocation_details": ApiSpec(
        title='查询成本分摊报表明细',
        method="GET",
        path="/open-apis/payroll/v1/cost_allocation_details",
        scopes=('payroll:cost_allocation_details:read',),
        doc_url="https://open.feishu.cn/document/payroll-v1/cost_allocation_detail/list.md",
    ),
    "get_payroll_v1_cost_allocation_plans": ApiSpec(
        title='批量查询成本分摊方案',
        method="GET",
        path="/open-apis/payroll/v1/cost_allocation_plans",
        scopes=('payroll:cost_allocation_plan:read',),
        doc_url="https://open.feishu.cn/document/payroll-v1/cost_allocation_plan/list.md",
    ),
    "get_payroll_v1_cost_allocation_reports": ApiSpec(
        title='查询成本分摊报表汇总数据',
        method="GET",
        path="/open-apis/payroll/v1/cost_allocation_reports",
        scopes=('payroll:cost_allocation_report:read',),
        doc_url="https://open.feishu.cn/document/payroll-v1/cost_allocation_report/list.md",
    ),
    "post_payroll_v1_datasource_records_query": ApiSpec(
        title='批量查询外部算薪数据记录',
        method="POST",
        path="/open-apis/payroll/v1/datasource_records/query",
        scopes=('payroll:external_datasource_record:read',),
        doc_url="https://open.feishu.cn/document/payroll-v1/datasource_record/query.md",
    ),
    "post_payroll_v1_datasource_records_save": ApiSpec(
        title='创建 / 更新外部算薪数据',
        method="POST",
        path="/open-apis/payroll/v1/datasource_records/save",
        scopes=('payroll:external_datasource_record:write',),
        doc_url="https://open.feishu.cn/document/payroll-v1/datasource_record/save.md",
    ),
    "get_payroll_v1_datasources": ApiSpec(
        title='获取外部数据源配置信息',
        method="GET",
        path="/open-apis/payroll/v1/datasources",
        scopes=('payroll:external_datasource_configuration:read',),
        doc_url="https://open.feishu.cn/document/payroll-v1/datasource/list.md",
    ),
    "get_payroll_v1_paygroups": ApiSpec(
        title='获取薪资组基本信息',
        method="GET",
        path="/open-apis/payroll/v1/paygroups",
        scopes=('payroll:pay_groups:read',),
        doc_url="https://open.feishu.cn/document/payroll-v1/paygroup/list.md",
    ),
    "get_payroll_v1_payment_activity_details": ApiSpec(
        title='查询发薪活动明细列表',
        method="GET",
        path="/open-apis/payroll/v1/payment_activity_details",
        scopes=('payroll:payment_activity_details:read',),
        doc_url="https://open.feishu.cn/document/payroll-v1/payment_detail/list.md",
    ),
    "get_payroll_v1_payment_activitys": ApiSpec(
        title='查询发薪活动列表',
        method="GET",
        path="/open-apis/payroll/v1/payment_activitys",
        scopes=('payroll:payment_activity:read',),
        doc_url="https://open.feishu.cn/document/payroll-v1/payment_activity/list.md",
    ),
    "post_payroll_v1_payment_activitys_archive": ApiSpec(
        title='封存发薪活动',
        method="POST",
        path="/open-apis/payroll/v1/payment_activitys/archive",
        scopes=('payroll:payment_activity:archive',),
        doc_url="https://open.feishu.cn/document/payroll-v1/payment_activity/archive.md",
    ),
    "post_payroll_v1_payment_detail_query": ApiSpec(
        title='批量查询发薪明细',
        method="POST",
        path="/open-apis/payroll/v1/payment_detail/query",
        scopes=('payroll:payment_details:read',),
        doc_url="https://open.feishu.cn/document/payroll-v1/payment_detail/query.md",
    ),
}


class PayrollEndpoints(EndpointGroup):
    module = "Payroll"
    api_index = API_INDEX

    def get_payroll_v1_acct_items(self, *, path_params=None, query=None, body=None):
        """批量查询算薪项 · GET /open-apis/payroll/v1/acct_items"""
        return self._call("get_payroll_v1_acct_items", path_params=path_params, query=query, body=body)

    def get_payroll_v1_cost_allocation_details(self, *, path_params=None, query=None, body=None):
        """查询成本分摊报表明细 · GET /open-apis/payroll/v1/cost_allocation_details"""
        return self._call("get_payroll_v1_cost_allocation_details", path_params=path_params, query=query, body=body)

    def get_payroll_v1_cost_allocation_plans(self, *, path_params=None, query=None, body=None):
        """批量查询成本分摊方案 · GET /open-apis/payroll/v1/cost_allocation_plans"""
        return self._call("get_payroll_v1_cost_allocation_plans", path_params=path_params, query=query, body=body)

    def get_payroll_v1_cost_allocation_reports(self, *, path_params=None, query=None, body=None):
        """查询成本分摊报表汇总数据 · GET /open-apis/payroll/v1/cost_allocation_reports"""
        return self._call("get_payroll_v1_cost_allocation_reports", path_params=path_params, query=query, body=body)

    def post_payroll_v1_datasource_records_query(self, *, path_params=None, query=None, body=None):
        """批量查询外部算薪数据记录 · POST /open-apis/payroll/v1/datasource_records/query"""
        return self._call("post_payroll_v1_datasource_records_query", path_params=path_params, query=query, body=body)

    def post_payroll_v1_datasource_records_save(self, *, path_params=None, query=None, body=None):
        """创建 / 更新外部算薪数据 · POST /open-apis/payroll/v1/datasource_records/save"""
        return self._call("post_payroll_v1_datasource_records_save", path_params=path_params, query=query, body=body)

    def get_payroll_v1_datasources(self, *, path_params=None, query=None, body=None):
        """获取外部数据源配置信息 · GET /open-apis/payroll/v1/datasources"""
        return self._call("get_payroll_v1_datasources", path_params=path_params, query=query, body=body)

    def get_payroll_v1_paygroups(self, *, path_params=None, query=None, body=None):
        """获取薪资组基本信息 · GET /open-apis/payroll/v1/paygroups"""
        return self._call("get_payroll_v1_paygroups", path_params=path_params, query=query, body=body)

    def get_payroll_v1_payment_activity_details(self, *, path_params=None, query=None, body=None):
        """查询发薪活动明细列表 · GET /open-apis/payroll/v1/payment_activity_details"""
        return self._call("get_payroll_v1_payment_activity_details", path_params=path_params, query=query, body=body)

    def get_payroll_v1_payment_activitys(self, *, path_params=None, query=None, body=None):
        """查询发薪活动列表 · GET /open-apis/payroll/v1/payment_activitys"""
        return self._call("get_payroll_v1_payment_activitys", path_params=path_params, query=query, body=body)

    def post_payroll_v1_payment_activitys_archive(self, *, path_params=None, query=None, body=None):
        """封存发薪活动 · POST /open-apis/payroll/v1/payment_activitys/archive"""
        return self._call("post_payroll_v1_payment_activitys_archive", path_params=path_params, query=query, body=body)

    def post_payroll_v1_payment_detail_query(self, *, path_params=None, query=None, body=None):
        """批量查询发薪明细 · POST /open-apis/payroll/v1/payment_detail/query"""
        return self._call("post_payroll_v1_payment_detail_query", path_params=path_params, query=query, body=body)
