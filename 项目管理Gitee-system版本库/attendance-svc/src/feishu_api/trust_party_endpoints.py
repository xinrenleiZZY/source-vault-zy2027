"""飞书 · 关联组织 API 端点（自动生成，勿手工修改）。

来源：https://open.feishu.cn/document/server-docs/api-call-guide/server-api-list
"""

from __future__ import annotations

from ._base import ApiSpec, EndpointGroup


API_INDEX: dict[str, ApiSpec] = {
    "get_directory_v1_collaboration_rules": ApiSpec(
        title='查询可搜可见规则',
        method="GET",
        path="/open-apis/directory/v1/collaboration_rules",
        scopes=('trust_party:collaboration_rule:read',),
        doc_url="https://open.feishu.cn/document/trust_party-v1/searchable-and-visible-rules/list.md",
    ),
    "post_directory_v1_collaboration_rules": ApiSpec(
        title='新增可搜可见规则',
        method="POST",
        path="/open-apis/directory/v1/collaboration_rules",
        scopes=('trust_party:collaboration_rule:write',),
        doc_url="https://open.feishu.cn/document/trust_party-v1/searchable-and-visible-rules/create.md",
    ),
    "delete_directory_v1_collaboration_rules_by_collaboration_rule_id": ApiSpec(
        title='删除可搜可见规则',
        method="DELETE",
        path="/open-apis/directory/v1/collaboration_rules/:collaboration_rule_id",
        scopes=('trust_party:collaboration_rule:write',),
        doc_url="https://open.feishu.cn/document/trust_party-v1/searchable-and-visible-rules/delete.md",
    ),
    "put_directory_v1_collaboration_rules_by_collaboration_rule_id": ApiSpec(
        title='更新可搜可见规则',
        method="PUT",
        path="/open-apis/directory/v1/collaboration_rules/:collaboration_rule_id",
        scopes=('trust_party:collaboration_rule:write',),
        doc_url="https://open.feishu.cn/document/trust_party-v1/searchable-and-visible-rules/update.md",
    ),
    "get_directory_v1_collaboration_tenants": ApiSpec(
        title='管理员获取所有关联组织列表',
        method="GET",
        path="/open-apis/directory/v1/collaboration_tenants",
        scopes=('trust_party:collaboration_rule:read',),
        doc_url="https://open.feishu.cn/document/trust_party-v1/-collaboraiton-organization/list-2.md",
    ),
    "get_directory_v1_share_entities": ApiSpec(
        title='获取关联组织双方共享成员范围',
        method="GET",
        path="/open-apis/directory/v1/share_entities",
        scopes=('trust_party:collaboration_rule:read',),
        doc_url="https://open.feishu.cn/document/trust_party-v1/-collaboraiton-organization/list-3.md",
    ),
    "get_trust_party_v1_collaboration_tenants": ApiSpec(
        title='获取可见关联组织的列表',
        method="GET",
        path="/open-apis/trust_party/v1/collaboration_tenants",
        scopes=('trust_party:collaboration.tenant:readonly',),
        doc_url="https://open.feishu.cn/document/trust_party-v1/-collaboraiton-organization/list.md",
    ),
    "get_trust_party_v1_collaboration_tenants_by_target_tenant_key": ApiSpec(
        title='获取关联组织详情',
        method="GET",
        path="/open-apis/trust_party/v1/collaboration_tenants/:target_tenant_key",
        scopes=('trust_party:collaboration.tenant:readonly',),
        doc_url="https://open.feishu.cn/document/trust_party-v1/-collaboraiton-organization/get.md",
    ),
    "get_trust_party_v1_collaboration_tenants_by_target_tenant_key_collaboration_departments_by_target_department_id": ApiSpec(
        title='获取关联组织部门详情',
        method="GET",
        path="/open-apis/trust_party/v1/collaboration_tenants/:target_tenant_key/collaboration_departments/:target_department_id",
        scopes=('trust_party:collaboration.tenant:readonly',),
        doc_url="https://open.feishu.cn/document/trust_party-v1/-collaboraiton-organization/get-2.md",
    ),
    "get_trust_party_v1_collaboration_tenants_by_target_tenant_key_collaboration_users_by_target_user_id": ApiSpec(
        title='获取关联组织成员详情',
        method="GET",
        path="/open-apis/trust_party/v1/collaboration_tenants/:target_tenant_key/collaboration_users/:target_user_id",
        scopes=('trust_party:collaboration.tenant:readonly',),
        doc_url="https://open.feishu.cn/document/trust_party-v1/-collaboraiton-organization/get-3.md",
    ),
    "get_trust_party_v1_collaboration_tenants_by_target_tenant_key_visible_organization": ApiSpec(
        title='获取关联组织的部门和成员信息',
        method="GET",
        path="/open-apis/trust_party/v1/collaboration_tenants/:target_tenant_key/visible_organization",
        scopes=('trust_party:collaboration.tenant:readonly',),
        doc_url="https://open.feishu.cn/document/trust_party-v1/-collaboraiton-organization/visible_organization.md",
    ),
}


class TrustPartyEndpoints(EndpointGroup):
    module = "关联组织"
    api_index = API_INDEX

    def get_directory_v1_collaboration_rules(self, *, path_params=None, query=None, body=None):
        """查询可搜可见规则 · GET /open-apis/directory/v1/collaboration_rules"""
        return self._call("get_directory_v1_collaboration_rules", path_params=path_params, query=query, body=body)

    def post_directory_v1_collaboration_rules(self, *, path_params=None, query=None, body=None):
        """新增可搜可见规则 · POST /open-apis/directory/v1/collaboration_rules"""
        return self._call("post_directory_v1_collaboration_rules", path_params=path_params, query=query, body=body)

    def delete_directory_v1_collaboration_rules_by_collaboration_rule_id(self, *, path_params=None, query=None, body=None):
        """删除可搜可见规则 · DELETE /open-apis/directory/v1/collaboration_rules/:collaboration_rule_id"""
        return self._call("delete_directory_v1_collaboration_rules_by_collaboration_rule_id", path_params=path_params, query=query, body=body)

    def put_directory_v1_collaboration_rules_by_collaboration_rule_id(self, *, path_params=None, query=None, body=None):
        """更新可搜可见规则 · PUT /open-apis/directory/v1/collaboration_rules/:collaboration_rule_id"""
        return self._call("put_directory_v1_collaboration_rules_by_collaboration_rule_id", path_params=path_params, query=query, body=body)

    def get_directory_v1_collaboration_tenants(self, *, path_params=None, query=None, body=None):
        """管理员获取所有关联组织列表 · GET /open-apis/directory/v1/collaboration_tenants"""
        return self._call("get_directory_v1_collaboration_tenants", path_params=path_params, query=query, body=body)

    def get_directory_v1_share_entities(self, *, path_params=None, query=None, body=None):
        """获取关联组织双方共享成员范围 · GET /open-apis/directory/v1/share_entities"""
        return self._call("get_directory_v1_share_entities", path_params=path_params, query=query, body=body)

    def get_trust_party_v1_collaboration_tenants(self, *, path_params=None, query=None, body=None):
        """获取可见关联组织的列表 · GET /open-apis/trust_party/v1/collaboration_tenants"""
        return self._call("get_trust_party_v1_collaboration_tenants", path_params=path_params, query=query, body=body)

    def get_trust_party_v1_collaboration_tenants_by_target_tenant_key(self, *, path_params=None, query=None, body=None):
        """获取关联组织详情 · GET /open-apis/trust_party/v1/collaboration_tenants/:target_tenant_key"""
        return self._call("get_trust_party_v1_collaboration_tenants_by_target_tenant_key", path_params=path_params, query=query, body=body)

    def get_trust_party_v1_collaboration_tenants_by_target_tenant_key_collaboration_departments_by_target_department_id(self, *, path_params=None, query=None, body=None):
        """获取关联组织部门详情 · GET /open-apis/trust_party/v1/collaboration_tenants/:target_tenant_key/collaboration_departments/:target_department_id"""
        return self._call("get_trust_party_v1_collaboration_tenants_by_target_tenant_key_collaboration_departments_by_target_department_id", path_params=path_params, query=query, body=body)

    def get_trust_party_v1_collaboration_tenants_by_target_tenant_key_collaboration_users_by_target_user_id(self, *, path_params=None, query=None, body=None):
        """获取关联组织成员详情 · GET /open-apis/trust_party/v1/collaboration_tenants/:target_tenant_key/collaboration_users/:target_user_id"""
        return self._call("get_trust_party_v1_collaboration_tenants_by_target_tenant_key_collaboration_users_by_target_user_id", path_params=path_params, query=query, body=body)

    def get_trust_party_v1_collaboration_tenants_by_target_tenant_key_visible_organization(self, *, path_params=None, query=None, body=None):
        """获取关联组织的部门和成员信息 · GET /open-apis/trust_party/v1/collaboration_tenants/:target_tenant_key/visible_organization"""
        return self._call("get_trust_party_v1_collaboration_tenants_by_target_tenant_key_visible_organization", path_params=path_params, query=query, body=body)
